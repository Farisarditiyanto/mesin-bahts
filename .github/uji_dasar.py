# SPDX-License-Identifier: AGPL-3.0-or-later
"""Penjaga dasar mesin: graf impor bebas siklus di mesin/*.py, dan semua mesin/*.ps1 non-ASCII ber-UTF-8 BOM."""
import ast
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
MESIN = AKAR / "mesin"


def cek_impor_tanpa_siklus(folder_mesin=MESIN):
    berkas = {p.stem: p for p in sorted(folder_mesin.glob("*.py"))}
    graf = {m: set() for m in berkas}
    for m, p in berkas.items():
        pohon = ast.parse(p.read_text(encoding="utf-8"), str(p))
        for simpul in ast.walk(pohon):
            if isinstance(simpul, ast.Import):
                for a in simpul.names:
                    tujuan = a.name.split(".")[0]
                    if tujuan in berkas and tujuan != m:
                        graf[m].add(tujuan)
            elif isinstance(simpul, ast.ImportFrom) and simpul.module:
                tujuan = simpul.module.split(".")[0]
                if tujuan in berkas and tujuan != m:
                    graf[m].add(tujuan)
    warna = {m: 0 for m in graf}
    siklus = []

    def dfs(u, jalur):
        warna[u] = 1
        for v in sorted(graf[u]):
            if warna[v] == 1:
                siklus.append(" -> ".join(jalur[jalur.index(v):] + [v]))
            elif warna[v] == 0:
                dfs(v, jalur + [v])
        warna[u] = 2

    for m in sorted(graf):
        if warna[m] == 0:
            dfs(m, [m])
    assert not siklus, "Siklus impor antar-modul mesin: " + "; ".join(siklus)


def cek_bom_ps1(folder_mesin=MESIN):
    salah = []
    for p in sorted(folder_mesin.glob("*.ps1")):
        isi = p.read_bytes()
        if any(b > 127 for b in isi) and not isi.startswith(b"\xef\xbb\xbf"):
            salah.append(p.name)
    assert not salah, f"Berkas .ps1 berhuruf non-ASCII tanpa UTF-8 BOM: {salah}"


def utama():
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding="utf-8")
    cek_impor_tanpa_siklus()
    cek_bom_ps1()
    print("lolos uji dasar: impor bebas siklus dan BOM .ps1")



def test_uji_dasar():
    utama()

if __name__ == "__main__":
    utama()
