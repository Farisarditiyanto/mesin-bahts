# SPDX-License-Identifier: AGPL-3.0-or-later
"""@rujukan_ulang: halaman — «إذا تكرر المرجع في صفحة واحدة فيكتب الأول كاملا والثاني يختصر، أما إذا لم يتكرر في صفحة
واحدة فيكتب كاملا». Halaman baru diketahui sesudah Word menyusunnya, jadi yang diputuskan di sini hanya bentuk lengkap
dan ringkas tiap rujukan; rakit.ps1 (`RujukanHalaman`) memilih salah satunya menurut halaman catatan kakinya.

Rujukan dikenali dari teks catatan kaki yang tercetak: sumber dipisah «؛», bidangnya dipisah «،» di luar kurung.
Bidang di depan data cetak dan juz/halaman = kunci kitab (pengarang dan judul, urutan mana pun); bidang data cetak
(«تحقيق: …»، «(بيروت: …)») diambil dari rujukan lengkap pertama kitab itu di naskah. Rujukan ringkas kitab yang tidak
pernah ditulis lengkap tetap apa adanya."""
import re

# bidang pertama data cetak: muhaqqiq/penyusun/penerjemah («تحقيق: …»، «قرأه وعلق عليه: …»: kata tanpa angka lalu «:»),
# «(kota: penerbit، tahun)», cetakan, penerbit tanpa kurung
DATA = re.compile(r"^\(|^[^\d٠-٩:()«»]{2,30}:|^(?:ط|الطبعة)\s*[\d٠-٩]|^(?:دار|مكتبة|مطبعة|مؤسسة|شركة)\s")
# bidang tempat dalam kitab: juz/halaman, «مادة (…)», «7/43», nomor hadits/bait
LETAK = re.compile(r"^(?:ج\s*[\d٠-٩]|ص\s*[\d٠-٩]|مادة\b|رقم\b|البيت\b|[\d٠-٩])")
AWAL = re.compile(r"^\s*(?:و?(?:انظر|ينظر|راجع)\s*:\s*)?")
AKHIR = re.compile(r"[\s.]*$")


def _belah(teks, pemisah):
    """Potongan `teks` di tiap `pemisah` yang tidak di dalam kurung atau tanda petik; pemisahnya ikut potongan kiri."""
    hasil, dalam, awal = [], 0, 0
    for i, h in enumerate(teks):
        if h in "(«[":
            dalam += 1
        elif h in ")»]" and dalam:
            dalam -= 1
        elif h == pemisah and not dalam:
            hasil.append(teks[awal:i + 1]); awal = i + 1
    hasil.append(teks[awal:])
    return hasil


def _urai(sumber):
    """(awalan, kunci, data cetak, sisa, akhiran) satu sumber, atau None kalau bukan rujukan kitab yang dikenali.
    Semua bagian teks asli: awalan + kunci + data + sisa + akhiran = sumber."""
    m_awal = AWAL.match(sumber)
    assert m_awal is not None
    a = m_awal.end()
    m_akhir = AKHIR.search(sumber, a)
    assert m_akhir is not None
    z = m_akhir.start()
    bidang = _belah(sumber[a:z], "،")
    i = next((n for n, b in enumerate(bidang) if DATA.match(b.strip()) or LETAK.match(b.strip())), None)
    if not i:  # tanpa kunci di depan, atau tanpa data/letak: catatan biasa
        return None
    j = next((n for n in range(i, len(bidang)) if LETAK.match(bidang[n].strip())), None)
    if j is None:
        return None
    kunci, data, sisa = "".join(bidang[:i]), "".join(bidang[i:j]), "".join(bidang[j:])
    return sumber[:a], kunci, data, sisa, sumber[z:]


def _normal(kunci):
    return re.sub(r"\s*،\s*", "، ", re.sub(r"\s+", " ", kunci)).strip(" ،")


def _cocok(ringkas, lengkap):
    """Kunci ringkas menunjuk kunci lengkap: jumlah bidangnya sama, dan tiap bidang ringkas = awal bidang lengkapnya
    sampai batas kata («العمدة» -> «العمدة في محاسن الشعر وآدابه»، «تاريخ الأدب العربي» -> «… (العصر الجاهلي)»)."""
    a, b = ringkas.split("، "), lengkap.split("، ")
    return len(a) == len(b) and all(y == x or y.startswith(x + " ") for x, y in zip(a, b))


def susun(catatan):
    """Isi `rujuk` di tiap catatan kaki yang memuat rujukan kitab yang pernah ditulis lengkap: daftar potongan
    {"t": teks tetap} dan {"k": kunci, "r": ringkas, "l": lengkap, "a": bentuk di naskah lengkap?}; teks potongan
    yang dipilih menurut bentuk di naskah = teks catatan kaki itu. Hanya catatan kaki berteks polos (tanpa tebal,
    ayat, {P:}, rumus): yang lain tidak disentuh."""
    polos = [c["runs"] if all(set(r) <= {"t", "b"} and not r.get("b") for r in c["runs"]) else None for c in catatan]
    urai = [[(s, _urai(s)) for s in _belah("".join(r["t"] for r in p), "؛")] if p else [] for p in polos]
    data = {}  # kunci lengkap -> (kunci seperti ditulis, data cetak) dari rujukan lengkap pertamanya
    for _, u in (x for sumber in urai for x in sumber):
        if u and u[2].strip():
            data.setdefault(_normal(u[1]), (u[1], u[2]))

    def lengkap(kunci):
        if kunci in data:
            return kunci
        calon = [k for k in data if _cocok(kunci, k)]
        return calon[0] if len(calon) == 1 else None

    for c, sumber in zip(catatan, urai):
        kunci = [u and lengkap(_normal(u[1])) for _, u in sumber]
        if not any(kunci):
            continue
        rujuk = []
        for (s, u), k in zip(sumber, kunci):
            if not k:
                rujuk.append({"t": s}); continue
            awalan, ditulis, d, sisa, akhiran = u
            k_lengkap, d_lengkap = data[k]
            ada = bool(d.strip())
            rujuk.append({"t": awalan})
            rujuk.append({"k": k, "r": ditulis + sisa, "l": (ditulis + d if ada else k_lengkap + d_lengkap) + sisa, "a": ada})
            rujuk.append({"t": akhiran})
        c["rujuk"] = [x for x in rujuk if x.get("t", True)]
