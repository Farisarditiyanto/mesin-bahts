# SPDX-License-Identifier: AGPL-3.0-or-later
"""Penulisan berkas utuh dan nilai turunan isi berkas yang diingat; tanpa layanan luar."""
import functools, json, mmap, os, sys, tempfile, threading, zlib
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar

_T = TypeVar("_T")


@functools.cache
def _win32():
    """(ctypes, msvcrt, FILE_BASIC_INFO, GetFileInformationByHandleEx), dimuat saat dipakai (ctypes ±6 ms impor)."""
    assert sys.platform == "win32"
    import ctypes, msvcrt
    from ctypes import wintypes

    class InfoDasar(ctypes.Structure):  # FILE_BASIC_INFO
        _fields_ = [("buat", ctypes.c_int64), ("akses", ctypes.c_int64), ("tulis", ctypes.c_int64),
                    ("ubah", ctypes.c_int64), ("atribut", wintypes.DWORD)]

    baca = ctypes.WinDLL("kernel32", use_last_error=True).GetFileInformationByHandleEx
    baca.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    return ctypes, msvcrt, InfoDasar, baca


def _waktu_ubah(fd: int) -> int:
    if sys.platform != "win32":
        return os.fstat(fd).st_ctime_ns
    ctypes, msvcrt, InfoDasar, baca = _win32()
    info = InfoDasar()
    if not baca(msvcrt.get_osfhandle(fd), 0, ctypes.byref(info), ctypes.sizeof(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    return info.ubah


def cap(f: str | os.PathLike[str], fd: int | None = None) -> list[int]:
    """(ukuran, mtime_ns, waktu ubah, nomor berkas) f. Waktu ubah = ChangeTime NTFS / st_ctime POSIX: ikut berubah tiap isi
    ditulis dan tidak bisa disetel `os.utime`, jadi isi yang diganti lalu mtime-nya dikembalikan tetap terlihat berubah.
    (`os.stat().st_ctime` Windows = waktu dibuat, tidak berubah saat ditulis.) fd = berkas f yang sudah terbuka."""
    if fd is not None:
        st = os.fstat(fd)
        return [st.st_size, st.st_mtime_ns, _waktu_ubah(fd), st.st_ino]
    fd = os.open(f, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    try:
        return cap(f, fd)
    finally:
        os.close(fd)


INGATAN = "sidik.json"  # di folder berkas yang nilainya diingat


def diingat(f: str | os.PathLike[str], hitung: Callable[[Path], _T], tulis: bool = True, fd: int | None = None) -> _T:
    """hitung(f) (mis. sha256 isi f), diingat di `INGATAN` folder f bersama `cap(f)`: selama cap-nya sama, isi f tidak
    dibaca lagi (pustaka kitab 5 GB dibaca ulang tiap `cari semua` hanya untuk memastikan isinya belum berubah).
    tulis=False: hanya membaca ingatan (perintah baca-saja). fd = f yang sudah terbuka dan dibaca `hitung` (cap-nya dari
    pegangan itu, bukan dari jalur yang bisa sudah menunjuk berkas pengganti). Ingatan yang rusak atau tidak bisa ditulis
    = dihitung biasa."""
    f = Path(f)
    ingatan = f.parent / INGATAN
    kini = cap(f, fd)
    try:
        semua = json.loads(ingatan.read_bytes())
        lama = semua.get(f.name) if isinstance(semua, dict) else None
        if isinstance(lama, list) and len(lama) == 5 and lama[:4] == kini:
            return lama[4]
    except (OSError, ValueError):
        semua = None
    nilai = hitung(f)
    if tulis and cap(f, fd) == kini:  # berubah selagi dihitung = nilainya belum tentu milik isi yang sekarang
        semua = semua if isinstance(semua, dict) else {}
        semua[f.name] = kini + [nilai]
        try:
            with sementara(ingatan) as part:
                part.write_text(json.dumps(semua), encoding="utf8")
        except OSError:
            pass
    return nilai


_UMASK_KUNCI = threading.Lock()


@contextmanager
def sementara(tujuan: str | os.PathLike[str]) -> Generator[Path]:
    """Tulis ke nama unik pada volume tujuan; ganti tujuan hanya sesudah penulis selesai."""
    tujuan = Path(tujuan)
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    fd, nama = tempfile.mkstemp(dir=tujuan.parent, prefix=tujuan.name + ".", suffix=".part")
    # mkstemp membuat berkas 0600; tanpa ini kitab, cache, dan PDF hasil di Linux/macOS hanya terbaca pemiliknya
    # (berkas biasa = 0666 dikurangi umask, seperti open()). Windows tidak memakai bit ini.
    if os.name != "nt":
        # os.umask bersifat global satu proses: kunci agar unduhan paralel tidak merusak umask menjadi 0.
        with _UMASK_KUNCI:
            umask = os.umask(0); os.umask(umask)
        os.fchmod(fd, 0o666 & ~umask)
    os.close(fd)
    part = Path(nama)
    try:
        yield part
        part.replace(tujuan)
    finally:
        part.unlink(missing_ok=True)


def tutup_biner(mentah: bytes | mmap.mmap | None) -> None:
    """Lepas peta berkas (mmap) yang tidak dipakai: di Windows berkas yang masih dipetakan tidak bisa diganti."""
    if isinstance(mentah, mmap.mmap):
        mentah.close()


def baca_biner(
    f: str | os.PathLike[str], n_bagian: int, *, peta: bool = False, tulis: bool = True, **syarat: Any
) -> tuple[dict[str, Any], bytes | mmap.mmap, int, list[int]] | None:
    """(kepala, isi, awal isi sesudah baris kepala, panjang tiap potongan) berkas biner bercrc32, atau None kalau rusak/usang.
    peta=True: isinya dipetakan (mmap), bukan disalin, dan crc32 yang cocok diingat per `cap` (`diingat`)."""
    mentah = None
    try:
        with open(f, "rb") as h:
            mentah = mmap.mmap(h.fileno(), 0, access=mmap.ACCESS_READ) if peta else h.read()
            nl = mentah.find(b"\n", 0, 1 << 16)
            if nl < 0:
                return tutup_biner(mentah)
            kepala = json.loads(mentah[:nl])
            if not isinstance(kepala, dict):
                return tutup_biner(mentah)
            panjang = kepala.get("panjang")
            if (any(kepala.get(k) != v for k, v in syarat.items())
                    or type(panjang) is not list or len(panjang) != n_bagian
                    or not all(type(n) is int and n >= 0 for n in panjang)):
                return tutup_biner(mentah)
            awal = nl + 1
            if len(mentah) - awal != sum(panjang):
                return tutup_biner(mentah)
            crc = lambda _: zlib.crc32(memoryview(mentah)[awal:])
            if (diingat(f, crc, tulis=tulis, fd=h.fileno()) if peta else crc(f)) != kepala.get("crc32"):
                return tutup_biner(mentah)
        return kepala, mentah, awal, panjang
    except (OSError, ValueError, TypeError):
        return tutup_biner(mentah)


def tulis_biner(f: str | os.PathLike[str], kepala: Mapping[str, Any], isi: Sequence[bytes]) -> None:
    """Simpan berkas biner terverifikasi (satu baris kepala JSON + panjang + crc32, lalu potongan `isi`) secara atomik."""
    crc = 0
    for x in isi:
        crc = zlib.crc32(x, crc)
    lengkap = {**kepala, "panjang": [len(x) for x in isi], "crc32": crc}
    with sementara(f) as part:
        with open(part, "wb") as h:
            h.write(json.dumps(lengkap, separators=(",", ":")).encode() + b"\n")
            h.writelines(isi)


PNG_AKHIR = b"\x00\x00\x00\x00IEND\xaeB`\x82"  # potongan IEND: penutup tiap PNG utuh


def ukuran_gambar(p: Path) -> tuple[int, int] | None:
    """(lebar, tinggi) piksel PNG/JPEG dari kepala berkasnya; None kalau bukan gambar yang terbaca, berdimensi nol,
    atau terpotong (PNG tanpa potongan IEND, JPEG tanpa penanda akhir FFD9 sesudah kepalanya)."""
    data = p.read_bytes()
    ukuran: tuple[int, int] | None = None
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" and PNG_AKHIR in data[33:]:
        ukuran = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    elif data[:2] == b"\xff\xd8":
        i = 2
        while i < len(data) and data[i] == 0xFF:
            while i < len(data) and data[i] == 0xFF:
                i += 1
            if i >= len(data):
                break
            tanda = data[i]
            if tanda in (0x00, 0xD9):
                break
            if tanda == 0x01 or 0xD0 <= tanda <= 0xD8:
                i += 1
                continue
            if i + 3 > len(data):
                break
            panjang = int.from_bytes(data[i + 1:i + 3], "big")
            if panjang < 2 or i + 1 + panjang > len(data):
                break
            if 0xC0 <= tanda <= 0xCF and tanda not in (0xC4, 0xC8, 0xCC):
                if panjang >= 7 and data.rfind(b"\xff\xd9") >= i + 1 + panjang:
                    ukuran = int.from_bytes(data[i + 6:i + 8], "big"), int.from_bytes(data[i + 4:i + 6], "big")
                break
            i += 1 + panjang
    return ukuran if ukuran and all(ukuran) else None
