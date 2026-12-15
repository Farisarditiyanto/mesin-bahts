# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bukti <<luar|berkas.pdf|hal>>: kutipan dari PDF penelitian (jurnal, risalah) yang disimpan di folder bahts
dicari di teks PDF itu, bukan di Shamela. Dipanggil `cek` (cek_kutipan.cek_pdf). Hasilnya hanya PENUNJUK HALAMAN, tidak pernah
bukti: teks PDF tidak bisa dipercaya seperti teks Shamela.

- Teks PDF buatan Word (kebanyakan jurnal Arab) mengambil huruf sambungan dengan urutan terbalik: «المقدمة» jadi
  «املقدمة», «الله» jadi «هللا». Karena itu kata dicocokkan menurut hurufnya, urutan huruf di dalam kata diabaikan;
  akibatnya kata yang memang berbeda (العلم/العمل) tidak bisa dibedakan.
- Sebagian PDF menyimpan kata satu baris dari kiri ke kanan: tiap halaman dicoba juga dengan urutan kata per baris
  dibalik; akibatnya kutipan yang urutan katanya dibalik bisa ikut cocok.
- Angka tidak dicocokkan (`padat` membuangnya). Halaman hasil scan (gambar tanpa teks) tidak bisa dibaca mesin.
"""
from __future__ import annotations

import functools, os, re, unicodedata
from collections import Counter
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from dasar import ARAH
from norma import HARAKAT, PEMBENTUK_HARAKAT, padat

ARAB = re.compile(r"[؀-ۿ]")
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
AKHIR_EOF = 4096  # bita terakhir berkas PDF yang diperiksa untuk penanda %%EOF dan data susulan
MAKS_POHON_PDF = 64  # batas kedalaman pohon /Pages untuk mencegah rekursi tak berujung pada PDF cacat
_REF_PDF = re.compile(r"(\d+)\s+\d+\s+R")


def _baca_count_pdf(doc: Any, pages_xref: int) -> int | None:
    """Nilai integer /Count pada simpul /Pages (langsung maupun indirect object), atau None."""
    jenis, nilai = doc.xref_get_key(pages_xref, "Count")
    if jenis == "int":
        return int(nilai)
    if jenis == "xref":
        m = _REF_PDF.match(nilai)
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
        m = _REF_PDF.match(nilai)
        nilai = doc.xref_object(int(m.group(1))) if m else ""
    elif jenis != "array":
        return 0, False
    total = 0
    for anak in (int(x) for x in _REF_PDF.findall(nilai)):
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
            m_pages = _REF_PDF.match(pk_val) if pk_jenis == "xref" else None
            if m_pages:
                px = int(m_pages.group(1))
                n_count = _baca_count_pdf(doc, px)
                n_kids, siklus = _hitung_daun_halaman(doc, px, set())
                if siklus:
                    masalah.append("pohon halaman /Pages melingkar")
                elif n_reader is None or n_kids != n_reader or (n_count is not None and (n_count != n_reader or n_count != n_kids)):
                    masalah.append(f"jumlah halaman tidak konsisten (/Count={n_count}, /Kids={n_kids}, terbaca={n_reader})")
    except Exception as e:  # noqa: BLE001 — galat baca struktur PyMuPDF dilaporkan sebagai peringatan preflight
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


class _DokPDF:
    """Isi PDF yang diolah malas per halaman dan di-cache di memori memakai satu mesin PyMuPDF."""

    def __init__(self, berkas: str, mtime_ns: int, ukuran: int) -> None:
        self._berkas = berkas
        self._mupdf = _buka_pymupdf(berkas, mtime_ns, ukuran)
        self._n = len(self._mupdf)
        self._cache = {}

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
    return any(_cocok_halaman(isi[n - 1][0], cari_) for n in range(lo, hi + 1))


def cari(isi: _DokPDF, bagian: Sequence[str]) -> list[int]:
    """Nomor halaman berkas (mulai 1) yang memuat semua `bagian` kutipan; isi = hasil `halaman`."""
    cari_ = [_sidik(b) for b in bagian]
    return [n for n, (v, _) in enumerate(isi, 1) if _cocok_halaman(v, cari_)]


def tanpa_teks(isi: _DokPDF, n: int) -> bool:
    """Halaman berkas n berupa gambar (scan): teksnya tidak bisa dicocokkan mesin."""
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
        m_pages = _REF_PDF.match(pk_val) if pk_jenis == "xref" else None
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
def _teks_halaman(berkas: str, mtime_ns: int, ukuran: int, n: int) -> str:
    """Teks bersih satu halaman PDF (mulai 1), termasuk cadangan urutan baca bila ada harakat lepas."""
    hal = _buka_pymupdf(berkas, mtime_ns, ukuran)[n - 1]
    teks = pulihkan_arab(hal.get_text("text") or "")
    if HARAKAT_LEPAS.search(teks):
        teks = _coba_tata_letak(hal, teks)
    return teks


def _teks_rentang(berkas: str | os.PathLike[str], a: int, z: int) -> tuple[int, list[tuple[int, str]]]:
    """(jumlah halaman total, [(nomor, teks bersih)]) halaman a..z (mulai 1)."""
    jalur = Path(berkas)
    st = jalur.stat()
    kunci = (str(jalur), st.st_mtime_ns, st.st_size)
    total = len(_buka_pymupdf(*kunci))
    if z > total:
        raise IndexError(f"PDF hanya {total} halaman")
    return total, [(n, _teks_halaman(*kunci, n)) for n in range(a, z + 1)]


def _coba_tata_letak(halaman: Any, teks: str) -> str:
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


def cuplikan(berkas: str | os.PathLike[str], hal: str, kutipan: str | None = None, sekitar: int = 300) -> tuple[str, str]:
    """Untuk `bukti`: (status, cuplikan teks) halaman PDF `hal` («3» atau «3-4»).
    status = 'scan' bila lapisan teks kosong, 'terbaca' bila kutipan ditemukan (cuplikan di sekitarnya), atau
    'tanpa kutipan' (awal halaman: kutipan tidak diberikan atau tidak ditemukan di teks PDF). Dipakai pemeriksa untuk menilai kutipan dan parafrase
    dari PDF penelitian (<<luar|berkas.pdf|hal>>); tidak dipakai putusan `cek`."""
    m = re.fullmatch(r"(\d+)(?:-(\d+))?", str(hal).strip())
    if not m:
        raise ValueError(f"halaman PDF «{hal}» tidak sah")
    a, z = int(m[1]), int(m[2] or m[1])
    if not 1 <= a <= z:
        raise ValueError(f"rentang halaman PDF «{hal}» tidak sah")
    _, daftar = _teks_rentang(berkas, a, z)
    gabung = " ".join(f"⦗{n}⦘ {' '.join(t.split())}" for n, t in daftar if t.strip()).strip()
    bersih = re.sub(r"⦗\d+⦘|\s+", "", gabung)
    if len(bersih) < MIN_TEKS:
        return "scan", ""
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
                    return "terbaca", f"{'…' * (mulai > 0)}{gabung[mulai:akhir]}{'…' * (akhir < len(gabung))}"
        # fallback untuk kutipan Latin (padat hanya menyimpan huruf Arab)
        pot = re.sub(r"\s+", " ", kutipan).strip()
        if pot:
            j = gabung.lower().find(pot[:40].lower())
            if j >= 0:
                mulai, akhir = max(0, j - sekitar), j + len(pot) + sekitar
                return "terbaca", f"{'…' * (mulai > 0)}{gabung[mulai:akhir]}{'…' * (akhir < len(gabung))}"
    potong = gabung[:2 * sekitar]
    return "tanpa kutipan", potong + ("…" if len(gabung) > 2 * sekitar else "")
