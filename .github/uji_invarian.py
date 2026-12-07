# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invarian yang tersirat di kode murni bermasukan banyak, yang menentukan apa yang dicetak atau diputuskan.

Tiap invarian = satu kalimat di docstring tesnya, dengan jenis buktinya:
- TERBUKTI (domain terbatas): seluruh masukan domain yang disebut dicoba satu per satu; untuk domain itu = bukti.
- DIUJI (hypothesis, benih dikunci): bukti acak, bukan bukti; masukannya tak terbatas.
Fungsinya dipanggil langsung (bukan lewat `bahts.py`): masing-masing fungsi murni yang keluarannya langsung dicetak
atau jadi putusan, dan jumlah masukannya (jutaan) tidak terjangkau lewat proses CLI.

`python .github/uji_invarian.py --penuh` = domain faraid besar (52.907.903 masalah, satu proses per inti CPU):
bukan bagian CI, angka dan lamanya ditulis di PR."""
import itertools, re, sys, tempfile, unittest
from pathlib import Path

from hypothesis import HealthCheck, given, seed, settings, strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mesin"))
import cek_ayat, cek_rujukan, cocok, dasar, norma, olah, petik, rakit

# ----------------------------------------------------------------------------------------------------------- teks Arab
ACAK = settings(max_examples=1500, deadline=None, database=None, suppress_health_check=list(HealthCheck))
BENIH = 20261129
# huruf Arab beserta tiap pasangan SAMA, harakat, tatwil, ligatur, angka dua jenis, Latin, tanda petik dan baca
HURUF = ("ابتثجحخدذرسشصضطظعغفقكلمنهويء" + "".join(a for a, _ in norma.SAMA) + "ًٌٍَُِّْـﷺﻻ﷽"
         + "0123456789٠١٢٣٤٥٦٧٨٩" + "abcXYZ" + " .,:«»\"'()،؛؟<>/-")
TEKS = st.text(alphabet=HURUF, max_size=40)
# kalimat hormat yang dibuang `norm`, ditulis dengan bentuk huruf SAMA yang lain, supaya hypothesis menyusunnya
FRASA = st.sampled_from(["سبحانه وتعالى", "سبحانه وتعالي", "رحمه الله", "رحمه ٱلله", "عليه ٱلسلام", "شى", "شئ",
                         "كل شى", "بالشى", "ورحمة الله", "ناشئ", "ناشىء", "منشئ", "ينشئ", "شئت", "يمشي", "ابن", "إبن", "رضى الله عنه", "صلى الله عليه وسلم"])
SAMA_TANPA_TA_MARBUTHAH = str.maketrans({a: b for a, b in norma.SAMA if a != "ة"})
TEKS_FRASA = st.lists(st.one_of(TEKS, FRASA), max_size=5).map(" ".join)
TAUTAN = st.sampled_from(["https://a.org/x/2020", "www.b.com/5", "doi.org/10.1016/j.x.2019", "10.1234/ab.12"])
TEKS_TAUTAN = st.lists(st.one_of(TEKS, TAUTAN), max_size=5).map(" ".join)


KATA = ("الكتاب", "علم", "قال", "الشافعي", "في", "من", "والسنة", "فقه", "بلا", "شك", "عبد", "الله", "محمد", "بن",
        "إسحاق", "مسألة", "لكن", "لما")


class Teks(unittest.TestCase):
    @seed(BENIH)
    @ACAK
    @given(TEKS_FRASA)
    def test_norm_sama(self, s):
        """DIUJI: huruf yang disamakan SAMA (ى/ي، ٱ/أ/ا، ک/ك …) tidak mengubah hasil `norm`, juga di kalimat hormat
        («سبحانه وتعالي»، «رحمه ٱلله»): kutipan dan kitab yang hanya beda bentuk huruf itu tetap cocok.
        BUKAN invarian (dikecualikan, masing-masing dengan tesnya): ة/ه (test_norm_hormat_ta_marbuthah), dan ئ/ى/ي di
        akhir kata sesudah ش (test_norm_syai): «ناشئ» = «ناشيء», «وشى» (fi'il) ≠ «وشيء», «يمشي» ≠ «يمشيء»."""
        if re.search(r"ش[ئى](?![ء-ي])", norma.HARAKAT.sub("", norma.TAGS.sub("", s))):
            return
        self.assertEqual(norma.norm(s), norma.norm(s.translate(SAMA_TANPA_TA_MARBUTHAH)))

    def test_norm_syai(self):
        """TERBUKTI untuk daftar ini: «شئ» di akhir kata (di mana pun dalam kata) = «شىء» = «شيء», «كل شي» = «كل شيء»;
        «شئت», «يمشي», «شيئا», dan fi'il «وشى» tidak jadi «…شيء»."""
        for sama in (("ناشئ عن", "ناشىء عن", "ناشيء عن"), ("منشئ", "منشىء", "منشيء"), ("ينشئ", "ينشىء"),
                     ("كل شئ", "كل شىء", "كل شيء", "كل شي"), ("بالشئ", "بالشيء", "بالشي")):
            with self.subTest(sama=sama):
                self.assertEqual(len({norma.norm(x) for x in sama}), 1)
        for teks, harap in (("شئت", "شيت"), ("يمشي", "يمشي"), ("شيئا", "شييا"), ("فوشى به", "فوشي به")):
            self.assertEqual(norma.norm(teks), harap)

    def test_norm_hormat_ta_marbuthah(self):
        """TERBUKTI untuk daftar ini: «رحمة الله» (rahmat Allah, ة) bukan kalimat hormat «رحمه الله» (ه): tidak dibuang.
        Jadi ة/ه di kalimat hormat BUKAN invarian SAMA (dikecualikan di test_norm_sama)."""
        for teks, harap in (("السلام عليكم ورحمة الله وبركاته", "السلام عليكم ورحمه الله وبركاته"),
                            ("برحمة الله تعالى", "برحمه الله تعالي"), ("قال رحمه الله", "قال"),
                            ("عن أنس رضي الله\rعنه قال", "عن انس قال"),
                            ("قال  صلى  الله\nعليه  وسلم  إنما", "قال انما")):
            self.assertEqual(norma.norm(teks), harap)

    @seed(BENIH)
    @ACAK
    @given(TEKS_FRASA)
    def test_norm_bentuk(self, s):
        """DIUJI: hasil `norm` hanya huruf ء-ي dan angka 0-9, dipisah satu spasi, tanpa spasi di tepi."""
        self.assertRegex(norma.norm(s), r"^(?:[ء-ي0-9]+(?: [ء-ي0-9]+)*)?$")

    @seed(BENIH)
    @ACAK
    @given(TEKS_TAUTAN)
    def test_hindi(self, s):
        """DIUJI: `hindi` hanya mengganti angka 0-9 dengan ٠-٩ di tempatnya, satu deret angka seluruhnya atau tidak sama
        sekali, dan angka di tautan tetap 0-9."""
        h = olah.hindi(s)
        self.assertEqual(len(h), len(s))
        tautan = [t.span() for t in olah.TAUTAN.finditer(s)]
        ada_latin = bool(re.search(f"[{dasar.HURUF_LATIN}]", s))
        for m in re.finditer(r"[0-9]+", s):
            if not ada_latin and not any(a <= m.start() < z for a, z in tautan):
                self.assertEqual(h[m.start():m.end()], m.group().translate(dasar.AD))
            else:
                self.assertIn(h[m.start():m.end()], (m.group(), m.group().translate(dasar.AD)))
        self.assertEqual(h.translate(dasar.ANGKA_LATIN), s.translate(dasar.ANGKA_LATIN))
        for a, z in tautan:
            self.assertEqual(h[a:z], s[a:z])

    @seed(BENIH)
    @ACAK
    @given(st.text(alphabet="0123456789٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹²³¹①⑴٫a -", max_size=4))
    def test_angka(self, s):
        """DIUJI: `dasar.angka` tidak pernah galat: deret angka (0-9، ٠-٩، ۰-۹) = int-nya, selain itu apa adanya."""
        hasil = dasar.angka(s)
        self.assertEqual(hasil, int(s) if s and all(c in "0123456789٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹" for c in s) else s)

    @seed(BENIH)
    @ACAK
    @given(st.lists(st.sampled_from(["a", "1", "كتاب", "علم", "12"]), max_size=6),
           st.lists(st.sampled_from(["a", "1", "كتاب", "علم", "12"]), max_size=8))
    def test_termuat(self, bagian, baris):
        """DIUJI: `termuat(a, b)` <=> a tidak kosong dan deret kata a ada utuh berurutan di b."""
        pisah = lambda x: "\0" + "\0".join(x) + "\0"
        self.assertEqual(cek_rujukan.termuat(bagian, baris), bool(bagian) and pisah(bagian) in pisah(baris))

    @seed(BENIH)
    @ACAK
    @given(TEKS)
    def test_kata_rujukan(self, s):
        """DIUJI: tiap kata `kata_rujukan` hanya angka, huruf Latin kecil, atau huruf ء-ي (yang dibandingkan `termuat`),
        dan tidak kosong bila masukan memuat angka, huruf Latin, atau huruf Arab yang tersisa di `norm`."""
        hasil = cek_rujukan.kata_rujukan(s)
        for k in hasil:
            self.assertRegex(k, r"^(?:[0-9]+|[a-z]+|[ء-ي]+)$")
        if re.search(r"[0-9A-Za-z]", s.translate(dasar.ANGKA_LATIN)) or norma.norm(s):
            self.assertTrue(hasil, s)

    @seed(BENIH)
    @ACAK
    @given(st.lists(st.tuples(st.text(alphabet="ابت كلم.،", max_size=6), st.text(alphabet="ابت كلم.،", max_size=6),
                              st.sampled_from(["«»", '""', "“”"])), max_size=5),
           st.text(alphabet="ابت كلم.،", max_size=6))
    def test_kutipan_semua(self, potong, ekor):
        """DIUJI: tiap kutipan «…» / "…" / “…” di teks dikembalikan `kutipan_semua` isinya, urut, tanpa yang terlewat
        (kutipan yang terlewat = tidak dicek sama sekali)."""
        teks = "".join(p + t[0] + i + t[1] for p, i, t in potong) + ekor
        self.assertEqual(petik.kutipan_semua(teks), [i for _, i, _ in potong])

    @seed(BENIH)
    @ACAK
    @given(st.lists(st.sampled_from(KATA), min_size=1, max_size=12), st.data())
    def test_cocok_potongan(self, kata, data):
        """DIUJI: potongan kata utuh dari teks satu halaman kitab selalu ditemukan `cocok.tempat` (utuh=True) di halaman
        itu: kutipan yang benar tidak jadi GAGAL palsu."""
        i = data.draw(st.integers(0, len(kata) - 1))
        q = " ".join(kata[i:data.draw(st.integers(i + 1, len(kata)))])
        p = {"body": " ".join(kata), "page_num": 7}
        self.assertEqual(cocok.tempat(p, norma.padat(q), utuh=True, kata=cocok.kata_dalam(q)), (7, 7), q)

    def test_ayat_sama_semua_surah(self):
        """TERBUKTI untuk seluruh 114 surat: rujukan berbatas kurung (`[سورة …]`, `[…]`, `[من سورة …]`, `[الآية 1 من سورة …]`)
        selalu cocok dengan `{Q:i:1}` (termasuk «المؤمنون» dan «الرحمن» yang memuat huruf «من»), dan surat satu huruf
        («ق», «ص») tidak cocok dengan surat lain."""
        for i, surah in enumerate(dasar.SURAH, 1):
            for ruj in (f"[{surah}: 1]", f"[سورة {surah}: 1]", f"[من سورة {surah}: 1]", f"[الآية 1 من سورة {surah}]"):
                self.assertTrue(cek_ayat.ayat_sama([f"{i}:1"], "نص مختلف تماما", [ruj]), (i, surah, ruj))
        self.assertFalse(cek_ayat.ayat_sama(["50:1"], "نص مختلف تماما", ["[البقرة: 1]"]))
        self.assertFalse(cek_ayat.ayat_sama(["23:1"], "نص مختلف تماما", ["[الرحمن: 1]"]))
        self.assertFalse(cek_ayat.ayat_sama(["55:1"], "نص مختلف تماما", ["[المؤمنون: 1]"]))

    def test_mirip_ayat_halaman_panjang(self):
        """TERBUKTI untuk batas halaman panjang: `mirip_ayat(..., batas=None)` tetap menemukan ayat >=10 huruf pada
        halaman >3000 huruf `padat`, tetapi tidak meloloskan ayat 1 huruf (`50:1` «ق») secara kebetulan."""
        panjang = ("كلام عام في المسألة الفقهية " * 250) + "الحمد لله رب العالمين"
        self.assertGreater(len(norma.padat(panjang)), 3000)
        self.assertFalse(cek_ayat.mirip_ayat("1:2", panjang))
        self.assertTrue(cek_ayat.mirip_ayat("1:2", panjang, batas=None))
        self.assertFalse(cek_ayat.mirip_ayat("50:1", panjang, batas=None))

    def test_bukan_invarian(self):
        """Yang BUKAN invarian, dengan contoh terkecilnya:
        - `norm` tidak idempoten: kalimat hormat dibuang sekali lintas, jadi yang tersusun dari sisa pembuangan tetap
          ada («رحمه رحمه الله الله» -> «رحمه الله» -> «»). `norm` hanya dipakai sekali pada kutipan dan kitab.
        - `norm` potongan bukan potongan `norm`: kutipan yang memotong kalimat hormat («الله عز») tidak dibuang
          seperti di kitab («الله عز وجل» -> «الله»)."""
        sekali = norma.norm("رحمه رحمه الله الله")
        self.assertEqual((sekali, norma.norm(sekali)), ("رحمه الله", ""))
        self.assertNotIn(norma.norm("الله عز"), norma.norm("الله عز وجل"))


# --------------------------------------------------------------------------------------------------------- folder kerja
class FolderKerja(unittest.TestCase):
    def test_keadaan_dan_perpindahan(self):
        """TERBUKTI untuk tiap gabungan penanda (SEMENTARA dan SIMPAN masing-masing tidak ada / berkas / folder) di folder
        asli: SIMPAN menang; SEMENTARA hanya dari penanda berkas; selain itu ASING. `buang` menghapus seluruh folder
        hanya dari SEMENTARA, keadaan lain ditolak ValueError tanpa satu berkas pun hilang; `simpan` dari keadaan apa
        pun = SIMPAN tanpa menghapus isi. (Tautan folder dan penanda tautan: `uji_audit`.)
        BUKAN invarian: `simpan` di folder yang penanda SIMPAN-nya berupa folder = OSError (menulis berkas penanda).
        Tidak terjangkau: `rakit` hanya memanggil `simpan` pada folder yang baru dibuat `buat`, dan keadaannya sudah
        SIMPAN (tidak dibuang) sebelum dipanggil."""
        FK = rakit.FolderKerja
        n = 0
        with tempfile.TemporaryDirectory(prefix="bahts-invarian-") as t:
            for sementara, simpan, aksi in itertools.product(
                    ("tidak", "berkas", "folder"), ("tidak", "berkas", "folder"), ("lihat", "buang", "simpan")):
                d = Path(t) / f".rakit-{n}"
                d.mkdir()
                (d / "isi.docx").write_text("isi", encoding="utf8")
                for nama, bentuk in ((FK.SEMENTARA, sementara), (FK.SIMPAN, simpan)):
                    if bentuk == "berkas":
                        (d / nama).write_text("x", encoding="utf8")
                    elif bentuk == "folder":
                        (d / nama).mkdir()
                harap = (FK.Keadaan.SIMPAN if simpan != "tidak" else
                         FK.Keadaan.SEMENTARA if sementara == "berkas" else FK.Keadaan.ASING)
                k = FK(d)
                with self.subTest(sementara=sementara, simpan=simpan, aksi=aksi):
                    self.assertIs(k.keadaan(), harap)
                    if aksi == "buang":
                        if harap is FK.Keadaan.SEMENTARA:
                            self.assertTrue(k.buang())
                            self.assertFalse(d.exists())
                        else:
                            self.assertRaises(ValueError, k.buang)
                            self.assertEqual((d / "isi.docx").read_text(encoding="utf8"), "isi")
                    elif aksi == "simpan" and simpan == "folder":
                        self.assertRaises(OSError, k.simpan)  # bukan invarian (docstring)
                    elif aksi == "simpan":
                        k.simpan()
                        self.assertIs(k.keadaan(), FK.Keadaan.SIMPAN)
                        self.assertEqual((d / "isi.docx").read_text(encoding="utf8"), "isi")
                n += 1
        print(f"\nfolder kerja: {n} gabungan diperiksa", file=sys.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
