# Pemeriksaan `cek`, `terima`, dan langkah 5

## Menangani `GAGAL` dan `perhatian` (langkah 4)

- **`teks TIDAK KETEMU di kitab`.** Cari lewat `shamela_verify_quote` (tanpa `book_id`, `limit: 20`), lalu ulangi di `qurangallery` sebelum menyerah. `partial` berarti tidak ketemu (jangan ubah kutipan mengikuti halaman itu), `differs` berarti beda kecil (salin dari kitabnya), `foot` berarti حاشية المحقق, dan `page_id` bukan halaman cetak. Kitab yang ditemukan tetap di-`ambil` dan lolos `cek`.
- **`terima` di `riset.txt`.** Hanya jika perhatian benar-benar tak bisa dibereskan atau salah tangkap (mis. sub-bagian tunggal sesuai خطة dosen, الاختصار yang memakai kata pengarang). Alasan harus konkret dan bisa diverifikasi (apa yang dibaca dan hasilnya, bukan «sudah dicek»). Jangan mengakali perhatian dengan mengganti 1–2 kata; sebut semua `terima` di laporan akhir.

## Pemeriksa independen (langkah 5)

Jalankan lewat subagent baru yang tidak ikut menulis (satu putaran penuh; putaran ulang hanya untuk bagian yang diubah). Tanpa dukungan subagent, minta pemakai menempelkan permintaan pemeriksaan di sesi baru.

### Pintu data deterministik

1. Baca `naskah.txt` dan `riset.txt` (rencana vs isi, keseimbangan `#F`, mu'tamad vs kontemporer, alur المقدمة sampai الترجيح dan الخاتمة, daftar `{H:}` dan `terima`).
2. Jalankan `python mesin/bahts.py bukti <folder> [awal-akhir]`. Jangan memanggil `halaman` satu per satu untuk semua catatan kaki atau mengimpor `mesin/olah.py`; buka `halaman <id> <juz> <hal>` hanya untuk konteks bab lebih luas.
3. Jalankan `python mesin/bahts.py pratinjau <folder> [halaman]` untuk Fokus B jika PDF sudah dirakit.

### Bukti temuan dan verifikasi asimetris

- Tiap temuan wajib memuat perintah/alat, potongan keluaran bukti salah, dan aturan yang dilanggar. Penulis menjalankan ulang perintah itu sebelum memperbaiki; temuan yang tidak terbukti dibuang dan disebut di laporan akhir.
- Nol temuan berarti belum terlihat cacat pada titik yang diperiksa, bukan jaminan bebas salah.

### Fokus A (isi, sumber, dan argumen)

Bersikap skeptis anti-inflasi; nilai semua butir terhadap permintaan awal pemakai dan sumber asli.

1. **Permintaan dan خطة.** `@judul` persis sama dengan judul dosen/خطة/pemakai tanpa sub-judul tambahan; semua bab, مبحث, dan مطلب yang dijanjikan hadir di isi tanpa melebar di luar `@judul`.
2. **Pembicara dan konteks bab (`dok/riset-alat.md`).** Bukan matan yang dinisbatkan ke pensyarah, bukan ucapan nukilan yang dinisbatkan ke penukil, bukan hujah lawan yang dikutip untuk dibantah; syarat dan pengecualian (`إلا`, `ما لم`, `ولو ذهبا معًا`) tidak dipotong atau dibalik.
3. **Standar sumber (`dok/penulisan-sumber.md`).** Mazhab dari kitab mu'tamad (`dok/mutamad.md`), ucapan ulama dari kitabnya sendiri, ijmak dari penukil tertua, dan tiap «مقتبس من»/«نقلا عن» memang karena asal tak didapat. Rujukan kedua dst. dari kitab sama harus ringkas tanpa mengulang data cetak.
4. **Nukilan makna («انظر:») dan «بتصرف».** Gagasan ada di halaman bukti, mencakup seluruh klaim kalimat, menjaga syarat/pengecualian, dan bukan salinan yang diganti beberapa kata; «بتصرف» tidak mengubah makna atau dipakai pada ayat/hadits; tubuh bahts bukan deretan kutipan.
5. **Paragraf tanpa catatan kaki.** Nilai satu per satu semua baris «tanpa catatan kaki» dari `bukti` dan laporkan hasilnya walau nol. Penisbatan, ijmak, dalil, ta'lil, atau fakta kitab tanpa catatan kaki adalah temuan; hanya analisis sendiri atau المعلومات البدهية yang boleh tanpa sumber.
6. **`riset.txt` (`terima`, `bentrok`, `cari`).** Buka halaman di tiap alasan `terima` (alasan palsu atau perhatian yang bisa dibereskan = temuan). Pastikan tiap `bentrok` memaparkan kedua sisi dan tarjihnya (sumber bentrok tanpa baris `bentrok` = temuan), serta istilah `cari` adalah kata kunci مبحث, bukan kata umum.
7. **Mizan *Adab al-Bahts* dan disiplin ilmu.** Nilai fikih/ushul dengan nash, mazhab, dan takhrij; kajian administrasi/empiris dengan data, rumus, dan riset primer. Cek enam cacat:
   - **القوس المفتوح** (janji/pertanyaan المقدمة tak terjawab di الخاتمة).
   - **تناقض الترجيح مع الخاتمة** (simpulan bertentangan dengan tarjih isi).
   - **المصادرة على المطلوب** (dalil melingkar).
   - **القياس مع الفارق** atau **الاحتجاج بمحل النزاع**.
   - **تحريف قول المخالف** (strawmanning, membalik pengecualian, menukar dalil).
   - **الدراسات السابقة** berupa daftar ringkasan tanpa sintesis/perbandingan, atau «الإضافة العلمية» bertentangan dengan studi yang dikutip.
8. **Mutu susunan (أبو سليمان، ص194–195).** Urutan gagasan, kaitan sub-judul, keseimbangan panjang, adil pada lawan, pemisahan analisis («ويتبين…»), penutupan khilaf dengan الترجيح, 1–2 kutipan terkuat per klaim (sisanya «وانظر أيضًا»), tanpa حشو/pengulangan, dan tiap `#J`/`#G` dirujuk sesuai narasi.

### Fokus B (tata letak visual)

Jika PDF sudah dirakit, jalankan `pratinjau <folder>` (`pratinjau <folder> <hal>` untuk halaman bermasalah) lalu inspeksi PNG: sampul, margin, tabel `#J`, gambar `#G` (tanpa judul ganda atau teks bertumpuk), dan tanpa halaman hampir kosong. Perbaikan visual tidak boleh merusak isi atau menambah perhatian `cek`.
