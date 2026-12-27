# Pengaturan bahts, sampul, format, dan pasca-rakit

## Sebelum tiap bahts

- **Pembaruan mesin.** Hanya sebelum bahts baru agar `cek` versi baru tidak menggagalkan naskah lama.
  1. Repo git dengan `git status --porcelain` kosong: jalankan `git pull --ff-only` lalu `periksa`.
  2. Jika gagal atau ada perubahan lokal, jangan dipaksa; beri tahu pemakai lalu lanjut dengan versi yang ada.
  3. Folder hasil zip: beri tahu pembaruan tidak otomatis dan jangan menimpa folder karena semua bahts ada di dalamnya.
- **Data sampul (`sampul_saya.txt`).** Jika belum ada, tanyakan sekali nama Arab, NIM, jenis tugas, `@thalibah: ya`, dan kampus (semester hanya untuk `mahad`), lalu simpan di `sampul_saya.txt`.
- **Nama samaran.** Jangan mengarang nama atau NIM asli; pakai `@nama: samaran` tanpa `@nim` dan sebut di laporan akhir.
- **Banyak orang (`bahts/<orang>/<topik>`).** Gunakan `<orang>` Latin yang konsisten. Tanyakan ulang `@jenis` tiap semester dan pembimbing (`@musyrif`, `@jabatan`) tiap bahts.
- **Kop sampul bawaan.** Memakai جامعة الإمام dan قسم الشريعة; beri tahu pemakai sekali. Kampus lain memakai berkas Word sampul via `@templat`. Model `@sampul: tengah` tidak mencetak `@jenis`, `@nim`, `@fasl`, `@jabatan`, dan `@sifat`; beri tahu pemakai jika dosen memintanya.
- **`@judul`.** Samakan persis dengan judul dosen, خطة, atau pemakai. Jika belum ada, tanyakan; jangan mengarang judul atau menambah sub-judul sampul (` - دراسة …`). Jenjang masuk `@jenis`.
- **Opsi terlarang tanpa permintaan.** Jangan menambah `@basmalah` atau `@tanpa: pustaka` tanpa diminta. Jika dosen memaksa `@tanpa: pustaka`, sebut di laporan akhir bahwa catatan kaki tidak menggantikan المصادر (أبو سليمان، ص130). Jika `@format` dan kunci timpa (`@catatan_kaki`, `@spasi`) tak dapat memenuhi dua permintaan dosen sekaligus, beri tahu pemakai dan jangan memilih sendiri.
- **Melanjutkan draf Word mahasiswa.** Pindahkan isi ke `naskah.txt` (pakai Word-nya sebagai `@templat` jika sampul/kepalanya milik sendiri). Pertahankan خطة, kalimat, kutipan, dan urutan mahasiswa; perbaiki hanya rujukan dan lafaz agar cocok dengan kitab. Cari kutipan dengan 2–4 kata khas lewat `shamela_verify_quote`/`shamela_search_phrase`; kalimat tanpa petik yang lafaznya tak ketemu beri «انظر:» jika gagasannya ada di kitab, atau biarkan tanpa penisbatan. Hapus isi hanya jika bertentangan dengan sumber atau keliru menisbatkan, lalu laporkan tiap yang dihapus.
- **Diminta «jangan mirip bahts lain».** Bedakan خطة, sudut bahasan, kalimat, dan sumber tanpa mengubah `@format`/gaya bawaan. Sebut di laporan akhir jika ada PDF sumber yang sama.
- **Halaman dan panjang bahts.** Permintaan halaman pemakai mengacu pada `HALAMAN_ISI` (المقدمة sampai الخاتمة); jelaskan bahwa PDF juga memuat sampul, المصادر, dan الفهارس, lalu laporkan `HALAMAN_ISI` dan `HALAMAN`. Untuk batas seluruh PDF, rujuk «seluruh PDF: ±N» dari `cek`. Jangan memangkas isi demi jumlah halaman saat memakai `@halaman_baru`, dan jangan menyalin `@minimal_halaman: 0` dari `contoh/naskah.txt`.
- **Grafik dan diagram (`#G`).** Render di luar mesin ke PNG resolusi tinggi (~15 cm, 300 DPI) memakai alat render luar atau Python (matplotlib/HTML), lalu pasang via `#G berkas.png | keterangan`. Jangan pakai `#J` sebagai diagram dan jangan menggandakan data identik di `#J` dan `#G`. Gunakan palet ramah hitam-putih dan buta warna, mulai sumbu batang dari 0, lengkapi label dan satuan. Tulis judul seperti «الشكل (1): …» di keterangan `#G` sesudah `|` (bukan di dalam PNG), karena `#G` mencetak teks sesudah `|` di bawah gambar. Tandai mockup antarmuka buatan agent sebagai «تصور مقترح».
- **Bertahap per فصل.** Tetap satu folder dan satu `naskah.txt`, rakit dengan `rakit <folder> --fasl n`; jangan menggandakan `naskah.txt` atau memotong PDF manual.

## Pasca-rakit dan teks kitab

- **Peringatan `rakit`.** Bereskan tiap `PERINGATAN` mengikuti petunjuk di pesannya sebelum melapor; yang tetap muncul sesudah dirakit ulang disebut di laporan akhir.
- **Teks kitab meragukan.** Teks Shamela adalah ketikan sehingga bisa salah ketik; cocokkan dengan edisi lain (`ambil`) atau scan di turath.io/archive.org.
