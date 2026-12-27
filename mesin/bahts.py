# SPDX-License-Identifier: AGPL-3.0-or-later
"""Satu pintu mesin bahts: python mesin/bahts.py <perintah>. Tabel perintahnya (DAFTAR) = teks bantuan dan yang dijalankan."""
from __future__ import annotations

import os, re, sys
# PYTHONDONTWRITEBYTECODE (dipasang banyak agen CLI) = modul mesin yang berubah sesudah `git pull` dikompilasi ulang tiap
# perintah, selamanya (±100 ms tiap `cek`). mesin/__pycache__ tidak dilacak git.
sys.dont_write_bytecode = False
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dasar import HALAMAN_MAKS, SUBJUDUL, GalatShamela, perintah, profil_format, teks_tanda, versi_beda
from huruf import FONT
from produk import PERANGKAT_WINDOWS


def _mod(nama: str) -> Any:
    return __import__(nama)


def _http_error() -> type[Any]:
    import urllib.error
    return urllib.error.HTTPError


def _gagal_jaringan() -> tuple[type[BaseException], ...]:
    import jaringan
    return jaringan.GAGAL_JARINGAN

MESIN = Path(__file__).resolve().parent
AKAR = MESIN.parent
FONT_SUMBER = ("https://static-cdn.tarteel.ai/qul/fonts/" + FONT,  # dicoba berurutan
               "https://github.com/Farisarditiyanto/mesin-bahts/releases/download/v0.0.1/" + FONT)
FONT_SHA256 = "aa68bffce289b4c0ebac68e90502eb69e42356abcd1603cb2b8e99c2c723f145"
BUTUH_WORD = "`rakit` butuh Windows + Microsoft Word."
SAMPUL_SAYA = AKAR / "sampul_saya.txt"  # data sampul pemakai (@kunci: nilai); mengisi @kunci yang kosong di naskah baru
DATA_DIRI = ("nama", "nim", "jenis", "fasl", "thalibah", "sampul")  # milik satu orang (sampul = kampusnya): tidak disalin dari SAMPUL_SAYA ke bahts/<orang>/…
NAMA_FOLDER = r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+){0,2}"  # nama folder bahts yang diterima `baru`: «ikhlas» atau «bahts/<orang>/<topik>»
BUKAN_BAHTS = {"mesin", "kitab"}
PUSTAKA = (("zstandard",) if sys.version_info < (3, 14) else ()) + ("pymupdf", "rapidfuzz")  # nama modul; pemasangannya di requirements.txt


def siapkan() -> None:
    """Lengkapi yang tidak ikut repo: katalog kitab dan font mushaf. Aman diulang."""
    import hashlib
    import huruf, jaringan, shamela
    shamela.siapkan()
    f = MESIN / FONT
    if not f.exists():
        for url in FONT_SUMBER:
            try:
                with jaringan.buka(url, waktu=120) as r:
                    isi = r.read()
            except jaringan.GAGAL_JARINGAN as e:
                print(f"font mushaf: gagal dari {url} ({e!r})")
                continue
            if hashlib.sha256(isi).hexdigest() == FONT_SHA256:
                f.write_bytes(isi)
                break
            print(f"font mushaf: berkas dari {url} berbeda dari yang dikenal mesin, dilewati")
        else:
            sys.exit(f"Font mushaf gagal diunduh dari semua sumber.\n"
                     f"Jalan terakhir: cari sendiri {FONT} (penerbitnya: https://fonts.qurancomplex.gov.sa), taruh di {MESIN}, lalu ulangi `siapkan`.")
    if hashlib.sha256(f.read_bytes()).hexdigest() != FONT_SHA256:
        sys.exit(f"mesin/{FONT} berbeda dari font yang dikenal mesin (sha256 {FONT_SHA256}): pindahkan berkas itu, lalu ulangi `siapkan`.")
    print("font mushaf: ada di mesin/")
    if os.name != "nt":
        print(f"font mushaf: TIDAK dipasang (bukan Windows). `cek` tetap jalan; {BUTUH_WORD}")
    elif huruf.font_terpasang():
        print("font mushaf: sudah terpasang")
    else:
        huruf.pasang_font(f)
        print("font mushaf: dipasang")
    print("Siap. Bahts baru: " + perintah('baru <folder> "<judul>"'))


def periksa() -> None:
    """Apa yang sudah siap di komputer ini, dan perintah untuk tiap yang belum. Tidak mengubah apa pun."""
    import importlib.util, sysconfig
    import huruf, shamela
    siap_cek, siap_rakit = True, True

    def baris(ok: bool, apa: str, kalau_belum: str, untuk_cek: bool = True, untuk_rakit: bool = True) -> None:
        nonlocal siap_cek, siap_rakit
        print(("SIAP   " if ok else "BELUM  ") + apa + ("" if ok else f"\n       -> {kalau_belum}"))
        siap_rakit &= ok or not untuk_rakit
        siap_cek &= ok or not untuk_cek

    baris(sys.version_info >= (3, 12), f"Python {sys.version_info.major}.{sys.version_info.minor} (butuh 3.12 ke atas)",
          "pasang Python 3.12 (Windows: winget install Python.Python.3.12), lalu ulangi dengan Python itu")
    pip = f'-m pip install -r "{AKAR / "requirements.txt"}"'
    if sys.prefix == sys.base_prefix and (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").exists():
        # Python bawaan distro (Ubuntu 23.04+, Debian 12, Homebrew) menolak pip (PEP 668): pustaka dipasang di venv dalam repo (diabaikan git)
        venv = AKAR / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        pip = (f'"{sys.executable}" -m venv "{AKAR / ".venv"}" && "{venv}" {pip}\n'
               f'          lalu jalankan semua perintah mesin dengan "{venv}" (Python ini menolak pip ke sistem).\n'
               '          venv gagal karena ensurepip/pip tidak ada → Debian/Ubuntu: sudo apt install python3-venv, lalu ulangi')
    else:
        pip = f'"{sys.executable}" {pip}'
    baris(all(importlib.util.find_spec(m) for m in PUSTAKA), f"pustaka Python ({', '.join(PUSTAKA)})", pip)
    beda = versi_beda()
    baris(not beda, "versi pustaka Python sesuai patokan requirements.txt" + "".join(
          f"\n       {n}: terpasang {ada}, butuh {patok}" for n, (patok, ada) in beda.items()), pip,
          untuk_cek=False, untuk_rakit=False)
    baris((shamela.ROOT / shamela.KATALOG).exists(), "katalog kitab", perintah("siapkan"))
    baris(os.name == "nt", "Windows", "`rakit` hanya jalan di Windows; di sini mesin berhenti di `cek`", untuk_cek=False)
    if os.name == "nt":
        import winreg
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application\CLSID"))
            word = True
        except OSError:
            word = False
        baris(word, "Microsoft Word versi desktop", "pasang Microsoft Word (pemakai sendiri; butuh lisensinya). "
              "Tanpa Word naskah tetap bisa ditulis dan dicek, tetapi .docx dan .pdf tidak terbentuk", untuk_cek=False)
        baris(huruf.font_terpasang(), "font mushaf", perintah("siapkan"), untuk_cek=False)
        # huruf tiap profil format.json (matan dan judul); yang wajib hanya huruf profil bahts baru (@format di kerangka naskah)
        format_ = profil_format()
        m = re.search(r"^@format:[ \t]*(\S+)", (MESIN / "naskah_baru.txt").read_text(encoding="utf8"), re.M)
        wajib = format_[m.group(1) if m else "imam_ayat16"]["huruf"]
        semua_huruf = dict.fromkeys(h for p in format_.values() for h in (p["huruf"], p.get("huruf_judul")) if h)
        for h in semua_huruf:
            profil = [k for k, p in format_.items() if h in (p["huruf"], p.get("huruf_judul"))]
            baris(huruf.huruf_ada(h), f"huruf {h}" + ("" if h == wajib else f" (hanya untuk @format {', '.join(profil)})"),
                  huruf.HURUF_SARAN, untuk_cek=False, untuk_rakit=h == wajib)
    print(f"\nMenulis dan `cek`: {'SIAP' if siap_cek else 'BELUM'}.  `rakit` (Word + PDF): {'SIAP' if siap_rakit else 'BELUM'}.")
    print("WSL tidak diperlukan. Connector shamela: wajib; connector lain ikut dipasang lewat agent (dok/pemakai-baru.md langkah 4-5).")
    sys.exit(0 if siap_cek else 1)


def semua_bahts() -> list[str]:
    """Jalur relatif tiap bahts, juga yang berada di bawah bahts/<orang>/."""
    ada = (n.parent.relative_to(AKAR) for pola in ("*/naskah.txt", "*/*/naskah.txt", "*/*/*/naskah.txt") for n in AKAR.glob(pola))
    return sorted(p.as_posix() for p in ada if p.parts[0] not in BUKAN_BAHTS)


def folder_bahts(nama: str) -> Path:
    def folder(f: Path) -> Path:  # yang disebut berkas naskahnya, bukan foldernya
        return f.parent if f.name.lower() == "naskah.txt" else f
    f = folder((AKAR / nama).resolve())  # jalur lengkap («C:\\…\\mesin-bahts\\ikhlas») juga diterima
    # jalur relatif dibaca dulu dari folder tempat perintah dijalankan (mis. `cek .` di dalam folder bahts), lalu dari folder mesin
    sini = folder((Path.cwd() / nama).resolve())
    if (sini / "naskah.txt").exists() and sini != f:
        if sini.is_relative_to(AKAR):
            return sini
        if not (f.is_relative_to(AKAR) and (f / "naskah.txt").exists()):
            f = sini
    if not f.is_relative_to(AKAR):
        sys.exit(f"Bahts «{nama}» ({f}) di luar folder mesin ({AKAR}): tiap bahts tinggal di dalam folder itu.")
    if (f / "naskah.txt").exists():
        return f
    import difflib
    ada = semua_bahts()
    dekat = difflib.get_close_matches(f.name, {Path(a).name for a in ada}, n=3, cutoff=0.6)
    mirip = [a for d in dekat for a in ada if Path(a).name == d]
    pesan = [f"Tidak ada bahts «{f.name}» (folder berisi naskah.txt) di {AKAR}."]
    if mirip:
        pesan.append(f"Maksudnya «{'» atau «'.join(mirip[:3])}»?")
    tampil = ", ".join(ada[:15]) + (f", … (dan {len(ada) - 15} lainnya)" if len(ada) > 15 else "") if ada else "belum ada"
    pesan.append("Bahts yang ada: " + tampil)
    usul = re.sub(r"[^A-Za-z0-9_-]", "", f.name) or "<nama-latin>"
    if not (AKAR / usul).exists():  # folder yang sudah ada (mis. tanpa naskah.txt) tidak bisa dibuat `baru`
        tempat = f"bahts/<orang>/{usul}" if (AKAR / "bahts").is_dir() else usul
        pesan.append("Kalau memang bahts baru: " + perintah(f'baru {tempat} "<judul>"'))
    sys.exit("\n".join(pesan))


def baru(nama: str, judul: str) -> None:
    nama = nama.removeprefix("./").removeprefix(".\\").replace("\\", "/")
    if any(PERANGKAT_WINDOWS.fullmatch(x) for x in Path(nama).parts if x):
        sys.exit(f"Nama folder «{nama}»: nama perangkat Windows (CON, NUL, PRN, AUX, COM1-9, LPT1-9) tidak bisa dipakai.")
    if Path(nama).is_absolute() or ".." in nama.split("/"):  # jalur lengkap atau naik folder: yang di dalam repo dipakai
        jalur = (AKAR / nama).resolve()
        if not jalur.is_relative_to(AKAR.resolve()):
            sys.exit(f"Folder «{nama}» di luar folder mesin ({AKAR}): tiap bahts harus di dalam folder repo ini "
                     f"(mis. ikhlas, atau bahts/ahmad/ikhlas untuk bahts banyak orang).")
        nama = jalur.relative_to(AKAR.resolve()).as_posix()
    nama = nama.strip("/")
    if not re.fullmatch(NAMA_FOLDER, nama) or nama.split("/")[0] in BUKAN_BAHTS:
        sys.exit(f"Nama folder «{nama}»: pakai huruf Latin, angka, - atau _ saja, tanpa spasi (mis. ikhlas, atau bahts/ahmad/ikhlas untuk bahts banyak orang).")
    if not judul.strip():
        sys.exit('Judul bahts masih kosong: ' + perintah(f'baru {nama.strip(".")} "<judul>"'))
    f = AKAR / nama
    kembar = [d.name for d in f.parent.iterdir() if d.name.lower() == f.name.lower()] if f.parent.is_dir() else []
    if kembar:  # di Windows «Ikhlas» dan «ikhlas» satu folder
        sys.exit(f"Folder {kembar[0]} sudah ada.")
    isi = (MESIN / "naskah_baru.txt").read_text(encoding="utf8").replace("{judul}", judul).replace("{folder}", f.name)
    data, asal = [], None
    if SAMPUL_SAYA.exists():
        try:
            data = re.findall(r"^@(\w+):[ \t]*(\S.*)$", SAMPUL_SAYA.read_text(encoding="utf-8-sig"), re.M)
        except UnicodeDecodeError:
            sys.exit(f"{SAMPUL_SAYA.name} harus disimpan sebagai UTF-8. Simpan ulang, lalu ulangi.")
    bagian = nama.split("/")
    orang_lain = len(bagian) == 3 and bagian[0].lower() == "bahts"  # bahts/<orang>/<topik>: data diri pemilik repo bukan miliknya
    if orang_lain:
        data = [(k, v) for k, v in data if k not in DATA_DIRI]
        lama = sorted(f.parent.glob("*/naskah.txt"), key=lambda x: x.stat().st_mtime)
        if lama:
            asal = lama[-1]
            data += [(k, v) for k, v in re.findall(r"^@(\w+):[ \t]*(\S.*)$", asal.read_text(encoding="utf-8-sig"), re.M)
                     if k in DATA_DIRI]
    if data:
        for k, v in data:
            if re.search(rf"^@{k}:", isi, re.M):
                isi = re.sub(rf"^@{k}:[ \t]*$", lambda m: f"@{k}: {v.strip()}", isi, flags=re.M)
            else:  # kunci yang tidak ada di kerangka (mis. @thalibah) ikut ditulis
                isi = isi.replace("@berkas:", f"@{k}: {v.strip()}\n@berkas:", 1)
    riset = (MESIN / "riset_baru.txt").read_text(encoding="utf8")  # jejak langkah connector (cek_seluruh.periksa_riset)
    f.mkdir(parents=True)
    (f / "riset.txt").write_text(riset, encoding="utf8")
    (f / "naskah.txt").write_text(isi, encoding="utf8")
    print(f"Siap: {f / 'naskah.txt'} (dan riset.txt untuk jejak langkah riset)")
    if orang_lain:
        print(f"Data diri ({', '.join('@' + k for k in DATA_DIRI)}) " + (
            f"disalin dari bahts «{bagian[1]}» sebelumnya: {asal.relative_to(AKAR).as_posix()}; pastikan masih benar."
            if asal else f"tidak diambil dari {SAMPUL_SAYA.name} (itu data pemilik repo): isi data «{bagian[1]}» di naskahnya."))
    sub = SUBJUDUL.match(judul.strip())  # pemisah yang sama dengan olah.rencana_cetak
    if sub:
        print(f"Sub-judul sampul «{sub.group(2)}» akan tercetak di sampul. Tulis hanya kalau dosen, خطة, "
              f"atau pemakai memang menulisnya; kalau tidak, hapus « - …» dari @judul (tanpa sub-judul sampul tetap rapi). "
              f"Jenjang atau jenis tugas masuk @jenis, bukan sub-judul.")
    kosong = re.findall(r"^@(\w+):[ \t]*$", isi, re.M)
    if kosong:
        print("Data sampul yang masih kosong: " + ", ".join("@" + k for k in kosong)
              + (f"\nTanyakan ke «{bagian[1]}» (nama, nomor mahasiswa, jenis tugas, mahasiswa/mahasiswi, kampus, pembimbing), "
                 f"lalu isi di naskah itu, bukan di {SAMPUL_SAYA.name}." if orang_lain else
                 f"\nIsi di naskah itu. Yang sama untuk tiap bahts (nama, nim, jenis, fasl) boleh ditulis sekali di {SAMPUL_SAYA.name}.")
              + ("\nContoh @jenis (huruf Arab, tercetak di sampul): بحث صفي للمستوى الرابع" if "jenis" in kosong else ""))


def jalur_ketik(nama: str) -> str:
    """Bahts seperti diketik pemakai, untuk perintah yang disarankan."""
    return nama.rstrip("/\\") or nama  # «"folder\"»: garis miring menelan tanda petik penutupnya


def cek(nama: str) -> int:
    """Periksa naskah, tulis bahannya, cetak laporannya. Kembalikan jumlah galat."""
    import olah
    f = folder_bahts(nama)
    hasil = olah.periksa(f)
    olah.tulis_bahan(hasil.bahan, olah.alamat_bahan(f))
    olah.cetak(hasil)
    return len(hasil.ctx.galat)


def ambil(nomor: Sequence[str]) -> None:
    """Unduh tiap kitab; satu yang gagal tidak membatalkan yang lain. Keluar dengan kode 1 kalau ada yang belum terunduh.
    Nama folder bahts = semua kitab yang dirujuk bukti naskahnya (yang sudah ada dilewati)."""
    sid, bukan_folder = [], []
    for x in nomor:
        if not x.isdecimal():
            try:
                f = folder_bahts(x)
            except SystemExit as e:
                if re.search(r"[/\\]", x):  # jalur folder yang salah: pesan folder, bukan «bukan nomor kitab»
                    print(f"{x}: {e.code}"); bukan_folder.append(x); continue
                sid.append(x); continue  # shamela.ambil yang menjelaskan kenapa bukan nomor kitab
            import olah
            dirujuk = olah.kitab_dirujuk(f)
            print(f"{f.name}: {len(dirujuk)} kitab dirujuk naskahnya")
            sid += dirujuk; continue
        sid.append(x)
    gagal = bukan_folder + (_mod("shamela").ambil(*dict.fromkeys(sid)) if sid else [])
    if gagal:
        sys.exit(f"Belum terunduh: {', '.join(gagal)} (lihat pesan di atas).")


@dataclass(frozen=True)
class Bendera:
    """Satu bendera perintah. Yang bernilai (`kurang` terisi) memakai argumen sesudahnya sebagai nilainya."""
    nama: str
    kurang: str = ""  # pesan kalau nilainya tidak ada; kosong = bendera tanpa nilai
    bukan_nilai: Callable[[str], bool] = lambda x: False  # argumen sesudahnya yang tidak diterima sebagai nilai
    ganda: str = ""  # pesan kalau disebut dua kali; kosong = sebutan kedua dibaca sebagai argumen biasa


FASL = Bendera("--fasl", "--fasl perlu nomor #F, mis. --fasl 2", lambda x: x.startswith("--"),
               "--fasl disebut lebih dari sekali; rentang ditulis --fasl 1-2")


def urai(a: Sequence[str], sah: Sequence[Any]) -> Iterator[tuple[str | None, Any]]:
    """Pengurai bendera semua perintah: tiap argumen jadi (nama bendera tanpa «--», nilai) atau (None, argumen), menurut
    urutan ketikannya. Bendera boleh di mana saja; yang salah pakai = ValueError saat sampai di situ."""
    peta = {b.nama: b for b in sah}
    a_list, tersebut = list(a), set()
    while a_list:
        x = a_list.pop(0)
        b = peta.get(x)
        if b is None or (x in tersebut and not b.ganda):
            yield None, x
        elif not b.kurang:
            if x in tersebut:
                raise ValueError(b.ganda)
            tersebut.add(x)
            yield x[2:], True
        else:
            if not a_list or b.bukan_nilai(a_list[0]):
                raise ValueError(b.kurang)
            if x in tersebut:
                raise ValueError(b.ganda)
            tersebut.add(x)
            yield x[2:], a_list.pop(0)


def pisah(a: Sequence[str], sah: Sequence[Any]) -> tuple[list[str], dict[str, Any]]:
    """`urai` sampai habis: (argumen biasa, {bendera: nilai})."""
    urut = list(urai(a, sah))
    return [x for n, x in urut if n is None], {n: x for n, x in urut if n}


def halaman(sid: str, juz: str, hal: str) -> bool:
    """`halaman` satu halaman atau rentang «10-14» (angka Arab boleh): agent tidak perlu memanggilnya berkali-kali."""
    import shamela
    m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", str(hal))
    if not m:
        return shamela.halaman(sid, juz, hal)
    a, z = int(m[1]), int(m[2])
    if not a <= z < a + HALAMAN_MAKS:
        sys.exit(f"Rentang halaman {hal}: tulis awal-akhir dengan awal ≤ akhir, paling banyak {HALAMAN_MAKS} halaman.")
    shamela.wajib_ada(sid)
    ada = False
    for h in range(a, z + 1):
        print(f"===== [{sid}] {juz}/{h} =====")
        ada |= shamela.halaman(sid, juz, h)  # jangan berhenti di halaman bolong: kitab bisa melompati nomor di tengah
    return ada


def ketemu(n):
    """Pencarian yang kosong keluar dengan kode 1, supaya skrip/agent tahu tanpa membaca pesannya."""
    if not n:
        sys.exit(1)


def perintah_bukti(a: Sequence[str]) -> None:
    """`bukti <folder> [baris|awal-akhir]`: penunjuk untuk pemeriksa (lihat penunjuk.bukti); 0 yang dicetak = kode keluar 1."""
    import penunjuk
    dari = sampai = None
    if len(a) == 2:
        m = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", a[1].strip())
        if not m or int(m[2] or m[1]) < int(m[1]):
            raise ValueError(f"baris ditulis angka (mis. 15) atau rentang awal-akhir (mis. 10-40), bukan «{a[1]}»")
        dari, sampai = int(m[1]), int(m[2] or m[1])
    ketemu(penunjuk.bukti(folder_bahts(a[0]), dari, sampai))


def _rakit(nama: str, fasl: str | None = None) -> None:
    if os.name != "nt":
        galat = cek(nama)
        sys.exit(f"Belum dirakit: {galat} galat harus beres dulu." if galat else
                 f"{BUTUH_WORD} Naskahnya sudah lolos `cek`.")
    _mod("rakit").rakit(folder_bahts(nama), jalur_ketik(nama), fasl)


def perintah_pratinjau(a: Sequence[str]) -> None:
    """`pratinjau <folder> [halaman]`: halaman PDF hasil `rakit` jadi gambar PNG grid 2×2 di TEMP, untuk pemeriksa."""
    import pratinjau
    pratinjau.render(folder_bahts(a[0]), jalur_ketik(a[0]), *a[1:])


KOLOM = 29  # lebar kolom bentuk di teks bantuan


@dataclass(frozen=True)
class Perintah:
    """Satu baris tabel perintah: yang dicetak bantuan dan yang dijalankan pintu CLI."""
    bentuk: str  # seperti diketik: nama perintah, lalu argumennya
    uraian: str  # antarbaris "\n"; diawali "\n" = uraian mulai di baris sesudah bentuk
    jalankan: Callable | None = None  # None = bentuk lain perintah yang sudah punya baris: hanya bantuan
    paling_sedikit: int = 0  # jumlah argumen
    paling_banyak: int | None = 0  # None = penangannya sendiri yang memisah bendera (`pisah`) dan memeriksa sisanya
    bendera: tuple = ()

    @property
    def nama(self) -> str:
        return self.bentuk.split()[0]

    def bantuan(self) -> str:
        awal, *lanjut = self.uraian.split("\n")
        kepala = self.bentuk if not awal else self.bentuk.ljust(KOLOM) if len(self.bentuk) < KOLOM else self.bentuk + "   "
        return "\n".join(["  " + kepala + awal] + [" " * (KOLOM + 2) + x for x in lanjut])


DAFTAR = (  # urutan dan judul kelompok = teks bantuan
    "Sekali sesudah mengunduh repo:",
    Perintah("periksa", "apa yang sudah siap di komputer ini, dan perintah untuk tiap yang belum",
             lambda a: periksa(), 0, 0),
    Perintah("siapkan", "unduh katalog kitab + font mushaf, lalu pasang font itu (Windows)",
             lambda a: siapkan(), 0, 0),
    "Bahts (tiap bahts = satu folder berisi naskah.txt):",
    Perintah('baru <folder> "<judul>"', "buat folder bahts baru + kerangka naskah.txt; <folder> boleh bahts/<orang>/<topik>",
             lambda a: baru(a[0], a[1]), 2, 2),
    Perintah("cek <folder>", "periksa naskah: tanda, ayat, dan semua bukti <<...>> ke kitab lokal",
             lambda a: sys.exit(1 if cek(a[0]) else 0), 1, 1),
    Perintah("bukti <folder> [baris|awal-akhir]", "untuk pemeriksa: tiap catatan kaki berbukti <<sid|juz|hal>> atau\n"
             "<<luar|berkas.pdf|hal>> (kalimat yang dibuktikan, isi catatan kaki, nama kitab/PDF, bab,\n"
             "dan teks halaman itu di sekitar kutipan) dan teks tiap ayat {Q:} persis seperti tercetak,\n"
             "juga tiap paragraf isi tanpa catatan kaki (untuk dinilai: penisbatan tanpa sumber); tiap\n"
             "baris keluaran diawali «baris n». Penunjuk saja, putusan tetap `cek`",
             perintah_bukti, 1, 2),
    Perintah("pustaka <folder>", "susun draf baris #R (المصادر والمراجع) siap tempel langsung dari `kartu` kitab berbukti\n"
             "di catatan kaki (sesuai @pustaka_gaya, tanpa gelar, urut abjad, tanpa internet), sekaligus\n"
             "menunjukkan data cetak yang cocok dan judul yang edisinya perlu dicek",
             lambda a: _mod("pustaka").cetak(folder_bahts(a[0])), 1, 1),
    Perintah("rakit <folder> [--fasl n]", "cek, lalu rakit .docx + .pdf (Word) ke dalam folder itu; --fasl 2 (atau 1-2): hanya #F\n"
             "ke-2, untuk bahts yang dikumpulkan bertahap per فصل (lihat `tanda`); `cek` tetap\n"
             "memeriksa seluruh naskah",
             lambda a, **k: _rakit(a[0], k.get("fasl")), 1, 1, (FASL,)),
    Perintah("tanda", "daftar tanda yang dipakai di naskah.txt",
             lambda a: print(tanda()), 0, 0),
    Perintah("pratinjau <folder> [halaman]", "halaman PDF hasil `rakit` jadi gambar PNG grid 2×2 di TEMP (atau 1 halaman penuh,\n"
             "mis. «1» atau «1-4»), untuk pemeriksaan tata letak visual (sampul, tabel #J, gambar #G)",
             perintah_pratinjau, 1, 2),
    "Kitab (perpustakaan Shamela lokal, dipakai semua bahts):",
    Perintah("kitab", "daftar kitab yang sudah diunduh",
             lambda a: _mod("shamela").daftar(), 0, 0),
    Perintah("ambil <id|folder> [...]", "unduh kitab (sekali saja); nama folder bahts = semua kitab yang dirujuk naskahnya",
             ambil, 1, None),
    Perintah("kartu <id>", "data cetak kitab (untuk rujukan pertama & daftar pustaka) + bentuk bukti <<…>> kitab itu",
             lambda a: _mod("shamela").kartu(a[0]), 1, 1),
    Perintah("halaman <id> <juz> <hal>", 'isi satu halaman (juz "-" untuk kitab satu jilid); <hal> boleh rentang, mis. 10-14\n'
             "(paling banyak 20 halaman sekali panggil)",
             lambda a: ketemu(halaman(*a)), 3, 3),
)
PERINTAH = {p.nama: p for p in DAFTAR if isinstance(p, Perintah) and p.jalankan}


def bantuan() -> str:
    """Teks bantuan seluruhnya: tiap judul kelompok dan baris DAFTAR."""
    return "Satu pintu mesin bahts:  python mesin/bahts.py <perintah>\n" + "".join(
        f"\n{x}\n" if isinstance(x, str) else x.bantuan() + "\n" for x in DAFTAR)


def tanda() -> str:
    """Daftar tanda naskah: dibaca langsung dari dok/tanda.md + format.json tanpa memuat `olah` dan `rapidfuzz`."""
    return teks_tanda()


if __name__ == "__main__":
    import io
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    if isinstance(sys.stderr, io.TextIOWrapper):
        sys.stderr.reconfigure(encoding="utf-8")  # pesan galat memuat «» dan huruf Arab; konsol Windows tidak bisa mencetaknya
    cmd, *a = sys.argv[1:] or [""]
    if cmd in ("", "-h", "--help", "bantuan"):
        print(bantuan()); sys.exit(0)
    if cmd not in PERINTAH:
        import difflib
        mirip = difflib.get_close_matches(cmd, PERINTAH, n=1)
        sys.exit(f"Perintah «{cmd}» tidak dikenal." + (f" Maksudnya «{mirip[0]}»?" if mirip else "")
                 + "\nDaftar perintah: " + perintah(""))
    p = PERINTAH[cmd]
    bentuk = p.bantuan()
    k = {}
    try:
        if p.paling_banyak is not None:  # bendera boleh di mana saja; tidak dihitung sebagai argumen
            a, k = pisah(a, p.bendera)
        if len(a) < p.paling_sedikit:
            sys.exit(f"Perintah «{cmd}» kurang argumen. Bentuknya:\n{bentuk}")
        if p.paling_banyak is not None and (len(a) > p.paling_banyak or any(x.startswith("--") for x in a)):
            bendera = [x for x in a if x.startswith("--")]
            lebih = bendera or a[p.paling_banyak:]
            sys.exit(f"Argumen perintah «{cmd}» tidak dikenal atau berlebih: {lebih}"
                     + (f" (perintah «{cmd}» tidak punya bendera {', '.join(bendera)})" if bendera else "")
                     + f"\nBentuknya:\n{bentuk}")
        assert p.jalankan is not None
        p.jalankan(a, **k)
    except SystemExit:  # keluar biasa (mis. `cek` GAGAL): jangan sampai menilai `_gagal_jaringan()` (memuat http.client)
        raise
    except GalatShamela as e:
        sys.exit(str(e))
    except MemoryError:
        sys.exit(f"Perintah '{cmd}': memori komputer habis. Tutup aplikasi lain, lalu ulangi.")
    except BrokenPipeError:  # keluarannya dipotong pembaca (mis. `| head`): bukan masalah internet
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except TimeoutError:
        sys.exit(f"Perintah '{cmd}': layanannya terlalu lama menjawab. Ulangi sebentar lagi.")
    except (ValueError, FileNotFoundError, re.error) as e:
        sys.exit(f"Perintah '{cmd}' salah pakai: {e}\nBentuknya:\n{bentuk}")
    except _http_error() as e:
        if not 400 <= e.code < 500 or e.code == 429:
            sys.exit(f"Perintah '{cmd}': layanannya sedang menolak atau sibuk (HTTP {e.code}). Ulangi sebentar lagi.")
        sys.exit(f"Perintah '{cmd}': layanannya menolak permintaan ini (HTTP {e.code}). Periksa kata/angka yang diketik: {a}")
    except _gagal_jaringan() as e:
        sys.exit(f"Perintah '{cmd}' gagal mengunduh (cek internet, lalu ulangi): {e!r}")
