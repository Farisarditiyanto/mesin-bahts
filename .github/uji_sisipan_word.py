# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sisipan bergaya kitab cetak lama lewat `rakit` dan Word asli, diukur di PDF hasil: kotak #T فائدة bergaris di
keempat sisinya (garis kanan di kanan teks, garis kiri di kiri teks), catatan kaki di dalam kotak tercetak, dan kotak
yang lebih panjang daripada satu halaman tetap bergaris di kedua halamannya; #T تنبيه hanya bergaris atas-bawah; butir
#- tiga tingkat makin ke kiri tiap tingkat dengan label «أولًا:»/«أ-»/«١-»; #P = teks Arab di kanan dan terjemah Latin di
kiri pada baris yang sama dengan garis tegak di antaranya; #P dan #N berbingkai luar garis ganda; jarak ujung label
butir ke awal teksnya sama untuk tiap label dan tingkat; tanda baca sesudah {U:} di baris alamatnya, bukan sesudah kode
QR; baris lanjutan rujukan المصادر (Arab dan Latin) menjorok gantung; #Z = «٭ ٭ ٭» di tengah. Runner tanpa Word
melaporkan lewati. Semua bahan di TEMP."""
import importlib.util, sys, tempfile
from pathlib import Path

from bantu import SAMPUL_UJI, bahts, salin_mesin, tanpa_word

ISI = ("الحمد لله رب العالمين، والصلاة والسلام على نبينا محمد وعلى آله وصحبه أجمعين، ويظهر للباحث أن ترتيب المسائل "
       "على هذا الوجه أقرب إلى الفهم وأبعد عن التكرار، وأن جمع النظائر في موضع واحد يعين القارئ على الضبط. ")
RUJUKAN = ("متن الآجرومية، ابن آجروم، محمد بن محمد بن داود الصنهاجي، تحقيق محقق افتراضي للفحص، دار الصميعي، الرياض، "
           "الطبعة الأولى، ١٤١٩هـ-١٩٩٨م.",
           "Natural Earth, free vector and raster map data at 1:10m, 1:50m, and 1:110m scales, public domain, "
           "https://github.com/nvkelso/natural-earth-vector.")
NASKAH = ("@judul: فحص السيسبان\n" + SAMPUL_UJI + "@berkas: hasil\n@tanpa: ayat, maudhuat\n"
          "@nuskhah: أ = نسخة أولى للفحص | ب = نسخة ثانية للفحص\n"
          "#K المقدمة\nوهذا تمهيد للفحص[^ونصه في المكتبة الشاملة: {U:https://shamela.ws/book/11371}.].\n"
          "#T فائدة | وقسم الشيخ الناس في القدر[^انظر: رسالة في القضاء والقدر، ابن عثيمين، ص6. "
          "<<11223|-|6|انقسمت في القدر إلى ثلاثة أقسام>>]، ويظهر للباحث أن التقسيم حاصر.\n"
          "#T تنبيه | ويظهر للباحث أن تقديم التعريف على التقسيم أولى.\n"
          "وتنقسم المسائل إلى ما يأتي:\n"
          "#- tartib مسائل التعريف:\n#-- abjad التعريف اللغوي:\n#--- raqm أصل الكلمة.\n#--- اشتقاقها.\n"
          "#-- التعريف الاصطلاحي.\n#- مسائل الأدلة.\n"
          "ومثاله في الحروف:\n#- abjad الطهارة.\n#- ستر العورة.\n#- استقبال القبلة.\n#- دخول الوقت.\n"
          "#-- alif ما يُنقل بلفظه.\n#-- ما يُنقل بمعناه.\n"
          "#P العلم قبل القول والعمل. | Ilmu sebelum ucapan dan perbuatan.\n"
          "#N\n"
          "#Z\n" + ISI + "\n"
          "#T فائدة | " + ISI * 16 + "\n"
          "#K الخاتمة\nأهم النتائج: انتهى الفحص.\n"
          "#R المصادر والمراجع\n" + "\n".join(RUJUKAN) + "\n")
TINGKAT = ("مسائل التعريف", "التعريف اللغوي", "أصل الكلمة")  # butir tingkat 1, 2, 3
# awal teks butir berlabel gantung «أ-»/«ا-»/«١-» (label sempit dan lebar, tingkat 2 dan 3)
BUTIR = ("الطهارة", "ستر العورة", "استقبال القبلة", "دخول الوقت", "بلفظه", "بمعناه", "التعريف اللغوي", "أصل الكلمة",
         "اشتقاقها")


def garis(hal):
    """(mendatar, tegak) garis tipis di halaman: tiap garis = (x0, y0, x1, y1). Garis paragraf Word di PDF = persegi
    panjang terisi setebal garisnya."""
    datar, tegak = [], []
    for d in hal.get_drawings():
        for it in d["items"]:
            r = it[1] if it[0] == "re" else None
            if it[0] == "l":
                (a, b) = it[1], it[2]
                r = type("R", (), {"x0": min(a.x, b.x), "y0": min(a.y, b.y), "x1": max(a.x, b.x), "y1": max(a.y, b.y)})
            if r is None:
                continue
            w, h = r.x1 - r.x0, r.y1 - r.y0
            if w > 20 and h < 3:
                datar.append((r.x0, r.y0, r.x1, r.y1))
            elif h > 10 and w < 3:
                tegak.append((r.x0, r.y0, r.x1, r.y1))
    return datar, tegak


def baris(hal):
    """[(x0, y0, x1, teks)] tiap baris teks halaman."""
    return [(b["bbox"][0], b["bbox"][1], b["bbox"][2], "".join(s["text"] for s in b["spans"]))
            for blk in hal.get_text("dict")["blocks"] for b in blk.get("lines", [])]


def awal(b, teks):
    """Tepi kanan (awal baris kanan-ke-kiri, termasuk labelnya) baris yang memuat `teks`."""
    y = next(x[1] for x in b if teks in x[3])
    return max(x[2] for x in b if abs(x[1] - y) < 3)


def sisi(tegak, x, y0, y1, kanan):
    """Garis tegak di kanan (kanan=True) atau kiri `x` yang menutupi rentang y0..y1 (Word menggambarnya per baris)."""
    g = [s for s in tegak if (s[0] >= x - 1 if kanan else s[2] <= x + 1) and s[3] > y0 and s[1] < y1]
    return g and min(s[1] for s in g) <= y0 + 3 and max(s[3] for s in g) >= y1


def utama():
    sys.stdout.reconfigure(encoding="utf8")
    if alasan := tanpa_word():
        print("lewati uji sisipan Word: " + alasan)
        return
    if not importlib.util.find_spec("pymupdf"):
        print("lewati uji sisipan Word: pymupdf belum terpasang")
        return
    import pymupdf
    with tempfile.TemporaryDirectory(prefix="bahts-sisipan-word-") as t:
        akar = Path(t)
        salin_mesin(akar, (11223,))
        f = akar / "uji"
        f.mkdir()
        (f / "naskah.txt").write_text(NASKAH, encoding="utf8")
        (f / "riset.txt").write_text("cari القدر | uji\n", encoding="utf8")
        r = bahts(akar, "rakit", "uji", batas=1800)
        assert r.returncode == 0, r.stdout + r.stderr
        with pymupdf.open(f / "hasil.pdf") as pdf:
            hal = [(baris(h), *garis(h)) for h in pdf]
            kata = [h.get_text("words") for h in pdf]
            huruf = [[(c["c"], c["bbox"]) for blk in h.get_text("rawdict")["blocks"] for ln in blk.get("lines", [])
                      for s in ln["spans"] for c in s["chars"]] for h in pdf]
            tengah = pdf[0].rect.width / 2
        isi = next(i for i, (b, _, _) in enumerate(hal) if any("وقسم الشيخ" in x[3] for x in b))
        b, datar, tegak = hal[isi]
        # kotak فائدة: garis tegak di kanan dan kiri teksnya, garis mendatar di atas dan di bawahnya
        faidah = [x for x in b if "وقسم الشيخ" in x[3] or "التقسيم حاصر" in x[3]]
        x0, x1 = min(x[0] for x in faidah), max(x[2] for x in faidah)
        y0, y1 = min(x[1] for x in faidah), max(x[1] for x in faidah)
        assert sisi(tegak, x1, y0, y1, True) and sisi(tegak, x0, y0, y1, False), \
            f"kotak فائدة tanpa garis kanan/kiri: teks {x0:.0f}-{x1:.0f}, tegak {tegak}"
        assert any(g[1] < y0 for g in datar) and any(g[1] > y1 for g in datar), f"kotak tanpa garis atas/bawah: {datar}"
        assert any("رسالة في القضاء" in x[3] and x[1] > y1 for x in b), "catatan kaki kotak hilang"
        # تنبيه: garis atas-bawah saja (ganda), tanpa garis tegak di sampingnya
        tanbih = next(x for x in b if "تقديم التعريف" in x[3])
        assert not [g for g in tegak if g[1] <= tanbih[1] + 5 <= g[3]], "kotak تنبيه bergaris tegak"
        assert sum(1 for g in datar if 0 < tanbih[1] - g[1] < 30) >= 2, "kotak تنبيه tanpa garis ganda di atasnya"
        # daftar: label tiap tingkat makin ke kiri (tepi kanan baris = awal baris kanan-ke-kiri)
        tepi = [round(awal(b, t)) for t in TINGKAT]
        assert tepi[0] > tepi[1] > tepi[2], f"tingkat daftar tidak makin menjorok: {tepi}"
        # #P: Arab di kanan, Latin di kiri pada baris yang sama, garis tegak di antaranya
        bp, _, tp = next(h for h in hal if any("Ilmu sebelum" in x[3] for x in h[0]))
        lat = next(x for x in bp if "Ilmu sebelum" in x[3])
        arab = next(x for x in bp if "قبل القول" in x[3])
        assert lat[2] < tengah < arab[0] and abs(lat[1] - arab[1]) < 12, (lat, arab)
        assert any(lat[2] <= g[0] <= arab[0] for g in tp), "#P tanpa garis tegak di tengah"
        # #P dan #N: bingkai luar garis ganda (dua garis mendatar di atas baris pertamanya, dua garis tegak di kanannya)
        for teks in ("قبل القول", "النسخة"):
            bb, dt, tg = next(h for h in hal if any(teks in x[3] for x in h[0]))
            x = next(x for x in bb if teks in x[3])
            atas = {round(g[1]) for g in dt if 0 < x[1] - g[1] < 12}
            kanan = {round(g[0]) for g in tg if 0 < g[0] - x[2] < 40 and g[1] <= x[1] + 5 <= g[3]}
            assert len(atas) >= 2 and len(kanan) >= 2, f"{teks}: bingkai luar tidak ganda (atas {atas}, kanan {kanan})"
        # butir berlabel gantung: ujung kiri label ke awal teks sama jaraknya untuk «أ» yang sempit dan «ب» yang lebar
        sela = {}
        for teks in BUTIR:  # baris butir = baris yang memuat teksnya dan «-» label; huruf urut dari kanan
            urut = next(u for i, k in enumerate(kata) for w in k if teks.split()[0] in w[4]
                        for u in [sorted((h for h in huruf[i] if h[0].strip() and abs(h[1][3] - w[3]) < 3),
                                         key=lambda h: -h[1][2])] if "-" in [h[0] for h in u[:4]])
            j = next(j for j, h in enumerate(urut) if h[0] == "-")
            sela[teks] = round(urut[j][1][0] - urut[j + 1][1][2], 1)
        assert max(sela.values()) - min(sela.values()) <= 1.5, f"jarak label butir ke teksnya berbeda-beda: {sela}"
        # {U:}.: titik sesudah alamat di baris alamatnya (sebaris, di luar kotak alamat), bukan sendirian sesudah QR
        i, url = next((i, w) for i, k in enumerate(kata) for w in k if "11371" in w[4])
        dekat = [b for c, b in huruf[i] if c == "." and url[1] <= (b[1] + b[3]) / 2 <= url[3]
                 and not url[0] <= b[0] < url[2] and min(abs(b[2] - url[0]), abs(b[0] - url[2])) < 8]
        assert dekat, f"titik sesudah {{U:}} tidak sebaris dengan alamatnya: alamat {url[:4]}"
        # المصادر: baris lanjutan rujukan menjorok gantung (Arab: tepi kanannya ke kiri; Latin: tepi kirinya ke kanan)
        bb = next(h[0] for h in hal if any("Natural Earth" in x[3] for x in h[0]))
        arab, latin = (next(x for x in bb if t in x[3]) for t in ("متن الآجرومية", "Natural Earth"))
        teks = [x for x in bb if len(x[3].strip(" .٠١٢٣٤٥٦٧٨٩-")) > 3]  # tanpa sel nomor «١.»
        lanjut_arab = [x for x in teks if arab[1] + 3 < x[1] < latin[1] - 3]
        lanjut_latin = [x for x in teks if x[1] > latin[1] + 3]
        assert lanjut_arab and lanjut_latin, f"rujukan uji tidak sampai dua baris: {[x[3][:20] for x in teks]}"
        jorok = (arab[2] - max(x[2] for x in lanjut_arab), min(x[0] for x in lanjut_latin) - latin[0])
        assert min(jorok) > 15, f"baris lanjutan المصادر tidak menjorok gantung (Arab, Latin): {jorok}"
        # #Z di tengah
        z = next(x for h in hal for x in h[0] if "٭" in x[3])
        assert abs((z[0] + z[2]) / 2 - tengah) < 30, f"#Z tidak di tengah: {z}"
        # kotak panjang: bergaris tegak di dua halaman berturut-turut
        panjang = [i for i, (bb, _, tg) in enumerate(hal) if i >= isi and tg
                   and any("يعين القارئ" in x[3] for x in bb) and not any("Ilmu" in x[3] for x in bb)]
        assert len(panjang) >= 2 and panjang[1] == panjang[0] + 1, f"kotak panjang tidak bergaris di dua halaman: {panjang}"
        print(f"lolos sisipan Word: kotak bergaris 4 sisi (teks {x0:.0f}-{x1:.0f}), awal butir tingkat 1-3 di x {tepi}, "
              f"kotak panjang di halaman {panjang[:2]}, jarak label butir {sorted(set(sela.values()))} pt, "
              f"jorok lanjutan المصادر {[round(j) for j in jorok]} pt", flush=True)


if __name__ == "__main__":
    utama()
