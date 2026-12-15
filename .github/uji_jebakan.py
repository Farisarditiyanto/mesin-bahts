# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tes contoh/jebakan lewat pintu pemakai (`bahts.py cek`): tiap baris di bawah judul #S harus menghasilkan
persis yang disebut judulnya. «#S GAGAL …» = satu galat, «#S perhatian …» = satu perhatian, «#S lolos …» = tidak
ada keduanya. Baris lain (kepala, judul) tidak boleh menghasilkan apa pun. Mencocokkan per baris, bukan jumlah:
satu jebakan yang berhenti ditolak dan satu baris benar yang jadi GAGAL palsu tidak bisa saling menutupi.
Perhatian gabungan «baris 77, 81-83: …» dihitung satu di tiap baris yang disebutnya; perhatian yang sama persis
tidak boleh dicetak dua kali."""
import collections, re, subprocess, sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR / "mesin"))
import laporan  # bentuk awal «baris …: » ditulis di satu tempat: laporan.pisah_baris
NASKAH = AKAR / "contoh" / "jebakan" / "naskah.txt"
HARUS = {"GAGAL": (1, 0), "perhatian": (0, 1), "lolos": (0, 0)}  # (galat, perhatian) tiap baris

def utama():
    keluar = subprocess.run([sys.executable, str(AKAR / "mesin" / "bahts.py"), "cek", "contoh/jebakan"], cwd=AKAR,
                            capture_output=True, text=True, encoding="utf-8").stdout
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding="utf-8")  # konsol Windows (cp1252) tidak bisa mencetak ✗ dan huruf Arab
    print(keluar)
    if not re.search(r"^perhatian \(lolos", keluar, re.M):
        sys.exit("cek jebakan berhenti sebelum laporan selesai")
    ada = {"✗": collections.Counter(), "!": collections.Counter()}
    salah = []
    pesan_perhatian = collections.Counter()
    baris_tanda = re.findall(r"^  ([✗!]) (.*)$", keluar, re.M)
    # tiap perhatian dicetak dengan kodenya («  ! 3f9a2c baris …»): kode itu yang ditulis di «terima» riset.txt
    salah += [f"perhatian tanpa kode: {isi[:80]}" for t, isi in baris_tanda if t == "!" and not laporan.KODE.match(isi)]
    for tanda, isi in baris_tanda:
        if tanda == "!":
            isi = isi[7:]  # buang «<kode> »
        # perhatian gabungan («baris 77, 81-83: …», laporan.gabung_kembar dan riset per langkah) dihitung satu di tiap barisnya
        nn, pesan = laporan.pisah_baris(isi)
        if "GALAT MESIN" in isi:  # pengecualian di dalam mesin yang tertangkap sebagai galat: tetap merah walau jumlahnya pas
            salah.append(isi[:120])
        if not nn:
            salah.append(f"{tanda} tanpa nomor baris: {isi[:80]}")
        else:
            for n in nn:
                ada[tanda][n] += 1
            if tanda == "!":
                pesan_perhatian[pesan] += 1
    # perhatian yang sama persis di beberapa baris dicetak sekali, menyebut semua barisnya
    salah += [f"perhatian kembar ({k} baris sama): {p[:80]}" for p, k in pesan_perhatian.items() if k > 1]
    bagian, diuji = None, 0
    for n, baris in enumerate(NASKAH.read_text(encoding="utf-8-sig").splitlines(), 1):
        if baris.startswith("#S"):
            bagian = baris.split()[1]
            if bagian not in HARUS:
                salah.append(f"baris {n}: judul #S harus diawali {', '.join(HARUS)}")
            harus = (0, 0)
        else:
            harus = HARUS.get(bagian, (0, 0)) if bagian and baris.strip() else (0, 0)
            diuji += bool(bagian and baris.strip())
        dapat = (ada["✗"][n], ada["!"][n])
        if dapat != harus:
            salah.append(f"baris {n}: galat/perhatian {dapat}, harusnya {harus} :: {baris[:60]}")
    if salah:
        sys.exit("cek jebakan SALAH:\n" + "\n".join(salah))
    print(f"cek jebakan: {diuji} baris sesuai judul #S-nya")


def test_uji_jebakan():
    utama()


if __name__ == "__main__":
    utama()
