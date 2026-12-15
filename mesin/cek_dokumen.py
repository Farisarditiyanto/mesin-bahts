# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pemeriksaan tingkat dokumen atas naskah terurai: gaya, urutan fihris, jumlah kitab/halaman, sampul, tata letak."""
from __future__ import annotations

import math, re, unicodedata
from collections.abc import Iterator, Mapping
from typing import Any

import norma, produk
from blok import (DATA, GAYA, HALAMAN_BARU, KATA_PER_HALAMAN_18, MINIMAL, MUQADDIMAH, PUSTAKA_JUDUL_DULU,
                  SAMARAN, SAMPUL, TANPA, TANPA_CETAK, YA_TIDAK, awal_halaman, kata, sumber_tertimpa)
from cek_rujukan import _padanan, kitab_tanpa_pustaka, pustaka_tak_dirujuk
from cek_seluruh import (kata_ganti_penulis, panjang_mulakhas, periksa_dirasat, periksa_khatimah,
                         periksa_muqaddimah, porsi_kutipan)
from cek_sumber import standar_baris
from dasar import ANGKA_LATIN, JUDUL_FIHRIS, JUDUL_ISI, SURAH, TINGKAT_JUDUL, daftar
from naskah import Pemeriksaan


def _tak_dikenal(ctx: Pemeriksaan, kunci: str, nilai: str) -> None:
    """GAGAL: `nilai` @kunci bukan salah satu nilai sahnya (DATA)."""
    sifat = DATA[kunci]
    ctx.galat.append(ctx.di("@" + kunci) + f"@{kunci}: " + sifat.pesan.format(nilai=nilai, ada=sifat.pisah.join(sifat.sah)))


def pilih(ctx: Pemeriksaan, kunci: str) -> str | None:
    """Nilai @kunci berpilihan: yang ditulis di naskah kalau dikenal, bawaannya kalau barisnya tidak ada.
    None = tidak dikenal (sudah dicatat GAGAL), atau tidak ditulis dan tanpa bawaan."""
    sifat = DATA[kunci]
    if kunci not in ctx.meta:
        return sifat.bawaan
    nilai = sifat.baca(ctx.meta[kunci])
    if nilai in sifat.sah:
        return nilai
    _tak_dikenal(ctx, kunci, nilai)
    return None


def cek_sesudah_naskah(ctx: Pemeriksaan) -> None:
    """Yang baru bisa dinilai sesudah semua baris dibaca: standar sumber bagian terakhir,
    porsi kutipan, الدراسات السابقة, المقدمة/الخاتمة/الملخص, kata ganti orang pertama, dan {P:} yang menunjuk {A:}/{H:}."""
    blok, catatan, hadits_idx, galat = ctx.blok, ctx.catatan, ctx.hadits_idx, ctx.galat
    perhatian = ctx.perhatian
    perhatian += standar_baris(ctx.standar); ctx.standar.clear()
    perhatian += porsi_kutipan(blok, catatan)
    perhatian += periksa_dirasat(blok, catatan)
    perhatian += periksa_muqaddimah(blok, ctx.meta.get("jenis", ""))
    perhatian += periksa_khatimah(blok)
    perhatian += panjang_mulakhas(blok)
    perhatian += kata_ganti_penulis(blok)
    for r in ctx.rujuk_silang:
        if r["k"] not in ctx.jangkar:
            dulu = any(h["k"] == "h_" + r["k"] for h in hadits_idx)
            galat.append(f"baris {r['n']}: {{P:{r['k']}}}: " + (
                f"{{H:…|{r['k']}}} baru ditulis sesudah catatan kaki ini; «سبق تخريجه» menunjuk hadits yang sudah ditakhrij"
                if dulu else f"tidak ada {{A:{r['k']}}} atau {{H:…|{r['k']}}} di naskah"))


def judul_dua_baris(blok: list[dict[str, Any]]) -> dict[str, list[str]]:
    """@judul_fasl: dua_baris -> {indeks blok #F: [sebelum, sesudah titik dua pertama]}; فهرس tetap satu baris."""
    dua: dict[str, list[str]] = {}
    for i, b in enumerate(blok):
        if b["k"] == "F":
            a, titik, c = b["judul"].partition(":")
            if titik and a.strip() and c.strip():
                dua[str(i)] = [a.strip(), c.strip()]
    return dua


BARIS_MUALLIF = re.compile(r"^(?:\*\*(?P<nama>.+?)\*\*\s*(?:\((?P<wafat>[^)]*)\))?\s*[.،]?\s*)?__(?P<judul>.+?)__\s*[.،]?\s*(?P<sisa>.*)$")


def pustaka_judul_dulu(baris: str) -> str | None:
    """@pustaka_gaya: judul_tebal/butir: baris #R muallif -> «**judul**. لفلان (ت: …هـ). data cetak»."""
    m = BARIS_MUALLIF.match(baris.strip())
    if not m:
        return None
    bagian = [f"**{m['judul'].strip()}**"]
    if m["nama"]:
        nama = m["nama"].strip()
        if "،" in nama:
            akhir, _, depan = nama.partition("،")
            nama = f"{depan.strip()} {akhir.strip()}"
        nama = "لل" + nama[2:] if nama.startswith("ال") else "ل" + nama
        if m["wafat"]:
            nama += " (" + re.sub(r"^ت\s*:?\s*", "ت: ", m["wafat"].strip()) + ")"
        bagian.append(nama)
    if m["sisa"].strip(" ."):
        bagian.append(m["sisa"].strip().rstrip("."))
    return ". ".join(bagian) + "."


def pustaka_judul_tebal(baris: str) -> str:
    """@pustaka_gaya: judul_tebal/butir: baris #R tercetak."""
    if adalah_mushaf(baris):
        return f"**{baris.replace('**', '').replace('__', '').strip()}**"
    if (dibalik := pustaka_judul_dulu(baris)) is not None:
        return dibalik
    if "**" in baris or "__" in baris:
        return baris
    m = re.match(r"\s*([^،.]*[^،.\s])\s*[،.]", baris)
    if not m or pustaka_asing(m[1]):
        return baris
    return f"{baris[:m.start(1)]}**{m[1]}**{baris[m.end(1):]}"


def terapkan_model_gaya(ctx: Pemeriksaan) -> None:
    """Tiap pilihan @GAYA dicek."""
    meta, blok, catatan = ctx.meta, ctx.blok, ctx.catatan
    ctx.gaya_ditulis = {k for k in GAYA if k in meta and DATA[k].baca(meta[k]) in GAYA[k]}
    for k in GAYA:
        meta[k] = pilih(ctx, k) or DATA[k].bawaan
    ditulis = ctx.gaya_ditulis
    if "judul_fasl" in ditulis and meta["judul_fasl"] == "dua_baris" and not judul_dua_baris(blok):
        ctx.galat.append(ctx.di("@judul_fasl") + "@judul_fasl: dua_baris memerlukan judul #F bertitik dua, mis. "
                         "«#F الفصل الأول: المقدمة» (tercetak «الفصل الأول» lalu «المقدمة»)")
    if meta["rujukan_ayat"] == "matan":
        for b in blok:
            deret = b["sel"] if b["k"] == "J" else [b.get("runs", [])]
            ubah = False
            for runs in deret:
                for j, r in enumerate(runs):
                    if "fn" in r:
                        t = norma.HARAKAT.sub("", "".join(x.get("t", "") for x in catatan[r["fn"]]["runs"])).strip()
                        m = re.fullmatch(r"سورة\s+(.+?)،\s*آية:?\s*([\d٠-٩]+(?:\s*[-–]\s*[\d٠-٩]+)?)\.?", t)
                        if m:
                            catatan[r["fn"]]["matan"] = True
                            runs[j] = {"t": f" [{m.group(1)}: {m.group(2)}]", "b": False}
                            ubah = True
            if ubah:
                if b["k"] == "J":
                    b["runs"] = [r for s in b["sel"] for r in (*s, {"t": " "})]
                if "n" in b:
                    ctx.ayat_matan.add(b["n"])


def cek_bentuk(ctx: Pemeriksaan) -> None:
    """@kepala dengan @templat, @tanpa, daftar #R, dan @berkas."""
    meta, di_baris, pustaka, galat = ctx.meta, ctx.di_baris, ctx.pustaka, ctx.galat
    assert ctx.folder is not None
    folder, di = ctx.folder, ctx.di
    if meta.get("templat") and meta["kepala"] not in ("-", DATA["kepala"].bawaan):
        galat.append(di("@kepala") + f"@kepala: {meta['kepala']} dan @templat tidak bisa dipakai bersama: @templat sudah membawa kepala halamannya")
    if "pustaka" in daftar(meta, "tanpa"):
        if "#R" in di_baris:
            galat.append(di("#R") + "@tanpa: pustaka, tetapi ada #R: hapus #R beserta daftarnya, atau hapus «pustaka» dari @tanpa")
    elif "#R" not in di_baris:
        galat.append("tidak ada #R (المصادر والمراجع) di akhir naskah: salin baris #R dari mesin/naskah_baru.txt, "
                     "lalu tulis satu kitab per baris di bawahnya")
    elif "#R" in di_baris and not pustaka:
        galat.append(di("#R") + "المصادر والمراجع masih kosong: tulis satu kitab per baris sesudah #R")
    if meta["pustaka_gaya"] == "judul_tebal" and "pustaka_gaya" in ctx.gaya_ditulis:
        for n, t in ctx.pustaka_baris:
            if not adalah_mushaf(t) and not pustaka_judul_dulu(t):
                galat.append(f"baris {n}: @pustaka_gaya: judul_tebal membaca baris #R berbentuk «**pengarang** (ت …هـ). "
                             f"__judul__. data cetak» (seperti muallif; `pustaka <folder>` menyusunnya): «{t[:40]}» tanpa __judul__")
    if not meta["berkas"]:
        meta["berkas"] = folder.name
    if produk.HURUF_TERLARANG_BERKAS.search(meta["berkas"]):
        galat.append(di("@berkas") + f"@berkas: «{meta['berkas']}»: nama berkas tidak boleh memuat : / \\ ? * < > | \" atau karakter kontrol")
    elif produk.PERANGKAT_WINDOWS.fullmatch(meta["berkas"]):
        galat.append(di("@berkas") + f"@berkas: «{meta['berkas']}»: nama perangkat Windows tidak bisa dipakai sebagai nama hasil")


def _latin_dasar(s: str) -> str:
    """Huruf Latin tanpa diakritik («Ḥ» → «H», «ā» → «a»): urutan dan kembar-tidaknya rujukan Latin di المصادر."""
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def kunci_urut(s: str, pengarang: bool = False) -> str:
    """Kunci urutan abjad Arab untuk المصادر dan فهرس: buang harakat, tanda tebal/miring, «ال» (selain «الله»),
    dan «ابن/أبو» di depan nama pengarang («ابن القيم» di ق؛ أبو سليمان ص204)."""
    s = norma.HARAKAT.sub("", s.replace("**", "").replace("__", ""))
    if pustaka_asing(s):
        s = "".join(c for c in _latin_dasar(s) if c not in "ʿʾ‘’'")
        return re.sub("[,.:;]", "\x01", re.sub(r"^(?:al|el)[-‐]", "", s.casefold()))
    if pengarang:
        s = re.sub(r"^(?:(?:ابن|أبو|أبي|أبا|ابو|ابي|ابا)\s+)+", "", s)
    if not s.startswith("الله"):
        s = re.sub(r"^ال", "", s)
    s = re.sub("[،؛,.:;]", "\x01", s)
    return re.sub("[إأآ]", "ا", s)


def pustaka_asing(s: str) -> bool:
    """Baris المصادر tanpa huruf Arab (rujukan asing): dicetak sesudah rujukan Arab, kiri-ke-kanan rata kiri."""
    return not re.search("[؀-ۿ]", s)


def urutkan_fihris(ctx: Pemeriksaan) -> list[str]:
    """Urutan المصادر (القرآن الكريم paling atas), nama surat فهرس الآيات, urutan فهرس الأحاديث."""
    pustaka, ayat_idx, hadits_idx = ctx.pustaka, ctx.ayat_idx, ctx.hadits_idx
    quran = [p for p in pustaka if adalah_mushaf(p)]
    pengarang = ctx.meta.get("pustaka_gaya") == "muallif"
    judul_dulu = ctx.meta.get("pustaka_gaya") in PUSTAKA_JUDUL_DULU
    pustaka = quran + sorted([p for p in pustaka if p not in quran],
                             key=lambda p: (pustaka_asing(p), kunci_urut((judul_dulu and pustaka_judul_dulu(p)) or p, pengarang)))
    for a in ayat_idx:
        a["surah"] = SURAH[a["s"] - 1]
    hadits_idx.sort(key=lambda h: kunci_urut(h["t"]))
    ctx.pustaka = pustaka
    return quran


MUSHAF = re.compile(r"^(?:القران(?:\s+الكريم)?|المصحف(?:\s+الشريف)?)\s*(?:$|[.،,:؛(\-–]|ب?رواي[ةه])")


def adalah_mushaf(baris: str) -> bool:
    return bool(MUSHAF.match(re.sub("[إأآ]", "ا", norma.HARAKAT.sub("", baris.replace("**", "").replace("__", ""))).strip()))


def _batas_minimal(meta: Mapping[str, Any], apa: str) -> tuple[int | None, str]:
    """(batas, asal) dari «@minimal_<apa>: n» atau bawaannya; batas 0 = tidak dinilai, None = nilainya rusak."""
    kunci = f"minimal_{apa}"
    nilai = meta.get(kunci, "")
    if kunci not in meta:
        return MINIMAL[apa], f"bawaan {MINIMAL[apa]}"
    if not nilai.isdecimal():
        return None, f"«@{kunci}: {nilai}»"
    return int(nilai), f"«@{kunci}: {nilai}»"


def cek_minimal_rusak(ctx: Pemeriksaan) -> None:
    """@minimal_*: harus bilangan bulat (0 = tidak dinilai); kosong atau kata = GAGAL."""
    for apa in MINIMAL:
        if _batas_minimal(ctx.meta, apa)[0] is None:
            nilai = ctx.meta[f"minimal_{apa}"]
            ctx.galat.append(ctx.di(f"@minimal_{apa}") + f"@minimal_{apa}: "
                             + (f"«{nilai}» bukan bilangan bulat" if nilai else "kosong")
                             + f"; tulis jumlah dari dosen (mis. 20; 0 = tidak dinilai) atau hapus barisnya (bawaan {MINIMAL[apa]})")


def cek_jumlah_kitab(ctx: Pemeriksaan, quran: list[str]) -> None:
    """@minimal_kitab: jumlah kitab di المصادر (selain القرآن الكريم) tidak boleh kurang dari batas dosen."""
    di = ctx.di
    batas, asal = _batas_minimal(ctx.meta, "kitab")
    if batas is None or "pustaka" in daftar(ctx.meta, "tanpa") or not ctx.pustaka:
        return
    unik, kembar = set(), []
    for p in ctx.pustaka:
        if p in quran:
            continue
        polos = p.replace("**", "").replace("__", "")
        kunci = (norma.norm(polos), " ".join(re.findall(r"[a-z0-9]+", _latin_dasar(polos).casefold())))
        if kunci in unik:
            kembar.append(p)
        unik.add(kunci)
    if kembar:
        ctx.galat.append(di("#R") + f"المصادر والمراجع memuat baris kembar (dihitung sekali): «{kembar[0]}»"
                         + (f" dan {len(kembar) - 1} lainnya" if len(kembar) > 1 else "") + "; hapus salah satunya")
    n = len(unik)
    if n < batas:
        ctx.perhatian.append(
            (di("@minimal_kitab") or di("#R")) + f"المصادر والمراجع baru {n} kitab (selain القرآن الكريم), kurang dari {batas} ({asal}): "
            "tambah kitab yang benar-benar dibaca dan dirujuk di catatan kaki; kalau dosen memang meminta lebih sedikit, "
            "tulis jumlah dari dosen di «@minimal_kitab: n»")


def cek_kitab_pustaka(ctx: Pemeriksaan) -> None:
    """Kitab berbukti di catatan kaki yang tidak ada di المصادر والمراجع, dan baris المصادر yang tidak dirujuk."""
    if "pustaka" in daftar(ctx.meta, "tanpa") or not ctx.pustaka:
        return
    pustaka = [(n, t) for n, t in ctx.pustaka_baris if not adalah_mushaf(t)]
    padanan = _padanan(ctx.penunjuk, pustaka)
    ctx.perhatian += kitab_tanpa_pustaka(ctx.penunjuk, pustaka, padanan)
    ctx.perhatian += pustaka_tak_dirujuk(ctx.penunjuk, pustaka,
                                         ["".join(r.get("t") or "" for r in c["runs"]) for c in ctx.catatan], padanan)


def kurang_halaman(meta: Mapping[str, Any], halaman: int) -> tuple[int, str] | None:
    """(batas, asal) kalau `halaman` seluruh PDF kurang dari @minimal_halaman; None = cukup atau batas 0."""
    batas, asal = _batas_minimal(meta, "halaman")
    return (batas, asal) if batas and halaman < batas else None


def cek_jumlah_halaman(ctx: Pemeriksaan, d: Mapping[str, Any]) -> None:
    """@minimal_halaman: perkiraan halaman seluruh PDF tidak boleh kurang dari batasnya."""
    n = perkiraan_halaman(d)
    kurang = n and kurang_halaman(ctx.meta, n[1])
    if kurang:
        batas, asal = kurang
        ctx.perhatian.append(
            (ctx.di("@minimal_halaman") or "") + f"perkiraan seluruh PDF ±{n[1]} halaman, kurang dari {batas} ({asal}): "
            "tambah pembahasan dari bahan yang benar-benar dibaca (bukan mengulang atau memperbesar huruf); kalau dosen "
            "meminta lebih sedikit, tulis jumlah dari dosen di «@minimal_halaman: n». Angka pasti = HALAMAN sesudah `rakit`")


def perkiraan_halaman(d: Mapping[str, Any]) -> tuple[int, int, dict[str, int]] | None:
    """Perkiraan kasar (isi, seluruh PDF, rincian) dari jumlah kata, untuk yang belum bisa `rakit`; None tanpa profil."""
    rencana = d["cetak"]
    fmt = rencana["format"]
    if not fmt:
        return None
    per_hal = KATA_PER_HALAMAN_18 * (18 / fmt["matan"]) ** 1.1 / fmt["spasi"]
    meta = d["meta"]

    def halaman(blok: list[dict[str, Any]]) -> int:
        bagian: list[float] = []
        for b in blok:
            if b["k"] in ("K", "F", "H", *meta.get("halaman_baru", [])) or not bagian:
                bagian.append(0.0)
            fn = sum(kata(d["catatan"][r["fn"]]["runs"]) for r in b["runs"] if r.get("fn") is not None)
            bagian[-1] += kata(b["runs"]) * (1.4 if b["k"] == "J" else 1) + fn * (fmt["catatan"] / fmt["matan"]) ** 2
            if b["k"] == "G":
                bagian[-1] += per_hal * min(b["rasio"] * 0.68, 0.7)
        return sum(max(1, math.ceil(x / per_hal)) for x in bagian)

    i_r = next((i for i, b in enumerate(d["blok"]) if b["k"] == "R"), len(d["blok"]))
    blok, malahiq = d["blok"][:i_r], d["blok"][i_r + 1:]
    mula = rencana["awal_isi"] or 0
    isi = halaman(blok[mula:])
    rinci = {"sampul": 1 + rencana["basmalah"] if not rencana["buang_sampul"] else 0,
             "sebelum المقدمة": halaman(blok[:mula]) if mula else 0, "الملاحق": halaman(malahiq) if malahiq else 0}
    judul = sum(b["k"] in JUDUL_FIHRIS for b in blok)
    dicetak = {b["jenis"] for b in rencana["bagian"]}
    for nama, jenis, n, per in (("المصادر", "pustaka", len(d["pustaka"]), 12), ("فهرس الآيات", "ayat", len(d["ayat"]), 26),
                                ("فهرس الأحاديث", "hadits", len(d["hadits"]), 20),
                                ("فهرس الموضوعات", "maudhuat", max(judul, 1), 25)):
        rinci[nama] = math.ceil(n / per) if jenis in dicetak else 0
    return isi, isi + sum(rinci.values()), {k: v for k, v in rinci.items() if v}


def hitung_kata(ctx: Pemeriksaan) -> tuple[int, int]:
    """Jumlah kata matan dan catatan kaki naskah (sebelum `_angka_cetak`)."""
    blok, catatan = ctx.blok, ctx.catatan
    n_matan = sum(kata(b["runs"]) for b in blok)
    n_fn = sum(kata(c["runs"]) for c in catatan if not c.get("matan"))
    return n_matan, n_fn


PISAH_SUB = re.compile(r"^\s*[-–—]\s+|\s+[-–—]\s*$")


def _rapat(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"(?<!\S)[-–—](?!\S)", " ", s.translate(ANGKA_LATIN))).strip()


def cek_sampul(ctx: Pemeriksaan) -> None:
    """@sampul, @tahun, data sampul wajib, @pustaka, @tanpa, dan @templat."""
    meta, galat, di = ctx.meta, ctx.galat, ctx.di
    assert ctx.folder is not None
    folder = ctx.folder
    sampul = pilih(ctx, "sampul")
    if sampul and "sampul" in meta and meta.get("templat"):
        galat.append(di("@sampul") + "@sampul dan @templat tidak bisa dipakai bersama: @templat sudah membawa sampulnya sendiri; hapus salah satu")
    meta["sampul"] = sampul or DATA["sampul"].bawaan
    if meta["logo"] == "berwarna" and (meta.get("templat") or meta["sampul"] != "qism"):
        alasan = ("@templat membawa sampulnya sendiri" if meta.get("templat")
                  else f"@sampul: {meta['sampul']} memakai logonya sendiri")
        galat.append(di("@logo") + f"@logo: berwarna hanya untuk sampul qism (bawaan): {alasan}")
    if meta["isyraf"] == "bawah" and (meta.get("templat") or meta["sampul"] != "qism"):
        alasan = ("@templat membawa sampulnya sendiri" if meta.get("templat")
                  else f"@sampul: {meta['sampul']} punya susunannya sendiri")
        galat.append(di("@isyraf") + f"@isyraf: bawah hanya untuk sampul qism (bawaan): {alasan}")
    if meta.get("judul_sampul"):
        if meta["sampul"] != "tengah" or meta.get("templat"):
            galat.append(di("@judul_sampul") + "@judul_sampul hanya untuk @sampul: tengah; sampul lain memecah judulnya sendiri")
        elif _rapat(meta["judul_sampul"].replace("//", " ")) != _rapat(meta.get("judul", "")):
            galat.append(di("@judul_sampul") + "@judul_sampul harus sama dengan @judul, hanya ditambah « // » di tempat "
                         "pindah baris: samakan kata-katanya")
    if meta.get("tahun") and not re.fullmatch(r"[1١][34٣٤][0-9٠-٩]{2}(?:\s*[-–]\s*[12١٢][0-9٠-٩]{3}|\s*/\s*[1١][34٣٤][0-9٠-٩]{2})?", meta["tahun"]):
        galat.append(di("@tahun") + f"@tahun: «{meta['tahun']}» bukan tahun hijriah 1300-1499 (mis. ١٤٤٨), dua tahun hijriah "
                     "(mis. «١٤٤٨/١٤٤٩»), atau hijriah - masehi (mis. «١٤٤٨ - ٢٠٢٦», tercetak «١٤٤٨هـ – ٢٠٢٦م»)")
    if meta.get("nama", "").strip().lower() == "samaran":
        meta["nama"] = SAMARAN["thalibah" if meta.get("thalibah") == "ya" else "talib"]
        meta["nim"] = meta.get("nim") or SAMARAN["nim"]
        meta["samaran"] = "ya"
    wajib = ("judul",) if meta.get("templat") or not sampul else SAMPUL[sampul]
    galat += [di("@" + k) + f"data sampul belum diisi: @{k}" for k in wajib if not meta.get(k)]
    pilih(ctx, "pustaka")
    asing = [t for t in daftar(meta, "tanpa") if t not in TANPA + TANPA_CETAK]
    if asing:
        _tak_dikenal(ctx, "tanpa", "، ".join(asing))
    if pilih(ctx, "anzhur") and "anzhur" in daftar(meta, "tanpa"):
        galat.append(di("@anzhur") + "@anzhur bertentangan dengan «@tanpa: anzhur» (kata itu tidak dicetak): hapus salah satunya")
    if meta.get("templat"):
        tpl = (folder / meta["templat"]).resolve()
        if tpl.suffix.lower() not in (".docx", ".doc"):
            galat.append(di("@templat") + f"@templat: «{meta['templat']}» bukan berkas Word (.docx atau .doc)")
        elif not tpl.is_relative_to(folder.resolve()):
            galat.append(di("@templat") + f"@templat: «{meta['templat']}» di luar folder {folder.name}: salin berkasnya ke sana, lalu tulis namanya saja")
        elif not tpl.is_file():
            galat.append(di("@templat") + f"@templat: «{meta['templat']}» tidak ada di folder {folder.name}")
        else:
            meta["templat"] = str(tpl)


def cek_bahan_sumber(ctx: Pemeriksaan, naskah: bytes) -> list[str]:
    """Bahan pemakai (PDF <<luar|…>>, @templat) yang akan tertimpa hasil rakit. Kembalikan daftarnya."""
    meta, galat, di = ctx.meta, ctx.galat, ctx.di
    assert ctx.folder is not None
    folder = ctx.folder
    sumber = re.findall(r"<<luar\|([^|<>]+)\|", naskah.decode("utf-8-sig"))
    if meta.get("templat"):
        sumber.append(meta["templat"])
    for nama in sumber_tertimpa(folder, meta["berkas"], sumber):
        galat.append(di("@berkas") + f"hasil rakit akan menimpa bahan sumber «{nama}»: ganti @berkas atau nama berkas sumber")
    return sumber


PENGANTAR = re.compile(r"(?:ال)?(?:تمهيد|مدخل)\b")


def _anak_tunggal(blok: list[dict[str, Any]]) -> Iterator[tuple[dict[str, Any], dict[str, Any]]]:
    """(anak, induk) tiap sub-bagian yang sendirian di bawah induknya: satu #B di bawah #F, satu #M di bawah #B."""
    for t_induk, t_anak, pemutus in (("F", "B", "KR"), ("B", "M", "KRF")):
        induk: dict[str, Any] | None = None
        anak: list[dict[str, Any]] = []
        for b in (*blok, {"k": "R"}):
            if b["k"] == t_anak and induk:
                if not PENGANTAR.match(norma.HARAKAT.sub("", b["judul"])):
                    anak.append(b)
            elif b["k"] == t_induk or b["k"] in pemutus:
                if induk and len(anak) == 1:
                    yield anak[0], induk
                induk, anak = (b if b["k"] == t_induk else None), []


def cek_tata_letak(ctx: Pemeriksaan) -> None:
    """@halaman_baru, @nomor, bagian kosong dan judul bertumpuk, @nim, dan kunci ya/tidak."""
    meta, blok, galat, perhatian = ctx.meta, ctx.blok, ctx.galat, ctx.perhatian
    di = ctx.di
    baru = daftar(meta, "halaman_baru")
    if any(t not in HALAMAN_BARU for t in baru):
        _tak_dikenal(ctx, "halaman_baru", meta["halaman_baru"])
    meta["halaman_baru"] = [t for t in baru if t in HALAMAN_BARU]
    pilih(ctx, "kepala_letak")
    nomor = pilih(ctx, "nomor")
    if nomor == "abjad" and not any(b["k"] == "F" for b in blok):
        galat.append(di("@nomor") + "@nomor: abjad memerlukan #F: nomor ١ mulai dari #F pertama")
    elif nomor == "mukadimah" and not any(b["k"] == "K" and norma.HARAKAT.sub("", b.get("judul", "")) == MUQADDIMAH for b in blok):
        galat.append(di("@nomor") + "@nomor: mukadimah memerlukan «#K المقدمة»: nomor ١ mulai dari judul itu")
    urut = [b for b in blok if b["k"] != "H"]
    kosong = {id(a) for a, b in zip(urut, urut[1:] + [{"k": "R"}])
              if a["k"] in JUDUL_ISI and TINGKAT_JUDUL.get(b["k"], 9) <= TINGKAT_JUDUL[a["k"]]}
    halaman_baru = set(awal_halaman(blok, meta)[0])
    for i, (a, b) in enumerate(zip(blok, blok[1:] + [{"k": ""}])):
        if id(a) in kosong:
            perhatian.append(f"baris {a['n']}: bagian «{a['judul'][:40]}» masih kosong: belum ada paragraf isi sebelum "
                             f"judul berikutnya yang setingkat atau lebih tinggi; tulis isinya, atau hapus judulnya")
        elif a["k"] in JUDUL_FIHRIS and (b["k"] == "H" or i + 1 in halaman_baru):
            perhatian.append(f"baris {a['n']}: judul «{a['judul'][:40]}» tercetak sendirian di halamannya, karena judul "
                             f"sesudahnya mulai halaman baru: tulis paragraf pengantar di bawahnya (kaitannya dengan bagian "
                             f"sebelumnya dan isinya, mis. وفيه مطلبان…, tanpa klaim baru tanpa bukti)")
        elif (a["k"] in ("F", "B") and b["k"] in ("B", "M") and "FBM".index(b["k"]) > "FBM".index(a["k"])
              and not re.search(r"تمهيد|مدخل", norma.HARAKAT.sub("", b["judul"]))):
            perhatian.append(f"baris {a['n']}: judul «{a['judul'][:40]}» langsung disusul judul «{b['judul'][:40]}» "
                             f"tanpa paragraf pengantar: tulis pengantar di bawahnya (isinya dan pembagiannya: "
                             f"{'وفيه مبحثان' if a['judul'].startswith('الفصل') or (a['k'] == 'F' and not a['judul'].startswith('المبحث')) else 'وفيه مطلبان'}…)")
    for a, b, c in zip([{"k": ""}] + blok, blok, blok[1:] + [{"k": ""}]):
        if b["k"] == "JT" and c["k"] != "J" or b["k"] == "JS" and a["k"] != "J":
            galat.append(f"baris {b['n']}: «#J {'جدول' if b['k'] == 'JT' else 'المصدر'}: …» harus tepat "
                         f"{'di atas baris #J pertama' if b['k'] == 'JT' else 'di bawah baris #J terakhir'} tabelnya")
    for anak, induk in _anak_tunggal(blok):
        perhatian.append(f"baris {anak['n']}: sub-bagian tunggal «{anak['judul'][:40]}» di bawah «{induk['judul'][:40]}»: "
                         "bagian yang dipecah semestinya paling sedikit dua (tambah pasangannya, atau satukan isinya "
                         "di bawah induknya)")
    if re.fullmatch(r"0+", re.sub(r"\s", "", meta.get("nim", "").translate(ANGKA_LATIN))):
        galat.append(di("@nim") + f"@nim: «{meta['nim']}» tercetak di sampul sebagai nomor mahasiswa: tulis nomor asli, "
                     "atau «-» kalau tidak ada")
    for kunci in (k for k, sifat in DATA.items() if sifat is YA_TIDAK):
        pilih(ctx, kunci)
    pilih(ctx, "basmalah")
