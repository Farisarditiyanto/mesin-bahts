# SPDX-License-Identifier: AGPL-3.0-or-later
"""Invarian yang tersirat di kode murni bermasukan banyak, yang menentukan apa yang dicetak atau diputuskan.

Tiap invarian = satu kalimat di docstring tesnya, dengan jenis buktinya:
- TERBUKTI (domain terbatas): seluruh masukan domain yang disebut dicoba satu per satu; untuk domain itu = bukti.
- DIUJI (hypothesis, benih dikunci): bukti acak, bukan bukti; masukannya tak terbatas.
Fungsinya dipanggil langsung (bukan lewat `bahts.py`): masing-masing fungsi murni yang keluarannya langsung dicetak
atau jadi putusan, dan jumlah masukannya (jutaan) tidak terjangkau lewat proses CLI.

`python .github/uji_invarian.py --penuh` = domain faraid besar (52.907.903 masalah, satu proses per inti CPU):
bukan bagian CI, angka dan lamanya ditulis di PR."""
import dataclasses, itertools, multiprocessing, os, re, sys, tempfile, unittest
from unittest import mock
from pathlib import Path

from hypothesis import HealthCheck, given, seed, settings, strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mesin"))
import cek_ayat, cek_rujukan, cocok, dasar, norma, olah, petik, rakit, tahap
from sisipan.mawarith import WARATHA, BelumDidukung, hitung

PENUH = "--penuh" in sys.argv
if PENUH:
    sys.argv.remove("--penuh")

# ---------------------------------------------------------------------------------------------------------------- faraid
USUL = {2, 3, 4, 6, 8, 12, 24}  # أصول المسائل السبعة (tanpa الجد مع الإخوة, yang BelumDidukung)
AWL = {6: {7, 8, 9, 10}, 12: {13, 15, 17}, 24: {27}}  # tiap أصل yang bisa عول dan ke mana saja
ENAM = ("زوج", "زوجة", "أب", "أم", "ابن", "بنت")  # tidak pernah terhalang حجب حرمان
SAUDARA = ("أخ شقيق", "أخت شقيقة", "أخ لأب", "أخت لأب")
UMM = ("أخ لأم", "أخت لأم")
EKOR = ("ابن أخ شقيق", "ابن أخ لأب", "عم شقيق", "عم لأب", "ابن عم شقيق", "ابن عم لأب")
BERBILANG = ("ابن", "بنت", "ابن ابن", "بنت ابن") + SAUDARA + UMM  # jumlah 1 dan 2 diputus berbeda
TUNGGAL = ("أب", "أم", "جد", "جدة لأب", "جدة لأم")


def domain(jumlah, ekor, pasangan, r=0, n=1):
    """Semua masalah: tiap waris BERBILANG 0..jumlah, TUNGGAL 0/1, paling banyak satu waris EKOR (dari `ekor`), dan satu
    pilihan `pasangan` ({} = tanpa suami/istri); hanya yang ke-i dengan i % n == r (potongan satu proses `--penuh`)."""
    sumbu = [pasangan] + [(0, 1)] * len(TUNGGAL) + [range(jumlah + 1)] * len(BERBILANG) + [(None,) + tuple(ekor)]
    for p, *t, e in itertools.islice(itertools.product(*sumbu), r, None, n):
        w = dict(p)
        w.update((k, c) for k, c in zip(TUNGGAL + BERBILANG, t) if c)
        if e:
            w[e] = 1
        if w:
            yield w


PASANGAN = ({}, {"زوج": 1}, {"زوجة": 1}, {"زوجة": 2})
DOMAIN_CI = dict(jumlah=1, ekor=("عم شقيق",), pasangan=PASANGAN[:3])
DOMAIN_PENUH = dict(jumlah=2, ekor=EKOR, pasangan=PASANGAN)


def ukuran(jumlah, ekor, pasangan):
    """Jumlah masalah `domain` (tanpa masalah kosong)."""
    return len(pasangan) * 2 ** len(TUNGGAL) * (jumlah + 1) ** len(BERBILANG) * (len(ekor) + 1) - 1


def khilaf(w):
    """Masalah khilaf yang boleh ditolak: الجد مع الإخوة، المشتركة، atau hanya suami/istri yang ada."""
    ada = lambda *k: any(w.get(x) for x in k)
    jadd_ikhwa = ada("جد") and not ada("أب", "ابن", "ابن ابن") and ada(*SAUDARA)
    musytarakah = ada("زوج") and ada("أم", "جدة لأب", "جدة لأم") and sum(w.get(k, 0) for k in UMM) >= 2 and ada("أخ شقيق")
    return jadd_ikhwa or musytarakah or set(w) <= {"زوج", "زوجة"}


def pelanggaran(w):
    """Kalimat tiap invarian faraid yang dilanggar `hitung(w)`; [] = semua terpenuhi."""
    try:
        h = hitung(w)
    except BelumDidukung:
        return [] if khilaf(w) else ["BelumDidukung hanya untuk masalah khilaf"]
    salah = []
    bagian = {b.kunci: b.bagian for b in h.baris}
    label = {b.kunci: b.label for b in h.baris}
    if [b.kunci for b in h.baris] != [k for k in WARATHA if k in w] or any(b.jumlah != w[b.kunci] for b in h.baris):
        salah.append("tiap waris masukan tepat satu baris, urut WARATHA, jumlahnya sama")
    if min(bagian.values()) < 0 or sum(bagian.values()) != 1:
        salah.append("bagian tiap waris >= 0 dan jumlahnya tepat 1")
    if any(bool(b.hajib) != (b.label == "محجوب") or b.hajib and b.bagian for b in h.baris):
        salah.append("محجوب <=> tercatat penghalangnya, dan bagiannya 0")
    if any(b.hajib and label.get(b.hajib, "محجوب") == "محجوب" for b in h.baris):
        salah.append("penghalang ada di masalah dan tidak terhalang (المحجوب لا يحجب)")
    if any(bagian[k] <= 0 for k in ENAM if k in w):
        salah.append("الزوجان والأبوان والابن والبنت selalu mendapat bagian")
    if not {"": h.akhir == h.asl, "عول": h.akhir > h.asl,
            "رد": h.akhir < h.asl or any(k in w for k in ("زوج", "زوجة"))}.get(h.hal, False):
        salah.append("hal cocok dengan asl/akhir: tanpa hal sama, عول naik, رد tanpa suami/istri turun")
    asabah = all(b.label == "الباقي تعصيبًا" for b in h.baris if b.bagian)
    if not (h.asl == _kepala(h) if asabah else h.asl in USUL):
        salah.append("أصل المسألة salah satu أصول السبعة, atau jumlah kepala kalau semuanya عصبة")
    if h.hal == "عول" and h.akhir not in AWL.get(h.asl, ()):
        salah.append("عول hanya 6->7/8/9/10, 12->13/15/17, 24->27")
    if any((h.saham(b) / b.jumlah).denominator != 1 for b in h.baris):
        salah.append("التصحيح: saham tiap orang bilangan bulat")
    if any(all((dataclasses.replace(h, tashih=h.tashih // p).saham(b) / b.jumlah).denominator == 1 for b in h.baris)
           for p in _prima(h.tashih)):
        salah.append("التصحيح pengali terkecil")
    for lk, pr in (("ابن", "بنت"), ("ابن ابن", "بنت ابن"), ("أخ شقيق", "أخت شقيقة"), ("أخ لأب", "أخت لأب")):
        if bagian.get(lk) and bagian.get(pr) and bagian[lk] / w[lk] != 2 * bagian[pr] / w[pr]:
            salah.append("للذكر مثل حظ الأنثيين")
    if bagian.get("أخ لأم") and bagian.get("أخت لأم") and bagian["أخ لأم"] / w["أخ لأم"] != bagian["أخت لأم"] / w["أخت لأم"]:
        salah.append("أولاد الأم: الذكر كالأنثى")
    if hitung(dict(reversed(w.items()))) != h:
        salah.append("hasil tidak bergantung urutan masukan")
    if "أخ شقيق" in w and "ابن" not in w and bagian["أخ شقيق"] < bagian_dari(hitung(w | {"ابن": 1}), "أخ شقيق"):
        salah.append("menambah ابن tidak menambah bagian أخ شقيق")
    return salah


def _kepala(h):
    """Jumlah kepala عصبة yang mendapat: laki-laki dua kepala kalau berbagi dengan perempuan."""
    dapat = [b for b in h.baris if b.bagian]
    campur = len({WARATHA[b.kunci][1] for b in dapat}) > 1
    return sum(b.jumlah * (2 if campur and WARATHA[b.kunci][1] else 1) for b in dapat)


def _prima(n):
    p, out = 2, []
    while p * p <= n:
        if n % p == 0:
            out.append(p)
            while n % p == 0:
                n //= p
        p += 1
    return out + ([n] if n > 1 else [])


def bagian_dari(h, k):
    return next(b.bagian for b in h.baris if b.kunci == k)


def periksa(args):
    """Potongan ke-r dari n domain `dom`: {invarian yang dilanggar: [jumlah masalah, contoh pertama]}."""
    r, n, dom = args
    hasil = {}
    for w in domain(**dom, r=r, n=n):
        for s in pelanggaran(w):
            hasil.setdefault(s, [0, w])[0] += 1
    return hasil


class Faraid(unittest.TestCase):
    def test_domain(self):
        """TERBUKTI untuk DOMAIN_CI (tiap waris 0/1, ekor عصبة hanya عم شقيق 0/1, tanpa suami/istri, زوج, atau satu
        زوجة; 196.607 masalah) dan, lewat `--penuh`, DOMAIN_PENUH (tiap waris BERBILANG 0..2, TUNGGAL 0/1, paling banyak satu ekor
        عصبة, tanpa/زوج/زوجة 1/زوجة 2): tiap masalah ditolak BelumDidukung hanya kalau khilaf, selain itu memenuhi
        seluruh invarian di `pelanggaran`."""
        dom, n = DOMAIN_PENUH if PENUH else DOMAIN_CI, os.cpu_count() or 1
        with multiprocessing.Pool(n) as pool:  # satu potongan domain per inti CPU
            potong = pool.map(periksa, [(r, n, dom) for r in range(n)])
        hasil = {}
        for d in potong:
            for s, (c, w) in d.items():
                hasil.setdefault(s, [0, w])[0] += c
        print(f"\nfaraid: {ukuran(**dom)} masalah diperiksa", file=sys.stderr)
        self.assertEqual(hasil, {})

    def test_bukan_invarian(self):
        """Yang BUKAN invarian (perilaku yang memang benar menurut faraid), dicatat dengan contoh terkecilnya:
        - menambah waris bisa menambah bagian waris lain: ابن menghapus عول (زوج 1/5 -> 1/4), dan الأخ المبارك
          (أخ لأب membuat أخت لأب yang terhalang dua أخت شقيقة ikut mendapat);
        - رد bersama suami/istri bisa menaikkan akhir di atas asl (زوجة وبنت وأم: 24 -> 32, جامعة مسألة الزوجية والرد)."""
        dasar = {"زوج": 1, "أب": 1, "أم": 1, "بنت": 2}
        self.assertLess(bagian_dari(hitung(dasar), "زوج"), bagian_dari(hitung(dasar | {"ابن": 1}), "زوج"))
        dasar = {"أخت شقيقة": 2, "أخت لأب": 1}
        self.assertLess(bagian_dari(hitung(dasar), "أخت لأب"), bagian_dari(hitung(dasar | {"أخ لأب": 1}), "أخت لأب"))
        h = hitung({"زوجة": 1, "بنت": 1, "أم": 1})
        self.assertEqual((h.hal, h.asl, h.akhir), ("رد", 24, 32))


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


# --------------------------------------------------------------------------------------------------------------- tahap
def _verba(cmd, jalur):
    """«cek»/«rakit»/«bukti» dari perintah `dasar.perintah` untuk bahts `jalur`, beserta sisa sesudah jalurnya."""
    m = re.search(rf' (\w+) "{re.escape(jalur)}"(.*)$', cmd)
    return m.group(1), m.group(2).strip()


class Tahap(unittest.TestCase):
    def test_berikutnya(self):
        """TERBUKTI untuk seluruh keadaan (galat 0/1 × perhatian 0/1 × tertolak × diterima × rakit BEBAS/JALAN sini/JALAN
        lain/YATIM × hasil utuh 4 keadaan, ada-tidaknya laporannya × tanpa/dengan potongan --fasl 4 keadaan × mana yang
        terakhir): tepat satu BERIKUTNYA; tanpa perintah hanya selama rakit bahts ini jalan; `rakit` hanya dari naskah
        LOLOS dengan hasil terakhir yang tidak TERKINI (bersama bendera --fasl-nya); `bukti` (siap lapor) hanya dari
        naskah LOLOS dengan hasil terakhir TERKINI; naskah GAGAL/PERHATIAN = `cek` (GAGAL bertolak: `--jejak`)."""
        n = 0
        # PATH kosong: `dasar.perintah` mencari python di PATH tiap langkah (±10 ms di PATH panjang); perintahnya tetap
        with tempfile.TemporaryDirectory(prefix="bahts-invarian-") as t, mock.patch.dict(os.environ, {"PATH": ""}):
            for galat, perhatian, tertolak, diterima, (rakit, sini), utuh, fasl, baru in itertools.product(
                    (0, 1), (0, 1), (False, True), (0, 1),
                    ((tahap.Rakit.BEBAS, False), (tahap.Rakit.JALAN, True), (tahap.Rakit.JALAN, False),
                     (tahap.Rakit.YATIM, False)),
                    _produk(), (None,) + _produk(), ("utuh", "fasl")):
                d = Path(t) / f"{utuh[1]}-{fasl and fasl[1]}-{baru}"  # isi folder hanya bergantung pada ini
                d.mkdir(exist_ok=True)
                hasil = [_buat(d, "laporan.txt", utuh, "")] + ([_buat(d, "laporan-fasl1.txt", fasl, "--fasl 1")] if fasl else [])
                ada = [p for p in hasil if p.laporan.is_file()]
                if len(ada) == 2:  # yang `baru` dirakit paling akhir
                    lama = hasil[0] if baru == "fasl" else hasil[1]
                    os.utime(lama.laporan, (1, 1))
                elif baru == "fasl":
                    continue  # urutan hanya berarti kalau keduanya ada
                k = tahap.Keadaan(jalur="bahts/x", naskah=tahap.naskah(galat, perhatian), galat=galat, perhatian=perhatian,
                                  tertolak=tertolak, hasil=hasil, rakit=rakit, rakit_sini=sini, diterima=diterima)
                penentu = max(ada, key=lambda p: p.laporan.stat().st_mtime) if ada else hasil[0]
                n += 1
                keluaran = "\n".join(tahap.baris(k))
                langkah = re.findall(r"^BERIKUTNYA: (.+)(?:\n  -> (.+))?", keluaran, re.M)
                with self.subTest(naskah=k.naskah, tertolak=tertolak, rakit=rakit, sini=sini, baru=baru,
                                  hasil=[(p.keadaan, p.bendera, p.laporan.is_file()) for p in hasil]):
                    self.assertEqual(len(langkah), 1)
                    apa, cmd = langkah[0][0], langkah[0][1] or ""
                    self.assertTrue(apa)
                    if rakit is tahap.Rakit.JALAN and sini:
                        self.assertEqual(cmd, "")
                        continue
                    verba, sisa = _verba(cmd, "bahts/x")
                    if galat:
                        self.assertEqual((verba, sisa), ("cek", "--jejak" if tertolak else ""))
                    elif perhatian:
                        self.assertEqual((verba, sisa), ("cek", ""))
                    elif penentu.keadaan is tahap.Hasil.TERKINI:
                        self.assertEqual((verba, sisa), ("bukti", ""))
                    else:
                        self.assertEqual((verba, sisa), ("rakit", penentu.bendera))
        print(f"\ntahap: {n} keadaan diperiksa", file=sys.stderr)


def _produk():
    """(keadaan hasil, laporannya ada): BELUM boleh dengan atau tanpa laporan, keadaan lain selalu berlaporan."""
    return tuple((h, ada) for h in tahap.Hasil for ada in (False, True) if ada or h is tahap.Hasil.BELUM)


def _buat(d, nama, produk, bendera):
    keadaan, ada = produk
    if ada:
        (d / nama).write_text("x", encoding="utf8")
    return tahap.Produk(d / nama, keadaan, d / "x.pdf", bendera)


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
