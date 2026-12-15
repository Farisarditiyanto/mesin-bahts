# SPDX-License-Identifier: AGPL-3.0-or-later
"""Generator berkas Word OOXML (`.docx`) murni Python dari bahan rakit JSON (`olah.BahanRakit`).

Menghasilkan `.docx` utuh siap buka (sampul, kepala/kaki halaman, catatan kaki, tabel `#J`, gambar `#G`,
kotak `#T`, daftar `#-`, bait `#V`, paragraf `#L`, `المصادر`, dan seluruh `الفهارس`) tanpa Word COM.
Di Windows, `rakit.ps1` hanya menjalankan post-pass ringkas (pembaruan nomor halaman/catatan kaki dan ekspor PDF)."""
from __future__ import annotations

import math, re, zipfile
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from blok import ukuran_gambar
from ooxml_xml import (
    A4_H, A4_W, HURUF_KEPALA, MESIN, NS, QF, W, XML_SPACE,
    ambil_kepala_kotak, angka_cetak, buat_drawing, buat_field_page, buat_ppr, buat_rpr,
    buat_sampul_tengah, buat_sectpr, cm_twip, daftarkan_ns, el, isi_sampul_mahad, isi_sampul_qism,
    pt_emu, serialisasi_xml, tahun_hijri_bawaan, tulis_teks_runs,
)

_REL_NS = NS["rel"]
_CT_NS = NS["ct"]
_REL_HEADER = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/header"
_REL_FOOTER = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer"
_REL_FOOTNOTES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes"
_REL_IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
_CT_HEADER = "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"
_CT_FOOTER = "application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"
_CT_FOOTNOTES = "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"

# Jenis kotak #T -> (sisi bergaris, gaya OOXML: single | double)
_KOTAK_GARIS: dict[str, tuple[tuple[str, ...], str]] = {
    "فائدة": (("top", "left", "bottom", "right"), "single"),
    "تنبيه": (("top", "bottom"), "double"),
    "تعريف": (("top", "left", "bottom", "right"), "double"),
    "خلاصة": (("top", "bottom"), "single"),
}


def _gabung_runs_teks(runs: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Gabungkan run teks bersebelahan dengan tebal sama agar pola Latin (`[Paris] — …`) tidak terpecah."""
    hasil: list[dict[str, Any]] = []
    for r in runs:
        biasa = r.get("t") is not None and not r.get("q") and not r.get("pg") and r.get("fn") is None and not r.get("bm")
        if (
            biasa and hasil
            and hasil[-1].get("t") is not None and not hasil[-1].get("q") and not hasil[-1].get("pg")
            and hasil[-1].get("fn") is None and not hasil[-1].get("bm")
            and bool(hasil[-1].get("b")) == bool(r.get("b"))
        ):
            hasil[-1] = {**hasil[-1], "t": str(hasil[-1]["t"]) + str(r["t"])}
        else:
            hasil.append(dict(r))
    return hasil


class _PerakitDocx:
    """Keadaan perakitan satu `.docx` dari `BahanRakit`."""

    def __init__(self, bahan: Mapping[str, Any]) -> None:
        self.bahan = bahan
        self.meta: Mapping[str, Any] = bahan["meta"]
        self.ren: Mapping[str, Any] = bahan["cetak"]
        self.fmt: Mapping[str, Any] = self.ren["format"]
        self.ta = str(self.fmt["huruf"])
        self.tj = str(self.fmt["huruf_judul"])
        self.u_matan = float(self.fmt["matan"])
        self.u_catatan = float(self.fmt["catatan"])
        self.u_judul = float(self.fmt["judul"])
        self.u_judul_sub = float(self.fmt["judul_sub"])
        self.u_ayat = float(self.fmt["ayat"])
        self.u_tabel = float(math.ceil((self.u_matan + self.u_catatan) / 2))
        self.u_latin = float(self.fmt["latin"])
        self.u_pustaka = float(self.fmt["ukuran_pustaka"])
        self.u_kepala = float(self.fmt["ukuran_kepala"])
        self.rasio_latin = self.u_latin / self.u_matan
        self.hindi = bool(self.ren["hindi"])
        self.ulang = bool(self.fmt["catatan_ulang_tiap_halaman"])
        self.spasi = float(self.fmt["spasi"])
        self.spasi_mulakhas = float(self.fmt["spasi_mulakhas"])
        self.mulakhas_jarak = bool(self.fmt["mulakhas_berjarak"])
        self.jarak_p = float(self.fmt["jarak_paragraf"])
        self.jarak_j = float(self.fmt["jarak_judul"])
        self.awal_alinea = cm_twip(float(self.fmt["awal_alinea"]))
        self.tepi_kanan = cm_twip(float(self.fmt["tepi_kanan"]))
        self.tepi_lain = cm_twip(2.5)
        self.jarak_kepala = cm_twip(float(self.fmt["jarak_kepala"]))
        self.lebar_twip = A4_W - self.tepi_lain - self.tepi_kanan
        self.tinggi_twip = A4_H - 2 * self.tepi_lain
        self.re_latin = re.compile(str(bahan["latin"]))
        self.kanan = set(self.ren["judul_kanan"])
        self.to_titik = bool(self.ren["maudhuat_titik"])
        self.fihris_sambung = bool(self.ren["fihris_sambung"])
        self.kepala = str(self.ren["kepala"])
        self.judul_kepala = str(self.ren["kepala_judul"])
        self.abjad = bool(self.ren["abjad"])
        self.tahun_str = str(self.ren["tahun_cetak"]) or tahun_hijri_bawaan(self.hindi)

        self.entri: dict[str, bytes] = {}
        self.rels: list[tuple[str, str, str]] = []  # (rid, type, target)
        self.ct_override: dict[str, str] = {}
        self.ct_default: dict[str, str] = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}
        self.next_rid = 50
        self.next_bm = 1
        self.next_docpr = 10
        self.next_fn = 1
        self.footnotes: list[ET.Element] = []
        self.fn_map: list[int] = []  # indeks bahan.catatan tiap footnote (urut 1..M)
        self.rujukan_hal: dict[str, str] = {}  # pgn_N -> target_bm
        self.isian: list[dict[str, Any]] = []  # [{bm: "fi_N", k: [target_bm...]}]
        self.toc: list[dict[str, Any]] = []  # [{t, bm, lvl}]
        self.bm_muqaddimah: str | None = None
        self.bm_sesudah_isi: str = ""
        self.n_t = 0
        self.n_pgn = 0
        self.fihris_pertama = True
        self.di_mulakhas = False
        self.spasi_aktif = self.spasi
        self.berjarak_l = False
        self.i_r = -1
        self.n_isi_sec = 2
        self.sec_count = 1
        self.header_ids: dict[str, str] = {}
        self.footer_ids: dict[str, str] = {}

    def _baru_rid(self, rel_type: str, target: str) -> str:
        rid = f"rId{self.next_rid}"
        self.next_rid += 1
        self.rels.append((rid, rel_type, target))
        return rid

    def _tambah_bagian(self, nama: str, data: bytes, rel_type: str, content_type: str) -> str:
        self.entri[f"word/{nama}"] = data
        self.ct_override[f"/word/{nama}"] = content_type
        return self._baru_rid(rel_type, nama)

    def _tambah_gambar(self, berkas: Path) -> str:
        ext = berkas.suffix.lower().lstrip(".") or "png"
        nama = f"media/bahts_img_{self.next_docpr}.{ext}"
        self.next_docpr += 1
        self.entri[f"word/{nama}"] = berkas.read_bytes()
        return self._baru_rid(_REL_IMAGE, nama)

    def _tambah_bm(self, p: ET.Element, nama: str, bungkus: Sequence[ET.Element] | None = None) -> None:
        bid = str(self.next_bm)
        self.next_bm += 1
        p.append(el("bookmarkStart", {"id": bid, "name": nama}))
        if bungkus:
            for node in bungkus:
                p.append(node)
        p.append(el("bookmarkEnd", {"id": bid}))

    def _header_kosong(self) -> str:
        if "kosong" not in self.header_ids:
            hdr = ET.Element(W + "hdr")
            p = el("p")
            p.append(buat_ppr(align="left", rtl=True))
            hdr.append(p)
            self.header_ids["kosong"] = self._tambah_bagian(
                "header_kosong.xml", ET.tostring(hdr, encoding="utf-8", xml_declaration=True), _REL_HEADER, _CT_HEADER
            )
        return self.header_ids["kosong"]

    def _footer_kosong(self) -> str:
        if "kosong" not in self.footer_ids:
            ftr = ET.Element(W + "ftr")
            p = el("p")
            p.append(buat_ppr(align="left", rtl=True))
            ftr.append(p)
            self.footer_ids["kosong"] = self._tambah_bagian(
                "footer_kosong.xml", ET.tostring(ftr, encoding="utf-8", xml_declaration=True), _REL_FOOTER, _CT_FOOTER
            )
        return self.footer_ids["kosong"]

    def _footer_nomor(self) -> str:
        if "nomor" not in self.footer_ids:
            ftr = ET.Element(W + "ftr")
            p = el("p")
            p.append(buat_ppr(align="center", rtl=True))
            buat_field_page(p, self.ta, self.ta, self.u_matan, bold=False, rtl=True)
            ftr.append(p)
            self.footer_ids["nomor"] = self._tambah_bagian(
                "footer_nomor.xml", ET.tostring(ftr, encoding="utf-8", xml_declaration=True), _REL_FOOTER, _CT_FOOTER
            )
        return self.footer_ids["nomor"]

    def _header_klasik(self) -> str:
        if "klasik" not in self.header_ids:
            hdr = ET.Element(W + "hdr")
            p = el("p")
            p.append(buat_ppr(align="left", rtl=True, tabs=[("right", self.lebar_twip, None)]))
            r1 = el("r")
            r1.append(buat_rpr(self.ta, self.u_kepala, bold=True, rtl=True, font_cs=HURUF_KEPALA))
            t1 = el("t", text=self.judul_kepala)
            t1.set(XML_SPACE, "preserve")
            r1.append(t1)
            p.append(r1)
            r_sp1 = el("r")
            r_sp1.append(buat_rpr(self.ta, self.u_kepala, bold=True, rtl=True, font_cs=HURUF_KEPALA, spacing_pt=7))
            t_sp1 = el("t", text=" ")
            t_sp1.set(XML_SPACE, "preserve")
            r_sp1.append(t_sp1)
            p.append(r_sp1)
            r_tab = el("r")
            r_tab.append(buat_rpr(self.ta, self.u_kepala, bold=True, rtl=True, font_cs=HURUF_KEPALA, strike=True))
            r_tab.append(el("tab"))
            p.append(r_tab)
            r_sp2 = el("r")
            r_sp2.append(buat_rpr(self.ta, self.u_kepala, bold=True, rtl=True, font_cs=HURUF_KEPALA, spacing_pt=6))
            t_sp2 = el("t", text=" ")
            t_sp2.set(XML_SPACE, "preserve")
            r_sp2.append(t_sp2)
            p.append(r_sp2)
            buat_field_page(p, self.ta, HURUF_KEPALA, self.u_kepala, bold=True, rtl=True)
            hdr.append(p)
            self.header_ids["klasik"] = self._tambah_bagian(
                "header_klasik.xml", ET.tostring(hdr, encoding="utf-8", xml_declaration=True), _REL_HEADER, _CT_HEADER
            )
        return self.header_ids["klasik"]

    def _header_bagian(self, kunci: str, teks: str) -> str:
        if kunci not in self.header_ids:
            hdr = ET.Element(W + "hdr")
            p = el("p")
            tinggi = float(round(self.u_kepala * 1.6))
            p.append(buat_ppr(
                align="left", rtl=True, line_exact_pt=tinggi,
                borders={"bottom": ("single", 8, 2)},
                tabs=[("right", self.lebar_twip, None)],
            ))
            if teks:
                r1 = el("r")
                r1.append(buat_rpr(self.ta, self.u_kepala, bold=True, rtl=True, font_cs=HURUF_KEPALA))
                t1 = el("t", text=teks)
                t1.set(XML_SPACE, "preserve")
                r1.append(t1)
                p.append(r1)
            r_tab = el("r")
            r_tab.append(buat_rpr(self.ta, self.u_kepala, bold=True, rtl=True, font_cs=HURUF_KEPALA))
            r_tab.append(el("tab"))
            p.append(r_tab)
            buat_field_page(p, self.ta, HURUF_KEPALA, self.u_kepala, bold=True, rtl=True)
            hdr.append(p)
            self.header_ids[kunci] = self._tambah_bagian(
                f"header_bag_{kunci}.xml", ET.tostring(hdr, encoding="utf-8", xml_declaration=True), _REL_HEADER, _CT_HEADER
            )
        return self.header_ids[kunci]

    def _header_kotak(self) -> str:
        if "kotak" not in self.header_ids:
            data = ambil_kepala_kotak(self.judul_kepala)
            self.header_ids["kotak"] = self._tambah_bagian("header_kotak.xml", data, _REL_HEADER, _CT_HEADER)
        return self.header_ids["kotak"]

    def _hf_untuk(self, jenis: str, berjalan: str = "", kunci: str = "isi") -> tuple[str, str]:
        if jenis == "klasik":
            return self._header_klasik(), self._footer_kosong()
        if jenis == "bagian":
            return self._header_bagian(kunci, berjalan), self._footer_kosong()
        if jenis == "kotak":
            return self._header_kotak(), self._footer_kosong()
        return self._header_kosong(), self._footer_nomor()

    def _sectpr_isi(
        self, hdr_rid: str, ftr_rid: str, pg_fmt: str | None = None, pg_start: int | None = None
    ) -> ET.Element:
        return buat_sectpr(
            self.tepi_lain, self.tepi_lain, self.tepi_lain, self.tepi_kanan,
            self.jarak_kepala, cm_twip(1.25),
            hdr_rid=hdr_rid, ftr_rid=ftr_rid, pg_fmt=pg_fmt, pg_start=pg_start,
            rtl=True, ulang_hal=self.ulang,
        )

    def _tutup_bagian(self, elemen: list[ET.Element], sect_pr: ET.Element) -> None:
        """Lampirkan `<w:sectPr>` ke paragraf terakhir `elemen` (atau buat paragraf 1 pt bila elemen terakhir tabel)."""
        if elemen and elemen[-1].tag == W + "p":
            p = elemen[-1]
            ppr = p.find(W + "pPr")
            if ppr is None:
                ppr = el("pPr")
                p.insert(0, ppr)
            ppr.append(sect_pr)
        else:
            p = el("p")
            ppr = buat_ppr(align="center", line_exact_pt=1, rtl=True, widow=False)
            ppr.append(sect_pr)
            p.append(ppr)
            elemen.append(p)
        self.sec_count += 1

    def _tambah_catatan(self, p: ET.Element, idx: int, size_pt: float) -> None:
        fid = self.next_fn
        self.next_fn += 1
        self.fn_map.append(idx)
        mark = angka_cetak(fid, self.hindi)
        # Di matan: (١) superskrip RTL
        for ch in ("(", None, ")"):
            r = el("r")
            if ch is None:
                r.append(buat_rpr(self.ta, size_pt, sup=True, rtl=True, rstyle="FootnoteReference"))
                r.append(el("footnoteReference", {"customMarkFollows": "1", "id": str(fid)}))
                r.append(el("t", text=mark))
            else:
                r.append(buat_rpr(self.ta, size_pt, sup=True, rtl=True))
                r.append(el("t", text=ch))
            p.append(r)
        # Di footnotes.xml: (١) teks catatan
        c = self.bahan["catatan"][idx]
        fn = el("footnote", {"id": str(fid)})
        fp = el("p")
        fp.append(buat_ppr(align="both", rtl=True, pstyle="FootnoteText"))
        # Di footnotes.xml: (١) tanpa <w:rtl/> (seperti Footnotes.Add Word) agar (١) satu potongan utuh di PDF, diikuti spasi + teks RTL
        r_buka = el("r")
        r_buka.append(buat_rpr(self.ta, self.u_catatan, rtl=None))
        r_buka.append(el("t", text="("))
        fp.append(r_buka)
        r_no = el("r")
        r_no.append(buat_rpr(self.ta, self.u_catatan, rtl=None, rstyle="FootnoteReference", baseline=True))
        r_no.append(el("t", text=mark))
        fp.append(r_no)
        r_tutup = el("r")
        r_tutup.append(buat_rpr(self.ta, self.u_catatan, rtl=None))
        r_tutup.append(el("t", text=")"))
        fp.append(r_tutup)
        r_sp = el("r")
        r_sp.append(buat_rpr(self.ta, self.u_catatan, rtl=True))
        t_sp = el("t", text=" ")
        t_sp.set(XML_SPACE, "preserve")
        r_sp.append(t_sp)
        fp.append(r_sp)
        al = bool(c.get("al"))
        for r in _gabung_runs_teks(c["runs"]):
            if r.get("q"):
                tulis_teks_runs(fp, str(r["t"]), QF, self.u_catatan, rtl=True, font_cs=QF)
            elif r.get("pg"):
                self.n_pgn += 1
                nama = f"pgn_{self.n_pgn}"
                self.rujukan_hal[nama] = str(r["pg"])
                rp = el("r")
                rp.append(buat_rpr(self.ta, self.u_catatan, rtl=True))
                rp.append(el("t", text=angka_cetak("00", self.hindi)))
                self._tambah_bm(fp, nama, [rp])
            elif r.get("t") is not None:
                tulis_teks_runs(
                    fp, str(r["t"]), self.ta, self.u_catatan, bold=bool(r.get("b")), rtl=True,
                    re_latin=self.re_latin, rasio_latin=self.rasio_latin, ltr_angka=al,
                )
        fn.append(fp)
        self.footnotes.append(fn)

    def _tulis_runs(self, p: ET.Element, runs: Sequence[Mapping[str, Any]], size_pt: float, paksa_tebal: bool = False) -> None:
        for r in _gabung_runs_teks(runs):
            if r.get("fn") is not None:
                self._tambah_catatan(p, int(r["fn"]), size_pt)
            elif r.get("bm"):
                self._tambah_bm(p, str(r["bm"]))
            elif r.get("q"):
                u = self.u_ayat if size_pt == self.u_matan else size_pt
                tulis_teks_runs(p, str(r["t"]), QF, u, rtl=True, font_cs=QF)
            elif r.get("t") is not None:
                tulis_teks_runs(
                    p, str(r["t"]), self.ta, size_pt, bold=bool(r.get("b") or paksa_tebal),
                    rtl=True, re_latin=self.re_latin, rasio_latin=self.rasio_latin,
                )

    def _tulis_judul(
        self, out: list[ET.Element], teks: str, bm: str | None, pb: bool,
        k: str = "", kedua: str = "", atas: float = 6, setelah: float = 0,
    ) -> None:
        align = "both" if k in self.kanan else "center"
        u = self.u_judul_sub if k in ("B", "M") else self.u_judul
        after1 = 0 if kedua else (self.jarak_j if k in ("K", "F") and self.jarak_j else setelah)
        p = el("p")
        p.append(buat_ppr(
            align=align, before_pt=0 if pb else atas, after_pt=after1,
            line_mult=self.spasi_aktif, keep_next=True, page_break=pb, rtl=True,
        ))
        if bm:
            self._tambah_bm(p, bm)
        tulis_teks_runs(p, teks, self.tj, u, bold=True, rtl=True, re_latin=self.re_latin, rasio_latin=self.rasio_latin)
        out.append(p)
        if kedua:
            after2 = self.jarak_j if k in ("K", "F") and self.jarak_j else setelah
            p2 = el("p")
            p2.append(buat_ppr(align=align, before_pt=6, after_pt=after2, line_mult=self.spasi_aktif, keep_next=True, rtl=True))
            tulis_teks_runs(p2, kedua, self.tj, u, bold=True, rtl=True, re_latin=self.re_latin, rasio_latin=self.rasio_latin)
            out.append(p2)

    def _buat_tabel(
        self, widths_cm: Sequence[float] | None, pct_widths: Sequence[int] | None,
        garis: bool,
    ) -> ET.Element:
        tbl = el("tbl")
        tpr = el("tblPr")
        tpr.append(el("bidiVisual"))
        if pct_widths is not None:
            tpr.append(el("tblW", {"w": "5000", "type": "pct"}))
        else:
            assert widths_cm is not None
            tpr.append(el("tblW", {"w": str(sum(cm_twip(w) for w in widths_cm)), "type": "dxa"}))
        tpr.append(el("jc", {"val": "center"}))
        bdr = el("tblBorders")
        if garis:
            for sisi in ("top", "left", "bottom", "right", "insideH", "insideV"):
                bdr.append(el(sisi, {"val": "single", "sz": "4", "space": "0", "color": "000000"}))
        else:
            for sisi in ("top", "left", "bottom", "right", "insideH", "insideV"):
                bdr.append(el(sisi, {"val": "none"}))
        tpr.append(bdr)
        if pct_widths is None:
            tpr.append(el("tblLayout", {"type": "fixed"}))
        tbl.append(tpr)
        grid = el("tblGrid")
        if widths_cm is not None:
            for w in widths_cm:
                grid.append(el("gridCol", {"w": str(cm_twip(w))}))
        else:
            assert pct_widths is not None
            for pw in pct_widths:
                grid.append(el("gridCol", {"w": str(round(self.lebar_twip * pw / 5000))}))
        tbl.append(grid)
        return tbl

    def _sel_teks(
        self, teks: str, align: str = "both", bold: bool = False, size_pt: float | None = None,
        font: str | None = None, width_dxa: int | None = None, width_pct: int | None = None,
        abu: bool = False, borders: Mapping[str, tuple[str, int]] | None = None,
        grid_span: int = 1, vmerge: str | None = None, valign: str | None = None,
        rtl: bool = True, hanging_twip: int = 0, left_twip: int = 0, right_twip: int = 0,
        after_pt: float = 0, line_exact_pt: float | None = None, keep_next: bool = False,
        gaya_markdown: bool = False, bm_isian: tuple[str, Sequence[str]] | None = None,
    ) -> ET.Element:
        tc = el("tc")
        tcpr = el("tcPr")
        if width_pct is not None:
            tcpr.append(el("tcW", {"w": str(width_pct), "type": "pct"}))
        elif width_dxa is not None:
            tcpr.append(el("tcW", {"w": str(width_dxa), "type": "dxa"}))
        if grid_span > 1:
            tcpr.append(el("gridSpan", {"val": str(grid_span)}))
        if vmerge is not None:
            tcpr.append(el("vMerge", {"val": vmerge} if vmerge else {}))
        if borders:
            tb = el("tcBorders")
            for s, (val, sz) in borders.items():
                tb.append(el(s, {"val": val, "sz": str(sz), "space": "0", "color": "000000"}))
            tcpr.append(tb)
        if abu:
            tcpr.append(el("shd", {"val": "clear", "color": "auto", "fill": "D9D9D9"}))
        if valign:
            tcpr.append(el("vAlign", {"val": valign}))
        tc.append(tcpr)
        p = el("p")
        p.append(buat_ppr(
            align=align, after_pt=after_pt, left_twip=left_twip, right_twip=right_twip,
            hanging_twip=hanging_twip, line_exact_pt=line_exact_pt, keep_next=keep_next, rtl=rtl,
        ))
        u = self.u_matan if size_pt is None else size_pt
        fnt = self.ta if font is None else font
        if bm_isian is not None:
            bm_nama, target_k = bm_isian
            r = el("r")
            r.append(buat_rpr(fnt, u, bold=bold, rtl=True))
            r.append(el("t", text=teks))
            self._tambah_bm(p, bm_nama, [r])
            self.isian.append({"bm": bm_nama, "k": list(target_k)})
        elif gaya_markdown:
            self._tulis_gaya_markdown(p, teks, fnt, u, rtl)
        else:
            tulis_teks_runs(
                p, teks, fnt, u, bold=bold, rtl=rtl,
                re_latin=self.re_latin if rtl else None, rasio_latin=self.rasio_latin,
            )
        tc.append(p)
        return tc

    def _tulis_gaya_markdown(self, p: ET.Element, teks: str, font: str, size_pt: float, rtl: bool) -> None:
        b = it = False
        for pot in re.split(r"(\*\*|__)", teks):
            if pot == "**":
                b = not b
            elif pot == "__":
                it = not it
            elif pot:
                tulis_teks_runs(
                    p, pot, font, size_pt, bold=b, italic=it, rtl=rtl,
                    re_latin=self.re_latin if rtl else None, rasio_latin=self.rasio_latin,
                )

    def _sel_ayat(self, pot: str, ekor: str, size_pt: float, width_dxa: int, borders: Mapping[str, tuple[str, int]] | None = None) -> ET.Element:
        tc = el("tc")
        tcpr = el("tcPr")
        tcpr.append(el("tcW", {"w": str(width_dxa), "type": "dxa"}))
        if borders:
            tb = el("tcBorders")
            for s, (val, sz) in borders.items():
                tb.append(el(s, {"val": val, "sz": str(sz), "space": "0", "color": "000000"}))
            tcpr.append(tb)
        tc.append(tcpr)
        p = el("p")
        p.append(buat_ppr(align="both", rtl=True))
        tulis_teks_runs(p, "﴿", self.ta, size_pt, rtl=True)
        if pot.endswith(" ..."):
            tulis_teks_runs(p, pot[:-4], QF, size_pt, rtl=True, font_cs=QF)
            tulis_teks_runs(p, " ...", self.ta, size_pt, rtl=True)
        else:
            tulis_teks_runs(p, pot, QF, size_pt, rtl=True, font_cs=QF)
        tulis_teks_runs(p, "﴾" + ekor, self.ta, size_pt, rtl=True)
        tc.append(p)
        return tc

    def _tulis_blok_tabel(self, out: list[ET.Element], baris: list[dict[str, Any]], i0: int, pb: bool) -> None:
        nk = len(baris[0]["sel"])
        pct = [900, *[round(4100 / (nk - 1))] * (nk - 1)] if nk >= 3 else [2500] * nk
        if pb:
            p_pb = el("p")
            p_pb.append(buat_ppr(align="center", line_exact_pt=1, page_break=True, rtl=True, widow=False))
            out.append(p_pb)
        tbl = self._buat_tabel(None, pct, garis=True)
        sel_angka = self.ren["sel_angka"]
        for r_idx, b in enumerate(baris):
            tr = el("tr")
            trpr = el("trPr")
            if r_idx == 0:
                trpr.append(el("tblHeader"))
            tr.append(trpr)
            tengah_kol = set(sel_angka.get(str(i0 + r_idx), ()))
            for c_idx, runs in enumerate(b["sel"]):
                tc = el("tc")
                tcpr = el("tcPr")
                tcpr.append(el("tcW", {"w": str(pct[c_idx]), "type": "pct"}))
                if r_idx == 0:
                    tcpr.append(el("shd", {"val": "clear", "color": "auto", "fill": "D9D9D9"}))
                tc.append(tcpr)
                p = el("p")
                # Di RTL: jc="left" = awal baris (rata kanan halaman), jc="center" = tengah; jangan "right"
                jc = "center" if r_idx == 0 or c_idx in tengah_kol else "left"
                p.append(buat_ppr(align=jc, rtl=True, widow=False))
                self._tulis_runs(p, runs, self.u_tabel, paksa_tebal=(r_idx == 0))
                tc.append(p)
                tr.append(tc)
            tbl.append(tr)
        out.append(tbl)

    def _tulis_blok_gambar(self, out: list[ET.Element], blk: Mapping[str, Any], pb: bool) -> None:
        berkas = Path(str(blk["berkas"]))
        rid = self._tambah_gambar(berkas)
        w_px, h_px = ukuran_gambar(berkas) or (400, 300)
        # Word AddPicture: 96 DPI -> 1 px = 0.75 pt
        w_pt, h_pt = w_px * 0.75, h_px * 0.75
        lebar_pt = self.lebar_twip / 20.0
        tinggi_maks = 0.7 * (self.tinggi_twip / 20.0)
        skala = min(1.0, lebar_pt / w_pt, tinggi_maks / h_pt)
        cx, cy = pt_emu(w_pt * skala), pt_emu(h_pt * skala)
        p = el("p")
        p.append(buat_ppr(align="center", before_pt=0 if pb else 6, keep_next=True, page_break=pb, rtl=True))
        r = el("r")
        r.append(buat_drawing(rid, cx, cy, self.next_docpr, berkas.name))
        self.next_docpr += 1
        p.append(r)
        out.append(p)
        if blk.get("runs"):
            pk = el("p")
            pk.append(buat_ppr(align="center", after_pt=6, rtl=True))
            self._tulis_runs(pk, blk["runs"], self.u_catatan, paksa_tebal=True)
            out.append(pk)

    def _tulis_blok_kotak(self, out: list[ET.Element], blk: Mapping[str, Any], sebelum_kotak: bool, pb: bool) -> None:
        if sebelum_kotak:
            pc = el("p")
            pc.append(buat_ppr(align="center", line_exact_pt=4, rtl=True, widow=False))
            out.append(pc)
        sisi_list, gaya = _KOTAK_GARIS[str(blk["kotak"]["jenis"])]
        borders = {s: (gaya, 6, 1 if s in ("top", "bottom") else 4) for s in sisi_list}
        atas = 4.0
        if blk["kotak"].get("judul"):
            pj = el("p")
            pj.append(buat_ppr(
                align="center", before_pt=0 if pb else atas, left_twip=100, right_twip=100,
                line_mult=self.spasi_aktif, keep_next=True, page_break=pb, rtl=True, borders=borders,
            ))
            tulis_teks_runs(pj, str(blk["kotak"]["judul"]), self.tj, self.u_matan, bold=True, rtl=True)
            out.append(pj)
            atas, pb = 0.0, False
        pt = el("p")
        pt.append(buat_ppr(
            align="both", before_pt=0 if pb else atas, after_pt=4, left_twip=100, right_twip=100,
            line_mult=self.spasi_aktif, page_break=pb, rtl=True, borders=borders,
        ))
        self._tulis_runs(pt, blk["runs"], self.u_matan)
        out.append(pt)

    def _tulis_blok_daftar(self, out: list[ET.Element], blk: Mapping[str, Any], i: int, pb: bool) -> None:
        d = blk["daftar"]
        w = cm_twip(1.0)
        tingkat = int(d["tingkat"])
        keep = i in self.ren["tempel"]
        p = el("p")
        if d["gantung"]:
            teks_twip = w * tingkat
            sela = cm_twip(0.15)
            p.append(buat_ppr(
                align="both", before_pt=0, left_twip=teks_twip, hanging_twip=w,
                line_mult=self.spasi_aktif, keep_next=keep, page_break=pb, rtl=True,
                tabs=[("right", teks_twip - sela, None), ("left", teks_twip, None)],
            ))
        else:
            p.append(buat_ppr(
                align="both", before_pt=0, left_twip=w * (tingkat - 1),
                line_mult=self.spasi_aktif, keep_next=keep, page_break=pb, rtl=True,
            ))
        self._tulis_runs(p, blk["runs"], self.u_matan)
        out.append(p)

    def _tulis_blok_paragraf(self, out: list[ET.Element], blk: Mapping[str, Any], i: int, blok_semua: Sequence[Mapping[str, Any]], pb: bool) -> None:
        k = blk["k"]
        if k == "JT":
            p = el("p")
            p.append(buat_ppr(align="center", before_pt=0 if pb else 6, keep_next=True, page_break=pb, rtl=True))
            self._tulis_runs(p, blk["runs"], self.u_tabel, paksa_tebal=True)
            out.append(p)
        elif k == "JS":
            p = el("p")
            p.append(buat_ppr(align="left", before_pt=3, after_pt=6, rtl=True))
            self._tulis_runs(p, blk["runs"], self.u_catatan)
            out.append(p)
        elif k == "V":
            p = el("p")
            p.append(buat_ppr(
                align="center", before_pt=0 if pb else 2, line_mult=self.spasi_aktif,
                keep_next=(i in self.ren["tempel"]), page_break=pb, rtl=True,
            ))
            self._tulis_runs(p, blk["runs"], self.u_matan)
            out.append(p)
        elif k == "L":
            judul_l = bool(blk.get("tengah"))
            jarak_l = 6 if judul_l else (6 if i > 0 and blok_semua[i - 1]["k"] == "L" and self.berjarak_l else 0)
            self.berjarak_l = judul_l or jarak_l > 0
            p = el("p")
            p.append(buat_ppr(
                align="center" if judul_l else "both", before_pt=0 if pb else jarak_l,
                line_mult=self.spasi_aktif, keep_next=judul_l, page_break=pb, rtl=False,
            ))
            tulis_teks_runs(
                p, str(blk["runs"][0]["t"]), "Times New Roman",
                self.u_latin + 2 if judul_l else self.u_latin, bold=judul_l, rtl=False,
            )
            out.append(p)
        elif k == "S":
            bm = None
            if self.to_titik and str(blk["judul"]).startswith("❖"):
                self.n_t += 1
                bm = f"t_{self.n_t}"
                self.toc.append({"t": blk["judul"], "bm": bm, "lvl": 1})
            p = el("p")
            p.append(buat_ppr(align="both", before_pt=0 if pb else 6, line_mult=self.spasi_aktif, keep_next=True, page_break=pb, rtl=True))
            if bm:
                self._tambah_bm(p, bm)
            tulis_teks_runs(p, str(blk["judul"]), self.tj, self.u_judul_sub, bold=True, rtl=True, re_latin=self.re_latin, rasio_latin=self.rasio_latin)
            out.append(p)
        else:
            keep = i in self.ren["tempel"] or i in self.ren["mufradat"]
            if self.di_mulakhas:
                atas = 0 if i > 0 and blok_semua[i - 1]["k"] == "K" else 6
                first, after = 0, 0.0
            else:
                atas = 6 if i > 0 and blok_semua[i - 1]["k"] == "J" else 0
                first, after = self.awal_alinea, self.jarak_p
            p = el("p")
            p.append(buat_ppr(
                align="both", before_pt=0 if pb else atas, after_pt=after, first_twip=first,
                line_mult=self.spasi_aktif, keep_next=keep, page_break=pb, rtl=True,
            ))
            self._tulis_runs(p, blk["runs"], self.u_matan)
            out.append(p)

    def _tulis_rentang_blok(
        self, mulai: int, sec_state: dict[str, Any]
    ) -> tuple[list[ET.Element], int | None]:
        """Tulis blok isi dari `mulai` sampai `#R` (atau akhir). Kembalikan `(elemen, idx_sisip_maudhuat)`."""
        out: list[ET.Element] = []
        blok_semua: list[dict[str, Any]] = self.bahan["blok"]
        hb_set = set(self.ren["halaman_baru"])
        tadi_tabel = False
        idx_maudhuat: int | None = None
        i = mulai
        while i < len(blok_semua):
            blk = blok_semua[i]
            k = blk["k"]
            if k == "R":
                self.i_r = i
                break
            if k == "H":
                i += 1
                continue
            if i == self.ren.get("maudhuat_awal"):
                idx_maudhuat = len(out)
                tadi_tabel = False
            pb = i in hb_set
            ini_tabel = k == "J"
            if tadi_tabel and ini_tabel:
                pc = el("p")
                pc.append(buat_ppr(align="center", line_exact_pt=2, rtl=True, widow=False))
                out.append(pc)
            if k in ("K", "F", "B", "M"):
                pb = self._transisi_bagian_judul(out, i, pb, sec_state)
                self.di_mulakhas = self.mulakhas_jarak and (i in self.ren["mulakhas"]["berjarak"])
                self.spasi_aktif = self.spasi_mulakhas if (i in self.ren["mulakhas"]["spasi"]) else self.spasi
                self.n_t += 1
                bm = f"t_{self.n_t}"
                if i == self.ren.get("awal_isi"):
                    self.bm_muqaddimah = bm
                dua = self.ren["judul_dua_baris"].get(str(i))
                atas = float(self.ren["jarak_sub"].get(str(i), 6))
                if dua:
                    self._tulis_judul(out, dua[0], bm, pb, k, dua[1], atas)
                else:
                    self._tulis_judul(out, str(blk["judul"]), bm, pb, k, "", atas)
                self.toc.append({"t": blk["judul"], "bm": bm, "lvl": {"K": 0, "F": 0, "B": 1, "M": 2}[k]})
            elif k == "J":
                baris, i0 = [blk], i
                while i + 1 < len(blok_semua) and blok_semua[i + 1]["k"] == "J":
                    i += 1
                    baris.append(blok_semua[i])
                self._tulis_blok_tabel(out, baris, i0, pb)
            elif k == "G":
                self._tulis_blok_gambar(out, blk, pb)
            elif blk.get("kotak"):
                self._tulis_blok_kotak(out, blk, i > 0 and bool(blok_semua[i - 1].get("kotak")), pb)
            elif blk.get("daftar"):
                self._tulis_blok_daftar(out, blk, i, pb)
            else:
                self._tulis_blok_paragraf(out, blk, i, blok_semua, pb)
            tadi_tabel = ini_tabel
            i += 1
        return out, idx_maudhuat

    def _transisi_bagian_judul(self, out: list[ET.Element], i: int, pb: bool, sec_state: dict[str, Any]) -> bool:
        """Buka section baru bila `i` adalah `nomor_satu`, `kepala_mulai`, atau `judul_berjalan`."""
        sudah_baru = False
        if i == self.ren.get("nomor_satu"):
            self._tutup_bagian(out, self._sectpr_isi(
                sec_state["hdr"], sec_state["ftr"], pg_fmt=sec_state["fmt"], pg_start=sec_state["start"]
            ))
            sec_state["fmt"], sec_state["start"] = "decimal", 1
            pb, sudah_baru = False, True
        if i == self.ren.get("kepala_mulai"):
            if not sudah_baru:
                self._tutup_bagian(out, self._sectpr_isi(
                    sec_state["hdr"], sec_state["ftr"], pg_fmt=sec_state["fmt"], pg_start=sec_state["start"]
                ))
                sec_state["start"] = None
            berj = str(self.ren["judul_berjalan"].get(str(i), ""))
            sec_state["hdr"], sec_state["ftr"] = self._hf_untuk(self.kepala, berj, str(i))
            self.n_isi_sec = self.sec_count
            pb, sudah_baru = False, True
        elif (berj := self.ren["judul_berjalan"].get(str(i))):
            if not sudah_baru and len(out) > 0:
                self._tutup_bagian(out, self._sectpr_isi(
                    sec_state["hdr"], sec_state["ftr"], pg_fmt=sec_state["fmt"], pg_start=sec_state["start"]
                ))
                sec_state["start"] = None
            sec_state["hdr"], sec_state["ftr"] = self._hf_untuk(self.kepala, str(berj), str(i))
            pb = False
        return pb

    def _tulis_pustaka(self, out: list[ET.Element]) -> None:
        daftar_p: list[str] = self.bahan["pustaka"]
        ada_quran = bool(self.bahan["quran"])
        muallif = bool(self.ren["pustaka_muallif"])
        butir = bool(self.ren["pustaka_butir"])
        tebal_list = self.ren.get("pustaka_tebal") or []
        geser = 0 if muallif else (1 if ada_quran else 0)
        lebar = (0.6, 14.4) if butir else (1.3, 13.7)
        tbl = self._buat_tabel(lebar, None, garis=False)
        gantung = cm_twip(0.75)
        for idx, baris in enumerate(daftar_p, 1):
            tr = el("tr")
            no = "•" if butir else ("-" if ada_quran and idx == 1 and not muallif else f"{angka_cetak(idx - geser, self.hindi)}.")
            teks = tebal_list[idx - 1] if tebal_list else baris
            ltr = bool(self.ren["pustaka_ltr"][idx - 1])
            if ltr:
                u_l = float(math.ceil(self.u_pustaka * self.rasio_latin))
                c1 = self._sel_teks(no, align="center", size_pt=self.u_pustaka, width_dxa=cm_twip(lebar[0]), after_pt=6, line_exact_pt=u_l * 1.15)
                c2 = self._sel_teks(
                    teks, align="left", size_pt=u_l, font="Times New Roman", width_dxa=cm_twip(lebar[1]),
                    rtl=False, left_twip=gantung, hanging_twip=gantung, after_pt=6,
                    gaya_markdown=bool(tebal_list or muallif),
                )
            else:
                c1 = self._sel_teks(no, align="center", size_pt=self.u_pustaka, width_dxa=cm_twip(lebar[0]))
                c2 = self._sel_teks(
                    teks, align="both", size_pt=self.u_pustaka, width_dxa=cm_twip(lebar[1]),
                    left_twip=gantung, hanging_twip=gantung, gaya_markdown=bool(tebal_list or muallif),
                )
            tr.append(c1)
            tr.append(c2)
            tbl.append(tr)
        out.append(tbl)

    def _baris_titik(self, out: list[ET.Element], teks: str, kecil: str, target_k: Sequence[str], tebal: bool = False, indent_cm: float = 0, spasi_tab: bool = True) -> None:
        p = el("p")
        p.append(buat_ppr(
            align="left", after_pt=6, left_twip=cm_twip(indent_cm) if indent_cm else 0, rtl=True,
            tabs=[("right", self.lebar_twip, "dot")],
        ))
        tulis_teks_runs(p, teks, self.ta, self.u_matan, bold=tebal, rtl=True, re_latin=self.re_latin, rasio_latin=self.rasio_latin)
        if kecil:
            tulis_teks_runs(p, f" ({kecil})", self.ta, self.u_catatan, rtl=True)
        if spasi_tab:
            tulis_teks_runs(p, " ", self.ta, self.u_matan, bold=tebal, rtl=True)
        # Tab titik harus LTR run (bukan <w:rtl/>) agar jarak titik seragam di Word
        rt = el("r")
        rt.append(buat_rpr(self.ta, self.u_matan, bold=tebal, rtl=False))
        rt.append(el("tab"))
        p.append(rt)
        if spasi_tab:
            tulis_teks_runs(p, " ", self.ta, self.u_matan, bold=tebal, rtl=True)
        bm = f"fi_{len(self.isian)}"
        r_no = el("r")
        r_no.append(buat_rpr(self.ta, self.u_matan, bold=tebal, rtl=True))
        r_no.append(el("t", text=angka_cetak("00", self.hindi)))
        self._tambah_bm(p, bm, [r_no])
        self.isian.append({"bm": bm, "k": list(target_k)})
        out.append(p)

    def _tulis_fihris_ayat(self, out: list[ET.Element], bg: Mapping[str, Any]) -> None:
        urut: list[dict[str, Any]] = self.ren["fihris_ayat"]
        bentuk = str(bg["bentuk"])
        if bentuk == "surah":
            lebar = (2.6, 10.4, 2.0)
            tbl = self._buat_tabel(lebar, None, garis=True)
            tr0 = el("tr")
            tr0.append(el("trPr"))
            tr0[0].append(el("tblHeader"))
            for c, judul in enumerate(("السورة", "الآية", "الصفحة")):
                tr0.append(self._sel_teks(judul, align="center", bold=True, font=self.tj, width_dxa=cm_twip(lebar[c]), abu=True))
            tbl.append(tr0)
            for idx, a in enumerate(urut):
                tr = el("tr")
                sama = idx > 0 and urut[idx - 1]["s"] == a["s"]
                vm = "" if sama else "restart"
                tr.append(self._sel_teks("" if sama else str(a["surah"]), align="center", width_dxa=cm_twip(lebar[0]), vmerge=vm, valign="center"))
                tr.append(self._sel_ayat(str(a["pot"]), f" الآية {angka_cetak(a['a'], self.hindi)}", self.u_catatan, cm_twip(lebar[1])))
                bm = f"fi_{len(self.isian)}"
                tr.append(self._sel_teks(angka_cetak("00", self.hindi), align="center", bold=True, width_dxa=cm_twip(lebar[2]), bm_isian=(bm, a["bm"])))
                tbl.append(tr)
            out.append(tbl)
        elif bentuk == "baris_surah":
            lebar = (10.0, 2.5, 2.5)
            tbl = self._buat_tabel(lebar, None, garis=True)
            tr0 = el("tr")
            tr0.append(el("trPr"))
            tr0[0].append(el("tblHeader"))
            for c, judul in enumerate(("الآية", "رقمها", "الصفحة")):
                tr0.append(self._sel_teks(judul, align="center", bold=True, font=self.tj, width_dxa=cm_twip(lebar[c]), abu=True))
            tbl.append(tr0)
            s_tadi = -1
            for a in urut:
                if a["s"] != s_tadi:
                    s_tadi = a["s"]
                    trs = el("tr")
                    trs.append(self._sel_teks(
                        f"{angka_cetak(a['s'], self.hindi)}- سورة {a['surah']}", align="center", bold=True,
                        width_dxa=cm_twip(sum(lebar)), grid_span=3, keep_next=True,
                    ))
                    tbl.append(trs)
                tr = el("tr")
                tr.append(self._sel_ayat(str(a["pot"]), "", self.u_ayat, cm_twip(lebar[0])))
                tr.append(self._sel_teks(angka_cetak(a["a"], self.hindi), align="center", width_dxa=cm_twip(lebar[1])))
                bm = f"fi_{len(self.isian)}"
                tr.append(self._sel_teks(angka_cetak("00", self.hindi), align="center", width_dxa=cm_twip(lebar[2]), bm_isian=(bm, a["bm"])))
                tbl.append(tr)
            out.append(tbl)
        else:
            terbuka = bentuk == "terbuka"
            lebar = (7.9, 2.6, 2.5, 2.0)
            tbl = self._buat_tabel(lebar, None, garis=not terbuka)
            b_hdr = {"top": ("single", 6), "bottom": ("single", 6)} if terbuka else None
            tr0 = el("tr")
            tr0.append(el("trPr"))
            tr0[0].append(el("tblHeader"))
            for c, judul in enumerate(("الآية", "السورة", "رقمها", "الصفحة")):
                tr0.append(self._sel_teks(
                    judul, align="center", bold=True, font=self.ta if terbuka else self.tj,
                    width_dxa=cm_twip(lebar[c]), abu=not terbuka, borders=b_hdr,
                ))
            tbl.append(tr0)
            for idx, a in enumerate(urut):
                b_row = {"bottom": ("single", 6)} if terbuka and idx == len(urut) - 1 else None
                tr = el("tr")
                tr.append(self._sel_ayat(str(a["pot"]), "", self.u_ayat, cm_twip(lebar[0]), borders=b_row))
                tr.append(self._sel_teks(str(a["surah"]), align="center", width_dxa=cm_twip(lebar[1]), borders=b_row))
                tr.append(self._sel_teks(angka_cetak(a["a"], self.hindi), align="center", width_dxa=cm_twip(lebar[2]), borders=b_row))
                bm = f"fi_{len(self.isian)}"
                tr.append(self._sel_teks(angka_cetak("00", self.hindi), align="center", width_dxa=cm_twip(lebar[3]), borders=b_row, bm_isian=(bm, a["bm"])))
                tbl.append(tr)
            out.append(tbl)

    def _tulis_fihris_hadits(self, out: list[ET.Element], bg: Mapping[str, Any]) -> None:
        hadits: list[dict[str, Any]] = self.bahan["hadits"]
        bentuk = str(bg["bentuk"])
        if bentuk in ("titik", "huruf"):
            kelompok = bg.get("kelompok") or []
            pertama = True
            for i, h in enumerate(hadits):
                if i < len(kelompok) and kelompok[i]:
                    pg = el("p")
                    pg.append(buat_ppr(align="center", before_pt=0 if pertama else 12, after_pt=6, keep_next=True, rtl=True))
                    tulis_teks_runs(pg, str(kelompok[i]), self.tj, self.u_judul_sub, bold=True, rtl=True)
                    out.append(pg)
                    pertama = False
                kecil = str(h.get("r", "")) if bg.get("rawi") else ""
                ks = [h["k"], *h.get("lagi", ())]
                self._baris_titik(out, str(h["t"]), kecil, ks)
        elif bentuk == "ringkas":
            lebar = (13.0, 2.0)
            tbl = self._buat_tabel(lebar, None, garis=True)
            tr0 = el("tr")
            tr0.append(el("trPr"))
            tr0[0].append(el("tblHeader"))
            for c, judul in enumerate(("طرف الحديث", "الصفحة")):
                tr0.append(self._sel_teks(judul, align="center", bold=True, font=self.tj, width_dxa=cm_twip(lebar[c]), abu=True))
            tbl.append(tr0)
            for h in hadits:
                tr = el("tr")
                tr.append(self._sel_teks(str(h["t"]), align="both", width_dxa=cm_twip(lebar[0])))
                bm = f"fi_{len(self.isian)}"
                tr.append(self._sel_teks(angka_cetak("00", self.hindi), align="center", width_dxa=cm_twip(lebar[1]), bm_isian=(bm, [h["k"], *h.get("lagi", ())])))
                tbl.append(tr)
            out.append(tbl)
        else:
            terbuka = bentuk == "terbuka"
            lebar = (9.2, 3.8, 2.0)
            tbl = self._buat_tabel(lebar, None, garis=not terbuka)
            b_hdr = {"top": ("single", 6), "bottom": ("single", 6)} if terbuka else None
            tr0 = el("tr")
            tr0.append(el("trPr"))
            tr0[0].append(el("tblHeader"))
            for c, judul in enumerate((str(bg["kolom"]), "الراوي", "الصفحة")):
                tr0.append(self._sel_teks(
                    judul, align="center", bold=True, font=self.ta if terbuka else self.tj,
                    width_dxa=cm_twip(lebar[c]), abu=not terbuka, borders=b_hdr,
                ))
            tbl.append(tr0)
            for idx, h in enumerate(hadits):
                b_row = {"bottom": ("single", 6)} if terbuka and idx == len(hadits) - 1 else None
                tr = el("tr")
                tr.append(self._sel_teks(str(h["t"]), align="both", width_dxa=cm_twip(lebar[0]), borders=b_row))
                tr.append(self._sel_teks(str(h.get("r", "")), align="center", width_dxa=cm_twip(lebar[1]), borders=b_row))
                bm = f"fi_{len(self.isian)}"
                tr.append(self._sel_teks(angka_cetak("00", self.hindi), align="center", width_dxa=cm_twip(lebar[2]), borders=b_row, bm_isian=(bm, [h["k"], *h.get("lagi", ())])))
                tbl.append(tr)
            out.append(tbl)

    def _tulis_maudhuat(self, out: list[ET.Element], bg: Mapping[str, Any], di_awal: bool, pb_awal: bool = True) -> None:
        if di_awal:
            self._tulis_judul(out, str(bg["judul"]), "t_maudhuat", pb=pb_awal, setelah=14)
        if self.to_titik:
            for e in self.toc:
                teks = re.sub(r"^❖\s*", "", str(e["t"]))
                self._baris_titik(out, teks, "", [e["bm"]], tebal=(e["lvl"] == 0), indent_cm=0.6 * e["lvl"], spasi_tab=False)
        else:
            lebar = (13.0, 2.0)
            tbl = self._buat_tabel(lebar, None, garis=True)
            tr0 = el("tr")
            tr0.append(el("trPr"))
            tr0[0].append(el("tblHeader"))
            for c, judul in enumerate(("الموضوع", "الصفحة")):
                tr0.append(self._sel_teks(judul, align="center", bold=True, font=self.tj, width_dxa=cm_twip(lebar[c]), abu=True))
            tbl.append(tr0)
            for e in self.toc:
                tr = el("tr")
                lvl = int(e["lvl"])
                tr.append(self._sel_teks(
                    str(e["t"]), align="both", bold=(lvl == 0), width_dxa=cm_twip(lebar[0]),
                    right_twip=cm_twip(0.7 * lvl) if lvl > 0 else 0,
                ))
                bm = f"fi_{len(self.isian)}"
                tr.append(self._sel_teks(angka_cetak("00", self.hindi), align="center", width_dxa=cm_twip(lebar[1]), bm_isian=(bm, [e["bm"]])))
                tbl.append(tr)
            out.append(tbl)

    def _buat_basmalah(self, sect_pr_sampul: ET.Element) -> list[ET.Element]:
        out: list[ET.Element] = []
        pg_mar = sect_pr_sampul.find(W + "pgMar")
        top = int(pg_mar.get(W + "top", "1300")) if pg_mar is not None else 1300
        bot = int(pg_mar.get(W + "bottom", "800")) if pg_mar is not None else 800
        tinggi_pt = max(1.0, ((A4_H - top - bot) / 20.0) / 2.0 - 40.0)
        p_pb = el("p")
        p_pb.append(buat_ppr(align="center", line_exact_pt=tinggi_pt, page_break=True, rtl=True, widow=False))
        out.append(p_pb)
        p_b = el("p")
        p_b.append(buat_ppr(align="center", rtl=True))
        if self.ren.get("basmalah_utsmani"):
            tulis_teks_runs(p_b, str(self.ren["basmalah_utsmani"]), QF, 40, rtl=True, font_cs=QF)
        else:
            tulis_teks_runs(p_b, "\ufdfd", "Arabic Typesetting", 72, rtl=True, font_cs="Arabic Typesetting")
        out.append(p_b)
        return out

    def _bangun_footnotes_xml(self) -> bytes:
        root = ET.Element(W + "footnotes")
        # Separator (garis catatan kaki garis_catatan cm di kanan)
        sep = el("footnote", {"type": "separator", "id": "-1"})
        sp = el("p")
        lebar_garis = cm_twip(float(self.fmt["garis_catatan"]))
        sp.append(buat_ppr(
            align="left", before_pt=6, line_exact_pt=6, right_twip=max(0, self.lebar_twip - lebar_garis),
            rtl=True, widow=False, borders={"top": ("single", 4, 0)},
        ))
        sep.append(sp)
        root.append(sep)
        # Continuation separator
        csep = el("footnote", {"type": "continuationSeparator", "id": "0"})
        cp = el("p")
        cp.append(buat_ppr(align="left", rtl=True, widow=False))
        cr = el("r")
        cr.append(el("continuationSeparator"))
        cp.append(cr)
        csep.append(cp)
        root.append(csep)
        for fn in self.footnotes:
            root.append(fn)
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)

    def _pastikan_gaya_catatan(self) -> None:
        raw = self.entri["word/styles.xml"]
        daftarkan_ns(raw)
        root = ET.fromstring(raw)
        ada = {s.get(W + "styleId") for s in root.findall(W + "style")}
        if "FootnoteText" not in ada:
            st = el("style", {"type": "paragraph", "styleId": "FootnoteText"})
            st.append(el("name", {"val": "footnote text"}))
            st.append(el("basedOn", {"val": "Normal"}))
            st.append(buat_ppr(align="both", rtl=True))
            root.append(st)
        else:
            for st in root.findall(W + "style"):
                if st.get(W + "styleId") == "FootnoteText":
                    if (x := st.find(W + "pPr")) is not None:
                        st.remove(x)
                    idx_rpr = next((i for i, ch in enumerate(st) if ch.tag == W + "rPr"), len(st))
                    st.insert(idx_rpr, buat_ppr(align="both", rtl=True))
        if "FootnoteReference" not in ada:
            st = el("style", {"type": "character", "styleId": "FootnoteReference"})
            st.append(el("name", {"val": "footnote reference"}))
            rpr = el("rPr")
            rpr.append(el("vertAlign", {"val": "superscript"}))
            st.append(rpr)
            root.append(st)
        self.entri["word/styles.xml"] = serialisasi_xml(root)

        # Pastikan word/settings.xml mendaftarkan separator (-1) dan continuationSeparator (0)
        # agar Word memakai garis pemisah 4,5 cm di footnotes.xml, bukan garis bawaan 2 inci
        if "word/settings.xml" in self.entri:
            sraw = self.entri["word/settings.xml"]
            daftarkan_ns(sraw)
            sroot = ET.fromstring(sraw)
            if sroot.find(W + "footnotePr") is None:
                fpr = el("footnotePr")
                fpr.append(el("footnote", {"id": "-1"}))
                fpr.append(el("footnote", {"id": "0"}))
                # Sisipkan sebelum <w:compat> bila ada agar urutan skema OOXML sah
                idx = next((i for i, ch in enumerate(sroot) if ch.tag == W + "compat"), len(sroot))
                sroot.insert(idx, fpr)
                self.entri["word/settings.xml"] = serialisasi_xml(sroot)

    def _gabung_rels_dan_ct(self) -> None:
        # Update word/_rels/document.xml.rels
        rels_path = "word/_rels/document.xml.rels"
        rroot = ET.fromstring(self.entri[rels_path])
        # Hapus rels header/footer/footnotes lama agar tidak ganda
        for rel in list(rroot):
            if rel.get("Type") in (_REL_HEADER, _REL_FOOTER, _REL_FOOTNOTES):
                rroot.remove(rel)
        for rid, rtype, target in self.rels:
            ET.SubElement(rroot, f"{{{_REL_NS}}}Relationship", {"Id": rid, "Type": rtype, "Target": target})
        ET.register_namespace("", _REL_NS)
        self.entri[rels_path] = ET.tostring(rroot, encoding="utf-8", xml_declaration=True)

        # Update [Content_Types].xml
        ct_root = ET.fromstring(self.entri["[Content_Types].xml"])
        ada_def = {d.get("Extension", "").lower() for d in ct_root.findall(f"{{{_CT_NS}}}Default")}
        for ext, ctype in self.ct_default.items():
            if ext not in ada_def:
                ET.SubElement(ct_root, f"{{{_CT_NS}}}Default", {"Extension": ext, "ContentType": ctype})
        # Hapus override header/footer/footnotes lama yang sudah dihapus
        for ov in list(ct_root.findall(f"{{{_CT_NS}}}Override")):
            pn = ov.get("PartName", "")
            if pn.lstrip("/") not in self.entri:
                ct_root.remove(ov)
        ada_ov = {o.get("PartName") for o in ct_root.findall(f"{{{_CT_NS}}}Override")}
        for pn, ctype in self.ct_override.items():
            if pn not in ada_ov:
                ET.SubElement(ct_root, f"{{{_CT_NS}}}Override", {"PartName": pn, "ContentType": ctype})
        ET.register_namespace("", _CT_NS)
        self.entri["[Content_Types].xml"] = ET.tostring(ct_root, encoding="utf-8", xml_declaration=True)

    def _siapkan_sampul(self, sampul: str) -> tuple[list[ET.Element], ET.Element, dict[str, Any]]:
        if sampul == "mahad":
            self.entri, sampul_el, sect_sampul, s_meta = isi_sampul_mahad(self.bahan)
            return sampul_el, sect_sampul, s_meta
        if sampul == "qism":
            self.entri, sampul_el, sect_sampul, s_meta = isi_sampul_qism(self.bahan, self.tahun_str)
            return sampul_el, sect_sampul, s_meta
        with zipfile.ZipFile(MESIN / "sampul_qism.docx") as z:
            self.entri = {n: z.read(n) for n in z.namelist()}
        if sampul == "tengah":
            logo_rid = self._tambah_gambar(MESIN / "logo_berwarna.png")
            return buat_sampul_tengah(self.bahan, self.tahun_str, logo_rid)
        # templat: placeholder 1 paragraf; Word post-pass menukar sampul + kepala @templat
        p0 = el("p")
        p0.append(buat_ppr(align="center", rtl=True))
        m = cm_twip(2.5)
        sect_sampul = buat_sectpr(m, m, m, m, cm_twip(1.25), cm_twip(1.25), rtl=True)
        return [p0], sect_sampul, {"judul": [], "celah": []}

    def _bangun_belakang(
        self, isi_el: list[ET.Element], idx_maudhuat: int | None, sec_state: dict[str, Any]
    ) -> tuple[list[ET.Element], list[ET.Element]]:
        belakang_el: list[ET.Element] = []
        maudhuat_awal_el: list[ET.Element] = []
        for bg in self.ren["bagian"]:
            if bg.get("belakang"):
                target_list = belakang_el if belakang_el else isi_el
                self._tutup_bagian(target_list, self._sectpr_isi(
                    sec_state["hdr"], sec_state["ftr"], pg_fmt=sec_state["fmt"], pg_start=sec_state["start"]
                ))
                sec_state["hdr"], sec_state["ftr"] = self._hf_untuk("-")
                sec_state["start"] = None
            jenis = str(bg["jenis"])
            if jenis == "malahiq":
                mal_el, _ = self._tulis_rentang_blok(self.i_r + 1, sec_state)
                belakang_el.extend(mal_el)
                self.fihris_pertama = True
                continue
            if bool(bg.get("awal")) and idx_maudhuat is not None:
                self._tulis_maudhuat(maudhuat_awal_el, bg, di_awal=True, pb_awal=idx_maudhuat > 0)
                continue
            self._tulis_bagian_akhir(belakang_el, bg, jenis)
        return belakang_el, maudhuat_awal_el

    def _tulis_bagian_akhir(self, belakang_el: list[ET.Element], bg: Mapping[str, Any], jenis: str) -> None:
        self.n_t += 1
        bm = f"t_{self.n_t}"
        pb = self.fihris_pertama or not self.fihris_sambung
        self.fihris_pertama = False
        pb_eff = pb and not bool(bg.get("belakang"))
        self._tulis_judul(belakang_el, str(bg["judul"]), bm, pb_eff, atas=0 if pb_eff else 24, setelah=14)
        if not (jenis == "maudhuat" and self.to_titik):
            self.toc.append({"t": bg["judul"], "bm": bm, "lvl": 0})
        if jenis == "pustaka":
            self._tulis_pustaka(belakang_el)
        elif jenis == "ayat":
            self._tulis_fihris_ayat(belakang_el, bg)
        elif jenis == "hadits":
            self._tulis_fihris_hadits(belakang_el, bg)
        elif jenis == "maudhuat":
            self._tulis_maudhuat(belakang_el, bg, di_awal=False)

    def bangun(self, keluar: Path) -> dict[str, Any]:
        sampul = str(self.ren["sampul"])
        buang_sampul = bool(self.ren["buang_sampul"])
        sampul_el, sect_sampul, s_meta = self._siapkan_sampul(sampul)

        body_el: list[ET.Element] = []
        if not buang_sampul:
            body_el.extend(sampul_el)
            if self.ren.get("basmalah"):
                body_el.extend(self._buat_basmalah(sect_sampul))
            self._tutup_bagian(body_el, sect_sampul)
            self.n_isi_sec = 2
        else:
            self.n_isi_sec = 1

        awal_kepala = "-" if (self.ren.get("kepala_mulai") is not None or self.kepala == "templat") else self.kepala
        berj_awal = str(self.ren["judul_berjalan"].get("0", "")) if awal_kepala == "bagian" else ""
        hdr0, ftr0 = self._hf_untuk(awal_kepala, berj_awal, "awal")
        sec_state: dict[str, Any] = {
            "hdr": hdr0, "ftr": ftr0,
            "fmt": "arabicAbjad" if self.abjad else "decimal",
            "start": 1,
        }
        isi_el, idx_maudhuat = self._tulis_rentang_blok(0, sec_state)
        self.bm_sesudah_isi = f"t_{self.n_t + 1}"
        belakang_el, maudhuat_awal_el = self._bangun_belakang(isi_el, idx_maudhuat, sec_state)

        fihris_awal_ekor = ""
        if maudhuat_awal_el and idx_maudhuat is not None:
            # Jika tepat sebelum idx_maudhuat ada <w:sectPr> pada paragraf terakhir bagian depan
            # (karena nomor_satu / kepala_mulai menutup bagian tepat sebelum المقدمة), pindahkan <w:sectPr>
            # itu ke akhir maudhuat_awal_el agar فهرس الموضوعات berada di bagian depan (abjad/tanpa kepala)
            # dan المقدمة membuka bagian isi baru di halaman baru.
            if idx_maudhuat > 0 and isi_el[idx_maudhuat - 1].tag == W + "p":
                ppr_prev = isi_el[idx_maudhuat - 1].find(W + "pPr")
                sp_prev = ppr_prev.find(W + "sectPr") if ppr_prev is not None else None
                if ppr_prev is not None and sp_prev is not None:
                    ppr_prev.remove(sp_prev)
                    self._tutup_bagian(maudhuat_awal_el, sp_prev)
                    self.sec_count -= 1  # tidak menambah jumlah section, hanya memindah letak batasnya
                    if maudhuat_awal_el[-1].tag == W + "p":
                        p_sec = maudhuat_awal_el[-1]
                        fihris_awal_ekor = "_fa_ekor"
                        bm_id = self.next_bm
                        self.next_bm += 1
                        p_sec.insert(1, el("bookmarkStart", {"id": str(bm_id), "name": fihris_awal_ekor}))
                        p_sec.append(el("bookmarkEnd", {"id": str(bm_id)}))
            isi_el = isi_el[:idx_maudhuat] + maudhuat_awal_el + isi_el[idx_maudhuat:]

        body_el.extend(isi_el)
        body_el.extend(belakang_el)
        # Paragraf kosong 1 pt di ekor bila dokumen berakhir dengan tabel (wajib OOXML; uji_akhir_word)
        if body_el and body_el[-1].tag == W + "tbl":
            p_end = el("p")
            p_end.append(buat_ppr(align="center", line_exact_pt=1, rtl=True, widow=False))
            body_el.append(p_end)

        body_el.append(self._sectpr_isi(
            sec_state["hdr"], sec_state["ftr"], pg_fmt=sec_state["fmt"], pg_start=sec_state["start"]
        ))

        self._tambah_bagian("footnotes.xml", self._bangun_footnotes_xml(), _REL_FOOTNOTES, _CT_FOOTNOTES)
        self._pastikan_gaya_catatan()
        self._gabung_rels_dan_ct()

        doc_root = ET.Element(W + "document")
        body = ET.SubElement(doc_root, W + "body")
        for node in body_el:
            body.append(node)
        self.entri["word/document.xml"] = serialisasi_xml(doc_root)

        keluar.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(keluar, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for nama, data in self.entri.items():
                z.writestr(nama, data)

        return {
            "berkas": str(self.meta["berkas"]),
            "toc": self.toc,
            "isian": self.isian,
            "rujukan_hal": self.rujukan_hal,
            "bm_muqaddimah": self.bm_muqaddimah,
            "bm_sesudah_isi": self.bm_sesudah_isi,
            "n_isi_sec": self.n_isi_sec,
            "ulang": 2 if self.ulang else 0,
            "hindi": self.hindi,
            "abjad": self.abjad,
            "kepala": self.kepala,
            "kepala_judul": self.judul_kepala,
            "sampul": sampul,
            "buang_sampul": buang_sampul,
            "basmalah": bool(self.ren.get("basmalah")),
            "basmalah_utsmani": bool(self.ren.get("basmalah_utsmani")),
            "templat": self.meta.get("templat") or "",
            "u_kepala": self.u_kepala,
            "lebar_pt": self.lebar_twip / 20.0,
            "ta": self.ta,
            "tj": self.tj,
            "n_catatan": len(self.fn_map),
            "sampul_judul": s_meta["judul"] if not buang_sampul else [],
            "sampul_celah": s_meta["celah"] if not buang_sampul else [],
            "fihris_awal_ekor": fihris_awal_ekor,
            "fihris_awal_tabel": bool(maudhuat_awal_el) and not self.to_titik,
        }


def rakit_docx(bahan: Mapping[str, Any], keluar: str | Path) -> dict[str, Any]:
    """Bangun `.docx` lengkap secara murni di Python dari `bahan` (`olah.BahanRakit`); kembalikan metadata post-pass."""
    return _PerakitDocx(bahan).bangun(Path(keluar))
