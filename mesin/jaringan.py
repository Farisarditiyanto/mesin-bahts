# SPDX-License-Identifier: AGPL-3.0-or-later
"""Transport unduhan kitab dan font: pengalihan aman, percobaan ulang, dan unduhan utuh."""
import concurrent.futures, functools, io, os, time, urllib.error, urllib.parse
from collections.abc import Callable, Iterable, Mapping
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any, TypeVar

from berkas import sementara

_K = TypeVar("_K")

UA = {"User-Agent": "curl/8"}
COBA = 3  # tiap kitab dicoba sebanyak ini kalau unduhannya putus
SEMENTARA = (500, 502, 503)  # jawaban HTTP sementara


# http.client dan urllib.request (±25 ms impor) dimuat saat dipakai: perintah tanpa internet (`cek`) tidak memakainya
@functools.cache
def _gagal_jaringan():
    """Unduhan yang putus/gagal di jaringan (bukan nomor kitab yang salah)."""
    import http.client
    return urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError


def __getattr__(nama):
    if nama == "GAGAL_JARINGAN":
        return _gagal_jaringan()
    raise AttributeError(f"module {__name__!r} has no attribute {nama!r}")


@functools.cache
def _urllib():
    """(urllib.request, penangan pengalihan aman)."""
    import urllib.request

    class AlihAman(urllib.request.HTTPRedirectHandler):
        """Kunci hanya ikut pengalihan di asal yang sama (protokol, nama host, dan port), dan hanya ke http/https."""
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if urllib.parse.urlsplit(newurl).scheme.lower() not in ("http", "https"):
                raise urllib.error.HTTPError(req.full_url, code, f"pengalihan ke skema tidak diizinkan: {newurl}", headers, fp)
            baru = super().redirect_request(req, fp, code, msg, headers, newurl)

            def asal(url):
                u = urllib.parse.urlsplit(url)
                port = u.port if u.port is not None else {"http": 80, "https": 443}.get(u.scheme)
                return u.scheme, u.hostname, port

            if baru is not None and asal(req.full_url) != asal(baru.full_url):
                baru.remove_header("Authorization")
            return baru

    return urllib.request, AlihAman


def buka(url: str, data: bytes | None = None, kepala: Mapping[str, str] = UA, waktu: float = 60) -> Any:
    """Satu pintu permintaan ke layanan luar (temukan, hadits, dirasat, font). Galat sementara (koneksi putus/direset,
    SSL terputus, waktu habis, HTTP 500/502/503) dicoba lagi sampai COBA kali dengan jeda 1, 2, 4 detik.
    Penolakan lain (4xx, 429 jatah habis, 504) langsung dilempar: artinya beda per layanan, pemanggil yang menjelaskan.
    Hanya http/https: alamat dari data layanan (mis. pdf_url OpenAlex) bisa saja file://, dan urllib membuka berkas lokal."""
    if urllib.parse.urlsplit(url).scheme.lower() not in ("http", "https"):
        raise ValueError(f"alamat bukan http/https, tidak dibuka: {url}")
    request, alih_aman = _urllib()
    pembuka = request.build_opener(alih_aman)
    for i in range(COBA):
        try:
            return pembuka.open(request.Request(url, data, kepala), timeout=waktu)
        except urllib.error.HTTPError as e:
            if e.code not in SEMENTARA or i == COBA - 1:
                raise
        except _gagal_jaringan():
            if i == COBA - 1:
                raise
        time.sleep(2 ** i)


def tulis_biner(jalur: str | os.PathLike[str]) -> io.BufferedWriter:
    """Penulis unduhan yang disimpan apa adanya (tanpa kompresi), untuk `unduh`."""
    return open(jalur, "wb")


def unduh(url: str, tujuan: Path, tulis: Callable[[Path], AbstractContextManager[Any]]) -> None:
    """Unduh ke nama sementara unik, lalu ganti tujuan kalau utuh; dua unduhan tidak berbagi penulisan.
    tulis(jalur) = penulis berkasnya (`tulis_biner`, atau yang mengompres)."""
    with sementara(tujuan) as part:
        n = 0
        with buka(url, waktu=120) as resp, tulis(part) as o:
            while chunk := resp.read(1 << 20):
                o.write(chunk); n += len(chunk)
            janji = resp.headers.get("Content-Length")
        if janji and int(janji) != n:
            raise ConnectionError(f"unduhan terpotong: {n} dari {janji} byte ({tujuan.name})")


def _unduh_satu(s: _K, ambil: Callable[[_K], object]) -> str | None:
    for coba in range(1, COBA + 1):
        try:
            ambil(s)
            return None
        except LookupError as e:  # nomornya salah: diulang pun sama
            print(f"{s}: {e}"); return str(s)
        except _gagal_jaringan() as e:
            tetap = isinstance(e, urllib.error.HTTPError) and 400 <= e.code < 500 and e.code != 429
            if tetap or coba == COBA:
                print(f"{s}: GAGAL mengunduh, cek internet lalu ulangi ({e!r})"); return str(s)
            print(f"{s}: unduhan putus ({e!r}); mencoba lagi ({coba + 1}/{COBA}) ...", flush=True)
            time.sleep(5 * coba)
    return str(s)


def unduh_kitab(nomor: Iterable[_K], ambil: Callable[[_K], object], pekerja: int = 4) -> list[str]:
    """Unduh tiap nomor (paralel bila > 1); ulangi kegagalan jaringan, bukan nomor salah atau penolakan HTTP tetap."""
    # Deduplikasi (jaga urutan): nomor ganda tidak boleh menulis ke folder kitab yang sama secara paralel.
    unik = list({str(s): s for s in nomor}.values())
    if len(unik) <= 1:
        return [g for s in unik if (g := _unduh_satu(s, ambil)) is not None]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(pekerja, len(unik))) as pool:
        hasil = list(pool.map(lambda s: _unduh_satu(s, ambil), unik))
    return [g for g in hasil if g is not None]
