# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import contextlib, dataclasses, enum, re
from collections.abc import Generator, Iterable, Sequence
from pathlib import Path
from typing import Any, ClassVar

import norma
import shamela
from cek_ayat import ayat, ayat_ketik, penanda_ayat, rujukan_ayat, tandai_ayat
from cek_hadits import hadits_janggal, hadits_lain, periksa_derajat, periksa_takhrij
from cek_kutipan import Catat, Jenis, bertasarruf, cek, cek_pdf, cek_tasarruf, terbaca
from cek_naql import isyarat, panjang, salinan
from cek_rujukan import cocok_halaman, judul_kitab, judul_shamela, kitab_lain, rujukan_halaman
from cek_sumber import standar_sumber, urutan_sumber
from cek_tautsiq import data_cetak, gelar, pemisah_sumber, sumber_nafsih, titik_singkatan
from dasar import (ANGKA_LATIN, AYAT_DI_KUTIPAN, DICABUT, DIPOTONG, GANTI_ANZHUR, HURUF_LATIN, LUAR, RENTANG_ANGKA,
                   SURAH, TAKHRIJ_AWAL, TANPA_ANZHUR, TandaRusak, akhir_catatan, anzhur_cetak, ekor)
from kitab_lokal import Bukti, diunduh
from petik import (
    TAK_TERLIHAT, diantar_qaul, kurung_akhir, kutipan_akhir, kutipan_pendek_diantar, kutipan_semua, luar_petik, seragam)

NOMOR_AYAT = re.compile(r"آي(?:ة|ات)[:\s]*(\d+(?:\s*(?:[-–،,]|و|إلى)\s*\d+)*)")
# teks yang mengutip ayat, bukan sekadar menyebutnya: pengantar «قال الله تعالى:»/«قوله:», atau kurung berhuruf Arab
# minimal dua kata tepat sebelum catatan kaki («ومن ذلك (…)[^سورة …]»); kurung di tengah kalimat atau satu kata
# («(رحمهم الله)», «ومعنى (الرحمن) …») = keterangan, bukan ayat
# «قال الله تعالى», «يقول الله عز وجل في كتابه:», «قال تعالى -» (dengan atau tanpa «:»), kecuali disusul «في …» (penyebutan:
# «كما قال الله تعالى في سورة …»)
PENGANTAR_AYAT = re.compile(r"(?:قال|يقول|قوله)\s+(?:الله\s+|ربنا\s+)?(?:تعالى|سبحانه(?:\s+وتعالى)?|عز\s+وجل|جل\s+وعلا)"
                            r"(?:\s+في\s+كتابه(?:\s+العزيز)?)?(?!\s*في\s)"
                            r"|(?:قال|يقول|قوله|تعالى|سبحانه|وجل)\s*:")
# kurung itu hanya dihitung kalau kalimatnya belum memuat {Q:}: sesudah {Q:}, kurung = tafsiran («أي: … (بجميع المحامد)»)
KURUNG_AYAT = re.compile(r"\((?![^()]*(?:رحم|رضي|عليه|صلى|ت\s*:|هـ))[^()]*[ء-ي]\S*\s+[^()]*\)[\s.،,:؛]*$")
AYAT_TIDAK_COCOK = "catatan kaki ayat tidak cocok dengan {{Q:{0}:{1}}} (سورة {2})"
SISA_PETIK = re.compile(rf"[\"«»]|(?<![{HURUF_LATIN}])[‘’'](?![{HURUF_LATIN}])")  # tanda petik yang tidak berpasangan
KUNCI = re.compile(r"[a-z]+")


class FaseNaskah(enum.Enum):
    """Fase pembacaan baris naskah: sebelum #R (isi) atau sesudah #R (daftar pustaka)."""
    ISI = enum.auto()
    PUSTAKA = enum.auto()


class StatusPengecualian(enum.Enum):
    PERLU_BUKTI = enum.auto()
    DIKECUALIKAN = enum.auto()
    GAGAL_TAKHRIJ = enum.auto()


@dataclasses.dataclass
class Pemeriksaan:
    """Semua yang dikumpulkan selama satu naskah diurai: bahan rakit (catatan, ayat, hadits), putusan (galat, perhatian),
    dan catatan yang baru dinilai sesudah barisnya atau sesudah seluruh naskah. Satu objek per `periksa`, jadi dua naskah
    yang diperiksa dalam satu proses (mis. `bukti` lalu `cek`) tidak saling mewarisi isi."""
    folder: Path | None = None  # folder bahts (tempat PDF bukti <<luar|berkas|hal>>)
    catatan: list[dict[str, Any]] = dataclasses.field(default_factory=list)  # catatan kaki: {"runs", "bukti", "luar", "pdf"}
    ayat_idx: list[dict[str, Any]] = dataclasses.field(default_factory=list)  # {Q:} di matan, untuk فهرس الآيات
    hadits_idx: list[dict[str, Any]] = dataclasses.field(default_factory=list)  # {H:}, untuk فهرس الأحاديث
    galat: list[str] = dataclasses.field(default_factory=list)
    perhatian: list[str] = dataclasses.field(default_factory=list)  # sesudah `periksa`: yang belum ditangani saja
    diterima: list[tuple[str, str, str]] = dataclasses.field(default_factory=list)  # [(kode, perhatian, alasan)] dari «terima» di riset.txt
    kode: dict[str, str] = dataclasses.field(default_factory=dict)  # perhatian -> kodenya (laporan.kode), diisi `periksa`
    belum_diunduh: list[str] = dataclasses.field(default_factory=list)  # nomor kitab tiap bukti yang kitabnya belum diunduh
    baris: int | None = None  # nomor baris naskah yang sedang diurai (`selama_baris`)
    # kunci temuan yang cukup disebut sekali dan sudah masuk `perhatian` (cek_kutipan.Catat: sekali per kitab; nomor
    # takhrij yang janggal: sekali per baris)
    sekali: set[Any] = dataclasses.field(default_factory=set)
    # kunci {H:} -> (kutipan, [Bukti]) catatan kaki takhrij pertamanya; «سبق تخريجه، ص{P:k}» dicocokkan ke sini
    ditakhrij: dict[str, tuple[str | None, list[Bukti]]] = dataclasses.field(default_factory=dict)
    # ayat {Q:} dan catatan kaki berbukti, urut naskah, dengan nomor barisnya (dibaca `bukti`):
    #   {"n", "ayat": spec, "t": teks tercetak} atau {"n", "bukti": [teks tiap bukti], "runs", "kutipan", "catatan"}
    penunjuk: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    jangkar: set[str] = dataclasses.field(default_factory=set)  # kunci {A:} naskah ini
    khulasah: int = 0  # jumlah paragraf {X} (خلاصة): rakit menstabilonya di «<berkas> - الخلاصات.pdf»
    ayat_matan: set[int] = dataclasses.field(default_factory=set)  # baris yang catatan kaki ayatnya dipindah ke matan (@rujukan_ayat: matan)
    rujuk_silang: list[dict[str, Any]] = dataclasses.field(default_factory=list)  # {P:k} yang belum menunjuk {H:}: harus menunjuk {A:k}
    standar: list[Any] = dataclasses.field(default_factory=list)  # catatan standar_sumber yang belum dinilai (per bagian)
    dirujuk: set[Any] = dataclasses.field(default_factory=set)  # kitab yang sudah dirujuk (rujukan pertama: cek_tautsiq.data_cetak)
    sumber_lalu: frozenset[Any] = frozenset()  # sumber berbukti catatan kaki sebelumnya («المصدر نفسه»: cek_tautsiq.sumber_nafsih)
    # bahan rakit selain catatan kaki dan فهرس (diisi `periksa`)
    meta: dict[str, Any] = dataclasses.field(default_factory=dict)  # @kunci: nilai
    gaya_ditulis: set[str] = dataclasses.field(default_factory=set)
    di_baris: dict[str, int] = dataclasses.field(default_factory=dict)
    baris_pustaka: int | None = None
    blok: list[dict[str, Any]] = dataclasses.field(default_factory=list)  # paragraf dan judul, urut naskah
    pustaka: list[str] = dataclasses.field(default_factory=list)  # baris sesudah #R
    pustaka_baris: list[tuple[int, str]] = dataclasses.field(default_factory=list)  # [(nomor baris, teks baris)] sesudah #R
    verifikasi: bool = True  # False = urai struktur saja (`bukti`, `pustaka`), tanpa cek Shamela/PDF/naql

    @property
    def fase(self) -> FaseNaskah:
        """Fase pembacaan baris naskah: PUSTAKA bila #R sudah terbaca, selain itu ISI."""
        return FaseNaskah.PUSTAKA if self.baris_pustaka is not None else FaseNaskah.ISI

    def masuk_pustaka(self, baris: int) -> None:
        """Masuk ke fase daftar pustaka (#R di baris ke-`baris`)."""
        self.baris_pustaka = baris

    def di(self, kunci: str) -> str:
        """Awal pesan «baris n: » untuk @kunci/#R yang sudah dibaca; kosong kalau tidak ditulis di naskah."""
        if kunci == "#R":
            return f"baris {self.baris_pustaka}: " if self.baris_pustaka is not None else ""
        return f"baris {self.di_baris[kunci]}: " if kunci in self.di_baris else ""

    @contextlib.contextmanager
    def selama_baris(self, n: int) -> Generator[None]:
        """Selama baris ke-n naskah diurai: yang dicatat (penunjuk, standar, rujuk_silang) membawa n, dan tiap galat dan
        perhatian yang terkumpul diberi awalan «baris n: »."""
        self.baris, g0, p0 = n, len(self.galat), len(self.perhatian)
        try:
            yield
        finally:
            self.galat[g0:] = [f"baris {n}: {g}" for g in self.galat[g0:]]
            self.perhatian[p0:] = [f"baris {n}: {x}" for x in self.perhatian[p0:]]
            self.baris = None


def urai(teks: str, ctx: Pemeriksaan, di_catatan: bool = False, *, bait: bool = False) -> list[dict[str, Any]]:
    """Pecah satu baris jadi 'runs'; yang terkumpul (catatan kaki, فهرس, galat, perhatian) masuk `ctx` (Pemeriksaan).
    Catatan kaki ([^...]) diurai rekursif dengan di_catatan=True."""
    return Pengurai(teks, ctx, di_catatan, bait=bait).jalan()


@dataclasses.dataclass(frozen=True, slots=True)
class CatatanMentah:
    isi: str
    mentah: str
    shamela: tuple[str, ...]
    pdf: tuple[tuple[str, ...], ...]
    luar: bool
    rujukan_surah: bool
    sabaqa: bool

    @property
    def berbukti(self) -> bool:
        return bool(self.shamela or self.pdf or self.luar)

    @property
    def sid_bukti(self) -> tuple[str, ...]:
        return tuple(b.split("|", 1)[0] for b in self.shamela)


@dataclasses.dataclass(frozen=True, slots=True)
class KonteksAwal:
    catatan: CatatanMentah
    penggal: str
    dirujuk: str
    seg_bukti: int
    petik_utama: str | None


@dataclasses.dataclass(frozen=True, slots=True)
class KonteksCatatan:
    catatan: CatatanMentah
    penggal: str
    dirujuk: str
    seg_bukti: int
    kutipan_utama: str | None
    lain: tuple[str, ...]


@dataclasses.dataclass(frozen=True, slots=True)
class HasilBuktiShamela:
    terbukti: tuple[Bukti, ...]
    kc: tuple[str, ...]


class Pengurai:
    """Pengurai satu baris naskah. Tiap tanda (TOKEN) punya penangannya sendiri di PENANGAN; teks di antara tanda jadi
    run biasa. Tanda baru = satu penangan baru, bukan cabang baru di dalam fungsi panjang."""

    def __init__(self, teks: str, ctx: Pemeriksaan, di_catatan: bool, *, bait: bool = False) -> None:
        self.teks, self.ctx, self.di_catatan, self.bait = teks, ctx, di_catatan, bait
        self.runs: list[dict[str, Any]] = []
        self.tebal, self.i = False, 0
        self.q_akhir: tuple[int, str] | None = None  # ayat terakhir di baris ini (untuk mencocokkan catatan kaki «سورة …»)
        self.polos = ""  # teks polos berjalan (untuk mencari kutipan sebelum catatan kaki)
        self.seg = 0  # awal teks polos sesudah catatan kaki terakhir
        self.penggal_lalu = ""  # teks yang dirujuk catatan kaki sebelumnya (catatan kaki berurutan merujuk teks yang sama)
        # awal teks polos sesudah catatan kaki berbukti terakhir: batas awal kalimat nukilan yang dinilai cara menukilnya
        self.seg_bukti = 0
        self.seg_h = len(ctx.hadits_idx)  # {H:} pertama sesudah catatan kaki terakhir
        self.h_pos: int | None = None  # letak {H:} terakhir di polos: (…) tepat sesudahnya = matan hadits yang dikutip

    @property
    def galat(self) -> list[str]:
        return self.ctx.galat

    @property
    def perhatian(self) -> list[str]:
        return self.ctx.perhatian

    def _teks(self, t: str) -> None:
        self.runs.append({"t": t, "b": self.tebal}); self.polos += t

    def jalan(self) -> list[dict[str, Any]]:
        teks = self.teks
        while self.i < len(teks):
            m = self.TOKEN.search(teks, self.i)
            if not m:
                self._teks(teks[self.i:]); break
            if m.start() > self.i:
                self._teks(teks[self.i:m.start()])
            tok = m.group(1)
            self.i = m.end()
            self.PENANGAN[tok[:tok.find(":") + 1] if tok.startswith("{") and ":" in tok else tok](self, tok)
        return self._tutup()

    def _tebal(self, tok: str) -> None:
        self.tebal = not self.tebal

    def _matn_dicabut(self, tok: str) -> None:  # «((» = pembuka lafaz matn naskah muqarrar: GAGAL, bukan diam-diam jadi kurung biasa
        raise TandaRusak(f"((…)) dicabut: {DICABUT['((…))']}")

    def _ayat(self, tok: str) -> None:
        ctx = self.ctx
        t, s, a = ayat(tok[3:-1])
        self.q_akhir = (s, a)
        ctx.penunjuk.append({"n": ctx.baris, "ayat": tok[3:-1], "t": t})
        self.polos += penanda_ayat(tok[3:-1])
        runs = self.runs
        runs.append({"t": "﴿", "b": False}); runs.append({"t": t, "q": True}); runs.append({"t": "﴾", "b": False})
        if not self.di_catatan:
            kunci = f"q{len(ctx.ayat_idx)}"
            ctx.ayat_idx.append({"k": kunci, "t": t, "s": s, "a": a})
            runs.insert(len(runs) - 3, {"bm": kunci})

    def _hadits_lagi(self, tok: str) -> None:
        if self.di_catatan:
            raise TandaRusak(f"{tok}: tidak boleh di dalam catatan kaki: pindahkan ke matan")
        kunci = "h_" + tok[4:-1]
        induk = next((r for r in self.ctx.hadits_idx if r["k"] == kunci), None)
        if not induk:
            raise TandaRusak(f"{tok}: belum ada {{H:...|{tok[4:-1]}}} sebelumnya")
        n = 1 + len(induk.setdefault("lagi", []))
        induk["lagi"].append(f"{kunci}_{n}")
        self.runs.append({"bm": f"{kunci}_{n}"})

    def _hadits(self, tok: str) -> None:
        """{H:طرف|راوٍ|kunci} hadits untuk فهرس الأحاديث."""
        hadits_idx = self.ctx.hadits_idx
        if self.di_catatan:  # penanda فهرس di catatan kaki tidak bisa dibaca halamannya oleh Word
            raise TandaRusak(f"{tok}: tidak boleh di dalam catatan kaki: pindahkan ke matan, tepat sebelum «matan»")
        if tok.count("|") != 2:
            raise TandaRusak(f"{tok}: bentuknya {{H:طرف|راوٍ|kunci}}")
        taraf, rawi, kunci = tok[3:-1].split("|")
        taraf, rawi = taraf.strip(), rawi.strip()
        if not KUNCI.fullmatch(kunci):
            raise TandaRusak(f"{tok}: kunci hanya boleh huruf a-z")
        if any(r["k"] == "h_" + kunci for r in hadits_idx):
            raise TandaRusak(f"{tok}: kunci «{kunci}» sudah dipakai (pakai {{H2:{kunci}}})")
        if kunci in self.ctx.jangkar:
            raise TandaRusak(f"{tok}: kunci «{kunci}» sudah dipakai {{A:{kunci}}}")
        hadits_idx.append({"k": "h_" + kunci, "t": taraf, "r": rawi})
        self.h_pos = len(self.polos)
        self.runs.append({"bm": "h_" + kunci})

    def _rujuk_halaman(self, tok: str) -> None:
        if not self.di_catatan:
            raise TandaRusak(f"{tok}: hanya boleh di dalam catatan kaki")
        if any(r["k"] == "h_" + tok[3:-1] for r in self.ctx.hadits_idx):
            self.runs.append({"pg": "h_" + tok[3:-1]})
        else:  # {A:} boleh sesudahnya («سيأتي في ص{P:k}»): dipastikan ada sesudah semua baris dibaca (periksa)
            self.ctx.rujuk_silang.append({"k": tok[3:-1], "n": self.ctx.baris})
            self.runs.append({"pg": "a_" + tok[3:-1]})

    def _jangkar(self, tok: str) -> None:
        kunci = tok[3:-1]
        if self.di_catatan:  # nomor halaman catatan kaki tidak bisa dibaca seperti matan
            raise TandaRusak(f"{tok}: titik rujukan hanya boleh di matan, bukan di catatan kaki")
        if not KUNCI.fullmatch(kunci):
            raise TandaRusak(f"{tok}: kunci hanya boleh huruf a-z")
        if kunci in self.ctx.jangkar or any(r["k"] == "h_" + kunci for r in self.ctx.hadits_idx):
            raise TandaRusak(f"{tok}: kunci «{kunci}» sudah dipakai {{A:}} atau {{H:}} lain")
        self.ctx.jangkar.add(kunci)
        self.runs.append({"bm": "a_" + kunci})

    def _khulasah(self, tok: str) -> None:
        """{X} di awal paragraf matan = paragraf خلاصة. Tidak tercetak; rakit memasang bookmark x_n di situ, lalu
        menstabilo paragraf itu di salinan PDF yang hanya berisi halaman-halaman khulasah."""
        if self.di_catatan:
            raise TandaRusak("{X}: penanda khulasah hanya boleh di matan, bukan di catatan kaki")
        if self.polos.strip():
            raise TandaRusak("{X}: tulis di awal paragraf khulasah (paragraf itu yang distabilo)")
        self.ctx.khulasah += 1
        self.runs.append({"bm": f"x_{self.ctx.khulasah}"})

    def _kurung_nyasar(self, tok: str) -> None:  # "]" tanpa [^
        self.runs.append({"t": "]", "b": self.tebal}); self.polos += "]"

    def _tutup(self) -> list[dict[str, Any]]:
        polos = self.polos
        if self.tebal:
            raise TandaRusak("tanda ** tidak berpasangan")
        if re.search(rf"<<(?:\d+\||{LUAR}(?:>>|\|))", polos):
            raise TandaRusak("bukti <<...>> hanya boleh di dalam catatan kaki [^...]; di luar itu ia ikut tercetak")
        kurawal = [t for t in self.PENANGAN if t.startswith("{")]
        if any(t in polos for t in kurawal):
            raise TandaRusak(f"tanda {'/'.join(kurawal)} tidak ditutup dengan }}")
        if not self.di_catatan and self.ctx.verifikasi:
            ketik = ayat_ketik(polos[self.seg:])
            if ketik:
                self.perhatian.append(f"ayat diketik langsung «{ketik[:40]}»: tidak dicek ke mushaf; tulis lewat {{Q:surah:ayat}}")
        return [r for r in self.runs if r.get("t", "x") != ""]

    def _catatan_kaki(self, tok: str) -> None:
        if self.di_catatan:
            raise TandaRusak("catatan kaki tidak boleh di dalam catatan kaki: tutup yang pertama dengan ] dulu")
        mentah = self._baca_catatan()
        awal = self._kenali_kutipan(mentah)
        if self.ctx.verifikasi:
            self._cek_rujukan_ayat(awal)
        konteks = self._cek_tanda_petik(awal)
        self._batas_paragraf(konteks)
        self._cek_bentuk_luar(konteks)
        if not self.ctx.verifikasi:
            self._pasang_catatan(mentah)
            return
        hasil = self._cek_bukti_shamela(konteks)
        self._cek_kutipan_di_catatan(konteks, hasil)
        self._cek_kutipan_lain(konteks, hasil)
        status = self._cek_hadits(konteks, hasil)
        self._cek_tanpa_bukti(konteks, status)
        self._cek_penisbatan(konteks, hasil)
        self._cek_tautsiq(konteks, hasil)
        self._cek_naql(konteks, hasil)
        self._pasang_catatan(mentah)

    def _baca_catatan(self) -> CatatanMentah:
        """Isi catatan kaki sampai penutupnya (dasar.akhir_catatan)."""
        teks, i = self.teks, self.i
        j = akhir_catatan(teks, i)
        mentah = teks[i:j]
        self.i = j + 1
        bukti = re.findall(r"<<([^>]*)>>", mentah)
        isi = re.sub(r"\s*<<[^>]*>>", "", mentah).strip()
        if "<<" in isi or ">>" in isi:
            raise TandaRusak("bukti <<...>> tidak tertutup rapi (tidak boleh ada > di dalam potongan)")
        isi_polos = norma.HARAKAT.sub("", isi)
        return CatatanMentah(
            isi=isi,
            mentah=mentah or isi,
            shamela=tuple(b for b in bukti if b.split("|")[0] != LUAR),
            pdf=tuple(tuple(b.split("|")[1:]) for b in bukti if b.startswith(LUAR + "|")),
            luar=LUAR in bukti,
            rujukan_surah=isi_polos.startswith("سورة"),
            sabaqa=isi_polos.startswith("سبق تخريجه"),
        )

    def _cek(self, b: Bukti, teks: str, disebut: list[Any], tasarruf: bool = False, **pilihan: Any) -> Any:
        """`cek` yang perhatiannya langsung masuk laporan (yang sekali-sebut: sekali per naskah) dan dicatat di `disebut`.
        tasarruf=True: kutipan «بتصرف» (cek_tasarruf)."""
        catat = Catat(self.ctx.sekali)
        e = cek_tasarruf(b, teks, catat) if tasarruf else cek(b, teks, catat, **pilihan)
        self.perhatian.extend(map(str, catat))
        disebut += catat
        return e

    def _gabung(self, temuan: Iterable[Any]) -> None:
        """Perhatian `cek` yang dikumpulkan di daftar tersendiri masuk laporan apa adanya."""
        for t in temuan:
            self.perhatian.append(str(t))
            if t.sekali is not None:
                self.ctx.sekali.add(t.sekali)

    def _kenali_kutipan(self, catatan: CatatanMentah) -> KonteksAwal:
        """Teks yang dirujuk catatan kaki ini dan kutipan bertanda petik tepat sebelumnya (mk)."""
        polos = self.polos
        penggal = polos[self.seg:]
        # catatan kaki tepat sesudah catatan kaki lain («[^…][^…]») merujuk teks yang sama dengan catatan kaki itu
        dirujuk = self.penggal_lalu = penggal if re.search(r"\w", penggal) else self.penggal_lalu
        # kutipan terakhir tepat sebelum catatan kaki; kutipan lain sejak catatan kaki sebelumnya tidak punya catatan kaki sendiri
        # Catatan penjelasan boleh berada di tengah kutipan, jadi pembukanya dapat sebelum seg.
        # Dua catatan sumber dapat membuktikan nukilan yang sama. Catatan penjelasan tanpa bukti
        # tidak perlu mengulang buktinya, kecuali ada penutup petik baru sesudah catatan terakhir.
        petik_utama = kutipan_akhir(polos) if catatan.berbukti or SISA_PETIK.search(seragam(penggal)) else None
        return KonteksAwal(catatan=catatan, penggal=penggal, dirujuk=dirujuk, seg_bukti=self.seg_bukti,
                           petik_utama=petik_utama)

    def _cek_rujukan_ayat(self, awal: KonteksAwal) -> None:
        """Ayat yang diketik sendiri, dan rujukan «سورة …، آية: n» yang harus cocok dengan {Q:} di kalimatnya."""
        catatan = awal.catatan
        isi, dirujuk, q_akhir = catatan.isi, awal.dirujuk, self.q_akhir
        isi_polos = norma.HARAKAT.sub("", isi)
        # ayat diketik sendiri lalu dirujuk «سورة …»: tidak pernah dicek ke mushaf, jadi bisa karangan
        # (di dalam tanda petik sudah ditolak di bawah: «سورة …» tidak membebaskan prosa di dalam kutipan)
        ketik = ayat_ketik(awal.penggal)
        if ketik and catatan.rujukan_surah:
            self.galat.append(f"ayat diketik langsung «{ketik[:40]}»: tidak dicek ke mushaf; tulis lewat {{Q:surah:ayat}}"
                              f"{ekor(isi, rapat=True)}")
        elif ketik:  # di matan, tanpa rujukan «سورة …»: bisa ayat karangan
            self.perhatian.append(f"ayat diketik langsung «{ketik[:40]}»: tidak dicek ke mushaf; tulis lewat {{Q:surah:ayat}}"
                                  f"{ekor(isi, rapat=True)}")
        elif ((catatan.rujukan_surah and re.search(r"[0-9٠-٩۰-۹]", isi_polos) or rujukan_ayat(isi))
              and (PENGANTAR_AYAT.search(re.split(r"﴿\d+:\d+(?:-\d+)?(?::\d+-\d+)?﴾", dirujuk)[-1])
                   or not re.search(r"﴿\d", dirujuk) and KURUNG_AYAT.search(dirujuk))
              and not catatan.berbukti and awal.petik_utama is None):
            # rujukan ayat bernomor, padahal teks sesudah {Q:} terakhir (atau seluruh teks yang dirujuk) mengutip ayat
            # («قال الله تعالى», «وقال:», atau berkurung): ayatnya diketik tanpa ﴿﴾ dan tidak pernah dicek ke mushaf.
            # Tidak kena: «سورة مكية…» (tanpa nomor) dan penyebutan tanpa kutipan («في سورة طه», «في آيات كثيرة»).
            # Kutipan bertanda petik sudah GAGAL «tanpa bukti» di bawah; yang berbukti <<…>> dicek ke sumbernya.
            self.galat.append(f"ayat sesudah pengantarnya tidak ditulis lewat {{Q:}}: tidak dicek ke mushaf; tulis ayatnya "
                              f"lewat {{Q:surah:ayat}}{ekor(isi, rapat=True)}")
        elif catatan.rujukan_surah and q_akhir:
            s, a = q_akhir
            nama = re.split(r"[،,:(]|\sآي", isi_polos[4:])[0]  # «سورة الفاتحة، آية: 2.» -> «الفاتحة»
            angka = isi_polos.translate(ANGKA_LATIN)
            ayat_sejak = {n for x, y in re.findall(rf"﴿{s}:(\d+)(?:-(\d+))?(?::\d+-\d+)?﴾", awal.penggal) for n in range(int(x), int(y or x) + 1)}
            tertulis = NOMOR_AYAT.search(angka)  # hanya nomor sesudah «آية»: juz, halaman, dan tahun di catatan bukan nomor ayat
            if (norma.padat(nama) != norma.padat(SURAH[s - 1]) or not all(re.search(rf"(?<!\d){x}(?!\d)", angka) for x in a.split("-"))
                    or ayat_sejak and tertulis and set(map(int, re.findall(r"\d+", tertulis[1]))) - ayat_sejak):
                self.galat.append(AYAT_TIDAK_COCOK.format(s, a, SURAH[s - 1]) + ekor(isi, rapat=True))
        elif (q_akhir and re.search(r"﴿\d", dirujuk) and (rj := rujukan_ayat(isi))
              and norma.padat(rj[0]) == norma.padat(SURAH[q_akhir[0] - 1])):
            # rujukan surat yang sama dengan {Q:} di kalimatnya, tidak diawali «سورة»: nomornya tetap harus nomor {Q:}.
            # Surat lain («انظر: سورة النساء، آية: 5») = rujukan silang, tidak dicocokkan.
            s, a = q_akhir
            if not all(re.search(rf"(?<!\d){x}(?!\d)", rj[1]) for x in a.split("-")):
                self.galat.append(AYAT_TIDAK_COCOK.format(s, a, SURAH[s - 1]) + ekor(isi, rapat=True))

    def _cek_tanda_petik(self, awal: KonteksAwal) -> KonteksCatatan:
        """Kutipan lain sejak catatan kaki sebelumnya, kurung yang jadi kutipan, dan tanda petik yang tidak berpasangan."""
        catatan = awal.catatan
        polos, seg = self.polos, self.seg
        mk = awal.petik_utama
        lain = tuple(kutipan_semua(polos[seg:])[:-1 if mk is not None else None])
        if mk is None and catatan.berbukti:  # «قال ﷺ: (…)», «{H:…}(…)»: kurung itu kutipan, dicek seperti "…"
            mk = kurung_akhir(polos, seg, self.h_pos)
        if mk is None and catatan.berbukti and self.bait and not lain:
            # bait #V tanpa tanda petik (bait syair lazim ditulis tanpa petik): seluruh baitnya lafaz penyair, dicek seperti "…"
            mk = polos[seg:].strip(" .،" + TAK_TERLIHAT) or None
        sisa = luar_petik(polos[seg:])
        if mk is None and catatan.berbukti and SISA_PETIK.search(sisa):  # nukilan utuh: tanda petiknya tidak menentukan apa pun
            self.perhatian.append(f"tanda petik tanpa pasangan sebelum catatan kaki: kutipannya tidak dikenali dan tidak dicek; "
                                  f"pakai \"…\" atau «…»{ekor(catatan.isi)}")
        # «"…" ... "…"»: dua kutipan disambung elipsis di luar petik
        if lain and DIPOTONG.search(sisa):
            self.perhatian.append("kutipan disambung ... di luar tanda petik: baca yang dilompati di kitab, pastikan makna dan "
                                  "pembicaranya tetap" + (ekor(catatan.isi) if catatan.isi else ekor(awal.penggal.strip(), apa="matan")))
        return KonteksCatatan(catatan=catatan, penggal=awal.penggal, dirujuk=awal.dirujuk,
                              seg_bukti=awal.seg_bukti, kutipan_utama=mk, lain=lain)

    def _batas_paragraf(self, konteks: KonteksCatatan) -> None:
        """Catatan kaki ini menutup teks yang dirujuknya."""
        self.seg = len(self.polos)
        # batas paragraf salinan: bukti Shamela, atau <<luar>> yang menutup kutipan (yang dicek/diberi perhatian).
        # «سورة …»/«سبق تخريجه» dan <<luar>> tanpa kutipan tidak: teks sebelumnya ikut dicek ke bukti berikutnya
        if konteks.catatan.sid_bukti or konteks.catatan.berbukti and konteks.kutipan_utama is not None:
            self.seg_bukti = self.seg

    def _cek_bentuk_luar(self, konteks: KonteksCatatan) -> None:
        """Bentuk <<luar|berkas.pdf|hal>>; catatan kaki berbukti kitab dicatat untuk `bukti`."""
        catatan = konteks.catatan
        for f in catatan.pdf:
            if len(f) != 2 or not f[0].strip() or not RENTANG_ANGKA.fullmatch(f[1]):
                raise TandaRusak(f"<<{LUAR}|{'|'.join(f)}>>: bentuknya <<{LUAR}|berkas.pdf|hal>>, hal = urutan halaman di berkas")
        pdf_bukti = [f"{LUAR}|{'|'.join(f)}" for f in catatan.pdf]
        if catatan.shamela or pdf_bukti:
            self.ctx.penunjuk.append({"n": self.ctx.baris, "bukti": [*catatan.shamela, *pdf_bukti], "runs": self.runs,
                                      "kutipan": konteks.kutipan_utama, "catatan": catatan.isi})

    def _putus_kutipan_3(
        self, isi: str, mk: str | None, terbukti: Sequence[Bukti], kutipan_3: Sequence[tuple[Bukti, Any]]
    ) -> None:
        ada_di = next((b.letak for b, e in kutipan_3 if not e), None)
        if ada_di is None and mk is not None and any(e for _, e in kutipan_3):
            for b in terbukti:
                if all(b is not x for x, _ in kutipan_3) and terbaca(b, mk):
                    ada_di = f"{b.sid}|{b.juz}|{b.p1}" if b.p1 == b.p2 else f"{b.sid}|{b.juz}|{b.p1}-{b.p2}"
                    break
        for b, e in kutipan_3:
            if not e:
                continue
            if ada_di:
                self.galat.append(
                    f"kutipan sebelum catatan kaki ada di <<{ada_di}>>, tetapi tidak di <<{b.letak}>> ({e.sebab}): "
                    f"tiap bukti <<sid|juz|hal>> tanpa potongan harus memuat kutipan itu. Bukti lain di catatan kaki "
                    f"takhrij (riwayat berlafaz lain, derajat dari kitab lain) → tulis berpotongan "
                    f"<<{b.letak}|lafaz yang ada di halaman itu>>, mis. kalimat derajatnya{ekor(isi)}")
            else:
                self.galat.append(f"{e}{ekor(isi)}")

    def _cek_bukti_shamela(self, konteks: KonteksCatatan) -> HasilBuktiShamela:
        """Tiap bukti <<sid|juz|hal(|potongan)>>: juz/halamannya ada, dan kutipan (atau potongannya) terbaca di sana."""
        catatan = konteks.catatan
        galat, perhatian, ctx = self.galat, self.perhatian, self.ctx
        isi, mk = catatan.isi, konteks.kutipan_utama
        terbukti: list[Bukti] = []
        disebut: list[Any] = []
        kutipan_4: list[tuple[Bukti, Any, Catat]] = []
        kutipan_3: list[tuple[Bukti, Any]] = []
        tiga = any(b.count("|") == 2 for b in catatan.shamela)
        tasarruf = mk is not None and bertasarruf(isi) and not TAKHRIJ_AWAL.match(isi)
        kc = tuple(k for k in kutipan_semua(isi) if (len(k.split()) >= 4 or kutipan_pendek_diantar(isi, k))
                   and not any(shamela.nomor_judul(k.strip())) and not judul_kitab(k, catatan.sid_bukti))
        s = seragam(self.polos)
        pengantar = re.split(r'[.،؛"«»\n]', s[:s.rfind(mk) - 1])[-1] if mk and mk in s else ""
        for teks in catatan.shamela:
            try:
                b = Bukti.urai(teks)
            except ValueError:
                raise TandaRusak(f"<<{teks}>>: bentuknya <<sid|juz|hal>> atau <<sid|juz|hal|potongan>>") from None
            if (e := b.salah()):
                galat.append(e + ekor(isi))
                if not diunduh(b.sid):
                    ctx.belum_diunduh.append(b.sid)
                continue
            terbukti.append(b)
            if b.potongan is None:
                if mk is None:
                    if not kc:
                        galat.append(f"catatan kaki berbukti <<{teks}>> tanpa potongan dan tanpa kutipan bertanda petik "
                                     f"sebelumnya: tambah potongan <<{teks}|lafaz>> atau beri tanda petik \"…\" pada "
                                     f"kutipannya{ekor(isi)}")
                    continue
                kutipan_3.append((b, self._cek(b, mk, disebut, tasarruf, kutipan=True, pengantar=pengantar)))
                continue
            e = self._cek(b, tandai_ayat(b.potongan), disebut)
            if e:
                galat.append(f"{e}{ekor(isi)}")
            elif mk is not None and not tiga:
                p = Catat()
                kutipan_4.append((b, cek_tasarruf(b, mk, p) if tasarruf else cek(b, mk, p, kutipan=True, pengantar=pengantar), p))
        self._putus_kutipan_3(isi, mk, terbukti, kutipan_3)
        bernomor, janggal = periksa_takhrij(isi, terbukti, mk)
        for pesan in janggal:
            kunci = ("takhrij", ctx.baris, isi[:45], pesan)
            if kunci not in ctx.sekali:
                ctx.sekali.add(kunci); perhatian.append(pesan + ekor(isi))
        periksa_derajat(isi, terbukti, bernomor, galat, perhatian)
        if kutipan_4 and all(e for _, e, _ in kutipan_4):
            b, e, _ = kutipan_4[0]
            galat.append(f"kutipan sebelum catatan kaki: {e}; kutipan bertanda petik harus ada di halaman "
                         f"buktinya (potongan <<…|potongan>> hanya membuktikan potongannya; nukilan makna tanpa tanda "
                         f"petik, diawali انظر){ekor(isi)}")
        else:
            sudah = {t.sebab for t in disebut}
            self._gabung(t for t in next((p for _, e, p in kutipan_4 if not e), []) if t.sebab not in sudah)
        return HasilBuktiShamela(terbukti=tuple(terbukti), kc=kc)

    def _cek_kutipan_di_catatan(self, konteks: KonteksCatatan, hasil: HasilBuktiShamela) -> None:
        """Kutipan bertanda petik di dalam catatan kaki itu sendiri harus terbaca di halaman buktinya."""
        catatan = konteks.catatan
        isi = catatan.isi
        for k in hasil.kc if hasil.terbukti else ():
            kq = tandai_ayat(k)  # {Q:} dicek seperti di matan
            temuan = [(cek(b.serentang(), kq, p := Catat(), kutipan=True, rinci=False), p) for b in hasil.terbukti]
            # kurung siku di kutipan catatan kaki dinilai sama dengan di matan (cek_kutipan.cek, cabang SISIPAN)
            self._gabung(dict.fromkeys(t for e, p in temuan if not e for t in p
                                       if t.jenis in (Jenis.SISIPAN_GANTI, Jenis.SISIPAN_TAMBAH)))
            if all(e for e, _ in temuan):
                # judul («"…"، مجلة …», «بعنوان "…"») atau sumber <<luar>>: cukup perhatian. GAGAL hanya untuk nukilan
                # yang diantar «…:» («قال الشيخ: "…"»), bukan «انظر:»/«بعنوان:»
                sebelum, _, sisa = seragam(isi).partition(k)
                sebelum, sesudah = sebelum[:-1].rstrip(), sisa[1:].lstrip()[:1]
                # «قال X: "…"، المصدر» / «قال X "…"» tetap nukilan walau disusul koma atau tanpa titik dua
                qaul = diantar_qaul(sebelum)
                nukilan = not catatan.luar and (qaul or sebelum.endswith(":") and sesudah not in ("،", ",") and not re.search(
                    r"(?:انظر|ينظر|راجع|بعنوان|عنوانه|كتاب|بحث|سلسلة)\s*:$", sebelum))
                (self.galat if nukilan else self.perhatian).append(
                    f"kutipan di dalam catatan kaki tidak ada di halaman buktinya: «{k[:40]}»; kalau itu judul, istilah, atau "
                    f"nukilan sumber di luar Shamela, buang tanda petiknya atau tambah <<{LUAR}>> dan cocokkan sendiri ke "
                    f"sumbernya{ekor(isi)}")

    def _cek_kutipan_lain(self, konteks: KonteksCatatan, hasil: HasilBuktiShamela) -> None:
        """Kutipan lain sejak catatan kaki sebelumnya: perhatian, kecuali yang terbaca di halaman bukti catatan kaki ini
        atau yang memang judul yang disebut di catatan kaki itu; tiga kata atau kurang tanpa «قال …:» biasanya istilah."""
        isi = konteks.catatan.isi
        for k in konteks.lain:
            if len(k.split()) < 4 and not kutipan_pendek_diantar(konteks.penggal, k) or norma.padat(k) in norma.padat(isi):
                continue
            if any(terbaca(b, k) for b in hasil.terbukti):
                continue
            self.perhatian.append(f"kutipan tanpa catatan kaki sendiri (hanya kutipan tepat sebelum [^ yang dicek): «{k[:40]}»: "
                                  f"beri catatan kaki berbukti, atau buang tanda petiknya"
                                  f"{ekor(isi, rapat=True)}")

    def _takhrij_dulu(self, mk: str, kunci: Sequence[str]) -> bool:
        """«سبق تخريجه، ص{P:k}»: kutipan mk ada di halaman bukti catatan kaki pertama {H:…|k} (potongan lain hadits yang
        sama pun boleh), dicek seperti kutipan biasa (kata utuh, kata nafi yang dibuang). Tanpa bukti di sana: mk harus
        sama dengan (atau kata-kata utuh dari) kutipan {H:} itu."""
        dicari = {"h_" + k for k in kunci}
        dulu = [d for k, d in self.ctx.ditakhrij.items() if k in dicari]
        for kutipan_h, bukti in dulu:
            for b in bukti:
                p = Catat()
                if not cek(b.serentang(), mk, p, kutipan=True):
                    self._gabung(p)
                    if kutipan_h and hadits_lain(b, kutipan_h, mk):
                        self.perhatian.append(f"kutipan «سبق تخريجه» ada di halaman bukti takhrij pertamanya, tetapi di hadits bernomor "
                                              f"lain, bukan hadits «{kutipan_h[:30]}»: pastikan itu hadits yang ditakhrij")
                    return True
        kata = lambda t: " " + " ".join(norma.padat(w) for w in t.split() if norma.padat(w)) + " "
        return any(not bukti and kutipan_h and kata(mk).strip() and kata(mk) in kata(kutipan_h) for kutipan_h, bukti in dulu)

    def _cek_hadits(self, konteks: KonteksCatatan, hasil: HasilBuktiShamela) -> StatusPengecualian:
        """{H:} sejak catatan kaki sebelumnya dicocokkan dengan buktinya; «سبق تخريجه، ص{P:k}» dengan takhrij pertamanya."""
        catatan = konteks.catatan
        hadits_idx, isi, mk = self.ctx.hadits_idx, catatan.isi, konteks.kutipan_utama
        for h in hadits_idx[self.seg_h:]:
            self.ctx.ditakhrij[h["k"]] = (mk, list(hasil.terbukti))
            # salinannya ikut tertulis di bahan rakit sejak dulu; dibuang = CETAK_SHA256 tiap bahts berhadits berganti
            h.setdefault("kutipan", mk); h.setdefault("bukti", [(str(b.sid), b.juz, b.p1, b.p2) for b in hasil.terbukti])
            g, p = hadits_janggal(h["t"], h["r"], mk, hasil.terbukti, konteks.penggal)
            self.galat.extend([g + ekor(isi)] if g else [])
            self.perhatian.extend([p + ekor(isi)] if p else [])
        self.seg_h = len(hadits_idx)
        # pengecualian: rujukan ayat «سورة …» sesudah {Q:}, dan «سبق تخريجه، ص{P:…}» (buktinya di catatan kaki pertama)
        # «سورة …» hanya untuk kutipan yang memuat ayat itu; «سبق تخريجه، ص{P:k}» hanya untuk kutipan yang sama
        # dengan kutipan {H:…|k} di catatan kaki pertamanya
        p_kunci = re.findall(r"\{P:([a-z]+)\}", isi)
        # «سورة …» hanya membebaskan kutipan yang isinya ayat saja; prosa lain di dalamnya butuh bukti
        dikecualikan = (
            (catatan.rujukan_surah and bool(self.q_akhir) and mk is not None and "﴿" in mk
             and not norma.padat(AYAT_DI_KUTIPAN.sub(" ", mk)))
            or (catatan.sabaqa and bool(p_kunci) and mk is not None and self._takhrij_dulu(mk, p_kunci))
        )
        if dikecualikan:
            return StatusPengecualian.DIKECUALIKAN
        # sudah GAGAL di sini: kutipannya tidak digagalkan lagi sebagai «tanpa bukti»
        if not catatan.shamela and mk is not None and catatan.sabaqa and p_kunci:
            self.galat.append(f"kutipan «{mk[:30]}» berbeda dari yang ditakhrij di {{H:…|{p_kunci[0]}}}: beri bukti <<sid|juz|hal>>"
                              f"{ekor(isi)}")
            return StatusPengecualian.GAGAL_TAKHRIJ
        return StatusPengecualian.PERLU_BUKTI

    def _cek_tanpa_bukti(self, konteks: KonteksCatatan, status: StatusPengecualian) -> None:
        """Bukti PDF selalu dicek; kutipan atau rujukan kitab tanpa bukti Shamela = GAGAL atau perhatian."""
        catatan = konteks.catatan
        isi, mk, galat, perhatian = catatan.isi, konteks.kutipan_utama, self.galat, self.perhatian
        # tiap bukti PDF selalu dicek (juga sesudah سورة / سبق تخريجه): berkas dan halamannya tetap harus benar
        if catatan.pdf:
            for berkas, hal in catatan.pdf:
                cek_pdf(self.ctx.folder, berkas.strip(), hal, mk, galat, perhatian, isi)
        elif not catatan.shamela and mk is not None and status is StatusPengecualian.PERLU_BUKTI:
            if catatan.luar:
                # <<luar>> hanya untuk sumber yang memang tidak ada di Shamela: judul kitab Shamela = GAGAL
                judul, persis, mirip = judul_shamela(isi)
                if persis:
                    galat.append(f"«{judul}» ada di Shamela (nomor {'، '.join(map(str, persis))}): <<{LUAR}>> hanya untuk "
                                 f"sumber di luar Shamela; ambil kitabnya lalu tulis <<sid|juz|hal>>{ekor(isi)}")
                else:
                    mirip_pesan = (f"; «{judul}» mirip kitab Shamela nomor {'، '.join(map(str, mirip[:3]))}: kalau itu sumbernya, "
                                   f"ambil lalu pakai <<sid|juz|hal>>") if mirip else ""
                    perhatian.append(f"kutipan «{mk[:30]}» dari sumber di luar Shamela (<<{LUAR}>>): mesin tidak bisa mengeceknya, "
                                     f"cocokkan sendiri lafaz dan halamannya ke sumbernya{mirip_pesan}{ekor(isi)}")
            else:
                galat.append(f"kutipan «{mk[:30]}» tanpa bukti: tambahkan <<sid|juz|hal>> di catatan kakinya; "
                             f"sumber yang tidak ada di Shamela (jurnal, PDF penelitian): tulis <<{LUAR}>>{ekor(isi)}")
        elif not catatan.shamela and not catatan.luar and not (catatan.rujukan_surah or catatan.sabaqa) and rujukan_halaman(isi):
            # rujukan kitab (juz/halaman, رقم الحديث) tanpa kutipan bertanda petik: penisbatan yang belum dibuktikan
            perhatian.append(f"rujukan kitab tanpa bukti (halaman atau nomor hadits tercetak, tetapi tidak ada <<…>>): "
                             f"tambahkan <<sid|juz|hal>>; sumber yang tidak ada di Shamela: tulis <<{LUAR}>>{ekor(isi)}")

    def _cek_penisbatan(self, konteks: KonteksCatatan, hasil: HasilBuktiShamela) -> None:
        """Juz/halaman dan nama kitab yang tercetak di catatan kaki cocok dengan buktinya; standar dan urutan sumber."""
        catatan = konteks.catatan
        isi, terbukti, galat, perhatian = catatan.isi, hasil.terbukti, self.galat, self.perhatian
        salah_hal = cocok_halaman(catatan.mentah if (catatan.luar or catatan.pdf) else isi, terbukti, perhatian)
        galat += [salah_hal.pesan] if salah_hal else []
        sid = [b.sid for b in terbukti]
        g, p = kitab_lain(isi, sid) if "سبق تخريجه" not in isi else (None, None)
        galat += [g + ekor(isi)] if g else []
        perhatian += [p + ekor(isi)] if p else []
        st = standar_sumber(konteks.penggal, isi, sid)
        self.ctx.standar.extend([{**st, "n": self.ctx.baris}] if st else [])
        # halaman yang salah dibetulkan dulu: letak kitab di catatan kaki itu bisa ikut berubah
        u = urutan_sumber(isi, terbukti) if not salah_hal else None
        perhatian += [u] if u else []

    def _cek_tautsiq(self, konteks: KonteksCatatan, hasil: HasilBuktiShamela) -> None:
        """Bentuk rujukan (cek_tautsiq): data cetak di rujukan pertama tiap kitab, «المصدر نفسه», «؛» antarsumber, nama
        tanpa gelar, dan «ص»/«ج» tanpa titik."""
        catatan = konteks.catatan
        self.perhatian.extend(data_cetak(catatan.isi, hasil.terbukti, self.ctx.dirujuk))
        sumber = frozenset((*catatan.sid_bukti, *(f"{LUAR}|{p[0]}" for p in catatan.pdf)))
        nafsih, self.ctx.sumber_lalu = sumber_nafsih(catatan.isi, sumber, self.ctx.sumber_lalu), sumber
        for p in (nafsih, pemisah_sumber(catatan.isi, hasil.terbukti) if len(hasil.terbukti) > 1 else None,
                  gelar(catatan.isi, "fn"), titik_singkatan(catatan.isi)):
            if p:
                self.perhatian.append(p)

    def _cek_naql(self, konteks: KonteksCatatan, hasil: HasilBuktiShamela) -> None:
        """Cara menukil (cek_naql): lafaz kitab di luar tanda petik, tanda «انظر», dan kutipan yang terlalu panjang."""
        isi = konteks.catatan.isi
        penggal_naql = konteks.penggal
        if konteks.kutipan_utama and konteks.kutipan_utama not in seragam(konteks.penggal):
            idx = seragam(self.polos).rfind(konteks.kutipan_utama)
            if idx >= 0:
                awal_kal = max(konteks.seg_bukti, max((self.polos.rfind(p, 0, idx) + 1 for p in ".\n"), default=0))
                penggal_naql = self.polos[awal_kal:]
        for p in (salinan(penggal_naql, konteks.kutipan_utama, isi, hasil.terbukti),
                  isyarat(penggal_naql, konteks.kutipan_utama, isi, hasil.terbukti, hasil.kc),
                  panjang(konteks.kutipan_utama, isi)):
            if p:
                self.perhatian.append(p)

    def _pasang_catatan(self, catatan: CatatanMentah) -> None:
        """Catatan kaki jadi bahan rakit: diurai sendiri, nomornya dipasang di matan."""
        isi = catatan.isi
        kata = anzhur_cetak(self.ctx.meta)
        if kata == "":  # @tanpa: anzhur: kata itu tidak dicetak, `cek` tetap membacanya
            isi = TANPA_ANZHUR.sub(r"\g<pra>", isi)
        elif kata:  # @anzhur: satu kata yang sama di tiap catatan kaki
            isi = GANTI_ANZHUR.sub(lambda m: m["pra"] + m["wa"] + kata, isi)
        sub = urai(isi, self.ctx, di_catatan=True)
        self.ctx.catatan.append({"runs": sub, "bukti": len(catatan.shamela), "luar": catatan.luar, "pdf": len(catatan.pdf)})
        self.runs.append({"fn": len(self.ctx.catatan) - 1})

    PENANGAN: ClassVar[dict[str, Any]] = {"**": _tebal, "((": _matn_dicabut, "{Q:": _ayat, "{H2:": _hadits_lagi, "{H:": _hadits,
                "{P:": _rujuk_halaman, "{A:": _jangkar, "{X}": _khulasah, "[^": _catatan_kaki, "]": _kurung_nyasar}
    TOKEN = re.compile("(" + "|".join(re.escape(k) + (r"[^}]*\}" if k.endswith(":") else "") for k in PENANGAN) + ")")
