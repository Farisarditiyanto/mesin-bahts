# SPDX-License-Identifier: AGPL-3.0-or-later
"""Teks PDF buatan Word supaya bisa disalin dan dicari (Ctrl+F) dengan benar. Dipanggil `rakit` sesudah Word menyimpan PDF.

Word menulis huruf Arab di PDF dalam urutan tampak (kiri ke kanan); pembaca PDF (Chrome/Edge, Firefox, SumatraPDF)
membaliknya per huruf. Glyph sambungan (mis. «لا», «في», «لله») dipetakan Word ke beberapa huruf dalam urutan baca,
sehingga ikut terbalik: «الله» tersalin «هللا», «المقدمة» «املقدمة». Word juga kadang memetakan glyph harakat ke huruf
lain (syaddah jadi «ن»). Yang diubah hanya peta glyph -> huruf (ToUnicode); tampilan halaman tidak berubah.
"""
import enum, os, re, unicodedata

import huruf
from berkas import sementara
from dasar import ANGKA_LATIN
from norma import norm, padat


class JenisNomor(enum.Enum):
    LATIN = 1
    HINDI = 2
    LAIN = 3

ARAB = re.compile(r"[\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufeff]")
HARAKAT = re.compile(r"[\u064b-\u065f\u0670]")


def _isi_glyph(basefont, daftar):
    """{nomor glyph: (teks, kode)} dari berkas huruf yang dipakai Word; {} kalau berkasnya tidak ketemu.
    teks = huruf yang digambar glyph itu: dari cmap, lalu lewat GSUB ke bentuk awal/tengah/akhir (ganti tunggal) dan
    ligatur (gabungan bagian-bagiannya); None kalau tidak tunggal. kode = huruf Unicode glyph itu sendiri di cmap."""
    from fontTools.ttLib import TTFont
    ps = basefont.split("+", 1)[-1]            # «BCDLEE+TraditionalArabic-Bold»; nama panjang dipotong Word
    keluarga = ps.split("-")[0]
    for nama, berkas in daftar.items():
        if not nama.startswith(keluarga) or not berkas.exists():
            continue
        try:
            with TTFont(str(berkas), lazy=True, fontNumber=0) as t:
                nama_ps = (t["name"].getDebugName(6) or "").replace(" ", "")
                if not (nama_ps.startswith(ps) or ps.startswith(nama_ps)):
                    continue
                kode, teks = {}, {}
                for k, g in sorted((t.getBestCmap() or {}).items()):
                    kode.setdefault(g, chr(k))
                    teks.setdefault(g, set()).add(_baca(chr(k)))
                sub = []
                if "GSUB" in t:
                    for lk in t["GSUB"].table.LookupList.Lookup:
                        for st in lk.SubTable:
                            jenis = lk.LookupType
                            if jenis == 7:
                                jenis, st = st.ExtSubTable.LookupType, st.ExtSubTable
                            sub.append((jenis, st))
                for _ in range(3):                       # ligatur dari bentuk hasil ganti tunggal, dan sebaliknya
                    for jenis, st in sub:
                        if jenis == 1:
                            for dari, jadi in st.mapping.items():
                                if dari in teks and jadi not in kode:   # glyph yang punya kode sendiri: kodenya yang benar
                                    teks.setdefault(jadi, set()).update(teks[dari])
                        elif jenis == 4:
                            for awal, daftar_lig in st.ligatures.items():
                                for lig in daftar_lig:
                                    bagian = [awal] + list(lig.Component)
                                    if lig.LigGlyph not in kode and all(len(teks.get(b, ())) == 1 for b in bagian):
                                        teks.setdefault(lig.LigGlyph, set()).add("".join(next(iter(teks[b])) for b in bagian))
                urut = {g: i for i, g in enumerate(t.getGlyphOrder())}
                return {urut[g]: (next(iter(teks.get(g, ()))) if len(teks.get(g, ())) == 1 else None, kode.get(g))
                        for g in set(teks) | set(kode) if g in urut}
        except Exception:  # noqa: BLE001, S112 — berkas huruf sistem ada yang cacat/bukan TrueType; lanjut calon berikutnya
            continue
    return {}


def _baca(s):
    """Bentuk sajian (mis. U+FC60 « َّ» atau U+FEFB «لا») -> huruf biasa, tanpa spasi pengantar harakat lepas."""
    return unicodedata.normalize("NFKC", s).strip()


def _dasar(s):
    return HARAKAT.sub("", s).replace(" ", "")


def _peta(teks):
    """ToUnicode -> {glyph: teks}, bfchar dan bfrange."""
    peta = {}
    hx = lambda h: bytes.fromhex(h).decode("utf-16-be")
    for blok in re.findall(r"beginbfchar(.*?)endbfchar", teks, re.S):
        for a, b in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", blok):
            peta[int(a, 16)] = hx(b)
    for blok in re.findall(r"beginbfrange(.*?)endbfrange", teks, re.S):
        for a, b, d in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]*>)", blok):
            a, b = int(a, 16), int(b, 16)
            if d.startswith("["):
                for i, x in enumerate(re.findall(r"<([0-9A-Fa-f]*)>", d)):
                    peta[a + i] = hx(x)
            else:
                s = hx(d[1:-1])
                for i in range(b - a + 1):
                    peta[a + i] = s[:-1] + chr(ord(s[-1]) + i) if s else s
    return peta


def _cmap(peta):
    baris = [f"<{g:04X}> <{s.encode('utf-16-be').hex().upper()}>" for g, s in sorted(peta.items())]
    blok = "".join(f"{len(baris[i:i + 100])} beginbfchar\n" + "\n".join(baris[i:i + 100]) + "\nendbfchar\n"
                   for i in range(0, len(baris), 100))
    return ("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
            "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n" + blok +
            "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n").encode("latin1")


_REF_PDF = re.compile(r"(\d+)\s+\d+\s+R")


def _gid(doc, font_xref):
    """Nomor glyph di PDF (CID) -> nomor glyph di berkas huruf. Word kadang menulis peta CIDToGIDMap sendiri, bukan
    Identity (nomor halaman: CID 49 = glyph ١ nomor 206); tanpa peta itu glyph ١ dibaca sebagai huruf lain."""
    jenis, nilai = doc.xref_get_key(font_xref, "DescendantFonts")
    if jenis == "xref":
        m = _REF_PDF.match(nilai)
        nilai = doc.xref_object(int(m.group(1))) if m else ""
    m = _REF_PDF.search(nilai)
    if not m:
        return lambda c: c
    cid_jenis, cid_val = doc.xref_get_key(int(m.group(1)), "CIDToGIDMap")
    if cid_jenis != "xref":  # /Identity atau tidak ada
        return lambda c: c
    m_cid = _REF_PDF.match(cid_val)
    data = doc.xref_stream(int(m_cid.group(1))) if m_cid else b""
    if not data:
        return lambda c: c
    return lambda c: int.from_bytes(data[2 * c:2 * c + 2], "big") if 2 * c + 2 <= len(data) else c


def _baris(hal):
    """[(y_bawah, x0, x1, ukuran, teks, math, y_atas)] tiap potongan teks halaman (y dari bawah halaman, satuan pt)."""
    tinggi = float(hal.rect.height)
    out = []
    for b in hal.get_text("dict").get("blocks", ()):
        if b.get("type") != 0:
            continue
        for ln in b.get("lines", ()):
            for s in ln.get("spans", ()):
                t = s.get("text", "")
                if not t.strip():
                    continue
                x0, y0, x1, y1 = s["bbox"]
                math = "CambriaMath" in str(s.get("font", ""))
                out.append((tinggi - y1, float(x0), float(x1), float(s.get("size", 0.0)), t, math, tinggi - y0))
    return out


def _gambar(hal):
    """(bawah, puncak) dalam pt dari bawah halaman untuk tiap gambar yang digambar di halaman: dipakai untuk
    memastikan pengantar «…الآتي:» diikuti gambar #G, serta membedakan gambar isi dari logo di kepala/kaki halaman."""
    tinggi = float(hal.rect.height)
    return [(tinggi - float(im["bbox"][3]), tinggi - float(im["bbox"][1]))
            for im in hal.get_image_info(xrefs=True) if im.get("bbox")]


# halaman sisa di bagian belakang: diukur di PDF nyata (فهرس meluap 5 baris = 16-17 kata; dua entri المصادر panjang
# = 4 baris, 41 kata)
SISA_KATA = 40
SISA_BARIS = 5


def _jumlah_baris(potong, ukuran):
    """Jumlah baris teks dari potongan `_baris`: potongan yang tingginya berselisih kurang dari ±0,6 ukuran matan = satu
    baris (sel tabel dan huruf ayat yang naik-turun sedikit)."""
    y = sorted(p[0] for p in potong)
    return sum(1 for a, b in zip([None] + y, y) if a is None or b - a > 0.6 * ukuran)


TEPI = 65  # pt dari tepi atas/bawah: nomor halaman (1,25 cm) ada di sini, matan dan catatan kaki (tepi 2,5 cm) tidak
BATAS_TEPI = 18  # pt (±6 mm) dari tepi kiri/kanan kertas: teks/rumus/tabel yang melewati batas ini hampir terpotong


def _jenis_nomor(tepi):
    """Jenis nomor halaman dari potongan teks kepala dan kaki halaman (@kepala: nomor di kaki, atau di kepala di samping
    judul dan garis): potongan yang isinya angka saja (tanpa spasi, tanda arah, dan «-» pengapit @kepala: kaki).
    Tanpa itu, potongan pendek tanpa angka = nomor huruf (@nomor: abjad); judul dan garis «____» di kepala lebih
    panjang. None = halaman tanpa nomor (atau nomor di kotak teks kepala @templat yang tidak terbaca)."""
    bersih = [s for s in (re.sub(r"[\s\u200c\u200e\u200f\-\u2013]", "", t) for t in tepi) if s]
    angka = "".join(s for s in bersih if s.isdigit())
    if angka:
        return JenisNomor.LATIN if angka.isascii() else JenisNomor.HINDI
    return JenisNomor.LAIN if any(len(s) <= 3 for s in bersih) else None


def _ada(kata, teks):
    """`kata` (padat) ada di `teks`, boleh dengan urutan huruf yang tertukar: teks PDF Word membalik huruf glyph
    sambungan («بين» tersalin «بني», «الإسلام» «اإلسالم») dan kadang memindah ujung baris ke awalnya («…عند الفقهاء»
    tersalin «ءاحكم … عند الفقه»), jadi tiap baris juga dicoba diputar. Huruf yang kurang atau lebih tetap tidak ada
    («بيع» bukan «البيع»)."""
    urut, n = sorted(kata), len(kata)
    # Semua jendela tiap putaran baris sama dengan jendela baris melingkar; cukup sambung awalan sekali.
    calon = [padat(teks)] + [p + p[:n - 1] for p in map(padat, teks.splitlines()) if n <= len(p)]
    return any(kata in c or any(sorted(c[i:i + n]) == urut for i in range(len(c) - n + 1)) for c in calon)


def periksa(pdf, bahan):
    """Peringatan sesudah rakit (tidak menggagalkan): titik-titik isian di sampul, @judul yang tidak ada di sampul, jenis
    angka nomor halaman yang tidak sesuai @angka, ukuran kertas yang bercampur, halaman kosong, teks/rumus yang meluap
    ke tepi kertas, baris terakhir matan halaman yang berakhir «:», dan halaman sisa di bagian belakang (lihat SISA_KATA).
    Teks PDF buatan Word
    tidak tersalin persis (huruf sambung, angka ٠-٩), jadi pencocokannya longgar: yang diperingatkan hanya yang jelas."""
    import pymupdf
    meta, rencana = bahan["meta"], bahan.get("cetak") or {}
    fmt = rencana.get("format") or bahan["format"]
    pesan = []
    # halaman 1 = sampul (bukan potongan --fasl tanpa sampul)
    tanpa_sampul = rencana["buang_sampul"] if "buang_sampul" in rencana else meta.get("tanpa_sampul")
    awal = 0 if tanpa_sampul else 1
    hindi = meta.get("angka", "hindi") == "hindi"
    nomor, ujung, kosong, meluap, sisa = {}, [], [], [], []
    # judul bagian sesudah isi (المصادر, فهرس): halaman sejak judul pertamanya yang tanpa judul dan berisi sedikit kata
    # = lanjutan tabel/daftar halaman sebelumnya yang meluap beberapa baris
    # فهرس الموضوعات di depan (@maudhuat_letak: awal) bukan bagian belakang: judulnya tidak memulai pemeriksaan ini
    judul_belakang = {"".join(sorted(padat(b["judul"]))) for b in rencana.get("bagian") or ()
                      if b.get("judul") and not b.get("awal")}
    belakang = False
    # isi halaman di atas catatan kaki = yang lebih besar daripada huruf catatan kaki: matan, judul, kutipan #Q, dan sel #J.
    # Sel #J (rakit.ps1 $uTabel, tepat di antara matan dan catatan kaki) terbaca ±0,2 pt lebih kecil daripada ukurannya:
    # batas di tengah matan-catatan membuang tabel, lalu pengantar «…الآتي:» di atas tabel jadi «baris terakhir» palsu
    batas = float(fmt["catatan"]) + 0.5
    with pymupdf.open(pdf) as doc:
        if awal and len(doc):
            sampul = doc[0].get_text("text") or ""
            polos = re.sub(r"\s+", "", sampul.replace("…", "...")).translate(ANGKA_LATIN)
            nim = str(meta.get("nim") or "").translate(ANGKA_LATIN)
            for n in {nim, nim[::-1]} - {""}:                # nomor mahasiswa contoh «000000000» bukan isian kosong
                polos = polos.replace(n, "")
            if re.search(r"\.{4,}|0{4,}", polos):
                pesan.append("titik-titik isian («....» atau «٠٠٠٠») masih tercetak di sampul: isi atau hapus di "
                             + ("templat Word (@templat)." if meta.get("templat") else "naskah."))
            if meta.get("samaran"):
                pesan.append(f"sampul memakai nama samaran «{meta['nama']}» dan nomor «{meta.get('nim', '')}» (@nama: samaran): "
                             "ganti @nama dan @nim di naskah lalu rakit lagi, atau minta mahasiswanya menggantinya sendiri di Word "
                             "sebelum dikumpulkan.")
            hilang = [k for k in norm(str(meta.get("judul", ""))).split() if padat(k) and not _ada(padat(k), sampul)]
            if hilang:
                pesan.append(f"sampul tidak memuat @judul persis (tidak terbaca: {' '.join(hilang)}): samakan judul di "
                             + ("sampul templat Word dengan @judul." if meta.get("templat") else "sampul dengan @judul."))
        ukuran = sorted({(round(float(h.rect.width)), round(float(h.rect.height))) for h in doc})
        for i in range(awal + 1, len(doc) + 1):
            hal = doc[i - 1]
            lebar, tinggi = float(hal.rect.width), float(hal.rect.height)
            potong = sorted(_baris(hal), key=lambda p: -p[1])
            gambar = _gambar(hal)
            jenis = _jenis_nomor([t for y, _x0, _x1, _u, t, _m, _ya in potong if y < TEPI or y > tinggi - TEPI])
            if jenis:
                nomor[i] = jenis
            isi = [p for p in potong if TEPI < p[0] < tinggi - TEPI]
            gambar_isi = [g for g in gambar if g[1] > TEPI and g[0] < tinggi - TEPI]
            if not isi and not gambar_isi:
                kosong.append(i)
            if any(x0 < BATAS_TEPI or x1 > lebar - BATAS_TEPI for _, x0, x1, _, _, _, _ in isi):
                meluap.append(i)
            besar = {}  # baris berhuruf lebih besar dari matan = judul
            for y, _x0, _x1, u, t, _m, _ya in isi:
                if u > float(fmt["matan"]) + 0.5:
                    besar.setdefault(round(y), []).append(t)
            if not belakang and any("".join(sorted(padat("".join(t)))) in judul_belakang for t in besar.values()):
                belakang = True
            elif belakang and not besar and isi and (sum(len(t.split()) for _, _, _, _, t, _, _ in isi) < SISA_KATA
                                                     or _jumlah_baris(isi, float(fmt["matan"])) <= SISA_BARIS):
                sisa.append(i)
            matan = [p for p in isi if p[3] >= batas]
            if matan:
                y0 = min(p[0] for p in matan)
                akhir = "".join(t for y, _x0, _x1, _u, t, _m, _ya in matan if abs(y - y0) < 3).strip()
                while re.search(r"\([^()]{1,4}\)$", akhir):   # nomor catatan kaki «(١)» sesudah «:»
                    akhir = re.sub(r"\s*\([^()]{1,4}\)$", "", akhir)
                batas_rumus = float(fmt.get("latin", 12))  # #E baris sendiri = latin + 1; catatan kaki = latin - 2
                disusul_isi = any(TEPI < puncak < y0 for _, puncak in gambar) or any(
                    TEPI < y < y0 - 2 and u >= batas_rumus and math for y, _x0, _x1, u, _t, math, _ya in potong)
                if akhir.endswith(":") and not disusul_isi:   # disusul gambar #G atau rumus #E = tidak terpisah
                    ujung.append(i)
    if hindi:
        salah = [i for i, j in nomor.items() if j is JenisNomor.LATIN]
    else:
        pertama = min((i for i, j in nomor.items() if j is JenisNomor.LATIN), default=None)
        abjad = rencana["abjad"] if "abjad" in rencana else meta.get("nomor") in ("abjad", "mukadimah")
        salah = [i for i, j in nomor.items()
                 if j is not JenisNomor.LATIN and not (abjad and j is JenisNomor.LAIN and (pertama is None or i < pertama))]
    if salah:
        jenis, lawan = ("0123", "٠١٢٣ (bawaan)") if hindi else ("bukan 0123", "0123 (@angka: latin)")
        pesan.append(f"nomor halaman tercetak {jenis} padahal @angka {lawan} di {len(salah)} halaman "
                     f"(halaman PDF ke-{', '.join(map(str, salah[:5]))}{' …' if len(salah) > 5 else ''}): rakit lagi.")
    if len(ukuran) > 1:   # mis. sampul @templat Letter di depan isi A4: cetakan berlainan ukuran
        pesan.append("ukuran kertas di PDF ini bercampur (" + "، ".join(f"{w}×{h} pt" for w, h in ukuran)
                     + "): semua halaman semestinya A4; rakit lagi, masih begitu → sebut di laporan akhir.")
    if kosong:
        pesan.append(f"halaman kosong (tanpa isi) di halaman PDF ke-{', '.join(map(str, kosong))}: "
                     "buka halamannya (`pratinjau`); #H berlebih di naskah → buang, tidak ada → sebut di laporan akhir.")
    if meluap:
        pesan.append(f"teks meluap ke tepi kertas di halaman PDF ke-{', '.join(map(str, meluap))}: "
                     "periksa tata letak (tabel #J atau tautan panjang) dengan `pratinjau`.")
    if sisa:
        pesan.append(f"halaman sisa di المصادر/الفهارس (kurang dari {SISA_KATA} kata atau paling banyak {SISA_BARIS} baris "
                     f"lanjutan tabel atau daftar halaman sebelumnya) di halaman PDF ke-{', '.join(map(str, sisa))}: lihat lewat `pratinjau`; فهرس الموضوعات "
                     "yang meluap → @maudhuat: titik, فهرس yang tiap kali mulai halaman baru → @fihris: sambung, lalu rakit "
                     "lagi; masih begitu → sebut di laporan akhir.")
    if ujung:
        pesan.append(f"baris terakhir matan berakhir «:» (pengantar terpisah dari isinya di halaman berikutnya) di halaman "
                     f"PDF ke-{', '.join(map(str, ujung))}: lihat halamannya; perlu → pendekkan/panjangkan paragraf sebelumnya.")
    return pesan


def betulkan(pdf):
    """Tulis ulang peta glyph -> huruf tiap huruf Word (Type0) di `pdf`. Hasil: jumlah glyph yang petanya diubah."""
    import pymupdf
    from pathlib import Path
    daftar = huruf.berkas() if os.name == "nt" else {}
    sudah, ubah = set(), 0
    with pymupdf.open(stream=Path(pdf).read_bytes(), filetype="pdf") as doc:
        for i in range(len(doc)):
            for f in doc.get_page_fonts(i, full=True):
                xref = f[0]
                if doc.xref_get_key(xref, "Subtype") != ("name", "/Type0"):
                    continue
                tu_jenis, tu_val = doc.xref_get_key(xref, "ToUnicode")
                if tu_jenis != "xref":
                    continue
                m_tu = _REF_PDF.match(tu_val)
                if not m_tu:
                    continue
                tu_xref = int(m_tu.group(1))
                if tu_xref in sudah:
                    continue
                sudah.add(tu_xref)
                lama = _peta(doc.xref_stream(tu_xref).decode("latin1"))
                _, bf_val = doc.xref_get_key(xref, "BaseFont")
                basefont = bf_val.lstrip("/")
                # huruf berangka juga: Word memetakan glyph angka Arab ٠-٩ sebagian huruf (Sakkal Majalla, kepala halaman) ke 0-9
                asli = (_isi_glyph(basefont, daftar)
                        if any(ARAB.search(s) or s.isdigit() for s in lama.values()) else {})
                gid = _gid(doc, xref)
                baru = {}
                for g, s in lama.items():
                    teks, _kode = asli.get(gid(g), (None, None))
                    # Word memetakan glyph menurut kemunculan pertamanya: ligatur «نا» bisa jadi «نًّ», syaddah jadi «ن».
                    # Huruf yang digambar glyph itu (dari font) menang kalau hurufnya (tanpa harakat) berbeda
                    if teks and ARAB.search(teks) and _dasar(teks) != _dasar(s):
                        s = teks
                    # glyph sambungan berisi beberapa huruf Arab (juga ﷺ = «صلى الله عليه وسلم»): dibalik, supaya kembali
                    # urut sesudah dibalik pembaca PDF
                    if len(s) > 1 and ARAB.search(s):
                        s = s[::-1]
                    ubah += s != lama[g]
                    baru[g] = s
                doc.update_stream(tu_xref, _cmap(baru))
        with sementara(pdf) as part:
            doc.save(str(part), deflate=True)
    return ubah
