# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pemeriksaan PDF sesudah rakit (`teks_pdf.periksa`, dipanggil `rakit` sesudah Word menyimpan PDF) pada PDF Word asli
`contoh/jebakan/sumber_word.pdf` (= `rakit contoh`: sampul qism, nomor halaman ٠١٢٣, nim «000000000»). Yang
ditangkap: PDF tercetak 0123 tanpa @angka, sampul templat «بيع العربون» padahal @judul «حكم بيع العربون», sampul
templat mencetak «المجموعة (......)», dan pengantar «أدلة القول الأول:» sendirian di dasar halaman. Teks PDF Word tidak
tersalin persis, jadi yang diuji juga bahwa PDF yang benar tidak diperingatkan."""
import json, os, re, struct, sys, tempfile
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR / "mesin"))
import pymupdf, teks_pdf
if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding="utf8")

PDF = AKAR / "contoh" / "jebakan" / "sumber_word.pdf"
FORMAT = json.loads((AKAR / "mesin" / "format.json").read_text(encoding="utf8"))["imam_ayat16"]
META = {"judul": "مثال: توحيد الربوبية", "nim": "000000000", "angka": "hindi"}   # @… contoh/naskah.txt
LATIN = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_PNG_1X1 = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 1, 1), False).tobytes("png")


def tulis(tujuan, tambahan=None, latin=False, gambar=None, halaman_baru=False):
    """Salinan PDF contoh. tambahan = teks Helvetica {halaman (mulai 1): [(x, y_bawah, ukuran, teks)]}; latin = semua angka
    ٠-٩ tersalin 0-9, seperti PDF yang nomor halamannya tercetak 0123; gambar = {halaman: (x, y_bawah, lebar, tinggi)}
    satu gambar abu-abu 1×1 piksel yang direntang ke kotak itu (seperti #G); halaman_baru = satu halaman kosong
    seukuran isi di akhir (halaman 8) sebelum teks ditambahkan."""
    tambahan = tambahan or {}
    gambar = gambar or {}
    with pymupdf.open(str(PDF)) as doc:
        if halaman_baru:
            doc.new_page(width=doc[1].rect.width, height=doc[1].rect.height)
        for n in set(tambahan) | set(gambar):
            hal = doc[n - 1]
            tinggi = float(hal.rect.height)
            for x, y, u, t in tambahan.get(n, []):
                hal.insert_text((x, tinggi - y), t, fontname="helv", fontsize=u)
            if n in gambar:
                x, y, lb, tg = gambar[n]
                hal.insert_image(pymupdf.Rect(x, tinggi - (y + tg), x + lb, tinggi - y), stream=_PNG_1X1)
        if latin:
            sudah = set()
            for i in range(len(doc)):
                for f in doc.get_page_fonts(i, full=True):
                    tu_j, tu_v = doc.xref_get_key(f[0], "ToUnicode")
                    if tu_j == "xref":
                        m = re.match(r"(\d+)\s+\d+\s+R", tu_v)
                        if m and int(m.group(1)) not in sudah:
                            tx = int(m.group(1))
                            sudah.add(tx)
                            peta = teks_pdf._peta(doc.xref_stream(tx).decode("latin1"))
                            doc.update_stream(tx, teks_pdf._cmap({g: s.translate(LATIN) for g, s in peta.items()}))
        doc.save(str(tujuan), deflate=True)
    return tujuan


def utama():
    gagal, diuji = [], []

    def uji(nama, pdf, meta, harus, cetak=None):
        """harus: potongan pesan yang wajib ada, satu per peringatan (kosong = tidak boleh ada peringatan).
        cetak = rencana cetak bahan rakit (olah.rencana_cetak), mis. judul bagian sesudah isi."""
        diuji.append(nama)
        pesan = teks_pdf.periksa(pdf, {"meta": {**META, **meta}, "format": FORMAT, **({"cetak": cetak} if cetak else {})})
        if len(pesan) != len(harus) or not all(any(h in p for p in pesan) for h in harus):
            gagal.append(nama)
            print(f"GAGAL {nama}: harus {harus}, dapat {pesan}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        uji("PDF contoh benar: tanpa peringatan (nim 000000000 bukan isian kosong)", PDF, {}, [])
        uji("@nama: samaran: nama samaran di sampul diperingatkan", PDF, {"samaran": "ya", "nama": "محمد بن فلان الفلاني"},
            ["nama samaran"])
        uji("@angka latin, nomor halaman tercetak ٠١٢٣", PDF, {"angka": "latin"}, ["tercetak bukan 0123"])
        uji("nomor halaman tercetak 0123 tanpa @angka", tulis(tmp / "latin.pdf", latin=True), {}, ["tercetak 0123"])
        uji("@judul yang tidak ada di sampul", PDF, {"judul": "مثال: توحيد الألوهية"}, ["الالوهيه"])
        # «تجريبي» (@jenis contoh, tercetak di sampul) tersalin «جترييب» dari PDF Word
        uji("@judul yang hurufnya tersalin tertukar tetap ada di sampul", PDF, {"judul": "مثال تجريبي"}, [])
        uji("@judul yang hurufnya lebih dari sampul", PDF, {"judul": "مثال: توحيد الربوبيات"}, ["الربوبيات"])
        pdf = tulis(tmp / "isian.pdf", {1: [(250, 400, 14, "(......)")], 3: [(300, 120, 18, "qawlan:")],
                                        4: [(300, 120, 18, "qawlan.")]})
        uji("titik-titik isian di sampul, pengantar «:» di dasar halaman 3 (bukan «.» di halaman 4)", pdf, {},
            ["titik-titik isian", "PDF ke-3:"])
        # #G: pengantar «…الآتي:» yang disusul gambar di bawahnya, di halaman yang sama, tidak terpisah dari isinya
        pdf = tulis(tmp / "gambar.pdf", {3: [(300, 400, 18, "qawlan:")]}, gambar={3: (150, 100, 300, 250)})
        uji("pengantar «:» di atas gambar #G: tanpa peringatan", pdf, {}, [])
        pdf = tulis(tmp / "gambar_atas.pdf", {3: [(300, 120, 18, "qawlan:")]}, gambar={3: (150, 300, 300, 250)})
        uji("gambar di atas pengantar «:» di dasar halaman: tetap diperingatkan", pdf, {}, ["PDF ke-3:"])
        # `rakit --fasl 2`: potongan tanpa sampul, halaman 1 = isi (bukan sampul yang dicari @judul-nya)
        with pymupdf.open(str(PDF)) as d:
            d.delete_page(0)
            d.save(str(tmp / "tanpa_sampul.pdf"))
        uji("potongan --fasl tanpa sampul: halaman 1 bukan sampul", tmp / "tanpa_sampul.pdf",
            {"judul": "مثال: توحيد الألوهية", "tanpa_sampul": True}, [])
        # sampul @templat yang tetap Letter di depan isi A4 (sebelum rakit.ps1 menyetel sampulnya A4)
        with pymupdf.open(str(PDF)) as d:
            d[0].set_mediabox(pymupdf.Rect(0, 0, 612, 792))
            d.save(str(tmp / "letter.pdf"))
        uji("sampul Letter di depan isi A4: ukuran kertas bercampur", tmp / "letter.pdf", {}, ["ukuran kertas"])
        # halaman sisa: halaman sesudah judul bagian belakang (المصادر, فهرس; contoh: hal 5-7) tanpa judul dan dengan
        # sedikit kata = lanjutan tabel/daftar yang meluap (فهرس الموضوعات 5 baris). Judul bagian dari rencana cetak contoh
        cetak = {"bagian": [{"jenis": j, "judul": t} for j, t in (("pustaka", "المصادر والمراجع"), ("ayat", "فهرس الآيات القرآنية"),
                                                                   ("alam", "فهرس الأعلام"), ("maudhuat", "فهرس الموضوعات"))]}
        uji("PDF contoh dengan judul bagian belakang: tanpa halaman sisa", PDF, {}, [], cetak)
        baris = [(200, 760 - 28 * i, 18, f"mawdu {i} fi al-bahth 1{i}") for i in range(9)]   # 5 kata tiap baris
        sisa = tulis(tmp / "sisa.pdf", {8: baris[:5]}, halaman_baru=True)
        penuh = tulis(tmp / "sisa_penuh.pdf", {8: baris}, halaman_baru=True)
        judul = tulis(tmp / "sisa_judul.pdf", {8: [(200, 770, 22, "fihris")] + baris[:5]}, halaman_baru=True)
        pesan_sisa = ["halaman sisa di المصادر/الفهارس (kurang dari 40 kata atau paling banyak 5 baris lanjutan tabel atau "
                      "daftar halaman sebelumnya) di halaman PDF ke-8:"]
        uji("halaman terakhir sesudah فهرس berisi 5 baris lanjutan: halaman sisa", sisa, {}, pesan_sisa, cetak)
        # dua entri المصادر yang panjang: 4 baris, lebih dari 40 kata = tetap halaman sisa
        panjang = tulis(tmp / "sisa_panjang.pdf", {8: [(100, 760 - 28 * i, 12, " ".join(["kata"] * 11)) for i in range(4)]},
                        halaman_baru=True)
        uji("halaman 4 baris berkata banyak: halaman sisa", panjang, {}, pesan_sisa, cetak)
        uji("halaman lanjutan 45 kata: bukan halaman sisa", penuh, {}, [], cetak)
        uji("halaman pendek yang diawali judul bagian: bukan halaman sisa", judul, {}, [], cetak)
        uji("tanpa rencana cetak (judul bagian belakang tidak diketahui): tidak dinilai", sisa, {}, [])
        # halaman kosong (tanpa isi teks maupun gambar): diperingatkan
        tulis(tmp / "kosong.pdf", halaman_baru=True)
        uji("halaman kosong tanpa isi", tmp / "kosong.pdf", {}, ["halaman kosong (tanpa isi) di halaman PDF ke-8"])
        # halaman berisi gambar #G saja (tanpa teks): tidak dianggap kosong
        tulis(tmp / "gambar_saja.pdf", gambar={8: (150, 300, 200, 200)}, halaman_baru=True)
        uji("halaman hanya gambar #G tidak dianggap kosong", tmp / "gambar_saja.pdf", {}, [])
        # halaman kosong yang punya logo di kepala halaman (y > tinggi - TEPI) tetap terdeteksi kosong
        tulis(tmp / "kosong_logo_kepala.pdf", gambar={8: (500, 790, 60, 30)}, halaman_baru=True)
        uji("halaman kosong dengan logo kepala tetap terdeteksi kosong", tmp / "kosong_logo_kepala.pdf", {},
            ["halaman kosong (tanpa isi) di halaman PDF ke-8"])
        # teks/rumus meluap mendekati tepi kiri/kanan kertas (< 18 pt dari tepi)
        pdf_kiri = tulis(tmp / "luap_kiri.pdf", {3: [(4, 400, 14, "overflow_left")]})
        uji("teks meluap ke tepi kiri kertas", pdf_kiri, {}, ["meluap ke tepi kertas di halaman PDF ke-3"])
        pdf_kanan = tulis(tmp / "luap_kanan.pdf", {4: [(480, 400, 14, "very_long_formula_overflow_right")]})
        uji("teks/rumus meluap ke tepi kanan kertas", pdf_kanan, {}, ["meluap ke tepi kertas di halaman PDF ke-4"])
        pdf_asal_kanan = tulis(tmp / "luap_asal_kanan.pdf", {4: [(582, 400, 14, "X")]})
        uji("teks pendek di tepi kanan kertas", pdf_asal_kanan, {}, ["meluap ke tepi kertas di halaman PDF ke-4"])
    if gagal:
        sys.exit(f"{len(gagal)} uji PDF gagal: " + "; ".join(gagal))
    print(f"uji pdf: {len(diuji)} skenario sesuai")



def _kemas_sfnt(tabel: dict[bytes, bytes]) -> bytes:
    urut = sorted(tabel.items())
    n = len(urut)
    p2 = 1 << (n.bit_length() - 1) if n else 0
    kepala = struct.pack(">4sHHHH", b"\x00\x01\x00\x00", n, p2 * 16, p2.bit_length() - 1 if p2 else 0, n * 16 - p2 * 16)
    rekord, badan = bytearray(), bytearray()
    off = 12 + n * 16
    for tag, isi in urut:
        rekord += struct.pack(">4sIII", tag, 0, off, len(isi))
        pad = (-len(isi)) & 3
        badan += isi + b"\x00" * pad
        off += len(isi) + pad
    return kepala + bytes(rekord) + bytes(badan)


def _tabel_name(nama_ps: str, *, mac_roman: bool = False) -> bytes:
    if mac_roman:
        pid, eid, lid, enc = 1, 0, 0, "mac_roman"
    else:
        pid, eid, lid, enc = 3, 1, 0x0409, "utf-16-be"
    entri = [(1, nama_ps.split("-")[0].encode(enc)), (6, nama_ps.encode(enc))]
    rek, str_buf = bytearray(), bytearray()
    for nid, data in entri:
        rek += struct.pack(">HHHHHH", pid, eid, lid, nid, len(data), len(str_buf))
        str_buf += data
    return struct.pack(">HHH", 0, len(entri), 6 + len(rek)) + bytes(rek) + bytes(str_buf)


def _tabel_cmap_fmt4(peta: dict[int, int], *, pakai_range_offset: set[int] | frozenset[int] = frozenset()) -> bytes:
    items = sorted(peta.items())
    nseg = len(items) + 1
    ends = [cp for cp, _ in items] + [0xFFFF]
    starts = [cp for cp, _ in items] + [0xFFFF]
    deltas, ranges, ga = [], [], []
    for idx, (cp, gid) in enumerate(items):
        if cp in pakai_range_offset:
            deltas.append(0)
            ranges.append((nseg - idx + len(ga)) * 2)
            ga.append(gid)
        else:
            deltas.append((gid - cp) & 0xFFFF)
            ranges.append(0)
    deltas.append(1)
    ranges.append(0)
    panjang = 16 + nseg * 8 + len(ga) * 2
    sub = (
        struct.pack(">HHHHHHH", 4, panjang, 0, nseg * 2, 2, 0, max(0, nseg * 2 - 2))
        + struct.pack(f">{nseg}H", *ends)
        + struct.pack(">H", 0)
        + struct.pack(f">{nseg}H", *starts)
        + struct.pack(f">{nseg}H", *deltas)
        + struct.pack(f">{nseg}H", *ranges)
        + (struct.pack(f">{len(ga)}H", *ga) if ga else b"")
    )
    return struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub


def _tabel_cmap_fmt12(grup: list[tuple[int, int, int]]) -> bytes:
    sub = struct.pack(">HHIII", 12, 0, 16 + 12 * len(grup), 0, len(grup)) + b"".join(
        struct.pack(">III", s, e, g) for s, e, g in grup
    )
    return struct.pack(">HHHHI", 0, 1, 3, 10, 12) + sub


def _tabel_gsub_sintetis() -> bytes:
    cov0 = struct.pack(">HH3H", 1, 3, 10, 11, 12)
    st0 = struct.pack(">HHH3H", 2, 12, 3, 20, 21, 13) + cov0
    lk0 = struct.pack(">HHHH", 1, 0, 1, 8) + st0
    cov1 = struct.pack(">HHHHH", 2, 1, 12, 12, 0)
    st1 = struct.pack(">HHh", 1, 6, 10) + cov1
    lk1 = struct.pack(">HHHH", 1, 0, 1, 8) + st1
    cov2 = struct.pack(">HHHH", 1, 2, 10, 20)
    ls0 = struct.pack(">HHHHH", 1, 4, 31, 2, 22)
    ls1 = struct.pack(">HHHHH", 1, 4, 30, 2, 21)
    lig_st = struct.pack(">HHHHH", 1, 10, 2, 18, 28) + cov2 + ls0 + ls1
    ext_st = struct.pack(">HHI", 1, 4, 8) + lig_st
    lk2 = struct.pack(">HHHH", 7, 0, 1, 8) + ext_st
    lookups = (lk0, lk1, lk2)
    off = 2 + 2 * len(lookups)
    offs = []
    for lk in lookups:
        offs.append(off)
        off += len(lk)
    ll = struct.pack(f">H{len(lookups)}H", len(lookups), *offs) + b"".join(lookups)
    return struct.pack(">HHHHH", 1, 0, 10, 12, 14) + struct.pack(">HH", 0, 0) + ll


def _font_lokal_nyata() -> Path | None:
    calon = [AKAR / "mesin" / "UthmanicHafs_V22.ttf"]
    if os.name == "nt":
        win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        calon += [win_fonts / "trado.ttf", win_fonts / "arial.ttf"]
    else:
        calon += [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/freefont/FreeSans.ttf"),
        ]
    return next((p for p in calon if p.is_file()), None)


def test_sfnt_pembaca_glyph() -> None:
    with tempfile.TemporaryDirectory(prefix="bahts-sfnt-") as td:
        tmp = Path(td)
        font4 = tmp / "bahts_fmt4.ttf"
        font4.write_bytes(_kemas_sfnt({
            b"name": _tabel_name("BahtsTest-Regular"),
            b"cmap": _tabel_cmap_fmt4({0x0644: 10, 0x0627: 11, 0x0628: 12, 0xFEFB: 13}, pakai_range_offset={0x0628}),
            b"GSUB": _tabel_gsub_sintetis(),
        }))
        st4 = font4.stat()
        info4 = teks_pdf._peta_berkas_ttf(str(font4), st4.st_mtime_ns, st4.st_size)
        assert info4 is not None
        ps4, peta4 = info4
        assert ps4 == "BahtsTest-Regular"
        assert (peta4[10], peta4[11], peta4[12], peta4[13]) == ("ل", "ا", "ب", "لا")
        assert (peta4[20], peta4[21], peta4[22]) == ("ل", "ا", "ب")
        assert (peta4[30], peta4[31]) == ("لا", "لب")
        assert teks_pdf._isi_glyph("ABCDE+BahtsTest-Regular", {"BahtsTest": font4}) == peta4
        assert teks_pdf._isi_glyph("ABCDE+BahtsTest-Reg", {"BahtsTest": font4}) == peta4
        assert teks_pdf._isi_glyph("ABCDE+HurufLain-Regular", {"BahtsTest": font4}) == {}

        font12 = tmp / "bahts_fmt12.ttf"
        font12.write_bytes(_kemas_sfnt({
            b"name": _tabel_name("BahtsFmt12-Bold", mac_roman=True),
            b"cmap": _tabel_cmap_fmt12([(0x0645, 0x0646, 5), (0x10400, 0x10400, 7)]),
        }))
        st12 = font12.stat()
        info12 = teks_pdf._peta_berkas_ttf(str(font12), st12.st_mtime_ns, st12.st_size)
        assert info12 is not None
        ps12, peta12 = info12
        assert ps12 == "BahtsFmt12-Bold"
        assert (peta12[5], peta12[6], peta12[7]) == ("م", "ن", "\U00010400")

    nyata = _font_lokal_nyata()
    if nyata is not None:
        st_n = nyata.stat()
        info_n = teks_pdf._peta_berkas_ttf(str(nyata), st_n.st_mtime_ns, st_n.st_size)
        assert info_n is not None
        ps_n, peta_n = info_n
        assert ps_n and peta_n
        keluarga = ps_n.split("-")[0]
        assert teks_pdf._isi_glyph(f"XYZAB+{ps_n}", {keluarga: nyata}) == peta_n
        if nyata.name == "UthmanicHafs_V22.ttf":
            assert "ا" in peta_n.values()
            assert any(len(v) > 1 for v in peta_n.values())


def test_sfnt_font_rusak() -> None:
    with tempfile.TemporaryDirectory(prefix="bahts-sfnt-rusak-") as td:
        tmp = Path(td)
        kosong = tmp / "kosong.ttf"
        kosong.write_bytes(b"")
        sampah = tmp / "sampah.ttf"
        sampah.write_bytes(b"bukan-font-sfnt-sama-sekali")
        tanpa_name = tmp / "tanpa_name.ttf"
        tanpa_name.write_bytes(_kemas_sfnt({b"cmap": _tabel_cmap_fmt4({0x0627: 5})}))
        dir_potong = tmp / "dir_potong.ttf"
        dir_potong.write_bytes(struct.pack(">4sHHHH", b"\x00\x01\x00\x00", 8, 64, 3, 64) + b"\x00" * 10)
        tabel_potong = tmp / "tabel_potong.ttf"
        tabel_potong.write_bytes(
            struct.pack(">4sHHHH", b"\x00\x01\x00\x00", 2, 32, 1, 0)
            + struct.pack(">4sIII", b"name", 0, 9999, 40)
            + struct.pack(">4sIII", b"GSUB", 0, 9999, 40)
        )
        gsub_potong = tmp / "gsub_potong.ttf"
        gsub_potong.write_bytes(_kemas_sfnt({
            b"name": _tabel_name("BahtsFallback-Regular"),
            b"cmap": _tabel_cmap_fmt4({0x0627: 9}),
            b"GSUB": b"\x00\x01\x00\x00\x00\x0a",
        }))
        utuh = tmp / "utuh.ttf"
        utuh.write_bytes(_kemas_sfnt({
            b"name": _tabel_name("BahtsFallback-Regular"),
            b"cmap": _tabel_cmap_fmt4({0x0627: 9}),
        }))

        st_tn = tanpa_name.stat()
        assert teks_pdf._peta_berkas_ttf(str(tanpa_name), st_tn.st_mtime_ns, st_tn.st_size) is None

        semua_rusak = {
            f"BahtsFallback-{i}": p
            for i, p in enumerate((kosong, sampah, tanpa_name, dir_potong, tabel_potong, gsub_potong))
        }
        assert teks_pdf._isi_glyph("ABCDE+BahtsFallback-Regular", semua_rusak) == {}
        campur = {**semua_rusak, "BahtsFallback-Utuh": utuh}
        assert teks_pdf._isi_glyph("ABCDE+BahtsFallback-Regular", campur) == {9: "ا"}


def test_uji_pdf():
    utama()


if __name__ == "__main__":
    utama()
    test_sfnt_pembaca_glyph()
    test_sfnt_font_rusak()
