# SPDX-License-Identifier: AGPL-3.0-or-later
"""Olah <bahts>/naskah.txt -> bahan JSON terpisah menurut jalur bahts/pekerjaan (untuk perakit Word)
+ verifikasi setiap rujukan ke kitab Shamela lokal. Dipanggil lewat bahts.py."""
import dataclasses, difflib, hashlib, io, json, math, os, re, time, unicodedata
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any, TypedDict

import norma
import produk
from berkas import sementara
from cek_seluruh import (KEPALA_PERHATIAN, RISET, kata_ganti_penulis, panjang_mulakhas, periksa_dirasat, periksa_khatimah,
                         periksa_muqaddimah, periksa_riset, porsi_kutipan)
from cek_ayat import ayat
from cek_rujukan import _padanan, kitab_tanpa_pustaka, pustaka_tak_dirujuk, rujukan_halaman
from cek_sumber import standar_baris
from cek_tautsiq import gelar
from dasar import (AD, ANGKA_LATIN, ANZHUR, BUKAN_RUJUKAN, HERE, HORMAT_CETAK, HURUF_LATIN, JUDUL_BAB, JUDUL_FIHRIS, JUDUL_ISI, LUAR,
                   MULAKHAS, MULAKHAS_ASING, MUQARRAR, SUBJUDUL, SURAH, TINGKAT_JUDUL, DICABUT, TandaRusak, akhir_catatan, baca_anzhur, daftar, perintah,
                   profil_format)
from laporan import gabung_kembar
from naskah import Pemeriksaan, urai

FORMAT = profil_format()  # huruf & ukuran tiap pedoman; dipilih dengan @format
TANDA_FORMAT = "Profil @format (mesin/format.json; bawaan imam_ayat16, kerangka bahts baru baku):\n" + "\n".join(
    f"  {nama:<24}{p['huruf']}, matan {p['matan']}, catatan {p['catatan']}, ayat {p.get('ayat', p['matan'])}, "
    f"judul {p['judul']}, spasi {p.get('spasi', 1)}, "
    f"{'ulang/hal' if p['catatan_ulang_tiap_halaman'] else 'bersambung'}"
    for nama, p in FORMAT.items())
_TANDA_DOK = HERE.parent / "dok" / "tanda.md"
TANDA = (_TANDA_DOK.read_text(encoding="utf8").rstrip() if _TANDA_DOK.is_file() else "") + "\n\n" + TANDA_FORMAT
# Kunci profil yang boleh tidak ditulis di format.json: nilai bawaannya, atau (IKUT_FORMAT) kunci lain yang nilainya dipakai.
# rakit.ps1 tidak punya bawaan sendiri: ia membaca profil yang sudah lengkap (format_cetak)
BAWAAN_FORMAT = {"latin": 12, "spasi": 1, "mulakhas_berjarak": False, "jarak_paragraf": 0, "jarak_judul": 0, "tepi_kanan": 3.5,
                 "jarak_kepala": 1.25, "jarak_sebelum_sub": 6, "garis_catatan": 4.5, "awal_alinea": 0.8}
IKUT_FORMAT = {"judul_sub": "judul", "ayat": "matan", "huruf_judul": "huruf", "spasi_mulakhas": "spasi", "ukuran_pustaka": "matan",
               "ukuran_kepala": "catatan"}
SAMARAN = {"talib": "محمد بن فلان الفلاني", "thalibah": "فلانة بنت فلان الفلانية", "nim": "٤٤٦٠٠٠٠٠٠"}
SAMPUL = {"qism": ("judul", "nama"), "mahad": ("judul", "jenis", "nama", "nim", "fasl"), "tengah": ("judul", "nama", "qism")}
LEMBAGA_TENGAH = "معهد العلوم الإسلامية والعربية في إندونيسيا"  # baris pertama sampul tengah (model خطة dosen المعهد)
HALAMAN_BARU = ("B", "M")  # judul yang bisa dibuat mulai halaman baru lewat @halaman_baru; K dan F selalu
TANPA = ("ayat", "hadits", "maudhuat", "pustaka")  # فهرس dan المصادر yang boleh dibuang lewat @tanpa (bagian_akhir)
TANPA_CETAK = ("anzhur",)
MUQADDIMAH = "المقدمة"  # judul persis awal halaman isi: HALAMAN_ISI dihitung dari sini, dan @nomor: mukadimah mulai ١ di sini
ANGKA = ("hindi", "latin")
TIMPA = {"catatan_kaki": ("catatan_ulang_tiap_halaman", {"bersambung": False, "ulang": True}),
         "spasi": ("spasi", {"1": 1, "1.5": 1.5})}
GAYA = {"kepala": ("klasik", "-", "kotak", "bagian"),
        "fihris_ayat": ("terbuka", "tabel", "surah", "baris_surah"),
        "fihris_hadits": ("terbuka", "tabel", "ringkas", "titik", "huruf"),
        "maudhuat": ("titik", "tabel"),
        "maudhuat_letak": ("akhir", "awal"),
        "pustaka_gaya": ("judul_tebal", "butir", "judul", "muallif"),
        "judul_kanan": ("-", "B", "M", "B, M"),
        "fihris": ("baru", "sambung"),
        "rujukan_ayat": ("catatan", "matan"),
        "logo": ("-", "berwarna"),
        "isyraf": ("atas", "bawah"),
        "judul_fasl": ("dua_baris", "-")}
PUSTAKA_JUDUL_DULU = ("judul_tebal", "butir")
# Batas bawaan @minimal_*: 0 = tidak dinilai. Halaman = seluruh PDF (sampul s.d. فهرس), aturan pemakai; jumlah kitab
# hanya dinilai kalau dosen menulis batasnya (mis. «@minimal_kitab: 20»)
MINIMAL = {"halaman": 25, "kitab": 0}
# perkiraan kasar kata per halaman isi pada huruf matan 18; angka pasti hanya dari Word
KATA_PER_HALAMAN_18 = 260
KUAT = re.compile(r"[^\W\d_]|[،؛؟]")  # huruf, atau tanda baca Arab (tanda teks Arab)
# tautan/DOI di teks Arab: angkanya tetap 0-9 (hindi) dan rakit.ps1 mencetaknya kiri-ke-kanan apa adanya (bahan "tautan"),
# karena Word (angka konteks) mencetak «10.21608» di teks kanan-ke-kiri sebagai «١٠,٢١٦٠٨». Tanda baca penutup kalimat
# sesudahnya («….» «،» «)») dan kata Arab yang menempel («…/1234وانظر», huruf/harakat/tanda baca ؀-ۿ) bukan bagian
# tautan. Pola ini juga dipakai .NET (rakit.ps1): jangan pakai sintaks khusus Python
HURUF_TAUTAN = r"[^\s؀-ۿ«»()\[\]]"
TAUTAN = re.compile(rf"(?:https?://|www\.|doi\.org/|(?<![\w.])10\.[0-9]{{4,}}/)(?:{HURUF_TAUTAN}|\({HURUF_TAUTAN}*\))+(?<![.,:])")
# rentang berhuruf Latin di teks Arab (bahan "latin"): rakit.ps1 mencetaknya Times New Roman dengan ukuran sebanding.
# Tautan/DOI utuh; selain itu mulai di huruf Latin (atau angka yang menempel di depannya: «3G») dan berakhir di huruf
# Latin, angka, «%», atau kurung (biasa/siku) yang dibuka di dalam rentang itu («Islamic Banking (IB)»). Spasi dan tanda
# baca di antaranya ikut; yang di ujungnya («(», «.», «،») milik kalimat Arabnya, kecuali tanda petik yang menempel di
# hurufnya: pembuka di depan («“Essay») dan penutup/apostrof di belakang («Coppens’», «Essay”»). Tanda yang lepas dari
# rentangnya ditata Word kanan-ke-kiri: di catatan kaki rentang Latin dipecah, potongannya tertukar («Société … al-…»),
# dan tanda petik pindah ke sisi lain. Dipakai .NET juga: jangan pakai sintaks khusus Python
_L = HURUF_LATIN + "ʾʿʼ"  # ʿayn dan hamzah transliterasi
_TENGAH = r" ,.;:&'’‘“”\"/%–—…!_=?#~@+-"
# di ujung hanya petik tipografis: petik lurus «"»/«'» di tepi bisa milik kutipan Arab («قال: "IFRS 9 هو…"»)
_PETIK_BUKA, _PETIK_TUTUP = "“‘", "”’"
LATIN = re.compile(rf"{TAUTAN.pattern}|[{_PETIK_BUKA}]*(?:(?<![0-9])[0-9]+(?=[{_L}]))?[{_L}]"
                   rf"(?:[{_TENGAH}]*(?:[{_L}0-9%]|\([{_L}0-9{_TENGAH}]*\)|\[[{_L}0-9{_TENGAH}]*\]))*[{_PETIK_TUTUP}]*")


def galat_mesin(e: BaseException) -> str:
    return f"GALAT MESIN ({type(e).__name__}: {e}) — bukan salah naskah; laporkan barisnya ke pengurus mesin bahts"


def hindi(s: str) -> str:
    """Angka 0-9 -> ٠-٩, kecuali angka yang huruf atau tanda baca Arab terdekat sebelumnya (atau sesudahnya, kalau tidak
    ada) huruf Latin: judul berbahasa Latin tetap 0-9; «مجلة X، 2020» tetap ٢٠٢٠. Angka di dalam tautan/DOI (TAUTAN) selalu
    0-9, juga DOI tanpa huruf di depannya («انظر: 10.1016/…»). Satu lintasan linear."""
    keluar, pos, terakhir = [], 0, ""
    tautan = iter([t.span() for t in TAUTAN.finditer(s)] + [(len(s) + 1, len(s) + 1)])
    t = next(tautan)
    for m in re.finditer(r"[0-9]+", s):
        while t[1] <= m.start():
            t = next(tautan)
        keluar.append(s[pos:m.start()])
        for k in KUAT.finditer(s, pos, m.start()):
            terakhir = k.group()
        k = next(KUAT.finditer(s, m.end()), None)
        c = terakhir or (k.group() if k else "")
        latin = t[0] <= m.start() or re.match(f"[{HURUF_LATIN}]", c)
        keluar.append(m.group() if latin else m.group().translate(AD))
        pos = m.end()
    keluar.append(s[pos:])
    return "".join(keluar)


GABUNG_PARUH = re.compile(r"\s*\.\.\.~\s*")  # «...~» di #V: dua paruh bait berbagi satu kata, disambung sebelum dicek dan dicetak
BUKTI_SID = re.compile(r"<<(\d+)\|")


def kitab_dirujuk(folder: str | os.PathLike[str]) -> list[str]:
    """Nomor kitab Shamela dari satu pembacaan naskah, urut kemunculan pertama.
    Dipakai `ambil <folder>` untuk mengunduh kitab yang dirujuk."""
    teks = (Path(folder) / "naskah.txt").read_text(encoding="utf-8-sig")
    return list(dict.fromkeys(BUKTI_SID.findall(teks)))


AWAL_BAGIAN = re.compile(rf"^(?:\*\*)?(?:#[{''.join(TINGKAT_JUDUL)}](?![^\s])|القول|الرأي|المذهب)")


def kata(runs: Iterable[Mapping[str, Any]]) -> int:
    """Jumlah kata Arab di runs naskah (untuk perkiraan jumlah halaman)."""
    return sum(len(re.findall(r"[؀-ۿ]+", r.get("t") or "")) for r in runs)


def sumber_tertimpa(folder: Path, berkas: str, sumber: Iterable[str], laporan: str = produk.LAPORAN) -> list[str]:
    """Nama bahan pemakai yang bertabrakan dengan nama hasil akhir, juga sesudah `potong` mengganti @berkas."""
    tujuan = {(folder / nama).resolve().as_posix().casefold()
              for nama in (produk.docx(berkas), produk.pdf(berkas), produk.khulasah(berkas), laporan)}
    return [nama for nama in dict.fromkeys(sumber)
            if (folder / nama.strip()).resolve().as_posix().casefold() in tujuan]


def potong(d: "BahanRakit", fasl: str) -> str:
    """`rakit <folder> --fasl n` (atau a-b): bahan rakit `d` (hasil utama, seluruh naskah sudah dicek) dipangkas jadi
    #F ke-n saja, untuk dosen yang meminta bahts dikumpulkan bertahap per فصل. Bentuknya mengikuti potongan yang dulu
    diterima dosen (tiap potongan dulu naskah sendiri): sampul hanya di potongan yang memuat #F pertama (bersama yang
    sebelumnya, mis. المقدمة); المصادر dan الفهارس hanya di potongan yang memuat #F terakhir (bersama yang sesudahnya,
    mis. الخاتمة), dan فهرسnya hanya berisi isi potongan itu; nomor halaman tiap potongan mulai ١.
    Kembalikan label potongan (mis. «المقدمة والفصل الأول»), yang juga ditambahkan ke nama berkas hasil."""
    dari, sampai = produk.rentang_fasl(fasl)
    blok = d["blok"]
    awal_f = [i for i, b in enumerate(blok) if b["k"] == "F"]
    if sampai > len(awal_f):
        raise TandaRusak(f"--fasl {fasl}: naskah ini hanya punya {len(awal_f)} #F")
    mulai = 0 if dari == 1 else awal_f[dari - 1]
    akhir = len(blok) if sampai == len(awal_f) else awal_f[sampai]
    d["blok"] = blok = blok[mulai:akhir]
    meta = d["meta"]
    label = [b["judul"].split(":")[0].strip() for b in blok if b["k"] in JUDUL_BAB]
    label = label[0] + "".join(" و" + x for x in label[1:])
    meta["berkas"] = produk.nama_potongan(meta["berkas"], label, fasl)
    if dari > 1:  # sampul dan halaman bernomor huruf (@nomor) hanya di potongan pertama
        meta["tanpa_sampul"] = True
        meta.pop("nomor", None)
    if sampai < len(awal_f):  # المصادر, الفهارس, dan halaman penutup (@tamma) hanya di potongan terakhir
        meta["tanpa"] = ", ".join(TANPA)
        meta.pop("tamma", None)

    def runs(rr):
        return [r for x in rr for r in x["runs"]]
    fn = {r["fn"] for r in runs(blok) if "fn" in r}
    di_sini = runs(blok) + runs(c for i, c in enumerate(d["catatan"]) if i in fn)
    bm = {r["bm"] for r in di_sini if "bm" in r}
    luar = [r["pg"] for r in di_sini if "pg" in r and r["pg"] not in bm]
    if luar:
        if luar[0].startswith("a_"):
            raise TandaRusak(f"--fasl {fasl}: catatan kaki {{P:{luar[0][2:]}}} menunjuk {{A:{luar[0][2:]}}} di luar potongan "
                             f"ini, jadi nomor halamannya tidak ada di sini: sebut bagiannya dengan kata (mis. «انظر: "
                             f"المبحث الثاني من الفصل الأول») di catatan kaki itu")
        raise TandaRusak(f"--fasl {fasl}: catatan kaki {{P:{luar[0][2:]}}} (سبق تخريجه) menunjuk hadits yang ditakhrij di "
                         f"luar potongan ini, jadi nomor halamannya tidak ada di sini: ganti catatan kaki itu dengan "
                         f"takhrij lengkapnya")
    d["ayat"] = [a for a in d["ayat"] if a["k"] in bm]
    hadits = []
    for h in d["hadits"]:
        ks = [k for k in [h["k"], *h.get("lagi", [])] if k in bm]
        if ks:  # {H:} di potongan lain, {H2:} di sini: halaman di فهرس hanya yang di sini
            hadits.append({**h, "k": ks[0], "lagi": ks[1:]})
    d["hadits"] = hadits
    d["cetak"] = rencana_cetak(d)
    return label


class BahanRakit(TypedDict):
    """Struktur JSON bahan rakit yang ditulis `tulis_bahan` dan dibaca `rakit.ps1`."""
    meta: dict[str, Any]
    format: dict[str, Any]
    blok: list[dict[str, Any]]
    catatan: list[dict[str, Any]]
    ayat: list[dict[str, Any]]
    hadits: list[dict[str, Any]]
    pustaka: list[str]
    quran: bool
    tautan: str
    latin: str
    sumber: dict[str, Any]
    cetak: dict[str, Any]


@dataclasses.dataclass
class HasilCek:
    """Hasil `periksa` atas satu naskah. Tidak ada yang ditulis ke berkas: bahan ditulis `tulis_bahan`, laporan dicetak
    `cetak` atau ditulis `rakit`."""
    ctx: Pemeriksaan  # putusan (galat, perhatian, diterima, tertolak) dan isi naskah yang terurai
    bahan: BahanRakit  # bahan rakit (_bahan)
    laporan: list[str]  # baris laporan `cek`
    sidik_naskah: str  # SHA-256 naskah.txt
    sidik_cetak: str  # SHA-256 bagian bahan yang tercetak (sidik_cetak)
    tanpa_bukti: list[str]  # awal teks tiap catatan kaki tanpa bukti (_tanpa_bukti)


def urai_struktur(folder: str | os.PathLike[str]) -> Pemeriksaan:
    """Urai struktur naskah (meta, blok, penunjuk, pustaka_baris, ayat_idx, ayat_matan) tanpa menjalankan pemeriksaan
    Shamela/PDF/naql/riset: dipakai `bukti` dan `pustaka` agar selesai dalam milidetik."""
    folder = Path(folder)
    _, baris = _baca_naskah(folder)
    ctx = Pemeriksaan(folder=folder, meta={"berkas": folder.name}, verifikasi=False)
    _urai_baris(ctx, baris)
    _terapkan_model_gaya(ctx)
    _angka_cetak(ctx)
    return ctx


def periksa(folder: str | os.PathLike[str]) -> HasilCek:
    """Urai dan periksa naskah di `folder`. Kembalikan HasilCek.
    Tahapannya urut; urutan itu juga urutan galat dan perhatian di laporan."""
    folder = Path(folder)
    naskah, baris = _baca_naskah(folder)
    ctx = Pemeriksaan(folder=folder, meta={"berkas": folder.name})
    _urai_baris(ctx, baris)
    _cek_sesudah_naskah(ctx)
    _terapkan_model_gaya(ctx)
    _cek_bentuk(ctx)
    _cek_minimal_rusak(ctx)
    quran = _urutkan_fihris(ctx)
    _cek_jumlah_kitab(ctx, quran)
    _cek_kitab_pustaka(ctx)
    n_matan, n_fn = _hitung_kata(ctx)
    _cek_sampul(ctx)
    sumber = _cek_bahan_sumber(ctx, naskah)
    _cek_tata_letak(ctx)
    _malahiq(ctx)
    profil = _profil(ctx)
    _angka_cetak(ctx)
    sidik_naskah = hashlib.sha256(naskah).hexdigest()
    d = _bahan(ctx, _bait_syair(ctx.blok), profil, quran, sumber)
    _cek_jumlah_halaman(ctx, d)
    # jumlah di ringkasan = baris yang dicetak; yang diterima di riset.txt tidak dihitung (laporannya terpisah)
    ctx.perhatian, ctx.diterima, ctx.kode = periksa_riset(folder, baris, gabung_kembar(ctx.perhatian))
    sidik_isi = sidik_cetak(d)
    tanpa_bukti = _tanpa_bukti(ctx)
    return HasilCek(ctx, d, _laporan(ctx, n_matan, n_fn, tanpa_bukti, sidik_naskah, sidik_isi), sidik_naskah, sidik_isi,
                    tanpa_bukti)


def _baca_naskah(folder: Path) -> tuple[bytes, list[tuple[int, str]]]:
    """Isi naskah.txt (bytes) dan baris-barisnya yang tidak kosong: [(nomor baris, teks)]."""
    try:
        naskah = (folder / "naskah.txt").read_bytes()
        baris = [(n, x.rstrip("\n")) for n, x in enumerate(io.StringIO(naskah.decode("utf-8-sig"), newline=None), 1) if x.strip()]
    except UnicodeDecodeError:
        raise SystemExit(f"{folder.name}/naskah.txt bukan UTF-8: " + (
            "buka di Notepad, File > Save As, pilih Encoding «UTF-8», simpan" if os.name == "nt" else
            "simpan ulang sebagai UTF-8 di editormu (atau dari terminal, mis. untuk UTF-16: "
            "iconv -f UTF-16 -t UTF-8 naskah.txt > naskah8.txt, lalu ganti naskah.txt dengan naskah8.txt)")
            + ", lalu ulangi `cek`.") from None
    return naskah, baris


GAMBAR = (".png", ".jpg", ".jpeg")  # yang dimasukkan Word apa adanya


PNG_AKHIR = b"\x00\x00\x00\x00IEND\xaeB`\x82"  # potongan IEND: penutup tiap PNG utuh


def ukuran_gambar(p):
    """(lebar, tinggi) piksel PNG/JPEG dari kepala berkasnya; None kalau bukan gambar yang terbaca, berdimensi nol,
    atau terpotong (PNG tanpa potongan IEND, JPEG tanpa penanda akhir FFD9 sesudah kepalanya). Tanpa pustaka gambar:
    putusan `cek` sama di semua komputer, dan Word gagal di gambar terpotong dengan pesan yang tidak menunjuk berkasnya."""
    data = p.read_bytes()
    ukuran = None
    # byte sesudah IEND (sisa penyunting gambar) tetap PNG utuh: IEND + CRC-nya cukup ada sesudah IHDR
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" and PNG_AKHIR in data[33:]:
        ukuran = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    elif data[:2] == b"\xff\xd8":
        i = 2
        while i < len(data) and data[i] == 0xFF:
            while i < len(data) and data[i] == 0xFF:  # ITU-T T.81: byte pengisi 0xFF boleh berderet sebelum penanda
                i += 1
            if i >= len(data):
                break
            tanda = data[i]
            if tanda in (0x00, 0xD9):
                break
            if tanda == 0x01 or 0xD0 <= tanda <= 0xD8:  # penanda berdiri sendiri tanpa panjang
                i += 1
                continue
            if i + 3 > len(data):
                break
            panjang = int.from_bytes(data[i + 1:i + 3], "big")
            if panjang < 2 or i + 1 + panjang > len(data):
                break
            if 0xC0 <= tanda <= 0xCF and tanda not in (0xC4, 0xC8, 0xCC):  # SOFn: panjang(2) + presisi(1) + tinggi(2) + lebar(2)
                if panjang >= 7 and data.rfind(b"\xff\xd9") >= i + 1 + panjang:
                    ukuran = int.from_bytes(data[i + 6:i + 8], "big"), int.from_bytes(data[i + 4:i + 6], "big")
                break
            i += 1 + panjang
    return ukuran if ukuran and all(ukuran) else None


KETERANGAN_RUSAK = re.compile(r"\[\^|<<|\{")  # catatan kaki, bukti, {Q:/{H:/{E: di keterangan #G/#D/#L/#P
KETERANGAN_RUSAK_TEBAL = re.compile(r"\[\^|<<|\{|\*\*")  # juga ** di judul #K..#R dan judul kotak #T


def _baris_gambar(ctx, n, k, t):
    """«#G berkas | keterangan»: gambar dari folder bahts. Isi berkasnya ikut sidik cetak (PNG baru = PDF usang)."""
    berkas, _, ket = t.partition("|")
    berkas, ket = berkas.strip(), ket.strip()
    if not ctx.verifikasi:
        ctx.blok.append({"k": "G", "berkas": berkas, "runs": [{"t": ket}] if ket else [], "n": n})
        return
    folder = ctx.folder.resolve()
    p = (folder / berkas).resolve()
    salah = None
    if p.suffix.lower() not in GAMBAR:
        salah = f"«{berkas}» bukan PNG/JPG"
    elif not p.is_relative_to(folder):
        salah = f"«{berkas}» di luar folder {folder.name}: salin gambarnya ke sana, lalu tulis namanya saja"
    elif not p.is_file():
        salah = f"«{berkas}» tidak ada di folder {folder.name}"
    elif not (ukuran := ukuran_gambar(p)):
        salah = f"«{berkas}» bukan PNG/JPG yang terbaca (berkas rusak, atau isinya format lain)"
    elif KETERANGAN_RUSAK.search(ket):
        salah = "keterangan gambar tidak boleh memuat catatan kaki, bukti, atau tanda {Q:/{H: — tulis rujukannya di paragraf sesudahnya"
    if salah:  # barisnya tetap isi bagian itu (bukan «bagian kosong»); GAGAL menghentikan rakit
        ctx.galat.append(f"#G {salah}")
        ctx.blok.append({"k": "P", "runs": [], "n": n})
        return
    w, h = ukuran
    ctx.blok.append({"k": "G", "berkas": str(p), "rasio": h / w, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                     "runs": [{"t": ket}] if ket else [], "n": n})


def _pisah_sel(t):
    """Pecah baris #J pada « | » di luar catatan kaki [^…] (supaya bukti ber-«|» tidak membelah sel)."""
    sel, awal, i, n = [], 0, 0, len(t)
    while i < n:
        if t.startswith("[^", i):
            i = akhir_catatan(t, i + 2) + 1
            continue
        if t.startswith(" | ", i):
            sel.append(t[awal:i].strip())
            i += 3
            awal = i
            continue
        i += 1
    sel.append(t[awal:].strip())
    return sel


def _baris_tabel(ctx, n, k, t):
    """«#J sel | sel»: tiap sel diurai seperti paragraf (catatan kaki dan kutipannya dicek per sel). Baris #J sesudah
    baris #J (tanpa judul atau paragraf di antaranya) = tabel yang sama, jadi jumlah selnya harus sama."""
    try:
        sel = _pisah_sel(t)
    except TandaRusak as e:
        ctx.galat.append(f"{e} :: #J {t[:40]}")
        return
    if len(sel) == 1 and (m := KETERANGAN_TABEL.match(sel[0])):
        _keterangan_tabel(ctx, n, m)
        return
    if len(sel) < 2 or not all(sel):
        ctx.galat.append(f"#J butuh paling sedikit dua sel berisi, dipisah « | » (atau «#J جدول: …» / «#J المصدر: …») "
                         f":: #J {t[:40]}")
        return
    sebelum = ctx.blok[-1] if ctx.blok else None
    if sebelum and sebelum["k"] == "J" and len(sebelum["sel"]) != len(sel):
        ctx.galat.append(f"tabel ini {len(sebelum['sel'])} kolom (baris {sebelum['n']}), "
                         f"baris ini {len(sel)} sel :: #J {t[:40]}")
        return
    isi = []
    for s in sel:
        runs = _urai_aman(ctx, s)
        if runs is None:
            return
        isi.append(runs)
    # runs = gabungan semua sel (untuk perkiraan halaman dan penghitung lain); rakit.ps1 memakai sel
    ctx.blok.append({"k": "J", "sel": isi, "runs": [r for s in isi for r in (*s, {"t": " "})], "n": n})


# Sel #J berisi angka saja: angka Arab-Hindi/Persia/Latin, pemisah desimal dan ribuan, %/٪, tanda +/−, rentang «-»,
# «/», «:», ×/÷/=, kurung, lambang mata uang, dan akhiran tahun هـ/م yang menempel pada angka (mis. «1442هـ/2021م», «12,5٪», «$300»)
ANGKA_SEL = re.compile(r"[\s\d٠-٩۰-۹.,،٫٬%٪‰+\-−–—/:×÷=()$€£¥₹﷼]*[\d٠-٩۰-۹][\s\d٠-٩۰-۹.,،٫٬%٪‰+\-−–—/:×÷=()$€£¥₹﷼]*")
TAHUN_SEL = re.compile(r"(?<=[\d٠-٩۰-۹])\s?(?:هـ|ه|م)(?![ء-ي])")


def sel_angka(blok):
    """{indeks blok #J: [nomor sel (0 = pertama)]} sel yang isinya angka saja (ANGKA_SEL); rakit.ps1 mencetaknya rata
    tengah, sel teks tetap rata kanan. Sel berisi tanda pisah saja («-», «—»: nilai kosong di kolom angka) ikut. Baris
    pertama tiap tabel = kepala (selalu rata tengah), jadi tidak ikut. Catatan kaki di sel tidak dihitung; sel berisi
    ayat, rumus, atau penanda lain = bukan angka."""
    hasil = {}
    for i, b in enumerate(blok):
        if b["k"] != "J" or i == 0 or blok[i - 1]["k"] != "J":
            continue
        c = [j for j, runs in enumerate(b["sel"])
             if all(set(r) <= {"t", "b"} for r in runs if "fn" not in r)
             and ((t := TAHUN_SEL.sub("", "".join(r["t"] for r in runs if "fn" not in r)).strip()) and t.strip("-−–—") == ""
                  or ANGKA_SEL.fullmatch(t))]
        if c:
            hasil[str(i)] = c
    return hasil


# «#J جدول: judul» tepat di atas baris pertama tabel, «#J المصدر: sumber» tepat di bawah baris terakhirnya: «يُوضع لكل
# جدول رَقْم وعنوان» dan sumbernya di bawahnya (أبو سليمان، كتابة البحث العلمي، ص219-220). Nomor «جدول (n):» urut naskah
KETERANGAN_TABEL = re.compile(r"(جدول|المصدر)\s*:\s*(\S.*)")
BLOK_KETERANGAN = {"جدول": "JT", "المصدر": "JS"}  # k blok: judul tabel (sebelum #J) dan sumbernya (sesudah #J)


def _keterangan_tabel(ctx, n, m):
    """Judul tabel bernomor (blok JT, tebal di tengah, tanpa catatan kaki) atau sumber tabel (blok JS, boleh bercatatan
    kaki); letaknya terhadap baris #J dinilai `_cek_tata_letak`."""
    runs = _urai_aman(ctx, m[2])
    if runs is None:
        return
    k = BLOK_KETERANGAN[m[1]]
    if k == "JT":
        if any("fn" in r for r in runs):
            ctx.galat.append(f"#J جدول: judul tabel tanpa catatan kaki: tulis sumbernya di «#J المصدر: …» :: {m[0][:40]}")
            return
        nomor = 1 + sum(b["k"] == "JT" for b in ctx.blok)
        runs = [{"t": f"جدول ({nomor}): ", "b": True}, *({**r, "b": True} if "t" in r else r for r in runs)]
    else:
        runs = [{"t": "المصدر: ", "b": True}, *runs]
    ctx.blok.append({"k": k, "runs": runs, "n": n})


def _baris_latin(ctx, n, k, t):
    """«#L teks»: tercetak apa adanya, kiri ke kanan; tanda naskah tidak diurai."""
    blok, galat, b = ctx.blok, ctx.galat, f"#{k} {t}"
    if KETERANGAN_RUSAK.search(t):
        galat.append(f"#L tidak boleh memuat catatan kaki, bukti, atau tanda {{Q:/{{H: :: {b[:40]}")
    m = re.fullmatch(r"\*\*([^*]+)\*\*", t.strip())  # «#L **Abstract**»: judul Latin tebal di tengah
    if m and not m[1].strip():
        galat.append(f"judul #L **…** kosong :: {b[:40]}")
    if m and blok and blok[-1]["k"] not in (*JUDUL_FIHRIS, "H"):  # judul Latin sesudah isi: halaman sendiri
        blok.append({"k": "H", "runs": [], "n": n})
    blok.append({"k": "L", "runs": [{"t": m[1].strip() if m else t}], "n": n, **({"tengah": True} if m else {})})


# «#T jenis | teks» kotak bergaris seperti kitab cetak lama (bentuk garis tiap jenis: rakit KOTAK di sisipan.ps1)
KOTAK = ("فائدة", "تنبيه", "تعريف", "خلاصة")


def _baris_kotak(ctx, n, k, t):
    """«#T jenis | teks» atau «#T jenis | judul | teks»: paragraf biasa di dalam bingkai (catatan kaki dan kutipannya
    dicek seperti paragraf). Tanpa judul, «jenis:» tebal mengawali teksnya; dengan judul, judul itu tebal di tengah
    bagian atas kotak."""
    try:
        bagian = _pisah_sel(t)
    except TandaRusak as e:
        ctx.galat.append(f"{e} :: #T {t[:40]}")
        return
    if len(bagian) not in (2, 3) or bagian[0] not in KOTAK or not all(bagian):
        ctx.galat.append(f"#T = kotak «#T jenis | teks» atau «#T jenis | judul | teks», jenis {'/'.join(KOTAK)}"
                         + ("" if " | " in t else f"; #T matan lama: {MUQARRAR}") + f" :: #T {t[:40]}")
        return
    jenis, *judul, teks = bagian
    if judul and KETERANGAN_RUSAK_TEBAL.search(judul[0]):
        ctx.galat.append(f"judul kotak #T tidak boleh memuat catatan kaki, bukti, tanda {{…}}, atau **: pindahkan ke "
                         f"teksnya :: #T {t[:40]}")
        return
    runs = _urai_aman(ctx, teks)
    if runs is not None:
        label = [] if judul else [{"t": f"{jenis}: ", "b": True}]
        ctx.blok.append({"k": "P", "runs": [*label, *runs], "n": n, "kotak": {"jenis": jenis, "judul": "".join(judul)}})


# «#- jenis teks» butir daftar bernomor; «#--»/«#---» = tingkat 2/3 di bawah butir sebelumnya. Label tiap jenis menurut
# nomornya; tartib = kata urutan tebal di awal butir (tanpa jorok gantung), yang lain «label-» di jorok gantung, diapit
# tab (sisipan.ps1 Tulis-Butir menaruh ujung label tepat sebelum awal teks)
_ABJAD = ("أ", "ب", "ج", "د", "هـ", "و", "ز", "ح", "ط", "ي", "ك", "ل", "م", "ن", "س", "ع", "ف", "ص", "ق", "ر", "ش", "ت",
          "ث", "خ", "ذ", "ض", "ظ", "غ")
_ALIF = ("أ", "ب", "ت", "ث", "ج", "ح", "خ", "د", "ذ", "ر", "ز", "س", "ش", "ص", "ض", "ط", "ظ", "ع", "غ", "ف", "ق", "ك",
         "ل", "م", "ن", "هـ", "و", "ي")
_TARTIB = ("أولًا", "ثانيًا", "ثالثًا", "رابعًا", "خامسًا", "سادسًا", "سابعًا", "ثامنًا", "تاسعًا", "عاشرًا", "حادي عشر",
           "ثاني عشر", "ثالث عشر", "رابع عشر", "خامس عشر", "سادس عشر", "سابع عشر", "ثامن عشر", "تاسع عشر", "عشرون")
DAFTAR = {"abjad": (_ABJAD, "-"), "alif": (_ALIF, "-"), "tartib": (_TARTIB, ":"), "raqm": (None, "-")}  # (urutan, penutup)


def _baris_daftar(ctx, n, k, t):
    """«#- jenis teks» (tingkat = jumlah «-», paling banyak 3): baris #- berturut-turut = satu daftar. Jenis wajib di
    butir pertama tiap tingkat di bawah induknya; butir sesudahnya boleh tanpa jenis (ikut saudaranya). Nomor mulai
    lagi tiap induk baru. Teksnya diurai dan dicek seperti paragraf."""
    tingkat, b = len(k), f"#{k} {t}"[:40]
    if k.strip("-") or tingkat > 3:
        ctx.galat.append(f"daftar paling banyak tiga tingkat: #- / #-- / #--- :: {b}")
        return
    jenis, _, sisa = t.partition(" ")
    if jenis not in DAFTAR:
        jenis, sisa = None, t
    saudara = []  # butir setingkat di bawah induk yang sama, dari yang terdekat
    for x in reversed(ctx.blok):
        d = x.get("daftar")
        if not d or d["tingkat"] < tingkat:
            break
        if d["tingkat"] == tingkat:
            saudara.append(d)
    lalu = ctx.blok[-1].get("daftar") if ctx.blok else None
    if tingkat > (lalu["tingkat"] if lalu else 0) + 1:
        ctx.galat.append(f"butir #{k} tanpa butir tingkat {tingkat - 1} tepat sebelumnya :: {b}")
        return
    if saudara and jenis and jenis != saudara[0]["jenis"]:
        ctx.galat.append(f"satu tingkat daftar satu jenis: butir sebelumnya «{saudara[0]['jenis']}» :: {b}")
        return
    jenis = jenis or (saudara[0]["jenis"] if saudara else None)
    urut, tutup = DAFTAR.get(jenis, ((), ""))
    nomor = len(saudara) + 1
    label = f"{nomor}{tutup}" if urut is None else urut[nomor - 1] + tutup if nomor <= len(urut) else None
    salah = (f"butir pertama tingkat ini butuh jenis: «#{k} {'/'.join(DAFTAR)} teks»" if not jenis
             else f"daftar {jenis} paling banyak {len(saudara)} butir: pakai raqm" if not label
             else f"butir #{k} butuh teks" if not sisa.strip() else None)
    if salah:
        ctx.galat.append(f"{salah} :: {b}")
        return
    assert label is not None
    runs = _urai_aman(ctx, sisa.strip())
    if runs is not None:
        gantung = jenis != "tartib"
        ctx.blok.append({"k": "P", "runs": [{"t": f"\t{label}\t" if gantung else label + " ", "b": not gantung}, *runs], "n": n,
                         "daftar": {"tingkat": tingkat, "jenis": jenis, "gantung": gantung}})


def _baris_bait(ctx, n, k, t):
    """«#V teks» (bait syair): paragraf biasa (boleh bercatatan kaki); kata yang dipecah «...~» dicek dan dicetak utuh,
    bukan sebagai dua bagian kutipan."""
    ctx.bait = True
    try:
        runs = _urai_aman(ctx, GABUNG_PARUH.sub("", t))
    finally:
        ctx.bait = False
    if runs is not None:
        ctx.blok.append({"k": k, "runs": runs, "n": n})


def _baris_judul(ctx, n, k, t):
    """«#K/#F/#B/#M/#S/#R teks»: judul, tercetak apa adanya (juga di فهرس الموضوعات), jadi tanda naskah ikut tercetak."""
    if KETERANGAN_RUSAK_TEBAL.search(t):
        ctx.galat.append(f"judul tidak boleh memuat catatan kaki [^, bukti <<, tanda {{Q:/{{H:/{{A: atau **: "
                         f"pindahkan ke paragraf sesudahnya :: {f'#{k} {t}'[:40]}")
        return
    if k == "R":
        ctx.di_baris["#R"] = n
    ctx.blok.append({"k": k, "runs": [{"t": t, "b": True}], "judul": t, "n": n})


# Tanda baris «#X teks» -> penangannya (ctx, nomor baris, X, teks). Tanda baris baru = penangan baru di sini
TANDA_BARIS = {**dict.fromkeys((*JUDUL_ISI, "R"), _baris_judul), "V": _baris_bait, "L": _baris_latin,
               "J": _baris_tabel, "G": _baris_gambar,
               "T": _baris_kotak, **dict.fromkeys(("-", "--", "---"), _baris_daftar)}


def _urai_aman(ctx, teks):
    """Runs `teks` (naskah.urai), atau None kalau barisnya tidak terurai: galatnya dicatat di sini."""
    try:
        return urai(teks, ctx)
    except TandaRusak as e:
        ctx.galat.append(f"tanda rusak — {e}")
    except (KeyError, IndexError, ValueError) as e:  # bukan salah tulis naskah: mesinnya yang keliru di baris ini
        ctx.galat.append(galat_mesin(e))
    return None


def _urai_baris(ctx, baris):
    """Tiap baris naskah diurai (`_satu_baris`); tiap galat dan perhatiannya menyebut nomor barisnya
    (Pemeriksaan.selama_baris): pemakai langsung tahu tempatnya, tes jebakan mencocokkan per baris."""
    for n, b in baris:
        if AWAL_BAGIAN.match(norma.HARAKAT.sub("", b)) and ctx.standar:
            ctx.perhatian += standar_baris(ctx.standar); ctx.standar.clear()
        with ctx.selama_baris(n):
            _satu_baris(ctx, n, b)


def _satu_baris(ctx, n, b):
    """Satu baris naskah: @data, tanda baris #… (TANDA_BARIS), rujukan sesudah #R, atau paragraf."""
    di_baris, blok, pustaka, galat, perhatian = ctx.di_baris, ctx.blok, ctx.pustaka, ctx.galat, ctx.perhatian
    if b.startswith("@"):
        _baca_data(ctx, n, b)
    elif "#R" in di_baris and b.lstrip().startswith("#"):
        galat.append(f"{b.split()[0]} sesudah #R di baris {di_baris['#R']} tidak dirakit: "
                     "pindahkan bagian isi sebelum #R; sesudah #R hanya satu rujukan per baris")
    elif b.strip() == "#H":  # #H pindah halaman: blok sesudahnya mulai halaman baru (awal_halaman)
        blok.append({"k": "H", "runs": [], "n": n})
    elif b.startswith("#"):
        k, _, t = b[1:].partition(" ")
        t = t.strip()
        if k not in TANDA_BARIS or not t:
            galat.append(f"judul harus «{'/'.join('#' + x for x in TANDA_BARIS)} teks» :: {b[:40]}")
        else:
            TANDA_BARIS[k](ctx, n, k, t)
    elif "#R" in di_baris:
        teks_r = b.strip()
        pustaka.append(teks_r)
        ctx.pustaka_baris.append((n, teks_r))
        g = gelar(b, "pustaka")
        if g:
            perhatian.append(g)
    else:
        runs = _urai_aman(ctx, b)
        if runs is not None:
            blok.append({"k": "P", "runs": runs, "n": n})


def _baca_data(ctx, n, b):
    """Baris «@kunci: nilai» (baris ke-n): simpan di meta; nilainya dicek sesudah seluruh naskah dibaca. @kunci yang
    dicabut (dasar.DICABUT) GAGAL dengan jalan keluarnya."""
    k, _, v = b[1:].partition(":")
    k = k.strip()
    if "@" + k in DICABUT:
        ctx.galat.append(f"@{k} dicabut: {DICABUT['@' + k]}")
    elif k not in DATA:
        mirip = difflib.get_close_matches(k, sorted(DATA), n=1)
        ctx.galat.append(f"@{k}: data tidak dikenal" +
                         (f"; maksudnya @{mirip[0]}?" if mirip else "; lihat `tanda` untuk daftar data naskah"))
    ctx.meta[k] = v.strip()
    ctx.di_baris["@" + k] = n


@dataclasses.dataclass(frozen=True)
class Data:
    """Sifat satu @kunci naskah (tabel DATA)."""
    sah: tuple = ()  # nilai yang dikenal (`_pilih`); kosong = teks bebas, atau bentuknya dinilai tahapan `periksa` sendiri
    bawaan: str | None = None  # nilai kalau barisnya tidak ditulis
    pisah: str = ", "  # pemisah nilai sah di kalimat GAGAL
    pesan: str = "«{nilai}» tidak dikenal (yang ada: {ada})"  # kalimat GAGAL nilai di luar `sah`
    baca: Callable = str  # nilai seperti ditulis -> bentuk yang dicocokkan dengan `sah`
    teks: bool = False  # teks yang tercetak apa adanya: angkanya mengikuti @angka
    hanya_cek: bool = False  # tidak dibaca rakit.ps1: mengubahnya tidak membuat PDF usang (sidik_cetak)


TEKS = Data(teks=True)
YA_TIDAK = Data(sah=("ya",), pesan="«{nilai}» tidak dikenal: tulis «ya», atau hapus barisnya")  # tanpa barisnya = tidak
# Tiap @kunci yang dikenal naskah. Kunci berpilihan dinilai `_pilih` di tahapan `periksa` yang memakainya: urutan
# tahapan itu = urutan GAGAL di laporan
def _baca_judul_kanan(v):
    butir = [x.strip() for x in re.split(r"[,،]", v) if x.strip()]
    return "B, M" if len(butir) == 2 and set(butir) == {"B", "M"} else v.strip()


DATA = {
    "judul": TEKS, "jenis": TEKS, "nama": TEKS, "nim": TEKS, "fasl": TEKS, "musyrif": TEKS, "jabatan": TEKS,
    "thalibah": YA_TIDAK,
    "basmalah": Data(sah=("ya", "utsmani"), pesan="«{nilai}» tidak dikenal: tulis «ya» atau «utsmani», atau hapus barisnya"),
    "sampul": Data(sah=tuple(SAMPUL), bawaan="qism", pisah="، ", baca=str.lower),
    "tahun": TEKS, "berkas": Data(),
    "format": Data(sah=tuple(FORMAT), bawaan="imam_ayat16", pisah="، ",
                   pesan="«{nilai}» tidak ada di mesin/format.json (yang ada: {ada})"),
    "angka": Data(sah=ANGKA, bawaan="hindi", pisah="، "), "angka_ayat": Data(sah=ANGKA, pisah="، "),  # bawaan = @angka
    "tanpa": Data(sah=TANPA + TANPA_CETAK), "anzhur": Data(sah=ANZHUR, pisah="، ", baca=baca_anzhur), "pustaka": Data(sah=("akhir",)), "malahiq": Data(sah=("akhir",)), "templat": Data(),
    "halaman_baru": Data(sah=HALAMAN_BARU), "nomor": Data(sah=("abjad", "mukadimah")),
    "kepala_letak": Data(sah=("semua",)),  # semua = kepala @kepala juga di halaman depan/belakang (batas_kepala)
    "kepala_judul": TEKS, "sifat": TEKS, "qism": TEKS, "judul_sampul": TEKS,
    **{f"minimal_{k}": Data(hanya_cek=True) for k in MINIMAL},
    **{k: Data(sah=tuple(nilai)) for k, (_, nilai) in TIMPA.items()},
    **{k: Data(sah=nilai, bawaan=nilai[0], baca=_baca_judul_kanan if k == "judul_kanan" else str.strip) for k, nilai in GAYA.items()},
}
HANYA_CEK = frozenset(k for k, sifat in DATA.items() if sifat.hanya_cek)


def _tak_dikenal(ctx, kunci, nilai):
    """GAGAL: `nilai` @kunci bukan salah satu nilai sahnya (DATA)."""
    sifat = DATA[kunci]
    ctx.galat.append(ctx.di("@" + kunci) + f"@{kunci}: " + sifat.pesan.format(nilai=nilai, ada=sifat.pisah.join(sifat.sah)))


def _pilih(ctx, kunci):
    """Nilai @kunci berpilihan: yang ditulis di naskah kalau dikenal, bawaannya kalau barisnya tidak ada.
    None = tidak dikenal (sudah dicatat GAGAL), atau tidak ditulis dan tanpa bawaan."""
    sifat = DATA[kunci]
    if kunci not in ctx.meta:
        return sifat.bawaan
    nilai = sifat.baca(ctx.meta[kunci])
    if nilai in sifat.sah:
        return nilai
    _tak_dikenal(ctx, kunci, nilai)
    return None


def _cek_sesudah_naskah(ctx):
    """Yang baru bisa dinilai sesudah semua baris dibaca: standar sumber bagian terakhir,
    porsi kutipan, الدراسات السابقة, المقدمة/الخاتمة/الملخص, kata ganti orang pertama, dan {P:} yang menunjuk {A:}/{H:}."""
    blok, catatan, hadits_idx, galat = ctx.blok, ctx.catatan, ctx.hadits_idx, ctx.galat
    perhatian = ctx.perhatian
    perhatian += standar_baris(ctx.standar); ctx.standar.clear()
    perhatian += porsi_kutipan(blok, catatan)
    perhatian += periksa_dirasat(blok, catatan)
    perhatian += periksa_muqaddimah(blok, ctx.meta.get("jenis", ""))
    perhatian += periksa_khatimah(blok)
    perhatian += panjang_mulakhas(blok)
    perhatian += kata_ganti_penulis(blok)
    for r in ctx.rujuk_silang:
        if r["k"] not in ctx.jangkar:
            dulu = any(h["k"] == "h_" + r["k"] for h in hadits_idx)
            galat.append(f"baris {r['n']}: {{P:{r['k']}}}: " + (
                f"{{H:…|{r['k']}}} baru ditulis sesudah catatan kaki ini; «سبق تخريجه» menunjuk hadits yang sudah ditakhrij"
                if dulu else f"tidak ada {{A:{r['k']}}} atau {{H:…|{r['k']}}} di naskah"))


def judul_dua_baris(blok):
    """@judul_fasl: dua_baris -> {indeks blok #F: [sebelum, sesudah titik dua pertama]}; فهرس tetap satu baris."""
    dua = {}
    for i, b in enumerate(blok):
        if b["k"] == "F":
            a, titik, c = b["judul"].partition(":")
            if titik and a.strip() and c.strip():
                dua[str(i)] = [a.strip(), c.strip()]  # kunci teks: bahan JSON
    return dua


# baris #R @pustaka_gaya: muallif: «**pengarang** (ت …هـ). __judul__. data cetak» (pengarang boleh tidak ada)
BARIS_MUALLIF = re.compile(r"^(?:\*\*(?P<nama>.+?)\*\*\s*(?:\((?P<wafat>[^)]*)\))?\s*[.،]?\s*)?__(?P<judul>.+?)__\s*[.،]?\s*(?P<sisa>.*)$")


def pustaka_judul_dulu(baris):
    """@pustaka_gaya: judul_tebal/butir: baris #R muallif -> «**judul**. لفلان (ت: …هـ). data cetak»; nama «ابن كثير،
    إسماعيل بن عمر» dibalik jadi «إسماعيل بن عمر ابن كثير». None = bukan bentuk muallif."""
    m = BARIS_MUALLIF.match(baris.strip())
    if not m:
        return None
    bagian = [f"**{m['judul'].strip()}**"]
    if m["nama"]:
        nama = m["nama"].strip()
        if "،" in nama:
            akhir, _, depan = nama.partition("،")
            nama = f"{depan.strip()} {akhir.strip()}"
        nama = "لل" + nama[2:] if nama.startswith("ال") else "ل" + nama
        if m["wafat"]:
            nama += " (" + re.sub(r"^ت\s*:?\s*", "ت: ", m["wafat"].strip()) + ")"
        bagian.append(nama)
    if m["sisa"].strip(" ."):
        bagian.append(m["sisa"].strip().rstrip("."))
    return ". ".join(bagian) + "."


def pustaka_judul_tebal(baris):
    """@pustaka_gaya: judul_tebal/butir: baris #R tercetak. Bentuk muallif dibalik (pustaka_judul_dulu); baris lain
    «judul، pengarang، …» = judul (teks sebelum «،» atau «.» pertama) tebal, sisanya apa adanya. Baris yang sudah
    bertanda **/__ dan yang awalnya tanpa huruf Arab (rujukan asing «Pengarang. Judul …» walau berekor «اطلع عليه في»:
    judulnya tidak di depan) tercetak apa adanya."""
    if adalah_mushaf(baris):
        return f"**{baris.replace('**', '').replace('__', '').strip()}**"
    if (dibalik := pustaka_judul_dulu(baris)) is not None:
        return dibalik
    if "**" in baris or "__" in baris:
        return baris
    m = re.match(r"\s*([^،.]*[^،.\s])\s*[،.]", baris)
    if not m or pustaka_asing(m[1]):
        return baris
    return f"{baris[:m.start(1)]}**{m[1]}**{baris[m.end(1):]}"


def _terapkan_model_gaya(ctx):
    """Tiap pilihan @GAYA dicek."""
    meta, blok, catatan = ctx.meta, ctx.blok, ctx.catatan
    ctx.gaya_ditulis = {k for k in GAYA if k in meta and DATA[k].baca(meta[k]) in GAYA[k]}
    for k in GAYA:  # yang tidak dikenal dirakit dengan bawaannya
        meta[k] = _pilih(ctx, k) or DATA[k].bawaan
    ditulis = ctx.gaya_ditulis
    if "judul_fasl" in ditulis and meta["judul_fasl"] == "dua_baris" and not judul_dua_baris(blok):
        ctx.galat.append(ctx.di("@judul_fasl") + "@judul_fasl: dua_baris memerlukan judul #F bertitik dua, mis. "
                         "«#F الفصل الأول: المقدمة» (tercetak «الفصل الأول» lalu «المقدمة»)")
    if meta["rujukan_ayat"] == "matan":  # [^سورة …، آية: n.] jadi «[السورة: n]» di matan, catatan kakinya tidak dicetak
        for b in blok:
            deret = b["sel"] if b["k"] == "J" else [b.get("runs", [])]
            ubah = False
            for runs in deret:
                for j, r in enumerate(runs):
                    if "fn" in r:
                        t = norma.HARAKAT.sub("", "".join(x.get("t", "") for x in catatan[r["fn"]]["runs"])).strip()
                        m = re.fullmatch(r"سورة\s+(.+?)،\s*آية:?\s*([\d٠-٩]+(?:\s*[-–]\s*[\d٠-٩]+)?)\.?", t)
                        if m:
                            catatan[r["fn"]]["matan"] = True
                            runs[j] = {"t": f" [{m.group(1)}: {m.group(2)}]", "b": False}
                            ubah = True
            if ubah:
                if b["k"] == "J":
                    b["runs"] = [r for s in b["sel"] for r in (*s, {"t": " "})]
                if "n" in b:
                    ctx.ayat_matan.add(b["n"])


def _cek_bentuk(ctx):
    """@kepala dengan @templat, @tanpa, daftar #R, dan @berkas."""
    meta, di_baris, pustaka, galat = ctx.meta, ctx.di_baris, ctx.pustaka, ctx.galat
    folder, di = ctx.folder, ctx.di
    # @templat memakai kepala halamannya sendiri: bawaan @kepala (juga nilai yang tidak dikenal) dan «-» tidak berlaku
    if meta.get("templat") and meta["kepala"] not in ("-", DATA["kepala"].bawaan):
        galat.append(di("@kepala") + f"@kepala: {meta['kepala']} dan @templat tidak bisa dipakai bersama: @templat sudah membawa kepala halamannya")
    if "pustaka" in daftar(meta, "tanpa"):  # sumber cukup di catatan kaki (rujukan pertama tiap kitab berdata lengkap)
        if "#R" in di_baris:
            galat.append(di("#R") + "@tanpa: pustaka, tetapi ada #R: hapus #R beserta daftarnya, atau hapus «pustaka» dari @tanpa")
    elif "#R" not in di_baris:
        galat.append("tidak ada #R (المصادر والمراجع) di akhir naskah: salin baris #R dari mesin/naskah_baru.txt, "
                     "lalu tulis satu kitab per baris di bawahnya")
    elif "#R" in di_baris and not pustaka:
        galat.append(di("#R") + "المصادر والمراجع masih kosong: tulis satu kitab per baris sesudah #R")
    # judulnya dibaca dari tanda __…__ (pustaka_judul_dulu); sebagai bawaan, dan dengan butir, baris lain tercetak judulnya tebal
    if meta["pustaka_gaya"] == "judul_tebal" and "pustaka_gaya" in ctx.gaya_ditulis:
        for n, t in ctx.pustaka_baris:
            if not adalah_mushaf(t) and not pustaka_judul_dulu(t):
                galat.append(f"baris {n}: @pustaka_gaya: judul_tebal membaca baris #R berbentuk «**pengarang** (ت …هـ). "
                             f"__judul__. data cetak» (seperti muallif; `pustaka <folder>` menyusunnya): «{t[:40]}» tanpa __judul__")
    if not meta["berkas"]:
        meta["berkas"] = folder.name
    if produk.HURUF_TERLARANG_BERKAS.search(meta["berkas"]):
        galat.append(di("@berkas") + f"@berkas: «{meta['berkas']}»: nama berkas tidak boleh memuat : / \\ ? * < > | \" atau karakter kontrol")
    elif produk.PERANGKAT_WINDOWS.fullmatch(meta["berkas"]):
        galat.append(di("@berkas") + f"@berkas: «{meta['berkas']}»: nama perangkat Windows tidak bisa dipakai sebagai nama hasil")


def latin_dasar(s):
    """Huruf Latin tanpa diakritik («Ḥ» → «H», «ā» → «a»): urutan dan kembar-tidaknya rujukan Latin di المصادر."""
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def kunci_urut(s, pengarang=False):
    """Kunci urutan abjad Arab untuk المصادر dan فهرس: buang harakat, tanda tebal/miring, «ال» (selain «الله»),
    dan «ابن/أبو» di depan nama pengarang («ابن القيم» di ق؛ أبو سليمان ص204)."""
    s = norma.HARAKAT.sub("", s.replace("**", "").replace("__", ""))  # tanda tebal/miring @pustaka_gaya: muallif
    if pustaka_asing(s):  # Latin: tanpa huruf besar-kecil, diakritik, ʿain/hamzah, dan «al-» di depan (Chicago 8.13, ALA-LC)
        s = "".join(c for c in latin_dasar(s) if c not in "ʿʾ‘’'")
        return re.sub("[,.:;]", "\x01", re.sub(r"^(?:al|el)[-‐]", "", s.casefold()))
    if pengarang:  # baris diawali nama pengarang: «ابن/أبو» tidak dihitung, «ابن القيم» di ق (أبو سليمان ص204)
        s = re.sub(r"^(?:(?:ابن|أبو|أبي|أبا|ابو|ابي|ابا)\s+)+", "", s)
    if not s.startswith("الله"):
        s = re.sub(r"^ال", "", s)
    # tanda baca = akhir judul/nama, diurutkan sebelum spasi: «الكتاب، سيبويه» sebelum «الكتاب الفريد»
    # («،» U+060C dan «.» lebih besar dari spasi, jadi judul yang lebih panjang naik duluan)
    s = re.sub("[،؛,.:;]", "\x01", s)
    return re.sub("[إأآ]", "ا", s)


def pustaka_asing(s):
    """Baris المصادر tanpa huruf Arab (rujukan asing): dicetak sesudah rujukan Arab, kiri-ke-kanan rata kiri.
    Satu aturan untuk urutan dan arah cetak; baris bercampur («Ibn Taymiyyah, مجموع الفتاوى») tetap rujukan Arab."""
    return not re.search("[؀-ۿ]", s)


def _urutkan_fihris(ctx):
    """Urutan المصادر (القرآن الكريم paling atas), nama surat فهرس الآيات, urutan فهرس الأحاديث.
    Kembalikan baris pustaka القرآن الكريم."""
    pustaka, ayat_idx, hadits_idx = ctx.pustaka, ctx.ayat_idx, ctx.hadits_idx
    quran = [p for p in pustaka if adalah_mushaf(p)]  # tanpa nomor, paling atas
    pengarang = ctx.meta.get("pustaka_gaya") == "muallif"
    judul_dulu = ctx.meta.get("pustaka_gaya") in PUSTAKA_JUDUL_DULU  # urut judul yang tercetak di depan, bukan pengarang
    # rujukan Arab dulu, lalu rujukan asing (pustaka_asing), masing-masing urut abjad
    pustaka = quran + sorted([p for p in pustaka if p not in quran],
                             key=lambda p: (pustaka_asing(p), kunci_urut((judul_dulu and pustaka_judul_dulu(p)) or p, pengarang)))
    for a in ayat_idx:
        a["surah"] = SURAH[a["s"] - 1]
    hadits_idx.sort(key=lambda h: kunci_urut(h["t"]))
    ctx.pustaka = pustaka
    return quran


# Baris #R yang berupa mushaf: «القرآن الكريم» (boleh disusul «، رواية حفص…» atau «برواية…»), «القرآن.», «المصحف الشريف…».
# Kitab yang judulnya hanya diawali «القرآن» («القرآن والسنة…»، «القرآن الكريم وعلومه») tetap kitab biasa
MUSHAF = re.compile(r"^(?:القران(?:\s+الكريم)?|المصحف(?:\s+الشريف)?)\s*(?:$|[.،,:؛(\-–]|ب?رواي[ةه])")


def adalah_mushaf(baris):
    return bool(MUSHAF.match(re.sub("[إأآ]", "ا", norma.HARAKAT.sub("", baris.replace("**", "").replace("__", ""))).strip()))


def batas_minimal(meta, apa):
    """(batas, asal) dari «@minimal_<apa>: n» atau bawaannya; batas 0 = tidak dinilai, None = nilainya rusak.
    asal = teks untuk pesan: «@minimal_halaman: 20» atau «bawaan 25»."""
    kunci = f"minimal_{apa}"
    nilai = meta.get(kunci, "")
    if kunci not in meta:
        return MINIMAL[apa], f"bawaan {MINIMAL[apa]}"
    if not nilai.isdecimal():  # isdecimal juga menerima ٢٠; kosong = rusak
        return None, f"«@{kunci}: {nilai}»"
    return int(nilai), f"«@{kunci}: {nilai}»"


def _cek_minimal_rusak(ctx):
    """@minimal_*: harus bilangan bulat (0 = tidak dinilai); kosong atau kata = GAGAL, bukan diam-diam kembali ke bawaan."""
    for apa in MINIMAL:
        if batas_minimal(ctx.meta, apa)[0] is None:
            nilai = ctx.meta[f"minimal_{apa}"]
            ctx.galat.append(ctx.di(f"@minimal_{apa}") + f"@minimal_{apa}: "
                             + (f"«{nilai}» bukan bilangan bulat" if nilai else "kosong")
                             + f"; tulis jumlah dari dosen (mis. 20; 0 = tidak dinilai) atau hapus barisnya (bawaan {MINIMAL[apa]})")


def _cek_jumlah_kitab(ctx, quran):
    """@minimal_kitab: jumlah kitab di المصادر (selain القرآن الكريم) tidak boleh kurang dari batas dosen.
    Kurang = perhatian, bukan GAGAL. Bawaan tidak dinilai (MINIMAL).
    Baris #R kembar (sama sesudah harakat, hamzah, dan tanda baca disamakan) dihitung sekali dan GAGAL: selalu bisa
    dibereskan dengan menghapus salah satunya."""
    di = ctx.di
    batas, asal = batas_minimal(ctx.meta, "kitab")
    # @tanpa: pustaka dan #R yang kosong (sudah GAGAL di _cek_bentuk) tidak punya daftar untuk dihitung
    if batas is None or "pustaka" in daftar(ctx.meta, "tanpa") or not ctx.pustaka:
        return
    unik, kembar = set(), []
    for p in ctx.pustaka:
        if p in quran:
            continue
        polos = p.replace("**", "").replace("__", "")
        # norma.norm hanya menyisakan huruf Arab: huruf Latin (tanpa diakritik: «Ḥasan» ≠ «Ṣasan») dan angka ikut kunci,
        # supaya dua rujukan Latin tidak kembar
        kunci = (norma.norm(polos), " ".join(re.findall(r"[a-z0-9]+", latin_dasar(polos).casefold())))
        if kunci in unik:
            kembar.append(p)
        unik.add(kunci)
    if kembar:
        ctx.galat.append(di("#R") + f"المصادر والمراجع memuat baris kembar (dihitung sekali): «{kembar[0]}»"
                             + (f" dan {len(kembar) - 1} lainnya" if len(kembar) > 1 else "") + "; hapus salah satunya")
    n = len(unik)
    if n < batas:
        ctx.perhatian.append(
            (di("@minimal_kitab") or di("#R")) + f"المصادر والمراجع baru {n} kitab (selain القرآن الكريم), kurang dari {batas} ({asal}): "
            "tambah kitab yang benar-benar dibaca dan dirujuk di catatan kaki; kalau dosen memang meminta lebih sedikit, "
            "tulis jumlah dari dosen di «@minimal_kitab: n»")


def _cek_kitab_pustaka(ctx):
    """Kitab berbukti di catatan kaki yang tidak ada di المصادر والمراجع, dan baris المصادر yang tidak dirujuk catatan kaki
    mana pun = perhatian (cek_rujukan.kitab_tanpa_pustaka, pustaka_tak_dirujuk).
    Tidak dinilai: @tanpa: pustaka (sumber cukup di catatan kaki), dan #R yang kosong atau tidak ada (sudah GAGAL di
    _cek_bentuk)."""
    if "pustaka" in daftar(ctx.meta, "tanpa") or not ctx.pustaka:
        return
    pustaka = [(n, t) for n, t in ctx.pustaka_baris if not adalah_mushaf(t)]
    padanan = _padanan(ctx.penunjuk, pustaka)
    ctx.perhatian += kitab_tanpa_pustaka(ctx.penunjuk, pustaka, padanan)
    ctx.perhatian += pustaka_tak_dirujuk(ctx.penunjuk, pustaka,
                                         ["".join(r.get("t") or "" for r in c["runs"]) for c in ctx.catatan], padanan)


def kurang_halaman(meta, halaman):
    """(batas, asal) kalau `halaman` seluruh PDF kurang dari @minimal_halaman (bawaan MINIMAL); None = cukup, atau
    tidak dinilai: batas 0."""
    batas, asal = batas_minimal(meta, "halaman")
    return (batas, asal) if batas and halaman < batas else None


def _cek_jumlah_halaman(ctx, d):
    """@minimal_halaman: perkiraan halaman seluruh PDF (sampul s.d. فهرس) tidak boleh kurang dari batasnya.
    Perkiraan dari jumlah kata, jadi kurang = perhatian; angka pasti `HALAMAN` dinilai lagi sesudah `rakit`."""
    n = perkiraan_halaman(d)
    kurang = n and kurang_halaman(ctx.meta, n[1])
    if kurang:
        batas, asal = kurang
        ctx.perhatian.append(
            (ctx.di("@minimal_halaman") or "") + f"perkiraan seluruh PDF ±{n[1]} halaman, kurang dari {batas} ({asal}): "
            "tambah pembahasan dari bahan yang benar-benar dibaca (bukan mengulang atau memperbesar huruf); kalau dosen "
            "meminta lebih sedikit, tulis jumlah dari dosen di «@minimal_halaman: n». Angka pasti = HALAMAN sesudah `rakit`")


def perkiraan_halaman(d):
    """Perkiraan kasar (isi, seluruh PDF, rincian) dari jumlah kata, untuk yang belum bisa `rakit`; None tanpa profil.
    isi = المقدمة s.d. الخاتمة: tiap #K/#F (dan judul di @halaman_baru) mulai halaman baru; kata catatan kaki dihitung
    menurut perbandingan luas hurufnya. Seluruh PDF = sampul + halaman sebelum المقدمة (@nomor) + isi + المصادر + فهرس:
    bagian yang dicetak dibaca dari rencana cetak. Pembagian halaman isi di sini kasar dan milik perkiraan ini sendiri
    (tiap #K/#F/#H dihitung mulai halaman): angkanya ditera ke PDF nyata dengan pembagian itu."""
    rencana = d["cetak"]
    fmt = rencana["format"]
    if not fmt:
        return None
    # huruf lebih kecil = lebih banyak kata, tetapi tidak sebanyak luasnya (pangkat 1,1, bukan 2: 3 PDF @format tatbiqi)
    per_hal = KATA_PER_HALAMAN_18 * (18 / fmt["matan"]) ** 1.1 / fmt["spasi"]  # 1,5 spasi = baris lebih sedikit
    meta = d["meta"]

    def halaman(blok):
        bagian = []
        for b in blok:
            if b["k"] in ("K", "F", "H", *meta.get("halaman_baru", [])) or not bagian:
                bagian.append(0.0)
            fn = sum(kata(d["catatan"][r["fn"]]["runs"]) for r in b["runs"] if r.get("fn") is not None)
            # tabel #J: sel sempit dan bergaris, jadi satu kata makan tempat lebih banyak daripada di paragraf
            bagian[-1] += kata(b["runs"]) * (1.4 if b["k"] == "J" else 1) + fn * (fmt["catatan"] / fmt["matan"]) ** 2
            if b["k"] == "G":  # gambar selebar teks (lebar:tinggi bidang teks ±0,68), paling tinggi 70% halaman
                bagian[-1] += per_hal * min(b["rasio"] * 0.68, 0.7)
        return sum(max(1, math.ceil(x / per_hal)) for x in bagian)

    i_r = next((i for i, b in enumerate(d["blok"]) if b["k"] == "R"), len(d["blok"]))
    blok, malahiq = d["blok"][:i_r], d["blok"][i_r + 1:]  # @malahiq: akhir = sesudah #R
    # الإهداء dst. sebelum المقدمة bukan halaman isi, dengan atau tanpa @nomor (sama dengan HALAMAN_ISI)
    mula = rencana["awal_isi"] or 0
    isi = halaman(blok[mula:])
    rinci = {"sampul": 1 + rencana["basmalah"] if not rencana["buang_sampul"] else 0,
             "sebelum المقدمة": halaman(blok[:mula]) if mula else 0, "الملاحق": halaman(malahiq) if malahiq else 0}
    judul = sum(b["k"] in JUDUL_FIHRIS for b in blok)  # baris فهرس الموضوعات
    dicetak = {b["jenis"] for b in rencana["bagian"]}
    for nama, jenis, n, per in (("المصادر", "pustaka", len(d["pustaka"]), 12), ("فهرس الآيات", "ayat", len(d["ayat"]), 26),
                                ("فهرس الأحاديث", "hadits", len(d["hadits"]), 20),
                                ("فهرس الموضوعات", "maudhuat", max(judul, 1), 25)):
        # baris per halaman dari 30 PDF bahts nyata (selisih paling banyak 1 halaman)
        rinci[nama] = math.ceil(n / per) if jenis in dicetak else 0
    return isi, isi + sum(rinci.values()), {k: v for k, v in rinci.items() if v}


def _hitung_kata(ctx):
    """Jumlah kata matan dan catatan kaki naskah (sebelum `_angka_cetak`)."""
    blok, catatan = ctx.blok, ctx.catatan
    n_matan = sum(kata(b["runs"]) for b in blok)
    n_fn = sum(kata(c["runs"]) for c in catatan if not c.get("matan"))
    return n_matan, n_fn


PISAH_SUB = re.compile(r"^\s*[-–—]\s+|\s+[-–—]\s*$")  # « - » sub-judul di ujung baris @judul_sampul: tidak tercetak


def _rapat(s):
    """Teks dengan spasi dirapatkan, angka 0-9, dan tanpa « - » sub-judul: pembanding @judul_sampul dengan @judul (baris
    sampul boleh pindah di « - » tanpa menulis tandanya)."""
    return re.sub(r"\s+", " ", re.sub(r"(?<!\S)[-–—](?!\S)", " ", s.translate(ANGKA_LATIN))).strip()


def _cek_sampul(ctx):
    """@sampul, @tahun, data sampul wajib, @pustaka, @tanpa, dan @templat."""
    meta, galat, folder, di = ctx.meta, ctx.galat, ctx.folder, ctx.di
    sampul = _pilih(ctx, "sampul")
    # rakit.ps1 hanya memakai salah satu: jangan ada yang diabaikan diam-diam
    if sampul and "sampul" in meta and meta.get("templat"):
        galat.append(di("@sampul") + "@sampul dan @templat tidak bisa dipakai bersama: @templat sudah membawa sampulnya sendiri; hapus salah satu")
    meta["sampul"] = sampul or DATA["sampul"].bawaan  # yang tidak dikenal dirakit dengan bawaannya
    if meta["logo"] == "berwarna" and (meta.get("templat") or meta["sampul"] != "qism"):
        alasan = ("@templat membawa sampulnya sendiri" if meta.get("templat")
                  else f"@sampul: {meta['sampul']} memakai logonya sendiri")
        galat.append(di("@logo") + f"@logo: berwarna hanya untuk sampul qism (bawaan): {alasan}")
    if meta["isyraf"] == "bawah" and (meta.get("templat") or meta["sampul"] != "qism"):
        alasan = ("@templat membawa sampulnya sendiri" if meta.get("templat")
                  else f"@sampul: {meta['sampul']} punya susunannya sendiri")
        galat.append(di("@isyraf") + f"@isyraf: bawah hanya untuk sampul qism (bawaan): {alasan}")
    if meta.get("judul_sampul"):  # pindah baris judul di sampul tengah: @judul tetap judul persis dari dosen
        if meta["sampul"] != "tengah" or meta.get("templat"):
            galat.append(di("@judul_sampul") + "@judul_sampul hanya untuk @sampul: tengah; sampul lain memecah judulnya sendiri")
        elif _rapat(meta["judul_sampul"].replace("//", " ")) != _rapat(meta.get("judul", "")):
            galat.append(di("@judul_sampul") + "@judul_sampul harus sama dengan @judul, hanya ditambah « // » di tempat "
                         "pindah baris: samakan kata-katanya")
    if meta.get("tahun") and not re.fullmatch(r"[1١][34٣٤][0-9٠-٩]{2}(?:\s*[-–]\s*[12١٢][0-9٠-٩]{3}|\s*/\s*[1١][34٣٤][0-9٠-٩]{2})?", meta["tahun"]):
        galat.append(di("@tahun") + f"@tahun: «{meta['tahun']}» bukan tahun hijriah 1300-1499 (mis. ١٤٤٨), dua tahun hijriah "
                     "(mis. «١٤٤٨/١٤٤٩»), atau hijriah - masehi (mis. «١٤٤٨ - ٢٠٢٦», tercetak «١٤٤٨هـ – ٢٠٢٦م»)")
    if meta.get("nama", "").strip().lower() == "samaran":  # nama/nim asli diisi mahasiswa sendiri: teks_pdf.periksa mengingatkan
        meta["nama"] = SAMARAN["thalibah" if meta.get("thalibah") == "ya" else "talib"]
        meta["nim"] = meta.get("nim") or SAMARAN["nim"]
        meta["samaran"] = "ya"
    # @templat: sampul diambil apa adanya dari Word mahasiswa; @sampul salah ketik: data wajib model mana pun belum pasti
    wajib = ("judul",) if meta.get("templat") or not sampul else SAMPUL[sampul]
    galat += [di("@" + k) + f"data sampul belum diisi: @{k}" for k in wajib if not meta.get(k)]
    _pilih(ctx, "pustaka")
    asing = [t for t in daftar(meta, "tanpa") if t not in TANPA + TANPA_CETAK]
    if asing:
        _tak_dikenal(ctx, "tanpa", "، ".join(asing))
    if _pilih(ctx, "anzhur") and "anzhur" in daftar(meta, "tanpa"):
        galat.append(di("@anzhur") + "@anzhur bertentangan dengan «@tanpa: anzhur» (kata itu tidak dicetak): hapus salah satunya")
    if meta.get("templat"):  # Word mahasiswa: sampul dan kepala halaman diambil dari situ oleh rakit.ps1
        tpl = (folder / meta["templat"]).resolve()
        if tpl.suffix.lower() not in (".docx", ".doc"):
            galat.append(di("@templat") + f"@templat: «{meta['templat']}» bukan berkas Word (.docx atau .doc)")
        elif not tpl.is_relative_to(folder.resolve()):
            galat.append(di("@templat") + f"@templat: «{meta['templat']}» di luar folder {folder.name}: salin berkasnya ke sana, lalu tulis namanya saja")
        elif not tpl.is_file():
            galat.append(di("@templat") + f"@templat: «{meta['templat']}» tidak ada di folder {folder.name}")
        else:
            meta["templat"] = str(tpl)


def _cek_bahan_sumber(ctx, naskah):
    """Bahan pemakai (PDF <<luar|…>>, @templat) yang akan tertimpa hasil rakit. Kembalikan daftarnya."""
    meta, galat, folder, di = ctx.meta, ctx.galat, ctx.folder, ctx.di
    # Hasil lama boleh diganti; templat dan PDF yang dirujuk naskah adalah bahan pemakai.
    # Samakan kapitalisasi juga di Linux: hasilnya akan dirakit di Windows.
    sumber = re.findall(r"<<luar\|([^|<>]+)\|", naskah.decode("utf-8-sig"))
    if meta.get("templat"):
        sumber.append(meta["templat"])
    for nama in sumber_tertimpa(folder, meta["berkas"], sumber):
        galat.append(di("@berkas") + f"hasil rakit akan menimpa bahan sumber «{nama}»: ganti @berkas atau nama berkas sumber")
    return sumber


PENGANTAR = re.compile(r"(?:ال)?(?:تمهيد|مدخل)\b")


def _anak_tunggal(blok):
    """(anak, induk) tiap sub-bagian yang sendirian di bawah induknya: satu #B di bawah #F, satu #M di bawah #B."""
    for t_induk, t_anak, pemutus in (("F", "B", "KR"), ("B", "M", "KRF")):
        induk, anak = None, []
        for b in (*blok, {"k": "R"}):  # penutup: induk terakhir ikut dinilai
            if b["k"] == t_anak and induk:
                if not PENGANTAR.match(norma.HARAKAT.sub("", b["judul"])):  # تمهيد bukan pecahan bagiannya: tidak dihitung
                    anak.append(b)
            elif b["k"] == t_induk or b["k"] in pemutus:
                if induk and len(anak) == 1:
                    yield anak[0], induk
                induk, anak = (b if b["k"] == t_induk else None), []


def _cek_tata_letak(ctx):
    """@halaman_baru, @nomor, bagian kosong dan judul bertumpuk, @nim, dan kunci ya/tidak."""
    meta, blok, galat, perhatian = ctx.meta, ctx.blok, ctx.galat, ctx.perhatian
    di = ctx.di
    baru = daftar(meta, "halaman_baru")
    if any(t not in HALAMAN_BARU for t in baru):
        _tak_dikenal(ctx, "halaman_baru", meta["halaman_baru"])
    meta["halaman_baru"] = [t for t in baru if t in HALAMAN_BARU]
    _pilih(ctx, "kepala_letak")
    nomor = _pilih(ctx, "nomor")
    if nomor == "abjad" and not any(b["k"] == "F" for b in blok):
        galat.append(di("@nomor") + "@nomor: abjad memerlukan #F: nomor ١ mulai dari #F pertama")
    elif nomor == "mukadimah" and not any(b["k"] == "K" and norma.HARAKAT.sub("", b.get("judul", "")) == MUQADDIMAH for b in blok):
        galat.append(di("@nomor") + "@nomor: mukadimah memerlukan «#K المقدمة»: nomor ١ mulai dari judul itu")
    # bagian kosong: judul bahts yang disusul judul setingkat/lebih tinggi (atau akhir naskah) tanpa paragraf isi di antaranya
    # (#H bukan isi)
    urut = [b for b in blok if b["k"] != "H"]
    kosong = {id(a) for a, b in zip(urut, urut[1:] + [{"k": "R"}])
              if a["k"] in JUDUL_ISI and TINGKAT_JUDUL.get(b["k"], 9) <= TINGKAT_JUDUL[a["k"]]}
    halaman_baru = set(awal_halaman(blok, meta)[0])
    for i, (a, b) in enumerate(zip(blok, blok[1:] + [{"k": ""}])):
        if id(a) in kosong:  # sekaligus menggantikan «tercetak sendirian»: menulis isinya membereskan keduanya
            perhatian.append(f"baris {a['n']}: bagian «{a['judul'][:40]}» masih kosong: belum ada paragraf isi sebelum "
                             f"judul berikutnya yang setingkat atau lebih tinggi; tulis isinya, atau hapus judulnya")
        elif a["k"] in JUDUL_FIHRIS and (b["k"] == "H" or i + 1 in halaman_baru):
            perhatian.append(f"baris {a['n']}: judul «{a['judul'][:40]}» tercetak sendirian di halamannya, karena judul "
                             f"sesudahnya mulai halaman baru: tulis paragraf pengantar di bawahnya (kaitannya dengan bagian "
                             f"sebelumnya dan isinya, mis. وفيه مطلبان…, tanpa klaim baru tanpa bukti)")
        elif (a["k"] in ("F", "B") and b["k"] in ("B", "M") and "FBM".index(b["k"]) > "FBM".index(a["k"])
              and not re.search(r"تمهيد|مدخل", norma.HARAKAT.sub("", b["judul"]))):  # judul «تمهيد» di bawahnya = pengantar itu sendiri
            # فصل/مبحث yang langsung disusul مبحث/مطلب-nya: judul bertumpuk tanpa تمهيد (dikeluhkan dosen)
            perhatian.append(f"baris {a['n']}: judul «{a['judul'][:40]}» langsung disusul judul «{b['judul'][:40]}» "
                             f"tanpa paragraf pengantar: tulis pengantar di bawahnya (isinya dan pembagiannya: "
                             f"{'وفيه مبحثان' if a['judul'].startswith('الفصل') or (a['k'] == 'F' and not a['judul'].startswith('المبحث')) else 'وفيه مطلبان'}…)")
    for a, b, c in zip([{"k": ""}] + blok, blok, blok[1:] + [{"k": ""}]):
        if b["k"] == "JT" and c["k"] != "J" or b["k"] == "JS" and a["k"] != "J":
            galat.append(f"baris {b['n']}: «#J {'جدول' if b['k'] == 'JT' else 'المصدر'}: …» harus tepat "
                         f"{'di atas baris #J pertama' if b['k'] == 'JT' else 'di bawah baris #J terakhir'} tabelnya")
    for anak, induk in _anak_tunggal(blok):
        perhatian.append(f"baris {anak['n']}: sub-bagian tunggal «{anak['judul'][:40]}» di bawah «{induk['judul'][:40]}»: "
                         "bagian yang dipecah semestinya paling sedikit dua (tambah pasangannya, atau satukan isinya "
                         "di bawah induknya)")
    if re.fullmatch(r"0+", re.sub(r"\s", "", meta.get("nim", "").translate(ANGKA_LATIN))):  # isian contoh, bukan nomor
        galat.append(di("@nim") + f"@nim: «{meta['nim']}» tercetak di sampul sebagai nomor mahasiswa: tulis nomor asli, "
                                  "atau «-» kalau tidak ada")
    for kunci in (k for k, sifat in DATA.items() if sifat is YA_TIDAK):
        _pilih(ctx, kunci)
    _pilih(ctx, "basmalah")  # ya / utsmani


def _profil(ctx):
    """Profil @format, ditimpa @catatan_kaki/@spasi; None kalau @format tidak dikenal."""
    profil = FORMAT.get(_pilih(ctx, "format"))
    for k, (kunci, nilai) in TIMPA.items():
        pilihan = _pilih(ctx, k)
        if pilihan and profil:
            profil = {**profil, kunci: nilai[pilihan]}
    return profil


def _angka_cetak(ctx):
    """Angka yang tercetak (@angka, @angka_ayat) dan kalimat hormat: @data berteks, runs, judul, فهرس الأحاديث, dan
    المصادر diubah di tempat, jadi `bukti` mencetak matan seperti tercetak. Yang menghitung kata naskah (`_hitung_kata`)
    harus jalan sebelum ini: ٠-٩ terhitung huruf Arab."""
    meta, blok, catatan, hadits_idx = ctx.meta, ctx.blok, ctx.catatan, ctx.hadits_idx
    angka = _pilih(ctx, "angka")
    meta.setdefault("angka", angka)
    angka_ayat = angka and (_pilih(ctx, "angka_ayat") if "angka_ayat" in meta else angka)
    if not angka_ayat:
        return
    # yang dihitung Word (nomor halaman, catatan kaki, فهرس) diubah di rakit.ps1; ayat (q) tetap apa adanya
    ubah = hindi if angka == "hindi" else (lambda s: s.translate(ANGKA_LATIN))
    for k, sifat in DATA.items():
        if sifat.teks and k in meta:
            meta[k] = ubah(meta[k])
    # angka dinilai dari huruf terdekat di seluruh paragraf/catatan kaki (tabel #J per sel; daftar #- label terpisah dari isi),
    # bukan di run-nya saja: «]», tebal, {N:}, dan tanda lain memecah run di tengah kalimat («Maḥāsin [Cairo] 1957»)
    kelompok = []
    for b in blok:
        if b.get("k") == "L":
            continue
        if b.get("k") == "J":
            kelompok.extend(b["sel"])
        elif b.get("daftar") and len(b["runs"]) > 1:
            kelompok.extend((b["runs"][:1], b["runs"][1:]))
        else:
            kelompok.append(b["runs"])
    kelompok.extend(c["runs"] for c in catatan)
    kelompok.extend([h] for h in hadits_idx)
    for runs in kelompok:
        teks = [r for r in runs if "t" in r]
        utuh, awal = ubah("".join(r["t"] for r in teks)), 0  # ubah tidak mengubah panjang: angka ganti angka
        for r in teks:
            akhir = awal + len(r["t"])
            if not r.get("q"):
                r["t"] = utuh[awal:akhir].translate(HORMAT_CETAK)
            awal = akhir
    if angka_ayat != angka:  # rujukan ayat [^سورة …، آية: n.] saja; "al" = rakit.ps1 mencetak angkanya kiri-ke-kanan,
        for c in catatan:      # karena Word (angka konteks) mencetak 0-9 di tengah teks Arab sebagai ٠-٩
            if norma.HARAKAT.sub("", "".join(r.get("t", "") for r in c["runs"])).startswith("سورة"):
                c["al"] = angka_ayat == "latin"
                for r in c["runs"]:
                    if "t" in r:
                        r["t"] = hindi(r["t"]) if angka_ayat == "hindi" else r["t"].translate(ANGKA_LATIN)
    for b in blok:
        if "judul" in b:
            b["judul"] = ubah(b["judul"]).translate(HORMAT_CETAK)
        if b.get("kotak") and b["kotak"].get("judul"):
            b["kotak"]["judul"] = ubah(b["kotak"]["judul"]).translate(HORMAT_CETAK)
    for h in hadits_idx:
        h["r"] = ubah(h["r"])
    ctx.pustaka = [ubah(p) for p in ctx.pustaka]


MALAHIQ = re.compile(r"(ال)?ملاحق|ملحق")


def _malahiq(ctx):
    """@malahiq: akhir = blok dari «#K الملاحق» sampai #R dipindah ke sesudah blok #R: blok sesudah #R dicetak sesudah
    المصادر والمراجع dan sebelum فهرس (bagian_akhir; urutan خطة yang menaruh الملاحق sesudah قائمة المصادر)."""
    meta, blok, galat, di = ctx.meta, ctx.blok, ctx.galat, ctx.di
    if "malahiq" not in meta:
        return
    if not _pilih(ctx, "malahiq"):
        return
    if meta.get("pustaka") == "akhir":
        galat.append(di("@malahiq") + "@malahiq: akhir tidak bisa bersama @pustaka: akhir (المصادر sesudah فهرس): pilih salah satu"); return
    awal = next((i for i, b in enumerate(blok) if b["k"] == "K" and MALAHIQ.match(norma.HARAKAT.sub("", b["judul"]))), None)
    i_r = next((i for i, b in enumerate(blok) if b["k"] == "R"), None)
    if awal is None:
        galat.append(di("@malahiq") + "@malahiq: akhir memerlukan «#K الملاحق» (atau «#K ملحق…») sebelum #R"); return
    if i_r is None:
        if "pustaka" in daftar(meta, "tanpa"):
            galat.append(di("@malahiq") + "@malahiq: akhir memerlukan #R (المصادر والمراجع): الملاحق dicetak sesudah المصادر")
        return
    blok[:] = blok[:awal] + [blok[i_r]] + blok[awal:i_r] + blok[i_r + 1:]


def _bait_syair(blok):
    """Blok seperti dicetak: di bait syair #V, « ... » jadi jarak antarparuh dan « // » pindah baris dalam paragraf
    Word (\\v). Blok dan runs naskah tidak diubah."""
    def cetak(r):
        return {**r, "t": re.sub(r"\s*//\s*", "\v", re.sub(r"\s*\.\.\.\s*", "\u2003\u2003\u2003", r["t"]))} if "t" in r else r
    return [{**b, "runs": [cetak(r) for r in b["runs"]]} if b["k"] == "V" else b for b in blok]


def awal_halaman(blok, meta):
    """(indeks blok yang diawali pindah halaman, indeks judul tempat nomor halaman kembali ١ atau None).
    Pindah halaman: #K dan #F serta judul di @halaman_baru, kecuali judul pertama naskah, dan
    blok apa pun sesudah #H (sesudah judul pertama). Nomor kembali ١ (@nomor) di #F pertama, atau di «#K المقدمة» untuk
    mukadimah: judul itu mulai bagian Word baru, dengan atau tanpa pindah halaman."""
    nomor, pilihan = meta.get("nomor"), meta.get("halaman_baru", [])
    baru, nomor_satu, pertama, sesudah_h = [], None, True, False
    for i, b in enumerate(blok):
        k = b["k"]
        if k == "R":  # blok sesudahnya (@malahiq: akhir) dicetak sesudah المصادر: bukan lagi judul pertama
            pertama = False
        elif k == "H":
            sesudah_h = not pertama
        else:
            pb = sesudah_h
            if k in JUDUL_FIHRIS:
                pb = pb or (not pertama and (k in pilihan or k in JUDUL_BAB))
                awal_nomor = k == "K" and norma.HARAKAT.sub("", b["judul"]) == MUQADDIMAH if nomor == "mukadimah" else k == "F"
                if nomor in ("abjad", "mukadimah") and awal_nomor and nomor_satu is None:
                    nomor_satu = i
                pertama = False
            sesudah_h = False
            if pb:
                baru.append(i)
    return baru, nomor_satu


def format_cetak(profil):
    """Profil @format dengan tiap kunci terisi (BAWAAN_FORMAT, IKUT_FORMAT); None tanpa profil."""
    if not profil:
        return None
    lengkap = {**BAWAAN_FORMAT, **profil}
    return {**{k: lengkap[asal] for k, asal in IKUT_FORMAT.items()}, **lengkap}


# nama huruf pertama طرف di @fihris_hadits: huruf (kunci_urut: tanpa «ال», hamzah = alif)
NAMA_HURUF = dict(zip("ابتثجحخدذرزسشصضطظعغفقكلمنهوي",
                      ("الهمزة", "الباء", "التاء", "الثاء", "الجيم", "الحاء", "الخاء", "الدال", "الذال", "الراء", "الزاي",
                       "السين", "الشين", "الصاد", "الضاد", "الطاء", "الظاء", "العين", "الغين", "الفاء", "القاف", "الكاف",
                       "اللام", "الميم", "النون", "الهاء", "الواو", "الياء")))


def _fihris_hadits(meta, hadits):
    """Butir bagian فهرس الأحاديث menurut @fihris_hadits: judul, bentuk (terbuka | tabel | ringkas | titik | huruf), judul kolom
    tabel, dan untuk huruf judul kelompok tiap baris («حرف الهمزة»; None = sama dengan baris sebelumnya) serta rawi."""
    bentuk = meta.get("fihris_hadits") or GAYA["fihris_hadits"][0]
    if bentuk == "ringkas":
        return {"judul": "فهرس الأحاديث الشريفة", "bentuk": bentuk}
    if bentuk == "titik":
        return {"judul": "فهرس أطراف الأحاديث النبوية", "bentuk": bentuk}
    if bentuk == "huruf":
        nama = [NAMA_HURUF.get(kunci_urut(h["t"])[:1], kunci_urut(h["t"])[:1]) for h in hadits]
        return {"judul": "فهرس الأحاديث النبوية", "bentuk": bentuk, "rawi": True,
                "kelompok": [f"حرف {x}" if not i or x != nama[i - 1] else None for i, x in enumerate(nama)]}
    return {"judul": "فهرس الأحاديث والآثار", "bentuk": bentuk, "kolom": "طرف الحديث أو الأثر"}


def bagian_akhir(d):
    """Bagian yang dicetak sesudah isi, urut: المصادر, الملاحق (blok sesudah #R), فهرس الآيات، فهرس الأحاديث، الموضوعات."""
    meta, tanpa = d["meta"], daftar(d["meta"], "tanpa")
    pustaka = "pustaka" not in tanpa
    akhir = meta.get("pustaka") == "akhir"
    i_r = next((i for i, b in enumerate(d["blok"]) if b["k"] == "R"), None)
    ada = lambda jenis: bool(d[jenis]) and jenis not in tanpa
    bentuk_ayat = meta.get("fihris_ayat") or GAYA["fihris_ayat"][0]
    return [
        *([{"jenis": "pustaka", "judul": "المصادر والمراجع"}] if pustaka and not akhir else []),
        *([{"jenis": "malahiq"}] if i_r is not None and i_r + 1 < len(d["blok"]) else []),
        *([{"jenis": "ayat", "judul": "فهرس الآيات الكريمة" if bentuk_ayat == "surah" else "فهرس الآيات القرآنية",
            "bentuk": bentuk_ayat}] if ada("ayat") else []),
        *([{"jenis": "hadits", **_fihris_hadits(meta, d["hadits"])}] if ada("hadits") else []),
        *([{"jenis": "pustaka", "judul": "فهرس المصادر والمراجع"}] if pustaka and akhir else []),
        *([{"jenis": "maudhuat", "judul": "فهرس الموضوعات"}] if "maudhuat" not in tanpa else []),
    ]


# judul #K halaman depan sebelum isi (tanpa harakat): الإهداء، الشكر والتقدير، الملخص/المستخلص
DEPAN = re.compile(r"^(?:(ال)?[إا]هداء)$|شكر|تقدير|^(?:ال)?ملخص|مستخلص")


def batas_kepala(blok, awal_isi, bagian):
    """Kepala halaman (@kepala, juga kotak dan @templat) hanya di halaman isi (المقدمة s.d. الخاتمة); halaman depan
    (الإهداء، الشكر، الملخص، فهرس @maudhuat_letak: awal) dan belakang (المصادر، الملاحق sesudahnya، الفهارس) hanya bernomor
    di tengah kaki."""
    mulai = awal_isi
    if mulai is None:
        i_r = next((i for i, b in enumerate(blok) if b["k"] == "R"), len(blok))  # sesudah #R = الملاحق (@malahiq: akhir)
        mulai = next((i for i, b in enumerate(blok[:i_r]) if b["k"] in JUDUL_BAB
                      and not DEPAN.search(norma.HARAKAT.sub("", b["judul"]).strip())), None)
    if mulai is not None and not any(b["k"] != "H" for b in blok[:mulai]):
        mulai = None
    i = next((i for i, b in enumerate(bagian) if not b.get("awal")), None)
    return mulai, [{**b, "belakang": True} if j == i else b for j, b in enumerate(bagian)]


KEPALA_BERJALAN = ("bagian",)  # @kepala yang memuat judul #K/#F yang sedang berjalan


def judul_berjalan(blok, kepala_mulai):
    """{indeks blok: judul utuh} tiap #K/#F halaman isi (dari kepala_mulai sampai #R): di tiap judul itu rakit.ps1 membuka
    bagian Word baru yang kepalanya memuat judul itu (kepala.ps1), juga judul #F yang dicetak dua baris (@judul_fasl)."""
    i_r = next((i for i, b in enumerate(blok) if b["k"] == "R"), len(blok))
    return {str(i): b["judul"] for i, b in enumerate(blok[:i_r]) if b["k"] in JUDUL_BAB and i >= (kepala_mulai or 0)}


def _pengantar(b):
    if not b or b["k"] != "P":
        return False
    tk = [r for r in b.get("runs", ()) if r.get("t") is not None and r["t"].strip()]
    return bool(tk) and (tk[-1]["t"].rstrip().endswith(":") or all(r.get("b") for r in tk))


def _blok_tempel(blok):
    """Indeks blok (#P biasa, #-, #V) yang menempel ke paragraf sesudahnya (KeepWithNext)."""
    def menempel(j):
        nx = blok[j + 1] if j + 1 < len(blok) else None
        if not nx or nx["k"] in ("K", "F", "B", "M", "H", "R"):
            return False
        nx2 = blok[j + 2] if j + 2 < len(blok) else None
        return not (_pengantar(nx) and _pengantar(nx2))

    out = []
    for i, b in enumerate(blok):
        if b["k"] == "V":
            nx = blok[i + 1] if i + 1 < len(blok) else None
            if menempel(i) and nx and nx["k"] != "V" and not _pengantar(nx):
                out.append(i)
        elif b["k"] == "P" and not b.get("kotak"):
            if _pengantar(b) and menempel(i):
                out.append(i)
    return out


def _fihris_ayat(daftar_ayat):
    """Daftar ayat unik untuk فهرس الآيات, urut mushaf, lengkap dengan potongan 4/5 kata (`pot`)."""
    ay: dict[str, dict] = {}
    for a in daftar_ayat:
        s = int(a["s"])
        kunci = f"{s:03d}:{a['a']}"
        if kunci not in ay:
            ay[kunci] = {"t": a["t"], "surah": a["surah"], "a": a["a"], "bm": [a["k"]],
                         "s": s, "n": int(str(a["a"]).split("-", 1)[0])}
        else:
            ay[kunci]["bm"].append(a["k"])
            if len(a["t"]) > len(ay[kunci]["t"]):
                ay[kunci]["t"] = a["t"]
    urut = sorted(ay.values(), key=lambda x: (x["s"], x["n"]))
    for x in urut:
        kata = x["t"].split(" ")
        nk = 5 if len(kata) > 5 and len(kata[3]) <= 3 else 4
        x["pot"] = (" ".join(kata[:nk]) + " ...") if len(kata) > nk else x["t"]
    return urut


def _tahun_cetak(tahun):
    if not tahun:
        return ""
    if m := re.fullmatch(r"\s*(\S+?)\s*[-–]\s*(\S+?)\s*", tahun):
        return f"{m[1]}هـ – {m[2]}م"
    return f"{tahun} هـ"


def rencana_cetak(d):
    """Rencana cetak bahan `d`: tiap keputusan «apa yang dicetak dan di mana» sebagai nilai jadi. rakit.ps1 hanya
    membacanya (di sana tidak ada aturan, bawaan, atau pengurai @data sendiri); perkiraan_halaman juga. Seluruhnya
    turunan isi bahan yang lain, jadi tidak ikut sidik_cetak, dan `potong` menyusunnya lagi untuk potongannya.
    sampul = model sampulnya; buang_sampul = potongan --fasl tanpa sampul: dokumen
    tetap berangkat dari model itu, lalu halaman sampulnya dibuang."""
    meta, blok = d["meta"], d["blok"]
    buang_sampul = bool(meta.get("tanpa_sampul"))
    sampul = "templat" if meta.get("templat") else meta.get("sampul")
    judul = meta.get("judul", "")
    sub = SUBJUDUL.match(judul)
    halaman_baru, nomor_satu = awal_halaman(blok, meta)
    awal_isi = next((i for i, b in enumerate(blok) if b["k"] in JUDUL_FIHRIS and norma.HARAKAT.sub("", b["judul"]) == MUQADDIMAH), None)
    bagian = bagian_akhir(d)
    # @maudhuat_letak: awal = فهرس الموضوعات ditulis tepat sebelum blok ini: المقدمة, atau #K مقدمة/تمهيد pertama, atau #F
    # pertama, atau judul pertama. Hanya kalau فهرس itu memang dicetak (bukan @tanpa: maudhuat, bukan potongan --fasl
    # yang tanpa فهرس), dan judul sesudahnya selalu mulai halaman baru
    maudhuat_awal = None
    if meta.get("maudhuat_letak") == "awal" and any(b["jenis"] == "maudhuat" for b in bagian):
        judul_i = [i for i, b in enumerate(blok) if b["k"] in JUDUL_FIHRIS]
        maudhuat_awal = next(
            (i for i in ([awal_isi] if awal_isi is not None else [])
             + [i for i in judul_i if blok[i]["k"] == "K" and re.search(r"مقدم[ةه]|تمهيد", norma.HARAKAT.sub("", blok[i]["judul"]))]
             + [i for i in judul_i if blok[i]["k"] == "F"] + judul_i), None)
    if maudhuat_awal is not None:
        bagian = [{**b, "awal": True} if b["jenis"] == "maudhuat" else b for b in bagian]
        if maudhuat_awal != nomor_satu and maudhuat_awal not in halaman_baru:
            halaman_baru = sorted([*halaman_baru, maudhuat_awal])
        if awal_isi is None:  # halaman isi (HALAMAN_ISI) mulai sesudah فهرس itu, bukan dari halaman pertama
            awal_isi = maudhuat_awal
    fmt = format_cetak(d["format"])
    mulakhas = [(i, j) for i, b in enumerate(blok)
                if b["k"] == "K" and MULAKHAS.match(j := norma.HARAKAT.sub("", b["judul"]))]
    kepala_mulai, bagian = batas_kepala(blok, awal_isi, bagian)
    if meta.get("kepala_letak") == "semua":  # kepala juga di halaman depan dan belakang (seperti mesin sebelum 14.1.0)
        kepala_mulai, bagian = None, [{k: v for k, v in b.items() if k != "belakang"} for b in bagian]
    musyrif = _isi(meta, "musyrif")
    return {"format": fmt, "sampul": sampul,
            "hindi": meta.get("angka") == "hindi",
            "kepala": "templat" if meta.get("templat") else meta.get("kepala"),  # bentuknya: mesin/kepala.ps1
            "kepala_judul": meta.get("kepala_judul") or judul,
            "kepala_mulai": kepala_mulai,
            "judul_berjalan": judul_berjalan(blok, kepala_mulai) if meta.get("kepala") in KEPALA_BERJALAN else {},
            "maudhuat_titik": meta.get("maudhuat") == "titik",
            "pustaka_muallif": meta.get("pustaka_gaya") == "muallif",
            "pustaka_butir": meta.get("pustaka_gaya") == "butir",
            "fihris_sambung": meta.get("fihris") == "sambung",
            "musyrif": musyrif, "jabatan": _isi(meta, "jabatan") if musyrif else "",
            "jenis": _isi(meta, "jenis"), "nim": _isi(meta, "nim"), "sifat": _isi(meta, "sifat"),
            "thalibah": meta.get("thalibah") == "ya",
            "qism": "\x0b".join(re.split(r"\s*//\s*", meta["qism"])) if meta.get("qism") else "",
            "tahun_cetak": _tahun_cetak(meta.get("tahun", "")),
            # baris المصادر tanpa huruf Arab dicetak kiri-ke-kanan (rata kiri), nomornya tetap di kanan
            "pustaka_ltr": [pustaka_asing(p) for p in d.get("pustaka", [])],
            "logo_berwarna": sampul == "qism" and not buang_sampul and meta.get("logo") == "berwarna",
            "isyraf_bawah": sampul == "qism" and not buang_sampul and meta.get("isyraf") == "bawah",
            "judul_sampul": [sub.group(1).strip(), sub.group(2).strip()] if sub else [judul, ""],
            "buang_sampul": buang_sampul, "basmalah": meta.get("basmalah") in ("ya", "utsmani") and not buang_sampul,
            # @basmalah: utsmani = teks Al-Fatihah:1 huruf mushaf, bukan ligatur ﷽ Arabic Typesetting
            "basmalah_utsmani": ayat("1:1")[0] if meta.get("basmalah") == "utsmani" and not buang_sampul else None,
            "abjad": meta.get("nomor") in ("abjad", "mukadimah"), "nomor_satu": nomor_satu, "halaman_baru": halaman_baru,
            "awal_isi": awal_isi, "maudhuat_awal": maudhuat_awal,
            "judul_kanan": [t for t in daftar(meta, "judul_kanan") if t != GAYA["judul_kanan"][0]],
            "susun": _sampul_susun(meta, sub, judul) if sampul == "tengah" else None,
            "judul_fasl": meta.get("judul_fasl"),
            "judul_dua_baris": judul_dua_baris(blok) if meta.get("judul_fasl") == "dua_baris" else {},
            # @pustaka_gaya: judul_tebal/butir: baris المصادر yang tercetak (urutannya = d["pustaka"], urut judul)
            "pustaka_tebal": [pustaka_judul_tebal(p) for p in d.get("pustaka", [])]
            if meta.get("pustaka_gaya") in PUSTAKA_JUDUL_DULU else None,
            "jarak_sub": _jarak_sub(blok, fmt),
            "mufradat": baris_mufradat(blok),
            "tempel": _blok_tempel(blok),
            "sel_angka": sel_angka(blok),
            "fihris_ayat": _fihris_ayat(d.get("ayat", [])),
            "mulakhas": {
                "spasi": [i for i, _ in mulakhas],
                "berjarak": [i for i, j in mulakhas if not MULAKHAS_ASING.search(j)],
            },
            "bagian": bagian}


# baris معاني المفردات sesudah bait: «الكلمة: معناها.» — label pendek, makna pendek (boleh «وقيل: …»)
MUFRADAT = re.compile(r"^[^:.،؛]{1,30}:\s*.{1,140}$")


def baris_mufradat(blok):
    """[indeks paragraf] baris معاني المفردات: paragraf pendek «الكلمة: معناها.» tepat sesudah bait #V atau sesudah baris
    مفردات lain. rakit.ps1 menempelkannya ke paragraf sesudahnya (KeepWithNext), jadi bait, daftar مفردات-nya, dan awal
    syarahnya tidak terpotong antarhalaman (butir terakhir daftar tidak tertinggal sendirian di halaman berikutnya)."""
    hasil = []
    for i, b in enumerate(blok):
        if b["k"] != "P" or not i or not (blok[i - 1]["k"] == "V" or (hasil and hasil[-1] == i - 1)):
            continue
        teks = "".join(r.get("t", "") for r in b.get("runs", [])).strip()
        if MUFRADAT.match(teks):
            hasil.append(i)
    return hasil


def _jarak_sub(blok, fmt):
    """{indeks judul #B/#M: jarak di atasnya (pt)} untuk judul yang menyusul isi (bukan langsung di bawah judul lain):
    jarak_sebelum_sub profil, supaya mabhath baru tidak rapat dengan paragraf terakhir mabhath sebelumnya. Judul lain
    (dan #B/#M tepat di bawah #K/#F/#B) memakai jarak bawaan 6 pt di rakit.ps1."""
    if not fmt or fmt["jarak_sebelum_sub"] == BAWAAN_FORMAT["jarak_sebelum_sub"]:
        return {}
    return {str(i): fmt["jarak_sebelum_sub"] for i, b in enumerate(blok)
            if b["k"] in ("B", "M") and i and blok[i - 1]["k"] not in ("K", "F", "B", "M")}


TAHUN_SAMPUL = "{tahun}"  # diganti rakit.ps1 dengan tahun sampul (@tahun, atau tahun ajaran hijriah yang dihitung di sana)


def _isi(meta, k):
    """Nilai @k yang tercetak: kosong atau «-» = tidak ada."""
    v = meta.get(k, "").strip()
    return "" if v == "-" else v


def _sampul_susun(meta, sub, judul):
    """Sampul tengah yang disusun rakit.ps1 tanpa templat: logo berwarna + baris rata tengah tebal Traditional Arabic 18."""
    judul_baris = (([PISAH_SUB.sub("", b).strip() for b in meta["judul_sampul"].split("//") if PISAH_SUB.sub("", b).strip()]
                    if meta.get("judul_sampul")
                    else [sub.group(1).strip(), sub.group(2).strip()] if sub else [judul]) or [judul])
    qism = [b.strip() for b in meta.get("qism", "").split("//") if b.strip() not in ("", "-")]  # «-» = tanpa baris qism
    musyrif = _isi(meta, "musyrif")
    talib = "إعداد الطالبة" if meta.get("thalibah") == "ya" else "إعداد الطالب"

    def b(t, uk, atas, jenis=""):
        return {"t": t, "uk": uk, "atas": atas, "jenis": jenis, "celah": False}
    baris = [{**b(LEMBAGA_TENGAH, 18, 39), "celah": True}, *(b(q, 18, 6) for q in qism), *(b(j, 18, 6, "judul") for j in judul_baris),
             b(f"{talib}: {meta.get('nama', '')}", 18, 6), *([b(f"إشراف: {musyrif}", 18, 6)] if musyrif else []),
             b(TAHUN_SAMPUL, 18, 6)]
    baris[1] = {**baris[1], "atas": 6 + 33.6, "celah": True}
    return {"logo": True, "baris": baris}


def _bahan(
    ctx: Pemeriksaan, blok: list[dict[str, Any]], profil: dict[str, Any], quran: Any, sumber: dict[str, Any]
) -> BahanRakit:
    """Bahan rakit; blok = blok seperti dicetak."""
    d: BahanRakit = {"meta": ctx.meta, "format": profil, "blok": blok, "catatan": ctx.catatan,
                     "ayat": ctx.ayat_idx, "hadits": ctx.hadits_idx, "pustaka": ctx.pustaka,
                     "quran": bool(quran), "tautan": TAUTAN.pattern, "latin": LATIN.pattern, "sumber": sumber,
                     "cetak": {}}
    d["cetak"] = rencana_cetak(d)
    return d


def sidik_cetak(d: BahanRakit) -> str:
    """SHA-256 bahan rakit tanpa yang tidak mengubah PDF (kunci yang hanya dibaca `cek`, nomor baris
    naskah tiap blok) dan tanpa rencana cetak (turunan isi yang lain): naskah yang hanya berubah di situ tetap punya
    hasil rakit TERKINI (tahap.hasil), jadi tidak perlu dirakit ulang. Nomor baris (`n`) hanya untuk pesan `cek`;
    rakit.ps1 tidak membacanya."""
    isi = {k: v for k, v in d.items() if k != "cetak"}
    isi["meta"] = {k: v for k, v in d["meta"].items() if k not in HANYA_CEK}
    # gambar #G: yang dicetak isi berkasnya (sha256), bukan letak foldernya di komputer ini
    isi["blok"] = [{k: v for k, v in b.items() if k not in ("n", "berkas")} for b in d["blok"]]
    return hashlib.sha256(json.dumps(isi, ensure_ascii=False, sort_keys=True).encode("utf8")).hexdigest()


def alamat_bahan(folder: str | os.PathLike[str]) -> Path:
    """Alamat bahan yang ditulis `cek`: satu per jalur bahts lengkap, termasuk dua folder bernama akhir sama."""
    kunci = os.path.normcase(str(Path(folder).resolve()))
    sidik = hashlib.sha256(kunci.encode("utf8")).hexdigest()
    return Path(__file__).parent / "_tmp" / (sidik + ".json")


_TMP_SIMPAN = 10
_TMP_UMUR = 24 * 3600


def _pangkas_tmp(folder: Path, simpan: int = _TMP_SIMPAN, umur: float = _TMP_UMUR) -> None:
    """Hapus berkas sementara usang (.json/.txt/save-*.docx >24 jam) di mesin/_tmp sambil menyimpan `simpan` .json
    terbaru dan tidak pernah menyentuh berkas kunci `rakit.*`."""
    try:
        sekarang = time.time()
        kandidat: list[tuple[float, Path]] = []
        for p in folder.iterdir():
            if not p.is_file() or p.name.startswith("rakit."):
                continue
            if p.suffix == ".json" or p.suffix == ".txt" or (p.name.startswith("save-") and p.suffix == ".docx"):
                try:
                    kandidat.append((p.stat().st_mtime, p))
                except OSError:
                    continue
        kandidat.sort(reverse=True)
        json_simpan = 0
        for mtime, p in kandidat:
            if p.suffix == ".json" and json_simpan < simpan:
                json_simpan += 1
                continue
            if sekarang - mtime >= umur:
                try:
                    p.unlink()
                except OSError:
                    pass
    except OSError:
        pass


def tulis_bahan(d: BahanRakit, keluar: str | os.PathLike[str]) -> None:
    """Bahan rakit JSON."""
    tujuan = Path(keluar)
    with sementara(tujuan) as part:
        part.write_text(json.dumps(d, ensure_ascii=False), encoding="utf8")
    if tujuan.parent == Path(__file__).parent / "_tmp":
        _pangkas_tmp(tujuan.parent)


def _tanpa_bukti(ctx):
    """Awal teks tiap catatan kaki tanpa bukti. Rujukan kitab tanpa bukti sudah jadi GAGAL atau perhatian: daftar ini
    sisanya (catatan penjelasan, <<luar>>)."""
    fn_teks = [(c, "".join(r.get("t", "") for r in c["runs"])) for c in ctx.catatan if not c.get("matan") and not c.get("farq")]
    return [norma.HARAKAT.sub("", t)[:60] for c, t in fn_teks if c["bukti"] == 0 and not c["pdf"]
            and not t.startswith(BUKAN_RUJUKAN) and (c["luar"] or not rujukan_halaman(t))]


def kepala_tanpa_bukti(n: int) -> str:
    return f"catatan kaki tanpa bukti (selain rujukan ayat dan rujukan kitab di atas): {n}"


def _laporan(ctx, n_matan, n_fn, fn_tanpa, sidik_naskah, sidik_isi):
    """Baris laporan `cek`: ringkasan, GAGAL, perhatian, catatan kaki tanpa bukti."""
    blok, pustaka, catatan, ayat_idx = ctx.blok, ctx.pustaka, ctx.catatan, ctx.ayat_idx
    hadits_idx, galat, perhatian, folder = ctx.hadits_idx, ctx.galat, ctx.perhatian, ctx.folder
    aktif = [c for c in catatan if not c.get("matan")]
    n_bukti = sum(c["bukti"] for c in aktif)
    n_luar = sum(c["luar"] for c in aktif)  # disebut di ringkasan: tanda yang bisa menyembunyikan kutipan karangan
    n_pdf = sum(c["pdf"] for c in aktif)
    lap = [f"blok={len(blok)} | kata matan={n_matan} | catatan kaki={len(aktif)} ({n_fn} kata) | ayat={len(ayat_idx)} | hadits={len(hadits_idx)} | pustaka={len(pustaka)}",
           f"bukti dicek ke Shamela lokal: {n_bukti}{f' | ditunjuk di PDF (bukan bukti): {n_pdf}' if n_pdf else ''}"
           f"{f' | <<{LUAR}>> (tidak dicek mesin): {n_luar}' if n_luar else ''} | GAGAL: {len(galat)}"]
    # kitab yang belum diunduh membuat tiap buktinya GAGAL: satu perintah untuk semuanya, sebelum daftar panjangnya
    belum = list(dict.fromkeys(ctx.belum_diunduh))
    if belum:
        rel = folder.resolve().relative_to(HERE.parent.resolve()).as_posix()
        lap.append(f"  → {len(belum)} kitab belum diunduh; unduh semuanya sekaligus: "
                   + perintah("ambil " + (f'"{rel}"' if " " in rel else rel)))
    lap += [f"  ✗ {g}" for g in galat]
    lap.append(f"{KEPALA_PERHATIAN}: {len(perhatian)}")
    lap += [f"  ! {ctx.kode[p]} {p}" for p in perhatian]
    if ctx.diterima:
        lap.append(f"perhatian diterima (alasan di {RISET}, dinilai pemeriksa): {len(ctx.diterima)}")
        lap += [f"  ✓ {k} {p}\n      alasan: {alasan}" for k, p, alasan in ctx.diterima]
    lap.append(kepala_tanpa_bukti(len(fn_tanpa)))
    lap += [f"  - {f}" for f in fn_tanpa]
    lap.append(produk.baris(produk.CETAK, sidik_isi))
    lap.append(produk.baris(produk.NASKAH, sidik_naskah))
    return lap


def cetak(hasil: HasilCek) -> None:
    """Laporan `cek` ke layar: baris laporan dan perkiraan halaman."""
    print("\n".join(hasil.laporan))
    n = perkiraan_halaman(hasil.bahan)
    if n:
        isi, total, rinci = n
        print(f"perkiraan halaman isi (المقدمة s.d. الخاتمة): ±{isi}; seluruh PDF: ±{total} ("
              + ", ".join(f"{k} {v}" for k, v in rinci.items()) + f", isi {isi}) "
              "(kasar, dari jumlah kata; angka pasti = HALAMAN_ISI dan HALAMAN sesudah `rakit`)")
