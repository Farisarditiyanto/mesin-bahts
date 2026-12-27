# SPDX-License-Identifier: AGPL-3.0-or-later
"""Konstanta dan alat kecil yang dipakai lebih dari satu bagian `cek`: letak mesin, nama surat, pola angka, pola
kutipan, pesan GAGAL bersama, dan TandaRusak (salah tulis naskah, bukan galat mesin)."""
import functools, json, lzma, os, re, shutil, struct, sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
SURAH = json.loads((HERE / "nama_surah.json").read_text(encoding="utf8"))


@functools.cache
def mushaf() -> dict[str, str]:
    """{«surat:ayat»: teks ayat} (riwayat Hafs), urut mushaf; dibaca saat pertama dipakai."""
    with lzma.open(HERE / "quran_hafs_v22.txt.xz", "rt", encoding="utf8") as f:
        return dict(baris.rstrip("\n").split("\t", 1) for baris in f if baris.strip())


@functools.cache
def profil_format() -> dict[str, Any]:
    """Profil bentuk halaman dari format.json (dipilih @format di naskah); dibaca sekali saat pertama dipakai."""
    return json.loads((HERE / "format.json").read_text(encoding="utf8"))


def teks_tanda() -> str:
    """Daftar tanda naskah: dibaca langsung dari dok/tanda.md + format.json tanpa memuat `olah` dan `rapidfuzz`."""
    dok = HERE.parent / "dok" / "tanda.md"
    format_ = profil_format()
    tanda_fmt = "Profil @format (mesin/format.json; bawaan imam_ayat16, kerangka bahts baru baku):\n" + "\n".join(
        f"  {nama:<24}{p['huruf']}, matan {p['matan']}, catatan {p['catatan']}, ayat {p.get('ayat', p['matan'])}, "
        f"judul {p['judul']}, spasi {p.get('spasi', 1)}, "
        f"{'ulang/hal' if p['catatan_ulang_tiap_halaman'] else 'bersambung'}"
        for nama, p in format_.items()
    )
    return (dok.read_text(encoding="utf8").rstrip() if dok.is_file() else "") + "\n\n" + tanda_fmt


DIGIT = re.compile(r"\d+")
RENTANG_ANGKA = re.compile(r"(\d+)(?:-(\d+))?")
ARAB = re.compile(r"[\u0600-\u06ff]")
REF_PDF = re.compile(r"(\d+)\s+\d+\s+R")


@functools.cache
def galat_pdf() -> tuple[type[BaseException], ...]:
    """Tuple eksepsi yang diharapkan saat membaca/memperbaiki PDF rusak lewat PyMuPDF."""
    dasar_err: list[type[BaseException]] = [
        OSError, RuntimeError, ValueError, IndexError, struct.error, UnicodeError,
    ]
    try:
        import pymupdf
        fz = getattr(getattr(pymupdf, "mupdf", None), "FzErrorBase", None)
        if isinstance(fz, type) and issubclass(fz, BaseException):
            dasar_err.insert(0, fz)
    except ImportError:
        pass
    return tuple(dasar_err)


# Pemisah judul utama dan sub-judul sampul «… - …» (dipakai `baru` dan `olah.rencana_cetak`)
SUBJUDUL = re.compile(r"^(.+?)\s+[-–—]\s*(.+)$")
# Ligatur hormat Unicode 14 (﵀-﵏ ﷾ ﷿) tidak ada di huruf cetak (Traditional Arabic, Sakkal Majalla, Arial): kotak kosong di
# Word/PDF. Teks yang dicetak (`rakit`) memakai kalimatnya; `cek` membuangnya (norma.LIGATUR_HORMAT, HORMAT)
HORMAT_CETAK = str.maketrans({
    "﵀": "رحمه الله", "﵁": "رضي الله عنه", "﵂": "رضي الله عنها", "﵃": "رضي الله عنهم",
    "﵄": "رضي الله عنهما", "﵅": "رضي الله عنهن", "﵆": "صلى الله عليه وآله", "﵇": "عليه السلام",
    "﵈": "عليهم السلام", "﵉": "عليهما السلام", "﵊": "عليه الصلاة والسلام", "﵋": "قدس سره",
    "﵌": "صلى الله عليه وآله وسلم", "﵍": "عليها السلام", "﵎": "تبارك وتعالى", "﵏": "رحمهم الله",
    "﷾": "سبحانه وتعالى", "﷿": "عز وجل"})


class TandaRusak(ValueError):
    """Tanda naskah yang salah tulis; pesannya untuk pemakai. ValueError lain dari dalam mesin = GALAT MESIN: tanpa
    pembeda ini, galat mesin di baris jebakan «#S GAGAL» terhitung sebagai galat yang diharapkan dan tidak ketahuan."""


class GalatShamela(LookupError):
    """Bahan atau katalog Shamela tidak tersedia/tidak sah; diterjemahkan ke `sys.exit` di batas CLI `bahts.py`."""


# Tanda dan @data naskah kitab/muqarrar yang sudah tidak ada: GAGAL dengan jalan keluarnya, bukan «data tidak dikenal»,
# «judul harus …», atau teks biasa yang tercetak apa adanya. Kunci = bentuk tulisnya di naskah.
MUQARRAR = "mesin ini khusus bahts; naskah kitab/muqarrar dirakit dengan versi mesin b4dbc50 (atau rilis v14.0.0)"
DICABUT = {"@bentuk": MUQARRAR, "@rumuz": MUQARRAR, "@warna": MUQARRAR,
           "((…))": MUQARRAR + "; kutipan di bahts ditulis \"…\" atau «…»"}


_TOKEN_CATATAN = re.compile(r"\[\^|<<|[\[\]]")
_DAFTAR_PISAH = re.compile(r"[,، ]+")
_ANZ_BERSIH = re.compile(r"[ً-ْ\s:]")


def akhir_catatan(teks: str, i: int) -> int:
    """Letak «]» penutup catatan kaki yang isinya mulai di teks[i] (sesudah «[^»). Isi bukti <<…>> dilewati
    (potongannya boleh memuat «]»), dan kurung siku biasa di dalamnya («[هكذا]», kata pembetul) berpasangan, jadi
    tidak menutup catatan kakinya."""
    dalam, ada, pos = 0, False, i
    sebab = lambda: (" (kurung siku [ di dalamnya berpasangan dengan ] sesudahnya: tutup tiap [ dengan ], lalu catatan "
                     "kakinya)" if ada else "")
    while (m := _TOKEN_CATATAN.search(teks, pos)) is not None:
        tok = m.group()
        if tok == "[^":
            raise TandaRusak("catatan kaki tidak boleh di dalam catatan kaki: tutup yang pertama dengan ] dulu" + sebab())
        if tok == "<<":
            tutup = teks.find(">>", m.end())
            if tutup < 0:
                raise TandaRusak("bukti << di catatan kaki tidak ditutup dengan >>")
            pos = tutup + 2
            continue
        if tok == "[":
            dalam, ada = dalam + 1, True
        else:
            if not dalam:
                return m.start()
            dalam -= 1
        pos = m.end()
    raise TandaRusak("catatan kaki [^ tidak ditutup dengan ]" + sebab())


def tanpa_catatan(teks: str) -> str:
    """Teks tanpa catatan kaki [^…], dibaca seperti `akhir_catatan`. Catatan kaki yang rusak (sudah GAGAL di
    pengurai) dibuang sampai akhir baris."""
    hasil, i = [], 0
    while (awal := teks.find("[^", i)) >= 0:
        hasil.append(teks[i:awal])
        try:
            i = akhir_catatan(teks, awal + 2) + 1
        except TandaRusak:
            return "".join(hasil)
    return "".join(hasil) + teks[i:]


AD = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
ARAH = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
MERUJUK_KATA = "[أا]نظر|ينظر|ي?راجع"  # tanda nukilan makna di catatan kaki (أبو سليمان، كتابة البحث العلمي، ص114)
MERUJUK_AWAL = re.compile(rf"^(?:{MERUJUK_KATA})(?![ء-ي])")
# @tanpa: anzhur: kata MERUJUK_KATA di awal catatan kaki, sesudah «؛»/titik, atau «، و…» tidak dicetak; pemisah dan
# spasinya tetap. Rujukan silang «انظر: ص{P:…}» tetap: tanpa kata itu nomor halamannya tidak terbaca sebagai rujukan
TANPA_ANZHUR = re.compile(rf"(?P<pra>^\s*|[؛.]\s*|،\s*(?=و))و?(?:{MERUJUK_KATA})\s*:(?!\s*ص\s*\{{P:)\s*")
# @anzhur: kata itu di tempat yang sama (rujukan silang ikut) dicetak dengan kata pilihan; «و» di depannya tetap
GANTI_ANZHUR = re.compile(rf"(?P<pra>^\s*|[؛.]\s*|،\s*(?=و))(?P<wa>و?)(?:{MERUJUK_KATA})(?=\s*:)")


def daftar(meta: Mapping[str, Any], kunci: str) -> list[str]:
    """Butir @kunci yang nilainya daftar («ayat, hadits»: dipisah koma atau spasi)."""
    return [t for t in _DAFTAR_PISAH.split(meta.get(kunci, "")) if t]


ANZHUR = ("انظر", "ينظر", "راجع")  # nilai @anzhur: kata nukilan makna yang dicetak di catatan kaki


def baca_anzhur(nilai: str) -> str:
    """Nilai @anzhur seperti ditulis («ينظرُ:») -> bentuk yang dicocokkan dengan ANZHUR."""
    return _ANZ_BERSIH.sub("", nilai)


def anzhur_cetak(meta: Mapping[str, Any]) -> str | None:
    """Kata MERUJUK_KATA yang dicetak di catatan kaki: "" = tidak dicetak (@tanpa: anzhur), kata ANZHUR (@anzhur), atau
    None = dicetak seperti ditulis naskah (tanpa keduanya, atau @anzhur yang tidak dikenal: GAGAL di `cek`)."""
    if "anzhur" in daftar(meta, "tanpa"):
        return ""
    kata = baca_anzhur(meta.get("anzhur", ""))
    return kata if kata in ANZHUR else None


TAKHRIJ_AWAL = re.compile(r"\s*و?(?:أخرج|رواه)")  # catatan kaki takhrij: «أخرجه …», «رواه …»
BUKAN_RUJUKAN = ("سورة", "سبق تخريجه")
TINGKAT_JUDUL = {"K": 0, "F": 0, "R": 0, "B": 1, "M": 2, "S": 3}
JUDUL_BAB = ("K", "F")  # judul tingkat teratas isi (مقدمة/خاتمة, فصل): selalu mulai halaman baru
JUDUL_FIHRIS = (*JUDUL_BAB, "B", "M")  # judul tengah, masuk فهرس الموضوعات; #S (sub-judul kanan) tidak
JUDUL_ISI = (*JUDUL_FIHRIS, "S")  # tiap judul bagian isi; #R (المصادر) bukan isi
BATAS_BAB = (*JUDUL_BAB, "R")  # yang menutup isi satu bab: bab berikutnya atau المصادر
MULAKHAS = re.compile(r"^(?:ال)?ملخص")  # judul #K الملخص (tanpa harakat)
MULAKHAS_ASING = re.compile(r"ال[أا]جنبي[ةه]|ال[إا]نجليزي[ةه]")  # الملخص bahasa asing
ANGKA_LATIN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "0123456789" * 2)
KUTIPAN_MIN = 6  # huruf (bentuk `padat`) paling sedikit tiap bagian kutipan yang dicek
POTONGAN_MIN = 7  # huruf paling sedikit potongan sendiri <<sid|juz|hal|potongan>> (potongan sah terpendek di bahts nyata: 7)
# pengganti {Q:s:a} di tengah kutipan («﴿s:a﴾», «﴿s:a:i-j﴾»: penanda_ayat; ﴿﴾ yang diketik = ayat tanpa nomor): kutipannya
# dicek per bagian, dan celah di kitab di antara bagiannya harus memang ayat, sama dengan ayat yang tercetak
AYAT_DI_KUTIPAN = re.compile(r"﴿(?:[0-9]+:[0-9]+(?:-[0-9]+)?(?::[0-9]+-[0-9]+)?)?﴾")  # bukan «﴿٢٨﴾» yang diketik penulis
DIPOTONG = re.compile(r"\.{2,}|…")  # potongan oleh penulis: yang dilompati tidak dicek mesin, jadi selalu perhatian
ELIPSIS = re.compile(f"{DIPOTONG.pattern}|{AYAT_DI_KUTIPAN.pattern}")  # pemisah bagian kutipan: tiap bagiannya dicek, berurutan
AYAT_KITAB = re.compile(r"﴿[^﴾]*﴾|\{[^{}]*\}")  # ayat bertanda di teks kitab Shamela
RUJUKAN_AYAT = re.compile(r"\[(?=[^\[\]\n¬]{1,50}\])[^\[\]\n¬]*[ء-ي][^\[\]\n¬]*[0-9٠-٩][^\[\]\n¬]*\]")  # «[التكوير:٢٨]», «[آل عمران ١٥٢]»
LUAR = "luar"  # <<luar>>: sumbernya bukan kitab Shamela (jurnal, PDF penelitian, kamus); tidak bisa dicek mesin
TIDAK_KETEMU = "teks TIDAK KETEMU di kitab {}"
RENTANG_MAKS = 50  # halaman paling banyak satu bukti (dan satu rentang tercetak)
HALAMAN_MAKS = 20  # halaman paling banyak sekali panggil `halaman` dan `takhrij`
HURUF_LATIN = "A-Za-zÀ-ɏḀ-ỿ"  # huruf Latin, juga transliterasi (ā ī ū ḥ)
QAUL = re.compile(r"(?:^|\s)[وف]?(?:قال|قالت|يقول|تقول)(?:\s+[^\s:]+){0,4}\s*:?\s*$")  # pengantar nukilan «قال الشيخ:»


def ekor(isi: str, *, rapat: bool = False, lebar: int = 45, apa: str = "fn") -> str:
    """Ekor pesan `cek`: catatan kaki (apa="fn") atau tempat lain mana yang dimaksud, yaitu awal teksnya.
    Spasi di depan «||» (rapat = satu, selain itu dua) dan lebar potongannya berbeda-beda antarpesan dan sengaja
    dibiarkan begitu: kode «terima» di riset.txt pemakai = sidik kalimat pesan, jadi menyeragamkannya membasikan semuanya."""
    return f"{' ' if rapat else '  '}|| {apa}: {isi[:lebar]}"


def judul_baris(baris: str, tanda: Iterable[str]) -> bool:
    """Baris naskah mentah itu judul bertanda salah satu `tanda` («#F الفصل…» untuk "F")."""
    return bool(re.match(rf"#[{''.join(tanda)}]\s", baris))


def angka(x: str | int) -> int | str:
    """Juz atau halaman yang diketik pemakai: «05» dan «٥» = 5 (int() membaca angka Arab ٠-٩ juga); bukan angka = apa adanya."""
    return int(x) if str(x).isdecimal() else x


def versi_beda() -> dict[str, tuple[str, str]]:
    """{nama pustaka (huruf kecil): (versi yang dipatok, versi terpasang)} untuk tiap pustaka yang dipatok «==» di
    requirements.txt tetapi terpasang versi lain."""
    from importlib import metadata
    berkas = HERE.parent / "requirements.txt"
    if not berkas.is_file():
        return {}
    beda = {}
    for baris in berkas.read_text(encoding="utf8").splitlines():
        m = re.fullmatch(r"\s*([A-Za-z0-9_.-]+)\s*==\s*(\S+)\s*", baris.split("#")[0])
        if not m:
            continue
        try:
            ada = metadata.version(m[1])
        except metadata.PackageNotFoundError:
            continue
        if ada != m[2]:
            beda[m[1].lower()] = (m[2], ada)
    return beda


def perintah(argumen: str) -> str:
    """Perintah mesin yang bisa ditempel apa adanya: jalur lengkap kalau dijalankan dari folder lain, Python yang sedang dipakai.
    Semua pesan yang menyuruh menjalankan perintah memakai ini (bahts, shamela, olah)."""
    return f"{_awal_perintah()} {argumen}".rstrip()


@functools.cache
def _awal_perintah() -> str:
    """Python dan jalur bahts.py `perintah`: tetap selama satu proses (mesin tidak pindah folder), padahal mencarinya
    menyisir seluruh PATH (`shutil.which`) dan satu `cek` mencetak puluhan perintah."""
    py = "python"
    w = shutil.which("python")
    try:
        if not (w and os.path.samefile(w, sys.executable)):
            py = f'"{sys.executable}"'
    except OSError:
        py = f'"{sys.executable}"'
    try:
        disini = Path.cwd().resolve() == HERE.parent.resolve()
    except OSError:
        disini = False
    skrip = "mesin/bahts.py" if disini else f'"{HERE / "bahts.py"}"'
    return f"{py} {skrip}"
