# Mesin Bahts

Satu bahts memakai satu folder; penulis hanya menyunting `naskah.txt` dan `riset.txt`.
Daftar perintah ada di `python mesin/bahts.py`, dan daftar tanda serta profil `@format` ada di `python mesin/bahts.py tanda`.

## Peta dokumen lanjutan

- `dok/pemakai-baru.md` untuk pemasangan awal dan connector MCP per agent.
- `dok/pengaturan-bahts.md` untuk pembaruan mesin, sampul, `@judul`, draf Word, `#G`, panjang halaman, dan pasca-rakit.
- `dok/riset-alat.md` untuk urutan alat, cadangan connector, PDF luar, konteks bab, dan jebakan connector.
- `dok/penulisan-sumber.md` untuk standar sumber, urutan tulis, khilaf, cara menukil, dan الدراسات السابقة.
- `dok/pemeriksaan.md` untuk `TIDAK KETEMU`, `terima`, dan pemeriksa langkah 5.

## Aturan wajib

- Pada sesi baru atau status tidak jelas, jalankan `python mesin/bahts.py cek <folder>` lalu periksa PDF dan laporan di folder bahts dulu.
- Jangan menjalankan `git pull` di tengah pengerjaan bahts.
- Jangan mengubah berkas di `mesin/` saat mengerjakan bahts pemakai; profil atau tata letak di luar opsi `tanda` adalah perubahan mesin.
- `rakit` memakai Microsoft Word Windows satu per satu (antrean otomatis hingga 30 menit). Jangan mematikan Word, PowerShell, atau Python `rakit`, dan jangan menghapus `.rakit-*`; laporkan ke pemakai jika `rakit` menyisakan folder `.rakit-*`.
- Dilarang mengarang nomor halaman, lafaz, penisbatan pendapat, atau derajat hadits. Perubahan isi hanya lewat `naskah.txt`, bukan `.docx`.
- Sebelum melapor selesai, `cek <folder>` wajib keluar 0 (`GAGAL: 0`, `perhatian: 0`), `rakit <folder>` keluar 0 tanpa `BELUM SELESAI`, dan cantumkan letak lengkap PDF-nya.

## Alur kerja

1. Jalankan `baru`, lalu susun خطة sesuai permintaan dosen.
2. Kumpulkan bahan mengikuti `dok/riset-alat.md`. Kutip hanya teks yang terbaca di sumber lokal hasil `ambil` atau PDF unduhan, bukan ingatan pelatihan.
3. Sunting `naskah.txt` mengikuti `dok/penulisan-sumber.md` memakai alat sunting bawaan, bukan skrip Python ad-hoc.
4. Jalankan `cek` sampai `GAGAL: 0` dan `perhatian: 0`, lalu jalankan `rakit`.
5. Tugaskan subagent baru yang tidak ikut menulis untuk membaca `dok/pemeriksaan.md` dan `dok/penulisan-sumber.md`, menjalankan Fokus A dan Fokus B, memperbaiki temuan, lalu menjalankan `cek` dan `rakit` ulang.

## Mengubah mesin

- Kerjakan di cabang `agent/<topik>` dari `main`, gabung lewat PR squash, dan jalankan `python .github/uji_semua.py` sebelum push.
- Tambah baris `#S GAGAL` atau `#S lolos` di `contoh/jebakan/naskah.txt` untuk tiap celah `cek`.
- Catat perubahan yang dirasakan pemakai di `CHANGELOG.md` «Belum dirilis» dan `README.md`.
