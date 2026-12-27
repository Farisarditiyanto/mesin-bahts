# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pembantu XML OOXML (WordprocessingML) dan pengolah templat sampul/kepala untuk `mesin/ooxml.py`."""
from __future__ import annotations

import copy, datetime, gzip, math, re, zipfile
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any

from berkas import ukuran_gambar
from dasar import AD, ARAB, MERUJUK_KATA

MESIN = Path(__file__).resolve().parent

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "w14": "http://schemas.microsoft.com/office/word/2010/wordml",
    "w15": "http://schemas.microsoft.com/office/word/2012/wordml",
    "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    "wpg": "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup",
    "v": "urn:schemas-microsoft-com:vml",
    "o": "urn:schemas-microsoft-com:office:office",
    "w10": "urn:schemas-microsoft-com:office:word",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
}
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
W = f"{{{NS['w']}}}"
R = f"{{{NS['r']}}}"
WP = f"{{{NS['wp']}}}"
A = f"{{{NS['a']}}}"
PIC = f"{{{NS['pic']}}}"

for _pfx, _uri in NS.items():
    if _pfx not in ("rel", "ct"):
        ET.register_namespace(_pfx, _uri)

A4_W = 11906
A4_H = 16838
QF = "KFGQPC HAFS Uthmanic Script"
HURUF_KEPALA = "Sakkal Majalla"


_RE_XMLNS = re.compile(rb'xmlns:([A-Za-z0-9_-]+)="([^"]+)"')
_RE_XMLNS_TAG = re.compile(rb"xmlns:([A-Za-z0-9_.-]+)=")
_RE_MC_IGN_ATTR = re.compile(rb'\s+mc:Ignorable="[^"]*"')
_RE_SPLIT_RUN = re.compile(r"(\t|\x0b)")
_RE_ANGKA_LTR = re.compile(r"[0-9]+(?:[-–][0-9]+)*")
_RE_PRA_LATIN = re.compile(rf"{MERUJUK_KATA}|[\s:؛،]")
_RE_NAMA_THALIBAH = re.compile(r"اسم\s+الطالبة")
_RE_HF_XML = re.compile(r"word/(header|footer)\d+\.xml$")


def daftarkan_ns(xml_bytes: bytes) -> None:
    """Daftarkan semua deklarasi `xmlns:prefix` dalam dokumen templat agar prefix tidak berubah jadi `ns0:`."""
    for pfx, uri in _RE_XMLNS.findall(xml_bytes[:8192]):
        ET.register_namespace(pfx.decode("ascii"), uri.decode("utf-8"))


def cm_twip(cm: float) -> int:
    return round(cm * 566.929133858)


def pt_twip(pt: float) -> int:
    return round(pt * 20)


def pt_hpt(pt: float) -> str:
    return str(round(pt * 2))


def pt_emu(pt: float) -> int:
    return round(pt * 12700)


def angka_cetak(s: str | int, hindi: bool) -> str:
    teks = str(s)
    return teks.translate(AD) if hindi else teks


def tahun_hijri_bawaan(hindi: bool) -> str:
    """Tahun hijriah awal tahun ajaran (1 Agustus) untuk sampul tanpa @tahun."""
    kini = datetime.date.today()
    tahun_m = kini.year if kini.month >= 8 else kini.year - 1
    # Konversi kalender Gregorian -> Hijriah (algoritma Fliegel-Van Flandern / Kuwaiti) pada 1 Agustus
    y, m, d = tahun_m, 8, 1
    jd = (1461 * (y + 4800 + (m - 14) // 12)) // 4 + (367 * (m - 2 - 12 * ((m - 14) // 12))) // 12
    jd -= (3 * ((y + 4900 + (m - 14) // 12) // 100)) // 4
    jd += d - 32075
    l = jd - 1948440 + 10632
    n = (l - 1) // 10631
    l = l - 10631 * n + 354
    j = ((10985 - l) // 5316) * ((50 * l) // 17719) + (l // 5670) * ((43 * l) // 15238)
    l = l - ((30 - j) // 15) * ((17719 * j) // 50) - (j // 16) * ((15238 * j) // 43) + 29
    tahun_h = 30 * n + j - 30
    return f"{angka_cetak(tahun_h, hindi)} هـ"


def el(tag: str, attrs: Mapping[str, str] | None = None, text: str | None = None) -> ET.Element:
    """Buat elemen XML dengan prefix `w:` (bila tanpa `{uri}`)."""
    full = tag if tag.startswith("{") else W + tag
    node = ET.Element(full)
    if attrs:
        for k, v in attrs.items():
            node.set(k if k.startswith("{") else W + k, v)
    if text is not None:
        node.text = text
    return node


def buat_rpr(
    font: str | None = None,
    size_pt: float | None = None,
    bold: bool = False,
    italic: bool = False,
    sup: bool = False,
    rtl: bool | None = True,
    font_cs: str | None = None,
    color: str | None = "000000",
    spacing_pt: float | None = None,
    strike: bool = False,
    rstyle: str | None = None,
    baseline: bool = False,
) -> ET.Element:
    rpr = el("rPr")
    if rstyle:
        rpr.append(el("rStyle", {"val": rstyle}))
    if font or font_cs:
        f_lat = font or font_cs or "Traditional Arabic"
        f_ar = font_cs or font or "Traditional Arabic"
        rpr.append(el("rFonts", {"ascii": f_lat, "hAnsi": f_lat, "cs": f_ar, "hint": "cs" if rtl else "default"}))
    if bold:
        rpr.append(el("b"))
        rpr.append(el("bCs"))
    if italic:
        rpr.append(el("i"))
        rpr.append(el("iCs"))
    if strike:
        rpr.append(el("strike"))
    if color:
        rpr.append(el("color", {"val": color}))
    if spacing_pt is not None:
        rpr.append(el("spacing", {"val": str(pt_twip(spacing_pt))}))
    if size_pt is not None:
        hpt = pt_hpt(size_pt)
        rpr.append(el("sz", {"val": hpt}))
        rpr.append(el("szCs", {"val": hpt}))
    if sup:
        rpr.append(el("vertAlign", {"val": "superscript"}))
    elif baseline:
        rpr.append(el("vertAlign", {"val": "baseline"}))
    if rtl is True:
        rpr.append(el("rtl"))
    elif rtl is False:
        rpr.append(el("rtl", {"val": "0"}))
    return rpr


def _ppr_ind_dan_spasi(
    before_pt: float, after_pt: float, first_twip: int, left_twip: int, right_twip: int,
    hanging_twip: int, line_mult: float, line_exact_pt: float | None,
) -> list[ET.Element]:
    sp_attrs = {"before": str(pt_twip(before_pt)), "after": str(pt_twip(after_pt))}
    if line_exact_pt is not None:
        sp_attrs.update({"line": str(pt_twip(line_exact_pt)), "lineRule": "exact"})
    else:
        sp_attrs.update({"line": str(round(line_mult * 240)) if line_mult != 1.0 else "240", "lineRule": "auto"})
    out = [el("spacing", sp_attrs)]
    ind_attrs: dict[str, str] = {}
    if left_twip:
        ind_attrs["left"] = str(left_twip)
    if right_twip:
        ind_attrs["right"] = str(right_twip)
    if hanging_twip:
        ind_attrs["hanging"] = str(hanging_twip)
    elif first_twip:
        ind_attrs["firstLine"] = str(first_twip)
    if ind_attrs:
        out.append(el("ind", ind_attrs))
    return out


def buat_ppr(
    align: str = "both",
    before_pt: float = 0,
    after_pt: float = 0,
    first_twip: int = 0,
    left_twip: int = 0,
    right_twip: int = 0,
    hanging_twip: int = 0,
    line_mult: float = 1.0,
    line_exact_pt: float | None = None,
    keep_next: bool = False,
    page_break: bool = False,
    rtl: bool = True,
    widow: bool = True,
    borders: Mapping[str, tuple[str, int, int]] | None = None,
    tabs: Sequence[tuple[str, int, str | None]] | None = None,
    pstyle: str | None = None,
) -> ET.Element:
    ppr = el("pPr")
    if pstyle:
        ppr.append(el("pStyle", {"val": pstyle}))
    if keep_next:
        ppr.append(el("keepNext"))
    if page_break:
        ppr.append(el("pageBreakBefore"))
    if widow:
        ppr.append(el("widowControl"))
    if borders:
        pbdr = el("pBdr")
        for sisi, (val, sz, space) in borders.items():
            pbdr.append(el(sisi, {"val": val, "sz": str(sz), "space": str(space), "color": "000000"}))
        ppr.append(pbdr)
    if tabs:
        tb = el("tabs")
        for tval, pos, leader in tabs:
            attrs = {"val": tval, "pos": str(pos)}
            if leader:
                attrs["leader"] = leader
            tb.append(el("tab", attrs))
        ppr.append(tb)
    ppr.append(el("bidi") if rtl else el("bidi", {"val": "0"}))
    for node in _ppr_ind_dan_spasi(before_pt, after_pt, first_twip, left_twip, right_twip, hanging_twip, line_mult, line_exact_pt):
        ppr.append(node)
    if align:
        ppr.append(el("jc", {"val": align}))
    return ppr


def _salin_rpr(rpr: ET.Element) -> ET.Element:
    salinan = ET.Element(rpr.tag, dict(rpr.attrib))
    for anak in rpr:
        salinan.append(ET.Element(anak.tag, dict(anak.attrib)))
    return salinan


@lru_cache(maxsize=16)
def _pola_latin_gabung(pola_latin: str) -> re.Pattern[str]:
    return re.compile(f"(?:{pola_latin})|{_RE_ANGKA_LTR.pattern}")


def _tambah_run_teks(p: ET.Element, teks: str, rpr: ET.Element, salin: bool = True) -> None:
    """Tambahkan satu `<w:r>` dengan penanganan `\\t`, `\\v`/`\\x0b`, dan `xml:space='preserve'`."""
    if not teks:
        return
    r = el("r")
    r.append(_salin_rpr(rpr) if salin else rpr)
    if "\t" not in teks and "\x0b" not in teks:
        t = el("t", text=teks)
        if teks[0].isspace() or teks[-1].isspace() or "  " in teks:
            t.set(XML_SPACE, "preserve")
        r.append(t)
    else:
        for pot in _RE_SPLIT_RUN.split(teks):
            if not pot:
                continue
            if pot == "\t":
                r.append(el("tab"))
            elif pot == "\x0b":
                r.append(el("br"))
            else:
                t = el("t", text=pot)
                if pot[0].isspace() or pot[-1].isspace() or "  " in pot:
                    t.set(XML_SPACE, "preserve")
                r.append(t)
    p.append(r)


def tulis_teks_runs(
    p: ET.Element,
    teks: str,
    font: str,
    size_pt: float,
    bold: bool = False,
    italic: bool = False,
    sup: bool = False,
    rtl: bool = True,
    re_latin: re.Pattern[str] | None = None,
    rasio_latin: float = 12 / 18,
    font_cs: str | None = None,
    color: str | None = "000000",
    ltr_angka: bool = False,
) -> None:
    """Tulis `teks` ke paragraf `p`, memisahkan rentang Latin/DOI jadi Times New Roman LTR berukuran sebanding."""
    if not teks:
        return
    if not rtl or (re_latin is None and not ltr_angka):
        _tambah_run_teks(p, teks, buat_rpr(font, size_pt, bold, italic, sup, rtl, font_cs, color), salin=False)
        return
    pola = _pola_latin_gabung(re_latin.pattern) if (ltr_angka and re_latin) else (_RE_ANGKA_LTR if ltr_angka else re_latin)
    assert pola is not None
    m0 = pola.search(teks)
    if m0 is None:
        _tambah_run_teks(p, teks, buat_rpr(font, size_pt, bold, italic, sup, True, font_cs, color), salin=False)
        return
    rpr_ar = buat_rpr(font, size_pt, bold, italic, sup, True, font_cs, color)
    rpr_lat: ET.Element | None = None
    rpr_ang: ET.Element | None = None
    pos = 0
    for m in pola.finditer(teks, m0.start()):
        awal, ujung = m.start(), m.end()
        if awal > pos:
            _tambah_run_teks(p, teks[pos:awal], rpr_ar)
        pot = m.group()
        pakai_lat = re_latin is not None and bool(re_latin.fullmatch(pot))
        if pakai_lat and ujung < len(teks) and teks[ujung] == ".":
            pra = _RE_PRA_LATIN.sub("", teks[:awal])
            if not ARAB.search(pra):
                ujung += 1
                pot = teks[awal:ujung]
        if pakai_lat:
            if rpr_lat is None:
                rpr_lat = buat_rpr("Times New Roman", math.ceil(size_pt * rasio_latin), bold, italic, sup, False, "Times New Roman", color)
            _tambah_run_teks(p, pot, rpr_lat)
        else:
            if rpr_ang is None:
                rpr_ang = buat_rpr(font, size_pt, bold, italic, sup, False, font_cs, color)
            _tambah_run_teks(p, pot, rpr_ang)
        pos = ujung
    if pos < len(teks):
        _tambah_run_teks(p, teks[pos:], rpr_ar)


def buat_field_page(
    p: ET.Element, font_ascii: str, font_cs: str, size_pt: float, bold: bool = False, rtl: bool = True
) -> None:
    """Sisipkan field `PAGE` dengan `<w:rtl/>` langsung di XML agar angka ٠-٩ pasti benar di Word."""
    rpr = buat_rpr(font_ascii, size_pt, bold=bold, rtl=rtl, font_cs=font_cs)
    for jenis, isi in (("begin", None), ("instr", " PAGE "), ("separate", None), ("text", "1"), ("end", None)):
        r = el("r")
        r.append(_salin_rpr(rpr))
        if jenis in ("begin", "separate", "end"):
            r.append(el("fldChar", {"fldCharType": jenis}))
        elif jenis == "instr":
            t = el("instrText", text=isi)
            t.set(XML_SPACE, "preserve")
            r.append(t)
        else:
            r.append(el("t", text=isi))
        p.append(r)


def buat_drawing(rid: str, cx_emu: int, cy_emu: int, doc_id: int, nama: str) -> ET.Element:
    """Bangun `<w:drawing>` inline PNG/JPG standar OOXML."""
    dr = el("drawing")
    inline = ET.SubElement(dr, WP + "inline", {"distT": "0", "distB": "0", "distL": "0", "distR": "0"})
    ET.SubElement(inline, WP + "extent", {"cx": str(cx_emu), "cy": str(cy_emu)})
    ET.SubElement(inline, WP + "effectExtent", {"l": "0", "t": "0", "r": "0", "b": "0"})
    ET.SubElement(inline, WP + "docPr", {"id": str(doc_id), "name": nama})
    cpr = ET.SubElement(inline, WP + "cNvGraphicFramePr")
    ET.SubElement(cpr, A + "graphicFrameLocks", {"noChangeAspect": "1"})
    gr = ET.SubElement(inline, A + "graphic")
    gd = ET.SubElement(gr, A + "graphicData", {"uri": NS["pic"]})
    pic = ET.SubElement(gd, PIC + "pic")
    nv = ET.SubElement(pic, PIC + "nvPicPr")
    ET.SubElement(nv, PIC + "cNvPr", {"id": str(doc_id), "name": nama})
    ET.SubElement(nv, PIC + "cNvPicPr")
    bf = ET.SubElement(pic, PIC + "blipFill")
    ET.SubElement(bf, A + "blip", {R + "embed": rid})
    st = ET.SubElement(bf, A + "stretch")
    ET.SubElement(st, A + "fillRect")
    sp = ET.SubElement(pic, PIC + "spPr")
    xf = ET.SubElement(sp, A + "xfrm")
    ET.SubElement(xf, A + "off", {"x": "0", "y": "0"})
    ET.SubElement(xf, A + "ext", {"cx": str(cx_emu), "cy": str(cy_emu)})
    pg = ET.SubElement(sp, A + "prstGeom", {"prst": "rect"})
    ET.SubElement(pg, A + "avLst")
    return dr


def buat_sectpr(
    top: int, bottom: int, left: int, right: int, hdr_dist: int, ftr_dist: int,
    hdr_rid: str | None = None, ftr_rid: str | None = None,
    pg_fmt: str | None = None, pg_start: int | None = None,
    rtl: bool = True, ulang_hal: bool | None = None,
) -> ET.Element:
    sp = el("sectPr")
    if hdr_rid:
        sp.append(el("headerReference", {"type": "default", R + "id": hdr_rid}))
    if ftr_rid:
        sp.append(el("footerReference", {"type": "default", R + "id": ftr_rid}))
    if ulang_hal is not None:
        fp = el("footnotePr")
        fp.append(el("numFmt", {"val": "decimal"}))
        fp.append(el("numStart", {"val": "1"}))
        fp.append(el("numRestart", {"val": "eachPage" if ulang_hal else "continuous"}))
        sp.append(fp)
    sp.append(el("pgSz", {"w": str(A4_W), "h": str(A4_H)}))
    sp.append(el("pgMar", {
        "top": str(top), "right": str(right), "bottom": str(bottom), "left": str(left),
        "header": str(hdr_dist), "footer": str(ftr_dist), "gutter": "0",
    }))
    if pg_fmt or pg_start is not None:
        attrs: dict[str, str] = {}
        if pg_fmt:
            attrs["fmt"] = pg_fmt
        if pg_start is not None:
            attrs["start"] = str(pg_start)
        sp.append(el("pgNumType", attrs))
    sp.append(el("cols", {"space": "708"}))
    if rtl:
        sp.append(el("bidi"))
    return sp


def _ganti_teks_p(p: ET.Element, teks_baru: str) -> None:
    """Ganti seluruh teks paragraf templat sambil mempertahankan `<w:pPr>` dan `<w:rPr>` run pertamanya."""
    ppr = p.find(W + "pPr")
    rpr = None
    for r in p.findall(W + "r"):
        if (x := r.find(W + "rPr")) is not None:
            rpr = copy.deepcopy(x)
            break
    for child in list(p):
        if child is not ppr:
            p.remove(child)
    if not teks_baru:
        return
    r = el("r")
    if rpr is not None:
        r.append(rpr)
    for idx, bag in enumerate(teks_baru.split("\x0b")):
        if idx:
            r.append(el("br"))
        t = el("t", text=bag)
        if bag and (bag[0].isspace() or bag[-1].isspace()):
            t.set(XML_SPACE, "preserve")
        r.append(t)
    p.append(r)


def _set_before(p: ET.Element, before_val: str | None) -> None:
    ppr = p.find(W + "pPr")
    if ppr is None:
        ppr = el("pPr")
        p.insert(0, ppr)
    sp = ppr.find(W + "spacing")
    if sp is None:
        sp = el("spacing")
        ppr.append(sp)
    if before_val is None:
        sp.attrib.pop(W + "before", None)
    else:
        sp.set(W + "before", before_val)


def _get_before(p: ET.Element) -> str | None:
    ppr = p.find(W + "pPr")
    sp = ppr.find(W + "spacing") if ppr is not None else None
    return sp.get(W + "before") if sp is not None else None


def _teks_p(p: ET.Element) -> str:
    return "".join(t.text or "" for t in p.iter(W + "t")).strip()


def _tandai_bm(p: ET.Element, bm_id: int, nama: str) -> None:
    """Bungkus isi paragraf (sesudah `<w:pPr>`) dengan bookmark sementara untuk penyesuaian sampul."""
    pos = 1 if (len(p) and p[0].tag == W + "pPr") else 0
    p.insert(pos, el("bookmarkStart", {"id": str(bm_id), "name": nama}))
    p.append(el("bookmarkEnd", {"id": str(bm_id)}))


def _set_font_p(p: ET.Element, font: str | None, size_pt: float | None, bold: bool | None = None) -> None:
    for r in p.findall(W + "r"):
        rpr = r.find(W + "rPr")
        if rpr is None:
            rpr = el("rPr")
            r.insert(0, rpr)
        if font:
            rf = rpr.find(W + "rFonts")
            if rf is None:
                rf = el("rFonts")
                rpr.insert(0, rf)
            rf.set(W + "ascii", font)
            rf.set(W + "hAnsi", font)
            rf.set(W + "cs", font)
        if size_pt is not None:
            hpt = pt_hpt(size_pt)
            for tag in ("sz", "szCs"):
                sn = rpr.find(W + tag)
                if sn is None:
                    sn = el(tag)
                    rpr.append(sn)
                sn.set(W + "val", hpt)
        if bold is not None:
            for tag in ("b", "bCs"):
                bn = rpr.find(W + tag)
                if bold and bn is None:
                    rpr.append(el(tag))
                elif not bold and bn is not None:
                    rpr.remove(bn)


def isi_sampul_qism(
    bahan: Mapping[str, Any], tahun_str: str
) -> tuple[dict[str, bytes], list[ET.Element], ET.Element, dict[str, Any]]:
    """Buka `sampul_qism.docx`, isi semua penanda, terapkan `@logo: berwarna` & `@isyraf: bawah`."""
    meta, ren = bahan["meta"], bahan["cetak"]
    hindi = bool(ren["hindi"])
    with zipfile.ZipFile(MESIN / "sampul_qism.docx") as z:
        entri = {n: z.read(n) for n in z.namelist()}
    if ren.get("logo_berwarna"):
        entri["word/media/image2.png"] = (MESIN / "logo_berwarna.png").read_bytes()
    daftarkan_ns(entri["word/document.xml"])
    root = ET.fromstring(entri["word/document.xml"])
    body = root.find(W + "body")
    assert body is not None
    anak = list(body)
    sect_pr = anak[-1]
    elemen = anak[:-1]

    if ren.get("isyraf_bawah"):
        idx_m = next(i for i, e in enumerate(elemen) if e.tag == W + "p" and _teks_p(e) == "المشرف")
        idx_t = next(i for i, e in enumerate(elemen) if e.tag == W + "p" and _teks_p(e) == "إعداد الطالب:")
        idx_n = next(i for i, e in enumerate(elemen) if e.tag == W + "p" and _teks_p(e) == "الرقم الجامعي")
        jm, jt = _get_before(elemen[idx_m]), _get_before(elemen[idx_t])
        blok_m = elemen[idx_m:idx_t]
        elemen = elemen[:idx_m] + elemen[idx_t:idx_n + 1] + blok_m + elemen[idx_n + 1:]
        for e in elemen:
            if e.tag == W + "p":
                t = _teks_p(e)
                if t == "إعداد الطالب:":
                    _set_before(e, jm)
                elif t == "المشرف":
                    _set_before(e, jt)

    j1, j2 = ren["judul_sampul"]
    ganti_peta = {
        "عنوان البحث": j1,
        "( موضوع البحث )": f"( {j2} )" if j2 else "",
        "نوع البحث": ren["jenis"],
        "الرقم الجامعي": f"الرقم الجامعي: {angka_cetak(ren['nim'], hindi)}" if ren["nim"] else "",
        "صفة الطالب": ren["sifat"],
        "المشرف": "" if not ren["musyrif"] else ("تحت إشراف:" if ren.get("isyraf_bawah") else "المشرف"),
        "اسم المشرف": ren["musyrif"],
        "الدرجة العلمية للمشرف": ren["jabatan"],
        "إعداد الطالب:": "إعداد الطالبة:" if ren["thalibah"] else "إعداد الطالب:",
        "اسم الطالب": meta.get("nama", ""),
        "السنة الهجرية": tahun_str,
    }
    hapus_bila_kosong = {"نوع البحث", "الرقم الجامعي", "صفة الطالب"}
    hasil: list[ET.Element] = []
    judul_bm: list[dict[str, Any]] = []
    celah_bm: list[str] = []
    bm_id = 900001
    for e in elemen:
        if e.tag == W + "tbl":
            if ren["qism"]:
                for p in e.iter(W + "p"):
                    if _teks_p(p) == "قسم الشريعة":
                        _ganti_teks_p(p, ren["qism"])
            hasil.append(e)
            continue
        t = _teks_p(e)
        if t in ganti_peta:
            baru = ganti_peta[t]
            if t in hapus_bila_kosong and not baru:
                continue
            _ganti_teks_p(e, baru)
            if t == "عنوان البحث":
                _tandai_bm(e, bm_id, "_sj_0")
                judul_bm.append({"bm": "_sj_0", "uk": 30, "min": 20})
                bm_id += 1
            elif t == "( موضوع البحث )":
                if j2:
                    _tandai_bm(e, bm_id, "_sj_1")
                    judul_bm.append({"bm": "_sj_1", "uk": 22, "min": 18})
                    bm_id += 1
                else:
                    _set_before(e, "0")
                    _set_font_p(e, None, 2)
            elif t in ("المشرف", "إعداد الطالب:"):
                nm = f"_sc_{len(celah_bm)}"
                _tandai_bm(e, bm_id, nm)
                celah_bm.append(nm)
                bm_id += 1
        hasil.append(e)
    return entri, hasil, sect_pr, {"judul": judul_bm, "celah": celah_bm}


def _ganti_baris_mahad(
    e: ET.Element, t: str, meta: Mapping[str, Any], ren: Mapping[str, Any], ta: str
) -> list[ET.Element]:
    if _RE_NAMA_THALIBAH.match(t):
        _ganti_teks_p(e, "اسم الطالبة :" if ren["thalibah"] else "اسم الطالب :")
        _set_font_p(e, ta, 20, True)
        p_nama = copy.deepcopy(e)
        _ganti_teks_p(p_nama, meta.get("nama", ""))
        _set_font_p(p_nama, ta, 20, True)
        return [e, p_nama]
    peta = (
        ("بحث صفي للمستوى", ren["jenis"]),
        ("4300000", ren["nim"]),
        ("الفصل الدراسي", meta.get("fasl", "")),
        ("اسم المشرف", ren["musyrif"]),
        ("الدرجة العلمية للمشرف", ren["jabatan"]),
    )
    if t.startswith("المشرف على البحث"):
        if not ren["musyrif"]:
            _ganti_teks_p(e, "")
    else:
        for awalan, baru in peta:
            if t == awalan or t.startswith(awalan):
                _ganti_teks_p(e, baru)
                break
    if _teks_p(e) and not e.findall(f".//{W}txbxContent"):
        _set_font_p(e, ta, 20, True)
    return [e]


def isi_sampul_mahad(
    bahan: Mapping[str, Any],
) -> tuple[dict[str, bytes], list[ET.Element], ET.Element, dict[str, Any]]:
    """Buka `sampul.docx`, betulkan kop dan isi semua penanda `@sampul: mahad`."""
    meta, ren = bahan["meta"], bahan["cetak"]
    ta = str(ren["format"]["huruf"])
    j1, j2 = ren["judul_sampul"]
    with zipfile.ZipFile(MESIN / "sampul.docx") as z:
        entri = {n: z.read(n) for n in z.namelist()}
    for n in list(entri):
        if _RE_HF_XML.match(n):
            del entri[n]
    daftarkan_ns(entri["word/document.xml"])
    doc_bytes = entri["word/document.xml"].replace("الملكة العربية".encode(), "المملكة العربية".encode())
    root = ET.fromstring(doc_bytes)
    body = root.find(W + "body")
    assert body is not None
    anak = list(body)
    sect_pr = anak[-1]
    for hr in list(sect_pr):
        if hr.tag in (W + "headerReference", W + "footerReference"):
            sect_pr.remove(hr)

    hasil: list[ET.Element] = []
    judul_bm: list[dict[str, Any]] = []
    for e in anak[:-1]:
        if e.tag != W + "p":
            hasil.append(e)
            continue
        t = _teks_p(e)
        if t == "عنوان البحث":
            _ganti_teks_p(e, j1)
            _set_font_p(e, ta, 36, True)
            _tandai_bm(e, 900001, "_sj_0")
            judul_bm.append({"bm": "_sj_0", "uk": 36, "min": 26})
            hasil.append(e)
            if j2:
                p2 = copy.deepcopy(e)
                for tag in ("bookmarkStart", "bookmarkEnd"):
                    for b in list(p2.findall(W + tag)):
                        p2.remove(b)
                _ganti_teks_p(p2, j2)
                _set_font_p(p2, ta, 26, True)
                _tandai_bm(p2, 900002, "_sj_1")
                judul_bm.append({"bm": "_sj_1", "uk": 26, "min": 22})
                hasil.append(p2)
            continue
        hasil.extend(_ganti_baris_mahad(e, t, meta, ren, ta))
    while len(hasil) > 3 and hasil[-1].tag == W + "p" and hasil[-2].tag == W + "p" and not _teks_p(hasil[-1]) and not _teks_p(hasil[-2]):
        hasil.pop(-2)
    return entri, hasil, sect_pr, {"judul": judul_bm, "celah": []}


def buat_sampul_tengah(
    bahan: Mapping[str, Any], tahun_str: str, logo_rid: str
) -> tuple[list[ET.Element], ET.Element, dict[str, Any]]:
    """Susun sampul tengah (`@sampul: tengah`): logo berwarna tinggi 162 pt + baris rata tengah tebal."""
    ren = bahan["cetak"]
    ta = str(ren["format"]["huruf"])
    hindi = bool(ren["hindi"])
    ss = ren["susun"]
    elemen: list[ET.Element] = []
    # Paragraf logo (tinggi 162 pt, rasio aspek dari logo_berwarna.png)
    uk = ukuran_gambar(MESIN / "logo_berwarna.png") or (500, 500)
    cy = pt_emu(162)
    cx = round(cy * uk[0] / uk[1])
    p_logo = el("p")
    p_logo.append(buat_ppr(align="center", before_pt=6))
    r_logo = el("r")
    r_logo.append(buat_drawing(logo_rid, cx, cy, 1, "logo_berwarna.png"))
    p_logo.append(r_logo)
    elemen.append(p_logo)
    judul_bm: list[dict[str, Any]] = []
    celah_bm: list[str] = []
    bm_id = 900001
    for b in ss["baris"]:
        teks = angka_cetak(str(b["t"]).replace("{tahun}", tahun_str), hindi)
        p = el("p")
        p.append(buat_ppr(align="center", before_pt=float(b["atas"])))
        uk_b = float(b["uk"])
        _tambah_run_teks(p, teks, buat_rpr(ta, uk_b, bold=True, rtl=True), salin=False)
        if b.get("jenis") == "judul":
            nm = f"_sj_{len(judul_bm)}"
            _tandai_bm(p, bm_id, nm)
            judul_bm.append({"bm": nm, "uk": uk_b, "min": max(16, round(uk_b * 0.75))})
            bm_id += 1
        if b.get("celah"):
            nm = f"_sc_{len(celah_bm)}"
            _tandai_bm(p, bm_id, nm)
            celah_bm.append(nm)
            bm_id += 1
        elemen.append(p)
    m = cm_twip(2.5)
    sect_pr = buat_sectpr(m, m, m, m, cm_twip(1.25), cm_twip(1.25), rtl=True)
    return elemen, sect_pr, {"judul": judul_bm, "celah": celah_bm}


_MC_IGN = f"{{{NS['mc']}}}Ignorable"


_EKST_MC = (b"w14", b"w15", b"w16", b"w16cid", b"w16se", b"w16cex", b"wp14", b"a14")


def serialisasi_xml(root: ET.Element) -> bytes:
    """Serialisasi XML satu lintasan dan selaraskan `mc:Ignorable` dengan prefix yang dideklarasikan."""
    raw = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    mulai_dek = raw.find(b"?>")
    mulai = raw.find(b"<", mulai_dek + 2 if mulai_dek >= 0 else 0)
    ujung = raw.find(b">", mulai)
    if mulai < 0 or ujung < 0:
        return raw
    tag_awal = raw[mulai:ujung + 1]
    deklarasi = set(_RE_XMLNS_TAG.findall(tag_awal))
    ign = root.get(_MC_IGN)
    if ign is not None:
        sisa = [p for p in ign.split() if p.encode("ascii", "ignore") in deklarasi]
        if _RE_MC_IGN_ATTR.search(tag_awal):
            ganti = b' mc:Ignorable="' + " ".join(sisa).encode("ascii") + b'"' if sisa else b""
            return raw[:mulai] + _RE_MC_IGN_ATTR.sub(ganti, tag_awal, count=1) + raw[ujung + 1:]
        if sisa:
            root.set(_MC_IGN, " ".join(sisa))
        else:
            root.attrib.pop(_MC_IGN, None)
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)
    if root.tag == W + "document":
        ekst = [p for p in _EKST_MC if p in deklarasi]
        if ekst:
            sisip = b""
            if b"mc" not in deklarasi:
                sisip += b' xmlns:mc="' + NS["mc"].encode("ascii") + b'"'
            sisip += b' mc:Ignorable="' + b" ".join(ekst) + b'"'
            tutup = 2 if tag_awal.endswith(b"/>") else 1
            return raw[:ujung + 1 - tutup] + sisip + raw[ujung + 1 - tutup:]
    return raw


def ambil_kepala_kotak(judul_kepala: str) -> bytes:
    """Ambil XML kepala halaman dari `mesin/kepala_kotak.xml.gz`, ganti `عنوان البحث`, dan salin garis bawah gaya `Header`."""
    raw = gzip.decompress((MESIN / "kepala_kotak.xml.gz").read_bytes())
    daftarkan_ns(raw)
    root = ET.fromstring(raw)
    for t in root.iter(W + "t"):
        if t.text and "عنوان البحث" in t.text:
            t.text = t.text.replace("(عنوان البحث)", judul_kepala).replace("عنوان البحث", judul_kepala)
    # Garis ganda bawah pada kepala_kotak.xml.gz berasal dari gaya paragraf `Header` templatnya: salin langsung ke pPr
    for p in root.findall(W + "p"):
        ppr = p.find(W + "pPr")
        ps = ppr.find(W + "pStyle") if ppr is not None else None
        if ppr is not None and ps is not None and ps.get(W + "val") == "Header":
            pbdr = ppr.find(W + "pBdr")
            if pbdr is None:
                pbdr = el("pBdr")
                ppr.insert(1, pbdr)
            if pbdr.find(W + "bottom") is None:
                pbdr.append(el("bottom", {"val": "double", "sz": "4", "space": "1", "color": "auto"}))
    return serialisasi_xml(root)
