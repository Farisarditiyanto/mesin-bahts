# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pemeriksaan yang melihat seluruh naskah, bukan satu catatan kaki: jejak langkah riset (riset.txt), porsi
kutipan per bagian, الدراسات السابقة, isi المقدمة/الخاتمة, panjang الملخص, dan kata ganti orang pertama di matan."""
import dataclasses, itertools, os, re

import norma
from cek_ayat import ayat
from dasar import (ANGKA_LATIN, BATAS_BAB, JUDUL_BAB, JUDUL_FIHRIS, JUDUL_ISI, MULAKHAS, TAKHRIJ_AWAL, TINGKAT_JUDUL,
                   TandaRusak, judul_baris, tanpa_catatan)
from laporan import KODE, daftar_baris, kode
from petik import kutipan_semua, luar_petik

RISET = "riset.txt"
CARI_PISAH = "|"  # «cari <istilah> | <catatan>»: istilah boleh beberapa kata, jadi alasan «belum cari» dipisah tanda ini
BENTROK = "bentrok"  # «bentrok <istilah> | <sumber> <sumber> …»: sumber yang saling berbeda tentang satu hal
BENTROK_BENTUK = (f"«{BENTROK} <istilah huruf Arab> {CARI_PISAH} <sumber> <sumber> …» (sumber dipisah spasi, paling sedikit "
                  f"dua: nomor kitab Shamela, w… Waqfeya, atau nama berkas PDF bukti <<luar|berkas.pdf|hal>>, mis. kajian.pdf)")
BENTROK_CARA = ("tulis satu paragraf (matan beserta catatan kakinya) yang memuat istilah itu dan menyebut perbedaan sumbernya, "
                "dengan bukti <<…>> dari tiap sumber, lalu tarjih atau nyatakan belum bisa ditarjih; ternyata tidak berbeda "
                "setelah bab-nya dibaca → hapus barisnya")
SUMBER_PISAH = re.compile(r"[\s،,|]+")
BUKTI = re.compile(r"<<([^<>]*)>>")
TERIMA = "terima"  # «terima <kode> <alasan>»: perhatian yang memang tidak bisa dibereskan, atau salah tangkap
TERIMA_BENTUK = f"«{TERIMA} <kode 6 huruf dari `cek`> <alasan>»"
TERIMA_KATA = 3  # alasan sependek «ok» atau «sudah dicek» tidak bisa dinilai pemeriksa
# kepala daftar perhatian di laporan `cek` (diikuti «: N»)
KEPALA_PERHATIAN = (f"perhatian (lolos, tetapi wajib ditangani: bereskan di naskah, atau «{TERIMA} <kode> <alasan>» di "
                    f"{RISET} kalau memang tidak bisa / salah tangkap)")
Q_TANDA = re.compile(r"\{Q:([^{}]*)\}")
H_TANDA = re.compile(r"\{H:[^|{}]*\|[^|{}]*\|([a-z]+)\}")
# pembuka pendapat pertama masalah khilaf: di awal baris (boleh #S, -, **), dicocokkan sesudah harakat dan tatweel
# dibuang. Di tengah kalimat («اختار القول الأول»، «ثم قال: "…هو القول الأول"») itu المناقشة/nukilan, bukan masalah baru
KHILAF_TANDA = re.compile(r"^(?:#S\s+)?[-*\s]*(?:القول|الرأي|المذهب) ال[أا]ول(?![ء-ي])")


@dataclasses.dataclass(frozen=True)
class Langkah:
    """Satu langkah riset yang dicatat di riset.txt («<langkah> <objek>»)."""
    objek: str  # bentuk objeknya, untuk pesan baris yang tidak dikenal
    tercatat: type  # wadah kosong untuk yang tercatat: dict kunci -> baris, set ayat, int jumlah baris, list pola istilah
    jenis: str  # yang wajib dicatat langkah ini, untuk pesan «belum tercatat … untuk N <jenis>»
    cara: str  # yang harus dikerjakan, sesudah «→» di pesan itu; {tercatat} = isi wadahnya


LANGKAH = {
    "takhrij8": Langkah("kunci {H:}", dict, "hadits",
                        "jalankan `shamela_search_phrase` dengan `scope.category_ids: [8]`, lalu tambah "
                        "baris «takhrij8 <kunci>» tiap hadits (tidak bisa: «belum takhrij8 <kunci> <alasan>», "
                        "lalu sebut di laporan akhir)"),
    "tafsir": Langkah("surat:ayat atau surat:ayat-ayat", set, "ayat",
                      "baca tafsirnya (connector `tafsir` / `shamela_list_tafsirs_for_aya`, lalu `ambil`/`halaman`), lalu tambah baris «tafsir <surat:ayat>» tiap ayat "
                      "(tidak bisa: «belum tafsir <surat:ayat> <alasan>»)"),
    "khilaf": Langkah("istilah", int, "masalah khilaf («القول الأول»)",
                      f"{RISET} baru punya {{tercatat}} baris khilaf; jalankan `shamela_research_scope` sebelum "
                      "menulis pendapat tiap mazhab, lalu tambah baris «khilaf <istilah>» tiap masalah"),
    "cari": Langkah("istilah | catatan", list, "مبحث",
                    "cari istilah kuncinya di connector `shamela` (`shamela_search_phrase`, juga "
                    "`scope.book_ids` mu'tamad) sebelum menulis, lalu tambah baris «cari <istilah> | <catatan>»; "
                    "istilahnya harus tertulis di judul atau matan bagian itu, termasuk مطلب-nya, tanpa catatan kaki (tidak bisa: «belum cari <istilah> | "
                    "<alasan>», lalu sebut di laporan akhir)"),
}


def _baca_riset(folder):
    """(baris riset.txt, pesan perhatian kalau berkasnya bukan UTF-8 atau None). Tidak ada berkasnya = tanpa baris."""
    berkas = folder / RISET
    if not berkas.is_file():
        return [], None
    try:
        return berkas.read_text(encoding="utf-8-sig").splitlines(), None
    except UnicodeDecodeError:
        return [], (f"{RISET} bukan UTF-8: " + ("buka di Notepad, File > Save As, pilih Encoding «UTF-8», simpan"
                                                if os.name == "nt" else "simpan ulang sebagai UTF-8") + ", lalu ulangi `cek`")


def periksa_riset(folder, baris, perhatian):
    """Nilai langkah riset, berkas rusak, dan penerimaan perhatian dari satu pembacaan riset.txt."""
    isi, rusak = _baca_riset(folder)
    riset = [rusak] if rusak else []
    _periksa_langkah(isi, baris, riset)
    return _terapkan_terima(isi, perhatian, riset, dict(baris))


def _terapkan_terima(isi, perhatian, riset, teks_baris):
    """Pisahkan perhatian yang sudah ditangani lewat «terima <kode> <alasan>» di riset.txt. `perhatian` = yang boleh
    diterima; `riset` = perhatian langkah riset atau berkasnya, yang tidak boleh diterima: langkah dijalankan lalu dicatat, atau
    «belum <langkah> <objek> <alasan>» per objek (isi riset.txt ditulis agen sendiri, jadi tidak ada «salah tangkap»).
    Kembalikan (perhatian yang belum ditangani, [(kode, perhatian, alasan)] yang diterima, {perhatian: kode}).
    Perhatian wajib ditangani: dibereskan di naskah, atau diterima dengan alasan yang dinilai pemeriksa (AGENTS.md Alur
    kerja langkah 4-5); mesin hanya menolak alasan yang terlalu pendek. Baris «terima» tanpa alasan, berkode rusak,
    berkode kembar, untuk perhatian riset, atau yang kodenya tidak muncul lagi = perhatian baru (hapus barisnya)."""
    alasan, salah = {}, []
    for n, b in enumerate(isi, 1):
        kata_ = b.split()
        if not kata_ or kata_[0] != TERIMA:
            continue
        if len(kata_) < 2 + TERIMA_KATA or not KODE.fullmatch(kata_[1]):
            salah.append(f"{RISET} baris {n}: «{b.strip()[:50]}»: tulis {TERIMA_BENTUK} (alasan paling sedikit "
                         f"{TERIMA_KATA} kata: apa yang dibaca/dicocokkan dan hasilnya), mis. «{TERIMA} 3f9a2c حاشية "
                         f"itu catatan pengarang bahts aslinya, bukan muhaqqiq»")
        elif kata_[1] in alasan:
            salah.append(f"{RISET} baris {n}: {TERIMA} «{kata_[1]}» sudah ditulis di baris {alasan[kata_[1]][0]}: "
                         f"satukan alasannya di satu baris")
        else:
            alasan[kata_[1]] = (n, " ".join(kata_[2:]))
    kode_ = {p: kode(p, teks_baris) for p in perhatian + riset}
    belum, diterima = [], []
    for p in perhatian:
        if kode_[p] in alasan:
            diterima.append((kode_[p], p, alasan.pop(kode_[p])[1]))
        else:
            belum.append(p)
    for p in riset:
        if kode_[p] in alasan:
            salah.append(f"{RISET} baris {alasan.pop(kode_[p])[0]}: {TERIMA} «{kode_[p]}»: perhatian riset.txt tidak "
                         f"bisa diterima: jalankan langkahnya lalu catat, atau «belum <langkah> <objek> <alasan>» tiap objek "
                         f"(«{BENTROK}»: kerjakan yang disebut perhatiannya)")
    salah += [f"{RISET} baris {n}: {TERIMA} «{k}»: kode itu tidak muncul lagi di `cek` (perhatiannya sudah hilang, atau "
              f"isinya berubah dan berkode baru): hapus barisnya" for k, (n, _) in alasan.items()]
    belum += riset + salah
    kode_.update((p, kode(p, teks_baris)) for p in salah)
    return belum, diterima, kode_


def _periksa_langkah(isi, baris, perhatian):
    """Langkah riset wajib yang tidak meninggalkan jejak di kitab lokal (AGENTS.md Alur kerja langkah 2): takhrij
    `shamela_search_phrase` kategori 8 tiap {H:}, tafsir lewat connector tiap ayat {Q:}, `shamela_research_scope`
    tiap masalah khilaf. Agen mencatatnya di riset.txt; yang belum tercatat = perhatian, tidak pernah GAGAL:
    isi riset.txt ditulis agen sendiri, jadi mesin hanya bisa menunjuk yang belum dicatat, bukan membuktikan.
    «bentrok» = sumber yang dibaca saling berbeda (penisbatan, derajat, klaim ijmak): harus ada satu paragraf yang memuat
    istilahnya dan bukti dari semua sumber itu, supaya perbedaannya tersebut di naskah, bukan dipilih diam-diam. Isi
    paragrafnya (benar menyebut perbedaan dan tarjihnya) dinilai pemeriksa langkah 5, bukan mesin."""
    tercatat = {k: v.tercatat() for k, v in LANGKAH.items()}
    bentuk = (f"bentuknya «langkah objek» ({'، '.join(f'{k} <{v.objek}>' for k, v in LANGKAH.items())}), "
              f"«belum langkah objek alasan» untuk langkah yang tidak bisa dijalankan, {BENTROK_BENTUK}, atau {TERIMA_BENTUK}")
    bentrok = []  # (baris riset.txt, istilah, pola, {sumber})
    for n, b in enumerate(isi, 1):
        kata_ = b.split()
        if not kata_ or kata_[0].startswith("#") or kata_[0] == TERIMA:
            continue
        if kata_[0] == BENTROK:
            istilah, _pisah, sumber = " ".join(kata_[1:]).partition(CARI_PISAH)
            sumber = _sumber_bukti(sumber) | {x.lower() for x in SUMBER_PISAH.split(BUKTI.sub(" ", sumber)) if x}
            if not re.search("[ء-ي]", norma.norm(istilah)) or "<" in istilah or len(sumber) < 2 or any(">" in x for x in sumber):
                perhatian.append(f"{RISET} baris {n}: «{b.strip()[:50]}»: tulis {BENTROK_BENTUK}")
            else:
                bentrok.append((n, istilah.strip(), _pola_istilah(istilah), sumber))
            continue
        belum = kata_[0] == "belum"
        if belum:
            kata_ = kata_[1:]
        if not kata_ or kata_[0] not in LANGKAH or len(kata_) < 2:
            perhatian.append(f"{RISET} baris {n}: «{b.strip()[:50]}» tidak dikenal; {bentuk}")
            continue
        if kata_[0] == "cari":
            istilah, _pisah, catatan = " ".join(kata_[1:]).partition(CARI_PISAH)
            if not norma.norm(istilah):
                perhatian.append(f"{RISET} baris {n}: «{b.strip()[:50]}»: tulis istilah huruf Arab yang dicari sebelum "
                                 f"«{CARI_PISAH}», mis. «cari طمأنينة القلب {CARI_PISAH} 212 halaman»")
            elif belum and not catatan.strip():
                perhatian.append(f"{RISET} baris {n}: «{b.strip()[:50]}»: tulis alasannya sesudah «{CARI_PISAH}», mis. "
                                 f"«belum cari {istilah.strip()} {CARI_PISAH} kuota shamela habis»")
            else:
                tercatat["cari"].append(_pola_istilah(istilah))
            continue
        if belum and len(kata_) < 3:
            perhatian.append(f"{RISET} baris {n}: «{b.strip()[:50]}»: tulis alasannya sesudah objek, mis. "
                             f"«belum {kata_[0]} {kata_[1]} connector sedang mati»")
            continue
        langkah, objek = kata_[0], kata_[1]
        if langkah == "tafsir":
            try:
                if not re.fullmatch(r"\d+:\d+(?:-\d+)?", objek):
                    raise TandaRusak("surat/ayat itu tidak ada")
                _, s, nomor = ayat(objek)
            except (TandaRusak, ValueError) as e:
                pesan = str(e).removeprefix(f"{{Q:{objek}}}: ") if isinstance(e, TandaRusak) else "surat/ayat itu tidak ada"
                perhatian.append(f"{RISET} baris {n}: tafsir «{objek[:50]}»: {pesan}; tulis surat:ayat "
                                 f"atau surat:ayat-ayat, mis. «tafsir 3:92»")
                continue
            a, _, z = nomor.partition("-")
            tercatat["tafsir"] |= {(s, x) for x in range(int(a), int(z or a) + 1)}
        elif langkah == "takhrij8":
            tercatat["takhrij8"].setdefault(objek, n)
        else:
            tercatat["khilaf"] += 1
    sudah_h, sudah_q, khilaf, bagian, bagian_khilaf, di_r = set(), set(), 0, None, set(), False
    belum = {k: [] for k in LANGKAH}  # langkah -> [(baris naskah, objek)] yang belum tercatat
    belum["cari"] = [(n, f"«{judul[:40]}»") for n, judul, isi in _bagian_cari(baris)
                     if not any(pola.search(isi) for pola in tercatat["cari"])]
    for n, istilah, pola, sumber in bentrok:
        terdekat = None  # (sumber yang belum dirujuk, baris naskah) paragraf pemuat istilah yang paling dekat lengkap
        for nb, b in itertools.takewhile(lambda nb_b: not nb_b[1].startswith("#R"), baris):
            if b.startswith("@") or not pola.search(norma.norm(BUKTI.sub(" ", b))):
                continue
            kurang = sumber - _sumber_bukti(b)
            if not kurang:
                break
            if terdekat is None or len(kurang) < len(terdekat[0]):
                terdekat = (kurang, nb)
        else:
            if terdekat is None:
                perhatian.append(f"{RISET} baris {n}: {BENTROK} «{istilah[:40]}»: istilah itu tidak tertulis di naskah → "
                                 f"{BENTROK_CARA}")
            else:
                perhatian.append(f"baris {terdekat[1]}: {BENTROK} «{istilah[:40]}» ({RISET} baris {n}): paragraf ini memuat "
                                 f"istilahnya tetapi belum merujuk {' '.join(sorted(terdekat[0]))} → {BENTROK_CARA}")
    for n, b in baris:
        if b.startswith("#R"):
            di_r = True  # daftar المصادر: bukan isi bahts
        if b.startswith("@") or di_r:
            continue
        if judul_baris(b, JUDUL_ISI):
            bagian = n
        b = BUKTI.sub(" ", b)  # {Q:} di potongan bukti <<sid|juz|hal|…>> adalah lafaz kitab, bukan ayat yang dibahas
        for kunci in H_TANDA.findall(b):
            if kunci not in tercatat["takhrij8"] and kunci not in sudah_h:
                belum["takhrij8"].append((n, kunci))
            sudah_h.add(kunci)
        for spec in Q_TANDA.findall(b):
            try:
                _, s, nomor = ayat(spec)  # tanda yang sudah ditolak parser jangan dikembangkan jadi rentang riset
            except (TandaRusak, ValueError):
                continue
            a, _, z = nomor.partition("-")
            ayat_ = {(s, x) for x in range(int(a), int(z or a) + 1)}
            if ayat_ - tercatat["tafsir"] - sudah_q:
                belum["tafsir"].append((n, f"{s}:{nomor}"))
            sudah_q |= ayat_
        # satu masalah khilaf = satu bagian (judul #K/#F/#B/#M/#S) yang memuat «القول الأول»; baris khilaf ke-k
        # di riset.txt menutup masalah ke-k, jadi tiap masalah perlu barisnya sendiri
        if bagian not in bagian_khilaf and KHILAF_TANDA.search(norma.HARAKAT.sub("", b)):
            bagian_khilaf.add(bagian)
            khilaf += 1
            if khilaf > tercatat["khilaf"]:
                belum["khilaf"].append((n, f"ke-{khilaf}"))
    # satu baris per langkah, bukan per objek: ratusan ayat/hadits tidak menenggelamkan perhatian lain.
    # Semua objeknya tetap disebut (itulah yang harus dicatat); barisnya di awal, untuk pemakai dan tes jebakan
    for langkah, objek in sorted(((k, v) for k, v in belum.items() if v), key=lambda kv: kv[1][0][0]):
        sifat = LANGKAH[langkah]
        perhatian.append(f"baris {daftar_baris(n for n, _ in objek)}: {langkah} belum tercatat di {RISET} untuk "
                         f"{len(objek)} {sifat.jenis}: {', '.join(o for _, o in objek)} → "
                         f"{sifat.cara.format(tercatat=tercatat[langkah])}")
    for kunci, n in tercatat["takhrij8"].items():
        if kunci not in sudah_h:
            perhatian.append(f"{RISET} baris {n}: takhrij8 «{kunci}»: tidak ada {{H:…|{kunci}}} di naskah (salah ketik kunci?)")


def _pola_istilah(istilah):
    """Istilah «cari» sebagai kata utuh di teks `norma.norm`, boleh diawali و/ف/ب/ك/ل dan ال («توحيد الربوبية»
    juga cocok dengan «وتوحيد الربوبية» dan «ربوبية», «الدم» dengan «للدم»). «الله» tetap «الله»: sisanya «له»."""
    kata_ = norma.norm(istilah).split()
    if kata_[0].startswith("ال") and len(kata_[0]) >= 4 and kata_[0] != "الله":
        kata_[0] = kata_[0][2:]
    return re.compile(r"(?<![ء-ي])(?:[وفبكل]{0,2}ال|لل|[وفبكل]{0,2})" + r"\s+".join(re.escape(k) for k in kata_) + r"(?![ء-ي])")


# kata urutan di depan judul («المبحث الأول:», «فصل:»): bukan istilah bagian itu, dan ada di hampir tiap judul
# dicocokkan ke teks `norma.norm` (harakat dibuang, أ→ا, ة→ه): kata tingkat lalu paling banyak dua kata urutan
URUTAN_JUDUL = re.compile(r"^(?:ال)?(?:فصل|مبحث|مطلب|باب)(?:\s+(?:ال)?(?:اول|ثاني|ثان|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|"
                          r"عاشر|حادي|عشر|تمهيدي|اخير|ختامي)){0,2}(?![ء-ي])")
# judul #F/#B yang menyatakan tingkatnya; dicocokkan sesudah harakat dibuang (norma.norm)
FASL = re.compile(r"^(?:ال)?فصل(?![ء-ي])")
MABHATS = re.compile(r"^(?:ال)?مبحث(?![ء-ي])")
JUDUL_MABHATS = (*BATAS_BAB, "B")  # judul yang menentukan tingkat مبحث; #M dan #S ada di dalam مبحث


def _sumber_bukti(teks):
    """Sumber tiap bukti <<…>> di teks: nomor kitab Shamela, w… Waqfeya, atau nama berkas <<luar|berkas.pdf|hal>>."""
    return {(s[1] if s[0].strip() == "luar" and len(s) > 1 else s[0]).strip().lower()
            for s in (m.split("|") for m in BUKTI.findall(teks))}


def _bagian_cari(baris):
    """[(baris judul, judul, teks `norm` yang dicocokkan)] tiap مبحث yang wajib dicari di connector. Tingkat مبحث = #B
    kalau ada #F berjudul «(ال)فصل…», ada #B berjudul «(ال)مبحث…», atau tidak ada #F sama sekali; selain itu #F.
    Di tingkat #B, #F tanpa #B di bawahnya (mis. التمهيد) ikut sebagai satu bagian. Isi bagian = sampai judul
    setingkat atau lebih tinggi (#K/#F/#R; bagian #B juga #B). Yang dicocokkan hanya judul (tanpa kata urutan
    «المبحث الأول:») dan matan: catatan kaki (nama kitab, pengarang, potongan bukti) bukan istilah bagian itu."""
    judul = [(n, b[1], norma.norm(tanpa_catatan(b[3:]))) for n, b in baris if judul_baris(b, JUDUL_MABHATS)]
    tingkat_b = (any(k == "F" and FASL.match(j) for _, k, j in judul) or any(k == "B" and MABHATS.match(j) for _, k, j in judul)
                 or not any(k == "F" for _, k, _ in judul))
    anak = {n for (n, k, _), (_, k2, _) in zip(judul, judul[1:] + [(0, "K", "")]) if k == "F" and k2 == "B"}
    wajib = {n for n, k, _ in judul if (k == "B" and tingkat_b) or (k == "F" and (not tingkat_b or n not in anak))}
    hasil, kini = [], None
    for n, b in baris:
        if b.startswith("#R"):
            break
        tutup = judul_baris(b, JUDUL_BAB) or (judul_baris(b, "B") and kini is not None and kini[3] == "B")
        if tutup:
            kini = None
        judul_ = judul_baris(b, JUDUL_ISI)
        teks = norma.norm(tanpa_catatan(b[3:] if judul_ else b))
        if judul_:
            teks = URUTAN_JUDUL.sub("", teks)
        if n in wajib:
            kini = [n, tanpa_catatan(b[3:]).strip(), [], b[1]]
            hasil.append(kini)
        if kini is not None:
            kini[2].append(teks)
    return [(n, j, " ".join(isi)) for n, j, isi, _ in hasil]


# Kutipan bertanda petik yang memenuhi isi satu bagian. أبو سليمان (كتابة البحث العلمي، ص121-123) menyebut dua golongan
# (yang mencela kutipan dan yang memujinya), lalu memutus «الاقتباس المناسب، بالحجم المعقول، في المكان المناسب ...
# والاعتدال دائمًا هو الطريق السوي» (ص123; juga «الاقتباس المعتدل»، ص173); kitab itu tidak memberi angka. Angka di sini
# aturan repo: di 38 naskah nyata hanya 5 bagian, semuanya di satu naskah, yang lewat 2/3 (terberat 72%); bagian di bawah 600 huruf terlalu pendek untuk dinilai
PORSI_KUTIPAN = 2 / 3
PORSI_MIN = 600


def porsi_kutipan(blok, catatan):
    """Perhatian tiap bagian (#K/#F/#B/#M sampai judul berikutnya) yang hurufnya sebagian besar kutipan bertanda petik.
    Yang dihitung hanya paragraf matan (#P): ayat {Q:}, catatan kaki, dan bait #V tidak ikut. Hadits juga tidak:
    nash Sunnah dikutip utuh (أبو سليمان، كتابة البحث العلمي، ص112), jadi potongan teks yang memuat {H:} atau yang
    catatan kakinya takhrij («أخرجه»، «رواه»، «متفق عليه») tidak dihitung."""
    hasil, judul, semua, kutip = [], None, 0, 0
    huruf = lambda t: len(re.sub(r"[\s\W\d_]", "", t))

    def potongan(runs):  # teks matan dipotong di tiap catatan kaki; potongan hadits dibuang
        teks, hadits = "", False
        for r in runs:
            if "fn" in r:
                isi = "".join(x.get("t", "") for x in catatan[r["fn"]]["runs"]).strip()
                if not (hadits or TAKHRIJ_AWAL.match(isi) or isi.startswith("متفق عليه")):
                    yield teks
                teks, hadits = "", False
            elif str(r.get("bm", "")).startswith("h_"):
                hadits = True
            elif "t" in r and not r.get("q"):
                teks += r["t"]
        if not hadits:
            yield teks

    def nilai():
        if judul and semua >= PORSI_MIN and kutip / semua > PORSI_KUTIPAN:
            hasil.append(f"baris {judul['n']}: bagian «{judul['judul'][:40]}»: {round(100 * kutip / semua)}% hurufnya kutipan "
                         f"bertanda petik, padahal kutipan «بالحجم المعقول» dan «الاعتدال دائمًا هو الطريق السوي» (أبو سليمان، "
                         f"كتابة البحث العلمي، ص123، 173): tulis ulang sebagian dengan kalimat sendiri dirujuk «انظر:», kutip utuh "
                         f"hanya yang memang harus utuh (batas 2/3 aturan repo)")
    for b in blok:
        if b["k"] in (*JUDUL_FIHRIS, "R"):
            nilai()
            judul, semua, kutip = (b if b["k"] != "R" else None), 0, 0
        elif b["k"] == "P":
            for teks in potongan(b["runs"]):
                semua += huruf(teks)
                kutip += sum(huruf(k) for k in kutipan_semua(teks))
    nilai()
    return hasil


DIRASAT = "الدراسات السابقة"
# tiap studi wajib menyebut tiga hal ini (AGENTS.md الدراسات السابقة; التقويم = «دراسة نقدية فاحصة… تقويمًا لمحتواها»,
# أبو سليمان، كتابة البحث العلمي، ص60)
# kata utuh, boleh berawalan و/ف («ووجه»، «فالتقويم») dan أوجه dengan/tanpa hamzah («اوجه»), bukan potongan kata («عدموجه»)
DIRASAT_LABEL = (("وجه الاتفاق:", r"(?<!\w)[وف]?[اأإ]?وجه\s+الاتفاق\s*:"),
                 ("وجه الاختلاف:", r"(?<!\w)[وف]?[اأإ]?وجه\s+(?:الاختلاف|الافتراق)\s*:"),
                 ("التقويم:", r"(?<!\w)[وف]?التقويم\s*:"))
TAHUN_TERBIT = re.compile(r"(?<!\d)(1[3-4]\d\d|19\d\d|20\d\d)(?!\d)\s*(م|هـ?)(?![ء-ي])")


def _label_dirasat(teks):
    """Label utuh dan isinya sampai label berikutnya. Tanda baca/angka saja bukan pembahasan;
    teks label berikutnya tidak boleh menjadi isi label yang masih kosong."""
    semua = sorted((m.start(), m.end(), i) for i, (_, pola) in enumerate(DIRASAT_LABEL)
                   for m in re.finditer(pola, teks))
    ada, terisi = [False] * len(DIRASAT_LABEL), [False] * len(DIRASAT_LABEL)
    for (_, akhir, i), (batas, _, _) in zip(semua, semua[1:] + [(len(teks), 0, 0)]):
        ada[i] = True
        terisi[i] |= bool(re.search(r"[^\W\d_]", teks[akhir:batas]))
    return ada, terisi


def periksa_dirasat(blok, catatan):
    """Perhatian tiap studi di bagian berjudul «الدراسات السابقة» (judul tingkat apa pun, harakat diabaikan) sampai
    judul setingkat atau lebih tinggi. Studi = paragraf yang bercatatan kaki di luar Shamela (<<luar…>>), memuat salah
    satu label, atau menyebut tahun terbit («…م»/«…هـ»); pengantar dan الإضافة العلمية tidak dinilai. Satu perhatian per
    studi, berisi semua kekurangannya: label «وجه الاتفاق:»/«وجه الاختلاف:»/«التقويم:» yang hilang atau kosong, PDF yang tidak dibaca (tanpa
    <<luar|berkas.pdf|hal>>), dan tahun terbit yang lebih dulu dari studi sebelumnya. Tahun terbit = tahun terakhir
    sebelum catatan kaki pertama dan label pertama (tahun di judul studi, mis. «رؤية 2030م», ada di depannya).
    Paragraf yang diawali «الإضافة العلمية» bukan studi walau menyebut tahun."""
    hasil, bagian, tahun_lalu = [], None, None
    for b in blok:
        if b["k"] in TINGKAT_JUDUL:
            if bagian is not None and TINGKAT_JUDUL[b["k"]] <= bagian:
                bagian = None
            if bagian is None and DIRASAT in norma.HARAKAT.sub("", b.get("judul", "")):
                bagian, tahun_lalu = TINGKAT_JUDUL[b["k"]], None
            continue
        if bagian is None or b["k"] != "P":
            continue
        fn = [catatan[r["fn"]] for r in b["runs"] if "fn" in r]
        teks = norma.HARAKAT.sub("", "".join(r.get("t", "") for r in b["runs"])).translate(ANGKA_LATIN)
        if re.match(r"\W*و?(?:الإضافة العلمية|إضافة البحث)", teks):
            continue
        # data studi = sebelum catatan kaki pertama dan sebelum label pertama; tahun terbit = tahun terakhirnya
        data = norma.HARAKAT.sub("", "".join(r.get("t", "") for r in itertools.takewhile(lambda r: "fn" not in r, b["runs"])))
        data = data.translate(ANGKA_LATIN)
        data = data[:min([m.start() for _, pola in DIRASAT_LABEL for m in [re.search(pola, data)] if m] + [len(data)])]
        label, terisi = _label_dirasat(teks)
        tahun_semua = TAHUN_TERBIT.findall(data)
        if not (any(c["luar"] or c["pdf"] for c in fn) or any(label) or tahun_semua):
            continue
        kurang = [(f"«{nama}» masih kosong" if ada else f"belum ada «{nama}»")
                  for (nama, _), ada, isi in zip(DIRASAT_LABEL, label, terisi) if not isi]
        if kurang:
            kurang[-1] += " (satu studi satu paragraf: label dicari di paragraf ini)"
        isi_fn = " ".join(r.get("t", "") for c in fn for r in c["runs"])
        if not any(c["pdf"] for c in fn):
            kurang.append("hanya dari ringkasan («اطلعت على ملخصه»): sebut di laporan akhir" if "اطلعت على ملخص" in isi_fn else
                          "PDF-nya belum dibaca: simpan PDF di folder bahts lalu rujuk <<luar|berkas.pdf|hal>>; PDF memang "
                          "tidak bisa didapat → tulis «اطلعت على ملخصه» di catatan kakinya dan sebut di laporan akhir")
        if tahun_semua:  # tahun hijriah dibandingkan sebagai masehi (kira-kira; cukup untuk urutan)
            angka, akhiran = tahun_semua[-1]
            tahun = int(angka) if akhiran == "م" else round(int(angka) * 0.970224 + 621.5643)
            if tahun_lalu and tahun < tahun_lalu[0]:
                kurang.append(f"tahun {angka}{akhiran} lebih dulu daripada studi sebelumnya ({tahun_lalu[1]}): "
                              f"urutkan dari yang terlama")
            else:
                tahun_lalu = (tahun, angka + akhiran)
        if kurang:
            hasil.append(f"baris {b['n']}: {DIRASAT}: " + "; ".join(kurang))
    return hasil


# Isi المقدمة menurut أبو سليمان، كتابة البحث العلمي، ص196-197, sembilan butir, dengan nama butir kitab itu (dikenali
# lewat kata yang biasa dipakai di judul atau paragraf المقدمة). «الآفاق» butir 4 adalah sisi penelitian lain di luar
# yang dibahas, bukan batas penelitian ini (ص197). Hanya untuk رسالة/بحث تكميلي (@jenis):
# بحث صفي mengikuti خطة dosen (AGENTS.md: «خطة dosen menyebut isi المقدمة → sub-judul المقدمة ikut itu»).
MUQADDIMAH = (
    ("تحديد موضوع البحث", r"موضوع|مشكل|إشكال|تساؤل|أسئل[ةه]"),
    ("قيمة البحث وأهميته", r"أهمي|قيم[ةه]"),
    ("أسباب الاختيار", r"أسباب|سبب|دوافع|بواعث|دواعي"),
    ("آفاق البحث الأخرى", r"آفاق|(?:جوانب|مجالات|أبعاد)\s+أخرى"),
    ("طرق الوصول إلى النتائج", r"إجراءات|طريق[ةه] البحث|طرق البحث|خطوات البحث|طريقتي"),
    ("المنهج", r"منهج"),
    ("المصطلحات", r"مصطلح|تعريف"),
    ("الدراسات السابقة", r"الدراسات السابق|دراسات سابق"),
    ("التقسيمات", r"خط[ةهت]|تقسيم|هيكل|مباحث|فصول"),
)
JENIS_RISALAH = re.compile(r"رسال[ةه]|تكميلي|ماجستير|دكتوراه|أطروح")


def _bagian(blok, kata):
    """(baris judul #K/#F bernama `kata` — «#K المقدمة»، «#K مقدمة البحث»، «#F الفصل الأول: المقدمة»، «#F الفصل الخامس:
    الخاتمة والتوصيات» —, teks judul dan paragrafnya sampai #K/#F berikutnya), atau None. Kata pertama judul (sesudah
    «…:») harus kata itu sendiri: «المقدمات اللغوية» dan «الخاتم في اللغة» adalah bab isi."""
    pola = re.compile(rf"(?:ال)?{kata}[ةه](?:\s+(?:البحث|الدراس[ةه]|الرسال[ةه]))?"
                      r"(?:\s+و(?:التوصيات|النتائج))*(?:\s*[:：،–-].*)?")
    for i, b in enumerate(blok):
        nama = norma.HARAKAT.sub("", b.get("judul", "")).strip()
        nama = re.sub(r"^(?:الفصل|الباب|المبحث)\s+[^:：]+[:：]\s*", "", nama)
        if b["k"] in JUDUL_BAB and pola.fullmatch(nama):
            isi = []
            for x in blok[i + 1:]:
                if x["k"] in BATAS_BAB:
                    break
                isi.append(x.get("judul") or "".join(r.get("t", "") for r in x.get("runs", [])))
            return b["n"], norma.HARAKAT.sub("", "\n".join(isi))
    return None


def periksa_muqaddimah(blok, jenis):
    """Satu perhatian kalau المقدمة رسالة/بحث تكميلي tidak menyebut salah satu isi MUQADDIMAH (judul atau paragrafnya)."""
    if not JENIS_RISALAH.search(norma.HARAKAT.sub("", jenis or "")):
        return []
    m = _bagian(blok, "مقدم")
    if not m or not m[1].strip():  # tanpa المقدمة, atau masih kosong (sudah jadi perhatian «masih kosong»)
        return []
    teks_m = m[1].translate(norma.SAMA_TABEL)
    kurang = [nama for nama, pola in MUQADDIMAH if not re.search(pola.translate(norma.SAMA_TABEL), teks_m)]
    if not kurang:
        return []
    return [f"baris {m[0]}: المقدمة belum menyebut: {'، '.join(kurang)} (isi المقدمة رسالة menurut أبو سليمان، كتابة البحث "
            f"العلمي، ص196-197); tulis yang diminta خطة dosen, yang tidak diminta diterima («terima <kode> <alasan>») dan disebut di laporan akhir"]


def periksa_khatimah(blok):
    """Perhatian kalau الخاتمة berisi tetapi tidak menyebut hasil penelitian: الخاتمة «تعلن فيها الأحكام، وتقرر النتائج»
    (أبو سليمان، كتابة البحث العلمي، ص198). التوصيات tidak diminta: kitab itu menyebutnya «أحيانًا»."""
    m = _bagian(blok, "خاتم")  # hasil penelitian: «النتائج»، «تبين لي»، «توصلت»، «خلاصة»
    if not m or not m[1].strip() or re.search(
            r"نتائج|نتيج[ةه]|توصل|تبين|(?<![ء-ي])[وف]?خلص(?:ت|نا|وا)?(?![ء-ي])|خلاص[ةه]", m[1]):
        return []
    return [f"baris {m[0]}: الخاتمة belum menyebut النتائج: tulis hasil penelitian ini («أهم النتائج: …») "
            f"(أبو سليمان، كتابة البحث العلمي، ص198); التوصيات tidak wajib"]


MULAKHAS_KATA = 300  # «لا يتجاوز الثلاثمائة كلمة» (أبو سليمان، كتابة البحث العلمي، ص225)


def panjang_mulakhas(blok):
    """Perhatian tiap «#K الملخص…» yang lebih dari MULAKHAS_KATA kata sampai #K/#F/#R berikutnya. Kata Arab (paragraf)
    dan kata Latin (#L, Abstract) dihitung sendiri-sendiri: ringkasan bahasa asing di bawah judul yang sama dinilai
    terpisah. Catatan kaki tidak dihitung."""
    hasil = []
    for i, b in enumerate(blok):
        if b["k"] != "K" or not MULAKHAS.match(norma.HARAKAT.sub("", b["judul"])):
            continue
        jumlah = {"العربية": 0, "اللاتينية": 0}
        for x in itertools.takewhile(lambda x: x["k"] not in BATAS_BAB, blok[i + 1:]):
            teks = "".join(r.get("t") or "" for r in x.get("runs", ()))
            if x["k"] == "L":
                jumlah["اللاتينية"] += len(re.findall(r"[A-Za-z]+", teks))
            else:
                jumlah["العربية"] += len(re.findall(r"[ء-ي]+", norma.HARAKAT.sub("", teks)))
        for bahasa, n in jumlah.items():
            if n > MULAKHAS_KATA:
                hasil.append(f"baris {b['n']}: «{b['judul'][:30]}» {n} kata ({bahasa}): paling banyak {MULAKHAS_KATA} kata, "
                             f"berisi pentingnya, fokus, susunan, dan metode bahts (أبو سليمان، كتابة البحث العلمي، ص225)")
    return hasil


# Pendapat penulis tanpa kata ganti orang pertama (أبو سليمان، كتابة البحث العلمي، ص193): kata utuh, boleh berawalan و/ف.
# «قلت» dan «أرجح» kitab itu tidak dicari: di 18 naskah nyata semuanya bukan suara penulis («قَلَّت غلتها»، «مفسدة أرجح»)
KATA_GANTI = re.compile(r"(?<![ء-ي])[وف]?(?:أقول|قلنا|نرجح)(?![ء-ي])")


def kata_ganti_penulis(blok):
    """Perhatian tiap paragraf matan (#P) yang memuat KATA_GANTI di luar tanda petik; ayat {Q:}, catatan kaki, dan paragraf
    ber-{H:} (riwayat «قلنا: يا رسول الله») tidak dibaca. Satu kalimat untuk semua paragraf (gabung_kembar menjadikannya
    satu baris «baris n, m: …»)."""
    hasil = []
    for b in blok:
        if b["k"] != "P" or any(str(r.get("bm", "")).startswith("h_") for r in b["runs"]):
            continue
        teks = norma.HARAKAT.sub("", "".join(r.get("t") or "" for r in b["runs"] if not r.get("q")))
        if KATA_GANTI.search(luar_petik(teks)):
            hasil.append(f"baris {b['n']}: kata ganti orang pertama («أقول»، «قلنا»، «نرجح») di matan di luar "
                         f"kutipan: tulis pendapat penulis tak langsung («والراجح»، «ويظهر للباحث») "
                         f"(أبو سليمان، كتابة البحث العلمي، ص193)")
    return hasil
