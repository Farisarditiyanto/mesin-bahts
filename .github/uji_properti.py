# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tiap bug yang pernah diperbaiki di `mesin/` sebagai tes properti: `hypothesis` membangkitkan ragam masukan yang
melahirkan bug itu (bukan satu kasus harfiah), lalu memeriksa aturan yang dipulihkan perbaikannya. Pintu masuknya
`cek` di salinan mesin di TEMP (CLI dalam proses, ±20 ms per naskah: bahan rakit JSON dan laporan yang dibaca rakit
dan pemakai); penghitung faraid, perakit HTML sisipan, dan pembaca katalog Waqfeya dipanggil langsung seperti di
`uji_mawarith`, karena `cek` hanya meneruskannya ke Chrome. `pustaka` dijalankan sebagai proses: kartu kitabnya
diingat dalam proses. Benih tetap (derandomize) dan tanpa basis data contoh, jadi hasilnya sama di tiap komputer."""
import csv, html.parser, io, json, re, sys, tempfile, unicodedata, unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from hypothesis import HealthCheck, assume, given, settings, strategies as st

from bantu import SAMPUL_UJI, bahts, cli_dalam_proses, salin_mesin

sys.stdout.reconfigure(encoding="utf8")
settings.register_profile("bahts", derandomize=True, database=None, deadline=None, max_examples=40,
                          suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much])
settings.load_profile("bahts")

_SEMENTARA = tempfile.TemporaryDirectory(prefix="bahts-properti-")
AKAR = Path(_SEMENTARA.name)
salin_mesin(AKAR, ("_meta", "11223"), huruf=False)
sys.path.insert(0, str(AKAR / "mesin"))
import olah  # dari salinan: bahan yang ditulis `cek` di salinan ini
import waqfeya
from sisipan import hajb, isnad, mawarith

FOLDER = AKAR / "u"
FOLDER.mkdir()
OMML = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">{}</w:document>')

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
    bahan = olah.alamat_bahan(FOLDER)
    bahan.unlink(missing_ok=True)
    (FOLDER / "naskah.txt").write_text(teks, encoding="utf8")
    kode, out, err = cli_dalam_proses(AKAR, "cek", "u")
    laporan = out + err
    assert "Traceback" not in laporan and "GALAT MESIN" not in laporan, laporan
    return kode, laporan, json.loads(bahan.read_text(encoding="utf8")) if bahan.exists() else None


def teks_runs(runs, fn="^"):
    return "".join(r.get("t", "") if "fn" not in r else fn for r in runs)


class Rumus(unittest.TestCase):
    """f9410c0 (#267): huruf kendali di #E/{E:} lolos `cek`, lalu Word menolak OMML-nya di `rakit`. Aturannya: rumus yang
    lolos `cek` selalu OMML XML sah; yang tidak = GAGAL, bukan crash."""

    # huruf yang tidak boleh ada di XML 1.0 (Char): kendali C0 selain tab/LF/CR, dan U+FFFE/U+FFFF
    BUKAN_XML = [chr(c) for c in range(0x20) if c not in (0x9, 0xA, 0xD)] + ["￾", "￿"]
    POTONGAN = ["x", "y", "2", "صافي", "{", "}", "^", "_", "&", "\\\\", "+", "=", "\\frac", "\\sqrt", "\\text{",
                "\\textbf{", "\\sum", "\\alpha", "\\beta", "\\left(", "\\right)", "\\begin{cases}", "\\end{cases}", " "]
    rumus = st.lists(st.one_of(st.sampled_from(POTONGAN), st.sampled_from(BUKAN_XML[:-2]), st.sampled_from(BUKAN_XML[-2:]),
                               st.characters(blacklist_categories=("Cs",), blacklist_characters="\n\r")),
                     min_size=1, max_size=14).map("".join)

    @given(rumus, st.booleans())
    def test_rumus_lolos_cek_selalu_omml_sah(self, latex, sebaris):
        assume(latex.strip())
        isi = f"نص قبل {{E:{latex}}} بعده." if sebaris else f"#E {latex}"
        kode, laporan, bahan = cek(naskah(isi))
        if kode:
            self.assertIn("GAGAL", laporan)
            return
        omml = []

        def kumpul(x):
            if isinstance(x, dict):
                omml.extend(v for k, v in x.items() if k == "omml")
                any(kumpul(v) for v in x.values())
            elif isinstance(x, list):
                any(kumpul(v) for v in x)
        kumpul(bahan)
        for o in omml:
            ET.fromstring(OMML.format(o))  # Word menolak OMML yang bukan XML sah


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


class Matan(unittest.TestCase):
    """361ef1c: nomor catatan kaki di ujung lafaz #T متن tercetak di dalam kurung «(…بالوضع(١))»."""

    @given(st.lists(st.tuples(kata_arab, st.integers(0, 2)), min_size=1, max_size=6), st.integers(0, 3))
    def test_catatan_ujung_di_luar_kurung(self, kata, ujung):
        lafaz = " ".join(k + "[^أي كذا.]" * n for k, n in kata) + "[^أي كذا.]" * ujung
        _, laporan, bahan = cek(naskah(f"#T متن | {lafaz}"))
        self.assertIsNotNone(bahan, laporan)
        kotak = next(b for b in bahan["blok"] if b.get("kotak"))
        dalam = " ".join(k + "^" * n for k, n in kata)
        # catatan kaki yang menempel di kata terakhir juga di ujung lafaz: ikut keluar kurung
        tengah, akhir = re.fullmatch(r"(.*?)(\^*)", dalam).groups()
        self.assertEqual(teks_runs(kotak["runs"]), f"({tengah})" + akhir + "^" * ujung)


class AlamatQR(unittest.TestCase):
    """be19fdc: tanda baca tepat sesudah {U:…} tercetak sesudah kode QR, sendirian di baris baru."""

    @given(st.text(".,،;؛:)", min_size=1, max_size=3), kata_latin)
    def test_tanda_baca_ikut_alamat(self, tanda, jalur):
        alamat = f"https://example.org/{jalur}"
        _, laporan, bahan = cek(naskah(f"وفي الموقع شرح[^انظر: الموقع {{U:{alamat}}}{tanda} انتهى.]."))
        self.assertIsNotNone(bahan, laporan)
        runs = next(c["runs"] for c in bahan["catatan"] if any("qr" in r for r in c["runs"]))
        qr = next(i for i, r in enumerate(runs) if "qr" in r)
        self.assertEqual(teks_runs(runs[:qr]).rstrip().rsplit(" ", 1)[-1], alamat + tanda)
        self.assertFalse(teks_runs(runs[qr + 1:]).lstrip().startswith(tuple(tanda)))


class Tabel(html.parser.HTMLParser):
    """Sel <th>/<td> tabel HTML pertama: [[teks sel]] per baris."""

    def __init__(self, teks):
        super().__init__()
        self.baris, self.sel, self.selesai = [], None, False
        self.feed(teks)

    def handle_starttag(self, tag, attrs):
        if self.selesai:
            return
        if tag == "tr":
            self.baris.append([])
        elif tag in ("td", "th"):
            self.sel = ""

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.sel is not None and not self.selesai:
            self.baris[-1].append(self.sel.strip())
            self.sel = None
        elif tag == "table":
            self.selesai = True

    def handle_data(self, data):
        if self.sel is not None:
            self.sel += data


class Mawarith(unittest.TestCase):
    """be19fdc: tabel #D مواريث selalu memuat kolom سهام الواحد walau kosong di tiap baris («—»)."""

    @given(st.dictionaries(st.sampled_from(sorted(mawarith.WARATHA)), st.integers(1, 3), min_size=1, max_size=5),
           st.one_of(st.none(), st.integers(1, 10 ** 6)))
    def test_tabel_tanpa_kolom_kosong(self, waris, tirkah):
        waris = {k: min(n, mawarith.WARATHA[k][2] or n) for k, n in waris.items()}
        assume(not {"زوج", "زوجة"} <= set(waris))
        try:
            hasil = mawarith.hitung(waris)
        except mawarith.BelumDidukung:
            assume(False)
        tabel = Tabel(mawarith.html({"hasil": hasil, "tirkah": tirkah and mawarith.F(tirkah)}, str)).baris
        lebar = len(tabel[0])
        self.assertTrue(all(len(b) == lebar for b in tabel), tabel)
        for j in range(1, lebar):
            self.assertTrue(any(b[j] not in ("—", "") for b in tabel[1:]), (tabel[0][j], tabel))


class Hajb(unittest.TestCase):
    """be19fdc: pohon «حاجب: البنتان» memuat juga yang sudah terhalang oleh seorang بنت (ولد الأم). Aturannya: bentuk ganda
    hanya memuat yang terhalang karena bilangannya, yang cukup terhalang seorang ada di cabang bentuk tunggalnya;
    penghitung faraid (`hitung`, diuji `uji_mawarith`) jadi rujukannya."""

    @staticmethod
    def halang(k, jumlah):
        """Waris yang dihalangi `jumlah` orang k menurut penghitung faraid (masalah yang hanya berisi mereka)."""
        hasil = set()
        for y in mawarith.WARATHA:
            if y == k or {k, y} == {"زوج", "زوجة"}:
                continue
            try:
                if next(b for b in mawarith.hitung({k: jumlah, y: 1}).baris if b.kunci == y).hajib == k:
                    hasil.add(y)
            except mawarith.BelumDidukung:
                pass
        return hasil

    @given(st.lists(st.sampled_from(sorted(mawarith.GANDA) + sorted(mawarith.WARATHA)), min_size=1, max_size=4, unique=True))
    def test_bentuk_ganda_tanpa_yang_terhalang_seorang(self, nama):
        try:
            d = hajb.urai(1, [(2, "حاجب", "، ".join(nama))])
        except hajb.Salah:
            assume(False)
        cabang = {}  # waris penghalang -> [(jumlah, {yang terhalang})]
        for teks, terhalang, _ in d["pohon"]:
            k = mawarith.nama_waris(1, teks)
            k, jumlah = k if isinstance(k, tuple) else (k, 1)
            cabang.setdefault(k, []).append((jumlah, {y for y, _ in terhalang}))
        for k, isi in cabang.items():
            semua = [y for _, ys in isi for y in ys]
            self.assertEqual(len(semua), len(set(semua)), (k, isi))  # tiap waris di satu cabang saja
            self.assertEqual(set(semua), self.halang(k, max(j for j, _ in isi)), (k, isi))
            for jumlah, ys in isi:
                if jumlah > 1:
                    self.assertFalse(ys & self.halang(k, 1), (k, isi))


class Isnad(unittest.TestCase):
    """56788e5: «ﷺ» di simpul pohon isnad: huruf tanpa ligatur itu (Linux) mencetak ruang kosong setinggi baris."""

    nama = st.builds(lambda a, b, s: f"{a} بن {b}" + (" ﷺ" if s else ""), kata_arab, kata_arab, st.booleans())

    @given(st.lists(st.lists(nama, min_size=1, max_size=4, unique=True), min_size=1, max_size=3),
           st.sampled_from(["النبي ﷺ", "رسول الله ﷺ", "عمر بن الخطاب"]))
    def test_simpul_tanpa_ligatur(self, jalur, ujung):
        baris = [(i + 2, "طريق", " | ".join([*j, ujung])) for i, j in enumerate(jalur)]
        try:
            d = isnad.urai(1, baris)
        except isnad.Salah:
            assume(False)
        self.assertNotIn("ﷺ", isnad.html(d, str))


class KatalogWaqfeya(unittest.TestCase):
    """4448380: katalog Waqfeya (TSV) yang barisnya bertanda petik, bertab, berpindah baris di dalam sel, atau berakhir CRLF
    salah terbaca. Aturannya: tiap baris katalog terbaca utuh, sama di katalog lengkap dan ringkas."""

    sel = st.text(st.characters(blacklist_categories=("Cs",), blacklist_characters="\x00\x85  \x1c\x1d\x1e\x0b\x0c"),
                  max_size=12).map(str.strip)

    @given(st.lists(st.tuples(sel, sel, sel, st.integers(1, 2), st.integers(0, 999)), min_size=1, max_size=6),
           st.sampled_from(["\n", "\r\n"]))
    def test_katalog_terbaca_utuh(self, buku, akhir):
        tulis = io.StringIO()
        w = csv.writer(tulis, delimiter="\t", lineterminator=akhir)
        w.writerow(("title", "author", "category", "pages", "pdf_paths", "txt_paths"))
        harap = {}
        for i, (judul, pengarang, kategori, n, hal) in enumerate(buku):
            pdf = [f"./k{i}/{j}.pdf" for j in range(n)]
            w.writerow((judul, pengarang, kategori, hal, repr(pdf), repr([p[:-3] + "txt" for p in pdf])))
            harap[f"k{i}"] = (judul, pengarang, kategori, hal, n)
        waqfeya.KATALOG.parent.mkdir(parents=True, exist_ok=True)
        waqfeya.KATALOG.write_bytes(tulis.getvalue().encode("utf8"))
        waqfeya.katalog.cache_clear()
        waqfeya.katalog_ringkas.cache_clear()
        lengkap = {b["folder"]: (b["judul"], b["pengarang"], b["kategori"], b["halaman"], len(b["berkas"]))
                   for b in waqfeya.katalog().values()}
        ringkas = {b["folder"]: (b["judul"], b["pengarang"], b["kategori"], b["halaman"], b["jumlah_berkas"])
                   for b in waqfeya.katalog_ringkas().values()}
        self.assertEqual(lengkap, {"./" + k: v for k, v in harap.items()})
        self.assertEqual(ringkas, lengkap)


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
