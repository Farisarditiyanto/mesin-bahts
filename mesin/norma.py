# SPDX-License-Identifier: AGPL-3.0-or-later
"""Penyamaan tulisan Arab (`norm`, `padat`) dan cache teks `padat` tiap kitab. Dipakai lewat shamela.py.

Hanya berkas ini yang menentukan isi cache: sidiknya (VERSI) jadi nama berkas cache. Aturan penyamaan yang diubah di
sini membuat cache baru; perubahan di berkas lain tidak. Modul berkas hanya menangani penulisan, bukan isi normalisasi.
"""
import array, bisect, gzip, hashlib, json, os, re, sys, unicodedata
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, ClassVar
from berkas import baca_biner, tulis_biner

type RuasHalaman = tuple[int, int, int | None, int | None]

HARAKAT = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")  # harakat, tanda mushaf, tatwil (ditulis sebagai kode: penyunting teks bisa menukar urutan harakat)
TAGS = re.compile(r"<[^>]+>")
# kalimat hormat dicari sebelum SAMA (ة/ه dibedakan: «رحمة الله» bukan «رحمه الله»), jadi bentuk SAMA lain yang memang
# sama ditulis di polanya: ى/ي dan alif wasla «ٱلله»
_A = "[اٱ]"
HORMAT = re.compile(
    rf"صل[يى]\s+{_A}لله\s+عليه(?:\s+وعل[يى]\s+[آا]له|\s+و[آا]له)?(?:\s+وصحبه)?\s+وسلم|رض[يى]\s+{_A}لله(?:\s+تعال[يى])?\s+عنه(?:ما|م|ا|ن)?"
    rf"|علي(?:هما|هم|ها|ه)\s+(?:{_A}لصلا[ةه]\s+و)?{_A}لسلام|رحمه(?:ما|م|ا)?\s+{_A}لله(?:\s+تعال[يى])?|عز\s+وجل|جل\s+جلاله"
    rf"|سبحانه\s+وتعال[يى]|تبارك\s+وتعال[يى]|صلعم|قدس\s+{_A}لله\s+روحه")
# ligatur kalimat hormat tanpa pecahan NFKC (﵀-﵏ dari Unicode 14, ﷾ ﷿): dibuang, bentuk panjangnya dibuang HORMAT
LIGATUR_HORMAT = re.compile(r"[﵀-﵏﷾﷿]")
# bentuk huruf yang disamakan; huruf Persia (ی ک ە ھ) sering terbawa dari PDF/situs
# ؤ/ئ tidak disamakan dengan ء: بئس («seburuk-buruk») ≠ بؤس («kesengsaraan»); kursi hamzah yang beda menurut cetakan
# variasi ejaannya ditangani di EJAAN
SAMA = (("إ", "ا"), ("أ", "ا"), ("آ", "ا"), ("ٱ", "ا"), ("ٲ", "ا"), ("ٳ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي"),
        ("ی", "ي"), ("ے", "ي"), ("ۓ", "ي"), ("ک", "ك"), ("ڪ", "ك"), ("ە", "ه"), ("ھ", "ه"), ("ۀ", "ه"), ("ہ", "ه"), ("ۃ", "ه"),
        ("\u06c2", "ه"), ("\u06cd", "ي"), ("ں", "ن"), ("ٮ", "ب"))
# Pasangan ejaan yang diterima sesudah SAMA; penggantian ini juga berlaku di dalam kata berimbuhan.
# Jangan menyamakan bentuk kata yang berbeda: تساءل (kata kerja) dan تساؤل (kata benda),
# juga مائة/مئة karena «مائه» dapat berarti «airnya».
# Kursi hamzah ditulis sesudah SAMA (ؤ->و, ئ->ي): مسئول/مسؤول، شئون/شؤون، رءوس/رؤوس
EJAAN = (("سماوات", "سموات"), ("اسحاق", "اسحق"), ("داوود", "داود"), ("طاووس", "طاوس"),
         ("مسيول", "مسوول"), ("شيون", "شوون"), ("رءوس", "رووس"), ("رحمان", "رحمن"))


BUKAN_HURUF = re.compile(r"[^ء-ي0-9]+")
BUKAN_ABJAD = re.compile(r"[^ء-ي]+")
PRESENTASI = re.compile(r"[\u0675-\u0678\ufb50-\ufdfc\ufe70-\ufefc]")  # bentuk presentasi yang dipecah NFKC (﷽ ﷾ ﷿ tidak)
# Bentuk sajian harakat terpisah/tengah (U+FE70..FE7F, U+FC5E..FC63, U+FCF2..FCF4) menjadi spasi/tatwil + harakat
# saat dinormalisasi NFKC; dibersihkan menjadi harakat sambung murni agar tidak menyisipkan spasi di tengah kata.
PEMBENTUK_HARAKAT = str.maketrans({
    cp: unicodedata.normalize("NFKC", chr(cp)).lstrip(" \u0640")
    for lo, hi in ((0xFE70, 0xFE80), (0xFC5E, 0xFC64), (0xFCF2, 0xFCF5))
    for cp in range(lo, hi)
    if unicodedata.normalize("NFKC", chr(cp)).startswith((" ", "\u0640"))
})
SAMA_TABEL = str.maketrans(dict(SAMA))
# Gabungkan penghapusan harakat/tatwil dan penggantian ligatur hormat/ﷺ/ﷻ menjadi spasi dalam satu str.translate
_HAPUS_HARAKAT = str.maketrans({
    **{cp: None for cp in (*range(0x0610, 0x061B), *range(0x064B, 0x0660), 0x0670, *range(0x06D6, 0x06EE), 0x0640)},
    **{cp: " " for cp in (*range(0xFD40, 0xFD50), 0xFDFE, 0xFDFF, 0xFDFA, 0xFDFB)},
})
# Sinyal cepat sebelum regex 9 cabang HORMAT: tiap cabang memuat salah satu potongan ini (sesudah hapus harakat)
_HORMAT_ISYARAT = re.compile(r"لله|سلام|تعال|عز|جل|صلعم")
SYAI = re.compile(r"شئ(?![ء-ي])")
SYAI_TANPA_HAMZAH = re.compile(r"(?<![ء-ي])([وفبلك]{0,2}(?:ال)?)شي(?![ء-ي])")  # «شي» = «شيء»; «يمشي», «شيئا» tidak
IBNU = re.compile(r"(?<![ء-ي])ابن(?![ء-ي])")


BAGIAN = (("body", ""), ("footnotes", " [حاشية]"))  # bagian rekaman kitab, dan tandanya di keluaran
PENANDA = re.compile(r"⦗([٠-٩]+)⦘")  # awal halaman cetak berikutnya di dalam satu rekaman


def _inti_norm(s: str) -> str:
    """Inti penyamaan tulisan Arab sebelum pemangkasan akhir (`norm` vs `padat`)."""
    if "<" in s:
        s = TAGS.sub("", s)
    if "﷽" in s:  # ligatur basmalah: dijabarkan, bukan dibuang (NFKC tidak memecahnya)
        s = s.replace("﷽", " بسم الله الرحمن الرحيم ")
    if not s.isascii() and PRESENTASI.search(s):
        s = unicodedata.normalize("NFKC", s.translate(PEMBENTUK_HARAKAT))
    s = s.translate(_HAPUS_HARAKAT)
    if _HORMAT_ISYARAT.search(s):
        s = HORMAT.sub(" ", s)
    if "شئ" in s:  # ejaan lama «شئ» = «شيء»; «شئت» (kehendak) tidak ikut
        s = SYAI.sub("شيء", s)
    if "شي" in s:  # ketikan Shamela tanpa hamzah: «كل شي» = «كل شيء»; «شى» tidak: hampir selalu fi'il «وشى به»
        s = SYAI_TANPA_HAMZAH.sub(r"\1شيء", s)
    s = s.translate(SAMA_TABEL)
    for dari, ke in EJAAN:
        if dari in s:
            s = s.replace(dari, ke)
    if "ابن" in s:  # «محمد ابن يحيى» = «محمد بن يحيى»: alif «ابن» ditulis atau tidak menurut penyunting
        s = IBNU.sub("بن", s)
    return s


def norm(s: str) -> str:
    """Samakan tulisan Arab: buang harakat/tatwil dan kalimat hormat, satukan bentuk alif/ya/ta marbuthah."""
    return BUKAN_HURUF.sub(" ", _inti_norm(s)).strip()


def per_halaman(p: dict[str, Any], bagian: str = "body") -> list[tuple[int | None, str]]:
    """Satu rekaman bisa memuat beberapa halaman cetak (penanda ⦗n⦘): pecah jadi [(halaman, teks)].
    Teks sebelum penanda pertama milik page_num."""
    hal, out = p.get("page_num"), []
    for k, b in enumerate(PENANDA.split(p.get(bagian) or "")):
        if k % 2:
            hal = int(b)  # int() membaca angka Arab ٠-٩ juga
        else:
            out.append((hal, b))
    return out


def padat(s: str) -> str:
    """Huruf Arab saja, tanpa spasi dan angka: bentuk yang dicocokkan `cari`, `teks`, `bab`, dan `cek`.
    Spasi diabaikan supaya «و "الإحياء"» tetap ketemu dengan «والإحياء»."""
    return BUKAN_ABJAD.sub("", _inti_norm(s))


def ruas_halaman(p: dict[str, Any], bagian: str) -> tuple[str, list[RuasHalaman]]:
    """Teks `padat` satu bagian rekaman dan ruas halamannya [(awal, akhir, hal_awal, hal_akhir)]; dihitung sekali per rekaman.
    حاشية tanpa penanda ⦗n⦘ di rekaman banyak halaman: halaman tiap catatan tidak tercatat, jadi ruasnya = seluruh rekaman."""
    kunci = "_padat_" + bagian
    if kunci not in p:
        potong = per_halaman(p, bagian)
        if bagian != "body" and len(potong) == 1:
            ruas = [(p.get("page_num"), per_halaman(p)[-1][0], potong[0][1])]
        else:
            ruas = [(h, h, b) for h, b in potong]
        teks, batas = "", []
        for h1, h2, b in ruas:
            n = padat(b)
            batas.append((len(teks), len(teks) + len(n), h1, h2))
            teks += n
        p[kunci] = teks, batas
    return p[kunci]


# Teks `padat` seluruh kitab (kitab/<id>/padat-<VERSI>.bin): menormalisasi seluruh kitab tiap `cari`/`teks` makan
# detik-an untuk kitab besar. VERSI = sidik isi berkas INI (bukan shamela.py): yang menentukan isi berkas itu hanya
# berkas ini, jadi perubahan mesin di luarnya tidak membuat seluruh perpustakaan dihitung ulang (154 kitab: ±2,5 menit).
VERSI = hashlib.sha1(Path(__file__).read_bytes()).hexdigest()[:12]
TANPA_HAL = -(1 << 63)  # halaman None di deret halaman (rekaman/penanda tanpa nomor)


def rekaman(f: str | os.PathLike[str]) -> Iterator[dict[str, Any]]:
    with gzip.open(f, "rt", encoding="utf8") as g:
        for line in g:
            yield json.loads(line)


def bait(s: str) -> bytes:
    """Teks `padat` -> satu byte per huruf: huruf ء-ي (U+0621-U+064A) semuanya berbait tinggi 06, jadi cukup bait rendahnya.
    Letak di bait = letak di teks; `find` di bait = `find` di teks."""
    b = s.encode("utf-16-le")
    if b[1::2].strip(b"\x06"):
        raise ValueError("bukan teks padat")
    return b[::2]


def teks(b: bytes | bytearray | memoryview) -> str:
    """Kebalikan `bait`."""
    x = bytearray(2 * len(b))
    x[::2] = b
    x[1::2] = b"\x06" * len(b)
    return x.decode("utf-16-le")


class Padat:
    """Teks `padat` seluruh kitab, satu deret per bagian (BAGIAN), bukan satu objek per rekaman:
    bagian s rekaman i = teks[s][mulai[s][i]:mulai[s][i+1]] (`bait`); ruasnya [(awal, akhir, h1, h2)] (letak relatif
    terhadap awal rekaman) = baris ruas[s][i]..ruas[s][i+1] deret awal/akhir/h1/h2. Sama dengan `ruas_halaman` tiap rekaman."""
    DERET = ("mulai", "ruas", "awal", "akhir", "h1", "h2")
    JENIS: ClassVar[dict[str, str]] = {"mulai": "Q", "ruas": "Q", "awal": "Q", "akhir": "Q", "h1": "q", "h2": "q"}

    def __init__(self, teks: list[bytes], deret: list[dict[str, Any]]) -> None:
        self.teks, self.deret = teks, deret  # teks[s]: bytes; deret[s][nama]: array (atau list, lihat `buat`)

    def bagian(self, i: int, s: int) -> tuple[str, list[RuasHalaman]]:
        """(teks padat, ruas) bagian s rekaman i, seperti `ruas_halaman`."""
        d = self.deret[s]
        a, z = d["mulai"][i], d["mulai"][i + 1]
        r = range(d["ruas"][i], d["ruas"][i + 1])
        h = lambda x: None if x == TANPA_HAL else x
        return teks(self.teks[s][a:z]), [(d["awal"][k], d["akhir"][k], h(d["h1"][k]), h(d["h2"][k])) for k in r]

    def isi(self, p: dict[str, Any], i: int) -> dict[str, Any]:
        """Pasang teks padat rekaman i ke rekaman p (yang dibaca `ruas_halaman`); kembalikan p."""
        for s, (b, _) in enumerate(BAGIAN):
            p["_padat_" + b] = self.bagian(i, s)
        return p

    def kena(self, q: str) -> list[int]:
        """Nomor rekaman (urut) yang salah satu bagiannya memuat q (teks padat). Kecocokan yang melintasi batas dua
        rekaman tidak dihitung: sama dengan mencari di tiap rekaman sendiri-sendiri."""
        qb, out = bait(q), set()
        for s in range(len(BAGIAN)):
            t, mulai = self.teks[s], self.deret[s]["mulai"]
            j = t.find(qb)
            while j >= 0:
                i = bisect.bisect_right(mulai, j) - 1
                if j + len(qb) <= mulai[i + 1]:
                    out.add(i)
                    j = t.find(qb, mulai[i + 1])
                else:
                    j = t.find(qb, j + 1)
        return sorted(out)

    @classmethod
    def buat(cls, semua: Iterable[dict[str, Any]]) -> "Padat":
        """Dari rekaman-rekaman kitab (urut berkas). Halaman di luar 64 bit tetap terbaca (list), hanya tidak disimpan."""
        potong = [[] for _ in BAGIAN]
        deret = [{n: [] for n in cls.DERET} for _ in BAGIAN]
        panjang = [0] * len(BAGIAN)
        for p in semua:
            for s, (b, _) in enumerate(BAGIAN):
                t, batas = ruas_halaman(p, b)
                d = deret[s]
                d["mulai"].append(panjang[s]); d["ruas"].append(len(d["awal"]))
                potong[s].append(bait(t)); panjang[s] += len(t)
                for a, z, h1, h2 in batas:
                    d["awal"].append(a); d["akhir"].append(z)
                    d["h1"].append(TANPA_HAL if h1 is None else h1); d["h2"].append(TANPA_HAL if h2 is None else h2)
        hasil_deret = []
        for s, d in enumerate(deret):
            d["mulai"].append(panjang[s]); d["ruas"].append(len(d["awal"]))
            try:
                hasil_deret.append({n: array.array(cls.JENIS[n], x) for n, x in d.items()})
            except (OverflowError, TypeError):  # halaman yang bukan bilangan 64 bit: tetap list
                hasil_deret.append(d)
        return cls([b"".join(x) for x in potong], hasil_deret)

    def tulis(self, f: str | os.PathLike[str], sumber: str) -> None:
        """Simpan: satu baris kepala JSON (sidik sumber, panjang tiap deret, crc32 isi), lalu isi apa adanya."""
        isi = [x for s in range(len(BAGIAN)) for x in [self.teks[s]] + [self.deret[s][n].tobytes() for n in self.DERET]]
        tulis_biner(f, {"sumber": sumber, "urutan": sys.byteorder}, isi)

    @classmethod
    def baca(cls, f: str | os.PathLike[str], sumber: str) -> "Padat | None":
        """Berkas `tulis` yang sidik sumbernya `sumber` dan isinya utuh (crc32); None kalau tidak ada, usang, atau rusak."""
        hasil = baca_biner(f, len(BAGIAN) * (1 + len(cls.DERET)), sumber=sumber, urutan=sys.byteorder)
        if hasil is None:
            return None
        _, mentah, pos, panjang = hasil
        isi = []
        for n in panjang:
            isi.append(mentah[pos:pos + n]); pos += n
        teks_, deret, k = [], [], 0
        for _ in BAGIAN:
            teks_.append(isi[k]); k += 1
            d = {}
            for n in cls.DERET:
                d[n] = array.array(cls.JENIS[n])
                if len(isi[k]) % d[n].itemsize:
                    return None
                d[n].frombytes(isi[k]); k += 1
            # isinya utuh (crc32), tetapi bentuknya tetap dicocokkan: jumlah rekaman, ujung teks, dan ujung ruas
            n = len(d["mulai"])
            if not (n == len(d["ruas"]) == len(deret[0]["mulai"] if deret else d["mulai"]) and n
                    and d["mulai"][-1] == len(teks_[-1]) and d["ruas"][-1] == len(d["awal"])
                    and all(len(d[x]) == len(d["awal"]) for x in ("akhir", "h1", "h2"))):
                return None
            deret.append(d)
        return cls(teks_, deret)


def sidik(f: str | os.PathLike[str]) -> str:
    """sha256 berkas f (pages.jsonl.gz): isi .gz sama = isi kitab sama."""
    with open(f, "rb") as h:
        return hashlib.file_digest(h, "sha256").hexdigest()


def cache(folder: Path, sumber: str | None = None) -> Padat:
    """`Padat` kitab di `folder`; dibuat sekali kalau belum ada. sumber = `sidik` pages.jsonl.gz (dihitung kalau None).
    Berkas yang rusak, usang, atau tidak bisa ditulis tidak menghentikan apa pun: dihitung biasa."""
    f = folder / f"padat-{VERSI}.bin"
    sumber = sumber or sidik(folder / "pages.jsonl.gz")
    hasil = Padat.baca(f, sumber)
    if hasil is not None:
        return hasil
    hasil = Padat.buat(rekaman(folder / "pages.jsonl.gz"))
    try:
        if all(isinstance(x, array.array) for d in hasil.deret for x in d.values()):
            hasil.tulis(f, sumber)
        for lama in folder.glob("padat-*"):  # versi norma.py lama (juga bentuk lama .json.gz) tidak terpakai lagi
            if lama != f and not lama.name.endswith(".part"):
                lama.unlink()
    except OSError:
        pass
    return hasil
