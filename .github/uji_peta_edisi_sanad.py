# SPDX-License-Identifier: AGPL-3.0-or-later
"""Uji `peta <folder>` lewat pintu pemakai (`bahts.py`), 100% offline dengan subset kitab CI."""
import json, os, shutil, subprocess, sys, tempfile, zlib
from pathlib import Path
from bantu import salin_mesin

AKAR = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf8")
sys.stderr.reconfigure(encoding="utf8")


def utama():
    with tempfile.TemporaryDirectory(prefix="bahts-peta-edisi-") as t:
        akar = Path(t)
        salin_mesin(akar, ("_meta", "11223", "1681", "1727", "711", "654", "1726", "1082", "10649", "7283"), huruf=False)
        # Salin dok/mutamad.md agar peta menandai kitab mu'tamad secara nyata
        (akar / "dok").mkdir(exist_ok=True)
        shutil.copy(AKAR / "dok" / "mutamad.md", akar / "dok" / "mutamad.md")

        def jalan(*args):
            r = subprocess.run([sys.executable, str(akar / "mesin" / "bahts.py"), *args], cwd=akar,
                               capture_output=True, text=True, encoding="utf8", timeout=60,
                               env=dict(os.environ, PYTHONIOENCODING="utf8"))
            out = r.stdout + r.stderr
            assert "GALAT MESIN" not in out and "Traceback" not in out, (args, out)
            return r.returncode, out

        # 1. `peta contoh`: dasar offline
        shutil.copytree(AKAR / "contoh", akar / "contoh", ignore=shutil.ignore_patterns("*.docx", "*.pdf", "laporan.txt", "jebakan"))
        kode, out = jalan("peta", "contoh")
        assert kode == 0, out
        for harus in ("PETA BAHTS:", "[1] Struktur & Cakupan", "[2] Sijil Sumber", "11223]", "[3] Busur Argumen"):
            assert harus in out, (harus, out)

        katalog = ("katalog", "رسالة في القضاء والقدر")
        kode, bersih = jalan(*katalog)
        assert kode == 0 and "11223" in bersih, bersih
        (cache,) = (akar / "kitab" / "_meta").glob("katalog-*.bin")
        kepala, _, payload = cache.read_bytes().partition(b"\n")
        meta = json.loads(kepala)
        n = meta["panjang"][0]
        baris = json.loads(payload[:n])
        baris[0][3] = {"judul": baris[0][3]}
        rusak = json.dumps(baris, ensure_ascii=False).encode("utf8")
        payload = rusak + payload[n:]
        meta["panjang"][0] = len(rusak)
        meta["crc32"] = zlib.crc32(payload)
        cache.write_bytes(json.dumps(meta).encode("utf8") + b"\n" + payload)
        kode, pulih = jalan(*katalog)
        assert kode == 0 and pulih == bersih, pulih

        # 2. `peta` pada uji_pemeriksa/khiyar: cakupan mazhab kosong, kontradiksi tarjih vs khatimah, {H:}, `terima`
        shutil.copytree(AKAR / ".github" / "uji_pemeriksa" / "khiyar", akar / "khiyar")
        kode, out_k = jalan("peta", "khiyar")
        assert kode == 0, out_k
        assert "الحنفية: 0 bukti (KOSONG!)" in out_k, out_k
        assert "المالكية: 0 bukti (KOSONG!)" in out_k, out_k
        assert "الشافعية: 0 bukti (KOSONG!)" in out_k, out_k
        assert "رجحان القول الأول" in out_k and "أن الراجح عدم ثبوت خيار المجلس" in out_k, out_k
        assert "[4] Hadits bertanda {H:…}" in out_k, out_k
        # Pastikan baris hadits memuat nomor baris nyata (bukan L?), nama rawi, dan ringkasan takhrij
        assert "L?" not in out_k and "ابن عمر" in out_k and "إذا تبايع الرجلان" in out_k, out_k
        assert "[5] Perhatian Diterima" in out_k and "367514" in out_k, out_k

        # Dua {H:} yang berbeda dapat ditulis pada satu baris, masing-masing dengan bukti sendiri.
        khiyar = akar / "khiyar" / "naskah.txt"
        teks = khiyar.read_text(encoding="utf8")
        h1, h2, *_ = [s for s in teks.splitlines() if "{H:" in s]
        khiyar.write_text(teks.replace(h1, h1 + " " + h2).replace("\n" + h2 + "\n", "\n"), encoding="utf8")
        kode, out_h = jalan("peta", "khiyar")
        hadits = out_h.split("[4] Hadits bertanda", 1)[1].split("[5]", 1)[0].splitlines()
        assert kode == 0, out_h
        assert any("ابن عمر" in s and "1681|3|64" in s for s in hadits), hadits
        assert any("أبو هريرة" in s and "1726|3|304" in s and "1681|3|64" not in s for s in hadits), hadits
        khiyar.write_text(teks.replace("#K الخاتمة", "وفي دراسة معاصرة تفصيل.[^بحث معاصر. <<luar>>]\n#K الخاتمة"), encoding="utf8")
        kode, out_l = jalan("peta", "khiyar")
        assert kode == 0 and "<<luar>> 1" in out_l, out_l

        # 2b. `peta` menandai bagian isi >=80 kata tanpa catatan kaki, ketimpangan panjang antar-#F,
        # `#K الملخص` tidak ikut jadi [متن], dan `#F مقدمة في …` tetap dinilai [متن] (bukan [مقدمة])
        uji_f = akar / "uji_peta"
        uji_f.mkdir()
        dasar = (AKAR / "contoh" / "naskah.txt").read_text(encoding="utf8")
        panjang = "وهذا بيان مفصل لمسألة التوحيد " * 120
        pendek = "وهذا بيان موجز جدا " * 25  # 100 kata tanpa catatan kaki
        naskah_u = dasar.replace(
            "#K المقدمة",
            "#K الملخص\nيهدف هذا البحث إلى خلاصة سريعة ويرجح الكاتب فيها قولا مجملا.\n\n#K المقدمة",
        ).replace(
            "#K الخاتمة",
            f"{panjang}\n\n#F مقدمة في أصول المسألة\nوالراجح في هذه المسألة ما دل عليه النص الصريح.\n\n"
            f"#F المبحث الثاني: مسألة فرعية\n{pendek}\n\n#K الخاتمة",
        )
        (uji_f / "naskah.txt").write_text(naskah_u, encoding="utf8")
        kode, out_p = jalan("peta", "uji_peta")
        assert kode == 0, out_p
        assert "<-- 0 catatan kaki!" in out_p, out_p
        assert "ketimpangan panjang:" in out_p and "المبحث الثاني" in out_p, out_p
        assert "خلاصة سريعة" not in out_p, out_p
        assert "[متن   L" in out_p and "والراجح في هذه المسألة" in out_p, out_p

        print("lolos uji peta")


if __name__ == "__main__":
    utama()
