# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sisipan #D lewat pintu pemakai (`bahts.py cek`): data yang salah = GAGAL di barisnya; contoh tiap jenis di `tanda`
tergambar jadi PNG ber-DPI di <folder>/.sisipan (kalau Node.js + Chrome/Edge ada); PNG yang sudah ada cukup untuk `cek`
tanpa Node.js; tanpa Node.js dan tanpa PNG = GAGAL yang menyebut syaratnya."""
import json, os, re, sys, tempfile, unittest
from pathlib import Path

from bantu import REPO, SAMPUL_UJI, bahts, bunuh_saat_browser, salin_mesin

sys.path.insert(0, str(REPO / "mesin"))
import diagram
import pymupdf

KEPALA = "@judul: تجربة الأشكال\n" + SAMPUL_UJI + "@tanpa: pustaka\n#K المقدمة\nفقرة تمهيدية.\n"
DPI = 300


def tanpa_node():
    """PATH tanpa folder yang berisi node/npx: `cek` tidak bisa menggambar."""
    return os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep)
                           if not (Path(p) / ("npx.cmd" if os.name == "nt" else "npx")).exists())


def galat(keluar):
    """{nomor baris: pesan GAGAL} dari laporan `cek`."""
    return {int(m[1]): m[2] for m in re.finditer(r"^  ✗ baris (\d+): (.*)$", keluar, re.M)}


class Sisipan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="bahts-uji-sisipan-")
        self.addCleanup(tmp.cleanup)
        self.akar = Path(tmp.name)
        salin_mesin(self.akar, huruf=False)
        self.folder = self.akar / "bahts" / "uji"
        self.folder.mkdir(parents=True)

    def cek(self, isi, env=None):
        (self.folder / "naskah.txt").write_text(KEPALA + isi, encoding="utf8")
        if env:
            lama = os.environ["PATH"]
            os.environ["PATH"] = env
            self.addCleanup(os.environ.__setitem__, "PATH", lama)
        try:
            r = bahts(self.akar, "cek", "bahts/uji", batas=900)
        finally:
            if env:
                os.environ["PATH"] = lama
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("GALAT MESIN", r.stdout)
        return r.stdout

    def contoh(self):
        """Contoh tiap jenis #D di `tanda`; paragraf di antaranya."""
        tanda = bahts(self.akar, "tanda").stdout
        bagian = tanda[tanda.index("\nSisipan #D") + 1:].split("\n\n")[0]
        return "\n".join(b.strip() if b.strip().startswith("#D ") else "فقرة." for b in bagian.splitlines()[1:])

    def test_cek_dibunuh_tanpa_proses_yatim(self):
        """`cek` yang dibunuh paksa saat halaman sisipan macet (Python tidak sempat membereskan apa pun) tidak
        meninggalkan npx/node/Chrome yang tetap hidup memakan RAM."""
        if not (diagram.npx() and diagram.browser()):
            self.skipTest("perlu Node.js (npx) + Chrome/Edge")
        (self.akar / "mesin" / "sisipan" / "gambar.js").write_text("window.GAMBAR = () => { for (;;) {} };\n")
        (self.folder / "naskah.txt").write_text(KEPALA + "#D قياس | ق\n#D أصل: الخمر\n#D فرع: النبيذ\n#D علة: الإسكار\n"
                                                "#D حكم: التحريم\nفقرة.\n", encoding="utf8")
        self.assertEqual(bunuh_saat_browser(self.akar, "cek", "bahts/uji"), {})

    def test_data_salah_gagal_di_barisnya(self):
        n0 = KEPALA.count("\n")
        isi = ["#D خلاف | ش", "#D قول: أ | الحنفية", "فقرة.",
               "#D قياس | ق", "#D أصل: الخمر | نص | زائد", "#D فرع: النبيذ", "#D علة: الإسكار", "#D حكم: التحريم", "فقرة.",
               "#D شجرة | ش", "#D فرع: أ | ب، ج", "#D فرع: د | هـ", "فقرة.",
               "#D مراتب | م", "#D مرتبة: أ | ب", "#D مرتبة: ج", "#D حكم: 2-3 | x", "فقرة.",
               "#D تعارض | ت", "#D منهج: الجمهور | الجمع", "فقرة.",
               "#D مقاصد | م", "#D ضروريات: أ", "#D لون: أحمر", "فقرة.",
               "#D خلاف | ش", "#D قول: أ | ب", "#D قول: ج | د", "#D راجح: ٣", "فقرة.",
               "#D مواريث | م", "#D وارث: الجد", "#D وارث: أخ شقيق", "فقرة.",
               "#D مواريث | م", "#D وارث: خال", "فقرة.",
               "#D رحلة | ر", "#D محطة: بخاراا", "#D محطة: مكة", "فقرة.",
               "#D إسناد | س", "#D طريق: أ | ب", "#D طريق: ج | د", "فقرة.",
               "#D بياني | ب", "#D نوع: دائرة", "#D صف: أ | 1", "#D صف: ب | 2"]
        harus = {1: "paling sedikit dua", 5: "«أصل:» harus berbentuk", 12: "induk «د» belum tertulis",
                 17: "di luar martabat 1-2", 20: "paling sedikit dua langkah", 24: "kunci «لون» tidak dikenal",
                 22: "«#D تحسينيات: …» belum ada", 29: "tidak menunjuk qaul",
                 31: "الجد مع الإخوة", 36: "«خال» tidak dikenal", 39: "yang mirip: بخارة", 44: "berujung di nama yang sama",
                 47: "«نوع:» harus"}
        dapat = galat(self.cek("\n".join(isi) + "\n", env=tanpa_node()))
        self.assertEqual(sorted(dapat), sorted(n0 + n for n in harus), dapat)
        for n, kata in harus.items():
            self.assertIn(kata, dapat[n0 + n])

    def test_pustaka_beda_versi_gagal_bukan_traceback(self):
        """Python bersama yang ter-upgrade (pyarud 2.0.0 padahal requirements.txt mematok 1.0.0) membuat #D تقطيع
        crash Traceback; versi lain dari patokan = GAGAL di baris kepala #D yang menyebut kedua versinya."""
        palsu = self.akar / "palsu"
        (palsu / "pyarud").mkdir(parents=True)
        (palsu / "pyarud" / "__init__.py").write_text("", encoding="utf8")
        (palsu / "pyarud-9.9.9.dist-info").mkdir()
        (palsu / "pyarud-9.9.9.dist-info" / "METADATA").write_text("Metadata-Version: 2.1\nName: pyarud\nVersion: 9.9.9\n",
                                                                   encoding="utf8")
        lama = os.environ.get("PYTHONPATH")
        os.environ["PYTHONPATH"] = str(palsu)
        self.addCleanup(lambda: os.environ.pop("PYTHONPATH") if lama is None else os.environ.__setitem__("PYTHONPATH", lama))
        keluar = self.cek("فقرة.\n#D تقطيع | الشكل (1): تقطيع\n#D بيت: قِفَا نَبْكِ مِنْ ذِكْرَى حَبِيبٍ وَمَنْزِلِ ... "
                          "بِسِقْطِ اللِّوَى بَيْنَ الدَّخُولِ فَحَوْمَلِ\n", env=tanpa_node())
        self.assertIn("«pyarud» terpasang versi 9.9.9, mesin butuh", keluar)
        self.assertNotIn("GAGAL: 0", keluar)

    def test_contoh_tanda_tergambar_lalu_cukup_tanpa_node(self):
        if not (diagram.npx() and diagram.browser()):
            self.skipTest("perlu Node.js (npx) + Chrome/Edge")
        contoh = self.contoh()
        jumlah = len(re.findall(r"^#D [^:|]+\|", contoh, re.M))
        keluar = self.cek(contoh + "\n")
        self.assertIn("GAGAL: 0", keluar)
        png = sorted((self.folder / ".sisipan").glob("*.png"))
        self.assertEqual(len(png), jumlah)
        self.assertGreaterEqual(jumlah, 6)
        for p in png:  # cetak: ber-DPI, paling lebar = lebar teks, dipotong ke tinta + 3pt, hitam-putih tanpa latar abu-abu
            warna = pymupdf.Pixmap(str(p))  # tanpa warna: tepi huruf tanpa anti-alias subpiksel (ClearType) berwarna
            s, n = warna.samples, warna.n
            sebar = max((max(s[i:i + 3]) - min(s[i:i + 3]) for i in range(0, len(s), n)), default=0) if n >= 3 else 0
            self.assertLessEqual(sebar, 2, f"{p.name}: piksel berwarna (selisih kanal {sebar})")
            g = pymupdf.Pixmap(pymupdf.csGRAY, warna)
            self.assertEqual(round(pymupdf.Pixmap(str(p)).xres), DPI, p.name)
            self.assertLessEqual(g.width / DPI * 2.54, 15, p.name)
            px = g.samples
            self.assertLess(sum(60 < v < 200 for v in px) / len(px), 0.06, p.name)
            gelap = [i for i, v in enumerate(px) if v < 128]
            kolom = [i % g.width for i in gelap]
            sisi = (min(kolom), g.width - 1 - max(kolom), gelap[0] // g.width, g.height - 1 - gelap[-1] // g.width)
            # kiri, kanan, atas, bawah: jarak tinta ke tepi gambar
            self.assertLessEqual(max(sisi) / DPI * 2.54, 0.3, f"{p.name} kiri/kanan/atas/bawah (px 300 dpi) = {sisi}")
        waktu = {p: p.stat().st_mtime_ns for p in png}
        # PNG sudah ada: tanpa Node.js tetap lolos dan tidak digambar ulang
        self.assertIn("GAGAL: 0", self.cek(contoh + "\n", env=tanpa_node()))
        self.assertEqual({p: p.stat().st_mtime_ns for p in png}, waktu)
        # data berubah tanpa Node.js = GAGAL yang menyebut syaratnya, di baris kepala sisipannya
        ubah = contoh.replace("الإسكار", "الإسكار والتغطية")
        dapat = galat(self.cek(ubah + "\n", env=tanpa_node()))
        self.assertEqual(len(dapat), 1, dapat)
        self.assertIn("belum tergambar: Node.js", next(iter(dapat.values())))

    def test_label_peta_di_laut_berlatar_putih(self):
        """Peta رحلة yang seluruhnya laut: arsir tidak menembus label. Serpih arsir = potongan garis arsir pendek
        (setebal garisnya persis, putih di atas-bawahnya) di antara huruf label; berlatar putih = tidak ada sama sekali."""
        if not (diagram.npx() and diagram.browser()):
            self.skipTest("perlu Node.js (npx) + Chrome/Edge")
        self.assertIn("GAGAL: 0", self.cek("#D رحلة | ر\n#D محطة: جزيرة أولى | 15، 62\n#D محطة: جزيرة ثانية | 15.5، 66\n"
                                           "فقرة.\n"))
        g = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.Pixmap(str(next((self.folder / ".sisipan").glob("*.png")))))
        W, H, px = g.width, g.height, g.samples
        gelap = lambda x, y: px[y * W + x] < 200  # garis arsir yang jatuh di antara dua baris piksel = abu-abu
        pita = []  # garis arsir: baris yang lebih dari separuhnya gelap, yang bersebelahan disatukan
        for y in range(H):
            if sum(gelap(x, y) for x in range(W)) > W / 2:
                if pita and y == pita[-1][1] + 1:
                    pita[-1][1] = y
                else:
                    pita.append([y, y])
        pita = [(a, b) for a, b in pita if b - a <= 4 and 0 < a and b < H - 1]  # tanpa garis bingkai
        self.assertGreater(len(pita), H / 20)  # garis arsir tiap 3,2 px CSS = ±10 px PNG
        serpih = []
        for y0, y1 in pita:
            lari, x = [], 0  # potongan gelap di tengah garis arsir
            while x < W:
                a = x
                while x < W and gelap(x, (y0 + y1) // 2):
                    x += 1
                if x > a:
                    lari.append((a, x))
                x += 1
            panjang = [r for r in lari if r[1] - r[0] > 40]
            serpih += [(a, y0) for a, b in lari if panjang[0][0] < a and b < panjang[-1][1] and b - a <= 40
                       and all(not gelap(x, y0 - 1) and not gelap(x, y1 + 1)
                               and all(gelap(x, y) for y in range(y0, y1 + 1)) for x in range(a, b))]
        self.assertEqual(serpih, [], "serpih arsir (x, y) di sela huruf label")

    def test_jadwal_bingkai_ganda_terpisah_dari_batang(self):
        """Tabel جدول زمني berbingkai ganda seperti tabel #D lain: batang di kolom paling kiri tidak menempel ke garis
        dalam bingkai, jadi di baris batang itu tetap terbaca dua garis lalu batangnya (tiga ruas gelap)."""
        if not (diagram.npx() and diagram.browser()):
            self.skipTest("perlu Node.js (npx) + Chrome/Edge")
        self.assertIn("GAGAL: 0", self.cek("#D جدول زمني | ج\n#D مرحلة: الجمع | 1-2\n#D مرحلة: المناقشة | 2-3\nفقرة.\n"))
        g = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.Pixmap(str(next((self.folder / ".sisipan").glob("*.png")))))
        W, px = g.width, g.samples
        ruas = []  # tiap baris: jumlah ruas gelap di 40 px pertama dari tepi kiri tinta
        for y in range(g.height):
            baris = [px[y * W + x] < 128 for x in range(W)]
            if True not in baris:
                continue
            kiri = baris.index(True)
            potong = baris[kiri:kiri + 40]
            if all(potong[25:40]) and not all(potong):  # baris batang di kolom paling kiri (bukan garis mendatar)
                ruas.append(sum(1 for a, b in zip([False] + potong, potong) if b and not a))
        self.assertTrue(ruas, "batang kolom paling kiri tidak ditemukan")
        self.assertEqual(sorted(ruas)[len(ruas) // 2], 3, f"ruas gelap di baris batang: {ruas}")  # tepi batang = abu-abu

    def test_lughah_data_salah_gagal_di_barisnya(self):
        """Jenis lughah yang dihitung mesin: data yang tidak bisa dihitung benar (akar mu'tal, ibdal افتعل, fi'il tanpa
        harakat 'ain, bait tanpa bahr) = GAGAL di barisnya, bukan gambar yang salah; pustaka belum terpasang = GAGAL
        yang menunjuk `periksa`."""
        n0 = KEPALA.count("\n")
        isi = ["#D تشبيه | ت", "#D مشبه: العلم", "فقرة.",
               "#D مخارج | م", "#D أبرز: قك", "فقرة.",
               "#D صفات | ص", "#D حرف: ا", "فقرة.",
               "#D حقل | ح", "#D عام: الألوان", "#D مجموعة: أ | ب", "فقرة.",
               "#D اشتقاق | ش", "#D جذر: ق و ل", "#D أفعال: فَعَلَ", "فقرة.",
               "#D اشتقاق | ش", "#D جذر: ص ب ر", "#D أفعال: فَعَلَ | افْتَعَلَ", "فقرة.",
               "#D إعراب | ع", "#D جملة: جملة اسمية", "#D كلمة: الباء | حرف جر | بالنيات", "فقرة.",
               "#D تصريف | ص", "#D فعل: كتب", "فقرة.",
               "#D تقطيع | ق", "#D بيت: كَتَبَ الطَّالِبُ الدَّرْسَ ... وَذَهَبَ إِلَى الْبَيْتِ مُسْرِعًا", "فقرة.",
               "#D تصريف | ص", "#D فعل: كَتَبَ | ضمة"]
        harus = {1: "«#D مشبه به: …» belum ada", 5: "huruf hijaiyah tunggal", 8: "selain alif mad",
                 10: "paling sedikit dua", 15: "huruf illat", 20: "butuh ibdal", 24: "induk «بالنيات» belum ditulis",
                 27: "butuh harakat 'ain", 30: "tidak cocok dengan bahr", 32: "«libqutrub» belum terpasang"}
        palsu = self.akar / "palsu" / "libqutrub"  # pustaka yang tidak bisa diimpor, didahulukan di PYTHONPATH
        palsu.mkdir(parents=True)
        (palsu / "__init__.py").write_text("raise ImportError('tidak terpasang')\n", encoding="utf8")
        lama = os.environ.get("PYTHONPATH")
        os.environ["PYTHONPATH"] = str(palsu.parent)
        try:
            keluar = self.cek("\n".join(isi) + "\n", env=tanpa_node())
        finally:
            os.environ.pop("PYTHONPATH") if lama is None else os.environ.__setitem__("PYTHONPATH", lama)
        dapat = galat(keluar)
        self.assertEqual(sorted(dapat), sorted(n0 + n for n in harus), dapat)
        for n, kata in harus.items():
            self.assertIn(kata, dapat[n0 + n])
        self.assertIn("periksa", dapat[n0 + 32])

    def test_label_huruf_tiap_jenis_dan_tingkat(self):
        """Butir #- berlabel urutan bakunya: abjad أ ب ج د هـ (أبجد هوز), alif أ ب ت ث (hija'i, hamzah di awal, bukan
        «ا»), tartib أولًا ثانيًا; nomor mulai lagi di tiap induk dan tingkat."""
        isi = ("#- tartib مسائل:\n#-- alif أولى.\n#-- ثانية.\n#-- ثالثة.\n#-- رابعة.\n"
               "#- مسائل أخرى:\n#-- abjad أولى.\n#-- ثانية.\n#-- ثالثة.\n#-- رابعة.\n#-- خامسة.\n"
               "#--- alif فرع.\n#--- فرع ثان.\nفقرة.\n")
        self.assertIn("GAGAL: 0", self.cek(isi))
        from olah import alamat_bahan
        bahan = self.akar / "mesin" / "_tmp" / alamat_bahan(self.folder).name  # bahan milik salinan mesin
        blok = json.loads(bahan.read_text(encoding="utf8"))["blok"]
        label = [b["runs"][0]["t"].strip() for b in blok if b.get("daftar")]
        self.assertEqual(label, ["أولًا:", "أ-", "ب-", "ت-", "ث-", "ثانيًا:", "أ-", "ب-", "ج-", "د-", "هـ-", "أ-", "ب-"])

    def test_khatt_zamani_label_panjang_tidak_macet(self):
        """Label peristiwa panjang (>=60 huruf) pada `#D خط زمني` tidak boleh membuat `cek` masuk loop tak berujung."""
        isi = ("#D خط زمني | الشكل (1): خط زمني\n"
               "#D حدث: 132 | قيام الدولة العباسية\n"
               "#D حدث: 256 | تأليف الإمام محمد بن إسماعيل البخاري كتابه الجامع الصحيح المسند المختصر\n"
               "فقرة.\n")
        (self.folder / "naskah.txt").write_text(KEPALA + isi, encoding="utf8")
        env = dict(os.environ, PATH=tanpa_node())
        r = bahts(self.akar, "cek", "bahts/uji", batas=10, env=env)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("GALAT MESIN", r.stdout)
        self.assertIn("belum tergambar: Node.js", r.stdout)


class IsiGambar(unittest.TestCase):
    """Isi yang dihitung mesin untuk gambar #D (HTML sebelum dipotret), dari baris naskah seperti yang ditulis pemakai."""

    @staticmethod
    def gambar(jenis, *baris):
        from sisipan import JENIS
        m = JENIS[jenis]
        return m.html(m.urai(1, [(n + 2, *(x.strip() for x in b.split(":", 1))) for n, b in enumerate(baris)]), str)

    def test_hajb_yang_cukup_seorang_di_bentuk_tunggal(self):
        """ولد الأم terhalang oleh seorang بنت: tidak dicabangkan di bawah «البنتان» (seolah butuh dua), tetapi di
        bawah «البنت», yang ditambahkan sebelum «البنتان» kalau belum ditulis."""
        h = self.gambar("حجب", "حاجب: الابن، الأب، الأم، البنتان")
        tunggal, ganda = h.split("<b>البنت</b>")[1].split("<b>البنتان</b>")
        self.assertIn("الأخ لأم", tunggal)
        self.assertNotIn("لأم", ganda)
        self.assertIn("بنت الابن", ganda)
        self.assertEqual(self.gambar("حجب", "حاجب: البنت، البنتان").count("<b>البنت</b>"), 1)

    def test_mawarith_tanpa_kolom_saham_wahid_yang_kosong(self):
        """سهام الواحد hanya ada kalau ada waris berbilang yang mendapat bagian; tanpa itu kolomnya hanya «—»."""
        self.assertNotIn("سهام الواحد", self.gambar("مواريث", "وارث: زوجة", "وارث: بنت", "وارث: أم", "وارث: عم شقيق",
                                                     "تركة: 240000"))
        self.assertIn("سهام الواحد", self.gambar("مواريث", "وارث: بنت | 3", "وارث: عم شقيق"))

    def test_isytiqaq_tiap_fiil_sebaris_masdar_dan_isimnya(self):
        """Dengan «أفعال:» tiap fi'il satu baris: مصدر، اسم الفاعل، اسم المفعول fi'il mazid dihitung walau tidak ditulis
        (tidak ada sel kosong di baris اسْتَفْعَلَ), milik mujarrad dari yang ditulis; مشتقات lain di kolom sendiri."""
        harus = {  # akar: baris اسْتَفْعَلَ، فَاعَلَ، أَفْعَلَ، فَعَّلَ، تَفَعَّلَ، افْتَعَلَ (الفعل، المصدر، اسم الفاعل، اسم المفعول)
            "ك ت ب": [["اسْتَكْتَبَ", "اسْتِكْتَاب", "مُسْتَكْتِب", "مُسْتَكْتَب"], ["كَاتَبَ", "مُكَاتَبَة", "مُكَاتِب", "مُكَاتَب"]],
            "ع ل م": [["اسْتَعْلَمَ", "اسْتِعْلَام", "مُسْتَعْلِم", "مُسْتَعْلَم"], ["أَعْلَمَ", "إِعْلَام", "مُعْلِم", "مُعْلَم"],
                      ["عَلَّمَ", "تَعْلِيم", "مُعَلِّم", "مُعَلَّم"], ["تَعَلَّمَ", "تَعَلُّم", "مُتَعَلِّم", "مُتَعَلَّم"]],
            "خ ر ج": [["اسْتَخْرَجَ", "اسْتِخْرَاج", "مُسْتَخْرِج", "مُسْتَخْرَج"], ["أَخْرَجَ", "إِخْرَاج", "مُخْرِج", "مُخْرَج"],
                      ["تَخَرَّجَ", "تَخَرُّج", "مُتَخَرِّج", "مُتَخَرَّج"], ["انْخَرَجَ", "انْخِرَاج", "مُنْخَرِج", "مُنْخَرَج"]],
        }
        wazan = {"اسْتَفْعَلَ", "فَاعَلَ", "أَفْعَلَ", "فَعَّلَ", "تَفَعَّلَ", "تَفَاعَلَ", "انْفَعَلَ", "افْتَعَلَ"}
        for akar, baris_harus in harus.items():
            h = self.gambar("اشتقاق", f"جذر: {akar}", "أفعال: فَعَلَ | " + " | ".join(sorted(wazan)),
                            "مشتقات: فَاعِل = اسم الفاعل | مَفْعُول = اسم المفعول | مَفْعَل = اسم المكان",
                            "مصادر: فِعَالَة = مصدر فَعَلَ")
            tr = re.findall(r"<tr>(.*?)</tr>", h)
            self.assertEqual(re.findall(r"<th>(.*?)</th>", tr[0]),
                             ["الأفعال", "المصادر", "اسم الفاعل", "اسم المفعول", "المشتقات"], akar)
            sel = [[re.findall(r"<b>(.*?)</b>", td) for td in re.findall(r"<td>(.*?)</td>", b)] for b in tr[1:]]
            dapat = {r[0][0]: [x[0] for x in r[:4] if x] for r in sel if r[0]}
            for b in baris_harus:
                self.assertEqual(dapat[b[0]], b, akar)
            self.assertEqual(len(dapat), 9, akar)
            self.assertTrue(all(len(v) == 4 for v in dapat.values()), (akar, dapat))  # tanpa sel kosong
            self.assertEqual(sel[0][4], ["مَ" + akar[0] + "ْ" + akar[2] + "َ" + akar[4]], akar)  # اسم المكان tetap

    def test_taarud_contoh_urutan_manhaj(self):
        """Contoh `tanda` #D تعارض: الجمهور الجمع ثم النسخ ثم الترجيح ثم التوقف; الحنفية النسخ ثم الترجيح ثم الجمع ثم التساقط."""
        tanda = bahts(REPO, "tanda").stdout
        manhaj = dict(re.findall(r"#D منهج: (\S+) \| (.*)", tanda))
        self.assertEqual(manhaj["الجمهور"], "الجمع | النسخ | الترجيح | التوقف")
        self.assertEqual(manhaj["الحنفية"], "النسخ | الترجيح | الجمع | التساقط")

    def test_khatt_zamani_label_panjang_poros_terbatas(self):
        """Label panjang di `#D خط زمني` tetap menghasilkan poros dengan jumlah tanda tahun yang wajar."""
        h = self.gambar(
            "خط زمني",
            "حدث: 132 | قيام الدولة العباسية",
            "حدث: 256 | تأليف الإمام محمد بن إسماعيل البخاري كتابه الجامع الصحيح المسند المختصر",
        )
        self.assertLessEqual(h.count('class="ruas-t"'), 20)


if __name__ == "__main__":
    unittest.main(verbosity=2)
