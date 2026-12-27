# SPDX-License-Identifier: AGPL-3.0-or-later
import ast
import re
import socket
import sys
import tempfile
import urllib.request
from pathlib import Path
from unittest.mock import patch

AKAR = Path(__file__).resolve().parent.parent
MESIN = AKAR / "mesin"
if str(MESIN) not in sys.path:
    sys.path.insert(0, str(MESIN))

_TAUTAN_MD = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_JALUR_REPO = re.compile(r"(?<![A-Za-z0-9_./:-])((?:mesin|dok|\.github|contoh)/[A-Za-z0-9_./*<>-]+)")
_URL = re.compile(r"https?://\S+")
_LEWATI_JALUR = frozenset({"mesin/UthmanicHafs_V22.ttf", "mesin/_tmp/"})
_BOLEH_JARINGAN = frozenset({"bahts", "jaringan", "shamela"})
_MODUL_JARINGAN = frozenset({"jaringan", "urllib", "http", "socket", "requests", "httpx"})
_SPDX = "SPDX-License-Identifier: AGPL-3.0-or-later"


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


def cek_mutamad():
    import cek_sumber

    cek_sumber._mutamad.cache_clear()
    ringkas = cek_sumber._mutamad()
    harus = set(cek_sumber.MAZHAB)
    assert set(ringkas) == harus, f"Kunci mazhab tabel ringkas dok/mutamad.md {set(ringkas)} != {harus}"
    kosong = [mz for mz, ids in ringkas.items() if not ids]
    assert not kosong, f"Daftar kitab mazhab kosong di tabel ringkas dok/mutamad.md: {kosong}"

    rinci: dict[str, list[int]] = {}
    aktif: str | None = None
    for baris in (AKAR / "dok" / "mutamad.md").read_text(encoding="utf-8").splitlines():
        if baris.startswith("## "):
            aktif = baris[3:].strip()
            rinci.setdefault(aktif, [])
        elif aktif is not None and (m := re.match(r"^\| (\d+) \|", baris)):
            rinci[aktif].append(int(m.group(1)))

    assert set(rinci) == harus, f"Bagian ## mazhab dok/mutamad.md {set(rinci)} != {harus}"
    for mz in sorted(harus):
        ids = rinci[mz]
        assert len(ids) == len(set(ids)), f"Nomor kitab ganda di ## {mz} dok/mutamad.md: {ids}"
        assert set(ids) == ringkas[mz], (
            f"Tabel ringkas vs ## {mz} dok/mutamad.md berbeda: "
            f"hanya ringkas={sorted(ringkas[mz] - set(ids))}, hanya rinci={sorted(set(ids) - ringkas[mz])}"
        )


def cek_tanda_sinkron():
    import bahts, blok, cek_seluruh, dasar

    td = (AKAR / "dok" / "tanda.md").read_text(encoding="utf-8")
    hilang_kunci = [f"@{k}" for k in blok.DATA if f"`@{k}`" not in td]
    assert not hilang_kunci, f"Kunci @data belum ada di dok/tanda.md: {hilang_kunci}"

    nilai_opsi = {
        *blok.SAMPUL, *blok.HALAMAN_BARU, *blok.TANPA, *blok.TANPA_CETAK,
        *blok.ANGKA, *dasar.ANZHUR, *blok.KOTAK, *blok.DAFTAR,
        *(v for tup in blok.GAYA.values() for v in tup),
        *(v for _, d in blok.TIMPA.values() for v in d),
        *(v for k, d in blok.DATA.items() if k != "format" for v in d.sah),
    }
    hilang_opsi = [v for v in sorted(nilai_opsi) if f"`{v}`" not in td]
    assert not hilang_opsi, f"Nilai opsi belum ada di dok/tanda.md: {hilang_opsi}"

    hilang_baris = [f"#{k}" for k in (*blok.TANDA_BARIS, "H") if not re.search(rf"`#{re.escape(k)}(?:`| )", td)]
    assert not hilang_baris, f"Tanda baris belum ada di dok/tanda.md: {hilang_baris}"

    hilang_riset = [k for k in (*cek_seluruh.LANGKAH, "belum", "bentrok", "terima") if f"`{k}" not in td]
    assert not hilang_riset, f"Kata kunci riset.txt belum ada di dok/tanda.md: {hilang_riset}"

    ada_dicabut = [k for k in dasar.DICABUT if k in td]
    assert not ada_dicabut, f"Tanda dicabut masih muncul di dok/tanda.md: {ada_dicabut}"

    keluar = bahts.tanda()
    assert td.strip() in keluar, "bahts.tanda() tidak memuat isi dok/tanda.md"
    hilang_profil = [p for p in dasar.profil_format() if p not in keluar]
    assert not hilang_profil, f"Profil @format belum tercetak di bahts.tanda(): {hilang_profil}"


def _tautan_hilang_berkas(berkas: Path) -> list[str]:
    teks = berkas.read_text(encoding="utf-8")
    rel = berkas.relative_to(AKAR).as_posix()
    hilang = []
    for m in _TAUTAN_MD.finditer(teks):
        tujuan = m.group(1).strip().split()[0].split("#")[0]
        if tujuan and not tujuan.startswith(("http://", "https://", "mailto:")) and not (berkas.parent / tujuan).exists():
            hilang.append(f"{rel} -> {tujuan}")
    bersih = _URL.sub("", teks)
    for m in _JALUR_REPO.finditer(bersih):
        jalur = m.group(1).rstrip(".,:;)")
        if any(c in jalur for c in "*<>") or jalur in _LEWATI_JALUR or jalur.startswith("mesin/_tmp/"):
            continue
        if not (AKAR / jalur).exists():
            hilang.append(f"{rel} -> {jalur}")
    return hilang


def cek_tautan_dok():
    claude = (AKAR / "CLAUDE.md").read_text(encoding="utf-8").strip()
    assert claude == "@AGENTS.md", f"CLAUDE.md harus '@AGENTS.md', didapat: {claude!r}"

    dokumen = [AKAR / "AGENTS.md", AKAR / "README.md", AKAR / "NOTICE", *sorted((AKAR / "dok").glob("*.md"))]
    hilang = [x for b in dokumen for x in _tautan_hilang_berkas(b)]
    assert not hilang, "Tautan/jalur lokal hilang di dokumen: " + "; ".join(hilang)

    baru = (AKAR / "dok" / "pemakai-baru.md").read_text(encoding="utf-8")
    assert re.search(r"^4\. ", baru, re.M) and re.search(r"^5\. ", baru, re.M), (
        "dok/pemakai-baru.md harus tetap memiliki langkah bernomor 4. dan 5. (dirujuk mesin/bahts.py)"
    )


def _impor_jaringan(berkas: Path) -> list[str]:
    pohon = ast.parse(berkas.read_text(encoding="utf-8"), str(berkas))
    ditemukan = []
    for simpul in ast.walk(pohon):
        if isinstance(simpul, ast.Import):
            ditemukan += [a.name for a in simpul.names if a.name.split(".")[0] in _MODUL_JARINGAN]
        elif isinstance(simpul, ast.ImportFrom):
            akar = simpul.module.split(".")[0] if simpul.module else ""
            if akar in _MODUL_JARINGAN:
                ditemukan.append(simpul.module or akar)
            elif simpul.module is None:
                ditemukan += [a.name for a in simpul.names if a.name.split(".")[0] in _MODUL_JARINGAN]
    return ditemukan


def cek_luring(folder_mesin=MESIN):
    import olah, ooxml

    bocor = [f"{p.name}: {im}" for p in sorted(folder_mesin.glob("*.py"))
             if p.stem not in _BOLEH_JARINGAN and (im := _impor_jaringan(p))]
    assert not bocor, "Modul luring mengimpor pustaka jaringan: " + "; ".join(bocor)

    def _blokir(*_a, **_k):
        raise AssertionError("cek/rakit mencoba akses jaringan")

    with (
        patch.object(socket, "create_connection", _blokir),
        patch.object(socket.socket, "connect", _blokir),
        patch.object(urllib.request, "urlopen", _blokir),
    ):
        res = olah.periksa(AKAR / "contoh")
        if (AKAR / "kitab" / "11223").exists():
            assert not res.ctx.galat, f"cek contoh gagal saat luring: {res.ctx.galat}"
        with tempfile.TemporaryDirectory() as td:
            keluar = Path(td) / "uji.docx"
            ooxml.rakit_docx(res.bahan, keluar)
            assert keluar.is_file() and keluar.stat().st_size > 0, "ooxml.rakit_docx tidak menghasilkan berkas .docx"


def cek_spdx():
    hilang = []
    for folder in (MESIN, AKAR / ".github"):
        for pola in ("*.py", "*.ps1"):
            for p in sorted(folder.glob(pola)):
                teks = p.read_text(encoding="utf-8-sig")
                if p.name == "__init__.py" and not teks.strip():
                    continue
                if _SPDX not in "\n".join(teks.splitlines()[:3]):
                    hilang.append(p.relative_to(AKAR).as_posix())
    assert not hilang, f"Header '{_SPDX}' hilang di 3 baris pertama: {hilang}"


def utama():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    cek_impor_tanpa_siklus()
    cek_bom_ps1()
    cek_mutamad()
    cek_tanda_sinkron()
    cek_tautan_dok()
    cek_luring()
    cek_spdx()
    print("lolos uji dasar: impor, BOM .ps1, mutamad, tanda, tautan dok, luring, dan SPDX")


def test_impor_tanpa_siklus():
    cek_impor_tanpa_siklus()


def test_bom_ps1():
    cek_bom_ps1()


def test_mutamad():
    cek_mutamad()


def test_tanda_sinkron():
    cek_tanda_sinkron()


def test_tautan_dok():
    cek_tautan_dok()


def test_luring():
    cek_luring()


def test_spdx():
    cek_spdx()


if __name__ == "__main__":
    utama()
