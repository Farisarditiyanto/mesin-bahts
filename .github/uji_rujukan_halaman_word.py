# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regresi @rujukan_ulang: halaman lewat `rakit` dan Word asli: di tiap halaman PDF, rujukan pertama tiap kitab
lengkap (data cetak) dan rujukan berikutnya di halaman itu ringkas.

Naskah menulis rujukan lengkap hanya sekali, di catatan kaki pertama; yang lain ringkas. Runner GitHub tidak
menyediakan Word: di sana tes dilewati secara terang. Semua naskah dan hasil tinggal di TEMP."""
import re, subprocess, sys, tempfile
from pathlib import Path

from pypdf import PdfReader

from bantu import SAMPUL_UJI, salin_mesin, tanpa_word

N = 40
DATA_A = "تحقيق: AAFULL، (بيروت: دار السلام، 1420هـ)"
DATA_B = "(القاهرة: BBFULL، د.ت)"


def utama():
    sys.stdout.reconfigure(encoding="utf8")
    if alasan := tanpa_word():
        print("lewati uji rujukan halaman Word: " + alasan)
        return
    with tempfile.TemporaryDirectory(prefix="bahts-rujukan-halaman-") as t:
        akar = Path(t)
        salin_mesin(akar)
        folder = akar / "uji"
        folder.mkdir()
        teks = (SAMPUL_UJI + "@judul: اختبار\n@tanpa: pustaka\n@berkas: uji\n@angka: latin\n@format: tatbiqi\n"
                "@rujukan_ulang: halaman\n#K اختبار\n")
        for i in range(N):
            a = f"فلان، كتاب الأول، {DATA_A}، ج1، ص{i + 1}" if i == 0 else f"فلان، كتاب الأول، ج1، ص{i + 1}"
            b = f"علان، كتاب الثاني، {DATA_B}، ص{i + 1}" if i == 0 else f"علان، كتاب الثاني، ص{i + 1}"
            fn = f"{a}؛ {b} REF{i}." if i % 3 or i == 0 else f"{a} REF{i}."
            teks += "هذا كلام في المسألة يشرح القول فيها ويبين وجهه بتفصيل يسير. " * 4 + f"[^{fn}]\n"
        (folder / "naskah.txt").write_text(teks, encoding="utf8")
        r = subprocess.run([sys.executable, str(akar / "mesin" / "bahts.py"), "rakit", "uji"], cwd=akar,
                           capture_output=True, encoding="utf8", timeout=1800)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "PERINGATAN: @rujukan_ulang" not in r.stdout, r.stdout
        halaman, semua = 0, set()
        for p in PdfReader(folder / "uji.pdf").pages:
            isi = p.extract_text()
            ref = set(re.findall(r"REF(\d+)", isi))
            if not ref:
                continue
            halaman += 1
            semua |= ref
            ada_b = any(int(x) % 3 or x == "0" for x in ref)
            assert isi.count("AAFULL") == 1, (sorted(ref, key=int), isi.count("AAFULL"))
            assert isi.count("BBFULL") == (1 if ada_b else 0), (sorted(ref, key=int), isi.count("BBFULL"))
        assert semua == {str(i) for i in range(N)} and halaman >= 5, (halaman, len(semua))
        print(f"lolos rujukan halaman Word: {N} catatan di {halaman} halaman, tiap halaman satu rujukan lengkap per kitab",
              flush=True)


if __name__ == "__main__":
    utama()
