# SPDX-License-Identifier: AGPL-3.0-or-later
"""Perpustakaan Shamela lokal: unduh kitab per-judul dari dataset Hugging Face
AuthenticIlm/Shamela4_Full_DB ke folder kitab/, lalu baca halaman dan bukti secara offline
(tanpa kredit, tanpa internet). Dipanggil lewat bahts.py.
"""
import bisect, functools, gzip, hashlib, itertools, json, operator, os, re, sys, threading, zlib
from pathlib import Path

import gelar, norma
from berkas import baca_biner, diingat, sementara, tulis_biner as tulis_cache_biner
from dasar import angka, perintah
from norma import HARAKAT, PENANDA, TAGS, per_halaman, ruas_halaman, norm, padat

MESIN = Path(__file__).parent
ROOT = MESIN.parent / "kitab"
WAFAT_MAKS = 2000  # katalog menulis 99999 untuk pengarang hidup/kolektif/tak diketahui


def tahun_wafat_sah(w):
    """Tahun wafat hijriah yang sah (1..1999) dari metadata katalog Shamela, atau None."""
    return w if isinstance(w, int) and 0 < w < WAFAT_MAKS else None


REPO = "AuthenticIlm/Shamela4_Full_DB"
API = f"https://huggingface.co/api/datasets/{REPO}/tree/main"
RAW = f"https://huggingface.co/datasets/{REPO}/resolve/main"


class _DaftarHF:
    """Cache daftar folder dataset Hugging Face yang aman dipanggil paralel dari `ambil`."""

    def __init__(self):
        self._cache = {}
        self._kunci = threading.Lock()
        self._kunci_jalur = {}

    def cache_clear(self):
        with self._kunci:
            self._cache.clear()
            self._kunci_jalur.clear()

    def __call__(self, path=""):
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


def cache_kitab(maxsize=None):
    """`functools.lru_cache(maxsize)` untuk yang dibaca atau diturunkan dari satu kitab; `lepas` mengosongkannya."""
    def daftarkan(f):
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


def siapkan():
    """Unduh katalog kitab (judul, pengarang, letak tiap kitab di dataset) kalau belum ada."""
    f = ROOT / KATALOG
    if not f.exists():
        import jaringan
        f.parent.mkdir(parents=True, exist_ok=True)
        print("katalog kitab: mengunduh …", flush=True)
        jaringan.unduh(f"{RAW}/{KATALOG}", f, jaringan.tulis_biner)
    print(f"katalog kitab: {len(isi_katalog())} judul")
    _bersihkan_padat_lama()


def _bersihkan_padat_lama():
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


def _baca_katalog_parquet(f):
    try:
        import pyarrow.parquet as pq
    except ImportError:
        raise SystemExit("Pustaka Python belum terpasang; cara memasangnya disebut oleh: " + perintah("periksa"))
    # Katalog hanya perlu kolom ini; kartu lengkap dibaca dari kitab lokal.
    with pq.ParquetFile(f) as h:
        return h.read(columns=list(KATALOG_KOLOM)).to_pylist()


def _hitung_judul_padat(daftar):
    out = {}
    for r in daftar:
        out.setdefault(padat(r["title_ar"] or ""), []).append(int(r["shamela_id"]))
    urut = sorted(((j, idx, ss) for idx, (j, ss) in enumerate(out.items())), key=lambda t: t[0])
    return out, tuple(t[0] for t in urut), tuple((t[1], t[2]) for t in urut)


def _hitung_judul_pokok(daftar):
    out, pcache = {}, {}
    for r in daftar:
        sid = int(r["shamela_id"])
        for b in judul_pokok(r["title_ar"]):
            p = pcache.get(b)
            if p is None:
                p = pcache[b] = padat(b)
            out.setdefault(p, set()).add(sid)
    return out


def _hitung_pengarang_kata(daftar):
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


def _hitung_asal(daftar):
    return {int(r["shamela_id"]): (str(r["main_author_id"]), r["group_id"]) for r in daftar}


def _baca_katalog_bin(f_cache, sumber):
    hasil = baca_biner(f_cache, len(_KATALOG_BAGIAN), versi=KATALOG_VERSI, norma_versi=norma.VERSI, sumber=sumber)
    if hasil is None:
        return None
    _, mentah, pos, panjang = hasil
    potong = {}
    for nama, n in zip(_KATALOG_BAGIAN, panjang):
        potong[nama] = mentah[pos:pos + n]
        pos += n
    return potong


def _tulis_katalog_bin(f_cache, sumber, daftar, jp, jpp, pk, asal_):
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


def _bangun_katalog(f_cache, sumber, daftar):
    jp = _hitung_judul_padat(daftar)
    jpp = _hitung_judul_pokok(daftar)
    pk = _hitung_pengarang_kata(daftar)
    asal_ = _hitung_asal(daftar)
    _tulis_katalog_bin(f_cache, sumber, daftar, jp, jpp, pk, asal_)
    return {"baris": daftar, "judul_padat": jp, "judul_pokok": jpp, "pengarang": pk, "asal": asal_}


@functools.cache
def _katalog_sumber(root):
    f_src = root / KATALOG
    if not f_src.exists():
        raise SystemExit("Katalog kitab belum ada: " + perintah("siapkan"))
    sumber = norma.sidik(f_src)
    f_cache = root / "_meta" / f"katalog-{norma.VERSI}.bin"
    potong = _baca_katalog_bin(f_cache, sumber)
    if potong is not None:
        return "bin", f_src, f_cache, sumber, potong
    daftar = _baca_katalog_parquet(f_src)
    return "siap", _bangun_katalog(f_cache, sumber, daftar)


@functools.cache
def _ambil_katalog(root, bagian, urai):
    s = _katalog_sumber(root)
    if s[0] == "siap":
        return s[1][bagian]
    try:
        return urai(json.loads(s[4][bagian]))
    except (ValueError, KeyError, TypeError):
        daftar = _baca_katalog_parquet(s[1])
        _katalog_sumber.cache_clear()
        return _bangun_katalog(s[2], s[3], daftar)[bagian]


def _urai_baris(raw):
    if type(raw) is not list or not all(
        type(r) is list and len(r) == len(KATALOG_KOLOM)
        and all(type(v) is jenis or (v is None and k not in _KATALOG_WAJIB)
                for (k, jenis), v in zip(KATALOG_KOLOM.items(), r))
        for r in raw
    ):
        raise ValueError("baris katalog rusak")
    return [dict(zip(KATALOG_KOLOM, r)) for r in raw]


def _daftar_jenis(raw, jenis):
    return type(raw) is list and all(type(x) is jenis for x in raw)


def _kunci_urut(raw):
    return _daftar_jenis(raw, str) and all(a < b for a, b in itertools.pairwise(raw))


def _urai_judul_padat(raw):
    if not (type(raw) is list and len(raw) == 3 and _kunci_urut(raw[0])
            and _daftar_jenis(raw[1], int) and set(raw[1]) == set(range(len(raw[0])))
            and len(raw[0]) == len(raw[1]) and type(raw[2]) is list and len(raw[0]) == len(raw[2])
            and all(ss and _daftar_jenis(ss, int) for ss in raw[2])):
        raise ValueError("judul_padat katalog rusak")
    kunci = tuple(raw[0])
    return dict(zip(kunci, raw[2])), kunci, tuple(zip(raw[1], raw[2]))


def _urai_judul_pokok(raw):
    if type(raw) is not list or not all(
        type(x) is list and len(x) == 2 and type(x[0]) is str and x[1] and _daftar_jenis(x[1], int) for x in raw
    ):
        raise ValueError("judul_pokok katalog rusak")
    hasil = {k: set(v) for k, v in raw}
    if len(hasil) != len(raw):
        raise ValueError("judul_pokok katalog ganda")
    return hasil


def _urai_pengarang(raw):
    if not (type(raw) is list and len(raw) == 2 and _kunci_urut(raw[0]) and type(raw[1]) is list
            and len(raw[0]) == len(raw[1]) and all(ids and _daftar_jenis(ids, str) for ids in raw[1])):
        raise ValueError("pengarang katalog rusak")
    kunci = tuple(raw[0])
    nilai = tuple(set(v) for v in raw[1])
    return dict(zip(kunci, nilai)), kunci, nilai


def _urai_asal(raw):
    if type(raw) is not list or not all(
        type(x) is list and len(x) == 3 and type(x[0]) is int and type(x[1]) is str
        and (x[2] is None or type(x[2]) is int) for x in raw
    ):
        raise ValueError("asal katalog rusak")
    hasil = {sid: (aid, gid) for sid, aid, gid in raw}
    if len(hasil) != len(raw):
        raise ValueError("asal katalog ganda")
    return hasil


def isi_katalog():
    return _ambil_katalog(ROOT, "baris", _urai_baris)


def _judul_padat():
    """({judul `padat`: [nomor kitab]}, kunci terurut, [(urutan_katalog, [nomor kitab])]) dari katalog lokal;
    kosong kalau katalog atau pyarrow belum ada (cek tetap jalan)."""
    try:
        return _ambil_katalog(ROOT, "judul_padat", _urai_judul_padat)
    except SystemExit:
        return {}, (), ()


@functools.cache
def _nomor_judul_padat(q):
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


def nomor_judul(judul):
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


def kata_judul(judul):
    """Kata judul sebelum pengarang tempelan («المغني لابن قدامة» -> [«المغني»])."""
    kata = judul.split()
    for i in range(1, len(kata)):
        w = kata[i]
        if w[0] == "ل" and PENGARANG_SESUDAH.match(w):
            return kata[:i]
    return kata


def judul_pokok(judul):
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


def judul_pokok_padat():
    """{judul_pokok `padat`: {nomor kitab}}: «صحيح مسلم» = semua edisinya."""
    try:
        return _ambil_katalog(ROOT, "judul_pokok", _urai_judul_pokok)
    except SystemExit:
        return {}


@functools.cache
def _nomor_pengarang_norm(awal):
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


def nomor_pengarang(nama):
    """main_author_id pengarang katalog yang namanya `nama`, atau diawali `nama` utuh sekata («ابن حجر» = ابن حجر
    العسقلاني dan ابن حجر الهيتمي). Nama satu kata hanya nisbah ber-«ال» yang persis sama («النووي»): «مسلم», «مالك»,
    «أحمد» juga kata biasa, dan satu kata tidak boleh jadi awalan nama orang lain."""
    return set(_nomor_pengarang_norm(norm(nama)))


def _pengarang_kata():
    """({nama pengarang `norm`: {main_author_id}}, kunci terurut, [{main_author_id}]) dari katalog lokal."""
    try:
        return _ambil_katalog(ROOT, "pengarang", _urai_pengarang)
    except SystemExit:
        return {}, (), ()


def _asal():
    """{nomor kitab: (main_author_id, group_id)} dari katalog; group_id menyatukan edisi dan ringkasan satu kitab."""
    try:
        return _ambil_katalog(ROOT, "asal", _urai_asal)
    except SystemExit:
        return {}


def asal(sid):
    """(main_author_id, group_id) kitab sid menurut katalog; (None, None) kalau tidak ada."""
    return _asal().get(int(sid), (None, None))


@functools.cache
def _nomor_judul_pokok_padat(q):
    return tuple(sorted(judul_pokok_padat().get(q, ())))


def nomor_judul_pokok(judul):
    """Nomor kitab yang salah satu judul_pokok-nya persis `judul` («صحيح البخاري», «تيسير الكريم الرحمن»)."""
    q = padat(judul)
    return list(_nomor_judul_pokok_padat(q)) if len(q) >= 6 else []


def letak(juz, h):
    """Juz dan halaman untuk dicetak: «ج2 ص15», «ج- ص15-16», «ج«المقدمة» ص3». h = halaman, atau (awal, akhir)."""
    a, z = h if isinstance(h, tuple) else (h, h)
    j = f"ج{juz}" if juz == "-" or str(juz).isdigit() else f"ج«{juz}»"  # juz bernama tidak menempel ke «ج»
    if a is None:
        return f"{j} ص? (rekaman ini tanpa nomor halaman)"
    if z is not None and z < a:  # penanda halaman yang menurun di satu rekaman: bukti hanya menerima kecil-besar
        a, z = z, a
    return f"{j} ص{a}" + (f"-{z}" if z not in (None, a) else "")


def punya():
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


def nomor_kitab(sid):
    """Nomor kitab sid sebagai angka; sid yang bukan angka ditolak dengan pesan, bukan disuruh `ambil`."""
    if not str(sid).isdecimal():
        raise SystemExit(f"«{sid}» bukan nomor kitab. Nomornya dari `kitab` atau connector `shamela`/`qaf`.")
    return int(sid)


def folder(sid):
    """Folder kitab sid (`nomor_kitab`)."""
    return ROOT / str(nomor_kitab(sid))


def _belum(sid):
    """Pesan kitab yang tidak ada di kitab/: nomor yang tidak ada di katalog tidak disuruh `ambil` (`ambil` akan menolaknya)."""
    try:
        dikenal = any(r["shamela_id"] == int(sid) for r in isi_katalog())
    except SystemExit:  # katalog/pyarrow belum ada: tidak bisa dipastikan
        dikenal = True
    if not dikenal:
        return SystemExit(f"Kitab {sid} TIDAK ADA di katalog Shamela. Nomornya dari `kitab` atau connector `shamela`/`qaf`.")
    return SystemExit(f"Kitab {sid} belum diunduh: " + perintah(f"ambil {sid}"))


@cache_kitab()  # `cek` membacanya untuk tiap bukti
def info(sid):
    f = folder(sid) / "book_metadata.json"
    try:
        return json.loads(f.read_bytes())
    except FileNotFoundError:
        raise _belum(sid) from None


def daftar():
    semua = punya()
    if not semua:
        print("Belum ada kitab yang diunduh. Cari nomornya lewat connector `shamela`/`qaf`, "
              "lalu: " + perintah("ambil <nomor>"))
        return
    try:
        katalog = {r["shamela_id"]: (r["title_ar"], r["main_author_name_ar"]) for r in isi_katalog()}
    except SystemExit:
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


def wajib_ada(sid):
    """Pastikan kitab `sid` sudah diunduh utuh (`pages.jsonl.gz`); tidak ada -> hentikan dengan pesan yang jelas."""
    if not (folder(sid) / "pages.jsonl.gz").exists():
        raise _belum(sid)


def kartu(sid):
    """Data cetak kitab (pengarang, muhaqqiq, penerbit, cetakan) untuk rujukan pertama dan daftar pustaka, lalu satu
    baris bentuk bukti <<…>> kitab itu (contoh_bukti). Gelar di nama muhaqqiq/penyusun dibuang (gelar.buang_gelar):
    data ini disalin apa adanya ke catatan kaki dan المصادر."""
    wajib_ada(sid)
    print("\n".join(gelar.buang_gelar(b) for b in info(sid)["betaka_text"].replace("\r", "\n").rstrip("\n").split("\n")))
    print(contoh_bukti(sid))


def ambil(*sid):
    """Unduh kitab (sekali saja). Semua nomor dicoba (paralel bila lebih dari satu); unduhan yang putus diulang sampai
    COBA kali. Kembalikan nomor yang gagal (kosong = semua ada); bahts.py yang memberi kode keluar."""
    import jaringan
    if len(sid) > 1:
        try:  # hangatkan katalog di utas utama sebelum unduhan paralel agar cache katalog bebas balapan
            isi_katalog()
        except SystemExit:
            pass
    return jaringan.unduh_kitab(sid, ambil_satu)


def ambil_satu(sid):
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


def padat_kitab(sid, *, sumber=None):
    """`norma.Padat` kitab sid: teks `padat` seluruh kitab, dibaca dari berkasnya (atau dibuat sekali)."""
    sumber = _sidik(sid) if sumber is None else sumber
    return norma.cache(folder(sid), sumber)


@cache_kitab()
def _sidik(sid):
    """Sidik pages.jsonl.gz kitab sid, sekali per perintah: indeks dan teks `padat` sama-sama mencocokkan diri dengannya.
    Diingat per `berkas.cap` (`berkas.diingat`): berkas yang tidak berubah tidak dibaca ulang."""
    return diingat(folder(sid) / "pages.jsonl.gz", norma.sidik, tulis=True)


INDEKS = "indeks.json"  # di folder tiap kitab
INDEKS_VERSI = 3  # naikkan kalau isi indeks (lihat `indeks`) berubah cara hitungnya atau bentuknya


def _isi(sid):
    """Isi pages.jsonl.gz yang sudah dibuka (satu rekaman per baris), utuh: hanya untuk membuat indeks."""
    with gzip.open(folder(sid) / "pages.jsonl.gz") as g:
        return g.read()


class _Lompat:
    """Isi berkas .gz yang dibaca per potongan [a, z) tanpa membuka seluruhnya ke memori. Selama dibaca maju, tiap
    ±LANGKAH byte isi dicatat titik lanjutnya (letak isi, letak di .gz, salinan keadaan zlib ±42 KB); bacaan berikutnya
    mulai dari titik terdekat sebelum a. Blok (isi antara dua titik) yang terakhir dibuka, dari kitab mana pun, disimpan
    sebentar (BLOK_MAKS).
    Berkas .gz yang anggotanya lebih dari satu (bukan buatan `ambil`) dibuka utuh sekali."""
    LANGKAH = 1 << 19  # 512 KB isi: satu rekaman yang diminta = membuka paling banyak sebanyak ini lebih dulu
    POTONG = 1 << 16  # byte .gz yang diberikan ke zlib sekali jalan
    BLOK_MAKS = 128
    blok = {}  # (pembaca, nomor titik) -> isi blok itu, urut terakhir dipakai; bersama semua kitab

    def __init__(self, f):
        self.f = f
        self.titik = [(0, 0, zlib.decompressobj(31))]  # urut letak isi; titik terakhir = sejauh mana sudah dibaca
        self.ujung = False  # akhir berkas sudah tercapai
        self.utuh = None  # isi utuh, hanya untuk .gz beranggota banyak

    def _simpan_blok(self, k, hasil):
        self.blok[self, k] = hasil
        if len(self.blok) > self.BLOK_MAKS:
            del self.blok[next(iter(self.blok))]

    def _buka_dari(self, h, k):
        """Isi dari titik k sampai titik k+1 memakai handle berkas `h` yang sudah terbuka; simpan ke cache blok."""
        isi, letak, z0 = self.titik[k]
        z, keluar, n = z0.copy(), [], 0
        h.seek(letak)
        if k + 1 < len(self.titik):  # blok lama: masukannya tepat sampai titik berikutnya
            keluar.append(z.decompress(h.read(self.titik[k + 1][1] - letak)))
        elif not self.ujung:
            while n < self.LANGKAH and not z.eof:
                masuk = h.read(self.POTONG)
                if not masuk:
                    raise EOFError(f"{self.f} terpotong")
                pot = z.decompress(masuk)
                keluar.append(pot); n += len(pot); letak += len(masuk)
            if z.eof:
                if (z.unused_data + h.read()).strip(b"\0"):  # anggota gzip berikutnya: gzip.open yang membacanya
                    with gzip.open(self.f) as g:
                        self.utuh = g.read()
                self.ujung = True
            if n:
                self.titik.append((isi + n, letak, z.copy()))
        hasil = b"".join(keluar)
        self._simpan_blok(k, hasil)
        return hasil

    def _maju_lewat(self, h, batas):
        """Maju dari titik terakhir mendekati `batas` dalam satu buka berkas tanpa mengisi cache blok dengan
        potongan yang hanya dilewati (mencegah thrashing blok kitab lain dan buka-tutup berkas berulang)."""
        isi, letak, z0 = self.titik[-1]
        z = z0.copy()
        h.seek(letak)
        while not self.ujung and isi + self.LANGKAH <= batas:
            n = 0
            while n < self.LANGKAH and not z.eof:
                masuk = h.read(self.POTONG)
                if not masuk:
                    raise EOFError(f"{self.f} terpotong")
                n += len(z.decompress(masuk)); letak += len(masuk)
            if z.eof:
                if (z.unused_data + h.read()).strip(b"\0"):
                    with gzip.open(self.f) as g:
                        self.utuh = g.read()
                self.ujung = True
            if n:
                isi += n
                self.titik.append((isi, letak, z.copy()))

    def baca(self, a, z=None):
        """Isi [a, z); z None = sampai akhir."""
        if self.utuh is not None:
            return self.utuh[a:z]
        out, h = [], None
        try:
            # Jika target `a` jauh di depan titik terakhir, maju sekali jalan dalam satu handle berkas
            if not self.ujung and a >= self.titik[-1][0] + self.LANGKAH:
                h = open(self.f, "rb")
                self._maju_lewat(h, a)
                if self.utuh is not None:
                    return self.utuh[a:z]
            k = bisect.bisect_right(self.titik, a, key=lambda t: t[0]) - 1
            while True:
                mulai = self.titik[k][0]
                if (self, k) in self.blok:
                    blok = self.blok[self, k] = self.blok.pop((self, k))
                else:
                    if h is None:
                        h = open(self.f, "rb")
                    blok = self._buka_dari(h, k)
                if self.utuh is not None:
                    return self.utuh[a:z]
                out.append(blok[max(0, a - mulai):None if z is None else max(0, z - mulai)])
                k += 1
                if not blok or z is not None and mulai + len(blok) >= z or k >= len(self.titik):
                    return b"".join(out)
        finally:
            if h is not None:
                h.close()


@cache_kitab(64)
def _lompat(sid):
    return _Lompat(folder(sid) / "pages.jsonl.gz")


def lepas():
    """Lepas semua yang dibaca dari kitab beserta bentuk turunannya (titik baca, blok, indeks, dan tiap `cache_kitab`
    di modul mana pun): untuk perintah yang membaca kitab satu per satu."""
    _Lompat.blok.clear()
    for f in _CACHE_KITAB:
        f.cache_clear()


@cache_kitab(256)
def rekaman_ke(sid, i):
    """Rekaman ke-i kitab sid (urutan berkas), tanpa cache `padat`: dihitung `ruas_halaman` hanya untuk rekaman yang disentuh."""
    ix = indeks(sid)
    return json.loads(_lompat(sid).baca(ix[i][3], ix[i + 1][3] if i + 1 < len(ix) else None))


@cache_kitab()
def indeks(sid):
    """[(juz, page_num, halaman cetak terakhir, letak byte barisnya)] tiap rekaman, urut berkas: `cek` mengurai hanya
    rekaman halaman yang dirujuk, bukan seluruh kitab (bahts 32 kitab: ±8 detik -> ±2). Disimpan di kitab/<id>/indeks.json;
    tidak bergantung pada norm(), jadi tidak dibuat ulang saat mesin berubah. Yang rusak atau tidak cocok dengan berkasnya
    dibuat ulang."""
    return indeks_awal(sid)[0]


@cache_kitab()
def indeks_awal(sid):
    """(indeks, halaman cetak terkecil tiap rekaman atau None). Cocok tidaknya indeks.json dilihat dari sidik berkas .gz
    (isi .gz sama = isi kitab sama), jadi indeks yang sah terbaca tanpa membuka seluruh kitab. Indeks lama tanpa sidik
    itu dibuat ulang sekali. Di berkas, tiap kolom satu daftar (juz, hal, akhir, letak, awal), bukan satu daftar per
    rekaman: dibaca dan diperiksa per kolom, tanpa satu objek per rekaman."""
    d = _baca_indeks(sid)
    if d is not None:
        return list(zip(d["juz"], d["hal"], d["akhir"], d["letak"])), d["awal"]
    return _bangun_indeks(sid)[:2]


_SIDIK_AWAL = b'{"sidik_isi":"'


def _sidik_indeks(d):
    isi = {k: v for k, v in d.items() if k != "sidik_isi"}
    return hashlib.sha256(json.dumps(isi, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8")).hexdigest()


def _sidik_indeks_cocok(mentah, d):
    sidik = d["sidik_isi"]
    if (type(sidik) is str and len(sidik) == 64
            and mentah.startswith(_SIDIK_AWAL) and len(mentah) > 80 and mentah[78:80] == b'",'
            and mentah[14:78].decode("ascii", "ignore") == sidik
            and b'"sidik_isi"' not in mentah[80:]):
        h = hashlib.sha256(b"{")
        h.update(memoryview(mentah)[80:])
        if h.hexdigest() == sidik:
            return True
    return sidik == _sidik_indeks(d)


def _baca_indeks(sid, sumber=None):
    """Isi indeks.json kitab sid kalau sah untuk berkas .gz-nya sekarang; None = rusak, lama, atau tidak ada."""
    try:
        mentah = (folder(sid) / INDEKS).read_bytes()
        d = json.loads(mentah)
        kolom, awal, panjang = [d["juz"], d["hal"], d["akhir"], d["letak"]], d["awal"], d["panjang"]
        letak = kolom[3]
        if (d["versi"] == INDEKS_VERSI and d["sumber_gz"] == (_sidik(sid) if sumber is None else sumber)
                and _sidik_indeks_cocok(mentah, d)
                and type(panjang) is int
                and all(type(x) is list and len(x) == len(awal) for x in kolom + [awal])
                and set(map(type, awal)) <= {int, type(None)} and set(map(type, letak)) <= {int}
                and (not letak or 0 <= min(letak) and max(letak) < panjang)):
            return d
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def _bangun_indeks(sid, sumber=None):
    """(indeks, awal, sp) dari seluruh isi kitab, lalu disimpan ke indeks.json. sp = shamela_page_id tiap rekaman
    (nomor halaman di layanan Shamela: tafsir per ayat dan takhrij silang menunjuk rekaman lewat nomor ini)."""
    mentah = _isi(sid)
    isi, awal, sp, letak = [], [], [], 0
    for baris in mentah.splitlines(keepends=True):
        if baris.strip():
            r = json.loads(baris)
            nomor = [int(n) for n in PENANDA.findall(r.get("body") or "")]
            isi.append((r.get("part"), r.get("page_num"), max([r.get("page_num") or 0] + nomor), letak))
            awal.append(min([n for n in [r.get("page_num")] + nomor if n is not None], default=None))
            s = r.get("shamela_page_id")
            sp.append(int(s) if str(s).isdecimal() else None)
        letak += len(baris)
    try:
        with sementara(folder(sid) / INDEKS) as part:
            kolom = dict(zip(("juz", "hal", "akhir", "letak"), map(list, zip(*isi)))) if isi else dict.fromkeys(("juz", "hal", "akhir", "letak"), [])
            d = {"versi": INDEKS_VERSI, "sumber_gz": _sidik(sid) if sumber is None else sumber, "panjang": len(mentah), **kolom, "awal": awal, "sp": sp}
            isi_bytes = json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8")
            sidik_isi = hashlib.sha256(isi_bytes).hexdigest()
            part.write_bytes(_SIDIK_AWAL + sidik_isi.encode("ascii") + b'",' + isi_bytes[1:])
    except OSError:
        pass
    return isi, awal, sp


def nama_juz(part):
    """Juz rekaman yang `part`-nya itu: kitab satu jilid (part None) = «-»."""
    return "-" if part is None else part


JUDUL = re.compile(r"""<span\b(?=[^>]*\bdata-type\s*=\s*(?:"title"|'title'))
    (?=[^>]*\bid\s*=\s*["']?toc-(?P<nomor>\d+)\b)[^>]*>""", re.X)  # tanda judul di matan; nomornya = shamela_title_id di toc


def judul_calon(p, toc, c, h, bagian, page_ids=None):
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
def daftar_isi(sid):
    """(judul toc urut page_id lalu title_id, {title_id: judul}); kitab tanpa toc.jsonl.gz = kosong."""
    try:
        mentah = gzip.decompress((folder(sid) / "toc.jsonl.gz").read_bytes()).strip()
    except OSError:
        mentah = b""
    if not mentah:
        toc = []
    else:
        try:
            toc = json.loads(b"[" + mentah.replace(b"\n", b",") + b"]")
        except json.JSONDecodeError:
            toc = [json.loads(x) for x in mentah.splitlines() if x.strip()]
    return sorted(toc, key=operator.itemgetter("page_id", "title_id")), {t["title_id"]: t for t in toc}


@cache_kitab()
def _toc_page_ids(sid):
    """Daftar `page_id` terurut milik `daftar_isi(sid)[0]` untuk pencarian biner `judul_calon`."""
    return [t["page_id"] for t in daftar_isi(sid)[0]]


def _rantai_telusur(byid, t):
    r = []
    while t and len(r) < 50:  # toc rusak yang induknya berputar tidak membuat macet
        r.append(" ".join(HARAKAT.sub("", t["title_text"]).split()))
        t = byid.get(t.get("parent_id"))
    return r


@cache_kitab()
def _rantai_id(sid, tid):
    byid = daftar_isi(sid)[1]
    return tuple(_rantai_telusur(byid, byid.get(tid)))


def rantai_judul(sid, t):
    """Judul t lalu induk-induknya (tanpa harakat, spasi dirapikan), dari yang terdalam."""
    if not t:
        return []
    byid = daftar_isi(sid)[1]
    tid = t.get("title_id")
    if tid is not None and byid.get(tid) is t:
        return list(_rantai_id(sid, tid))
    return _rantai_telusur(byid, t)


def rantai_calon(sid, p, c, h, bagian):
    """Rantai judul (kitab > bab) tiap judul yang mungkin menaungi letak c (`padat`) di rekaman p: satu = pasti, lebih = ragu."""
    return [" < ".join(rantai_judul(sid, t)[:3]) or "(sebelum judul pertama)"
            for t in judul_calon(p, daftar_isi(sid)[0], c, h, bagian, _toc_page_ids(sid))]


def judul_naung(sid, p, c):
    """Judul toc yang menaungi letak c (dari `cocok.letak_pertama`, di matan) rekaman p, atau None (sebelum judul pertama, kitab
    tanpa toc, atau rekaman tanpa page_id)."""
    toc = daftar_isi(sid)[0]
    if not toc or p.get("page_id") is None:
        return None
    return judul_calon(p | {"page_id": int(p["page_id"])}, toc, c, None, "body", _toc_page_ids(sid))[0]


def bagian_halaman(sid, p1, p2):
    """Juz (bagian) kitab yang punya rekaman di halaman cetak p1..p2: «-» kitab satu jilid, angka jilid, atau nama
    bagian (المقدمة، الكتاب). Dipakai `cek` untuk juz «-» di kitab yang bagiannya hanya bernama; `halaman` memakai aturan
    yang sama, dari isi halamannya."""
    ix, awal = indeks_awal(sid)
    return {nama_juz(j) for (j, _, z, _), a in zip(ix, awal) if a is not None and a <= p2 and z >= p1}


# kalimat di kartu kitab Shamela yang berarti nomor halamannya bukan nomor cetakan (dipakai `cek` di cek_kutipan.py)
OTOMATIS = re.compile("مرقمة? آليا|بترقيم الشاملة")


def rekaman_di(sid, nomor):
    """Rekaman ke-n kitab sid untuk tiap n di `nomor` (urut berkas), dibaca bergeser maju di berkas .gz: kitab tidak
    dibuka utuh ke memori dan bacaan berhenti di rekaman terakhir yang diminta (satu halaman kitab besar: ±3 detik -> ±0,5)."""
    urut = sorted(nomor)
    if not urut:
        return
    ix, isi = indeks(sid), _lompat(sid)
    for i in urut:
        yield json.loads(isi.baca(ix[i][3], ix[i + 1][3] if i + 1 < len(ix) else None))


def baris(teks):
    """Teks kitab untuk dicetak: pemisah baris Shamela «\\r» jadi baris baru. «\\r» mentah di konsol menimpa baris atau
    hilang saat disalin, sehingga dua kata tersambung («نستعينالحمد»)."""
    return re.sub(r"\r\n?", "\n", teks)


def rekaman_halaman(sid, juz, hal):
    """[(rekaman, potongan body milik halaman itu)] untuk halaman cetak juz/hal kitab sid (juz/hal sudah angka kalau
    angka). Juz «-» di kitab yang bagiannya hanya bernama (المقدمة، الكتاب) = satu-satunya bagian yang punya halaman
    itu, seperti `cek`; ada di dua bagian = kosong (sebut bagiannya)."""
    ix, awal = indeks_awal(sid)
    bernama = juz == "-" and not any(j is None or str(j).isdigit() for j, *_ in ix)
    calon = [i for i, (j, _, akhir, _) in enumerate(ix) if awal[i] is not None and awal[i] <= hal <= akhir
             and (bernama or angka(nama_juz(j)) == juz)] if isinstance(hal, int) else []
    kena = [(p, b) for p in rekaman_di(sid, calon) if (b := [b for h, b in per_halaman(p) if h == hal])]
    if bernama and len({nama_juz(p.get("part")) for p, _ in kena}) > 1:
        return []
    return kena


def halaman(sid, juz, hal):
    """Isi satu halaman cetak (juz "-" untuk kitab satu jilid), dengan حاشية milik halaman itu. «05» dan «٥» = 5."""
    juz, hal = angka(juz), angka(hal)
    wajib_ada(sid)
    kena = rekaman_halaman(sid, juz, hal)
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


def rentang_juz(sid):
    """{juz: [halaman terkecil, terbesar]} menurut rekaman kitab (urut kemunculan; juz None = "-"), dari indeks;
    rekaman tanpa nomor halaman dilewati."""
    ix, awal = indeks_awal(sid)
    rentang = {}
    for (j, _, z, _), a in zip(ix, awal):
        if a is not None:
            r = rentang.setdefault(nama_juz(j), [a, z])
            r[0], r[1] = min(r[0], a), max(r[1], z)
    return rentang


def daftar_juz(sid):
    """«juz 1 ص1-538، juz 2 ص539-856»: juz yang dipakai rekaman kitab sid beserta rentang halamannya."""
    return "، ".join(f"juz {j} ص{a}-{z}" for j, (a, z) in rentang_juz(sid).items())


def contoh_bukti(sid):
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
