# Pengaturan bahts, sampul, format, dan pasca-rakit

Lanjutan `AGENTS.md` bagian «Sebelum tiap bahts». Semua `@kunci`, profil `@format`, tanda `#J`/`#G`/`#T`/`#-`, dan opsi `--fasl` tercetak lengkap oleh `python mesin/bahts.py tanda` (`dok/tanda.md`) — jangan menyalin ulang di sini; rujuk keluaran `tanda`.

## Sebelum tiap bahts

- **Pembaruan mesin:** hanya sebelum bahts baru (bukan di tengah bahts agar `cek` versi baru tidak menggagalkan naskah lama):
  1. Repo git dengan `git status --porcelain` kosong → `git pull --ff-only`, lalu `periksa`.
  2. Gagal atau ada perubahan lokal → jangan dipaksa; beri tahu pemakai lalu lanjut dengan versi yang ada.
  3. Unduhan zip (bukan repo git) → beri tahu pemakai pembaruan tidak otomatis; jangan menimpa folder karena semua bahts ada di dalam.
- **Data sampul pemakai (`sampul_saya.txt`):** bila belum ada, tanyakan sekali: nama (huruf Arab), nomor mahasiswa, jenis tugas, mahasiswa/mahasiswi (`@thalibah: ya`), dan kampusnya (semester hanya untuk sampul `mahad`). Simpan di `sampul_saya.txt`.
- **Nama samaran:** bila mahasiswa belum mau memberi nama/NIM → `@nama: samaran` (tanpa `@nim`), jangan mengarang nama/nomor asli; sebut di laporan akhir bahwa sampul masih samaran.
- **Banyak orang (`bahts/<orang>/<topik>`):** `<orang>` = nama pendek Latin konsisten. `baru` menyalin data sampul dari bahts terakhir orang itu, bukan `sampul_saya.txt` — konfirmasikan data salinan ke pemakai (terutama NIM), tanyakan ulang `@jenis` tiap semester, dan tanyakan pembimbing (`@musyrif`, `@jabatan`) tiap bahts.
- **Kop sampul bawaan:** memakai جامعة الإمام dan قسم الشريعة; beri tahu pemakai sekali. Kampus lain → minta berkas Word sampulnya lalu pakai `@templat`. Judul sampul bawaan memakai huruf `PT Bold Heading` (tidak ikut repo karena lisensi): bila belum terpasang, beri tahu pemakai. Model `@sampul: tengah` tidak mencetak `@jenis`, `@nim`, `@fasl`, `@jabatan`, `@sifat`: beri tahu pemakai bila dosen memintanya.
- **`@judul`:** harus sama persis dengan judul dari dosen, خطة, atau pemakai; bila tidak ada, tanyakan — jangan mengarang judul atau menambah sub-judul sampul (` - دراسة …`). Jenjang masuk `@jenis`, bukan sub-judul.
- **Opsi yang tidak boleh ditambah tanpa diminta:** `@basmalah` atau `@tanpa: pustaka` (bila dosen tegas meminta `@tanpa: pustaka`, sebut di laporan akhir bahwa catatan kaki tidak menggantikan المصادر, أبو سليمان ص130). Bila `@format` ditambah kunci timpa (`@catatan_kaki`, `@spasi`) tidak dapat memenuhi dua permintaan dosen sekaligus, beri tahu pemakai — jangan pilih sendiri salah satunya.
- **Melanjutkan draf Word mahasiswa:** pindahkan isi ke `naskah.txt` (pakai Word-nya sebagai `@templat` bila sampul/kepalanya milik sendiri). Pertahankan خطة, kalimat, kutipan, dan urutan mahasiswa; perbaiki hanya rujukan dan lafaz agar cocok dengan kitab. Cari kutipan dengan 2–4 kata khas lewat connector `shamela` (`shamela_verify_quote` / `shamela_search_phrase`); kalimat tanpa petik yang tidak ketemu lafaznya beri «انظر:» bila gagasannya ada di kitab, atau biarkan sebagai kalimat penulis tanpa penisbatan. Buang isi mahasiswa hanya bila bertentangan dengan sumber atau menisbatkan hal yang tidak ada di kitab, dan laporkan setiap yang dibuang.
- **Diminta «jangan mirip bahts lain»:** bedakan خطة, sudut bahasan, kalimat, dan sumbernya; jangan mengubah `@format`/gaya bawaan sebagai alat pembeda. Sebut di laporan akhir bila ada berkas sumber (PDF) yang sama dengan bahts lain.
- **Halaman dan panjang bahts:** jumlah halaman permintaan pemakai = `HALAMAN_ISI` (المقدمة sampai الخاتمة); jelaskan ke pemakai bahwa PDF juga memuat sampul, المصادر, dan الفهارس, lalu laporkan `HALAMAN_ISI` dan `HALAMAN`. Bila dosen membatasi halaman seluruh PDF, pakai perkiraan «seluruh PDF: ±N» dari `cek` sebelum memangkas. Bila dosen minta مبحث/مطلب halaman baru (`@halaman_baru`), jangan memangkas isi demi jumlah halaman. Untuk memenuhi batas halaman (`@minimal_halaman`) atau jumlah kitab (`@minimal_kitab`), tambah pembahasan/sumber yang benar-benar dibaca — jangan mengulang, membesarkan huruf, atau menyalin `@minimal_halaman: 0` dari `contoh/naskah.txt`.
- **Diagram & grafik ilmiah (`#G`):** render bagan/diagram/rumus/grafik di luar mesin (mis. `alat__gambar` atau Python matplotlib/HTML→PNG resolusi tinggi ±15 cm, 300 DPI), lalu masukkan lewat `#G berkas.png | keterangan`. Jangan memakai tabel `#J` sebagai ganti diagram; palet ramah cetak hitam-putih & buta warna, sumbu batang mulai 0, beri label sumbu + satuan, jangan menulis judul «الشكل (1)» di dalam gambar (`#G` sudah mencetaknya), dan jangan menggandakan data identik sebagai `#J` sekaligus `#G`. Rancangan antarmuka buatan agent ditulis sebagai «تصور مقترح».
- **Bahts bertahap per فصل:** tetap satu folder dan satu `naskah.txt`, rakit potongan dengan `rakit <folder> --fasl n` — jangan menyalin naskah atau membuang halaman PDF.

## Pasca-rakit dan pemeriksaan teks kitab

- **Bereskan `PERINGATAN` sesudah `rakit` sebelum lapor:**
  - Titik isian atau `@judul` sampul → betulkan di naskah atau Word `@templat`; sampul `@templat` >1 halaman → ringkaskan di Word `@templat`; kepala `@templat` masih «عنوان البحث» → isi di Word itu.
  - Judul kepala >1 baris → isi `@kepala_judul`; halaman sisa المصادر/الفهارس → cek `pratinjau`, coba `@maudhuat: titik` atau `@fihris: sambung`; halaman kosong → cek `pratinjau` dan buang `#H` berlebih; teks meluap atau baris akhir «:» → rapikan lewat `naskah.txt` (bukan `.docx`).
  - Angka bercampur, atau sisa halaman/kosong yang tetap muncul sesudah dirakit ulang → sebut di laporan akhir.
- **Teks kitab meragukan:** Shamela adalah ketikan sehingga bisa salah ketik. Bandingkan dengan edisi lain (`ambil`) atau scan cetakan di turath.io / archive.org.
