# SPDX-License-Identifier: AGPL-3.0-or-later
"""Jalankan di komputer sendiri semua tes yang dijalankan CI (`.github/workflows/tes.yml`), lewat pytest + ruff + ty.

Tes non-Word berjalan paralel lewat pytest-xdist (`-n auto`), lalu tes Word COM berjalan serial (`-m word`).
`uji_halaman` memakai kitab CI secara tetap; `--penuh` secara eksplisit membandingkan seluruh pustaka lokal."""
from __future__ import annotations

import json, os, shutil, subprocess, sys, time
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent


def kitab_ci() -> list[int]:
    """Nomor kitab tes dari .github/kitab-ci.txt; dipakai tes.yml, tes halaman, dan salinan tes perintah."""
    teks = (AKAR / ".github" / "kitab-ci.txt").read_text(encoding="utf8")
    nomor = sorted({int(x) for b in teks.splitlines() if not b.strip().startswith("#") for x in b.split()})
    if not nomor:
        raise RuntimeError("Daftar kitab CI kosong di .github/kitab-ci.txt")
    return nomor


def _cek_mcp_sinkron() -> int:
    a = {k: v["url"] for k, v in json.loads((AKAR / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"].items()}
    b = {k: v["url"] for k, v in json.loads((AKAR / "opencode.json").read_text(encoding="utf-8"))["mcp"].items()}
    if a != b:
        print(f"GAGAL connector opencode.json != .mcp.json: {a} != {b}")
        return 1
    return 0


def _cek_ty() -> int:
    uvx = shutil.which("uvx") or "uvx"
    for plat in ("win32", "linux"):
        r = subprocess.run([uvx, "ty@1.2.0", "check", "--python", sys.executable, "--python-platform", plat], cwd=AKAR)
        if r.returncode:
            return r.returncode
    return 0


def _urai_ps1() -> int:
    skrip = (
        "$galat = $null; "
        "foreach ($f in Get-ChildItem mesin\\*.ps1) { "
        "[System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$null, [ref]$galat) | Out-Null; "
        "if ($galat) { $galat | ForEach-Object { \"$($f.Name) $($_.Extent.StartLineNumber): $($_.Message)\" }; exit 1 }; "
        "$b = [IO.File]::ReadAllBytes($f.FullName); "
        "if (($b | Where-Object { $_ -gt 127 }) -and -not ($b.Length -ge 3 -and $b[0] -eq 0xEF -and $b[1] -eq 0xBB -and $b[2] -eq 0xBF)) "
        "{ \"$($f.Name) berhuruf non-ASCII tanpa BOM\"; exit 1 } }"
    )
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", skrip], cwd=AKAR).returncode


def utama() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    os.environ["UJI_HALAMAN"] = "penuh" if "--penuh" in sys.argv[1:] else "ci"
    print(f"uji_halaman: mode {os.environ['UJI_HALAMAN']}", flush=True)
    uvx = shutil.which("uvx") or "uvx"
    langkah: list[tuple[str, list[str] | object, bool]] = [
        ("cek contoh", [sys.executable, "mesin/bahts.py", "cek", "contoh"], False),
        ("pytest (non-Word paralel)", [sys.executable, "-m", "pytest", "-m", "not word", "-n", "auto"], False),
        ("pytest (Word serial)", [sys.executable, "-m", "pytest", "-m", "word", "-n", "0"], False),
        ("connector opencode.json == .mcp.json", _cek_mcp_sinkron, False),
        ("ruff check", [uvx, "ruff@0.17.6", "check", "--no-cache", "."], False),
        ("ty check (win32 + linux)", _cek_ty, False),
        ("urai rakit.ps1 & BOM", _urai_ps1, True),
        ("startup rakit tidak menghentikan Word lain",
         ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(AKAR / ".github" / "uji_word_startup.ps1")], True),
    ]
    gagal = []
    for nama, aksi, win_only in langkah:
        if win_only and os.name != "nt":
            print(f"lewati (khusus Windows): {nama}")
            continue
        mulai = time.monotonic()
        kode = aksi() if callable(aksi) else subprocess.run(aksi, cwd=AKAR).returncode
        detik = time.monotonic() - mulai
        print(f"{'lolos' if kode == 0 else 'GAGAL'} ({detik:.0f} dtk): {nama}", flush=True)
        if kode:
            gagal.append(nama)
    print(f"uji semua: {len(gagal)} gagal" + (": " + "; ".join(gagal) if gagal else ""))
    sys.exit(1 if gagal else 0)


if __name__ == "__main__":
    utama()
