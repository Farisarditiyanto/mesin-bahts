# Bahts — mesin penulisan bahts (riset ilmiah berbahasa Arab)

Satu bahts = satu folder; yang ditulis hanya `naskah.txt` (plus `riset.txt`), sisanya dikerjakan mesin. Bahan bahts jangan masuk `mesin/`; `kitab/` dipakai semua bahts.
Daftar perintah: `python mesin/bahts.py`. Daftar tanda dan semua `@opsi`/`@format`: `python mesin/bahts.py tanda`.

## Peta aturan lanjutan (baca sesuai tahap)

- `dok/pemakai-baru.md` — pemasangan awal, connector `shamela` per agent, kunci OpenAlex.
- `dok/pengaturan-bahts.md` — pembaruan mesin, `sampul_saya.txt`, `@judul`, draf Word, grafik, `HALAMAN_ISI`, pasca-rakit.
- `dok/riset-alat.md` — urutan pilih alat, cadangan `shamela` → `qurangallery` → `turath`, `qaf`, Waqfeya, aturan «Konteks = bab», 4 langkah wajib `riset.txt`.
- `dok/penulisan-sumber.md` — standar sumber (أبو سليمان), takhrij, khilaf, 7 cara menukil, الدراسات السابقة.
- `dok/pemeriksaan.md` — penanganan `perhatian`/`terima`, prosedur pemeriksa langkah 5 (Fokus A Isi & Sumber + Fokus B Visual), batas `cek`.
- `dok/mutamad.md` — daftar kitab mu'tamad 4 mazhab (juga dibaca `cek_sumber.py`).

## Sebelum tiap bahts

Pemakai baru → baca `dok/pemakai-baru.md`. Sebelum bahts baru → baca `dok/pengaturan-bahts.md`. Inti wajib:
- Perbarui mesin (`git pull --ff-only` bila `git status --porcelain` kosong) hanya sebelum mulai bahts baru, jangan di tengah bahts.
- Tanyakan data sampul bila `sampul_saya.txt` belum ada, tanyakan pembimbing (`@musyrif`, `@jabatan`) tiap bahts, dan beri tahu bahwa sampul bawaan memakai kop جامعة الإمام dan قسم الشريعة.
- `@judul` harus sama persis dengan judul dari dosen, خطة, atau pemakai; jangan mengarang judul atau menambah sub-judul sampul (` - …`).
- Jumlah halaman yang diminta pemakai = halaman isi (`HALAMAN_ISI`, المقدمة sampai الخاتمة).
- Jangan mengubah berkas di `mesin/` saat mengerjakan bahts pemakai; profil atau tata letak di luar opsi `tanda` adalah perubahan mesin.
- `rakit` memakai Microsoft Word Windows satu-satu (antre otomatis sampai 30 menit). Jangan mematikan Word/PowerShell/Python rakit atau menghapus `.rakit-*`; bila `rakit` menyebut folder `.rakit-*` dibiarkan, lapor ke pemakai.
- Sebelum lapor selesai: `tahap <folder>` harus mencetak `NASKAH=LOLOS` dan `TERKINI`, lalu tulis letak lengkap PDF-nya.

## Alur kerja

Sesi baru atau status tidak jelas → jalankan `python mesin/bahts.py tahap <folder>` dulu dan ikuti `BERIKUTNYA`. Baris `PERLU PEMAKAI` → sampaikan ke pemakai.

1. `baru`, lalu susun خطة sesuai permintaan dosen. Tulis المقدمة dan الخاتمة terakhir sesudah isi. Pisahkan المقدمة (konteks & kesenjangan) dari الدراسات السابقة (sintesis tematik & celah). Catat sumber **P0** (kitab mu'tamad, nash pokok, standar resmi) dan **P1** (pendukung).
2. Kumpulkan bahan (baca `dok/riset-alat.md`). Kutip hanya dari teks yang benar-benar terbaca di sumber lokal (kitab lokal atau PDF unduhan), bukan ingatan pelatihan. Catat 4 langkah wajib di `riset.txt` (`takhrij8`, `tafsir`, `khilaf`, `cari`, atau `belum`).
3. Tulis `naskah.txt` (baca `dok/penulisan-sumber.md`) memakai alat sunting bawaan, bukan skrip Python ad-hoc. Tubuh bahts = parafrase kalimat sendiri (`انظر:` + bukti `<<…>>`); kutip utuh hanya kelima hal cara 1 dan lafaz kunci. Paragraf tanpa catatan kaki hanya untuk analisis penulis sendiri.
4. Jalankan `cek` sampai `GAGAL: 0`, tangani tiap `perhatian` (bereskan di naskah, atau `terima <kode> <alasan>` konkret ≥3 kata di `riset.txt` hanya bila tidak bisa dibereskan), lalu `rakit`.
5. Sebelum lapor selesai: minta subagent baru (yang tidak ikut menulis) membaca `dok/pemeriksaan.md` dan `dok/penulisan-sumber.md`, lalu menjalankan pemeriksaan penuh Fokus A (Isi & Sumber via `peta`/`bukti`/`halaman`) dan Fokus B (Visual via `pratinjau`), perbaiki temuan, lalu `cek` + `rakit` ulang.

## Standar sumber & larangan mutlak

- Pakai sumber asli tertua (kitab mu'tamad mazhab di `dok/mutamad.md`, penukil ijmak tertua, kitab ulama sendiri, kitab asal hadits + derajat muhaddits, tafsir, معاجم, keputusan lembaga asli). Perantara hanya bila asalnya tidak bisa didapat dan ditandai «مقتبس من …» / «نقلا عن …».
- Dilarang mengarang nomor halaman, lafaz, penisbatan pendapat, atau derajat hadits. Kitab Waqfeya disalin dari scan, bukan OCR. Perubahan isi selalu lewat `naskah.txt`, bukan `.docx`.

## Mengubah mesin (repo ini sendiri)

- Kerjakan di cabang `agent/<topik>` baru dari `main` lalu gabung lewat PR squash; sebelum push jalankan `python .github/uji_semua.py` (invarian arsitektur dijaga `.github/uji_arsitektur.py` dan `.github/uji_dok.py`). Putusan `cek` dan `rakit` wajib tetap bekerja tanpa internet.
- Celah `cek` → tambah baris `#S GAGAL`/`#S lolos` di `contoh/jebakan/naskah.txt`; ubah aturan pemeriksa langkah 5 → ukur sebelum/sesudah dengan `python .github/uji_pemeriksa.py jalan`. Perubahan yang dirasakan pemakai masuk `CHANGELOG.md` «Belum dirilis»; `README.md`, `README.id.md`, dan `README.ar.md` diubah bersamaan.
