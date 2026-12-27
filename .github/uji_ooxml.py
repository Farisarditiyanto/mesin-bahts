# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tes lintas-platform generator `.docx` murni Python (`mesin/ooxml.py` + `mesin/ooxml_xml.py`) tanpa Word COM.

Memverifikasi integritas ZIP, validitas XML, konsistensi `mc:Ignorable`, relasi `r:id`/`r:embed`, sampul (`qism`,
`mahad`, `tengah`, `templat`, `--fasl`), kepala halaman (`klasik`, `bagian`, `kotak`, `-`, `@nomor: abjad`),
catatan kaki (garis pemisah 4,5 cm, tanda kustom, ayat, Latin LTR), tabel `#J`, gambar `#G`, kotak `#T`,
daftar `#-`, bait `#V`, `#L`, `المصادر`, `الملاحق`, dan seluruh bentuk `فهرس`."""
from __future__ import annotations

import os, re, subprocess, sys, tempfile, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from bantu import REPO

MESIN = REPO / "mesin"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"

# PNG 1x1 valid minimal untuk uji #G
_PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _cek_zip_ooxml(jalur: Path) -> tuple[dict[str, bytes], ET.Element, ET.Element]:
    with zipfile.ZipFile(jalur) as z:
        assert z.testzip() is None, f"ZIP rusak: {jalur}"
        entri = {n: z.read(n) for n in z.namelist()}
    assert {"[Content_Types].xml", "word/document.xml", "word/footnotes.xml", "word/_rels/document.xml.rels"} <= set(entri)
    for nama, data in entri.items():
        if not nama.endswith((".xml", ".rels")):
            continue
        root = ET.fromstring(data)
        ign = root.get(MC + "Ignorable")
        if ign:
            mulai = data.find(b"?>")
            mulai = mulai + 2 if mulai >= 0 else 0
            tag_awal = data[mulai:data.find(b">", mulai) + 1].decode("utf-8", errors="ignore")
            dekl = set(re.findall(r"xmlns:([A-Za-z0-9_.-]+)=", tag_awal))
            hilang = [p for p in ign.split() if p not in dekl]
            assert not hilang, f"{nama}: mc:Ignorable memuat prefix tak dideklarasikan {hilang}"
    rels_root = ET.fromstring(entri["word/_rels/document.xml.rels"])
    rel_map = {el.get("Id"): el.get("Target") for el in rels_root.findall(REL_NS + "Relationship")}
    doc = ET.fromstring(entri["word/document.xml"])
    for node in doc.iter():
        for attr in (R + "id", R + "embed"):
            rid = node.get(attr)
            if rid:
                assert rid in rel_map, f"rId tak terdaftar di document.xml.rels: {rid}"
                target = "word/" + str(rel_map[rid]).lstrip("/")
                assert target in entri, f"Target relasi hilang dari ZIP: {target}"
    fn = ET.fromstring(entri["word/footnotes.xml"])
    return entri, doc, fn


def _bangun_dari_naskah(tmp: Path, nama: str, naskah: str, gambar: bool = False) -> tuple[dict[str, bytes], ET.Element, ET.Element, dict]:
    if str(MESIN) not in sys.path:
        sys.path.insert(0, str(MESIN))
    import olah, ooxml

    folder = tmp / nama
    folder.mkdir(parents=True, exist_ok=True)
    if gambar:
        (folder / "bagan.png").write_bytes(_PNG_1X1)
    (folder / "naskah.txt").write_text(naskah, encoding="utf-8")
    cek = olah.periksa(folder)
    assert not cek.ctx.galat, f"cek galat pada {nama}: {cek.ctx.galat}"
    keluar = folder / "draft.docx"
    meta = ooxml.rakit_docx(cek.bahan, keluar)
    entri, doc, fn = _cek_zip_ooxml(keluar)
    return entri, doc, fn, meta


def _teks_xml(root: ET.Element) -> str:
    return "".join(t.text or "" for t in root.iter(W + "t"))


def test_ooxml_contoh_dan_catatan() -> None:
    if str(MESIN) not in sys.path:
        sys.path.insert(0, str(MESIN))
    import olah, ooxml

    cek = olah.periksa(REPO / "contoh")
    assert not cek.ctx.galat
    with tempfile.TemporaryDirectory(prefix="bahts-ooxml-") as td:
        out = Path(td) / "contoh.docx"
        meta = ooxml.rakit_docx(cek.bahan, out)
        entri, doc, fn = _cek_zip_ooxml(out)
        assert meta["berkas"] == "contoh" and meta["n_catatan"] == 2
        assert meta["kepala"] == "klasik" and meta["sampul"] == "qism"
        # Separator catatan kaki: id="-1" dengan garis atas & right indent > 0
        sep = fn.find(f"{W}footnote[@{W}id='-1']")
        assert sep is not None
        assert sep.find(f".//{W}pBdr/{W}top") is not None
        ind = sep.find(f".//{W}ind")
        assert ind is not None and int(ind.get(W + "right", "0")) > 4000
        # Custom-mark footnotes di body & footnotes.xml
        refs = doc.findall(f".//{W}footnoteReference[@{W}customMarkFollows='1']")
        assert len(refs) == 2
        assert len(fn.findall(f"{W}footnote")) >= 4  # -1, 0, 1, 2
        assert "المملكة العربية" not in _teks_xml(doc)  # qism bukan mahad
        assert any("header_klasik" in n for n in entri)


def test_ooxml_ragam_sampul_dan_kepala() -> None:
    dasar = (
        "@judul: بحث تجريبي - دراسة مقارنة\n@nama: طالب\n@nim: 4412345\n@musyrif: د. أحمد\n@jabatan: أستاذ مشارك\n"
        "@jenis: بحث صفي\n@fasl: الفصل الدراسي الأول\n\n"
        "#K الإهداء\nإهداء قصير.\n\n#K المقدمة\nنص المقدمة.\n\n"
        "#F الفصل الأول: التمهيد\nفقرة أولى.\n\n#K الخاتمة\nخاتمة.\n\n"
        "#R المصادر والمراجع\n- كتاب تجريبي، المؤلف، دار النشر، ١٤٤٠هـ.\n"
    )
    with tempfile.TemporaryDirectory(prefix="bahts-ooxml-sk-") as td:
        tmp = Path(td)
        # 1. mahad + kepala kotak + nomor abjad + maudhuat awal
        entri_m, doc_m, _, meta_m = _bangun_dari_naskah(
            tmp, "mahad",
            "@sampul: mahad\n@kepala: kotak\n@kepala_judul: عنوان قصير\n@nomor: abjad\n@maudhuat_letak: awal\n" + dasar,
        )
        teks_m = _teks_xml(doc_m)
        assert "الملكة العربية" not in teks_m and "المملكة العربية" in teks_m
        assert meta_m["abjad"] is True and meta_m["kepala"] == "kotak"
        hdr_kotak = [v for k, v in entri_m.items() if "header_kotak" in k]
        assert hdr_kotak and "عنوان قصير" in hdr_kotak[0].decode("utf-8") and "عنوان البحث" not in hdr_kotak[0].decode("utf-8")
        assert doc_m.find(f".//{W}pgNumType[@{W}fmt='arabicAbjad']") is not None
        assert doc_m.find(f".//{W}bookmarkStart[@{W}name='t_maudhuat']") is not None

        # 2. tengah + logo + kepala bagian + basmalah
        entri_t, doc_t, _, meta_t = _bangun_dari_naskah(
            tmp, "tengah",
            "@sampul: tengah\n@qism: قسم الفقه\n@kepala: bagian\n@basmalah: ya\n" + dasar,
        )
        assert meta_t["sampul"] == "tengah" and meta_t["basmalah"] is True
        assert any("header_bag_" in k for k in entri_t)
        assert "\ufdfd" in _teks_xml(doc_t)
        assert len(doc_t.findall(f".//{W}drawing")) >= 1

        # 3. qism + isyraf bawah + logo berwarna + kepala - + basmalah utsmani
        entri_q, doc_q, _, meta_q = _bangun_dari_naskah(
            tmp, "qism_bawah",
            "@sampul: qism\n@logo: berwarna\n@isyraf: bawah\n@qism: قسم الفقه\n@kepala: -\n@basmalah: utsmani\n" + dasar,
        )
        teks_q = _teks_xml(doc_q)
        assert "قسم الفقه" in teks_q and "تحت إشراف:" in teks_q
        assert entri_q["word/media/image2.png"] == (MESIN / "logo_berwarna.png").read_bytes()
        assert meta_q["basmalah"] is True and meta_q["basmalah_utsmani"] is True
        # Regresi: tidak ada <w:spacing> ganda di dalam satu <w:pPr> (khususnya paragraf pemisah basmalah)
        assert all(len(ppr.findall(W + "spacing")) <= 1 for ppr in doc_q.findall(f".//{W}pPr"))


def test_ooxml_blok_lengkap_dan_fihris() -> None:
    naskah = (
        "@judul: اختبار العناصر\n@nama: باحث\n@nim: -\n@musyrif: -\n@malahiq: akhir\n"
        "@fihris_ayat: surah\n@fihris_hadits: titik\n@format: baku\n@rujukan_ayat: catatan\n\n"
        "#K المقدمة\n"
        "فقرة عربية بها مرجع[^انظر: Smith, Journal of Law, Vol. 3, 2022, p. 15.].\n\n"
        "#B المبحث الأول\n"
        "#M المطلب الأول\n"
        "#S أولا: العناصر\n"
        "قال تعالى: {Q:1:2}[^سورة الفاتحة، آية: ٢.].\n\n"
        "#J البند | العدد\n"
        "#J الأول | 15\n\n"
        "#G bagan.png | 6 | شكل تجريبي\n\n"
        "#T فائدة | نص الفائدة داخل الصندوق.\n\n"
        "#T تنبيه | نص التنبيه.\n\n"
        "#- raqm العنصر الأول.\n"
        "#- العنصر الثاني.\n\n"
        "#V على قدر أهل العزم تأتي العزائم | وتأتي على قدر الكرام المكارم\n\n"
        "#L **Abstract**\n"
        "#L This is a short English abstract for testing LTR runs.\n\n"
        "#K الخاتمة\nنتائج البحث.\n\n"
        "#K الملاحق\nنص الملحق.\n\n"
        "#R المصادر والمراجع\n"
        "- كتاب تجريبي، المؤلف، دار النشر، ١٤٤٠هـ.\n"
    )
    with tempfile.TemporaryDirectory(prefix="bahts-ooxml-blok-") as td:
        _, doc, fn, meta = _bangun_dari_naskah(Path(td), "blok", naskah, gambar=True)
        assert meta["n_catatan"] == 2
        # Tabel #J + #V + fihris
        assert len(doc.findall(f".//{W}tbl")) >= 2
        # Gambar #G
        assert len(doc.findall(f".//{W}drawing")) >= 1
        # Kotak #T: border single & double
        assert doc.find(f".//{W}pBdr/{W}top[@{W}val='single']") is not None
        assert doc.find(f".//{W}pBdr/{W}top[@{W}val='double']") is not None
        # Daftar #- hanging indent
        assert any(int(el.get(W + "hanging", "0")) > 0 for el in doc.findall(f".//{W}ind"))
        # Latin #L memakai Times New Roman & tanpa <w:bidi/>
        assert any(rf.get(W + "ascii") == "Times New Roman" for rf in doc.findall(f".//{W}rFonts"))
        # Latin LTR di catatan kaki: run berisi 'Smith' eksplisit LTR (tanpa <w:rtl/> atau <w:rtl w:val="0"/>)
        smith_runs = [r for r in fn.findall(f".//{W}r") if "Smith" in "".join(t.text or "" for t in r.findall(W + "t"))]
        assert smith_runs and all((rt := r.find(f"{W}rPr/{W}rtl")) is None or rt.get(W + "val") == "0" for r in smith_runs)
        # الملاحق dan الفهارس masuk dokumen
        teks = _teks_xml(doc)
        assert "الملاحق" in teks and "فهرس الآيات" in teks and "فهرس الموضوعات" in teks
    import blok, ooxml
    assert set(ooxml._KOTAK_GARIS) == set(blok.KOTAK)


def test_kosongkan_penulis_raw_copy_dan_idempoten() -> None:
    if str(MESIN) not in sys.path:
        sys.path.insert(0, str(MESIN))
    import rakit

    core_xml = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"'
        b' xmlns:dc="http://purl.org/dc/elements/1.1/">'
        b"<dc:title>Bahts Uji</dc:title>"
        b"<dc:creator>Author</dc:creator>"
        b"<cp:lastModifiedBy>Reviewer</cp:lastModifiedBy>"
        b"</cp:coreProperties>"
    )
    doc_xml = b'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>'

    with tempfile.TemporaryDirectory(prefix="bahts-zip-patch-") as td:
        docx = Path(td) / "uji.docx"
        with zipfile.ZipFile(docx, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("docProps/core.xml", core_xml, compress_type=zipfile.ZIP_DEFLATED)
            z.writestr("word/document.xml", doc_xml, compress_type=zipfile.ZIP_DEFLATED)
            z.writestr("word/media/logo.png", _PNG_1X1, compress_type=zipfile.ZIP_STORED)

        rakit._kosongkan_penulis(docx)

        with zipfile.ZipFile(docx, "r") as z:
            assert z.testzip() is None
            core_baru = z.read("docProps/core.xml")
            root = ET.fromstring(core_baru)
            dc_ns = "{http://purl.org/dc/elements/1.1/}"
            cp_ns = "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}"
            assert (root.findtext(dc_ns + "creator") or "") == ""
            assert (root.findtext(cp_ns + "lastModifiedBy") or "") == ""
            assert root.findtext(dc_ns + "title") == "Bahts Uji"
            png_info = z.getinfo("word/media/logo.png")
            assert png_info.compress_type == zipfile.ZIP_STORED
            assert z.read("word/media/logo.png") == _PNG_1X1
            assert z.read("word/document.xml") == doc_xml

        awal_t = docx.stat().st_mtime - 60
        os.utime(docx, (awal_t, awal_t))
        mtime_sebelum = docx.stat().st_mtime_ns
        raw_sebelum = docx.read_bytes()
        rakit._kosongkan_penulis(docx)
        assert docx.stat().st_mtime_ns == mtime_sebelum
        assert docx.read_bytes() == raw_sebelum

        tanpa_core = Path(td) / "tanpa_core.docx"
        with zipfile.ZipFile(tanpa_core, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", doc_xml)
        sebelum_tc = tanpa_core.read_bytes()
        rakit._kosongkan_penulis(tanpa_core)
        assert tanpa_core.read_bytes() == sebelum_tc


def test_ambil_kepala_kotak() -> None:
    if str(MESIN) not in sys.path:
        sys.path.insert(0, str(MESIN))
    import ooxml_xml

    judul = "عنوان تجريبي"
    raw = ooxml_xml.ambil_kepala_kotak(judul)
    root = ET.fromstring(raw)
    teks = _teks_xml(root)
    assert judul in teks
    assert "عنوان البحث" not in teks
    hdr_ps = [
        p for p in root.findall(W + "p")
        if (ps := p.find(f"{W}pPr/{W}pStyle")) is not None and ps.get(W + "val") == "Header"
    ]
    assert hdr_ps
    bottoms = [p.find(f"{W}pPr/{W}pBdr/{W}bottom") for p in hdr_ps]
    assert all(b is not None for b in bottoms)
    assert any(b is not None and b.get(W + "val") == "double" for b in bottoms)


def test_ooxml_terlepas_dari_blok_naskah_shamela() -> None:
    kode = (
        f"import sys; sys.path.insert(0, {str(MESIN)!r}); "
        "import ooxml; "
        "terlarang = sorted({'blok', 'naskah', 'shamela'} & set(sys.modules)); "
        "assert not terlarang, f'modul terlarang ikut termuat: {terlarang}'"
    )
    hasil = subprocess.run([sys.executable, "-c", kode], capture_output=True, text=True, check=False)
    assert hasil.returncode == 0, hasil.stderr or hasil.stdout


if __name__ == "__main__":
    test_ooxml_contoh_dan_catatan()
    test_ooxml_ragam_sampul_dan_kepala()
    test_ooxml_blok_lengkap_dan_fihris()
    test_kosongkan_penulis_raw_copy_dan_idempoten()
    test_ambil_kepala_kotak()
    test_ooxml_terlepas_dari_blok_naskah_shamela()
    print("uji_ooxml: semua lolos")
