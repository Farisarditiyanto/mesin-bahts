# SPDX-License-Identifier: AGPL-3.0-or-later
"""Penjaga arsitektur dan sinkronisasi mesin yang menggantikan aturan prosa dengan pemeriksaan otomatis di CI.

Setiap cek gagal dengan pesan yang menyebut pelanggaran dan perbaikannya:
1. Graf impor antar-modul `mesin/*.py` bebas siklus.
2. `mesin/cocok.py` hanya mengimpor `norma` dari `mesin/`.
3. Modul pencarian tidak mengimpor pemeriksa naskah (`olah`, `naskah`, `cek_*`); aturan teks rekaman milik `kitab_lokal`.
4. Perintah luring (`cek`, `cari`, `tanda`, `tahap`, `bukti`, `peta`) tidak memuat `http.client`, `urllib.request`, atau `xml.sax.saxutils`.
5. Perender luar (`diagram.py`, `sisipan/*.py`) memakai `proses.jalankan`, bukan `subprocess.run`/`Popen`.
6. Semua `mesin/*.ps1` berhuruf non-ASCII memakai UTF-8 BOM (terjaga di Linux maupun Windows).
7. `.hoplite/settings.json` sejalan dengan `.github/workflows/tes.yml` (versi ruff, ty, hypothesis, langkah setup, uji_semua).
8. Konstanta laporan `produk.py` dan rumus `$uTabel` sel `#J` sejalan dengan `mesin/rakit.ps1` dan `olah._render_rumus`.
9. Semua nilai non-bawaan `olah.GAYA` tertangani di kode cetak (di luar deklarasi `GAYA`/`TANDA_NASKAH`/`MODEL`), semua `olah.TIMPA` menunjuk kunci format sah tanpa bentrok `dasar.DICABUT`, dan semua `@kunci` (`olah.DATA`) + profil `format.json` tercetak oleh `bahts.py tanda`.
10. `mesin/sisipan/tema.css` tidak memakai pemilih kelas telanjang `.mod` yang bentrok dengan nama modul `sisipan/*.py`; peta `rihlah` mencetak atribusi CC BY 4.0.
11. Berkas Python tidak bercampur akhir baris CRLF dan LF (`.gitattributes` memakai `* -text`).
12. `CLAUDE.md` menunjuk `@AGENTS.md`, `requirements.txt` memuat `rapidfuzz`, dan `git ls-files` bebas berkas pribadi pemakai.
"""
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
MESIN = AKAR / "mesin"
sys.path.insert(0, str(MESIN))

import dasar
import olah
import produk
from sisipan import rihlah as sisipan_rihlah

MODUL_PENCARIAN = ("hadits", "shamela", "turath", "layanan", "dirasat", "edisi", "waqfeya")
MODUL_JARINGAN = ("http.client", "urllib.request", "xml.sax.saxutils")
PANGGILAN_SUBPROSES_TERLARANG = {"run", "Popen", "call", "check_call", "check_output"}
BERKAS_PRIBADI = ("sampul_saya.txt", "keluaran_saya.txt", "kunci_openalex.txt")


def _graf_impor(folder_mesin=MESIN):
    """Peta {nama_modul: set(modul_mesin_yang_diimpor)} dari AST semua `mesin/*.py`."""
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
    return graf


def cek_impor_tanpa_siklus(folder_mesin=MESIN):
    graf = _graf_impor(folder_mesin)
    putih, abu, hitam = 0, 1, 2
    warna = {m: putih for m in graf}
    siklus = []

    def dfs(u, jalur):
        warna[u] = abu
        for v in sorted(graf[u]):
            if warna[v] == abu:
                siklus.append(" -> ".join(jalur[jalur.index(v):] + [v]))
            elif warna[v] == putih:
                dfs(v, jalur + [v])
        warna[u] = hitam

    for m in sorted(graf):
        if warna[m] == putih:
            dfs(m, [m])
    assert not siklus, "Siklus impor antar-modul mesin (pecah jadi satu arah): " + "; ".join(siklus)


def cek_batas_cocok(folder_mesin=MESIN):
    graf = _graf_impor(folder_mesin)
    lebih = sorted(graf["cocok"] - {"norma"})
    assert not lebih, (
        f"mesin/cocok.py hanya boleh mengimpor `norma` dari mesin/, ditemukan: {lebih}. "
        "Pindahkan pembantu bersama ke `norma.py` atau modul pemanggilnya."
    )


def cek_batas_pencarian(folder_mesin=MESIN):
    graf = _graf_impor(folder_mesin)
    pemeriksa = {"olah", "naskah"} | {m for m in graf if m.startswith("cek_")}
    salah = []
    for m in MODUL_PENCARIAN:
        if m in graf:
            kena = sorted(graf[m] & pemeriksa)
            if kena:
                salah.append(f"mesin/{m}.py mengimpor {kena}")
    assert not salah, (
        "Modul pencarian tidak boleh mengimpor pemeriksa naskah (aturan teks rekaman milik `kitab_lokal.py`): "
        + "; ".join(salah)
    )


def cek_perintah_luring_tanpa_jaringan(akar=AKAR):
    perintah_luring = [
        ["cek", "contoh"],
        ["tanda"],
        ["tahap", "contoh"],
        ["bukti", "contoh"],
        ["peta", "contoh"],
        ["cari", "11223", "الله"],
    ]
    salah = []
    for arg in perintah_luring:
        kode = (
            "import runpy, sys\n"
            f"sys.path.insert(0, {str(akar / 'mesin')!r})\n"
            f"sys.argv = ['mesin/bahts.py'] + {arg!r}\n"
            "rc = 0\n"
            "try:\n"
            f"    runpy.run_path({str(akar / 'mesin' / 'bahts.py')!r}, run_name='__main__')\n"
            "except SystemExit as e:\n"
            "    rc = 0 if e.code in (None, 0) else e.code\n"
            "if rc != 0:\n"
            "    print(f'KELUAR:{rc}')\n"
            "    sys.exit(1)\n"
            f"kena = [m for m in {MODUL_JARINGAN!r} if m in sys.modules]\n"
            "if kena:\n"
            "    print('TERMUAT:' + ','.join(kena))\n"
            "else:\n"
            "    print('OK_LURING')\n"
        )
        r = subprocess.run([sys.executable, "-c", kode], cwd=akar, capture_output=True, text=True, encoding="utf-8")
        baris_keluar = r.stdout.splitlines()
        termuat = [b.removeprefix("TERMUAT:") for b in baris_keluar if b.startswith("TERMUAT:")]
        if termuat:
            salah.append(f"{' '.join(arg)} memuat {','.join(termuat)}")
        elif r.returncode != 0 or "OK_LURING" not in baris_keluar:
            detail = (r.stderr or r.stdout).strip().splitlines()[-1:] or [f"rc={r.returncode}"]
            salah.append(f"{' '.join(arg)} gagal dijalankan (rc={r.returncode}): {detail[0]}")
    assert not salah, (
        "Perintah luring gagal atau memuat modul jaringan (tunda impor di dalam fungsi daring): " + "; ".join(salah)
    )


def cek_perender_pakai_proses(folder_mesin=MESIN):
    target = [folder_mesin / "diagram.py", *sorted((folder_mesin / "sisipan").glob("*.py"))]
    salah = []
    for p in target:
        pohon = ast.parse(p.read_text(encoding="utf-8"), str(p))
        alias_mod = set()
        alias_fn = {}
        for simpul in ast.walk(pohon):
            if isinstance(simpul, ast.Import):
                for a in simpul.names:
                    if a.name == "subprocess":
                        alias_mod.add(a.asname or a.name)
            elif isinstance(simpul, ast.ImportFrom) and simpul.module == "subprocess":
                for a in simpul.names:
                    if a.name in PANGGILAN_SUBPROSES_TERLARANG:
                        alias_fn[a.asname or a.name] = a.name
        for simpul in ast.walk(pohon):
            if not isinstance(simpul, ast.Call):
                continue
            rel = p.relative_to(folder_mesin.parent).as_posix()
            if (
                isinstance(simpul.func, ast.Attribute)
                and isinstance(simpul.func.value, ast.Name)
                and simpul.func.value.id in alias_mod
                and simpul.func.attr in PANGGILAN_SUBPROSES_TERLARANG
            ):
                salah.append(f"{rel}:{simpul.lineno} memanggil subprocess.{simpul.func.attr}")
            elif isinstance(simpul.func, ast.Name) and simpul.func.id in alias_fn:
                salah.append(f"{rel}:{simpul.lineno} memanggil subprocess.{alias_fn[simpul.func.id]}")
    assert not salah, (
        "Perender luar harus memakai `proses.jalankan` agar pohon proses Node/Chrome mati bersih: " + "; ".join(salah)
    )


def cek_bom_ps1(folder_mesin=MESIN):
    salah = []
    for p in sorted(folder_mesin.glob("*.ps1")):
        data = p.read_bytes()
        ada_non_ascii = any(b > 127 for b in data)
        if ada_non_ascii and not data.startswith(b"\xef\xbb\xbf"):
            salah.append(p.name)
    assert not salah, (
        "Berkas mesin/*.ps1 berhuruf non-ASCII wajib disimpan UTF-8 ber-BOM agar PowerShell 5.1 tidak merusak huruf Arab: "
        + ", ".join(salah)
    )


def cek_sinkron_hoplite(akar=AKAR):
    tes_yml = (akar / ".github" / "workflows" / "tes.yml").read_text(encoding="utf-8")
    hoplite = json.loads((akar / ".hoplite" / "settings.json").read_text(encoding="utf-8"))
    setup = hoplite["scripts"]["setup"]["command"]
    check = hoplite["scripts"]["check"]["command"]
    ruff_ci = re.search(r"ruff@([0-9.]+)", tes_yml)
    ruff_hp = re.search(r"ruff@([0-9.]+)", setup)
    assert ruff_ci and ruff_hp and ruff_ci.group(1) == ruff_hp.group(1), (
        f"Versi ruff beda antara tes.yml ({ruff_ci and ruff_ci.group(1)}) dan .hoplite/settings.json ({ruff_hp and ruff_hp.group(1)}). "
        "Samakan keduanya."
    )
    ty_ci = re.search(r"ty@([0-9.]+)", tes_yml)
    ty_hp = re.search(r"ty@([0-9.]+)", setup)
    assert ty_ci and ty_hp and ty_ci.group(1) == ty_hp.group(1), (
        f"Versi ty beda antara tes.yml ({ty_ci and ty_ci.group(1)}) dan .hoplite/settings.json ({ty_hp and ty_hp.group(1)}). "
        "Samakan keduanya."
    )
    hyp_ci = re.search(r"hypothesis==([0-9.]+)", tes_yml)
    hyp_hp = re.search(r"hypothesis==([0-9.]+)", setup)
    assert hyp_ci and hyp_hp and hyp_ci.group(1) == hyp_hp.group(1), (
        f"Versi hypothesis beda antara tes.yml ({hyp_ci and hyp_ci.group(1)}) dan .hoplite/settings.json ({hyp_hp and hyp_hp.group(1)}). "
        "Samakan keduanya."
    )
    for potongan in ("requirements.txt", "siapkan", "periksa", ".github/kitab-ci.txt"):
        assert potongan in setup, f".hoplite/settings.json setup kehilangan langkah `{potongan}` yang ada di tes.yml"
    assert "uji_semua.py" in check, ".hoplite/settings.json check harus menjalankan `.github/uji_semua.py`"


def cek_sinkron_produk_dan_tabel(folder_mesin=MESIN):
    rakit_ps1 = (folder_mesin / "rakit.ps1").read_text(encoding="utf-8-sig")
    olah_py = (folder_mesin / "olah.py").read_text(encoding="utf-8")
    for kunci in (produk.HALAMAN, produk.KHULASAH, *produk.HITUNGAN):
        assert f"{kunci}=" in rakit_ps1 or f"{kunci}(" in rakit_ps1, (
            f"Kunci laporan `{kunci}` dari produk.py tidak ditulis di mesin/rakit.ps1 (salinan terpaksa harus sejalan)."
        )
    assert '"$Out.docx"' in rakit_ps1 and '"$Out.pdf"' in rakit_ps1, (
        "Akhiran hasil `.docx`/`.pdf` di produk.py harus sejalan dengan mesin/rakit.ps1 (`\"$Out.docx\"` dan `\"$Out.pdf\"`)."
    )
    assert "[Math]::Ceiling(($uMatan + $uCatatan) / 2)" in rakit_ps1, (
        "Rumus `$uTabel` di mesin/rakit.ps1 berubah; samakan dengan `olah._render_rumus` dan perbarui penjaga ini."
    )
    assert 'math.ceil((fmt["matan"] + fmt["catatan"]) / 2)' in olah_py, (
        "Rumus ukuran huruf sel `#J` di `olah._render_rumus` berubah; samakan dengan `$uTabel` di mesin/rakit.ps1."
    )


def _olah_tanpa_deklarasi_gaya(olah_src):
    """Kembalikan isi `mesin/olah.py` tanpa blok deklarasi `GAYA`, `TANDA_NASKAH`, dan `MODEL` agar cek penanganan
    nilai `GAYA` tidak lolos tautologis hanya dari deklarasinya sendiri."""
    baris = olah_src.splitlines(keepends=True)
    pohon = ast.parse(olah_src)
    lewati = set()
    for simpul in pohon.body:
        if isinstance(simpul, ast.Assign):
            nama = [t.id for t in simpul.targets if isinstance(t, ast.Name)]
            if any(n in ("GAYA", "TANDA_NASKAH", "MODEL") for n in nama):
                lewati.update(range(simpul.lineno, simpul.end_lineno + 1))
    return "".join(b for i, b in enumerate(baris, 1) if i not in lewati)


def cek_cakupan_gaya_dan_tanda(akar=AKAR):
    folder_mesin = akar / "mesin"
    ps1_semua = "\n".join(p.read_text(encoding="utf-8-sig") for p in sorted(folder_mesin.glob("*.ps1")))
    olah_logika = _olah_tanpa_deklarasi_gaya((folder_mesin / "olah.py").read_text(encoding="utf-8"))
    kode_cetak = ps1_semua + "\n" + olah_logika
    kurang_gaya = []
    for kunci, nilai_semua in olah.GAYA.items():
        # indeks 0 adalah nilai bawaan (fallthrough); tiap nilai non-bawaan wajib tertangani di kode cetak
        for v in nilai_semua[1:]:
            if v != "-" and f"'{v}'" not in kode_cetak and f'"{v}"' not in kode_cetak:
                kurang_gaya.append(f"{kunci}={v}")
    assert not kurang_gaya, f"Nilai non-bawaan olah.GAYA tidak tertangani di kode cetak (olah.py / *.ps1): {kurang_gaya}"

    tanda = subprocess.run(
        [sys.executable, str(folder_mesin / "bahts.py"), "tanda"],
        cwd=akar,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout
    kurang_data = [k for k in olah.DATA if k not in tanda]
    assert not kurang_data, f"Kunci olah.DATA belum disebut di keluaran `bahts.py tanda`: {kurang_data}"
    profil = json.loads((folder_mesin / "format.json").read_text(encoding="utf-8"))
    kurang_profil = [k for k in profil if k not in tanda]
    assert not kurang_profil, f"Profil mesin/format.json belum disebut di keluaran `bahts.py tanda`: {kurang_profil}"

    # Pastikan tiap kunci TIMPA menunjuk kunci format sah dan nilai-nilainya tidak bentrok dengan DICABUT
    sah_fmt = {"huruf", "matan", "catatan", "judul", "catatan_ulang_tiap_halaman"} | set(olah.BAWAAN_FORMAT) | set(olah.IKUT_FORMAT)
    for k, (target_fmt, peta) in olah.TIMPA.items():
        assert target_fmt in sah_fmt, f"olah.TIMPA[{k!r}] menunjuk kunci format tak dikenal: {target_fmt!r}"
        assert peta, f"olah.TIMPA[{k!r}] tidak punya nilai sah"
    bentrok_dicabut = [k for k in dasar.DICABUT if k.startswith("@") and k[1:] in olah.DATA]
    assert not bentrok_dicabut, f"Kunci ada di dasar.DICABUT sekaligus olah.DATA: {bentrok_dicabut}"


def cek_akhir_baris_konsisten(akar=AKAR):
    """Berkas Python (.py) jangan bercampur CRLF dan LF dalam satu berkas (.gitattributes memakai `* -text`)."""
    campur = []
    for pola in ("mesin/*.py", "mesin/sisipan/*.py", ".github/uji_*.py"):
        for p in sorted(akar.glob(pola)):
            b = p.read_bytes()
            crlf = b.count(b"\r\n")
            lf = b.count(b"\n") - crlf
            if crlf and lf:
                campur.append(p.relative_to(akar).as_posix())
    assert not campur, (
        "Berkas Python bercampur CRLF dan LF (pakai alat sunting yang menjaga akhir baris): " + ", ".join(campur)
    )


def cek_sisipan_css_dan_atribusi(folder_mesin=MESIN):
    sisipan_dir = folder_mesin / "sisipan"
    modul_sisipan = {p.stem for p in sisipan_dir.glob("*.py") if p.stem != "__init__"}
    css = (sisipan_dir / "tema.css").read_text(encoding="utf-8")
    css_bersih = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    bentrok = []
    for pemilih in re.findall(r"([^{}]+)\{", css_bersih):
        for bagian in pemilih.split(","):
            m = re.fullmatch(r"\.([a-zA-Z0-9_-]+)", bagian.strip())
            if m and m.group(1) in modul_sisipan:
                bentrok.append(bagian.strip())
    assert not bentrok, (
        f"mesin/sisipan/tema.css memakai pemilih kelas telanjang {bentrok} yang sama dengan nama modul sisipan "
        "(#fig membawa kelas nama modul; kualifikasikan anak seperti `.modul .tbl` atau ganti nama kelas)."
    )

    data = sisipan_rihlah.urai(1, [(2, "محطة", "بغداد"), (3, "محطة", "دمشق")])
    hasil_html = sisipan_rihlah.html(data, str)
    assert "al-Ṯurayyā, CC BY 4.0" in hasil_html, (
        "Atribusi lisensi CC BY 4.0 gazetir al-Thurayya (`al-Ṯurayyā, CC BY 4.0`) wajib tercetak di keluaran HTML `sisipan/rihlah.py`."
    )


def cek_claude_dan_repo_publik(akar=AKAR):
    claude = (akar / "CLAUDE.md").read_text(encoding="utf-8").strip()
    assert claude == "@AGENTS.md", f"CLAUDE.md harus tepat `@AGENTS.md`, bukan {claude!r}"
    req = (akar / "requirements.txt").read_text(encoding="utf-8")
    assert re.search(r"(?im)^rapidfuzz\b", req), "requirements.txt wajib memuat `rapidfuzz` untuk pemeriksaan ayat (`cek_ayat.py`)"
    terlacak = subprocess.run(
        ["git", "ls-files", "-z"], cwd=akar, capture_output=True, text=True, encoding="utf-8", check=True
    ).stdout.split("\0")
    bocor = [b for b in terlacak if b and (b in BERKAS_PRIBADI or b.startswith("bahts/"))]
    assert not bocor, f"Berkas pribadi pemakai tidak boleh dilacak git di repo publik: {bocor}"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cek_impor_tanpa_siklus()
    cek_batas_cocok()
    cek_batas_pencarian()
    cek_perintah_luring_tanpa_jaringan()
    cek_perender_pakai_proses()
    cek_bom_ps1()
    cek_sinkron_hoplite()
    cek_sinkron_produk_dan_tabel()
    cek_cakupan_gaya_dan_tanda()
    cek_sisipan_css_dan_atribusi()
    cek_akhir_baris_konsisten()
    cek_claude_dan_repo_publik()
    print("lolos uji arsitektur: 12 penjaga (impor, luring, proses, BOM, hoplite, produk/uTabel, GAYA/TIMPA/tanda, CSS/rihlah, akhir baris, repo publik)")


if __name__ == "__main__":
    main()
