# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pembantu bersama tes `.github/uji_*.py`: salinan mesin di TEMP, pintu pemakai (`bahts.py`), CLI dalam proses, dan ada-tidaknya Word."""
import contextlib, io, os, re, runpy, shutil, subprocess, sys, time
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parent.parent
# @data sampul terkecil yang membuat naskah uji jadi bahts sah di `cek`: sampul qism bawaan mewajibkan @judul (ditulis
# tiap tes) dan @nama; @nim «-» = tanpa nomor mahasiswa; @minimal_halaman: 0 = naskah uji yang pendek tanpa perhatian
# dan PERINGATAN jumlah halaman. Halaman PDF pertama hasil `rakit` = sampul; nomor tercetak ١ mulai halaman sesudahnya
SAMPUL_UJI = "@nama: اسم الطالب\n@nim: -\n@minimal_halaman: 0\n"


def salin_mesin(akar, kitab=(), huruf=True):
    """Salin `mesin/` (tanpa bahan sementara) dan kitab yang disebut ke `akar`; huruf=False melewatkan font mushaf
    (hanya `rakit` Word asli yang memakainya)."""
    abaikan = ("_tmp", "__pycache__") + (() if huruf else ("*.ttf",))
    shutil.copytree(REPO / "mesin", akar / "mesin", ignore=shutil.ignore_patterns(*abaikan))
    shutil.copy2(REPO / "requirements.txt", akar / "requirements.txt")  # patokan versi pustaka (dasar.versi_beda)
    for sid in kitab:
        shutil.copytree(REPO / "kitab" / str(sid), akar / "kitab" / str(sid))


def bahts(akar, *argumen, batas=None):
    """Jalankan `python mesin/bahts.py …` di `akar` seperti pemakai; keluaran dibaca sebagai UTF-8."""
    return subprocess.run([sys.executable, str(akar / "mesin" / "bahts.py"), *map(str, argumen)], cwd=akar,
                          capture_output=True, encoding="utf8", timeout=batas, env=dict(os.environ, PYTHONIOENCODING="utf8"))


def _proses():
    """{pid: (pid induk, nama kecil)} tiap proses hidup di komputer ini (zombie Linux = sudah mati)."""
    if os.name == "nt":
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | ForEach-Object "
                            "{ \"$($_.ProcessId) $($_.ParentProcessId) $($_.Name)\" }"],
                           capture_output=True, text=True, encoding="utf8", errors="replace", timeout=120)
        return {int(p): (int(q), n.lower()) for p, q, n in (b.split(" ", 2) for b in r.stdout.splitlines() if b.count(" ") >= 2)}
    hasil = {}
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            kepala, ekor = stat.read_text().rsplit(")", 1)
        except OSError:
            continue
        keadaan, induk = ekor.split()[:2]
        if keadaan != "Z":
            hasil[int(stat.parent.name)] = (int(induk), kepala.split("(", 1)[1].lower())
    return hasil


def bunuh_saat_browser(akar, *argumen, batas=300):
    """Jalankan `bahts.py …` di `akar`, tunggu sampai browser turunannya selesai menyala (proses browser sudah punya
    anak browser: membunuhnya selagi menyala meninggalkan mutex awal Chrome Windows yang membuat Chrome berikutnya
    gagal sekali «already running»), lalu bunuh paksa bahts.py (Windows
    TerminateProcess, POSIX SIGKILL: tanpa finally). Kembalikan turunan yang masih hidup 15 detik sesudahnya
    ({pid: nama}); yang tersisa dibunuh di sini, hanya PID turunan proses ini."""
    p = subprocess.Popen([sys.executable, str(akar / "mesin" / "bahts.py"), *map(str, argumen)], cwd=akar,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=dict(os.environ, PYTHONIOENCODING="utf8"))
    turunan, induk, akhir = {}, {}, time.monotonic() + batas
    browser = lambda q: re.search(r"chrom|msedge|headless_shell", turunan.get(q, ""))
    try:
        while not any(browser(q) and browser(induk[q]) for q in turunan):
            if p.poll() is not None or time.monotonic() > akhir:
                raise AssertionError(f"browser turunan `{' '.join(map(str, argumen))}` tidak terlihat (kode {p.returncode})")
            semua = _proses()
            baru = {p.pid}
            while baru:  # turunan bertingkat dari bahts.py
                baru = {q for q, (induk, _) in semua.items() if induk in baru | turunan.keys() and q not in turunan} - {p.pid}
                turunan.update({q: semua[q][1] for q in baru})
                induk.update({q: semua[q][0] for q in baru})
    finally:
        p.kill()
        p.wait()
    sisa, akhir = turunan, time.monotonic() + 15
    while sisa and time.monotonic() < akhir:
        semua = _proses()
        sisa = {q: n for q, n in turunan.items() if semua.get(q, (0, None))[1] == n}
    for q in sisa:
        subprocess.run(["taskkill", "/F", "/PID", str(q)] if os.name == "nt" else ["kill", "-9", str(q)],
                       capture_output=True)
    return sisa


def cli_dalam_proses(akar, *argumen):
    """Jalankan `mesin/bahts.py` di `akar` dalam proses Python ini (untuk tes yang mem-patch modul): (kode, stdout, stderr)."""
    class Keluaran(io.StringIO):
        def reconfigure(self, **kw):
            pass

    out, err = Keluaran(), Keluaran()
    skrip = Path(akar) / "mesin" / "bahts.py"
    with contextlib.chdir(akar), patch.object(sys, "argv", [str(skrip), *map(str, argumen)]), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            runpy.run_path(str(skrip), run_name="__main__")
            kode = 0
        except SystemExit as e:
            if e.code is None:
                kode = 0
            elif isinstance(e.code, int):
                kode = e.code
            else:
                kode = 1
                err.write(str(e.code) + "\n")
    return kode, out.getvalue(), err.getvalue()


def tanpa_word():
    """Alasan tes Word asli dilewati di komputer ini, atau "" kalau Windows + Microsoft Word ada."""
    if os.name != "nt":
        return "perlu Windows + Word asli"
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application\CLSID"):
            return ""
    except FileNotFoundError:
        return "Microsoft Word tidak terpasang"
