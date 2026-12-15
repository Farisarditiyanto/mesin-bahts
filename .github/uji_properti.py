# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tiap bug yang pernah diperbaiki di `mesin/` sebagai tes properti: `hypothesis` membangkitkan ragam masukan yang
melahirkan bug itu (bukan satu kasus harfiah), lalu memeriksa aturan yang dipulihkan perbaikannya. Pintu masuknya
`cek` di salinan mesin di TEMP (CLI dalam proses, ±20 ms per naskah: bahan rakit JSON dan laporan yang dibaca rakit
dan pemakai). `pustaka` dijalankan sebagai proses: kartu kitabnya diingat dalam proses. Benih tetap (derandomize)
dan tanpa basis data contoh, jadi hasilnya sama di tiap komputer."""
import hashlib, json, os, re, sys, tempfile, unicodedata, unittest
from pathlib import Path

from hypothesis import HealthCheck, assume, given, settings, strategies as st

from bantu import SAMPUL_UJI, bahts, cli_dalam_proses, salin_mesin

if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding="utf8")
settings.register_profile("bahts", derandomize=True, database=None, deadline=None, max_examples=40,
                          suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much])
settings.load_profile("bahts")

_SEMENTARA = tempfile.TemporaryDirectory(prefix="bahts-properti-")
AKAR = Path(_SEMENTARA.name)
salin_mesin(AKAR, ("_meta", "11223"), huruf=False)

FOLDER = AKAR / "u"
FOLDER.mkdir()
_BAHAN = AKAR / "mesin" / "_tmp" / (hashlib.sha256(os.path.normcase(str(FOLDER.resolve())).encode("utf8")).hexdigest() + ".json")

HURUF_ARAB = "ابتثجحخدذرزسشصضطظعغفقكلمنهوي"
kata_arab = st.text(HURUF_ARAB, min_size=2, max_size=7)
kata_latin = st.text("abcdefghijklmnopqrstuvwxyz", min_size=2, max_size=8)
# huruf Latin transliterasi Arab (ALA-LC): yang tidak ada di a-z
HURUF_TRANSLIT = "āīūḥṣḍṭẓḏṯġʿʾ"
kata_translit = st.text("abdefhiklmnqrstuwyz" + HURUF_TRANSLIT, min_size=2, max_size=8).filter(lambda k: k[0] not in "ʿʾ")


def naskah(isi="كلام الباحث هنا.", pustaka=("كتاب التجربة، فلان، د.ت.",), data=""):
    """Bahts terkecil yang lolos `cek` tanpa kitab: isi = matan الفصل الأول, pustaka = baris #R."""
    return (SAMPUL_UJI + "@judul: مثال\n" + data + "\n#K المقدمة\nهذا نص قصير للتجربة.\n\n#F الفصل الأول\n" + isi
            + "\n\n#K الخاتمة\nالنتائج.\n\n#R المصادر والمراجع\n" + "\n".join(pustaka) + "\n")


def cek(teks):
    """`cek` seperti pemakai; (kode, laporan, bahan rakit JSON atau None kalau `cek` tidak menulisnya)."""
    bahan = _BAHAN
    bahan.unlink(missing_ok=True)
    (FOLDER / "naskah.txt").write_text(teks, encoding="utf8")
    kode, out, err = cli_dalam_proses(AKAR, "cek", "u")
    laporan = out + err
    assert "Traceback" not in laporan and "GALAT MESIN" not in laporan, laporan
    return kode, laporan, json.loads(bahan.read_text(encoding="utf8")) if bahan.exists() else None


def teks_runs(runs, fn="^"):
    return "".join(r.get("t", "") if "fn" not in r else fn for r in runs)


class PustakaKembar(unittest.TestCase):
    """8d222b7: kunci «baris kembar» hanya huruf Arab, jadi dua rujukan #R Latin yang berbeda dianggap kembar (GAGAL).
    Aturannya: baris #R kembar hanya kalau hurufnya sama (tanpa beda besar-kecil, diakritik, dan tanda baca)."""

    @staticmethod
    def huruf(baris):
        polos = "".join(c for c in unicodedata.normalize("NFKD", baris.casefold()) if not unicodedata.combining(c))
        return re.findall(r"[^\W_]+", polos)

    rujukan = st.builds(lambda a, b, c, t: f"{a.capitalize()}, {b} {c}, {t}.", kata_translit, kata_translit,
                        kata_translit, st.integers(1900, 2030))

    @st.composite
    def bertukar_huruf(draw, rujukan=rujukan):
        """Dua rujukan yang hanya berbeda satu huruf: huruf transliterasi juga huruf («Ḥasan» bukan «Ṣasan»)."""
        r = draw(rujukan)
        i = draw(st.sampled_from([i for i, c in enumerate(r) if c.isalpha()]))
        return [r, r[:i] + draw(st.sampled_from("abhsdtzāīūḥṣḍṭẓ")) + r[i + 1:]]

    @given(st.one_of(st.lists(rujukan, min_size=2, max_size=4), bertukar_huruf()))
    def test_rujukan_latin_berbeda_tidak_kembar(self, rujukan):
        assume(len({tuple(self.huruf(r)) for r in rujukan}) == len(rujukan))
        _, laporan, _ = cek(naskah(pustaka=["كتاب التجربة، فلان، د.ت.", *rujukan]))
        self.assertNotIn("baris kembar", laporan)

    @given(rujukan, st.booleans())
    def test_rujukan_latin_sama_kembar(self, r, besar):
        _, laporan, _ = cek(naskah(pustaka=["كتاب التجربة، فلان، د.ت.", r, r.upper() if besar else r]))
        self.assertIn("baris kembar", laporan)


class PustakaUrut(unittest.TestCase):
    """9e4715f (#261), ca3fa90 (#246), 361ef1c: urutan المصادر di bahan rakit."""

    @staticmethod
    def urut(pustaka, data=""):
        _, laporan, bahan = cek(naskah(pustaka=pustaka, data=data))
        assert bahan is not None, laporan
        return bahan["pustaka"]

    @given(st.lists(kata_arab, min_size=1, max_size=3), st.lists(kata_arab, min_size=1, max_size=2), kata_arab, kata_arab)
    def test_judul_pendek_sebelum_judul_panjang(self, judul, tambah, p1, p2):
        """«الكتاب، سيبويه» sebelum «الكتاب الفريد…»: judul yang jadi awal judul lain naik duluan."""
        pendek, panjang = " ".join(judul), " ".join(judul + tambah)
        a, b = f"{pendek}، {p1}، د.ت.", f"{panjang}، {p2}، د.ت."
        urut = self.urut([b, a])
        self.assertLess(urut.index(a), urut.index(b))

    @staticmethod
    def hias(kata, pilih):
        """Kata Latin yang sama bagi pembaca katalog: huruf besar, diakritik, ʿain/hamzah, dan «al-» di depan."""
        aksen = {"a": "ā", "i": "ī", "u": "ū", "h": "ḥ", "s": "ṣ", "d": "ḍ", "t": "ṭ", "z": "ẓ"}
        out = "".join((aksen.get(c, c) if pilih.draw(st.booleans()) else c) for c in kata)
        out = "".join(c.upper() if pilih.draw(st.booleans()) else c for c in out)
        if pilih.draw(st.booleans()):
            out = pilih.draw(st.sampled_from(["ʿ", "ʾ", "’"])) + out
        if pilih.draw(st.booleans()):
            out = pilih.draw(st.sampled_from(["al-", "Al-", "el-"])) + out
        return out

    @given(st.lists(kata_latin, min_size=2, max_size=5, unique=True), st.lists(kata_arab, min_size=1, max_size=3, unique=True),
           st.data())
    def test_arab_dulu_latin_urut_tanpa_hiasan(self, latin, arab, pilih):
        """Rujukan Arab sebelum rujukan Latin; urutan Latin tidak berubah oleh huruf besar, diakritik, ʿ/ʾ, «al-»."""
        assume(not any(a.startswith(b) or b.startswith(a) for a in latin for b in latin if a != b))
        polos = [f"{k}, Kitab, 2001." for k in latin]
        dihias = [f"{self.hias(k, pilih)}, Kitab, 2001." for k in latin]
        baris_arab = [f"{k} التجربة، فلان، د.ت." for k in arab]
        urut_polos = self.urut([*polos, *baris_arab])
        urut_hias = self.urut([*dihias, *baris_arab])
        jumlah_arab = len(baris_arab)
        self.assertTrue(all(re.search("[؀-ۿ]", p) for p in urut_hias[:jumlah_arab]), urut_hias)
        self.assertEqual([polos.index(p) for p in urut_polos[jumlah_arab:]],
                         [dihias.index(p) for p in urut_hias[jumlah_arab:]], (urut_polos, urut_hias))


class PustakaTebal(unittest.TestCase):
    """e3b0de2 (#266): @pustaka_gaya: judul_tebal menebalkan judul baris Arab; rujukan asing yang berekor Arab
    («Pengarang. Judul … اطلع عليه في …») sempat ikut ditebalkan awalnya."""

    @given(st.lists(st.one_of(
        st.builds(lambda j, p: f"{' '.join(j)}، {p}، د.ت.", st.lists(kata_arab, min_size=1, max_size=3), kata_arab),
        st.builds(lambda a, j, e: f"{a.capitalize()}. {j.capitalize()} {e}" + ("." if e else ""),
                  kata_latin, kata_latin, st.sampled_from(["", "اطلع عليه في ١٤٤٥هـ", "، ترجمة فلان"]))),
        min_size=1, max_size=4, unique=True))
    def test_judul_tebal_hanya_judul_arab(self, pustaka):
        _, laporan, bahan = cek(naskah(pustaka=pustaka, data="@pustaka_gaya: judul_tebal\n"))
        self.assertIsNotNone(bahan, laporan)
        for asal, cetak in zip(bahan["pustaka"], bahan["cetak"]["pustaka_tebal"]):
            self.assertEqual(cetak.replace("**", ""), asal)  # tidak ada huruf yang hilang atau bertambah
            judul = re.match(r"\s*([^،.]*[^،.\s])", asal)[1]
            if re.search("[؀-ۿ]", judul):
                self.assertTrue(cetak.startswith(f"**{judul}**"), (asal, cetak))
            else:
                self.assertEqual(cetak, asal)


class Latin(unittest.TestCase):
    """6a4f8c4 (#253): pola Latin bahan rakit (rakit.ps1 mencetak tiap rentangnya kiri-ke-kanan, Times New Roman)
    memotong rujukan Latin di «…» dan «[»/«]» dan meninggalkan tanda petik di ujungnya, lalu Word menukar potongannya.
    Aturannya: satu rujukan Latin = satu rentang utuh; petik lurus di tepinya tetap milik kalimat Arab."""

    kata = st.one_of(kata_translit, st.integers(1, 2030).map(str))
    sambung = st.sampled_from([" ", ", ", " … ", "… ", ": ", " – ", "; ", " & "])

    @st.composite
    def rujukan(draw, kata=kata, sambung=sambung):
        s = draw(kata_translit)
        for _ in range(draw(st.integers(1, 5))):
            buka, tutup = draw(st.sampled_from([("", ""), ("", ""), ("[", "]"), ("(", ")")]))
            s += draw(sambung) + buka + draw(kata) + tutup
        if draw(st.booleans()):
            s = f"“{s}”"
        if draw(st.booleans()):
            s += draw(st.sampled_from(["’s", "’"]))
        return s

    @given(rujukan(), st.booleans())
    def test_rujukan_latin_satu_rentang(self, rujukan, petik_lurus):
        isi = f'قال: "{rujukan}"' if petik_lurus else f"انظر: {rujukan}"
        _, laporan, bahan = cek(naskah(f"كلام الباحث[^{isi}.]."))
        self.assertIsNotNone(bahan, laporan)
        teks = teks_runs(bahan["catatan"][0]["runs"])
        rentang = [m[0] for m in re.finditer(bahan["latin"], teks)]
        self.assertEqual(rentang, [rujukan], teks)


class Daftar(unittest.TestCase):
    """59259a1: label pertama daftar «#- alif» tercetak «ا-», bukan «أ-» (أ ب ت ث)."""

    @given(st.lists(st.tuples(st.integers(1, 3), st.booleans()), min_size=1, max_size=30))
    def test_alif_mulai_hamzah(self, butir):
        baris, tingkat = [], 0
        for t, jenis in butir:
            t = min(t, tingkat + 1)
            baris.append(f"#{'-' * t} {'alif ' if jenis or t > tingkat else ''}بند")
            tingkat = t
        _, laporan, bahan = cek(naskah("\n".join(baris)))
        if bahan is None:  # lebih dari 28 butir setingkat: GAGAL «pakai raqm»
            self.assertIn("paling banyak", laporan)
            return
        daftar = [(b["daftar"]["tingkat"], b["runs"][0]["t"].strip()) for b in bahan["blok"] if "daftar" in b]
        induk = []  # label setingkat di bawah induk yang sama
        for t, label in daftar:
            del induk[t:]
            induk += [[] for _ in range(t - len(induk))]
            saudara = induk[t - 1]
            self.assertNotIn(label, saudara)
            if not saudara:
                self.assertEqual(label, "أ-")
            self.assertFalse(label.startswith("ا"), label)
            saudara.append(label)


class Harakat(unittest.TestCase):
    """087c491 dan d043d39: kata kunci berharakat («المُقَدِّمَة»، «سُورَة»، «المُلَخَّص باللغة الإنجليزيَّة») tidak
    dikenali, jadi putusan `cek` dan rencana cetak berubah. Aturannya: harakat dan ejaan ا/أ، ة/ه tidak mengubah apa pun."""

    HARAKAT = "ًٌٍَُِّْـ"

    @classmethod
    def naskah_kunci(cls, ubah):
        return (SAMPUL_UJI + "@judul: مثال\n\n#K " + ubah("الملخص") + "\nملخص قصير.\n\n#K " + ubah("الملخص")
                + " " + ubah("باللغة") + " " + ubah("الإنجليزية") + "\nملخص آخر.\n\n#K " + ubah("المقدمة")
                + "\nهذا نص قصير للتجربة.\n\n#F الفصل الأول\nقال الله تعالى: {Q:1:2}[^" + ubah("سورة")
                + " الفاتحة، آية: ٢.].\n\n#K الخاتمة\nالنتائج.\n\n#R المصادر والمراجع\nالقرآن الكريم.\n")

    @staticmethod
    def putusan(teks):
        kode, laporan, bahan = cek(teks)
        gagal = re.search(r"GAGAL: (\d+)", laporan)
        perhatian = re.search(r"perhatian \(lolos[^)]*\)[^:]*: (\d+)", laporan)
        cetak = bahan and {k: bahan["cetak"].get(k) for k in ("awal_isi", "mulakhas")}
        return kode, gagal and gagal[1], perhatian and perhatian[1], cetak

    @given(st.data())
    def test_harakat_tidak_mengubah_putusan(self, pilih):
        def ubah(kata):
            ejaan = {"الإنجليزية": ["الإنجليزية", "الانجليزية", "الإنجليزيه", "الانجليزيه"]}.get(kata, [kata])
            kata = pilih.draw(st.sampled_from(ejaan))
            return "".join(c + pilih.draw(st.text(self.HARAKAT, max_size=2)) for c in kata)
        self.assertEqual(self.putusan(self.naskah_kunci(ubah)), self.putusan(self.naskah_kunci(lambda k: k)))


class DrafPustaka(unittest.TestCase):
    """59259a1: draf `pustaka` dari kartu yang tidak menyebut kota penerbit tidak menulis «د.م» (أبو سليمان ص85-86)."""

    @classmethod
    def setUpClass(cls):
        cls.meta_p = AKAR / "kitab" / "11223" / "book_metadata.json"
        cls.meta = json.loads(cls.meta_p.read_text(encoding="utf8"))
        cls.folder = AKAR / "draf"
        cls.folder.mkdir(exist_ok=True)
        contoh = Path(__file__).resolve().parent.parent / "contoh" / "naskah.txt"
        (cls.folder / "naskah.txt").write_text("@pustaka_gaya: judul\n" + contoh.read_text(encoding="utf8"), encoding="utf8")

    def draf(self, penerbit):
        self.meta.update(betaka_text=f"الكتاب: رسالة في القضاء والقدر\rالناشر: {penerbit}\rالطبعة: الأولى، ١٤٢٣هـ",
                         main_author_name_ar="", main_author_death_hijri=None)
        self.meta_p.write_text(json.dumps(self.meta, ensure_ascii=False), encoding="utf8")
        r = bahts(AKAR, "pustaka", "draf", batas=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return next(s for s in r.stdout.splitlines() if s.startswith("رسالة في القضاء والقدر"))

    @settings(max_examples=12)
    @given(st.lists(kata_arab, min_size=1, max_size=3), st.one_of(st.none(), st.tuples(
        st.sampled_from([" - ", "- ", "، ", ", ", " / ", " – "]), kata_arab)))
    def test_kota_tidak_ada_ditulis_dm(self, nama, kota):
        penerbit = "دار " + " ".join(nama) + (f"{kota[0]}{kota[1]}" if kota else "")
        draf = self.draf(penerbit)
        self.assertIn(f"، {penerbit}، ", draf)
        self.assertEqual("د.م" in draf, kota is None, draf)


if __name__ == "__main__":
    unittest.main(verbosity=2)
