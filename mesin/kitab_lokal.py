# SPDX-License-Identifier: AGPL-3.0-or-later
"""Akses kitab Shamela yang sudah diunduh: rekaman per juz/halaman, juz dan halaman yang tidak ada, teks
beberapa halaman yang disambung, bagian kitab (المقدمة، الكتاب…) tempat sebuah kutipan, dan letak bagian-bagian
kutipan di teks sebuah kitab (dipakai `cek` dan `bukti`)."""
import bisect, dataclasses, enum, re
from typing import NamedTuple

import cocok
import norma
import shamela
from dasar import AD, ANGKA_LATIN, DIGIT, RENTANG_ANGKA, RENTANG_MAKS, perintah

KEPALA_HADITS = re.compile(r"^[ \t\u200e\u200f]*(?:(\d+)[ \t]*[-–][ \t]*\((\d+)\)|\((\d+)\)[ \t]*[-–][ \t]*(?=[^\d\s])"
                           r"|(\d+(?:[ \t]*[،,و–-][ \t]*\d+)*)[ \t]*[-–][ \t]*(?=[^\d\s]))", re.M)
BUKAN_KEPALA = frozenset(map(norma.padat, ("باب", "كتاب", "فصل", "مسألة")))  # judul bernomor, bukan hadits…
SANAD = re.compile("حدث|اخبر|انبا|ثنا$")  # …kecuali diikuti sanad: «3403 - باب حدثني» di Bukhari
BELUM_DIUNDUH = "kitab {} belum diunduh"  # pesan GAGAL per bukti


def bersih_hadits(body):
    """Teks kepala hadits: tag dan penanda halaman jadi satu spasi; angka 0-9.
    «(n)» di awal baris tetap ada karena ia salah satu bentuk kepala hadits."""
    return norma.PENANDA.sub(" ", norma.TAGS.sub(" ", body)).translate(ANGKA_LATIN).replace("\r", "\n")


def kepala_hadits(body):
    """(teks, kepala, batas). kepala = [(letak, nomor)] di awal baris: «3561 - حدثنا», «3980 - 3981 - حدثنا», «36 - (2408)»,
    «(102) - حدثنا». batas = kepala yang memisahkan hadits: di Muslim hanya nomor berkurung. «5736 - (1)» di Ahmad juga
    terbaca kepala walau (1) nomor catatan: dua angkanya masuk `kepala`, jadi nomor yang benar tetap ditemukan."""
    baris = bersih_hadits(body)
    kepala, kurung = [], []
    for m in KEPALA_HADITS.finditer(baris):
        awal = list(map(norma.padat, baris[m.end():m.end() + 60].split()[:2]))
        if awal and awal[0] in BUKAN_KEPALA and not (len(awal) > 1 and SANAD.match(awal[1])):
            continue
        if m[2] or m[3]:
            kurung.append((m.start(), int(m[2] or m[3])))
        kepala += [(m.start(), int(x)) for x in DIGIT.findall(m[0])]
    return baris, kepala, kurung or kepala


def nomor_hadits(body, nomor):
    """Nomor berdiri sebagai kepala hadits; nomor ayat, catatan, dan rentang halaman tidak ikut."""
    return any(n == int(nomor) for _, n in kepala_hadits(body)[1])


@shamela.cache_kitab()
def kitab(sid):
    """Nomor rekaman kitab per juz ({part: [i]}, urut berkas; juz urut kemunculan pertamanya), dari shamela.indeks."""
    juz = {}
    for i, x in enumerate(shamela.indeks(sid)):
        juz.setdefault(x[0], []).append(i)
    return juz


def _nomor_juz(sid, juz):
    """Nomor rekaman juz itu (juz "-" = semua juz, urut juz lalu urut berkas), lihat `kitab`."""
    return [i for ii in kitab(sid).values() for i in ii] if juz == "-" else kitab(sid)[juz]


class _IndeksJuz(NamedTuple):
    urut: list[int]
    kunci: list[int]
    akhir: list[int]
    maks_akhir: list[int]
    pos: dict[int, int] | None


@shamela.cache_kitab()
def _indeks_juz(sid, juz) -> _IndeksJuz:
    ix = shamela.indeks(sid)
    semua = _nomor_juz(sid, juz)
    urut = sorted(semua, key=lambda i: ix[i][1] or 0)
    kunci = [ix[i][1] or 0 for i in urut]
    akhir = [ix[i][2] for i in urut]
    maks_akhir = []
    m = -1
    for z in akhir:
        if z > m:
            m = z
        maks_akhir.append(m)
    pos = {i: k for k, i in enumerate(semua)} if juz == "-" else None
    return _IndeksJuz(urut, kunci, akhir, maks_akhir, pos)


def rekaman(sid, juz, p1=0, p2=float("inf")):
    """Rekaman juz itu (juz "-" = semua) yang menyentuh halaman p1..p2. Hanya rekaman itu yang diurai."""
    idx = _indeks_juz(sid, juz)
    hi = len(idx.urut) if p2 == float("inf") else bisect.bisect_right(idx.kunci, p2)
    kena = []
    for k in range(hi - 1, -1, -1):
        if idx.maks_akhir[k] < p1:
            break
        if idx.akhir[k] >= p1:
            kena.append(idx.urut[k])
    if len(kena) > 1:
        kena.sort(key=idx.pos.__getitem__ if idx.pos is not None else None)
    if len(kena) > 1:
        shamela.muat_blok(sid, (i // shamela.BLOK_HALAMAN for i in kena))
    return [shamela.rekaman_ke(sid, i) for i in kena]


def rekaman_urut(sid, juz, p1=0, p2=float("inf")):
    """`rekaman` urut halaman lalu page_id (rekaman judul bab di Shamela bisa ditaruh di akhir berkas)."""
    return sorted(rekaman(sid, juz, p1, p2), key=lambda r: (r.get("page_num") or 0, r.get("page_id") or 0))


def urut_juz(j):
    """Juz berangka dulu menurut angkanya, lalu yang bernama (mis. المقدمة)."""
    return (not str(j).isdigit(), str(j).zfill(4))


@shamela.cache_kitab()
def _diunduh_di(root, sid):
    return (root / str(sid) / "pages.jsonl.gz").exists()


def diunduh(sid):
    return _diunduh_di(shamela.ROOT, int(sid) if str(sid).isdecimal() else sid)


def _salah_juz(sid, juz, hal):
    """'' kalau kitab sid sudah diunduh dan punya juz itu; selain itu pesan kesalahannya."""
    if not diunduh(sid):
        return f"{BELUM_DIUNDUH.format(sid)} ({perintah(f'ambil {sid}')})"
    juz_ada = set(kitab(sid))
    # kitab satu jilid = satu nilai juz saja, atau bagiannya hanya bernama (mis. المقدمة + الكتاب) tanpa juz berangka
    if juz == "-" and len(juz_ada) > 1 and any(str(j).isdigit() for j in juz_ada):
        rentang = shamela.rentang_juz(sid)
        p1 = int(hal.partition("-")[0]) if hal.partition("-")[0].isdecimal() else 0
        # halaman bersambung antarjilid («متسلسلة الترقيم»): juz yang rentangnya memuat halaman itu
        contoh = next((j for j, (a, z) in rentang.items() if a <= p1 <= z), sorted(juz_ada, key=urut_juz)[0])
        return (f"kitab {sid} berjilid: tulis juz-nya, mis. <<{sid}|{contoh}|{hal}>>; yang ada: {shamela.daftar_juz(sid)} "
                f"(juz \"-\" hanya untuk kitab satu jilid; bentuk buktinya: `kartu {sid}`)")
    if juz != "-" and juz not in juz_ada:
        if juz_ada == {None}:
            return f"kitab {sid} satu jilid: tulis juz \"-\", mis. <<{sid}|-|{hal}>>"
        return f"kitab {sid} tidak punya juz {juz} (yang ada: {'، '.join(sorted(juz_ada - {None}, key=urut_juz))})"
    return ""


def rentang_halaman(hal):
    """Pasangan angka halaman «n» atau «n-m»; kebijakan rentang tetap diperiksa pemanggilnya."""
    a, _, z = hal.partition("-")
    return int(a), int(z or a)


def _salah_halaman(hal):
    """'' kalau halaman bukti «n» atau «n-m» masuk akal; selain itu pesan kesalahannya."""
    p1, p2 = rentang_halaman(hal)
    if p1 < 1:
        return (f"halaman 0 tidak ada: teks tanpa nomor halaman (mukadimah, sampul jilid) tidak bisa dirujuk ke halaman "
                f"cetak: {hal}")
    if p2 < p1:
        return f"rentang halaman terbalik: {hal}"
    if p2 - p1 > RENTANG_MAKS:
        return f"rentang halaman bukti terlalu lebar (lebih dari {RENTANG_MAKS} halaman): {hal}"
    return ""


@dataclasses.dataclass(frozen=True)
class Bukti:
    """Satu bukti Shamela <<sid|juz|hal>> atau <<sid|juz|hal|potongan>> yang sudah diurai. Semua pemeriksa menerima
    objek ini, bukan teksnya."""
    sid: int
    juz: str
    hal: str  # seperti ditulis («5», «5-7»): bentuk ini yang dicetak di pesan
    p1: int
    p2: int
    potongan: str | None = None

    @classmethod
    def urai(cls, teks):
        """Dari teks di antara << dan >>; ValueError kalau bentuknya bukan bukti Shamela."""
        f = teks.split("|")
        if len(f) not in (3, 4) or not DIGIT.fullmatch(f[0]) or not RENTANG_ANGKA.fullmatch(f[2]):
            raise ValueError(teks)
        return cls(int(f[0]), f[1], f[2], *rentang_halaman(f[2]), f[3] if len(f) == 4 else None)

    @property
    def tempat(self):
        """(sid, juz, p1, p2): dua bukti di tempat yang sama (potongannya beda) = satu tempat."""
        return self.sid, self.juz, self.p1, self.p2

    @property
    def letak(self):
        """«sid|juz|hal» seperti ditulis, tanpa potongannya."""
        return f"{self.sid}|{self.juz}|{self.hal}"

    def salah(self):
        """'' kalau juz dan halamannya ada di kitab itu; selain itu pesan kesalahannya."""
        return _salah_juz(self.sid, self.juz, self.hal) or _salah_halaman(self.hal)

    def serentang(self):
        """Bukti yang sama dengan halaman ditulis «p1-p2» (bentuk pesan pemeriksaan ulang sebuah kutipan ke bukti ini)."""
        return dataclasses.replace(self, hal=f"{self.p1}-{self.p2}")


@shamela.cache_kitab()
def halaman_janggal(sid, juz):
    """{halaman: (sebelum, sesudah)}: nomor halaman rekaman yang menyendiri jauh dari halaman lain juz itu (lebih dari
    RENTANG_MAKS di bawahnya dan di atasnya), biasanya salah ketik Shamela (ص3110 di antara ص310 dan ص312 di jilid
    ±520 halaman). sebelum/sesudah = nomor rekaman tetangganya di berkas."""
    ix = shamela.indeks(sid)
    semua = _nomor_juz(sid, juz)
    nomor = sorted({ix[i][1] for i in semua if ix[i][1]})
    sendiri = {n for k, n in enumerate(nomor) if k and n - nomor[k - 1] > RENTANG_MAKS
               and (k == len(nomor) - 1 or nomor[k + 1] - n > RENTANG_MAKS)}
    return {ix[i][1]: (ix[semua[k - 1]][1] if k else None, ix[semua[k + 1]][1] if k + 1 < len(semua) else None)
            for k, i in enumerate(semua) if ix[i][1] in sendiri}


def rekaman_dulu(sid, juz, p1, p2):
    """Rekaman tepat sebelum rekaman pertama yang menyentuh halaman p1..p2 (kata di akhir halaman sebelumnya); None kalau tidak ada."""
    ix = shamela.indeks(sid)
    semua = sorted(_nomor_juz(sid, juz), key=lambda i: ix[i][1] or 0)
    for k, i in enumerate(semua):
        if ix[i][2] >= p1 and (ix[i][1] or 0) <= p2:
            return shamela.rekaman_ke(sid, semua[k - 1]) if k else None
    return None


class LetakTemuan(enum.Enum):
    """Letak kutipan yang ditemukan di halaman bukti kitab Shamela."""
    MATAN = "matan"
    HASYIAH = "hasyiah"
    HASYIAH_SAMAR = "hasyiah?"

    @property
    def di_hasyiah(self) -> bool:
        return self is not LetakTemuan.MATAN


# tempat kutipan dicari, berurutan: (bagian rekaman, `catatan` cocok.tempat). Matan = body selain حاشية yang tertulis di
# body sesudah garis pemisah ___ (`cocok.catatan_body`); حاشية = ruas itu dan footnotes
SISI = (("body", False), ("body", True), ("footnotes", None))


def cari_di(
    sid, juz, p1, p2, q, utuh, kata=()
) -> tuple[LetakTemuan | None, tuple[int | None, int | None, str] | None]:
    """Cari q (sudah `padat`) di juz/halaman p1..p2, matan dan حاشية per halaman.
    Kembalikan (jenis, None): jenis `LetakTemuan` (`MATAN`, `HASYIAH`, atau `HASYIAH_SAMAR` untuk حاشية tanpa penanda
    halaman di rekaman banyak halaman); atau (None, (awal, akhir, tanda)) kalau hanya ada di halaman lain; atau (None, None)."""
    lain: tuple[int | None, int | None, str] | None = None
    hasyiah: LetakTemuan | None = None
    rr = rekaman_urut(sid, juz, p1, p2)
    for r in rr:
        for bagian, catatan in SISI:
            h = cocok.tempat(r, q, bagian, utuh, kata, (p1, p2), catatan)  # q yang muncul dua kali: yang di p1..p2 didahulukan
            if not h:
                continue
            a, z = h[0] or 0, h[1] or 0
            if p1 <= a and z <= p2:
                if catatan is False:
                    return LetakTemuan.MATAN, None
                hasyiah = LetakTemuan.HASYIAH
            elif bagian != "body" and a <= p2 and z >= p1 and h[0] != h[1]:
                if hasyiah is None:
                    hasyiah = LetakTemuan.HASYIAH_SAMAR
            else:
                lain = lain or (h[0], h[1], "" if catatan is False else " [حاشية]")
            # Matan di halaman lain tidak menutup pencarian حاشية pada rekaman yang sama.
    if hasyiah is None and len(rekaman(sid, juz, p1, p2)) > 1:  # kutipan yang menyambung dari satu rekaman ke berikutnya
        for bagian, catatan in SISI:  # حاشية yang bersambung («… =» lalu «= …» di halaman berikutnya)
            for g in gabung(sid, juz, p1, p2):
                h = cocok.tempat(g, q, bagian, utuh, kata, (p1, p2), catatan)
                if h and p1 <= (h[0] or 0) and (h[1] or 0) <= p2:
                    return (LetakTemuan.MATAN if catatan is False else LetakTemuan.HASYIAH), None
    return (hasyiah, None) if hasyiah is not None else (None, lain)


def akhir_rekaman(r):
    """Halaman cetak terakhir rekaman r (page_num, atau penanda ⦗n⦘ terbesar di matannya)."""
    return max([r.get("page_num") or 0] + [int(n) for n in norma.PENANDA.findall(r.get("body") or "")])


@shamela.cache_kitab(4096)
def gabung(sid, juz, p1, p2):
    """Rekaman-rekaman yang menyentuh halaman p1..p2 sebagai rangkaian rekaman: awal tiap rekaman diberi penanda
    halaman ⦗n⦘, jadi kutipan yang menyambung lintas rekaman tetap dicek per kata dan halamannya tetap tercatat.
    Rekaman diurutkan menurut halamannya (urutan berkas Shamela bisa melompat: mukadimah diselipkan di tengah, dua
    rangkaian halaman berselang-seling), dan hanya rekaman yang halamannya bersambung (sama atau +1) yang dirangkai:
    teks dua halaman yang tidak bersambung tidak boleh jadi satu kutipan."""
    hasil: list[dict] = []
    for r in rekaman_urut(sid, juz, p1, p2):
        n = r.get("page_num")
        if hasil and n and hasil[-1]["akhir_rekaman"] <= n <= hasil[-1]["akhir_rekaman"] + 1:
            g = hasil[-1]
            for bagian, _ in norma.BAGIAN:
                g[bagian] += f" ⦗{str(n).translate(AD)}⦘ " + (r.get(bagian) or "")
        else:
            g = {bagian: r.get(bagian) or "" for bagian, _ in norma.BAGIAN} | {"page_num": n}
            hasil.append(g)
        g["akhir_rekaman"] = max(g.get("akhir_rekaman", 0), akhir_rekaman(r))
    return hasil


def bagian_kitab(isi, bukti):
    """Catatan kaki berbukti beberapa kitab: [(teks, bukti kitab itu)] dipotong di judul tiap kitab, supaya halaman yang
    tercetak dicocokkan dengan bukti kitabnya sendiri. Judul yang tidak ketemu (disingkat lain) = tidak dipotong."""
    sids = list(dict.fromkeys(b.sid for b in bukti))
    if len(sids) < 2:
        return [(isi, bukti)]
    peta = [i for i, ch in enumerate(isi) if not norma.HARAKAT.match(ch)]
    polos = "".join(isi[i] for i in peta)
    letak, terpakai = {}, {}
    data = {sid: shamela.info(sid) for sid in sids}
    # pengarang di dalam judul katalog bukan bagian judul: «المغني لابن قدامة» ditulis «المغني، ابن قدامة»
    judul = {sid: shamela.kata_judul(norma.HARAKAT.sub("", data[sid]["title_ar"]).split(" - ")[0]) for sid in sids}
    cari = lambda teks, luar: next((m for m in re.finditer(rf"(?<!\w)و?{re.escape(teks)}(?!\w)", polos)  # «ورياض الصالحين»
                                    if not any(a <= m.start() < z for a, z in luar)), None)
    # judul terpanjang dulu: «زاد المستقنع» di dalam «الشرح الممتع على زاد المستقنع» bukan tempat kitab متن-nya
    for sid in sorted(sids, key=lambda x: -len(judul[x])):
        kata = judul[sid]
        for n in range(len(kata), min(2, len(kata)) - 1, -1):
            m = cari(" ".join(kata[:n]), terpakai.values())
            if m:
                letak[sid] = peta[m.start()]; terpakai[sid] = m.span(); break
    # nama pengarang juga tempat kitabnya: takhrij «أخرجه البخاري، …، 7/2، ومسلم، …، 2/1020» (judul lengkapnya, kalau
    # ada, baru di data cetak di ujung), «المغني، ابن قدامة، …؛ والذخيرة، القرافي، …». Yang paling depan yang dipakai.
    # Pengarang yang sama untuk dua kitab di catatan kaki ini tidak menunjuk kitab mana pun.
    nama = {sid: norma.HARAKAT.sub("", data[sid].get("main_author_name_ar") or "").strip() for sid in sids}
    for sid in sids:
        if nama[sid] and list(nama.values()).count(nama[sid]) == 1:
            m = cari(nama[sid], [z for s, z in terpakai.items() if s != sid])
            if m and peta[m.start()] < letak.get(sid, len(isi)):
                letak[sid] = peta[m.start()]
    if len(letak) < len(sids):
        return [(isi, bukti)]
    urut = sorted(sids, key=letak.__getitem__)
    if len(set(letak.values())) < len(sids):
        return [(isi, bukti)]
    batas = [0] + [letak[s] for s in urut[1:]] + [len(isi)]
    return [(isi[batas[i]:batas[i + 1]], [b for b in bukti if b.sid == s]) for i, s in enumerate(urut)]


@shamela.cache_kitab()
def kitab_meta(sid):
    try:
        m = shamela.info(sid)
    except (LookupError, OSError, ValueError):
        return None
    try:
        wafat = int(m.get("main_author_death_hijri") or 99999)
    except ValueError:
        wafat = 99999
    return {"wafat": wafat, "kategori": int(m.get("category_id") or 0), "judul": m.get("title_ar") or str(sid)}


@shamela.cache_kitab(4)  # banyak GAGAL di kitab yang sama tidak membaca ulang; memori tetap kecil
def rangkaian_kitab(sid):
    """Rangkaian rekaman kitab sid dari teks `padat`-nya (`norma.Padat`): [(juz, tanda, teks, ruas)], teks dalam `bait`.
    Aturannya sama dengan `gabung`: urut halaman, dan hanya rekaman yang halamannya bersambung (sama atau +1) di juz
    yang sama yang dirangkai. ruas = (padat_, bagian, awal tiap rekaman di teks, nomor rekamannya), dibaca `halaman_di`.
    `jejak` melepasnya tiap kitab."""
    padat_, ix = shamela.padat_kitab(sid), shamela.indeks(sid)
    hasil = []
    for j, ii in kitab(sid).items():
        urut = sorted(ii, key=lambda i: ix[i][1] or 0)
        for s, (_, tanda) in enumerate(norma.BAGIAN):
            t, mulai = padat_.teks[s], padat_.deret[s]["mulai"]
            rek, awal, panjang, akhir = [], [], 0, 0
            for i in urut:
                n = ix[i][1]
                if panjang and not (n and akhir <= n <= akhir + 1):
                    hasil.append((j, tanda, b"".join(t[mulai[r]:mulai[r + 1]] for r in rek), (padat_, s, awal, rek)))
                    rek, awal, panjang, akhir = [], [], 0, 0
                rek.append(i); awal.append(panjang)
                panjang += mulai[i + 1] - mulai[i]
                akhir = max(akhir, ix[i][2])
            if panjang:
                hasil.append((j, tanda, b"".join(t[mulai[r]:mulai[r + 1]] for r in rek), (padat_, s, awal, rek)))
    return hasil


def _halaman_di(ruas, a, z):
    """Rentang halaman cetak (kecil-besar) potongan teks[a:z] rangkaian yang ruasnya `ruas` (lihat `rangkaian_kitab`):
    halaman awal ruas pertama yang berakhir sesudah a, halaman akhir ruas pertama yang berakhir di z atau sesudahnya."""
    padat_, s, awal, rek = ruas
    d = padat_.deret[s]

    def ruas_di(x, cari):  # ruas rekaman yang memuat letak x (rekaman kosong tidak memuat apa pun)
        k = bisect.bisect_right(awal, x) - 1
        i = rek[k]
        return d["h1"], d["h2"], cari(d["akhir"], x - awal[k], d["ruas"][i], d["ruas"][i + 1])
    h1s, _, k1 = ruas_di(a, bisect.bisect_right)
    _, h2s, k2 = ruas_di(z - 1, lambda deret, x, lo, hi: bisect.bisect_left(deret, x + 1, lo, hi))
    h1, h2 = (None if x == norma.TANPA_HAL else x for x in (h1s[k1], h2s[k2]))
    return (h2, h1) if (h1 or 0) > (h2 or 0) else (h1, h2)  # penanda halaman yang menurun di satu rekaman


def tempat_kitab(rangkaian, bagian):
    """Juz, rentang halaman, dan tanda (matan/حاشية) tempat SEMUA bagian kutipan berurutan: boleh menyambung ke halaman
    berikutnya, paling lebar RENTANG_MAKS halaman. None kalau tidak ada. Hanya petunjuk: putusannya tetap milik `cek`.
    Yang ditunjuk rentang tersempit: kutipan ber-... tidak boleh ditunjuk di tempat bagian umumnya kebetulan berjauhan."""
    terbaik = None
    for juz, tanda, teks, ruas in rangkaian:
        for letak in susunan_bagian(teks, bagian):
            h1, h2 = _halaman_di(ruas, letak[0][0], letak[-1][1])
            lebar = (h2 or 0) - (h1 or 0)
            if lebar <= RENTANG_MAKS and (terbaik is None or lebar < terbaik[0]):
                terbaik = lebar, shamela.nama_juz(juz), (h1, h2), tanda
            if lebar == 0 and terbaik is not None:
                return terbaik[1:]
    return terbaik[1:] if terbaik else None


def susunan_bagian(pd, q, lolos=None):
    """Tiap susunan letak [(awal, akhir)] bagian-bagian q di pd: bagian berikutnya yang terdekat dan lolos `lolos`,
    kalau diberikan (halaman/batas kata); calon yang ditolak tidak menutupi kemunculan sah sesudahnya."""
    def berikut(i, awal):
        j = pd.find(q[i], awal)
        while j >= 0 and lolos is not None and not lolos(i, j, j + len(q[i])):
            j = pd.find(q[i], j + 1)
        return j
    j = berikut(0, 0)
    while j >= 0:
        letak, k = [(j, j + len(q[0]))], j + len(q[0])
        for i, b in enumerate(q[1:], 1):
            n = berikut(i, k)
            if n < 0:
                return
            letak.append((n, n + len(b))); k = n + len(b)
        yield letak
        j = berikut(0, j + 1)
