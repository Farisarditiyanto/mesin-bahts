# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bukti <<luar|berkas.pdf|hal>>: kutipan dari PDF penelitian (jurnal, risalah) yang disimpan di folder bahts
dicari di teks PDF itu, bukan di Shamela. Dipanggil `cek` (cek_kutipan.cek_pdf). Hasilnya hanya PENUNJUK HALAMAN, tidak pernah
bukti: teks PDF tidak bisa dipercaya seperti teks Shamela.

- Teks PDF buatan Word (kebanyakan jurnal Arab) mengambil huruf sambungan dengan urutan terbalik: «المقدمة» jadi
  «املقدمة», «الله» jadi «هللا». Karena itu kata dicocokkan menurut hurufnya, urutan huruf di dalam kata diabaikan;
  akibatnya kata yang memang berbeda (العلم/العمل) tidak bisa dibedakan.
- Sebagian PDF menyimpan kata satu baris dari kiri ke kanan: tiap halaman dicoba juga dengan urutan kata per baris
  dibalik; akibatnya kutipan yang urutan katanya dibalik bisa ikut cocok.
- Angka tidak dicocokkan (`padat` membuangnya). Halaman hasil scan (gambar tanpa teks) dicoba dibaca per halaman yang
  dirujuk lewat CLI `waraqa` bila terpasang (hasilnya di-cache di disk); bila `waraqa` tidak ada, ditandai scan.
"""
from __future__ import annotations

import enum, functools, hashlib, os, re, threading, unicodedata
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from dasar import ARAB, ARAH, REF_PDF, RENTANG_ANGKA, galat_pdf
from norma import HARAKAT, PEMBENTUK_HARAKAT, padat


class StatusCuplikan(enum.StrEnum):
    SCAN = "scan"
    TERBACA = "terbaca"
    TANPA_KUTIPAN = "tanpa kutipan"


KATA_ARAB = re.compile(r"[ء-ي]+")
# Sebagian pembaca PDF membalik teks visual per titik kode, sehingga harakat berpindah ke depan kata.
HARAKAT_LEPAS = re.compile(r"(?<!\S)[\u064b-\u065f\u0670]+(?=[ء-ي])")
# Kata fungsi/umum yang mustahil (atau amat jarang) muncul terbalik pada teks Arab normal; dipakai membedakan
# baris PDF yang hurufnya tersimpan dalam urutan visual kiri-ke-kanan («ةيبرعلا ةغللا») dari baris normal.
BALIK_KHAS = frozenset("يف نم ىلع ىلإ نع اذه يتلا يذلا كلذ ثحبلا ةساردلا ةيبرعلا يملاسإلا".split())
NORMAL_KHAS = frozenset("في من على إلى عن هذا التي الذي ذلك البحث الدراسة العربية الإسلامي".split())
CERMIN = str.maketrans("()[]{}«»<>", ")(][}{»«><")
# Segmen LTR (URL, surel, kata/frasa Latin, bilangan/rentang/daftar bertanda koma) yang ikut terbalik saat baris dibalik
# utuh: tiap segmen dibalik kembali agar kembali kiri-ke-kanan («71 SRFI» -> «IFRS 17», «moc.elpmaxe@resu» -> «user@example.com»).
_LTR_KATA = r"/?[A-Za-z0-9٠-٩](?:[A-Za-z0-9٠-٩._:/?=&%+\-–@#~]*[A-Za-z0-9٠-٩])?"
LTR_SEGMEN = re.compile(rf"{_LTR_KATA}(?:(?:\s*[,;]\s*|\s+){_LTR_KATA})*")
# Ligatur Word PDF yang urutannya pasti terbalik («الله» -> «هللا», «الإ/الأ/الآ» -> «اإل/األ/اآل»).
LIGATUR_WORD = (("هللا", "الله"), ("اإل", "الإ"), ("األ", "الأ"), ("اآل", "الآ"))
MIN_ARAB = 50  # huruf Arab di satu halaman; kurang dari ini = halaman gambar (scan) atau kosong
MIN_TEKS = 20  # huruf bukan spasi (Arab maupun Latin) untuk menganggap halaman PDF punya lapisan teks terbaca
WARAQA_MODEL = "v1-int8"
WARAQA_SISI = 2200
WARAQA_BALIK_MIN = 0.72
WARAQA_BATAS = 60
MAKS_OCR_RENTANG = 10  # batas halaman per rentang yang di-OCR otomatis agar kutipan rentang besar tidak macet
_TINTA = bytes(1 if i < 180 else 0 for i in range(256))
AKHIR_EOF = 4096  # bita terakhir berkas PDF yang diperiksa untuk penanda %%EOF dan data susulan
MAKS_POHON_PDF = 64  # batas kedalaman pohon /Pages untuk mencegah rekursi tak berujung pada PDF cacat


def _baca_count_pdf(doc: Any, pages_xref: int) -> int | None:
    """Nilai integer /Count pada simpul /Pages (langsung maupun indirect object), atau None."""
    jenis, nilai = doc.xref_get_key(pages_xref, "Count")
    if jenis == "int":
        return int(nilai)
    if jenis == "xref":
        m = REF_PDF.match(nilai)
        if m:
            raw = doc.xref_object(int(m.group(1))).strip()
            if raw.isdigit():
                return int(raw)
    return None


def _hitung_daun_halaman(doc: Any, xref: int, dilihat: set[int], dalam: int = 0) -> tuple[int, bool]:
    """(jumlah halaman daun /Type=/Page, ada_siklus) pada pohon /Pages PDF lewat xref PyMuPDF."""
    if dalam > MAKS_POHON_PDF or xref in dilihat:
        return 0, True
    dilihat.add(xref)
    if doc.xref_get_key(xref, "Type") == ("name", "/Page"):
        return 1, False
    jenis, nilai = doc.xref_get_key(xref, "Kids")
    if jenis == "xref":
        m = REF_PDF.match(nilai)
        nilai = doc.xref_object(int(m.group(1))) if m else ""
    elif jenis != "array":
        return 0, False
    total = 0
    for anak in (int(x) for x in REF_PDF.findall(nilai)):
        n, siklus = _hitung_daun_halaman(doc, anak, dilihat, dalam + 1)
        total += n
        if siklus:
            return total, True
    return total, False


@functools.lru_cache(maxsize=64)
def _masalah_struktur_cache(berkas: str, mtime_ns: int, ukuran: int) -> tuple[str, ...]:
    import pymupdf

    masalah = []
    with open(berkas, "rb") as fh:
        fh.seek(-min(AKHIR_EOF, fh.seek(0, os.SEEK_END)), os.SEEK_END)
        ekor = fh.read()
    pos = ekor.rfind(b"%%EOF")
    if pos < 0:
        masalah.append("tidak ada penanda akhir %%EOF")
    elif ekor[pos + 5:].strip(b" \t\r\n\x00"):
        masalah.append("ada data susulan sesudah %%EOF terakhir")

    peringatan = []
    pymupdf.TOOLS.mupdf_warnings(reset=True)
    doc = None
    try:
        doc = pymupdf.open(berkas)
        w_text = pymupdf.TOOLS.mupdf_warnings(reset=True) or ""
        peringatan = list(dict.fromkeys(b.strip() for b in w_text.splitlines() if b.strip()))
        if doc.is_repaired and not peringatan:
            peringatan.append("dokumen PDF diperbaiki saat dibaca")
        if not doc.needs_pass:
            try:
                n_reader = len(doc)
            except RuntimeError:
                n_reader = None
            cat = doc.pdf_catalog()
            pk_jenis, pk_val = doc.xref_get_key(cat, "Pages") if cat else ("null", "null")
            m_pages = REF_PDF.match(pk_val) if pk_jenis == "xref" else None
            if m_pages:
                px = int(m_pages.group(1))
                n_count = _baca_count_pdf(doc, px)
                n_kids, siklus = _hitung_daun_halaman(doc, px, set())
                if siklus:
                    masalah.append("pohon halaman /Pages melingkar")
                elif n_reader is None or n_kids != n_reader or (n_count is not None and (n_count != n_reader or n_count != n_kids)):
                    masalah.append(f"jumlah halaman tidak konsisten (/Count={n_count}, /Kids={n_kids}, terbaca={n_reader})")
    except galat_pdf() as e:
        if not peringatan:
            masalah.append(f"gagal membaca struktur PDF ({type(e).__name__}: {e})")
    finally:
        if doc is not None:
            doc.close()

    if peringatan:
        ringkas = "; ".join(peringatan[:2])
        if len(peringatan) > 2:
            ringkas += f" (+{len(peringatan) - 2} peringatan lain)"
        masalah.append(f"peringatan perbaikan PDF: {ringkas}")
    return tuple(masalah)


def masalah_struktur(berkas: str | os.PathLike[str]) -> tuple[str, ...]:
    """Tuple pesan cacat struktur PDF (tanpa %%EOF/data susulan, peringatan xref PyMuPDF, atau selisih hitungan
    halaman /Count vs /Kids vs jumlah terbaca); kosong bila struktur PDF bersih."""
    p = Path(berkas)
    st = p.stat()
    return _masalah_struktur_cache(str(p), st.st_mtime_ns, st.st_size)


def _terbalik_visual(baris: str) -> bool:
    """True bila bukti kuat menunjukkan baris PDF Arab ini tersimpan dalam urutan huruf visual kiri-ke-kanan.
    Konservatif: butuh minimal satu sinyal pasti (awal ة/ى/ئ atau kata fungsi terbalik), sehingga baris normal
    berakhiran «لا» («مثلا قليلا طويلا جميلا») tidak pernah dibalik."""
    polos = HARAKAT.sub("", baris)
    kata = [k for k in KATA_ARAB.findall(polos) if len(k) >= 2]
    if not kata:
        return False
    skor_balik = skor_normal = 0
    ada_kuat = False
    for k in kata:
        if k[0] in "ةىئ" or k.endswith("لإا"):  # huruf awal/ekor yang tidak pernah di posisi itu pada kata Arab baku
            skor_balik += 3
            ada_kuat = True
        if k in BALIK_KHAS:
            skor_balik += 2
            ada_kuat = True
        if len(k) >= 5 and k.endswith("لا"):
            skor_balik += 1
        if k.startswith("ال") and len(k) >= 4:
            skor_normal += 2
        if k[-1] in "ةى":
            skor_normal += 2
        if k in NORMAL_KHAS:
            skor_normal += 2
    return ada_kuat and skor_balik >= 3 and skor_balik > skor_normal * 2


def _balik_baris_visual(baris: str) -> str:
    """Balik baris visual-reversed ke urutan baca Arab sambil menjaga kurung, angka, dan segmen Latin tetap utuh."""
    gugus = []
    for huruf in baris:
        if gugus and unicodedata.category(huruf).startswith("M"):
            gugus[-1] += huruf
        else:
            gugus.append(huruf)
    dibalik = "".join(reversed(gugus)).translate(CERMIN)
    # Setelah dibalik utuh, segmen LTR (angka, Latin, URL) ikut terbalik: balik kembali segmen LTR itu saja.
    return LTR_SEGMEN.sub(lambda m: m.group(0)[::-1], dibalik)


def _normal_tanpa_spasi_harakat(teks: str) -> str:
    return unicodedata.normalize("NFKC", (teks or "").translate(PEMBENTUK_HARAKAT))


def pulihkan_arab(teks: str) -> str:
    """Pulihkan ekstraksi PDF Arab yang rusak: buang penanda BiDi tersembunyi, balik baris visual-reversed
    sebelum NFKC (agar ligatur lam-alif ﻻ/ﻷ/ﻹ/ﻵ tidak terbalik menjadi «ال»), normalkan bentuk sajian via NFKC
    tanpa menyisipkan spasi harakat, dan betulkan ligatur Word PDF yang pasti terbalik («هللا» -> «الله»)."""
    teks = ARAH.sub("", teks or "")
    baris_out = []
    for b in teks.splitlines():
        nfkc = _normal_tanpa_spasi_harakat(b)
        b = _normal_tanpa_spasi_harakat(_balik_baris_visual(b)) if _terbalik_visual(nfkc) else nfkc
        for dari, ke in LIGATUR_WORD:
            if dari in b:
                b = b.replace(dari, ke)
        baris_out.append(b)
    return "\n".join(baris_out)


@functools.lru_cache(maxsize=8192)
def _sidik_kata(kata: str) -> str:
    p = padat(kata)
    return "".join(sorted(p)) if p else ""


def _sidik(teks: str) -> tuple[str, ...]:
    """Tiap kata jadi hurufnya yang diurutkan (tahan terhadap huruf sambungan yang tertukar)."""
    return tuple(s for k in teks.split() if (s := _sidik_kata(k)))


def _sidik_pasangan(teks: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(sidik normal, sidik urutan kata per baris dibalik) dalam satu lintasan kata."""
    normal, balik = [], []
    for baris in teks.splitlines():
        kata = [s for k in baris.split() if (s := _sidik_kata(k))]
        if kata:
            normal.extend(kata)
            balik.extend(reversed(kata))
    return tuple(normal), tuple(balik)


def _ada(halaman: tuple[str, ...], kutipan: Sequence[str]) -> bool:
    n = len(kutipan)
    if not n or n > len(halaman):
        return False
    pertama = kutipan[0]
    batas = len(halaman) - n + 1
    i = 0
    while i < batas:
        try:
            i = halaman.index(pertama, i, batas)
        except ValueError:
            return False
        if n == 1 or halaman[i:i + n] == kutipan:
            return True
        i += 1
    return False


def _olah_teks(raw: str) -> tuple[tuple[tuple[str, ...], ...], int]:
    """(tuple sidik halaman (dipulihkan + urutan kata dibalik), jumlah huruf Arab) untuk teks satu halaman PDF."""
    raw = raw or ""
    t = pulihkan_arab(raw)
    nfkc = _normal_tanpa_spasi_harakat(raw)
    # Pemulihan satu baris tidak membuang pencocokan lama untuk baris lain di halaman yang sama.
    ekstraksi = (t,) if t == nfkc else (t, nfkc)
    varian = tuple(dict.fromkeys(s for teks in ekstraksi for s in _sidik_pasangan(teks)))
    return varian, len(ARAB.findall(t))


def _render_halaman_png(hal: Any, sisi_maks: int, sudut: float = 0.0) -> bytes:
    import pymupdf
    sisi = max(float(hal.rect.width), float(hal.rect.height), 1.0)
    skala = min(200.0 / 72.0, sisi_maks / sisi)
    mat = pymupdf.Matrix(skala, skala)
    if sudut:
        mat = mat.prerotate(sudut)
    return hal.get_pixmap(matrix=mat, colorspace=pymupdf.csGRAY).tobytes("png")


def _sudut_miring(hal: Any) -> float:
    """Deteksi kemiringan halaman scan (1..12 derajat) dengan varians proyeksi baris horizontal memakai PyMuPDF."""
    import pymupdf
    sisi = max(float(hal.rect.width), float(hal.rect.height), 1.0)
    skala = min(1.0, 360.0 / sisi)

    def skor(sudut: float) -> int:
        mat = pymupdf.Matrix(skala, skala)
        if sudut:
            mat = mat.prerotate(sudut)
        pix = hal.get_pixmap(matrix=mat, colorspace=pymupdf.csGRAY)
        w = pix.width
        b = bytes(pix.samples).translate(_TINTA)
        return sum(sum(b[i:i + w]) ** 2 for i in range(0, len(b), w * 2))

    s0 = skor(0.0)
    if not s0:
        return 0.0
    kasar = max(range(-12, 13, 2), key=skor)
    sudut = max((kasar + d * 0.5 for d in range(-3, 4)), key=skor)
    return sudut if abs(sudut) >= 1.0 and skor(sudut) > s0 * 1.08 else 0.0


def _waraqa_png(prog: str, png: bytes) -> tuple[str, float, int]:
    import json, statistics, subprocess, tempfile
    with tempfile.TemporaryDirectory(prefix="bahts-wq-") as td:
        berkas = Path(td) / "h.png"
        berkas.write_bytes(png)
        r = subprocess.run(
            [prog, "--model", WARAQA_MODEL, "--threads", "4", "--json", str(berkas)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=WARAQA_BATAS,
        )
    if r.returncode != 0 or not r.stdout.strip():
        return "", 0.0, 0
    data = json.loads(r.stdout)
    if isinstance(data, list):
        data = data[0] if data else {}
    baris = data.get("lines") or []
    teks = "\n".join(b["text"] for b in baris if b.get("text"))
    yak = statistics.median(float(b.get("confidence", 1.0)) for b in baris) if baris else 1.0
    return teks, yak, len(baris)


def _ocr_halaman(hal: Any) -> str:
    """OCR satu halaman gambar PDF Arab lewat CLI `waraqa` bila terpasang, dengan cache disk dan koreksi miring/180°."""
    if os.environ.get("BAHTS_TANPA_OCR") == "1" or not hal.get_images():
        return ""
    import shutil, subprocess, tempfile
    prog = shutil.which("waraqa")
    if not prog:
        return ""
    png = _render_halaman_png(hal, WARAQA_SISI)
    sid = hashlib.sha256(png).hexdigest()
    dir_cache = Path(os.environ.get("BAHTS_CACHE_OCR") or (Path(tempfile.gettempdir()) / "bahts-ocr-waraqa"))
    berkas_cache = dir_cache / f"{sid}.txt"
    if berkas_cache.is_file():
        return berkas_cache.read_text(encoding="utf-8", errors="replace")
    try:
        sudut = _sudut_miring(hal)
        png_uji = _render_halaman_png(hal, WARAQA_SISI, sudut) if sudut else png
        teks, yak, n = _waraqa_png(prog, png_uji)
        if n > 0 and yak < WARAQA_BALIK_MIN:
            teks2, yak2, _ = _waraqa_png(prog, _render_halaman_png(hal, WARAQA_SISI, sudut + 180.0))
            if yak2 > yak + 0.05:
                teks = teks2
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return ""
    if teks.strip():
        tmp = berkas_cache.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            dir_cache.mkdir(parents=True, exist_ok=True)
            tmp.write_text(teks, encoding="utf-8")
            os.replace(tmp, berkas_cache)
        except OSError:
            pass  # cache disk gagal ditulis: teks OCR tetap dipakai untuk panggilan ini
        finally:
            tmp.unlink(missing_ok=True)
    return teks


class _DokPDF:
    """Isi PDF yang diolah malas per halaman dan di-cache di memori memakai satu mesin PyMuPDF."""

    def __init__(self, berkas: str, mtime_ns: int, ukuran: int) -> None:
        self._berkas = berkas
        self._mupdf = _buka_pymupdf(berkas, mtime_ns, ukuran)
        self._n = len(self._mupdf)
        self._cache = {}
        self._ocr_dicoba: set[int] = set()

    def __len__(self) -> int:
        return self._n

    def __getitem__(self, idx: int) -> tuple[tuple[tuple[str, ...], ...], int]:
        if idx < 0:
            idx += self._n
        if not 0 <= idx < self._n:
            raise IndexError(idx)
        hasil = self._cache.get(idx)
        if hasil is None:
            hasil = _olah_teks(self._mupdf[idx].get_text("text"))
            self._cache[idx] = hasil
        return hasil

    def dengan_ocr(self, idx: int) -> tuple[tuple[tuple[str, ...], ...], int]:
        """Seperti `__getitem__`, tetapi mencoba OCR `waraqa` bila halaman berupa scan (hanya untuk halaman yang dirujuk)."""
        hasil = self[idx]
        if hasil[1] < MIN_ARAB and idx not in self._ocr_dicoba:
            self._ocr_dicoba.add(idx)
            if ocr := _ocr_halaman(self._mupdf[idx]):
                hasil = _olah_teks(ocr)
                self._cache[idx] = hasil
        return hasil

    def __iter__(self) -> Iterator[tuple[tuple[tuple[str, ...], ...], int]]:
        for i in range(self._n):
            yield self[i]


@functools.lru_cache(maxsize=None)
def _baca(berkas: str, mtime_ns: int, ukuran: int) -> _DokPDF:
    """`_DokPDF` malas per halaman; kunci cache (berkas, mtime_ns, ukuran): PDF yang diganti dibaca ulang."""
    return _DokPDF(berkas, mtime_ns, ukuran)


def halaman(berkas: str | os.PathLike[str]) -> _DokPDF:
    """Isi PDF yang diolah malas per halaman; berkas = Path. Galat PDF (rusak, bersandi) diteruskan ke pemanggil."""
    p = Path(berkas)
    st = p.stat()
    return _baca(str(p), st.st_mtime_ns, st.st_size)


def _cocok_halaman(varian: Sequence[tuple[str, ...]], cari_: Sequence[tuple[str, ...]]) -> bool:
    return all(any(_ada(x, k) for x in varian) for k in cari_)


def ada_di_rentang(isi: _DokPDF, bagian: Sequence[str], a: int, z: int) -> bool:
    """True bila ada halaman di rentang a..z (mulai 1, inklusif) yang memuat semua `bagian` kutipan."""
    cari_ = [_sidik(b) for b in bagian]
    lo, hi = max(1, a), min(z, len(isi))
    ambil = isi.dengan_ocr if hi - lo + 1 <= MAKS_OCR_RENTANG else isi.__getitem__
    return any(_cocok_halaman(ambil(n - 1)[0], cari_) for n in range(lo, hi + 1))


def cari(isi: _DokPDF, bagian: Sequence[str]) -> list[int]:
    """Nomor halaman berkas (mulai 1) yang memuat semua `bagian` kutipan; isi = hasil `halaman`."""
    cari_ = [_sidik(b) for b in bagian]
    return [n for n, (v, _) in enumerate(isi, 1) if _cocok_halaman(v, cari_)]


def tanpa_teks(isi: _DokPDF, n: int) -> bool:
    """Halaman berkas n berupa gambar (scan): teksnya tidak terbaca mesin (memakai hasil cache OCR bila sudah dibaca)."""
    return isi[n - 1][1] < MIN_ARAB


@functools.lru_cache(maxsize=16)
def _buka_pymupdf(berkas: str, mtime_ns: int, ukuran: int) -> Any:
    """Buka PDF dari memori agar cache tidak menahan handle berkas di Windows. Bila /Count /Pages tidak konsisten,
    perbaiki di memori agar halaman tetap terbaca sementara `masalah_struktur` melaporkan cacatnya."""
    import pymupdf
    doc = pymupdf.open(stream=Path(berkas).read_bytes(), filetype="pdf")
    if doc.needs_pass:
        doc.close()
        raise ValueError("PDF bersandi")
    try:
        len(doc)
    except RuntimeError:
        cat = doc.pdf_catalog()
        pk_jenis, pk_val = doc.xref_get_key(cat, "Pages") if cat else ("null", "null")
        m_pages = REF_PDF.match(pk_val) if pk_jenis == "xref" else None
        if not m_pages:
            doc.close()
            raise
        px = int(m_pages.group(1))
        n_kids, siklus = _hitung_daun_halaman(doc, px, set())
        if siklus or n_kids <= 0:
            doc.close()
            raise
        doc.xref_set_key(px, "Count", str(n_kids))
        len(doc)
    return doc


@functools.lru_cache(maxsize=256)
def _teks_halaman(berkas: str, mtime_ns: int, ukuran: int, n: int, boleh_ocr: bool = True) -> str:
    """Teks bersih satu halaman PDF (mulai 1), termasuk cadangan urutan baca dan OCR `waraqa` bila scan."""
    hal = _buka_pymupdf(berkas, mtime_ns, ukuran)[n - 1]
    teks = pulihkan_arab(hal.get_text("text") or "")
    if HARAKAT_LEPAS.search(teks):
        teks = _coba_tata_letak(teks)
    if boleh_ocr and len(re.sub(r"\s+", "", teks)) < MIN_TEKS:
        if ocr := _ocr_halaman(hal):
            teks = pulihkan_arab(ocr)
    return teks


def _teks_rentang(berkas: str | os.PathLike[str], a: int, z: int) -> tuple[int, list[tuple[int, str]]]:
    """(jumlah halaman total, [(nomor, teks bersih)]) halaman a..z (mulai 1)."""
    jalur = Path(berkas)
    st = jalur.stat()
    kunci = (str(jalur), st.st_mtime_ns, st.st_size)
    total = len(_buka_pymupdf(*kunci))
    if z > total:
        raise IndexError(f"PDF hanya {total} halaman")
    boleh_ocr = z - a + 1 <= MAKS_OCR_RENTANG
    return total, [(n, _teks_halaman(*kunci, n, boleh_ocr)) for n in range(a, z + 1)]


def _coba_tata_letak(teks: str) -> str:
    """Pulihkan baris yang rusak karena BiDi per-titik-kode MuPDF (harakat lepas di depan huruf, angka/kurung
    ikut terbalik): balik balik baris itu per titik kode ke urutan stream asli lalu pulihkan lewat `pulihkan_arab`."""
    keluar = []
    for b in teks.splitlines():
        if HARAKAT_LEPAS.search(b):
            pulih = pulihkan_arab(b[::-1])
            keluar.append(pulih if not HARAKAT_LEPAS.search(pulih) else b)
        else:
            keluar.append(b)
    tata_letak = "\n".join(keluar)
    def angka_dan_aksara_lain(teks_: str) -> Counter[str]:
        return Counter(c for c in teks_ if c.isalnum() and (c.isdecimal() or not ARAB.fullmatch(c)))

    if (not HARAKAT_LEPAS.search(tata_letak) and len(padat(tata_letak)) >= len(padat(teks))
            and angka_dan_aksara_lain(teks) <= angka_dan_aksara_lain(tata_letak)):
        return tata_letak
    return teks


def cuplikan(
    berkas: str | os.PathLike[str], hal: str, kutipan: str | None = None, sekitar: int = 300
) -> tuple[StatusCuplikan, str]:
    """Untuk `bukti`: (status, cuplikan teks) halaman PDF `hal` («3» atau «3-4»).
    status = `StatusCuplikan.SCAN` bila lapisan teks kosong, `StatusCuplikan.TERBACA` bila kutipan ditemukan
    (cuplikan di sekitarnya), atau `StatusCuplikan.TANPA_KUTIPAN` (awal halaman: kutipan tidak diberikan atau tidak
    ditemukan di teks PDF). Dipakai pemeriksa untuk menilai kutipan dan parafrase dari PDF penelitian
    (<<luar|berkas.pdf|hal>>); tidak dipakai putusan `cek`."""
    m = RENTANG_ANGKA.fullmatch(str(hal).strip())
    if not m:
        raise ValueError(f"halaman PDF «{hal}» tidak sah")
    a, z = int(m[1]), int(m[2] or m[1])
    if not 1 <= a <= z:
        raise ValueError(f"rentang halaman PDF «{hal}» tidak sah")
    _, daftar = _teks_rentang(berkas, a, z)
    gabung = " ".join(f"⦗{n}⦘ {' '.join(t.split())}" for n, t in daftar if t.strip()).strip()
    bersih = re.sub(r"⦗\d+⦘|\s+", "", gabung)
    if len(bersih) < MIN_TEKS:
        return StatusCuplikan.SCAN, ""
    if kutipan:
        import cocok
        q = padat(kutipan)
        if len(q) >= 6:
            p_gabung = padat(gabung)
            # coba awalan kutipan terpanjang (per kata) agar cuplikan tetap mendarat di sekitar kutipan meski ada salah OCR/PDF
            kata_ = kutipan.split()
            for k in range(len(kata_), 0, -1):
                qk = padat(" ".join(kata_[:k]))
                if len(qk) < 6:
                    break
                if qk in p_gabung:
                    i = cocok.letak_asli(gabung, qk)
                    mulai, akhir = max(0, i - sekitar), i + len(kutipan) + sekitar
                    return StatusCuplikan.TERBACA, f"{'…' * (mulai > 0)}{gabung[mulai:akhir]}{'…' * (akhir < len(gabung))}"
        # fallback untuk kutipan Latin (padat hanya menyimpan huruf Arab)
        pot = re.sub(r"\s+", " ", kutipan).strip()
        if pot:
            j = gabung.lower().find(pot[:40].lower())
            if j >= 0:
                mulai, akhir = max(0, j - sekitar), j + len(pot) + sekitar
                return StatusCuplikan.TERBACA, f"{'…' * (mulai > 0)}{gabung[mulai:akhir]}{'…' * (akhir < len(gabung))}"
    potong = gabung[:2 * sekitar]
    return StatusCuplikan.TANPA_KUTIPAN, potong + ("…" if len(gabung) > 2 * sekitar else "")
