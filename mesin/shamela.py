# SPDX-License-Identifier: AGPL-3.0-or-later
"""Perpustakaan Shamela lokal: unduh kitab per-judul dari dataset Hugging Face
AuthenticIlm/Shamela4_Full_DB ke folder kitab/, lalu baca halaman dan bukti secara offline
(tanpa kredit, tanpa internet). Dipanggil lewat bahts.py.
"""
from __future__ import annotations

import bisect, dataclasses, functools, gzip, hashlib, itertools, json, operator, os, re, sqlite3, sys, threading, zlib
from collections.abc import Callable, Generator, Iterable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

import gelar, norma, parquet_mini
from berkas import baca_biner, diingat, sementara, tulis_biner as tulis_cache_biner
from dasar import GalatShamela, angka, perintah
from norma import HARAKAT, PENANDA, TAGS, per_halaman, ruas_halaman, norm, padat

MESIN = Path(__file__).parent
ROOT = MESIN.parent / "kitab"
WAFAT_MAKS = 2000  # katalog menulis 99999 untuk pengarang hidup/kolektif/tak diketahui


def tahun_wafat_sah(w: Any) -> int | None:
    """Tahun wafat hijriah yang sah (1..1999) dari metadata katalog Shamela, atau None."""
    return w if isinstance(w, int) and 0 < w < WAFAT_MAKS else None


REPO = "AuthenticIlm/Shamela4_Full_DB"
API = f"https://huggingface.co/api/datasets/{REPO}/tree/main"
RAW = f"https://huggingface.co/datasets/{REPO}/resolve/main"


class _DaftarHF:
    """Cache daftar folder dataset Hugging Face yang aman dipanggil paralel dari `ambil`."""

    def __init__(self) -> None:
        self._cache = {}
        self._kunci = threading.Lock()
        self._kunci_jalur = {}

    def cache_clear(self) -> None:
        with self._kunci:
            self._cache.clear()
            self._kunci_jalur.clear()

    def __call__(self, path: str = "") -> list[dict[str, Any]]:
        with self._kunci:
            if path in self._cache:
                return self._cache[path]
            kunci_p = self._kunci_jalur.setdefault(path, threading.Lock())
        with kunci_p:
            with self._kunci:
                if path in self._cache:
                    return self._cache[path]
            import urllib.parse
            import jaringan
            url = API + ("/" + urllib.parse.quote(path) if path else "")
            out = []
            while url:
                with jaringan.buka(url) as r:
                    try:
                        bagian = json.load(r)
                    except ValueError as e:
                        raise ConnectionError("jawaban daftar Hugging Face bukan data yang dikenal mesin") from e
                    if not isinstance(bagian, list):
                        raise ConnectionError("jawaban daftar Hugging Face bukan data yang dikenal mesin")
                    out += bagian
                    link = r.headers.get("Link")
                url = link.split(";")[0].strip("<> ") if link and 'rel="next"' in link else None
            with self._kunci:
                self._cache[path] = out
            return out


_ls = _DaftarHF()


_CACHE_KITAB = []


def cache_kitab(maxsize: int | None = None) -> Callable[[Callable[..., Any]], Any]:
    """`functools.lru_cache(maxsize)` untuk yang dibaca atau diturunkan dari satu kitab; `lepas` mengosongkannya."""
    def daftarkan(f: Callable[..., Any]) -> Any:
        f = functools.lru_cache(maxsize=maxsize)(f)
        _CACHE_KITAB.append(f)
        return f
    return daftarkan


KATALOG = "_meta/book_metadata.parquet"
KATALOG_VERSI = 1
KATALOG_KOLOM = {"shamela_id": int, "book_id": int, "category_id": int, "title_ar": str, "main_author_id": int,
                 "main_author_name_ar": str, "main_author_death_hijri": int, "category_name_ar": str,
                 "has_multi_part": bool, "group_id": int}
_KATALOG_WAJIB = frozenset(("shamela_id", "book_id", "category_id"))
_KATALOG_BAGIAN = ("baris", "judul_padat", "judul_pokok", "pengarang", "asal")


_META_USANG = (
    "waqfeya.tsv", "root_dictionary.parquet", "narrators.parquet",
    "tafsir_xrefs.parquet", "tafsir_xrefs.bin", "hadith_xrefs.parquet",
)


def siapkan() -> None:
    """Unduh katalog kitab (judul, pengarang, letak tiap kitab di dataset) kalau belum ada."""
    f = ROOT / KATALOG
    if not f.exists():
        import jaringan
        f.parent.mkdir(parents=True, exist_ok=True)
        print("katalog kitab: mengunduh …", flush=True)
        jaringan.unduh(f"{RAW}/{KATALOG}", f, jaringan.tulis_biner)
    print(f"katalog kitab: {len(isi_katalog())} judul")
    _bersihkan_padat_lama()
    for nama in _META_USANG:
        p = ROOT / "_meta" / nama
        if p.is_file():
            try:
                p.unlink()
            except OSError:
                pass


def _bersihkan_padat_lama() -> None:
    """Hapus berkas cache padat-<versi-lama>.bin di folder kitab agar tidak menumpuk saat versi norma berubah."""
    aktif = f"padat-{norma.VERSI}.bin"
    if not ROOT.is_dir():
        return
    for p in ROOT.glob("*/padat-*.bin"):
        if p.name != aktif and not p.name.endswith(".part"):
            try:
                p.unlink()
            except OSError:
                pass


def _baca_katalog_parquet(f: Path) -> list[dict[str, Any]]:
    try:
        # Katalog hanya perlu kolom ini; kartu lengkap dibaca dari kitab lokal.
        return parquet_mini.baca_baris(f, list(KATALOG_KOLOM))
    except ImportError:
        raise GalatShamela("Pustaka Python belum terpasang; cara memasangnya disebut oleh: " + perintah("periksa")) from None


def _hitung_judul_padat(daftar: Sequence[dict[str, Any]]) -> tuple[dict[str, list[int]], tuple[str, ...], tuple[tuple[int, list[int]], ...]]:
    out = {}
    for r in daftar:
        out.setdefault(padat(r["title_ar"] or ""), []).append(int(r["shamela_id"]))
    urut = sorted(((j, idx, ss) for idx, (j, ss) in enumerate(out.items())), key=lambda t: t[0])
    return out, tuple(t[0] for t in urut), tuple((t[1], t[2]) for t in urut)


def _hitung_judul_pokok(daftar: Sequence[dict[str, Any]]) -> dict[str, set[int]]:
    out, pcache = {}, {}
    for r in daftar:
        sid = int(r["shamela_id"])
        for b in judul_pokok(r["title_ar"]):
            p = pcache.get(b)
            if p is None:
                p = pcache[b] = padat(b)
            out.setdefault(p, set()).add(sid)
    return out


def _hitung_pengarang_kata(daftar: Sequence[dict[str, Any]]) -> tuple[dict[str, set[str]], tuple[str, ...], tuple[set[str], ...]]:
    out, norm_cache = {}, {}
    for r in daftar:
        nama = r["main_author_name_ar"] or ""
        if not nama:
            continue
        aid = str(r["main_author_id"])
        kunci_nama = norm_cache.get(nama)
        if kunci_nama is None:
            bagian = [norm(nama)]
            if "،" in nama:
                bagian += [norm(b) for b in nama.split("،")]
            kunci_nama = norm_cache[nama] = tuple(dict.fromkeys(x for x in bagian if x))
        for nb in kunci_nama:
            out.setdefault(nb, set()).add(aid)
    kunci = tuple(sorted(out))
    return out, kunci, tuple(out[k] for k in kunci)


def _hitung_asal(daftar: Sequence[dict[str, Any]]) -> dict[int, tuple[str, Any]]:
    return {int(r["shamela_id"]): (str(r["main_author_id"]), r["group_id"]) for r in daftar}


def _baca_katalog_bin(f_cache: Path, sumber: str) -> dict[str, bytes] | None:
    hasil = baca_biner(f_cache, len(_KATALOG_BAGIAN), versi=KATALOG_VERSI, norma_versi=norma.VERSI, sumber=sumber)
    if hasil is None:
        return None
    _, mentah, pos, panjang = hasil
    potong: dict[str, bytes] = {}
    for nama, n in zip(_KATALOG_BAGIAN, panjang):
        potong[nama] = mentah[pos:pos + n]
        pos += n
    return potong


def _tulis_katalog_bin(f_cache: Path, sumber: str, daftar: Sequence[dict[str, Any]], jp: Any, jpp: Any, pk: Any, asal_: Any) -> None:
    """Simpan cache katalog terverifikasi (satu baris kepala JSON + potongan JSON tiap tabel) secara atomik."""
    enc = lambda obj: json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf8")
    isi = (
        enc([[r[c] for c in KATALOG_KOLOM] for r in daftar]),
        enc([list(jp[1]), [i for i, _ in jp[2]], [ss for _, ss in jp[2]]]),
        enc([[k, sorted(v)] for k, v in jpp.items()]),
        enc([list(pk[1]), [sorted(v) for v in pk[2]]]),
        enc([[sid, aid, gid] for sid, (aid, gid) in asal_.items()]),
    )
    kepala = {"versi": KATALOG_VERSI, "norma_versi": norma.VERSI, "sumber": sumber}
    try:
        tulis_cache_biner(f_cache, kepala, isi)
        for lama in f_cache.parent.glob("katalog-*.bin"):
            if lama != f_cache:
                try:
                    lama.unlink(missing_ok=True)
                except OSError:
                    pass
    except OSError:
        pass


def _bangun_katalog(f_cache: Path, sumber: str, daftar: Sequence[dict[str, Any]]) -> dict[str, Any]:
    jp = _hitung_judul_padat(daftar)
    jpp = _hitung_judul_pokok(daftar)
    pk = _hitung_pengarang_kata(daftar)
    asal_ = _hitung_asal(daftar)
    _tulis_katalog_bin(f_cache, sumber, daftar, jp, jpp, pk, asal_)
    return {"baris": daftar, "judul_padat": jp, "judul_pokok": jpp, "pengarang": pk, "asal": asal_}


@dataclasses.dataclass(frozen=True)
class _KatalogBin:
    sumber_parquet: Path
    berkas_cache: Path
    sidik_sumber: str
    potong: Mapping[str, bytes]


@dataclasses.dataclass(frozen=True)
class _KatalogSiap:
    bagian: Mapping[str, Any]


type _SumberKatalog = _KatalogBin | _KatalogSiap


@functools.cache
def _katalog_sumber(root: Path) -> _SumberKatalog:
    f_src = root / KATALOG
    if not f_src.exists():
        raise GalatShamela("Katalog kitab belum ada: " + perintah("siapkan"))
    sumber = norma.sidik(f_src)
    f_cache = root / "_meta" / f"katalog-{norma.VERSI}.bin"
    potong = _baca_katalog_bin(f_cache, sumber)
    if potong is not None:
        return _KatalogBin(f_src, f_cache, sumber, potong)
    daftar = _baca_katalog_parquet(f_src)
    return _KatalogSiap(_bangun_katalog(f_cache, sumber, daftar))


@functools.cache
def _ambil_katalog(root: Path, bagian: str, urai: Callable[[Any], Any]) -> Any:
    s = _katalog_sumber(root)
    if isinstance(s, _KatalogSiap):
        return s.bagian[bagian]
    try:
        return urai(json.loads(s.potong[bagian]))
    except (ValueError, KeyError, TypeError):
        daftar = _baca_katalog_parquet(s.sumber_parquet)
        _katalog_sumber.cache_clear()
        return _bangun_katalog(s.berkas_cache, s.sidik_sumber, daftar)[bagian]


def _urai_baris(raw: Any) -> list[dict[str, Any]]:
    if type(raw) is not list or not all(
        type(r) is list and len(r) == len(KATALOG_KOLOM)
        and all(type(v) is jenis or (v is None and k not in _KATALOG_WAJIB)
                for (k, jenis), v in zip(KATALOG_KOLOM.items(), r))
        for r in raw
    ):
        raise ValueError("baris katalog rusak")
    return [dict(zip(KATALOG_KOLOM, r)) for r in raw]


def _daftar_jenis(raw: Any, jenis: type) -> bool:
    return type(raw) is list and all(type(x) is jenis for x in raw)


def _kunci_urut(raw: Any) -> bool:
    return _daftar_jenis(raw, str) and all(a < b for a, b in itertools.pairwise(raw))


def _urai_judul_padat(raw: Any) -> tuple[dict[str, list[int]], tuple[str, ...], tuple[tuple[int, list[int]], ...]]:
    if not (type(raw) is list and len(raw) == 3 and _kunci_urut(raw[0])
            and _daftar_jenis(raw[1], int) and set(raw[1]) == set(range(len(raw[0])))
            and len(raw[0]) == len(raw[1]) and type(raw[2]) is list and len(raw[0]) == len(raw[2])
            and all(ss and _daftar_jenis(ss, int) for ss in raw[2])):
        raise ValueError("judul_padat katalog rusak")
    kunci: tuple[str, ...] = tuple(raw[0])
    nilai: list[list[int]] = raw[2]
    urut: list[int] = raw[1]
    return dict(zip(kunci, nilai)), kunci, tuple(zip(urut, nilai))


def _urai_judul_pokok(raw: Any) -> dict[str, set[int]]:
    if type(raw) is not list or not all(
        type(x) is list and len(x) == 2 and type(x[0]) is str and x[1] and _daftar_jenis(x[1], int) for x in raw
    ):
        raise ValueError("judul_pokok katalog rusak")
    hasil = {k: set(v) for k, v in raw}
    if len(hasil) != len(raw):
        raise ValueError("judul_pokok katalog ganda")
    return hasil


def _urai_pengarang(raw: Any) -> tuple[dict[str, set[str]], tuple[str, ...], tuple[set[str], ...]]:
    if not (type(raw) is list and len(raw) == 2 and _kunci_urut(raw[0]) and type(raw[1]) is list
            and len(raw[0]) == len(raw[1]) and all(ids and _daftar_jenis(ids, str) for ids in raw[1])):
        raise ValueError("pengarang katalog rusak")
    kunci = tuple(raw[0])
    nilai = tuple(set(v) for v in raw[1])
    return dict(zip(kunci, nilai)), kunci, nilai


def _urai_asal(raw: Any) -> dict[int, tuple[str, Any]]:
    if type(raw) is not list or not all(
        type(x) is list and len(x) == 3 and type(x[0]) is int and type(x[1]) is str
        and (x[2] is None or type(x[2]) is int) for x in raw
    ):
        raise ValueError("asal katalog rusak")
    hasil = {sid: (aid, gid) for sid, aid, gid in raw}
    if len(hasil) != len(raw):
        raise ValueError("asal katalog ganda")
    return hasil


def isi_katalog() -> list[dict[str, Any]]:
    return _ambil_katalog(ROOT, "baris", _urai_baris)


def _judul_padat() -> tuple[dict[str, list[int]], tuple[str, ...], tuple[tuple[int, list[int]], ...]]:
    """({judul `padat`: [nomor kitab]}, kunci terurut, [(urutan_katalog, [nomor kitab])]) dari katalog lokal;
    kosong kalau katalog atau zstandard belum ada (cek tetap jalan)."""
    try:
        return _ambil_katalog(ROOT, "judul_padat", _urai_judul_padat)
    except GalatShamela:
        return {}, (), ()


@functools.cache
def _nomor_judul_padat(q: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
    semua, kunci, nilai = _judul_padat()
    persis = semua.get(q, ())
    if not kunci:
        return tuple(persis), ()
    i, n = bisect.bisect_left(kunci, q), len(kunci)
    if i < n and kunci[i] == q:
        i += 1
    cocok_ = []
    while i < n and kunci[i].startswith(q):
        cocok_.append(nilai[i])
        i += 1
    if len(cocok_) > 1:
        cocok_.sort()
    return tuple(persis), tuple(s for _, ss in cocok_ for s in ss)


def nomor_judul(judul: str) -> tuple[list[int], list[int]]:
    """(persis, mirip): nomor kitab Shamela yang judulnya persis `judul`, dan yang judulnya diawali `judul`
    (judul pendek, mis. «مدارج السالكين»), ejaan disamakan. ([], []) kalau katalog belum ada."""
    q = padat(judul)
    if len(q) < 6:
        return [], []
    persis, mirip = _nomor_judul_padat(q)
    return list(persis), list(mirip)


# «المغني لابن قدامة»; nisbah pengarang yang ditempel «الأعلام للزركلي» (لل + nisbah berakhir ي), bukan «المدخل للفقه»
PENGARANG_SESUDAH = re.compile(r"^(?:للشيخ|للإمام|للعلامة|للحافظ|للقاضي|لابن|لأبي|لأبى|لل[ء-ي]{2,}ي)$")
_PISAH_STRIP = re.compile(r"\s+-\s+")
_PISAH_SAMA = re.compile(r"\s+=\s+")


def kata_judul(judul: str) -> list[str]:
    """Kata judul sebelum pengarang tempelan («المغني لابن قدامة» -> [«المغني»])."""
    kata = judul.split()
    for i in range(1, len(kata)):
        w = kata[i]
        if w[0] == "ل" and PENGARANG_SESUDAH.match(w):
            return kata[:i]
    return kata


def judul_pokok(judul: str) -> list[str]:
    """Judul katalog tanpa keterangan edisi sesudah « - » («صحيح مسلم - ت عبد الباقي»), dipecah di « = » (judul lain:
    «تفسير السعدي = تيسير الكريم الرحمن»), juga tanpa pengarang yang ditempel («المغني لابن قدامة» → «المغني»)."""
    if not judul:
        return []
    utama = (_PISAH_STRIP.split(judul, 1)[0] if "-" in judul else judul).strip()
    bagian = _PISAH_SAMA.split(utama) if "=" in utama else (utama,)
    out = []
    for b in bagian:
        if not b:
            continue
        out.append(b)
        kj = " ".join(kata_judul(b))
        if kj and kj != b:
            out.append(kj)
    return list(dict.fromkeys(out)) if len(out) > 1 else out


def _judul_pokok_padat() -> dict[str, set[int]]:
    """{judul_pokok `padat`: {nomor kitab}}: «صحيح مسلم» = semua edisinya."""
    try:
        return _ambil_katalog(ROOT, "judul_pokok", _urai_judul_pokok)
    except GalatShamela:
        return {}


@functools.cache
def _nomor_pengarang_norm(awal: str) -> frozenset[str]:
    out, kunci, nilai = _pengarang_kata()
    if not awal or " " not in awal:
        return frozenset(out.get(awal, ())) if awal.startswith("ال") and len(awal) >= 5 else frozenset()
    hasil = set(out.get(awal, ()))
    awalan = awal + " "
    i, n = bisect.bisect_left(kunci, awalan), len(kunci)
    while i < n and kunci[i].startswith(awalan):
        hasil.update(nilai[i])
        i += 1
    return frozenset(hasil)


def nomor_pengarang(nama: str) -> set[str]:
    """main_author_id pengarang katalog yang namanya `nama`, atau diawali `nama` utuh sekata («ابن حجر» = ابن حجر
    العسقلاني dan ابن حجر الهيتمي). Nama satu kata hanya nisbah ber-«ال» yang persis sama («النووي»): «مسلم», «مالك»,
    «أحمد» juga kata biasa, dan satu kata tidak boleh jadi awalan nama orang lain."""
    return set(_nomor_pengarang_norm(norm(nama)))


def _pengarang_kata() -> tuple[dict[str, set[str]], tuple[str, ...], tuple[set[str], ...]]:
    """({nama pengarang `norm`: {main_author_id}}, kunci terurut, [{main_author_id}]) dari katalog lokal."""
    try:
        return _ambil_katalog(ROOT, "pengarang", _urai_pengarang)
    except GalatShamela:
        return {}, (), ()


def _asal() -> dict[int, tuple[str, Any]]:
    """{nomor kitab: (main_author_id, group_id)} dari katalog; group_id menyatukan edisi dan ringkasan satu kitab."""
    try:
        return _ambil_katalog(ROOT, "asal", _urai_asal)
    except GalatShamela:
        return {}


def asal(sid: int | str) -> tuple[str | None, Any]:
    """(main_author_id, group_id) kitab sid menurut katalog; (None, None) kalau tidak ada."""
    return _asal().get(int(sid), (None, None))


@functools.cache
def _nomor_judul_pokok_padat(q: str) -> tuple[int, ...]:
    return tuple(sorted(_judul_pokok_padat().get(q, ())))


def nomor_judul_pokok(judul: str) -> list[int]:
    """Nomor kitab yang salah satu judul_pokok-nya persis `judul` («صحيح البخاري», «تيسير الكريم الرحمن»)."""
    q = padat(judul)
    return list(_nomor_judul_pokok_padat(q)) if len(q) >= 6 else []


def letak(juz: Any, h: Any) -> str:
    """Juz dan halaman untuk dicetak: «ج2 ص15», «ج- ص15-16», «ج«المقدمة» ص3». h = halaman, atau (awal, akhir)."""
    a, z = h if isinstance(h, tuple) else (h, h)
    j = f"ج{juz}" if juz == "-" or str(juz).isdigit() else f"ج«{juz}»"  # juz bernama tidak menempel ke «ج»
    if a is None:
        return f"{j} ص? (rekaman ini tanpa nomor halaman)"
    if z is not None and z < a:  # penanda halaman yang menurun di satu rekaman: bukti hanya menerima kecil-besar
        a, z = z, a
    return f"{j} ص{a}" + (f"-{z}" if z not in (None, a) else "")


def punya() -> list[int]:
    """shamela_id semua kitab yang sudah diunduh."""
    out = []
    try:
        with os.scandir(ROOT) as it:
            for e in it:
                if e.name.isdecimal() and os.path.isfile(os.path.join(e.path, "pages.jsonl.gz")):
                    out.append(int(e.name))
    except (FileNotFoundError, NotADirectoryError):
        return []
    out.sort()
    return out


def _nomor_kitab(sid: int | str) -> int:
    """Nomor kitab sid sebagai angka; sid yang bukan angka ditolak dengan pesan, bukan disuruh `ambil`."""
    if not str(sid).isdecimal():
        raise GalatShamela(f"«{sid}» bukan nomor kitab. Nomornya dari `kitab` atau connector `shamela`/`qaf`.")
    return int(sid)


def folder(sid: int | str) -> Path:
    """Folder kitab sid (`nomor_kitab`)."""
    return ROOT / str(_nomor_kitab(sid))


def _belum(sid: int | str) -> GalatShamela:
    """Pesan kitab yang tidak ada di kitab/: nomor yang tidak ada di katalog tidak disuruh `ambil` (`ambil` akan menolaknya)."""
    try:
        dikenal = any(r["shamela_id"] == int(sid) for r in isi_katalog())
    except GalatShamela:  # katalog/zstandard belum ada: tidak bisa dipastikan
        dikenal = True
    if not dikenal:
        return GalatShamela(f"Kitab {sid} TIDAK ADA di katalog Shamela. Nomornya dari `kitab` atau connector `shamela`/`qaf`.")
    return GalatShamela(f"Kitab {sid} belum diunduh: " + perintah(f"ambil {sid}"))


@cache_kitab()  # `cek` membacanya untuk tiap bukti
def info(sid: int | str) -> dict[str, Any]:
    f = folder(sid) / "book_metadata.json"
    try:
        return json.loads(f.read_bytes())
    except FileNotFoundError:
        raise _belum(sid) from None


def daftar() -> None:
    semua = punya()
    if not semua:
        print("Belum ada kitab yang diunduh. Cari nomornya lewat connector `shamela`/`qaf`, "
              "lalu: " + perintah("ambil <nomor>"))
        return
    try:
        katalog = {r["shamela_id"]: (r["title_ar"], r["main_author_name_ar"]) for r in isi_katalog()}
    except GalatShamela:
        katalog = {}
    root_str = str(ROOT)
    baris = []
    for sid in semua:
        pas = katalog.get(sid)
        if pas is not None:
            baris.append(f"{sid}\t{pas[0]}\t{pas[1]}")
            continue
        try:
            with open(os.path.join(root_str, str(sid), "book_metadata.json"), "rb") as f:
                m = json.loads(f.read())
        except FileNotFoundError:
            m = info(sid)
        baris.append(f"{sid}\t{m['title_ar']}\t{m['main_author_name_ar']}")
    sys.stdout.write("\n".join(baris) + "\n")


def wajib_ada(sid: int | str) -> None:
    """Pastikan kitab `sid` sudah diunduh utuh (`pages.jsonl.gz`); tidak ada -> hentikan dengan pesan yang jelas."""
    if not (folder(sid) / "pages.jsonl.gz").exists():
        raise _belum(sid)


def kartu(sid: int | str) -> None:
    """Data cetak kitab (pengarang, muhaqqiq, penerbit, cetakan) untuk rujukan pertama dan daftar pustaka, lalu satu
    baris bentuk bukti <<…>> kitab itu (contoh_bukti). Gelar di nama muhaqqiq/penyusun dibuang (gelar.buang_gelar):
    data ini disalin apa adanya ke catatan kaki dan المصادر."""
    wajib_ada(sid)
    print("\n".join(gelar.buang_gelar(b) for b in info(sid)["betaka_text"].replace("\r", "\n").rstrip("\n").split("\n")))
    print(_contoh_bukti(sid))


def ambil(*sid: int | str) -> list[str]:
    """Unduh kitab (sekali saja). Semua nomor dicoba (paralel bila lebih dari satu); unduhan yang putus diulang sampai
    COBA kali. Kembalikan nomor yang gagal (kosong = semua ada); bahts.py yang memberi kode keluar."""
    import jaringan
    if len(sid) > 1:
        try:  # hangatkan katalog di utas utama sebelum unduhan paralel agar cache katalog bebas balapan
            isi_katalog()
        except GalatShamela:
            pass
    return jaringan.unduh_kitab(sid, ambil_satu)


def ambil_satu(sid: int | str) -> None:
    import urllib.parse
    import jaringan
    if not str(sid).isdecimal():
        raise LookupError("bukan nomor kitab (nomornya dari connector `shamela`/`qaf`)")
    sid = int(sid)
    dst = ROOT / str(sid)
    if (dst / "pages.jsonl.gz").exists():
        print(sid, "sudah ada"); return
    r = next((r for r in isi_katalog() if r["shamela_id"] == sid), None)
    if r is None:
        raise LookupError("TIDAK ADA di katalog Shamela (nomornya dari connector `shamela`/`qaf`)")
    top = [x["path"] for x in _ls() if x["path"].startswith(f"{int(r['category_id']):02d}__")]
    asal = [x["path"] for x in _ls(top[0]) if x["path"].split("/")[-1].split("__")[0] == str(r['book_id'])] if top else []
    if not asal:
        raise LookupError("folder kitabnya tidak ketemu di dataset Shamela (mungkin belum tersedia di sana)")
    dst.mkdir(parents=True, exist_ok=True)
    print(f"{sid}: mengunduh {r['title_ar']} …", flush=True)  # kitab besar: unduh + indeks makan belasan detik
    # isi kitab disimpan terkompres (.gz) supaya hemat disk: teks Arab menyusut ±5x
    # pages.jsonl terakhir: dialah tanda "sudah ada", jadi kitab yang unduhannya putus diunduh ulang
    for f in ("book_metadata.json", "toc.jsonl", "pages.jsonl"):
        url = f"{RAW}/{urllib.parse.quote(asal[0])}/{f}"
        if f.endswith(".jsonl"):
            jaringan.unduh(url, dst / (f + ".gz"), lambda q: gzip.open(q, "wb", compresslevel=6))  # 9: 4x lebih lambat, hemat 6% saja
        else:
            jaringan.unduh(url, dst / f, jaringan.tulis_biner)
    mb = (dst / "pages.jsonl.gz").stat().st_size / 1e6
    print(f"{sid}: menyiapkan indeks pencarian ({mb:.1f} MB) …", flush=True)
    padat_kitab(sid)  # sekarang, bukan saat `cari` pertama: kitab besar makan belasan detik
    print(f"{sid} OK  {r['title_ar']}  ({mb:.1f} MB)")


def padat_kitab(sid: int | str, *, sumber: str | None = None) -> norma.Padat:
    """`norma.Padat` kitab sid: teks `padat` seluruh kitab, dibaca dari berkasnya (atau dibuat sekali)."""
    sumber = _sidik(sid) if sumber is None else sumber
    return norma.cache(folder(sid), sumber)


@cache_kitab()
def _sidik(sid: int | str) -> str:
    """Sidik pages.jsonl.gz kitab sid, sekali per perintah: indeks dan teks `padat` sama-sama mencocokkan diri dengannya.
    Diingat per `berkas.cap` (`berkas.diingat`): berkas yang tidak berubah tidak dibaca ulang."""
    return diingat(folder(sid) / "pages.jsonl.gz", norma.sidik, tulis=True)


INDEKS = "indeks.sqlite"  # cache SQLite per kitab (indeks + blok halaman 32-an terkompresi + toc)
INDEKS_VERSI = 4  # naikkan kalau skema/cara hitung indeks.sqlite berubah
BLOK_HALAMAN = 32  # jumlah rekaman per blok zlib di tabel `blok` (ukuran ≈ pages.jsonl.gz, akses acak ±1 ms)
_BLOK_MAKS = 128
_BLOK_CACHE: dict[tuple[int | str, int], list[bytes]] = {}  # (sid, blok_id) -> daftar baris JSON mentah, urut terakhir dipakai
class _KeadaanSqlite(threading.local):
    def __init__(self) -> None:
        self.dalam: int = 0
        self.pool: dict[Path, sqlite3.Connection] | None = None


_SQLITE_LOKAL = _KeadaanSqlite()


def _tutup_sqlite(jalur: Path | None = None) -> None:
    pool = _SQLITE_LOKAL.pool
    if not pool:
        return
    if jalur is None:
        semua = list(pool.values())
        pool.clear()
    else:
        con = pool.pop(jalur, None)
        semua = [con] if con is not None else []
    for con in semua:
        try:
            con.close()
        except sqlite3.Error:
            pass


@contextmanager
def sesi_baca() -> Generator[None]:
    """Aktifkan pakai-ulang koneksi baca `indeks.sqlite` sepanjang satu operasi (`olah.periksa`), lalu tutup semua."""
    if _SQLITE_LOKAL.dalam == 0:
        _SQLITE_LOKAL.pool = {}
    _SQLITE_LOKAL.dalam += 1
    try:
        yield
    finally:
        _SQLITE_LOKAL.dalam -= 1
        if _SQLITE_LOKAL.dalam == 0:
            _tutup_sqlite()
            _SQLITE_LOKAL.pool = None


@contextmanager
def _pakai_sqlite_baca(f: Path) -> Generator[sqlite3.Connection]:
    pool = _SQLITE_LOKAL.pool
    if pool is not None:
        con = pool.get(f)
        if con is None:
            con = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True)
            con.execute("PRAGMA query_only=ON")
            pool[f] = con
        yield con
        return
    with closing(sqlite3.connect(f)) as con:
        yield con


def _isi(sid: int | str) -> bytes:
    """Isi pages.jsonl.gz yang sudah dibuka (satu rekaman per baris), utuh: hanya untuk membangun indeks.sqlite."""
    with gzip.open(folder(sid) / "pages.jsonl.gz") as g:
        return g.read()


def _sidik_toc(sid: int | str) -> str:
    """Sidik toc.jsonl.gz kitab sid, atau kosong bila kitab tidak punya toc."""
    f_toc = folder(sid) / "toc.jsonl.gz"
    if not f_toc.exists():
        return ""
    return diingat(f_toc, norma.sidik, tulis=True)


def _baca_toc_mentah(sid: int | str) -> list[dict[str, Any]]:
    """Daftar entri toc dari toc.jsonl.gz (kosong kalau tidak ada)."""
    try:
        mentah = gzip.decompress((folder(sid) / "toc.jsonl.gz").read_bytes()).strip()
    except OSError:
        return []
    if not mentah:
        return []
    try:
        return json.loads(b"[" + mentah.replace(b"\n", b",") + b"]")
    except json.JSONDecodeError:
        return [json.loads(x) for x in mentah.splitlines() if x.strip()]


def _simpan_blok_cache(sid: int | str, blok_id: int, baris: list[bytes]) -> None:
    _BLOK_CACHE[sid, blok_id] = baris
    if len(_BLOK_CACHE) > _BLOK_MAKS:
        del _BLOK_CACHE[next(iter(_BLOK_CACHE))]


def _buang_blok_sid(sid: int | str) -> None:
    for k in [k for k in _BLOK_CACHE if k[0] == sid]:
        del _BLOK_CACHE[k]
    _tutup_sqlite(folder(sid) / INDEKS)


def muat_blok(sid: int | str, blok_ids: Iterable[int]) -> None:
    """Pastikan semua `blok_id` milik kitab `sid` ada di `_BLOK_CACHE`, dibaca sekaligus dari `indeks.sqlite`."""
    kurang = sorted({b for b in blok_ids if (sid, b) not in _BLOK_CACHE})
    if not kurang:
        return
    _indeks_awal(sid)
    f = folder(sid) / INDEKS
    for coba in range(2):
        try:
            with _pakai_sqlite_baca(f) as con:
                tanda = ",".join("?" * len(kurang))
                dapat = dict(con.execute(f"SELECT blok_id, data FROM blok WHERE blok_id IN ({tanda})", kurang).fetchall())
            if len(dapat) != len(kurang):
                raise ValueError("blok tidak lengkap di indeks.sqlite")
            for bid in kurang:
                _simpan_blok_cache(sid, bid, zlib.decompress(dapat[bid]).split(b"\n"))
            return
        except (sqlite3.Error, zlib.error, OSError, ValueError):
            _buang_blok_sid(sid)
            if coba == 0:
                _bangun_indeks(sid)
                continue
            # Cadangan read-only: baca langsung dari pages.jsonl.gz bila indeks.sqlite tidak bisa ditulis
            baris = [b.rstrip(b"\r\n") for b in _isi(sid).splitlines() if b.strip()]
            for bid in kurang:
                awal = bid * BLOK_HALAMAN
                _simpan_blok_cache(sid, bid, baris[awal:awal + BLOK_HALAMAN])
            return


def lepas() -> None:
    """Lepas semua yang dibaca dari kitab beserta bentuk turunannya (cache blok, indeks, dan tiap `cache_kitab`
    di modul mana pun): untuk perintah yang membaca kitab satu per satu."""
    _BLOK_CACHE.clear()
    _tutup_sqlite()
    for f in _CACHE_KITAB:
        f.cache_clear()


@cache_kitab(256)
def rekaman_ke(sid: int | str, i: int) -> dict[str, Any]:
    """Rekaman ke-i kitab sid (urutan berkas), tanpa cache `padat`: dihitung `ruas_halaman` hanya untuk rekaman yang disentuh."""
    bid = i // BLOK_HALAMAN
    muat_blok(sid, (bid,))
    baris = _BLOK_CACHE[sid, bid]
    try:
        return json.loads(baris[i % BLOK_HALAMAN])
    except (IndexError, ValueError):
        _buang_blok_sid(sid)
        _bangun_indeks(sid)
        muat_blok(sid, (bid,))
        return json.loads(_BLOK_CACHE[sid, bid][i % BLOK_HALAMAN])


@cache_kitab()
def indeks(sid: int | str) -> list[tuple[str | None, int | None, int]]:
    """[(juz, page_num, halaman cetak terakhir)] tiap rekaman, urut berkas: `cek` mengurai hanya
    rekaman halaman yang dirujuk, bukan seluruh kitab. Disimpan di kitab/<id>/indeks.sqlite;
    tidak bergantung pada norm(), jadi tidak dibuat ulang saat mesin berubah. Yang rusak atau tidak cocok dengan berkasnya
    dibuat ulang."""
    return _indeks_awal(sid)[0]


@cache_kitab()
def _indeks_awal(sid: int | str) -> tuple[list[tuple[str | None, int | None, int]], list[int | None]]:
    """(indeks, halaman cetak terkecil tiap rekaman atau None). Cocok tidaknya indeks.sqlite dilihat dari sidik berkas .gz
    (isi .gz sama = isi kitab sama), jadi indeks yang sah terbaca tanpa membuka seluruh kitab."""
    hasil = _baca_indeks(sid)
    if hasil is not None:
        return hasil
    return _bangun_indeks(sid)


def _sidik_indeks(sumber_gz: str, sumber_toc: str, jumlah: int, n_blok: int, baris_indeks: Sequence[tuple[Any, ...]]) -> str:
    h = hashlib.sha256(f"{INDEKS_VERSI}|{sumber_gz}|{sumber_toc}|{jumlah}|{n_blok}\n".encode("ascii"))
    h.update(json.dumps(baris_indeks, ensure_ascii=False, separators=(",", ":")).encode("utf8"))
    return h.hexdigest()


def _baca_indeks(sid: int | str, sumber: str | None = None) -> tuple[list[tuple[str | None, int | None, int]], list[int | None]] | None:
    """(indeks, awal) dari indeks.sqlite kitab sid kalau sah untuk berkas .gz dan toc sekarang; None = rusak/usang/tidak ada."""
    f = folder(sid) / INDEKS
    if not f.exists():
        return None
    sumber_gz = _sidik(sid) if sumber is None else sumber
    sumber_toc = _sidik_toc(sid)
    try:
        with _pakai_sqlite_baca(f) as con:
            meta = dict(con.execute("SELECT k, v FROM meta").fetchall())
            if (meta.get("versi") != str(INDEKS_VERSI)
                    or meta.get("sumber_gz") != sumber_gz
                    or meta.get("sumber_toc") != sumber_toc):
                _tutup_sqlite(f)
                return None
            jumlah = int(meta["jumlah"])
            n_blok_harus = (jumlah + BLOK_HALAMAN - 1) // BLOK_HALAMAN
            n_blok = con.execute("SELECT COUNT(*) FROM blok").fetchone()[0]
            if n_blok != n_blok_harus:
                _tutup_sqlite(f)
                return None
            baris = con.execute("SELECT juz, hal, akhir, awal FROM indeks ORDER BY idx").fetchall()
        if len(baris) != jumlah:
            _tutup_sqlite(f)
            return None
        for j, h, z, a in baris:
            if not ((j is None or type(j) is str) and (h is None or type(h) is int)
                    and type(z) is int and (a is None or type(a) is int)):
                _tutup_sqlite(f)
                return None
        if meta.get("sidik_isi") != _sidik_indeks(sumber_gz, sumber_toc, jumlah, n_blok, baris):
            _tutup_sqlite(f)
            return None
        return [(j, h, z) for j, h, z, _ in baris], [a for _, _, _, a in baris]
    except (sqlite3.Error, OSError, ValueError, KeyError, TypeError):
        _tutup_sqlite(f)
        return None


def _bangun_indeks(sid: int | str, sumber: str | None = None) -> tuple[list[tuple[str | None, int | None, int]], list[int | None]]:
    """Bangun indeks, blok halaman terkompresi, dan toc ke indeks.sqlite secara atomik; kembalikan (indeks, awal)."""
    sumber_gz = _sidik(sid) if sumber is None else sumber
    sumber_toc = _sidik_toc(sid)
    baris_mentah = [b.rstrip(b"\r\n") for b in _isi(sid).splitlines() if b.strip()]
    baris_indeks = []
    for b in baris_mentah:
        r = json.loads(b)
        nomor = [int(n) for n in PENANDA.findall(r.get("body") or "")]
        juz = r.get("part")
        if juz is not None and type(juz) is not str:
            juz = str(juz)
        hal = r.get("page_num")
        akhir = max([hal or 0] + nomor)
        awal = min([n for n in [hal] + nomor if n is not None], default=None)
        baris_indeks.append((juz, hal, akhir, awal))

    blok_rows = []
    for bid in range(0, len(baris_mentah), BLOK_HALAMAN):
        pot = baris_mentah[bid:bid + BLOK_HALAMAN]
        blok_rows.append((bid // BLOK_HALAMAN, zlib.compress(b"\n".join(pot), level=6)))

    toc_data = _baca_toc_mentah(sid)
    toc_blob = zlib.compress(json.dumps(toc_data, ensure_ascii=False, separators=(",", ":")).encode("utf8"), level=6)
    sidik_isi = _sidik_indeks(sumber_gz, sumber_toc, len(baris_indeks), len(blok_rows), baris_indeks)
    meta_rows = [
        ("versi", str(INDEKS_VERSI)),
        ("sumber_gz", sumber_gz),
        ("sumber_toc", sumber_toc),
        ("jumlah", str(len(baris_indeks))),
        ("sidik_isi", sidik_isi),
    ]
    _buang_blok_sid(sid)
    try:
        with sementara(folder(sid) / INDEKS) as part:
            with closing(sqlite3.connect(part)) as con:
                con.execute("PRAGMA journal_mode=OFF")
                con.execute("PRAGMA synchronous=OFF")
                con.execute("CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
                con.execute("CREATE TABLE indeks (idx INTEGER PRIMARY KEY, juz TEXT, hal INTEGER, akhir INTEGER NOT NULL, awal INTEGER)")
                con.execute("CREATE TABLE blok (blok_id INTEGER PRIMARY KEY, data BLOB NOT NULL)")
                con.execute("CREATE TABLE toc (id INTEGER PRIMARY KEY, data BLOB NOT NULL)")
                con.executemany("INSERT INTO meta VALUES (?, ?)", meta_rows)
                con.executemany("INSERT INTO indeks VALUES (?, ?, ?, ?, ?)",
                                ((i, j, h, z, a) for i, (j, h, z, a) in enumerate(baris_indeks)))
                con.executemany("INSERT INTO blok VALUES (?, ?)", blok_rows)
                con.execute("INSERT INTO toc VALUES (0, ?)", (toc_blob,))
                con.commit()
        lama = folder(sid) / "indeks.json"
        if lama.exists():
            lama.unlink(missing_ok=True)
    except (sqlite3.Error, OSError):
        pass
    _buang_blok_sid(sid)
    return [(j, h, z) for j, h, z, _ in baris_indeks], [a for _, _, _, a in baris_indeks]


def nama_juz(part: Any) -> Any:
    """Juz rekaman yang `part`-nya itu: kitab satu jilid (part None) = «-»."""
    return "-" if part is None else part


JUDUL = re.compile(r"""<span\b(?=[^>]*\bdata-type\s*=\s*(?:"title"|'title'))
    (?=[^>]*\bid\s*=\s*["']?toc-(?P<nomor>\d+)\b)[^>]*>""", re.X)  # tanda judul di matan; nomornya = shamela_title_id di toc


def _judul_calon(
    p: dict[str, Any], toc: Sequence[dict[str, Any]], c: tuple[int, ...], h: Any, bagian: str, page_ids: Sequence[int] | None = None
) -> list[dict[str, Any] | None]:
    """Judul toc yang menaungi letak c (dari `cocok.letak_pertama`) di rekaman p. Satu judul = pasti; lebih = ragu.
    Satu rekaman bisa memuat beberapa judul: letaknya dari tanda judul di matan, atau dari tulisan judulnya."""
    pid = p["page_id"]
    if page_ids is not None:
        lo = bisect.bisect_left(page_ids, pid)
        hi = bisect.bisect_right(page_ids, pid, lo)
    else:
        lo = bisect.bisect_left(toc, pid, key=operator.itemgetter("page_id"))
        hi = bisect.bisect_right(toc, pid, lo, key=operator.itemgetter("page_id"))
    sebelum = toc[lo - 1] if lo > 0 else None
    di_sini = toc[lo:hi]
    if not di_sini:
        return [sebelum]
    teks, batas = ruas_halaman(p, "body")
    body = p.get("body") or ""
    span = {int(m["nomor"]): m.start() for m in JUDUL.finditer(body)}
    letak_judul, mulai = [], 0  # letak judul yang tidak terbaca = None; letaknya tetap sesudah judul sebelumnya
    for t in di_sini:
        if t.get("shamela_title_id") in span:
            x = len(padat(body[:span[t["shamela_title_id"]]]))
        else:
            x = teks.find(padat(t["title_text"]), mulai) if padat(t["title_text"]) else -1
        letak_judul.append(x if x >= 0 else None); mulai = x + 1 if x >= 0 else mulai
    if bagian == "body":
        a, z = c[0], c[0] + 1
    else:  # حاشية: ruas matan halaman yang sama
        r = [(a, z) for a, z, h1, _ in batas if h[0] is not None and h[0] <= (h1 or 0) <= h[1]]
        a, z = (r[0][0], r[-1][1]) if r else (0, len(teks))
    naung, bawah, calon = sebelum, 0, []
    for t, x in zip(di_sini, letak_judul):
        if x is not None and x <= a:
            naung, bawah, calon = t, x, []  # judul sebelumnya tertutup judul ini
        elif x is None and bawah < z or x is not None and x < z:
            calon.append(t)  # mungkin mulai sebelum akhir ruas
        bawah = max(bawah, x or 0)
    return [naung] + calon


@cache_kitab()  # `bukti` dan `cek` membacanya untuk tiap catatan kaki
def daftar_isi(sid: int | str) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
    """(judul toc urut page_id lalu title_id, {title_id: judul}); dibaca dari indeks.sqlite bila ada."""
    toc = None
    if (folder(sid) / "pages.jsonl.gz").exists():
        _indeks_awal(sid)
        try:
            with _pakai_sqlite_baca(folder(sid) / INDEKS) as con:
                row = con.execute("SELECT data FROM toc WHERE id = 0").fetchone()
            if row is not None:
                toc = json.loads(zlib.decompress(row[0]))
        except (sqlite3.Error, zlib.error, OSError, ValueError):
            toc = None
    if toc is None:
        toc = _baca_toc_mentah(sid)
    return sorted(toc, key=operator.itemgetter("page_id", "title_id")), {t["title_id"]: t for t in toc}


@cache_kitab()
def _toc_page_ids(sid: int | str) -> list[int]:
    """Daftar `page_id` terurut milik `daftar_isi(sid)[0]` untuk pencarian biner `judul_calon`."""
    return [t["page_id"] for t in daftar_isi(sid)[0]]


def _rantai_telusur(byid: Mapping[int, dict[str, Any]], t: Mapping[str, Any] | None) -> list[str]:
    r = []
    while t and len(r) < 50:  # toc rusak yang induknya berputar tidak membuat macet
        r.append(" ".join(HARAKAT.sub("", t["title_text"]).split()))
        t = byid.get(t.get("parent_id"))
    return r


@cache_kitab()
def _rantai_id(sid: int | str, tid: int) -> tuple[str, ...]:
    byid = daftar_isi(sid)[1]
    return tuple(_rantai_telusur(byid, byid.get(tid)))


def rantai_judul(sid: int | str, t: Mapping[str, Any] | None) -> list[str]:
    """Judul t lalu induk-induknya (tanpa harakat, spasi dirapikan), dari yang terdalam."""
    if not t:
        return []
    byid = daftar_isi(sid)[1]
    tid = t.get("title_id")
    if tid is not None and byid.get(tid) is t:
        return list(_rantai_id(sid, tid))
    return _rantai_telusur(byid, t)


def rantai_calon(sid: int | str, p: dict[str, Any], c: tuple[int, ...], h: Any, bagian: str) -> list[str]:
    """Rantai judul (kitab > bab) tiap judul yang mungkin menaungi letak c (`padat`) di rekaman p: satu = pasti, lebih = ragu."""
    return [" < ".join(rantai_judul(sid, t)[:3]) or "(sebelum judul pertama)"
            for t in _judul_calon(p, daftar_isi(sid)[0], c, h, bagian, _toc_page_ids(sid))]


def judul_naung(sid: int | str, p: dict[str, Any], c: tuple[int, ...]) -> dict[str, Any] | None:
    """Judul toc yang menaungi letak c (dari `cocok.letak_pertama`, di matan) rekaman p, atau None (sebelum judul pertama, kitab
    tanpa toc, atau rekaman tanpa page_id)."""
    toc = daftar_isi(sid)[0]
    if not toc or p.get("page_id") is None:
        return None
    return _judul_calon(p | {"page_id": int(p["page_id"])}, toc, c, None, "body", _toc_page_ids(sid))[0]


def bagian_halaman(sid: int | str, p1: int, p2: int) -> set[Any]:
    """Juz (bagian) kitab yang punya rekaman di halaman cetak p1..p2: «-» kitab satu jilid, angka jilid, atau nama
    bagian (المقدمة، الكتاب). Dipakai `cek` untuk juz «-» di kitab yang bagiannya hanya bernama; `halaman` memakai aturan
    yang sama, dari isi halamannya."""
    ix, awal = _indeks_awal(sid)
    return {nama_juz(j) for (j, _, z), a in zip(ix, awal) if a is not None and a <= p2 and z >= p1}


# kalimat di kartu kitab Shamela yang berarti nomor halamannya bukan nomor cetakan (dipakai `cek` di cek_kutipan.py)
OTOMATIS = re.compile("مرقمة? آليا|بترقيم الشاملة")


def _rekaman_di(sid: int | str, nomor: Iterable[int]) -> Iterator[dict[str, Any]]:
    """Rekaman ke-n kitab sid untuk tiap n di `nomor` (urut berkas), dibaca dari blok terkompresi `indeks.sqlite`."""
    urut = sorted(nomor)
    if not urut:
        return
    muat_blok(sid, (i // BLOK_HALAMAN for i in urut))
    for i in urut:
        yield rekaman_ke(sid, i)


def baris(teks: str) -> str:
    """Teks kitab untuk dicetak: pemisah baris Shamela «\\r» jadi baris baru. «\\r» mentah di konsol menimpa baris atau
    hilang saat disalin, sehingga dua kata tersambung («نستعينالحمد»)."""
    return re.sub(r"\r\n?", "\n", teks)


def _rekaman_halaman(sid: int | str, juz: Any, hal: Any) -> list[tuple[dict[str, Any], list[str]]]:
    """[(rekaman, potongan body milik halaman itu)] untuk halaman cetak juz/hal kitab sid (juz/hal sudah angka kalau
    angka). Juz «-» di kitab yang bagiannya hanya bernama (المقدمة، الكتاب) = satu-satunya bagian yang punya halaman
    itu, seperti `cek`; ada di dua bagian = kosong (sebut bagiannya)."""
    ix, awal = _indeks_awal(sid)
    bernama = juz == "-" and not any(j is None or str(j).isdigit() for j, *_ in ix)
    calon = [i for i, (j, _, akhir) in enumerate(ix) if awal[i] is not None and awal[i] <= hal <= akhir
             and (bernama or angka(nama_juz(j)) == juz)] if isinstance(hal, int) else []
    kena = [(p, b) for p in _rekaman_di(sid, calon) if (b := [b for h, b in per_halaman(p) if h == hal])]
    if bernama and len({nama_juz(p.get("part")) for p, _ in kena}) > 1:
        return []
    return kena


def halaman(sid: int | str, juz: Any, hal: Any) -> bool:
    """Isi satu halaman cetak (juz "-" untuk kitab satu jilid), dengan حاشية milik halaman itu. «05» dan «٥» = 5."""
    juz, hal = angka(juz), angka(hal)
    wajib_ada(sid)
    kena = _rekaman_halaman(sid, juz, hal)
    for p, bagian in kena:
        print(baris(TAGS.sub("", "".join(bagian))))
        fn = per_halaman(p, "footnotes")
        if len(fn) > 1:  # حاشية bertanda halaman: cetak yang milik halaman ini saja
            isi, catat = "".join(b for h, b in fn if h == hal), ""
        else:
            a, z = p.get("page_num"), per_halaman(p)[-1][0]
            isi = fn[0][1]
            catat = f" (حاشية rekaman ص{a}-{z}; halaman tiap catatan tidak tercatat)" if z != a else ""
        if isi.strip():
            print("ـــــ" + catat + "\n" + baris(TAGS.sub("", isi)))
    if not kena:
        print(f"[{sid}] TIDAK ADA halaman {juz}/{hal}. Yang ada: {daftar_juz(sid)} (juz \"-\" = kitab satu jilid)")
    return bool(kena)


def rentang_juz(sid: int | str) -> dict[Any, list[int]]:
    """{juz: [halaman terkecil, terbesar]} menurut rekaman kitab (urut kemunculan; juz None = "-"), dari indeks;
    rekaman tanpa nomor halaman dilewati."""
    ix, awal = _indeks_awal(sid)
    rentang = {}
    for (j, _, z), a in zip(ix, awal):
        if a is not None:
            r = rentang.setdefault(nama_juz(j), [a, z])
            r[0], r[1] = min(r[0], a), max(r[1], z)
    return rentang


def daftar_juz(sid: int | str) -> str:
    """«juz 1 ص1-538، juz 2 ص539-856»: juz yang dipakai rekaman kitab sid beserta rentang halamannya."""
    return "، ".join(f"juz {j} ص{a}-{z}" for j, (a, z) in rentang_juz(sid).items())


def _contoh_bukti(sid: int | str) -> str:
    """Satu baris bukti siap pakai menurut juz yang dipakai rekaman kitab, bukan «عدد الأجزاء» data cetak: kitab dua
    jilid yang halamannya bersambung («متسلسلة الترقيم») tetap ditulis dengan juz-nya; "-" hanya untuk kitab tanpa juz."""
    rentang = rentang_juz(sid)
    if list(rentang) == ["-"]:
        a, z = rentang["-"]
        return f"bukti: <<{sid}|-|<hal>>> (kitab satu jilid: juz \"-\"; halaman {a}-{z})"
    if not rentang:  # tanpa nomor halaman cetak sama sekali
        return f"bukti: <<{sid}|<juz>|<hal>>> (rekaman kitab ini tanpa nomor halaman; lihat `halaman {sid} <juz> <hal>`)"
    # juz berangka dulu; kitab yang bagiannya hanya bernama (المقدمة + الكتاب): bagian terpanjang, bukan مقدمة المحقق
    j = next((j for j in rentang if str(j).isdigit()), None) or max(rentang, key=lambda j: rentang[j][1] - rentang[j][0])
    a = rentang[j][0]
    return f"bukti: <<{sid}|<juz>|<hal>>>, mis. <<{sid}|{j}|{a}>>; yang ada: {daftar_juz(sid)}"
