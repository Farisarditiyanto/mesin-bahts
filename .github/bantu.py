# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pembantu bersama tes `.github/uji_*.py`: salinan mesin di TEMP, pintu pemakai (`bahts.py`), CLI dalam proses, dan ada-tidaknya Word."""
import contextlib, hashlib, io, os, runpy, shutil, subprocess, sys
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


def bahts(akar, *argumen, batas=None, env=None):
    """Jalankan `python mesin/bahts.py …` di `akar` seperti pemakai; keluaran dibaca sebagai UTF-8."""
    lingk = dict(os.environ if env is None else env, PYTHONIOENCODING="utf8")
    return subprocess.run([sys.executable, str(akar / "mesin" / "bahts.py"), *map(str, argumen)], cwd=akar,
                          capture_output=True, encoding="utf8", timeout=batas, env=lingk)


def alamat_bahan(akar, folder):
    """Alamat bahan JSON di `akar/mesin/_tmp/` untuk `folder` (sama persis dengan rencana.alamat_bahan)."""
    kunci = os.path.normcase(str(Path(folder).resolve()))
    return Path(akar) / "mesin" / "_tmp" / (hashlib.sha256(kunci.encode("utf8")).hexdigest() + ".json")


def cli_dalam_proses(akar, *argumen):
    """Jalankan `mesin/bahts.py` di `akar` dalam proses Python ini (untuk tes yang mem-patch modul): (kode, stdout, stderr)."""
    class Keluaran(io.StringIO):
        def reconfigure(self, **kw):
            pass

    out, err = Keluaran(), Keluaran()
    mesin_path = (Path(akar) / "mesin").resolve()
    mesin = str(mesin_path)
    skrip = Path(akar) / "mesin" / "bahts.py"
    jalur = [mesin, *[p for p in sys.path if p != mesin]]
    nama_mesin = frozenset(p.stem for p in (REPO / "mesin").glob("*.py"))
    disimpan = {}
    for nm in list(sys.modules):
        if nm in nama_mesin:
            f_mod = getattr(sys.modules[nm], "__file__", None)
            if f_mod and not Path(f_mod).resolve().is_relative_to(mesin_path):
                disimpan[nm] = sys.modules.pop(nm)
    try:
        with contextlib.chdir(akar), patch.object(sys, "path", jalur), \
                patch.object(sys, "argv", [str(skrip), *map(str, argumen)]), \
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
    finally:
        for nm in list(sys.modules):
            if nm in nama_mesin and nm in disimpan:
                sys.modules[nm] = disimpan[nm]
        for nm, mod in disimpan.items():
            sys.modules.setdefault(nm, mod)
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
