# SPDX-License-Identifier: AGPL-3.0-or-later
"""Perender luar (npx -> node -> Chrome) sebagai satu pohon proses yang mati bersama: saat selesai, kehabisan waktu,
galat, atau Python ini sendiri dibunuh. `subprocess.run(timeout=…)` hanya membunuh anak langsung (npx); node dan
Chrome di bawahnya tetap hidup sebagai yatim dan bisa menahan RAM berGB sampai komputer dinyalakan ulang.

Windows: anak dibuat tertahan (CREATE_SUSPENDED), dimasukkan ke Job Object ber-KILL_ON_JOB_CLOSE, baru dilepas, jadi
tiap cucunya ikut job sejak lahir; handle job hanya dipegang Python ini, jadi tertutup (dan semua isinya mati) juga
saat Python dibunuh paksa. POSIX: anak dijalankan penjaga (berkas ini sebagai skrip, `_jaga`) di grup proses sendiri;
penjaga membaca pipa yang ujung tulisnya hanya dipegang Python ini, dan pipa itu tertutup (EOF) juga saat Python
dibunuh SIGKILL: penjaga lalu membunuh grup itu dan tiap turunannya."""
import os, subprocess, sys

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.CreateJobObjectW.restype = wintypes.HANDLE
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    _k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    _k32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    _k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _ntdll = ctypes.WinDLL("ntdll")
    _ntdll.NtResumeProcess.argtypes = (wintypes.HANDLE,)

    class _Batas(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION; yang diisi hanya LimitFlags
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD),
                    ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    def _cek(hasil):
        if not hasil:
            raise ctypes.WinError(ctypes.get_last_error())
        return hasil

    def _mulai(argv, kw):
        """Popen yang seluruh pohonnya di job baru; kembalikan (proses, pembunuh pohon)."""
        job = _cek(_k32.CreateJobObjectW(None, None))
        try:
            batas = _Batas(LimitFlags=0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            _cek(_k32.SetInformationJobObject(job, 9, ctypes.byref(batas), ctypes.sizeof(batas)))  # ExtendedLimitInformation
            p = subprocess.Popen(argv, creationflags=0x4, **kw)  # CREATE_SUSPENDED
        except BaseException:
            _k32.CloseHandle(job)
            raise
        h = _k32.OpenProcess(0x0100 | 0x0800 | 0x0001, False, p.pid)  # SET_QUOTA | SUSPEND_RESUME | TERMINATE
        try:
            _cek(h and _k32.AssignProcessToJobObject(job, h))
            if status := _ntdll.NtResumeProcess(h):
                raise OSError(f"NtResumeProcess gagal (NTSTATUS {status & 0xFFFFFFFF:#x})")
        except BaseException:
            p.kill()
            _k32.CloseHandle(job)
            raise
        finally:
            if h:
                _k32.CloseHandle(h)

        def bunuh():
            nonlocal job
            if job:
                _k32.TerminateJobObject(job, 1)
                _k32.CloseHandle(job)
                job = None
        return p, bunuh
else:
    import signal

    def _mulai(argv, kw):
        """Penjaga (berkas ini sebagai skrip) yang menjalankan argv; kembalikan (penjaga, pembunuh pohon)."""
        baca, tulis = os.pipe()  # tidak diwariskan (PEP 446): hanya Python ini yang memegang ujung tulisnya
        try:
            p = subprocess.Popen([sys.executable, "-I", __file__, *argv], stdin=baca, **kw)
        except BaseException:
            os.close(tulis)
            raise
        finally:
            os.close(baca)

        def bunuh():
            nonlocal tulis
            if tulis is not None:
                os.close(tulis)
                tulis = None
        return p, bunuh

    def _turunan():
        """PID turunan proses ini yang masih hidup (Linux /proc; sistem lain: kosong)."""
        anak = {}  # {pid induk: [(pid, zombie?)]}; zombie tetap dilewati: anaknya belum pindah ke penjaga
        for nama in os.listdir("/proc") if os.path.isdir("/proc") else ():
            if not nama.isdigit():
                continue
            try:
                with open(f"/proc/{nama}/stat") as f:
                    keadaan, induk = f.read().rsplit(")", 1)[1].split()[:2]
            except (OSError, IndexError, ValueError):
                continue
            anak.setdefault(int(induk), []).append((int(nama), keadaan == "Z"))
        hasil, antre = [], [os.getpid()]
        while antre:
            for pid, zombie in anak.get(antre.pop(), []):
                antre.append(pid)
                if not zombie:
                    hasil.append(pid)
        return hasil

    def _jaga(argv):
        """Jalankan argv di grup proses baru; bunuh seluruh pohonnya saat argv keluar atau stdin EOF (pemanggil selesai
        atau mati). Penjaga = subreaper (Linux): cucu yang induknya mati pindah ke penjaga, bukan ke init, jadi Chrome
        yang dibuat puppeteer di sesi sendiri (`detached`) tetap terjangkau walau di luar grup."""
        import ctypes, threading
        try:
            ctypes.CDLL(None).prctl(36, 1, 0, 0, 0)  # PR_SET_CHILD_SUBREAPER
        except (OSError, AttributeError):
            pass
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, process_group=0)

        def bunuh():
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            while sisa := _turunan():
                for q in sisa:
                    try:
                        os.kill(q, signal.SIGKILL)
                    except OSError:
                        pass
                try:
                    while os.waitpid(-1, os.WNOHANG)[0]:
                        pass
                except ChildProcessError:
                    pass

        def tunggu_eof():
            while os.read(0, 4096):
                pass
            bunuh()
            os._exit(137)
        threading.Thread(target=tunggu_eof, daemon=True).start()
        kode = p.wait()
        bunuh()
        sys.exit(kode & 255)


def jalankan(argv, batas, **kw):
    """`subprocess.run(argv, capture_output=True, timeout=batas, **kw)` yang membunuh seluruh pohon prosesnya saat
    kembali, saat kehabisan waktu (TimeoutExpired), saat galat, dan saat Python ini dibunuh."""
    p, bunuh = _mulai(argv, {**kw, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE})
    try:
        keluar, galat = p.communicate(timeout=batas)
    except BaseException:
        bunuh()
        p.communicate()  # tuai proses dan tutup pipanya; pohonnya sudah mati, jadi tidak menunggu lama
        raise
    bunuh()  # sisa cucu yang masih hidup sesudah anaknya keluar
    return subprocess.CompletedProcess(argv, p.returncode, keluar, galat)


if __name__ == "__main__" and sys.platform != "win32":
    _jaga(sys.argv[1:])
