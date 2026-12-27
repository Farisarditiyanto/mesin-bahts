# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rencana cetak, penyelesaian profil @format, bahan rakit JSON, potongan `--fasl`, dan pembersihan `mesin/_tmp/`."""
from __future__ import annotations

import dataclasses, hashlib, json, os, re, time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, TypedDict

import norma, produk
from berkas import sementara
from blok import (BAWAAN_FORMAT, DATA, FORMAT, GAYA, HANYA_CEK, IKUT_FORMAT, LATIN, LEMBAGA_TENGAH, MUQADDIMAH,
                  PUSTAKA_JUDUL_DULU, TANPA, TAUTAN, TIMPA, awal_halaman, hindi, sel_angka)
from cek_ayat import ayat
from cek_dokumen import judul_dua_baris, kunci_urut, pilih, pustaka_asing, pustaka_judul_tebal
from dasar import ANGKA_LATIN, HORMAT_CETAK, JUDUL_BAB, JUDUL_FIHRIS, MULAKHAS, MULAKHAS_ASING, SUBJUDUL, TandaRusak, daftar
from naskah import Pemeriksaan


class BahanRakit(TypedDict):
    """Struktur JSON bahan rakit yang ditulis `tulis_bahan` dan dibaca `rakit.ps1`."""
    meta: dict[str, Any]
    format: dict[str, Any] | None
    blok: list[dict[str, Any]]
    catatan: list[dict[str, Any]]
    ayat: list[dict[str, Any]]
    hadits: list[dict[str, Any]]
    pustaka: list[str]
    quran: bool
    tautan: str
    latin: str
    sumber: list[str]
    cetak: dict[str, Any]


@dataclasses.dataclass
class HasilCek:
    """Hasil `periksa` atas satu naskah. Tidak ada yang ditulis ke berkas: bahan ditulis `tulis_bahan`."""
    ctx: Pemeriksaan
    bahan: BahanRakit
    laporan: list[str]
    sidik_naskah: str
    sidik_cetak: str
    tanpa_bukti: list[str]


def potong(d: BahanRakit, fasl: str) -> str:
    """`rakit <folder> --fasl n` (atau a-b): bahan rakit `d` dipangkas jadi #F ke-n saja."""
    dari, sampai = produk.rentang_fasl(fasl)
    blok = d["blok"]
    awal_f = [i for i, b in enumerate(blok) if b["k"] == "F"]
    if sampai > len(awal_f):
        raise TandaRusak(f"--fasl {fasl}: naskah ini hanya punya {len(awal_f)} #F")
    mulai = 0 if dari == 1 else awal_f[dari - 1]
    akhir = len(blok) if sampai == len(awal_f) else awal_f[sampai]
    d["blok"] = blok = blok[mulai:akhir]
    meta = d["meta"]
    label_bag = [b["judul"].split(":")[0].strip() for b in blok if b["k"] in JUDUL_BAB]
    label = label_bag[0] + "".join(" و" + x for x in label_bag[1:])
    meta["berkas"] = produk.nama_potongan(meta["berkas"], label, fasl)
    if dari > 1:
        meta["tanpa_sampul"] = True
        meta.pop("nomor", None)
    if sampai < len(awal_f):
        meta["tanpa"] = ", ".join(TANPA)

    def runs(rr: Any) -> list[dict[str, Any]]:
        return [r for x in rr for r in x["runs"]]
    fn = {r["fn"] for r in runs(blok) if "fn" in r}
    di_sini = runs(blok) + runs(c for i, c in enumerate(d["catatan"]) if i in fn)
    bm = {r["bm"] for r in di_sini if "bm" in r}
    luar = [r["pg"] for r in di_sini if "pg" in r and r["pg"] not in bm]
    if luar:
        if luar[0].startswith("a_"):
            raise TandaRusak(f"--fasl {fasl}: catatan kaki {{P:{luar[0][2:]}}} menunjuk {{A:{luar[0][2:]}}} di luar potongan "
                             f"ini, jadi nomor halamannya tidak ada di sini: sebut bagiannya dengan kata (mis. «انظر: "
                             f"المبحث الثاني من الفصل الأول») di catatan kaki itu")
        raise TandaRusak(f"--fasl {fasl}: catatan kaki {{P:{luar[0][2:]}}} (سبق تخريجه) menunjuk hadits yang ditakhrij di "
                         f"luar potongan ini, jadi nomor halamannya tidak ada di sini: ganti catatan kaki itu dengan "
                         f"takhrij lengkapnya")
    d["ayat"] = [a for a in d["ayat"] if a["k"] in bm]
    hadits = []
    for h in d["hadits"]:
        ks = [k for k in [h["k"], *h.get("lagi", [])] if k in bm]
        if ks:
            hadits.append({**h, "k": ks[0], "lagi": ks[1:]})
    d["hadits"] = hadits
    d["cetak"] = rencana_cetak(d)
    return label


def profil_aktif(ctx: Pemeriksaan) -> dict[str, Any] | None:
    """Profil @format, ditimpa @catatan_kaki/@spasi; None kalau @format tidak dikenal."""
    pil = pilih(ctx, "format")
    profil = FORMAT.get(pil) if pil else None
    for k, (kunci, nilai) in TIMPA.items():
        pilihan = pilih(ctx, k)
        if pilihan and profil:
            profil = {**profil, kunci: nilai[pilihan]}
    return profil


def _kumpul_runs_cetak(blok: list[dict[str, Any]], catatan: list[dict[str, Any]], hadits_idx: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    kelompok: list[list[dict[str, Any]]] = []
    for b in blok:
        if b.get("k") == "L":
            continue
        if b.get("k") == "J":
            kelompok.extend(b["sel"])
        elif b.get("daftar") and len(b["runs"]) > 1:
            kelompok.extend((b["runs"][:1], b["runs"][1:]))
        else:
            kelompok.append(b["runs"])
    kelompok.extend(c["runs"] for c in catatan)
    kelompok.extend([h] for h in hadits_idx)
    return kelompok


def _ubah_runs_teks(kelompok: list[list[dict[str, Any]]], ubah: Callable[[str], str]) -> None:
    for runs in kelompok:
        teks = [r for r in runs if "t" in r]
        utuh, awal = ubah("".join(r["t"] for r in teks)), 0
        for r in teks:
            akhir = awal + len(r["t"])
            if not r.get("q"):
                r["t"] = utuh[awal:akhir].translate(HORMAT_CETAK)
            awal = akhir


def _ubah_angka_ayat_catatan(catatan: list[dict[str, Any]], angka_ayat: str) -> None:
    for c in catatan:
        if norma.HARAKAT.sub("", "".join(r.get("t", "") for r in c["runs"])).startswith("سورة"):
            c["al"] = angka_ayat == "latin"
            for r in c["runs"]:
                if "t" in r:
                    r["t"] = hindi(r["t"]) if angka_ayat == "hindi" else r["t"].translate(ANGKA_LATIN)


def angka_cetak(ctx: Pemeriksaan) -> None:
    """Angka yang tercetak (@angka, @angka_ayat) dan kalimat hormat diubah di tempat."""
    meta, blok, catatan, hadits_idx = ctx.meta, ctx.blok, ctx.catatan, ctx.hadits_idx
    angka = pilih(ctx, "angka")
    meta.setdefault("angka", angka)
    angka_ayat = angka and (pilih(ctx, "angka_ayat") if "angka_ayat" in meta else angka)
    if not angka_ayat:
        return
    ubah: Callable[[str], str] = hindi if angka == "hindi" else (lambda s: s.translate(ANGKA_LATIN))
    for k, sifat in DATA.items():
        if sifat.teks and k in meta:
            meta[k] = ubah(meta[k])
    _ubah_runs_teks(_kumpul_runs_cetak(blok, catatan, hadits_idx), ubah)
    if angka_ayat != angka:
        _ubah_angka_ayat_catatan(catatan, angka_ayat)
    for b in blok:
        if "judul" in b:
            b["judul"] = ubah(b["judul"]).translate(HORMAT_CETAK)
        if b.get("kotak") and b["kotak"].get("judul"):
            b["kotak"]["judul"] = ubah(b["kotak"]["judul"]).translate(HORMAT_CETAK)
    for h in hadits_idx:
        h["r"] = ubah(h["r"])
    ctx.pustaka = [ubah(p) for p in ctx.pustaka]


MALAHIQ = re.compile(r"(ال)?ملاحق|ملحق")


def pindah_malahiq(ctx: Pemeriksaan) -> None:
    """@malahiq: akhir = blok dari «#K الملاحق» sampai #R dipindah ke sesudah blok #R."""
    meta, blok, galat, di = ctx.meta, ctx.blok, ctx.galat, ctx.di
    if "malahiq" not in meta or not pilih(ctx, "malahiq"):
        return
    if meta.get("pustaka") == "akhir":
        galat.append(di("@malahiq") + "@malahiq: akhir tidak bisa bersama @pustaka: akhir (المصادر sesudah فهرس): pilih salah satu")
        return
    awal = next((i for i, b in enumerate(blok) if b["k"] == "K" and MALAHIQ.match(norma.HARAKAT.sub("", b["judul"]))), None)
    i_r = next((i for i, b in enumerate(blok) if b["k"] == "R"), None)
    if awal is None:
        galat.append(di("@malahiq") + "@malahiq: akhir memerlukan «#K الملاحق» (atau «#K ملحق…») sebelum #R")
        return
    if i_r is None:
        if "pustaka" in daftar(meta, "tanpa"):
            galat.append(di("@malahiq") + "@malahiq: akhir memerlukan #R (المصادر والمراجع): الملاحق dicetak sesudah المصادر")
        return
    blok[:] = blok[:awal] + [blok[i_r]] + blok[awal:i_r] + blok[i_r + 1:]


def bait_syair(blok: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Blok seperti dicetak: di bait syair #V, « ... » jadi jarak antarparuh dan « // » pindah baris (\\v)."""
    def ubah_run(r: dict[str, Any]) -> dict[str, Any]:
        return {**r, "t": re.sub(r"\s*//\s*", "\v", re.sub(r"\s*\.\.\.\s*", "\u2003\u2003\u2003", r["t"]))} if "t" in r else r
    return [{**b, "runs": [ubah_run(r) for r in b["runs"]]} if b["k"] == "V" else b for b in blok]


def _format_cetak(profil: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Profil @format dengan tiap kunci terisi (BAWAAN_FORMAT, IKUT_FORMAT); None tanpa profil."""
    if not profil:
        return None
    lengkap = {**BAWAAN_FORMAT, **profil}
    return {**{k: lengkap[asal] for k, asal in IKUT_FORMAT.items()}, **lengkap}


NAMA_HURUF = dict(zip("ابتثجحخدذرزسشصضطظعغفقكلمنهوي",
                      ("الهمزة", "الباء", "التاء", "الثاء", "الجيم", "الحاء", "الخاء", "الدال", "الذال", "الراء", "الزاي",
                       "السين", "الشين", "الصاد", "الضاد", "الطاء", "الظاء", "العين", "الغين", "الفاء", "القاف", "الكاف",
                       "اللام", "الميم", "النون", "الهاء", "الواو", "الياء")))


def _fihris_hadits(meta: Mapping[str, Any], hadits: list[dict[str, Any]]) -> dict[str, Any]:
    bentuk = meta.get("fihris_hadits") or GAYA["fihris_hadits"][0]
    if bentuk == "ringkas":
        return {"judul": "فهرس الأحاديث الشريفة", "bentuk": bentuk}
    if bentuk == "titik":
        return {"judul": "فهرس أطراف الأحاديث النبوية", "bentuk": bentuk}
    if bentuk == "huruf":
        nama = [NAMA_HURUF.get(kunci_urut(h["t"])[:1], kunci_urut(h["t"])[:1]) for h in hadits]
        return {"judul": "فهرس الأحاديث النبوية", "bentuk": bentuk, "rawi": True,
                "kelompok": [f"حرف {x}" if not i or x != nama[i - 1] else None for i, x in enumerate(nama)]}
    return {"judul": "فهرس الأحاديث والآثار", "bentuk": bentuk, "kolom": "طرف الحديث أو الأثر"}


def bagian_akhir(d: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Bagian yang dicetak sesudah isi, urut: المصادر, الملاحق, فهرس الآيات، فهرس الأحاديث، الموضوعات."""
    meta, tanpa = d["meta"], daftar(d["meta"], "tanpa")
    pustaka = "pustaka" not in tanpa
    akhir = meta.get("pustaka") == "akhir"
    i_r = next((i for i, b in enumerate(d["blok"]) if b["k"] == "R"), None)
    ada = lambda jenis: bool(d[jenis]) and jenis not in tanpa
    bentuk_ayat = meta.get("fihris_ayat") or GAYA["fihris_ayat"][0]
    return [
        *([{"jenis": "pustaka", "judul": "المصادر والمراجع"}] if pustaka and not akhir else []),
        *([{"jenis": "malahiq"}] if i_r is not None and i_r + 1 < len(d["blok"]) else []),
        *([{"jenis": "ayat", "judul": "فهرس الآيات الكريمة" if bentuk_ayat == "surah" else "فهرس الآيات القرآنية",
            "bentuk": bentuk_ayat}] if ada("ayat") else []),
        *([{"jenis": "hadits", **_fihris_hadits(meta, d["hadits"])}] if ada("hadits") else []),
        *([{"jenis": "pustaka", "judul": "فهرس المصادر والمراجع"}] if pustaka and akhir else []),
        *([{"jenis": "maudhuat", "judul": "فهرس الموضوعات"}] if "maudhuat" not in tanpa else []),
    ]


DEPAN = re.compile(r"^(?:(ال)?[إا]هداء)$|شكر|تقدير|^(?:ال)?ملخص|مستخلص")


def batas_kepala(blok: list[dict[str, Any]], awal_isi: int | None, bagian: list[dict[str, Any]]) -> tuple[int | None, list[dict[str, Any]]]:
    """Kepala halaman hanya di halaman isi (المقدمة s.d. الخاتمة); depan dan belakang hanya bernomor di tengah kaki."""
    mulai = awal_isi
    if mulai is None:
        i_r = next((i for i, b in enumerate(blok) if b["k"] == "R"), len(blok))
        mulai = next((i for i, b in enumerate(blok[:i_r]) if b["k"] in JUDUL_BAB
                      and not DEPAN.search(norma.HARAKAT.sub("", b["judul"]).strip())), None)
    if mulai is not None and not any(b["k"] != "H" for b in blok[:mulai]):
        mulai = None
    i = next((i for i, b in enumerate(bagian) if not b.get("awal")), None)
    return mulai, [{**b, "belakang": True} if j == i else b for j, b in enumerate(bagian)]


KEPALA_BERJALAN = ("bagian",)


def _judul_berjalan(blok: list[dict[str, Any]], kepala_mulai: int | None) -> dict[str, str]:
    i_r = next((i for i, b in enumerate(blok) if b["k"] == "R"), len(blok))
    return {str(i): b["judul"] for i, b in enumerate(blok[:i_r]) if b["k"] in JUDUL_BAB and i >= (kepala_mulai or 0)}


def _pengantar(b: Mapping[str, Any] | None) -> bool:
    if not b or b["k"] != "P":
        return False
    tk = [r for r in b.get("runs", ()) if r.get("t") is not None and r["t"].strip()]
    return bool(tk) and (tk[-1]["t"].rstrip().endswith(":") or all(r.get("b") for r in tk))


def _blok_tempel(blok: list[dict[str, Any]]) -> list[int]:
    """Indeks blok (#P biasa, #-, #V) yang menempel ke paragraf sesudahnya (KeepWithNext)."""
    def menempel(j: int) -> bool:
        nx = blok[j + 1] if j + 1 < len(blok) else None
        if not nx or nx["k"] in ("K", "F", "B", "M", "H", "R"):
            return False
        nx2 = blok[j + 2] if j + 2 < len(blok) else None
        return not (_pengantar(nx) and _pengantar(nx2))

    out = []
    for i, b in enumerate(blok):
        if b["k"] == "V":
            nx = blok[i + 1] if i + 1 < len(blok) else None
            if menempel(i) and nx and nx["k"] != "V" and not _pengantar(nx):
                out.append(i)
        elif b["k"] == "P" and not b.get("kotak"):
            if _pengantar(b) and menempel(i):
                out.append(i)
    return out


def _fihris_ayat(daftar_ayat: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Daftar ayat unik untuk فهرس الآيات, urut mushaf, lengkap dengan potongan 4/5 kata (`pot`)."""
    ay: dict[str, dict[str, Any]] = {}
    for a in daftar_ayat:
        s = int(a["s"])
        kunci = f"{s:03d}:{a['a']}"
        if kunci not in ay:
            ay[kunci] = {"t": a["t"], "surah": a["surah"], "a": a["a"], "bm": [a["k"]],
                         "s": s, "n": int(str(a["a"]).split("-", 1)[0])}
        else:
            ay[kunci]["bm"].append(a["k"])
            if len(a["t"]) > len(ay[kunci]["t"]):
                ay[kunci]["t"] = a["t"]
    urut = sorted(ay.values(), key=lambda x: (x["s"], x["n"]))
    for x in urut:
        kata_a = x["t"].split(" ")
        nk = 5 if len(kata_a) > 5 and len(kata_a[3]) <= 3 else 4
        x["pot"] = (" ".join(kata_a[:nk]) + " ...") if len(kata_a) > nk else x["t"]
    return urut


def _tahun_cetak(tahun: str) -> str:
    if not tahun:
        return ""
    if m := re.fullmatch(r"\s*(\S+?)\s*[-–]\s*(\S+?)\s*", tahun):
        return f"{m[1]}هـ – {m[2]}م"
    return f"{tahun} هـ"


def rencana_cetak(d: Mapping[str, Any]) -> dict[str, Any]:
    """Rencana cetak bahan `d`: tiap keputusan «apa yang dicetak dan di mana» sebagai nilai jadi."""
    meta, blok = d["meta"], d["blok"]
    buang_sampul = bool(meta.get("tanpa_sampul"))
    sampul = "templat" if meta.get("templat") else meta.get("sampul")
    judul = meta.get("judul", "")
    sub = SUBJUDUL.match(judul)
    halaman_baru, nomor_satu = awal_halaman(blok, meta)
    awal_isi = next((i for i, b in enumerate(blok) if b["k"] in JUDUL_FIHRIS and norma.HARAKAT.sub("", b["judul"]) == MUQADDIMAH), None)
    bagian = bagian_akhir(d)
    maudhuat_awal = None
    if meta.get("maudhuat_letak") == "awal" and any(b["jenis"] == "maudhuat" for b in bagian):
        judul_i = [i for i, b in enumerate(blok) if b["k"] in JUDUL_FIHRIS]
        maudhuat_awal = next(
            (i for i in ([awal_isi] if awal_isi is not None else [])
             + [i for i in judul_i if blok[i]["k"] == "K" and re.search(r"مقدم[ةه]|تمهيد", norma.HARAKAT.sub("", blok[i]["judul"]))]
             + [i for i in judul_i if blok[i]["k"] == "F"] + judul_i), None)
    if maudhuat_awal is not None:
        bagian = [{**b, "awal": True} if b["jenis"] == "maudhuat" else b for b in bagian]
        if maudhuat_awal != nomor_satu and maudhuat_awal not in halaman_baru:
            halaman_baru = sorted([*halaman_baru, maudhuat_awal])
        if awal_isi is None:
            awal_isi = maudhuat_awal
    fmt = _format_cetak(d["format"])
    mulakhas = [(i, j) for i, b in enumerate(blok)
                if b["k"] == "K" and MULAKHAS.match(j := norma.HARAKAT.sub("", b["judul"]))]
    kepala_mulai, bagian = batas_kepala(blok, awal_isi, bagian)
    if meta.get("kepala_letak") == "semua":
        kepala_mulai, bagian = None, [{k: v for k, v in b.items() if k != "belakang"} for b in bagian]
    musyrif = _isi(meta, "musyrif")
    return {"format": fmt, "sampul": sampul,
            "hindi": meta.get("angka") == "hindi",
            "kepala": "templat" if meta.get("templat") else meta.get("kepala"),
            "kepala_judul": meta.get("kepala_judul") or judul,
            "kepala_mulai": kepala_mulai,
            "judul_berjalan": _judul_berjalan(blok, kepala_mulai) if meta.get("kepala") in KEPALA_BERJALAN else {},
            "maudhuat_titik": meta.get("maudhuat") == "titik",
            "pustaka_muallif": meta.get("pustaka_gaya") == "muallif",
            "pustaka_butir": meta.get("pustaka_gaya") == "butir",
            "fihris_sambung": meta.get("fihris") == "sambung",
            "musyrif": musyrif, "jabatan": _isi(meta, "jabatan") if musyrif else "",
            "jenis": _isi(meta, "jenis"), "nim": _isi(meta, "nim"), "sifat": _isi(meta, "sifat"),
            "thalibah": meta.get("thalibah") == "ya",
            "qism": "\x0b".join(re.split(r"\s*//\s*", meta["qism"])) if meta.get("qism") else "",
            "tahun_cetak": _tahun_cetak(meta.get("tahun", "")),
            "pustaka_ltr": [pustaka_asing(p) for p in d.get("pustaka", [])],
            "logo_berwarna": sampul == "qism" and not buang_sampul and meta.get("logo") == "berwarna",
            "isyraf_bawah": sampul == "qism" and not buang_sampul and meta.get("isyraf") == "bawah",
            "judul_sampul": [sub.group(1).strip(), sub.group(2).strip()] if sub else [judul, ""],
            "buang_sampul": buang_sampul, "basmalah": meta.get("basmalah") in ("ya", "utsmani") and not buang_sampul,
            "basmalah_utsmani": ayat("1:1")[0] if meta.get("basmalah") == "utsmani" and not buang_sampul else None,
            "abjad": meta.get("nomor") in ("abjad", "mukadimah"), "nomor_satu": nomor_satu, "halaman_baru": halaman_baru,
            "awal_isi": awal_isi, "maudhuat_awal": maudhuat_awal,
            "judul_kanan": [t for t in daftar(meta, "judul_kanan") if t != GAYA["judul_kanan"][0]],
            "susun": _sampul_susun(meta, sub, judul) if sampul == "tengah" else None,
            "judul_dua_baris": judul_dua_baris(blok) if meta.get("judul_fasl") == "dua_baris" else {},
            "pustaka_tebal": [pustaka_judul_tebal(p) for p in d.get("pustaka", [])]
            if meta.get("pustaka_gaya") in PUSTAKA_JUDUL_DULU else None,
            "jarak_sub": _jarak_sub(blok, fmt),
            "mufradat": _baris_mufradat(blok),
            "tempel": _blok_tempel(blok),
            "sel_angka": sel_angka(blok),
            "fihris_ayat": _fihris_ayat(d.get("ayat", [])),
            "mulakhas": {
                "spasi": [i for i, _ in mulakhas],
                "berjarak": [i for i, j in mulakhas if not MULAKHAS_ASING.search(j)],
            },
            "bagian": bagian}


MUFRADAT = re.compile(r"^[^:.،؛]{1,30}:\s*.{1,140}$")


def _baris_mufradat(blok: list[dict[str, Any]]) -> list[int]:
    """[indeks paragraf] baris معاني المفردات tepat sesudah bait #V."""
    hasil: list[int] = []
    for i, b in enumerate(blok):
        if b["k"] != "P" or not i or not (blok[i - 1]["k"] == "V" or (hasil and hasil[-1] == i - 1)):
            continue
        teks = "".join(r.get("t", "") for r in b.get("runs", [])).strip()
        if MUFRADAT.match(teks):
            hasil.append(i)
    return hasil


def _jarak_sub(blok: list[dict[str, Any]], fmt: Mapping[str, Any] | None) -> dict[str, Any]:
    if not fmt or fmt["jarak_sebelum_sub"] == BAWAAN_FORMAT["jarak_sebelum_sub"]:
        return {}
    return {str(i): fmt["jarak_sebelum_sub"] for i, b in enumerate(blok)
            if b["k"] in ("B", "M") and i and blok[i - 1]["k"] not in ("K", "F", "B", "M")}


TAHUN_SAMPUL = "{tahun}"
PISAH_SUB = re.compile(r"^\s*[-–—]\s+|\s+[-–—]\s*$")


def _isi(meta: Mapping[str, Any], k: str) -> str:
    v = meta.get(k, "").strip()
    return "" if v == "-" else v


def _sampul_susun(meta: Mapping[str, Any], sub: re.Match[str] | None, judul: str) -> dict[str, Any]:
    """Sampul tengah yang disusun tanpa templat: logo berwarna + baris rata tengah tebal Traditional Arabic 18."""
    judul_baris = (([PISAH_SUB.sub("", b).strip() for b in meta["judul_sampul"].split("//") if PISAH_SUB.sub("", b).strip()]
                    if meta.get("judul_sampul")
                    else [sub.group(1).strip(), sub.group(2).strip()] if sub else [judul]) or [judul])
    qism = [b.strip() for b in meta.get("qism", "").split("//") if b.strip() not in ("", "-")]
    musyrif = _isi(meta, "musyrif")
    talib = "إعداد الطالبة" if meta.get("thalibah") == "ya" else "إعداد الطالب"

    def b(t: str, uk: int, atas: float, jenis: str = "") -> dict[str, Any]:
        return {"t": t, "uk": uk, "atas": atas, "jenis": jenis, "celah": False}
    baris = [{**b(LEMBAGA_TENGAH, 18, 39), "celah": True}, *(b(q, 18, 6) for q in qism), *(b(j, 18, 6, "judul") for j in judul_baris),
             b(f"{talib}: {meta.get('nama', '')}", 18, 6), *([b(f"إشراف: {musyrif}", 18, 6)] if musyrif else []),
             b(TAHUN_SAMPUL, 18, 6)]
    baris[1] = {**baris[1], "atas": 6 + 33.6, "celah": True}
    return {"baris": baris}


def buat_bahan(
    ctx: Pemeriksaan, blok: list[dict[str, Any]], profil: dict[str, Any] | None, quran: list[str], sumber: list[str]
) -> BahanRakit:
    """Bahan rakit; blok = blok seperti dicetak."""
    d: BahanRakit = {"meta": ctx.meta, "format": profil, "blok": blok, "catatan": ctx.catatan,
                     "ayat": ctx.ayat_idx, "hadits": ctx.hadits_idx, "pustaka": ctx.pustaka,
                     "quran": bool(quran), "tautan": TAUTAN.pattern, "latin": LATIN.pattern, "sumber": sumber,
                     "cetak": {}}
    d["cetak"] = rencana_cetak(d)
    return d


def sidik_cetak(d: BahanRakit) -> str:
    """SHA-256 bahan rakit tanpa kunci yang hanya dibaca `cek`, nomor baris, dan rencana cetak."""
    isi: dict[str, Any] = {k: v for k, v in d.items() if k != "cetak"}
    isi["meta"] = {k: v for k, v in d["meta"].items() if k not in HANYA_CEK}
    isi["blok"] = [{k: v for k, v in b.items() if k not in ("n", "berkas")} for b in d["blok"]]
    return hashlib.sha256(json.dumps(isi, ensure_ascii=False, sort_keys=True).encode("utf8")).hexdigest()


def alamat_bahan(folder: str | os.PathLike[str]) -> Path:
    """Alamat bahan yang ditulis `cek`: satu per jalur bahts lengkap."""
    kunci = os.path.normcase(str(Path(folder).resolve()))
    sidik = hashlib.sha256(kunci.encode("utf8")).hexdigest()
    return Path(__file__).parent / "_tmp" / (sidik + ".json")


_TMP_SIMPAN = 10
_TMP_UMUR = 24 * 3600


def pangkas_tmp(folder: Path, simpan: int = _TMP_SIMPAN, umur: float = _TMP_UMUR) -> None:
    """Hapus berkas sementara usang (.json/.txt/save-*.docx >24 jam) di mesin/_tmp sambil menyimpan `simpan` .json
    terbaru dan tidak pernah menyentuh berkas kunci `rakit.*`."""
    try:
        sekarang = time.time()
        kandidat: list[tuple[float, Path]] = []
        for p in folder.iterdir():
            if not p.is_file() or p.name.startswith("rakit."):
                continue
            if p.suffix == ".json" or p.suffix == ".txt" or (p.name.startswith("save-") and p.suffix == ".docx"):
                try:
                    kandidat.append((p.stat().st_mtime, p))
                except OSError:
                    continue
        kandidat.sort(reverse=True)
        json_simpan = 0
        for mtime, p in kandidat:
            if p.suffix == ".json" and json_simpan < simpan:
                json_simpan += 1
                continue
            if sekarang - mtime >= umur:
                try:
                    p.unlink()
                except OSError:
                    pass
        revisi = folder / "revisi"
        if revisi.is_dir():
            import shutil
            shutil.rmtree(revisi, ignore_errors=True)
    except OSError:
        pass


def tulis_bahan(d: BahanRakit, keluar: str | os.PathLike[str]) -> None:
    """Bahan rakit JSON."""
    tujuan = Path(keluar)
    with sementara(tujuan) as part:
        part.write_text(json.dumps(d, ensure_ascii=False), encoding="utf8")
    if tujuan.parent == Path(__file__).parent / "_tmp":
        pangkas_tmp(tujuan.parent)
