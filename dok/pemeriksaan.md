# Pemeriksaan `cek`, `terima`, dan pemeriksa langkah 5

Lanjutan `AGENTS.md` bagian «Alur kerja» langkah 4–5. Baca penuh berkas ini dan `dok/penulisan-sumber.md` sebelum menangani `GAGAL`/`perhatian` atau menjalankan pemeriksaan langkah 5.

## Langkah 4 — menangani `GAGAL` dan `perhatian`

- **`teks TIDAK KETEMU di kitab`:** jalankan `cek <folder> --jejak` (cari di kitab lokal lain). Bila tetap nihil, cari lewat `shamela_verify_quote` (tanpa `book_id`, `limit: 20`), lalu ulangi di `qurangallery` `shamela_verify_quote` sebelum menyerah. Hati-hati hasilnya: `partial` berarti tidak ketemu (jangan ubah kutipan mengikuti halaman itu); `differs` berarti ada beda kecil (salin dari kitabnya); `foot` berarti حاشية المحقق; `page_id` bukan halaman cetak. Kitab yang ditemukan tetap di-`ambil` dan lolos `cek`.
- **`perhatian` dan `terima`:** bereskan di naskah sesuai pesan `cek`. Hanya terima lewat `terima <kode> <alasan>` di `riset.txt` bila benar-benar tak bisa dibereskan atau salah tangkap (mis. sub-bagian tunggal sesuai خطة dosen, الاختصار yang memang memakai kata pengarang). Alasannya konkret dan bisa diverifikasi (apa yang dibaca dan hasilnya, bukan «sudah dicek»); jangan mengakali perhatian dengan mengganti satu-dua kata. Sebut semua `terima` di laporan akhir.

## Langkah 5 — pemeriksa independen (dua fokus)

Jalankan lewat subagent baru yang tidak ikut menulis (satu putaran penuh per bahts; putaran ulang hanya untuk baris/bagian yang diubah). Bila agent tidak mendukung subagent, minta pemakai menempelkan permintaan pemeriksaan di sesi baru.

### Pintu data deterministik (jalankan dulu)
1. `python mesin/bahts.py peta <folder>` — cek pohon rencana vs isi, bagian ≥80 kata tanpa catatan kaki, ketimpangan panjang, inventaris sumber (`[معتمد]`/`[معاصر]`, mazhab disebut vs bukti kitab mazhabnya), busur argumen (`المقدمة` ↔ `الترجيح` ↔ `الخاتمة`), serta daftar `{H:}` dan `terima`.
2. `python mesin/bahts.py bukti <folder> [awal-akhir]` — baca teks kitab di sekitar tiap catatan kaki, `{Q:}`, bukti Waqfeya/PDF, dan tiap paragraf isi tanpa catatan kaki. Jangan memanggil `halaman` satu per satu untuk semua catatan kaki, dan jangan menulis skrip yang mengimpor `mesin/olah.py`. Buka `halaman <id> <juz> <hal>` untuk memeriksa konteks bab lebih luas, dan buka scan `halaman w… <berkas> <hal>` (PNG/PDF) untuk **setiap** bukti Waqfeya (termasuk yang bertanda «terbaca persis»).
3. `python mesin/bahts.py pratinjau <folder> [halaman]` — untuk Fokus B (Visual) bila PDF sudah dirakit.

### Bukti temuan dan verifikasi asimetris
- Setiap temuan wajib menyertakan perintah/alat yang dijalankan, potongan keluaran yang membuktikan kesalahan, dan aturan yang dilanggar. Penulis menjalankan ulang perintah itu sebelum memperbaiki; temuan yang keluarannya tidak membuktikan salah dibuang dan disebut di laporan akhir.
- Tidak ditemukannya temuan berarti belum terlihat cacat pada titik yang diperiksa, bukan jaminan bebas salah.

### Fokus A — Isi, Sumber, dan Argumen (yang tidak bisa dinilai `cek`)
Sikap skeptis anti-inflasi; nilai seluruh butir berikut terhadap permintaan awal pemakai dan teks sumber asli:
1. **Kesesuaian permintaan & خطة:** `@judul` sama persis dengan judul dosen/خطة/pemakai (tanpa sub-judul sampul tambahan); semua bab/مبحث/مطلب dan pertanyaan yang dijanjikan di خطة/المقدمة hadir di isi dan terjawab di الخاتمة (القوس المفتوح); tidak ada bagian di luar cakupan `@judul`.
2. **Pembicara & konteks bab (`dok/riset-alat.md` «Konteks = bab»):** kutipan bukan matan yang disyarah lalu dinisbatkan ke pensyarah, bukan ucapan pihak lain yang dinukil lalu dinisbatkan ke penukil, bukan hujah lawan yang dikutip untuk membantah, dan syarat/pengecualiannya (`إلا`/`ما لم`/`ولو ذهبا معًا`) tidak dipotong atau dibalik.
3. **Standar sumber (`dok/penulisan-sumber.md` «Standar sumber»):** pendapat mazhab memakai kitab mu'tamad mazhabnya sendiri (`dok/mutamad.md`), ucapan ulama dari kitabnya sendiri, ijmak dari penukil tertua, dan setiap «مقتبس من»/«نقلا عن» memang karena asalnya tidak bisa didapat. Rujukan kedua dst. dari kitab sama cukup ringkas tanpa mengulang data cetak (`cek` tidak menilainya).
4. **Nukilan makna («انظر:»), «بتصرف», dan `#Q`:** gagasan benar ada di halaman bukti, mencakup **seluruh** klaim dalam kalimat (bukan sebagian saja), syarat/pengecualiannya utuh, dan bukan salinan kitab yang hanya diganti beberapa kata; «بتصرف» tidak mengubah makna dan bukan ayat/hadits; `#Q` hanya untuk cara 1; tubuh bahts tidak berupa deretan kutipan.
5. **Paragraf tanpa catatan kaki:** nilai satu per satu semua baris «tanpa catatan kaki» dari `bukti` (dan laporkan hasilnya walau «tidak ada»). Penisbatan, ijmak, dalil, ta'lil, atau fakta dari kitab tanpa catatan kaki = temuan; hanya analisis penulis sendiri atau المعلومات البدهية yang boleh tanpa sumber.
6. **`riset.txt` (`terima`, `bentrok`, `cari`):** buka sendiri halaman yang disebut di tiap alasan `terima` — bila alasannya palsu atau perhatian sebenarnya bisa dibereskan = temuan. Cek tiap `bentrok` benar dipaparkan kedua sisinya + ditarjih, dan sumber bentrok tanpa baris `bentrok` = temuan. Pastikan istilah `cari` adalah istilah kunci مبحث, bukan kata umum.
7. **Mizan *Adab al-Bahts* & disiplin ilmu (Paradigm-First):** nilai fikih/ushul dengan standar nash/mazhab/takhrij dan kajian administrasi/empiris dengan data/rumus/riset primer. Periksa secara eksplisit: (a) **القوس المفتوح** (janji المقدمة tak terjawab), (b) **تناقض الترجيح مع الخاتمة** (hasil الخاتمة bertentangan dengan tarjih isi), (c) **المصادرة على المطلوب** (sirkularitas dalil), (d) **القياس مع الفارق / الاحتجاج بمحل النزاع**, (e) **تحريف قول المخالف** (strawmanning/membalik pengecualian/menukar dalil antar-pendapat), dan (f) **الدراسات السابقة** mensintesis & membandingkan (bukan daftar ringkasan berurutan, dan «الإضافة العلمية» tidak bertentangan dengan studi yang dikutip).
8. **Mutu susunan (أبو سليمان ص194-195):** urutan gagasan, kaitan sub-judul, keseimbangan panjang, sikap adil pada lawan, pemisahan analisis dari kutipan («ويتبين…»), khilaf ditutup الترجيح, satu klaim cukup 1–2 kutipan terkuat (sisanya «وانظر أيضًا»), tanpa حشو/pengulangan, serta tiap `#J`/`#G`/`#E` dirujuk dan sesuai narasi.

### Fokus B — Tata Letak Visual (bila PDF sudah dirakit)
Jalankan `pratinjau <folder>` (dan `pratinjau <folder> <hal>` untuk halaman bermasalah) lalu inspeksi PNG-nya: sampul, margin, tabel `#J`, gambar `#G` (tanpa judul ganda atau teks bertumpuk), rumus `#E`/`{E:}` utuh dan sejajar, serta tidak ada halaman hampir kosong. Perbaikan visual tidak boleh merusak isi atau menimbulkan perhatian baru di `cek`.
