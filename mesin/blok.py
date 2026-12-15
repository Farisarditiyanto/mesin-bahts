# SPDX-License-Identifier: AGPL-3.0-or-later
"""Konstanta format/gaya, pengurai blok `#…` dan `@data`, serta utilitas teks/gambar naskah."""
from __future__ import annotations

import dataclasses, difflib, hashlib, io, os, re
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

import norma, produk
from cek_sumber import standar_baris
from cek_tautsiq import gelar
from dasar import (AD, ANZHUR, DICABUT, HERE, HURUF_LATIN, JUDUL_BAB, JUDUL_FIHRIS, JUDUL_ISI, MUQARRAR,
                   TINGKAT_JUDUL, TandaRusak, akhir_catatan, baca_anzhur, profil_format)
from naskah import Pemeriksaan, urai

FORMAT: dict[str, dict[str, Any]] = profil_format()  # huruf & ukuran tiap pedoman; dipilih dengan @format
TANDA_FORMAT = "Profil @format (mesin/format.json; bawaan imam_ayat16, kerangka bahts baru baku):\n" + "\n".join(
    f"  {nama:<24}{p['huruf']}, matan {p['matan']}, catatan {p['catatan']}, ayat {p.get('ayat', p['matan'])}, "
    f"judul {p['judul']}, spasi {p.get('spasi', 1)}, "
    f"{'ulang/hal' if p['catatan_ulang_tiap_halaman'] else 'bersambung'}"
    for nama, p in FORMAT.items())
_TANDA_DOK = HERE.parent / "dok" / "tanda.md"
TANDA = (_TANDA_DOK.read_text(encoding="utf8").rstrip() if _TANDA_DOK.is_file() else "") + "\n\n" + TANDA_FORMAT
# Kunci profil yang boleh tidak ditulis di format.json: nilai bawaannya, atau (IKUT_FORMAT) kunci lain yang nilainya dipakai.
BAWAAN_FORMAT: dict[str, Any] = {
    "latin": 12, "spasi": 1, "mulakhas_berjarak": False, "jarak_paragraf": 0, "jarak_judul": 0, "tepi_kanan": 3.5,
    "jarak_kepala": 1.25, "jarak_sebelum_sub": 6, "garis_catatan": 4.5, "awal_alinea": 0.8,
}
IKUT_FORMAT: dict[str, str] = {
    "judul_sub": "judul", "ayat": "matan", "huruf_judul": "huruf", "spasi_mulakhas": "spasi", "ukuran_pustaka": "matan",
    "ukuran_kepala": "catatan",
}
SAMARAN = {"talib": "محمد بن فلان الفلاني", "thalibah": "فلانة بنت فلان الفلانية", "nim": "٤٤٦٠٠٠٠٠٠"}
SAMPUL = {"qism": ("judul", "nama"), "mahad": ("judul", "jenis", "nama", "nim", "fasl"), "tengah": ("judul", "nama", "qism")}
LEMBAGA_TENGAH = "معهد العلوم الإسلامية والعربية في إندونيسيا"  # baris pertama sampul tengah (model خطة dosen المعهد)
HALAMAN_BARU = ("B", "M")  # judul yang bisa dibuat mulai halaman baru lewat @halaman_baru; K dan F selalu
TANPA = ("ayat", "hadits", "maudhuat", "pustaka")  # فهرس dan المصادر yang boleh dibuang lewat @tanpa (bagian_akhir)
TANPA_CETAK = ("anzhur",)
MUQADDIMAH = "المقدمة"  # judul persis awal halaman isi: HALAMAN_ISI dihitung dari sini, dan @nomor: mukadimah mulai ١ di sini
ANGKA = ("hindi", "latin")
TIMPA: dict[str, tuple[str, dict[str, Any]]] = {
    "catatan_kaki": ("catatan_ulang_tiap_halaman", {"bersambung": False, "ulang": True}),
    "spasi": ("spasi", {"1": 1, "1.5": 1.5}),
}
GAYA: dict[str, tuple[str, ...]] = {
    "kepala": ("klasik", "-", "kotak", "bagian"),
    "fihris_ayat": ("terbuka", "tabel", "surah", "baris_surah"),
    "fihris_hadits": ("terbuka", "tabel", "ringkas", "titik", "huruf"),
    "maudhuat": ("titik", "tabel"),
    "maudhuat_letak": ("akhir", "awal"),
    "pustaka_gaya": ("judul_tebal", "butir", "judul", "muallif"),
    "judul_kanan": ("-", "B", "M", "B, M"),
    "fihris": ("baru", "sambung"),
    "rujukan_ayat": ("catatan", "matan"),
    "logo": ("-", "berwarna"),
    "isyraf": ("atas", "bawah"),
    "judul_fasl": ("dua_baris", "-"),
}
PUSTAKA_JUDUL_DULU = ("judul_tebal", "butir")
# Batas bawaan @minimal_*: 0 = tidak dinilai. Halaman = seluruh PDF (sampul s.d. فهرس), aturan pemakai; jumlah kitab
# hanya dinilai kalau dosen menulis batasnya (mis. «@minimal_kitab: 20»)
MINIMAL = {"halaman": 25, "kitab": 0}
# perkiraan kasar kata per halaman isi pada huruf matan 18; angka pasti hanya dari Word
KATA_PER_HALAMAN_18 = 260
KUAT = re.compile(r"[^\W\d_]|[،؛؟]")  # huruf, atau tanda baca Arab (tanda teks Arab)
# Pola tautan/DOI dan rentang Latin (juga dipakai .NET rakit.ps1: jangan pakai sintaks khusus Python)
HURUF_TAUTAN = r"[^\s؀-ۿ«»()\[\]]"
TAUTAN = re.compile(rf"(?:https?://|www\.|doi\.org/|(?<![\w.])10\.[0-9]{{4,}}/)(?:{HURUF_TAUTAN}|\({HURUF_TAUTAN}*\))+(?<![.,:])")
_L = HURUF_LATIN + "ʾʿʼ"  # ʿayn dan hamzah transliterasi
_TENGAH = r" ,.;:&'’‘“”\"/%–—…!_=?#~@+-"
_PETIK_BUKA, _PETIK_TUTUP = "“‘", "”’"
LATIN = re.compile(rf"{TAUTAN.pattern}|[{_PETIK_BUKA}]*(?:(?<![0-9])[0-9]+(?=[{_L}]))?[{_L}]"
                   rf"(?:[{_TENGAH}]*(?:[{_L}0-9%]|\([{_L}0-9{_TENGAH}]*\)|\[[{_L}0-9{_TENGAH}]*\]))*[{_PETIK_TUTUP}]*")

GABUNG_PARUH = re.compile(r"\s*\.\.\.~\s*")  # «...~» di #V: dua paruh bait berbagi satu kata, disambung sebelum dicek dan dicetak
BUKTI_SID = re.compile(r"<<(\d+)\|")
AWAL_BAGIAN = re.compile(rf"^(?:\*\*)?(?:#[{''.join(TINGKAT_JUDUL)}](?![^\s])|القول|الرأي|المذهب)")


def _galat_mesin(e: BaseException) -> str:
    return f"GALAT MESIN ({type(e).__name__}: {e}) — bukan salah naskah; laporkan barisnya ke pengurus mesin bahts"


def hindi(s: str) -> str:
    """Angka 0-9 -> ٠-٩, kecuali angka yang huruf atau tanda baca Arab terdekat sebelumnya (atau sesudahnya, kalau tidak
    ada) huruf Latin: judul berbahasa Latin tetap 0-9; «مجلة X، 2020» tetap ٢٠٢٠. Angka di dalam tautan/DOI (TAUTAN) selalu
    0-9, juga DOI tanpa huruf di depannya («انظر: 10.1016/…»). Satu lintasan linear."""
    keluar, pos, terakhir = [], 0, ""
    tautan = iter([t.span() for t in TAUTAN.finditer(s)] + [(len(s) + 1, len(s) + 1)])
    t = next(tautan)
    for m in re.finditer(r"[0-9]+", s):
        while t[1] <= m.start():
            t = next(tautan)
        keluar.append(s[pos:m.start()])
        for k in KUAT.finditer(s, pos, m.start()):
            terakhir = k.group()
        k = next(KUAT.finditer(s, m.end()), None)
        c = terakhir or (k.group() if k else "")
        latin = t[0] <= m.start() or re.match(f"[{HURUF_LATIN}]", c)
        keluar.append(m.group() if latin else m.group().translate(AD))
        pos = m.end()
    keluar.append(s[pos:])
    return "".join(keluar)


def kitab_dirujuk(folder: str | os.PathLike[str]) -> list[str]:
    """Nomor kitab Shamela dari satu pembacaan naskah, urut kemunculan pertama.
    Dipakai `ambil <folder>` untuk mengunduh kitab yang dirujuk."""
    teks = (Path(folder) / "naskah.txt").read_text(encoding="utf-8-sig")
    return list(dict.fromkeys(BUKTI_SID.findall(teks)))


def kata(runs: Iterable[Mapping[str, Any]]) -> int:
    """Jumlah kata Arab di runs naskah (untuk perkiraan jumlah halaman)."""
    return sum(len(re.findall(r"[؀-ۿ]+", r.get("t") or "")) for r in runs)


def sumber_tertimpa(folder: Path, berkas: str, sumber: Iterable[str], laporan: str = produk.LAPORAN) -> list[str]:
    """Nama bahan pemakai yang bertabrakan dengan nama hasil akhir, juga sesudah `potong` mengganti @berkas."""
    tujuan = {(folder / nama).resolve().as_posix().casefold()
              for nama in (produk.docx(berkas), produk.pdf(berkas), produk.khulasah(berkas), laporan)}
    return [nama for nama in dict.fromkeys(sumber)
            if (folder / nama.strip()).resolve().as_posix().casefold() in tujuan]


def baca_naskah(folder: Path) -> tuple[bytes, list[tuple[int, str]]]:
    """Isi naskah.txt (bytes) dan baris-barisnya yang tidak kosong: [(nomor baris, teks)]."""
    try:
        naskah = (folder / "naskah.txt").read_bytes()
        baris = [(n, x.rstrip("\n")) for n, x in enumerate(io.StringIO(naskah.decode("utf-8-sig"), newline=None), 1) if x.strip()]
    except UnicodeDecodeError:
        raise SystemExit(f"{folder.name}/naskah.txt bukan UTF-8: " + (
            "buka di Notepad, File > Save As, pilih Encoding «UTF-8», simpan" if os.name == "nt" else
            "simpan ulang sebagai UTF-8 di editormu (atau dari terminal, mis. untuk UTF-16: "
            "iconv -f UTF-16 -t UTF-8 naskah.txt > naskah8.txt, lalu ganti naskah.txt dengan naskah8.txt)")
            + ", lalu ulangi `cek`.") from None
    return naskah, baris


GAMBAR = (".png", ".jpg", ".jpeg")  # yang dimasukkan Word apa adanya
PNG_AKHIR = b"\x00\x00\x00\x00IEND\xaeB`\x82"  # potongan IEND: penutup tiap PNG utuh


def ukuran_gambar(p: Path) -> tuple[int, int] | None:
    """(lebar, tinggi) piksel PNG/JPEG dari kepala berkasnya; None kalau bukan gambar yang terbaca, berdimensi nol,
    atau terpotong (PNG tanpa potongan IEND, JPEG tanpa penanda akhir FFD9 sesudah kepalanya)."""
    data = p.read_bytes()
    ukuran: tuple[int, int] | None = None
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" and PNG_AKHIR in data[33:]:
        ukuran = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    elif data[:2] == b"\xff\xd8":
        i = 2
        while i < len(data) and data[i] == 0xFF:
            while i < len(data) and data[i] == 0xFF:
                i += 1
            if i >= len(data):
                break
            tanda = data[i]
            if tanda in (0x00, 0xD9):
                break
            if tanda == 0x01 or 0xD0 <= tanda <= 0xD8:
                i += 1
                continue
            if i + 3 > len(data):
                break
            panjang = int.from_bytes(data[i + 1:i + 3], "big")
            if panjang < 2 or i + 1 + panjang > len(data):
                break
            if 0xC0 <= tanda <= 0xCF and tanda not in (0xC4, 0xC8, 0xCC):
                if panjang >= 7 and data.rfind(b"\xff\xd9") >= i + 1 + panjang:
                    ukuran = int.from_bytes(data[i + 6:i + 8], "big"), int.from_bytes(data[i + 4:i + 6], "big")
                break
            i += 1 + panjang
    return ukuran if ukuran and all(ukuran) else None


KETERANGAN_RUSAK = re.compile(r"\[\^|<<|\{")  # catatan kaki, bukti, {Q:/{H:/{E: di keterangan #G/#D/#L/#P
KETERANGAN_RUSAK_TEBAL = re.compile(r"\[\^|<<|\{|\*\*")  # juga ** di judul #K..#R dan judul kotak #T


def _baris_gambar(ctx: Pemeriksaan, n: int, k: str, t: str) -> None:
    """«#G berkas | keterangan»: gambar dari folder bahts. Isi berkasnya ikut sidik cetak (PNG baru = PDF usang)."""
    berkas, _, ket = t.partition("|")
    berkas, ket = berkas.strip(), ket.strip()
    if not ctx.verifikasi:
        ctx.blok.append({"k": "G", "berkas": berkas, "runs": [{"t": ket}] if ket else [], "n": n})
        return
    assert ctx.folder is not None
    folder = ctx.folder.resolve()
    p = (folder / berkas).resolve()
    salah = None
    ukuran: tuple[int, int] | None = None
    if p.suffix.lower() not in GAMBAR:
        salah = f"«{berkas}» bukan PNG/JPG"
    elif not p.is_relative_to(folder):
        salah = f"«{berkas}» di luar folder {folder.name}: salin gambarnya ke sana, lalu tulis namanya saja"
    elif not p.is_file():
        salah = f"«{berkas}» tidak ada di folder {folder.name}"
    elif not (ukuran := ukuran_gambar(p)):
        salah = f"«{berkas}» bukan PNG/JPG yang terbaca (berkas rusak, atau isinya format lain)"
    elif KETERANGAN_RUSAK.search(ket):
        salah = "keterangan gambar tidak boleh memuat catatan kaki, bukti, atau tanda {Q:/{H: — tulis rujukannya di paragraf sesudahnya"
    if salah or ukuran is None:
        ctx.galat.append(f"#G {salah}")
        ctx.blok.append({"k": "P", "runs": [], "n": n})
        return
    w, h = ukuran
    ctx.blok.append({"k": "G", "berkas": str(p), "rasio": h / w, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                     "runs": [{"t": ket}] if ket else [], "n": n})


def _pisah_sel(t: str) -> list[str]:
    """Pecah baris #J pada « | » di luar catatan kaki [^…] (supaya bukti ber-«|» tidak membelah sel)."""
    sel, awal, i, n = [], 0, 0, len(t)
    while i < n:
        if t.startswith("[^", i):
            i = akhir_catatan(t, i + 2) + 1
            continue
        if t.startswith(" | ", i):
            sel.append(t[awal:i].strip())
            i += 3
            awal = i
            continue
        i += 1
    sel.append(t[awal:].strip())
    return sel


def _baris_tabel(ctx: Pemeriksaan, n: int, k: str, t: str) -> None:
    """«#J sel | sel»: tiap sel diurai seperti paragraf (catatan kaki dan kutipannya dicek per sel)."""
    try:
        sel = _pisah_sel(t)
    except TandaRusak as e:
        ctx.galat.append(f"{e} :: #J {t[:40]}")
        return
    if len(sel) == 1 and (m := KETERANGAN_TABEL.match(sel[0])):
        _keterangan_tabel(ctx, n, m)
        return
    if len(sel) < 2 or not all(sel):
        ctx.galat.append(f"#J butuh paling sedikit dua sel berisi, dipisah « | » (atau «#J جدول: …» / «#J المصدر: …») "
                         f":: #J {t[:40]}")
        return
    sebelum = ctx.blok[-1] if ctx.blok else None
    if sebelum and sebelum["k"] == "J" and len(sebelum["sel"]) != len(sel):
        ctx.galat.append(f"tabel ini {len(sebelum['sel'])} kolom (baris {sebelum['n']}), "
                         f"baris ini {len(sel)} sel :: #J {t[:40]}")
        return
    isi = []
    for s in sel:
        runs = _urai_aman(ctx, s)
        if runs is None:
            return
        isi.append(runs)
    ctx.blok.append({"k": "J", "sel": isi, "runs": [r for s in isi for r in (*s, {"t": " "})], "n": n})


ANGKA_SEL = re.compile(r"[\s\d٠-٩۰-۹.,،٫٬%٪‰+\-−–—/:×÷=()$€£¥₹﷼]*[\d٠-٩۰-۹][\s\d٠-٩۰-۹.,،٫٬%٪‰+\-−–—/:×÷=()$€£¥₹﷼]*")
TAHUN_SEL = re.compile(r"(?<=[\d٠-٩۰-۹])\s?(?:هـ|ه|م)(?![ء-ي])")


def sel_angka(blok: list[dict[str, Any]]) -> dict[str, list[int]]:
    """{indeks blok #J: [nomor sel (0 = pertama)]} sel yang isinya angka saja (ANGKA_SEL)."""
    hasil: dict[str, list[int]] = {}
    for i, b in enumerate(blok):
        if b["k"] != "J" or i == 0 or blok[i - 1]["k"] != "J":
            continue
        c = [j for j, runs in enumerate(b["sel"])
             if all(set(r) <= {"t", "b"} for r in runs if "fn" not in r)
             and ((t := TAHUN_SEL.sub("", "".join(r["t"] for r in runs if "fn" not in r)).strip()) and t.strip("-−–—") == ""
                  or ANGKA_SEL.fullmatch(t))]
        if c:
            hasil[str(i)] = c
    return hasil


KETERANGAN_TABEL = re.compile(r"(جدول|المصدر)\s*:\s*(\S.*)")
BLOK_KETERANGAN = {"جدول": "JT", "المصدر": "JS"}


def _keterangan_tabel(ctx: Pemeriksaan, n: int, m: re.Match[str]) -> None:
    """Judul tabel bernomor (blok JT, tebal di tengah, tanpa catatan kaki) atau sumber tabel (blok JS)."""
    runs = _urai_aman(ctx, m[2])
    if runs is None:
        return
    k = BLOK_KETERANGAN[m[1]]
    if k == "JT":
        if any("fn" in r for r in runs):
            ctx.galat.append(f"#J جدول: judul tabel tanpa catatan kaki: tulis sumbernya di «#J المصدر: …» :: {m[0][:40]}")
            return
        nomor = 1 + sum(b["k"] == "JT" for b in ctx.blok)
        runs = [{"t": f"جدول ({nomor}): ", "b": True}, *({**r, "b": True} if "t" in r else r for r in runs)]
    else:
        runs = [{"t": "المصدر: ", "b": True}, *runs]
    ctx.blok.append({"k": k, "runs": runs, "n": n})


def _baris_latin(ctx: Pemeriksaan, n: int, k: str, t: str) -> None:
    """«#L teks»: tercetak apa adanya, kiri ke kanan; tanda naskah tidak diurai."""
    blok, galat, b = ctx.blok, ctx.galat, f"#{k} {t}"
    if KETERANGAN_RUSAK.search(t):
        galat.append(f"#L tidak boleh memuat catatan kaki, bukti, atau tanda {{Q:/{{H: :: {b[:40]}")
    m = re.fullmatch(r"\*\*([^*]+)\*\*", t.strip())
    if m and not m[1].strip():
        galat.append(f"judul #L **…** kosong :: {b[:40]}")
    if m and blok and blok[-1]["k"] not in (*JUDUL_FIHRIS, "H"):
        blok.append({"k": "H", "runs": [], "n": n})
    blok.append({"k": "L", "runs": [{"t": m[1].strip() if m else t}], "n": n, **({"tengah": True} if m else {})})


KOTAK = ("فائدة", "تنبيه", "تعريف", "خلاصة")


def _baris_kotak(ctx: Pemeriksaan, n: int, k: str, t: str) -> None:
    """«#T jenis | teks» atau «#T jenis | judul | teks»: paragraf biasa di dalam bingkai."""
    try:
        bagian = _pisah_sel(t)
    except TandaRusak as e:
        ctx.galat.append(f"{e} :: #T {t[:40]}")
        return
    if len(bagian) not in (2, 3) or bagian[0] not in KOTAK or not all(bagian):
        ctx.galat.append(f"#T = kotak «#T jenis | teks» atau «#T jenis | judul | teks», jenis {'/'.join(KOTAK)}"
                         + ("" if " | " in t else f"; #T matan lama: {MUQARRAR}") + f" :: #T {t[:40]}")
        return
    jenis, *judul, teks = bagian
    if judul and KETERANGAN_RUSAK_TEBAL.search(judul[0]):
        ctx.galat.append(f"judul kotak #T tidak boleh memuat catatan kaki, bukti, tanda {{…}}, atau **: pindahkan ke "
                         f"teksnya :: #T {t[:40]}")
        return
    runs = _urai_aman(ctx, teks)
    if runs is not None:
        label = [] if judul else [{"t": f"{jenis}: ", "b": True}]
        ctx.blok.append({"k": "P", "runs": [*label, *runs], "n": n, "kotak": {"jenis": jenis, "judul": "".join(judul)}})


_ABJAD = ("أ", "ب", "ج", "د", "هـ", "و", "ز", "ح", "ط", "ي", "ك", "ل", "م", "ن", "س", "ع", "ف", "ص", "ق", "ر", "ش", "ت",
          "ث", "خ", "ذ", "ض", "ظ", "غ")
_ALIF = ("أ", "ب", "ت", "ث", "ج", "ح", "خ", "د", "ذ", "ر", "ز", "س", "ش", "ص", "ض", "ط", "ظ", "ع", "غ", "ف", "ق", "ك",
         "ل", "م", "ن", "هـ", "و", "ي")
_TARTIB = ("أولًا", "ثانيًا", "ثالثًا", "رابعًا", "خامسًا", "سادسًا", "سابعًا", "ثامنًا", "تاسعًا", "عاشرًا", "حادي عشر",
           "ثاني عشر", "ثالث عشر", "رابع عشر", "خامس عشر", "سادس عشر", "سابع عشر", "ثامن عشر", "تاسع عشر", "عشرون")
DAFTAR: dict[str, tuple[tuple[str, ...] | None, str]] = {
    "abjad": (_ABJAD, "-"), "alif": (_ALIF, "-"), "tartib": (_TARTIB, ":"), "raqm": (None, "-"),
}


def _baris_daftar(ctx: Pemeriksaan, n: int, k: str, t: str) -> None:
    """«#- jenis teks» (tingkat = jumlah «-», paling banyak 3): baris #- berturut-turut = satu daftar."""
    tingkat, b = len(k), f"#{k} {t}"[:40]
    if k.strip("-") or tingkat > 3:
        ctx.galat.append(f"daftar paling banyak tiga tingkat: #- / #-- / #--- :: {b}")
        return
    jenis: str | None
    jenis, _, sisa = t.partition(" ")
    if jenis not in DAFTAR:
        jenis, sisa = None, t
    saudara = []
    for x in reversed(ctx.blok):
        d = x.get("daftar")
        if not d or d["tingkat"] < tingkat:
            break
        if d["tingkat"] == tingkat:
            saudara.append(d)
    lalu = ctx.blok[-1].get("daftar") if ctx.blok else None
    if tingkat > (lalu["tingkat"] if lalu else 0) + 1:
        ctx.galat.append(f"butir #{k} tanpa butir tingkat {tingkat - 1} tepat sebelumnya :: {b}")
        return
    if saudara and jenis and jenis != saudara[0]["jenis"]:
        ctx.galat.append(f"satu tingkat daftar satu jenis: butir sebelumnya «{saudara[0]['jenis']}» :: {b}")
        return
    jenis = jenis or (saudara[0]["jenis"] if saudara else None)
    urut, tutup = DAFTAR[jenis] if jenis else ((), "")
    nomor = len(saudara) + 1
    label = f"{nomor}{tutup}" if urut is None else urut[nomor - 1] + tutup if nomor <= len(urut) else None
    salah = (f"butir pertama tingkat ini butuh jenis: «#{k} {'/'.join(DAFTAR)} teks»" if not jenis
             else f"daftar {jenis} paling banyak {len(saudara)} butir: pakai raqm" if not label
             else f"butir #{k} butuh teks" if not sisa.strip() else None)
    if salah:
        ctx.galat.append(f"{salah} :: {b}")
        return
    assert label is not None
    runs = _urai_aman(ctx, sisa.strip())
    if runs is not None:
        gantung = jenis != "tartib"
        ctx.blok.append({"k": "P", "runs": [{"t": f"\t{label}\t" if gantung else label + " ", "b": not gantung}, *runs], "n": n,
                         "daftar": {"tingkat": tingkat, "jenis": jenis, "gantung": gantung}})


def _baris_bait(ctx: Pemeriksaan, n: int, k: str, t: str) -> None:
    """«#V teks» (bait syair): paragraf biasa (boleh bercatatan kaki); kata yang dipecah «...~» dicek dan dicetak utuh."""
    ctx.bait = True
    try:
        runs = _urai_aman(ctx, GABUNG_PARUH.sub("", t))
    finally:
        ctx.bait = False
    if runs is not None:
        ctx.blok.append({"k": k, "runs": runs, "n": n})


def _baris_judul(ctx: Pemeriksaan, n: int, k: str, t: str) -> None:
    """«#K/#F/#B/#M/#S/#R teks»: judul, tercetak apa adanya (juga di فهرس الموضوعات)."""
    if KETERANGAN_RUSAK_TEBAL.search(t):
        ctx.galat.append(f"judul tidak boleh memuat catatan kaki [^, bukti <<, tanda {{Q:/{{H:/{{A: atau **: "
                         f"pindahkan ke paragraf sesudahnya :: {f'#{k} {t}'[:40]}")
        return
    if k == "R":
        ctx.di_baris["#R"] = n
    ctx.blok.append({"k": k, "runs": [{"t": t, "b": True}], "judul": t, "n": n})


TANDA_BARIS: dict[str, Callable[[Pemeriksaan, int, str, str], None]] = {
    **dict.fromkeys((*JUDUL_ISI, "R"), _baris_judul), "V": _baris_bait, "L": _baris_latin,
    "J": _baris_tabel, "G": _baris_gambar,
    "T": _baris_kotak, **dict.fromkeys(("-", "--", "---"), _baris_daftar),
}


def _urai_aman(ctx: Pemeriksaan, teks: str) -> list[dict[str, Any]] | None:
    """Runs `teks` (naskah.urai), atau None kalau barisnya tidak terurai: galatnya dicatat di sini."""
    try:
        return urai(teks, ctx)
    except TandaRusak as e:
        ctx.galat.append(f"tanda rusak — {e}")
    except (KeyError, IndexError, ValueError) as e:
        ctx.galat.append(_galat_mesin(e))
    return None


def urai_baris(ctx: Pemeriksaan, baris: list[tuple[int, str]]) -> None:
    """Tiap baris naskah diurai (`_satu_baris`); tiap galat dan perhatiannya menyebut nomor barisnya."""
    for n, b in baris:
        if AWAL_BAGIAN.match(norma.HARAKAT.sub("", b)) and ctx.standar:
            ctx.perhatian += standar_baris(ctx.standar); ctx.standar.clear()
        with ctx.selama_baris(n):
            _satu_baris(ctx, n, b)


def _satu_baris(ctx: Pemeriksaan, n: int, b: str) -> None:
    """Satu baris naskah: @data, tanda baris #… (TANDA_BARIS), rujukan sesudah #R, atau paragraf."""
    di_baris, blok, pustaka, galat, perhatian = ctx.di_baris, ctx.blok, ctx.pustaka, ctx.galat, ctx.perhatian
    if b.startswith("@"):
        _baca_data(ctx, n, b)
    elif "#R" in di_baris and b.lstrip().startswith("#"):
        galat.append(f"{b.split()[0]} sesudah #R di baris {di_baris['#R']} tidak dirakit: "
                     "pindahkan bagian isi sebelum #R; sesudah #R hanya satu rujukan per baris")
    elif b.strip() == "#H":
        blok.append({"k": "H", "runs": [], "n": n})
    elif b.startswith("#"):
        k, _, t = b[1:].partition(" ")
        t = t.strip()
        if k not in TANDA_BARIS or not t:
            galat.append(f"judul harus «{'/'.join('#' + x for x in TANDA_BARIS)} teks» :: {b[:40]}")
        else:
            TANDA_BARIS[k](ctx, n, k, t)
    elif "#R" in di_baris:
        teks_r = b.strip()
        pustaka.append(teks_r)
        ctx.pustaka_baris.append((n, teks_r))
        g = gelar(b, "pustaka")
        if g:
            perhatian.append(g)
    else:
        runs = _urai_aman(ctx, b)
        if runs is not None:
            blok.append({"k": "P", "runs": runs, "n": n})


def _baca_data(ctx: Pemeriksaan, n: int, b: str) -> None:
    """Baris «@kunci: nilai» (baris ke-n): simpan di meta; nilainya dicek sesudah seluruh naskah dibaca."""
    k, _, v = b[1:].partition(":")
    k = k.strip()
    if "@" + k in DICABUT:
        ctx.galat.append(f"@{k} dicabut: {DICABUT['@' + k]}")
    elif k not in DATA:
        mirip = difflib.get_close_matches(k, sorted(DATA), n=1)
        ctx.galat.append(f"@{k}: data tidak dikenal" +
                         (f"; maksudnya @{mirip[0]}?" if mirip else "; lihat `tanda` untuk daftar data naskah"))
    ctx.meta[k] = v.strip()
    ctx.di_baris["@" + k] = n


@dataclasses.dataclass(frozen=True)
class Data:
    """Sifat satu @kunci naskah (tabel DATA)."""
    sah: tuple[str, ...] = ()
    bawaan: str | None = None
    pisah: str = ", "
    pesan: str = "«{nilai}» tidak dikenal (yang ada: {ada})"
    baca: Callable[[str], str] = str
    teks: bool = False
    hanya_cek: bool = False


TEKS = Data(teks=True)
YA_TIDAK = Data(sah=("ya",), pesan="«{nilai}» tidak dikenal: tulis «ya», atau hapus barisnya")


def _baca_judul_kanan(v: str) -> str:
    butir = [x.strip() for x in re.split(r"[,،]", v) if x.strip()]
    return "B, M" if len(butir) == 2 and set(butir) == {"B", "M"} else v.strip()


DATA: dict[str, Data] = {
    "judul": TEKS, "jenis": TEKS, "nama": TEKS, "nim": TEKS, "fasl": TEKS, "musyrif": TEKS, "jabatan": TEKS,
    "thalibah": YA_TIDAK,
    "basmalah": Data(sah=("ya", "utsmani"), pesan="«{nilai}» tidak dikenal: tulis «ya» atau «utsmani», atau hapus barisnya"),
    "sampul": Data(sah=tuple(SAMPUL), bawaan="qism", pisah="، ", baca=str.lower),
    "tahun": TEKS, "berkas": Data(),
    "format": Data(sah=tuple(FORMAT), bawaan="imam_ayat16", pisah="، ",
                   pesan="«{nilai}» tidak ada di mesin/format.json (yang ada: {ada})"),
    "angka": Data(sah=ANGKA, bawaan="hindi", pisah="، "), "angka_ayat": Data(sah=ANGKA, pisah="، "),
    "tanpa": Data(sah=TANPA + TANPA_CETAK), "anzhur": Data(sah=ANZHUR, pisah="، ", baca=baca_anzhur),
    "pustaka": Data(sah=("akhir",)), "malahiq": Data(sah=("akhir",)), "templat": Data(),
    "halaman_baru": Data(sah=HALAMAN_BARU), "nomor": Data(sah=("abjad", "mukadimah")),
    "kepala_letak": Data(sah=("semua",)),
    "kepala_judul": TEKS, "sifat": TEKS, "qism": TEKS, "judul_sampul": TEKS,
    **{f"minimal_{k}": Data(hanya_cek=True) for k in MINIMAL},
    **{k: Data(sah=tuple(nilai)) for k, (_, nilai) in TIMPA.items()},
    **{k: Data(sah=nilai, bawaan=nilai[0], baca=_baca_judul_kanan if k == "judul_kanan" else str.strip) for k, nilai in GAYA.items()},
}
HANYA_CEK = frozenset(k for k, sifat in DATA.items() if sifat.hanya_cek)


def awal_halaman(blok: list[dict[str, Any]], meta: Mapping[str, Any]) -> tuple[list[int], int | None]:
    """(indeks blok yang diawali pindah halaman, indeks judul tempat nomor halaman kembali ١ atau None)."""
    nomor, pilihan = meta.get("nomor"), meta.get("halaman_baru", [])
    baru, nomor_satu, pertama, sesudah_h = [], None, True, False
    for i, b in enumerate(blok):
        k = b["k"]
        if k == "R":
            pertama = False
        elif k == "H":
            sesudah_h = not pertama
        else:
            pb = sesudah_h
            if k in JUDUL_FIHRIS:
                pb = pb or (not pertama and (k in pilihan or k in JUDUL_BAB))
                awal_nomor = k == "K" and norma.HARAKAT.sub("", b["judul"]) == MUQADDIMAH if nomor == "mukadimah" else k == "F"
                if nomor in ("abjad", "mukadimah") and awal_nomor and nomor_satu is None:
                    nomor_satu = i
                pertama = False
            sesudah_h = False
            if pb:
                baru.append(i)
    return baru, nomor_satu
