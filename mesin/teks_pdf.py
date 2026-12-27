# SPDX-License-Identifier: AGPL-3.0-or-later
"""Teks PDF buatan Word supaya bisa disalin dan dicari (Ctrl+F) dengan benar. Dipanggil `rakit` sesudah Word menyimpan PDF.

Word menulis huruf Arab di PDF dalam urutan tampak (kiri ke kanan); pembaca PDF (Chrome/Edge, Firefox, SumatraPDF)
membaliknya per huruf. Glyph sambungan (mis. «لا», «في», «لله») dipetakan Word ke beberapa huruf dalam urutan baca,
sehingga ikut terbalik: «الله» tersalin «هللا», «المقدمة» «املقدمة». Word juga kadang memetakan glyph harakat ke huruf
lain (syaddah jadi «ن»). Yang diubah hanya peta glyph -> huruf (ToUnicode); tampilan halaman tidak berubah.
"""
from __future__ import annotations

import dataclasses, enum, functools, os, re, struct, unicodedata
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import huruf
from berkas import sementara
from dasar import ANGKA_LATIN, REF_PDF
from norma import norm, padat


class JenisNomor(enum.Enum):
    LATIN = 1
    HINDI = 2
    LAIN = 3


class _ZonaHalaman(enum.Enum):
    ISI = enum.auto()
    BELAKANG = enum.auto()


@dataclasses.dataclass(frozen=True, slots=True)
class _PotonganTeks:
    y_bawah: float
    x0: float
    x1: float
    ukuran: float
    teks: str
    math: bool


@dataclasses.dataclass
class _HasilHalamanPDF:
    nomor: dict[int, JenisNomor] = dataclasses.field(default_factory=dict)
    ujung: list[int] = dataclasses.field(default_factory=list)
    kosong: list[int] = dataclasses.field(default_factory=list)
    meluap: list[int] = dataclasses.field(default_factory=list)
    sisa: list[int] = dataclasses.field(default_factory=list)


_ARAB_CMAP = re.compile(r"[\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufeff]")
_HARAKAT_DASAR = re.compile(r"[\u064b-\u065f\u0670]")


_SFNT_MAGIK = (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1")
_CMAP_URUT = ((3, 10), (0, 6), (0, 4), (3, 1), (0, 3), (0, 2), (0, 1), (0, 0))
_BFCHAR_BLOK = re.compile(r"beginbfchar(.*?)endbfchar", re.S)
_BFRANGE_BLOK = re.compile(r"beginbfrange(.*?)endbfrange", re.S)
_BF_PASANG = re.compile(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>")
_BF_RENTANG = re.compile(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]*>)")
_HEX_TOKEN = re.compile(r"<([0-9A-Fa-f]*)>")
_BERSIH_NOMOR = re.compile(r"[\s\u200c\u200e\u200f\-\u2013]")
_KURUNG_AKHIR = re.compile(r"\s*\([^()]{1,4}\)$")
_TITIK_ISIAN = re.compile(r"\.{4,}|0{4,}")
_SPASI = re.compile(r"\s+")


def _tabel_sfnt(mv: memoryview) -> dict[bytes, tuple[int, int]]:
    if len(mv) < 12:
        return {}
    awal = struct.unpack_from(">I", mv, 12)[0] if bytes(mv[:4]) == b"ttcf" and len(mv) >= 16 else 0
    if awal + 12 > len(mv) or bytes(mv[awal:awal + 4]) not in _SFNT_MAGIK:
        return {}
    jumlah = struct.unpack_from(">H", mv, awal + 4)[0]
    if awal + 12 + jumlah * 16 > len(mv):
        return {}
    hasil: dict[bytes, tuple[int, int]] = {}
    pos = awal + 12
    for _ in range(jumlah):
        off, panjang = struct.unpack_from(">II", mv, pos + 8)
        hasil[bytes(mv[pos:pos + 4])] = (off, panjang)
        pos += 16
    return hasil


def _nama_ps(mv: memoryview, noff: int) -> str:
    _, jumlah, off_teks = struct.unpack_from(">HHH", mv, noff)
    dasar_teks = noff + off_teks
    calon: dict[tuple[int, int, int], str] = {}
    pos = noff + 6
    for _ in range(jumlah):
        pid, eid, lid, nid, slen, soff = struct.unpack_from(">HHHHHH", mv, pos)
        pos += 12
        if nid != 6:
            continue
        pot = bytes(mv[dasar_teks + soff:dasar_teks + soff + slen])
        try:
            teks = pot.decode("utf-16-be") if pid in (0, 3) else pot.decode("mac_roman") if (pid, eid) == (1, 0) else ""
        except UnicodeDecodeError:
            continue
        if teks:
            calon[(pid, eid, lid)] = teks
    for kunci in ((3, 1, 0x0409), (3, 10, 0x0409), (1, 0, 0)):
        if kunci in calon:
            return calon[kunci].replace(" ", "")
    return (next((v for (pid, _, _), v in calon.items() if pid in (0, 3)), "") or next(iter(calon.values()), "")).replace(" ", "")


def _cmap_fmt4(mv: memoryview, off: int) -> dict[int, int]:
    nseg = struct.unpack_from(">H", mv, off + 6)[0] // 2
    end_off = off + 14
    start_off = end_off + nseg * 2 + 2
    delta_off = start_off + nseg * 2
    range_off = delta_off + nseg * 2
    ends = struct.unpack_from(f">{nseg}H", mv, end_off)
    starts = struct.unpack_from(f">{nseg}H", mv, start_off)
    deltas = struct.unpack_from(f">{nseg}h", mv, delta_off)
    ranges = struct.unpack_from(f">{nseg}H", mv, range_off)
    out: dict[int, int] = {}
    for idx in range(nseg):
        s_cp, e_cp, d, ro = starts[idx], ends[idx], deltas[idx], ranges[idx]
        if s_cp == 0xFFFF and e_cp == 0xFFFF:
            break
        if ro == 0:
            for cp in range(s_cp, e_cp + 1):
                if gid := (cp + d) & 0xFFFF:
                    out[cp] = gid
        else:
            ro_pos = range_off + idx * 2 + ro
            for cp in range(s_cp, e_cp + 1):
                if g := struct.unpack_from(">H", mv, ro_pos + (cp - s_cp) * 2)[0]:
                    if gid := (g + d) & 0xFFFF:
                        out[cp] = gid
    return out


def _baca_cmap(mv: memoryview, coff: int) -> dict[int, int]:
    _, nsub = struct.unpack_from(">HH", mv, coff)
    subs: dict[tuple[int, int], int] = {}
    pos = coff + 4
    for _ in range(nsub):
        pid, eid, sub_off = struct.unpack_from(">HHI", mv, pos)
        subs[(pid, eid)] = coff + sub_off
        pos += 8
    best = next((subs[k] for k in _CMAP_URUT if k in subs), None)
    if best is None:
        return {}
    fmt = struct.unpack_from(">H", mv, best)[0]
    if fmt == 4:
        return _cmap_fmt4(mv, best)
    if fmt == 12:
        ngroups = struct.unpack_from(">I", mv, best + 12)[0]
        out: dict[int, int] = {}
        gp = best + 16
        for _ in range(ngroups):
            s_cp, e_cp, s_gid = struct.unpack_from(">III", mv, gp)
            gp += 12
            for cp in range(s_cp, e_cp + 1):
                if gid := s_gid + (cp - s_cp):
                    out[cp] = gid
        return out
    return {}


def _baca_coverage(mv: memoryview, off: int) -> list[int]:
    fmt, jumlah = struct.unpack_from(">HH", mv, off)
    if fmt == 1:
        return list(struct.unpack_from(f">{jumlah}H", mv, off + 4))
    if fmt == 2:
        out: list[int] = []
        pos = off + 4
        for _ in range(jumlah):
            awal, akhir, idx_awal = struct.unpack_from(">HHH", mv, pos)
            pos += 6
            perlu = idx_awal + (akhir - awal) + 1
            if len(out) < perlu:
                out.extend([0] * (perlu - len(out)))
            for g in range(awal, akhir + 1):
                out[idx_awal + (g - awal)] = g
        return out
    return []


def _baca_gsub_subtabel(
    mv: memoryview, jenis: int, st: int, subs_1: list[dict[int, int]], subs_4: list[list[tuple[int, list[int]]]]
) -> None:
    if jenis == 7:
        _, jenis, ext_off = struct.unpack_from(">HHI", mv, st)
        st += ext_off
    if jenis == 1:
        sfmt, cov_off = struct.unpack_from(">HH", mv, st)
        cov = _baca_coverage(mv, st + cov_off)
        if sfmt == 1:
            delta = struct.unpack_from(">h", mv, st + 4)[0]
            subs_1.append({g: (g + delta) & 0xFFFF for g in cov})
        elif sfmt == 2:
            gc = struct.unpack_from(">H", mv, st + 4)[0]
            subs_1.append(dict(zip(cov, struct.unpack_from(f">{gc}H", mv, st + 6))))
    elif jenis == 4:
        sfmt, cov_off, lsc = struct.unpack_from(">HHH", mv, st)
        if sfmt != 1:
            return
        cov = _baca_coverage(mv, st + cov_off)
        ligs: list[tuple[int, list[int]]] = []
        for awal_g, lso in zip(cov, struct.unpack_from(f">{lsc}H", mv, st + 6)):
            ls_pos = st + lso
            lc = struct.unpack_from(">H", mv, ls_pos)[0]
            for ligo in struct.unpack_from(f">{lc}H", mv, ls_pos + 2):
                lp = ls_pos + ligo
                lig_g, comp_cnt = struct.unpack_from(">HH", mv, lp)
                ligs.append((lig_g, [awal_g, *struct.unpack_from(f">{comp_cnt - 1}H", mv, lp + 4)]))
        if ligs:
            subs_4.append(ligs)


def _baca_gsub(mv: memoryview, goff: int) -> tuple[list[dict[int, int]], list[list[tuple[int, list[int]]]]]:
    subs_1: list[dict[int, int]] = []
    subs_4: list[list[tuple[int, list[int]]]] = []
    ll_off = goff + struct.unpack_from(">H", mv, goff + 8)[0]
    lcount = struct.unpack_from(">H", mv, ll_off)[0]
    for lo in struct.unpack_from(f">{lcount}H", mv, ll_off + 2):
        lk = ll_off + lo
        ltype, _, scount = struct.unpack_from(">HHH", mv, lk)
        for so in struct.unpack_from(f">{scount}H", mv, lk + 6):
            _baca_gsub_subtabel(mv, ltype, lk + so, subs_1, subs_4)
    return subs_1, subs_4


@functools.lru_cache(maxsize=64)
def _peta_berkas_ttf(jalur: str, mtime_ns: int, ukuran: int) -> tuple[str, dict[int, str]] | None:
    mv = memoryview(Path(jalur).read_bytes())
    tabel = _tabel_sfnt(mv)
    if b"name" not in tabel:
        return None
    nama_ps = _nama_ps(mv, tabel[b"name"][0])
    cmap = _baca_cmap(mv, tabel[b"cmap"][0]) if b"cmap" in tabel else {}
    punya_kode: set[int] = set()
    teks: dict[int, set[str]] = {}
    for cp in sorted(cmap):
        g = cmap[cp]
        punya_kode.add(g)
        teks.setdefault(g, set()).add(_baca(chr(cp)))
    subs_1, subs_4 = _baca_gsub(mv, tabel[b"GSUB"][0]) if b"GSUB" in tabel else ([], [])
    for _ in range(3):  # ligatur dari bentuk hasil ganti tunggal, dan sebaliknya
        for mp in subs_1:
            for dari, jadi in mp.items():
                if dari in teks and jadi not in punya_kode:  # glyph yang punya kode sendiri: kodenya yang benar
                    teks.setdefault(jadi, set()).update(teks[dari])
        for ligs in subs_4:
            for lig_g, bagian in ligs:
                if lig_g not in punya_kode and all(len(teks.get(b, ())) == 1 for b in bagian):
                    teks.setdefault(lig_g, set()).add("".join(next(iter(teks[b])) for b in bagian))
    hasil = {g: next(iter(v)) for g, v in teks.items() if len(v) == 1}
    return nama_ps, hasil


def _isi_glyph(basefont: str, daftar: Mapping[str, Path]) -> dict[int, str]:
    ps = basefont.split("+", 1)[-1]            # «BCDLEE+TraditionalArabic-Bold»; nama panjang dipotong Word
    keluarga = ps.split("-")[0]
    for nama, berkas in daftar.items():
        if not nama.startswith(keluarga) or not berkas.exists():
            continue
        try:
            st = berkas.stat()
            info = _peta_berkas_ttf(str(berkas), st.st_mtime_ns, st.st_size)
            if info is None:
                continue
            nama_ps, peta = info
            if nama_ps.startswith(ps) or ps.startswith(nama_ps):
                return peta
        except (OSError, struct.error, ValueError, IndexError):
            continue
    return {}


def _baca(s: str) -> str:
    """Bentuk sajian (mis. U+FC60 « َّ» atau U+FEFB «لا») -> huruf biasa, tanpa spasi pengantar harakat lepas."""
    return unicodedata.normalize("NFKC", s).strip()


def _dasar(s: str) -> str:
    return _HARAKAT_DASAR.sub("", s).replace(" ", "")


def _peta(teks: str) -> dict[int, str]:
    """ToUnicode -> {glyph: teks}, bfchar dan bfrange."""
    peta = {}
    hx = lambda h: bytes.fromhex(h).decode("utf-16-be")
    for blok in _BFCHAR_BLOK.findall(teks):
        for a, b in _BF_PASANG.findall(blok):
            peta[int(a, 16)] = hx(b)
    for blok in _BFRANGE_BLOK.findall(teks):
        for a, b, d in _BF_RENTANG.findall(blok):
            a, b = int(a, 16), int(b, 16)
            if d.startswith("["):
                for i, x in enumerate(_HEX_TOKEN.findall(d)):
                    peta[a + i] = hx(x)
            else:
                s = hx(d[1:-1])
                for i in range(b - a + 1):
                    peta[a + i] = s[:-1] + chr(ord(s[-1]) + i) if s else s
    return peta


def _cmap(peta: Mapping[int, str]) -> bytes:
    baris = [f"<{g:04X}> <{s.encode('utf-16-be').hex().upper()}>" for g, s in sorted(peta.items())]
    blok = "".join(f"{len(baris[i:i + 100])} beginbfchar\n" + "\n".join(baris[i:i + 100]) + "\nendbfchar\n"
                   for i in range(0, len(baris), 100))
    return ("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
            "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n" + blok +
            "endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n").encode("latin1")


def _gid(doc: Any, font_xref: int) -> Callable[[int], int]:
    """Nomor glyph di PDF (CID) -> nomor glyph di berkas huruf. Word kadang menulis peta CIDToGIDMap sendiri, bukan
    Identity (nomor halaman: CID 49 = glyph ١ nomor 206); tanpa peta itu glyph ١ dibaca sebagai huruf lain."""
    jenis, nilai = doc.xref_get_key(font_xref, "DescendantFonts")
    if jenis == "xref":
        m = REF_PDF.match(nilai)
        nilai = doc.xref_object(int(m.group(1))) if m else ""
    m = REF_PDF.search(nilai)
    if not m:
        return lambda c: c
    cid_jenis, cid_val = doc.xref_get_key(int(m.group(1)), "CIDToGIDMap")
    if cid_jenis != "xref":  # /Identity atau tidak ada
        return lambda c: c
    m_cid = REF_PDF.match(cid_val)
    data = doc.xref_stream(int(m_cid.group(1))) if m_cid else b""
    if not data:
        return lambda c: c
    return lambda c: int.from_bytes(data[2 * c:2 * c + 2], "big") if 2 * c + 2 <= len(data) else c


def _baris(hal: Any) -> list[_PotonganTeks]:
    tinggi = float(hal.rect.height)
    out: list[_PotonganTeks] = []
    for b in hal.get_text("dict").get("blocks", ()):
        if b.get("type") != 0:
            continue
        for ln in b.get("lines", ()):
            for s in ln.get("spans", ()):
                t = s.get("text", "")
                if not t.strip():
                    continue
                x0, _y0, x1, y1 = s["bbox"]
                math = "CambriaMath" in str(s.get("font", ""))
                out.append(_PotonganTeks(tinggi - y1, float(x0), float(x1), float(s.get("size", 0.0)), t, math))
    return out


def _gambar(hal: Any) -> list[tuple[float, float]]:
    """(bawah, puncak) dalam pt dari bawah halaman untuk tiap gambar yang digambar di halaman: dipakai untuk
    memastikan pengantar «…الآتي:» diikuti gambar #G, serta membedakan gambar isi dari logo di kepala/kaki halaman."""
    tinggi = float(hal.rect.height)
    return [(tinggi - float(im["bbox"][3]), tinggi - float(im["bbox"][1]))
            for im in hal.get_image_info(xrefs=True) if im.get("bbox")]


# halaman sisa di bagian belakang: diukur di PDF nyata (فهرس meluap 5 baris = 16-17 kata; dua entri المصادر panjang
# = 4 baris, 41 kata)
SISA_KATA = 40
SISA_BARIS = 5


def _jumlah_baris(potong: Sequence[_PotonganTeks], ukuran: float) -> int:
    """Jumlah baris teks dari potongan `_baris`: potongan yang tingginya berselisih kurang dari ±0,6 ukuran matan = satu
    baris (sel tabel dan huruf ayat yang naik-turun sedikit)."""
    y = sorted(p.y_bawah for p in potong)
    return sum(1 for a, b in zip([None] + y, y) if a is None or b - a > 0.6 * ukuran)


TEPI = 65  # pt dari tepi atas/bawah: nomor halaman (1,25 cm) ada di sini, matan dan catatan kaki (tepi 2,5 cm) tidak
BATAS_TEPI = 18  # pt (±6 mm) dari tepi kiri/kanan kertas: teks/rumus/tabel yang melewati batas ini hampir terpotong


def _jenis_nomor(tepi: Sequence[str]) -> JenisNomor | None:
    """Jenis nomor halaman dari potongan teks kepala dan kaki halaman (@kepala: nomor di kaki, atau di kepala di samping
    judul dan garis): potongan yang isinya angka saja (tanpa spasi, tanda arah, dan «-» pengapit @kepala: kaki).
    Tanpa itu, potongan pendek tanpa angka = nomor huruf (@nomor: abjad); judul dan garis «____» di kepala lebih
    panjang. None = halaman tanpa nomor (atau nomor di kotak teks kepala @templat yang tidak terbaca)."""
    bersih = [s for s in (_BERSIH_NOMOR.sub("", t) for t in tepi) if s]
    angka = "".join(s for s in bersih if s.isdigit())
    if angka:
        return JenisNomor.LATIN if angka.isascii() else JenisNomor.HINDI
    return JenisNomor.LAIN if any(len(s) <= 3 for s in bersih) else None


def _ada(kata: str, teks: str) -> bool:
    """`kata` (padat) ada di `teks`, boleh dengan urutan huruf yang tertukar: teks PDF Word membalik huruf glyph
    sambungan («بين» tersalin «بني», «الإسلام» «اإلسالم») dan kadang memindah ujung baris ke awalnya («…عند الفقهاء»
    tersalin «ءاحكم … عند الفقه»), jadi tiap baris juga dicoba diputar. Huruf yang kurang atau lebih tetap tidak ada
    («بيع» bukan «البيع»)."""
    urut, n = sorted(kata), len(kata)
    # Semua jendela tiap putaran baris sama dengan jendela baris melingkar; cukup sambung awalan sekali.
    calon = [padat(teks)] + [p + p[:n - 1] for p in map(padat, teks.splitlines()) if n <= len(p)]
    return any(kata in c or any(sorted(c[i:i + n]) == urut for i in range(len(c) - n + 1)) for c in calon)


def _periksa_sampul_pdf(sampul: str, meta: Mapping[str, Any]) -> list[str]:
    pesan = []
    polos = _SPASI.sub("", sampul.replace("…", "...")).translate(ANGKA_LATIN)
    nim = str(meta.get("nim") or "").translate(ANGKA_LATIN)
    for n in {nim, nim[::-1]} - {""}:
        polos = polos.replace(n, "")
    if _TITIK_ISIAN.search(polos):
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
    return pesan


def _periksa_isi_halaman(
    doc: Any, awal: int, fmt: Mapping[str, Any], judul_belakang: set[str]
) -> _HasilHalamanPDF:
    hasil = _HasilHalamanPDF()
    zona = _ZonaHalaman.ISI
    batas = float(fmt["catatan"]) + 0.5
    batas_rumus = float(fmt.get("latin", 12))
    matan_pt = float(fmt["matan"])
    for i in range(awal + 1, len(doc) + 1):
        hal = doc[i - 1]
        lebar, tinggi = float(hal.rect.width), float(hal.rect.height)
        potong = sorted(_baris(hal), key=lambda p: -p.x0)
        gambar = _gambar(hal)
        jenis = _jenis_nomor([p.teks for p in potong if p.y_bawah < TEPI or p.y_bawah > tinggi - TEPI])
        if jenis:
            hasil.nomor[i] = jenis
        isi = [p for p in potong if TEPI < p.y_bawah < tinggi - TEPI]
        gambar_isi = [g for g in gambar if g[1] > TEPI and g[0] < tinggi - TEPI]
        if not isi and not gambar_isi:
            hasil.kosong.append(i)
        if any(p.x0 < BATAS_TEPI or p.x1 > lebar - BATAS_TEPI for p in isi):
            hasil.meluap.append(i)
        besar: dict[int, list[str]] = {}
        for p in isi:
            if p.ukuran > matan_pt + 0.5:
                besar.setdefault(round(p.y_bawah), []).append(p.teks)
        if zona is _ZonaHalaman.ISI and any("".join(sorted(padat("".join(t)))) in judul_belakang for t in besar.values()):
            zona = _ZonaHalaman.BELAKANG
        elif zona is _ZonaHalaman.BELAKANG and not besar and isi and (
            sum(len(p.teks.split()) for p in isi) < SISA_KATA or _jumlah_baris(isi, matan_pt) <= SISA_BARIS
        ):
            hasil.sisa.append(i)
        matan = [p for p in isi if p.ukuran >= batas]
        if matan and _ujung_pengantar(matan, potong, gambar, batas_rumus):
            hasil.ujung.append(i)
    return hasil


def _ujung_pengantar(
    matan: Sequence[_PotonganTeks], potong: Sequence[_PotonganTeks], gambar: Sequence[tuple[float, float]], batas_rumus: float
) -> bool:
    y0 = min(p.y_bawah for p in matan)
    akhir = "".join(p.teks for p in matan if abs(p.y_bawah - y0) < 3).strip()
    while _KURUNG_AKHIR.search(akhir):
        akhir = _KURUNG_AKHIR.sub("", akhir)
    disusul_isi = any(TEPI < puncak < y0 for _, puncak in gambar) or any(
        TEPI < p.y_bawah < y0 - 2 and p.ukuran >= batas_rumus and p.math for p in potong)
    return akhir.endswith(":") and not disusul_isi


def _format_peringatan_pdf(
    hasil: _HasilHalamanPDF, ukuran: Sequence[tuple[int, int]], meta: Mapping[str, Any], rencana: Mapping[str, Any],
) -> list[str]:
    pesan = []
    hindi = meta.get("angka", "hindi") == "hindi"
    if hindi:
        salah = [i for i, j in hasil.nomor.items() if j is JenisNomor.LATIN]
    else:
        pertama = min((i for i, j in hasil.nomor.items() if j is JenisNomor.LATIN), default=None)
        abjad = rencana["abjad"] if "abjad" in rencana else meta.get("nomor") in ("abjad", "mukadimah")
        salah = [i for i, j in hasil.nomor.items()
                 if j is not JenisNomor.LATIN and not (abjad and j is JenisNomor.LAIN and (pertama is None or i < pertama))]
    if salah:
        jenis, lawan = ("0123", "٠١٢٣ (bawaan)") if hindi else ("bukan 0123", "0123 (@angka: latin)")
        pesan.append(f"nomor halaman tercetak {jenis} padahal @angka {lawan} di {len(salah)} halaman "
                     f"(halaman PDF ke-{', '.join(map(str, salah[:5]))}{' …' if len(salah) > 5 else ''}): rakit lagi.")
    if len(ukuran) > 1:
        pesan.append("ukuran kertas di PDF ini bercampur (" + "، ".join(f"{w}×{h} pt" for w, h in ukuran)
                     + "): semua halaman semestinya A4; rakit lagi, masih begitu → sebut di laporan akhir.")
    if hasil.kosong:
        pesan.append(f"halaman kosong (tanpa isi) di halaman PDF ke-{', '.join(map(str, hasil.kosong))}: "
                     "buka halamannya (`pratinjau`); #H berlebih di naskah → buang, tidak ada → sebut di laporan akhir.")
    if hasil.meluap:
        pesan.append(f"teks meluap ke tepi kertas di halaman PDF ke-{', '.join(map(str, hasil.meluap))}: "
                     "periksa tata letak (tabel #J atau tautan panjang) dengan `pratinjau`.")
    if hasil.sisa:
        pesan.append(f"halaman sisa di المصادر/الفهارس (kurang dari {SISA_KATA} kata atau paling banyak {SISA_BARIS} baris "
                     f"lanjutan tabel atau daftar halaman sebelumnya) di halaman PDF ke-{', '.join(map(str, hasil.sisa))}: lihat lewat `pratinjau`; فهرس الموضوعات "
                     "yang meluap → @maudhuat: titik, فهرس yang tiap kali mulai halaman baru → @fihris: sambung, lalu rakit "
                     "lagi; masih begitu → sebut di laporan akhir.")
    if hasil.ujung:
        pesan.append(f"baris terakhir matan berakhir «:» (pengantar terpisah dari isinya di halaman berikutnya) di halaman "
                     f"PDF ke-{', '.join(map(str, hasil.ujung))}: lihat halamannya; perlu → pendekkan/panjangkan paragraf sebelumnya.")
    return pesan


def periksa(pdf: str | os.PathLike[str], bahan: Mapping[str, Any]) -> list[str]:
    """Peringatan sesudah rakit (tidak menggagalkan): sampul, angka halaman, ukuran kertas, halaman kosong/meluap/sisa/ujung."""
    import pymupdf
    meta, rencana = bahan["meta"], bahan.get("cetak") or {}
    fmt = rencana.get("format") or bahan["format"]
    pesan = []
    tanpa_sampul = rencana["buang_sampul"] if "buang_sampul" in rencana else meta.get("tanpa_sampul")
    awal = 0 if tanpa_sampul else 1
    judul_belakang = {"".join(sorted(padat(b["judul"]))) for b in rencana.get("bagian") or ()
                      if b.get("judul") and not b.get("awal")}
    with pymupdf.open(pdf) as doc:
        if awal and len(doc):
            pesan += _periksa_sampul_pdf(doc[0].get_text("text") or "", meta)
        ukuran = sorted({(round(float(h.rect.width)), round(float(h.rect.height))) for h in doc})
        hasil = _periksa_isi_halaman(doc, awal, fmt, judul_belakang)
    pesan += _format_peringatan_pdf(hasil, ukuran, meta, rencana)
    return pesan


def betulkan(pdf: str | os.PathLike[str]) -> int:
    """Tulis ulang peta glyph -> huruf tiap huruf Word (Type0) di `pdf`. Hasil: jumlah glyph yang petanya diubah."""
    import pymupdf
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
                m_tu = REF_PDF.match(tu_val)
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
                        if any(_ARAB_CMAP.search(s) or s.isdigit() for s in lama.values()) else {})
                gid = _gid(doc, xref)
                baru = {}
                for g, s in lama.items():
                    teks = asli.get(gid(g))
                    # Word memetakan glyph menurut kemunculan pertamanya: ligatur «نا» bisa jadi «نًّ», syaddah jadi «ن».
                    # Huruf yang digambar glyph itu (dari font) menang kalau hurufnya (tanpa harakat) berbeda
                    if teks and _ARAB_CMAP.search(teks) and _dasar(teks) != _dasar(s):
                        s = teks
                    # glyph sambungan berisi beberapa huruf Arab (juga ﷺ = «صلى الله عليه وسلم»): dibalik, supaya kembali
                    # urut sesudah dibalik pembaca PDF
                    if len(s) > 1 and _ARAB_CMAP.search(s):
                        s = s[::-1]
                    ubah += s != lama[g]
                    baru[g] = s
                doc.update_stream(tu_xref, _cmap(baru))
        with sementara(pdf) as part:
            doc.save(str(part), deflate=True)
    return ubah
