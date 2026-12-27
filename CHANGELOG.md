# Catatan versi

Yang baru di atas. Satu butir = satu perubahan yang dirasakan pemakai, satu-dua kalimat. Nomor versi = `besar.kecil.tambalan`:
besar naik kalau naskah lama bisa berhenti jalan, kecil naik kalau ada kemampuan baru, tambalan naik kalau hanya perbaikan.
Rincian rilis lama yang diringkas ada di [rilis GitHub](https://github.com/Farisarditiyanto/mesin-bahts/releases).

## Belum dirilis

- Penghapusan ketergantungan `fonttools` (-14,8 MB) dan kompresi aset statis: pembaca glyph OpenType (`name`/`cmap`/`GSUB`) di `mesin/teks_pdf.py` kini memakai stdlib Python, teks mushaf beralih ke `mesin/quran_hafs_v22.txt.xz` (-95,6 KB), kepala halaman kotak memakai `mesin/kepala_kotak.xml.gz` (-27,6 KB), dan `mesin/sampul.docx` dibersihkan dari XML mati (-11,8 KB, memperbaiki salah ketik kop `المملكة العربية`).
- Percepatan jalur `bahts`, `cek`, `ooxml`, dan `rakit`: `bahts.py tanda` berjalan mandiri tanpa memuat `olah`/`rapidfuzz`, `shamela.sesi_baca` menyatukan koneksi SQLite per perintah, `rakit._kosongkan_penulis` menyalin entri ZIP mentah tanpa kompresi ulang, serialisasi XML OOXML berjalan satu lintasan, deteksi `BarisPendek` di `mesin/rakit.ps1` memakai regex dan `ComputeStatistics(1)` tanpa `$r.Words`, dan cek huruf Windows pindah ke sisi Python sebelum membuka Word.
- Pemodelan 11 mesin keadaan bertipe eksplisit, pemisahan ketergantungan OOXML (`ooxml`/`ooxml_xml` tidak lagi mengimpor `blok`/`naskah`/`shamela`), penanganan galat `GalatShamela` di batas CLI, penolakan skema Parquet bersarang di `mesin/parquet_mini.py`, dan gerbang otomatis baru: penolakan kebocoran teks grounding `quran.ai`/`qurangallery` di `cek`, verifikasi luring, header SPDX, konsistensi `dok/mutamad.md` dan `dok/tanda.md`, serta pemangkasan prosa dokumentasi (-32,7%).
- Connector **`faqieh`** (`https://faqieh.com/mcp`: pencarian katalog dan transkrip ber-penanda waktu dari pelajaran/syarah/fatwa ulama tanpa akun) ditambahkan ke `.mcp.json`, `opencode.json`, `dok/riset-alat.md`, `dok/pemakai-baru.md`, dan `README.md`.
- Connector **`aljam3`** (`https://aljam3.com/mcp`: pencarian kitab + tautan `pdf_url` langsung dari 3 perpustakaan Wakaf dan Masjid Nabawi) ditambahkan ke `.mcp.json`, `opencode.json`, dan `dok/riset-alat.md`, melengkapi dukungan OCR luring `waraqa` untuk PDF scan pada `<<luar|berkas.pdf|hal>>`.
- Perakitan `.docx` murni Python (`mesin/ooxml.py`, `mesin/ooxml_xml.py`) dengan post-pass Word COM ringkas: pembangunan sampul, kepala/kaki halaman, catatan kaki, tabel `#J`, gambar `#G`, kotak `#T`, daftar `#-`, bait `#V`, paragraf `#L`, `المصادر`, `الملاحق`, dan seluruh `الفهارس` dipindah dari 1.722 baris PowerShell COM ke Python stdlib OOXML (`mesin/fihris.ps1`, `kepala.ps1`, `sisipan.ps1` dihapus; `mesin/rakit.ps1` menyusut menjadi post-pass penomoran, `BarisPendek`, `@templat`, penyematan font, dan ekspor PDF), disertai suite uji OOXML lintas OS tanpa Word (`.github/uji_ooxml.py`).
- Refaktor arsitektur, kualitas kode, dan tes: pecah `mesin/olah.py` menjadi `blok.py`, `cek_dokumen.py`, `rencana.py`, dan fasad `olah.py`; turunkan kompleksitas seluruh fungsi di `cek_kutipan.py`, `cek_seluruh.py`, `teks_pdf.py`, `naskah.py`, `rakit.py`, `rencana.py` dan aktifkan gerbang `C901`/`PLR0912`; naikkan cakupan tipe statis `ty` dari 19% ke 66% serta privatkan 36 pembantu internal; satukan konfigurasi ke `pyproject.toml` dan migrasi seluruh suite uji ke `pytest` + `pytest-xdist` (`@pytest.mark.word`).
- Debloat penyimpanan & ketergantungan Shamela: pembaca Parquet mini (`mesin/parquet_mini.py` + `zstandard` pada Python <3.14 / `compression.zstd` pada 3.14+) menggantikan `pyarrow` (±89 MB), dan cache kitab per folder dikonsolidasikan ke `indeks.sqlite` (indeks + blok 32 halaman terkompresi zlib + toc, menggantikan `indeks.json` dan `_Lompat`).
- Debloat PDF, berkas sementara, dan aset bawaan: seluruh pembacaan dan perbaikan PDF kini memakai PyMuPDF (`pypdf` dihapus), `mesin/_tmp/` dan tembolok `padat-*.bin` lama dibersihkan otomatis, serta aset `sampul.doc` dikonversi ke `sampul.docx`, `sampul_jakarta.docx` diganti `logo_berwarna.png`, `sampul_qism.docx` dikompresi, dan `quran_hafs_v22.json` dikompresi ke `.json.gz`.
- Percepatan inti mesin pasca-debloat: verifikasi PDF `<<luar|berkas.pdf|hal>>` kini memakai PyMuPDF di halaman rujukan (±13–16× lebih cepat di bahts ber-PDF besar), `bukti` dan `pustaka` memakai pengurai struktur ringan (±250–560× lebih cepat), `kitab` membaca katalog lokal (±6–53× lebih cepat), `ambil` banyak kitab berjalan paralel, dan pembacaan `.gz` (`_Lompat`), pencocok hadits/naql/rujukan, serta perakitan Word (`rakit.ps1`: nonaktifkan ejaan/tata bahasa/paginasi latar belakang, regex terkompilasi, `UndoClear` berkala) dipercepat.
- Peningkatan diagnostik agent & kebersihan kode: `_menyimpang` kini juga menunjuk kata pertama yang berbeda di `حاشية`, `pratinjau` memperingatkan di `stderr` bila PDF lebih lama daripada `naskah.txt`, daftar folder bahts pada galat nama folder dibatasi agar ringkas, dan sisa kode/pesan usang pasca-debloat dibersihkan.

## 15.0.0 — 2026-12-07

- Pemangkasan besar mesin (−45% kode murni, dari 127 ke 67 berkas kode; fokus penuh ke inti luring `cek` + `rakit` Word/PDF; naskah lama yang memakai fitur yang dihapus tetap bisa dirakit dengan rilis `v14.3.0`):
  - **Hapus `#D` & rumus `#E`:** perender sisipan `#D` (`mesin/sisipan/`, `diagram`, `proses.py`, paket `libqutrub`/`pyarud`) dan parser LaTeX→OMML (`#E`/`{E:}`, `mesin/rumus.py`) dihapus; diagram, grafik, dan rumus dibuat jadi PNG di luar mesin lalu dimasukkan lewat `#G`.
  - **Hapus klien daring & pencarian CLI lokal:** `dirasat`/`dirasat-pdf`/`dirasat-cek`, `waqfeya`, `temukan`, `scan`, `edisi`, `hadits`, `tafsir`, `takhrij`, `rawi`, `akar`, serta pencarian Shamela CLI (`katalog`, `cari`, `teks`, `bab`, `cek --jejak`) dihapus karena digantikan connector MCP di `.mcp.json` dan pembaca PDF luar (`<<luar|berkas.pdf|hal>>`). Pembaca kitab lokal (`ambil`, `kitab`, `kartu`, `halaman`) dan seluruh gerbang verifikasi kutipan/ayat/hadits/PDF `cek` tetap utuh 100% luring.
  - **Hapus fitur tahqiq/niche & variasi layout tak terpakai:** `#N`, `{F:}`, `{W:}`, `{SJ:}`, `{MT:}`, `#U`/`{U:}`, `#P`, `#Z`, `#Q`, `#T متن`, `@rujukan_ulang`, فهرس tambahan (`{N:}`/`{M:}`/`{AT:}`/`{B:}`/`{QB:}`/`{G:}`/`{V:}`), `@model`, `@ihda`, `@ayat_pembuka`, `@tamma`, `pemisah.ps1`, `hias_kitab.png`, `@sampul: kop/tanpa_kop/jakarta`, `@kepala: bagian_hias/bintang/bergantian/kaki`, dan 5 profil `@format` tak terpakai dihapus; tersisa 6 profil aktif di `mesin/format.json` (bawaan `imam_ayat16`).
  - **Hapus pembungkus alur kerja & rapikan dokumentasi:** `tahap`, `peta`, `ubah`, `README.id.md`, `README.ar.md`, dan meta-tes besar dihapus; dokumentasi disatukan di `README.md`, `AGENTS.md`, `dok/tanda.md`, dan penjaga dasar `.github/uji_dasar.py`.

## 14.3.0 — 2026-12-05

- Pembaruan ketergantungan: `#D تقطيع` kini memakai `pyarud` 2.0.0 lewat API publik, perender `#D` memakai `puppeteer-core` 26.0.0, dan `diagram` memakai `@mermaid-js/mermaid-cli` 12.2.0.
- Pembaruan dokumentasi dan gerbang CI: dokumen aturan agent (`AGENTS.md` dan `dok/`) dipangkas 70% berbasis ablasi, dengan 12 penjaga arsitektur otomatis (`.github/uji_arsitektur.py`) dan pemeriksaan tipe statis `ty` lintas Windows dan Linux.
- Perbaikan: `#D خط زمني` dengan label peristiwa panjang tidak lagi macet di `cek`, `@judul_fasl: pemisah` dengan sub-judul `#B الباب` kini mencetak pengantar «وفيه بابان:» tanpa galat, dan `dirasat-cek` hanya membaca PDF bukti `<<luar|…>>` di dalam folder bahts.
- Perbaikan: rujukan surat `[المؤمنون: …]` dan `[الرحمن: …]` tidak lagi terpotong kata «من» di `ayat_sama`, dan kutipan «بتصرف» berayat `{Q:}` pada halaman kitab panjang (>3000 huruf) tidak lagi gagal palsu.
- Perbaikan: `rakit` kini memisahkan setiap pasangan tabel berurutan (`#J`, `#N`, `#P`, `#E` bertag) agar tidak digabung Word, melaporkan nama skrip `.ps1` asli saat galat, mempertahankan catatan Word yatim yang gagal dihentikan, dan mencoba ulang kunci rakit bila berbenturan sesaat dengan `tahap`.
- Perbaikan: `tanda` kini mencetak seluruh daftar profil `@format` langsung dari `mesin/format.json` (termasuk `dalil` dan seri `tatbiqi`), dan penunjuk antar-dokumen yang menunjuk judul bagian lama diperbaiki serta dijaga `uji_dok.py`.
- Perbaikan: `pustaka` kini membaca tahun wafat pengarang dari `main_author_death_hijri` Shamela (mengembalikan tahun wafat yang sebelumnya kosong di ratusan kitab); `takhrij`/`rawi`/`akar` memberi pesan «belum diunduh» pada kitab setengah terunduh; `turath`/`scan`/`ambil`/`dirasat`/`dirasat-cek`/`waqfeya` menolak jawaban HTML/gzip rusak/terputus tanpa Traceback; `edisi <sid>` tanpa katalog menyuruh `siapkan`; `dirasat` tidak lagi menggandakan `%2F` di DOI.
- Perbaikan: `cek` kini memvalidasi `@kepala_letak` dan `@model` kosong, menolak `{H2:}` di catatan kaki, `<<w…>>` di luar catatan kaki, `#H`/`#Z`/`#N` berspasi sesudah `#R`, `#Q` tanpa kutipan matan, dan `#U` berpetik ganda; mencegah crash `@judul_sampul: //`, memperbaiki angka per sel `#J`/judul kotak/`{SJ:}`/`#- raqm`, pengantar «وفيه فصلان:» untuk «الباب», dan `@rujukan_ulang: halaman` tanpa spasi sesudah «،».
- Perbaikan: `cek` kini menutup celah `{Q:}` karangan di ujung kutipan/«بتصرف», urutan halaman sebelum nomor hadits, pengecualian Shahihain untuk rawi «مسلم» atau «المستدرك على الصحيحين», dan harakat pada catatan kaki; juga membereskan salah tangkap kalimat hormat terpotong baris, halaman 1300–2099, «أجمعين», dan percepatan `cek` pada rekaman panjang.
- `@nama: samaran` untuk mahasiswa yang belum mau memberi nama: sampul mencetak nama dan nomor mahasiswa samaran (محمد بن فلان الفلاني، ٤٤٦٠٠٠٠٠٠), dan `rakit` memberi PERINGATAN sampai nama asli ditulis.
- Perbaikan: pustaka Python yang terpasang beda versi dari patokan `requirements.txt` (mis. pyarud 2.0.0) kini disebut `periksa`, dan `#D` yang memakainya jadi GAGAL berpesan, bukan Traceback.
- Perbaikan: bait `#V` bercatatan kaki boleh ditulis tanpa tanda petik; `cek` mencocokkan seluruh baitnya ke halaman bukti seperti kutipan, bukan menganggapnya nukilan makna tanpa «انظر».
- Perubahan: tulisan kepala halaman `klasik`, `bintang`, `bagian`, `bagian_hias`, dan `bergantian` (judul dan nomor) kini berhuruf Sakkal Majalla tebal seperti kepala `kotak`; nomor di kaki halaman tetap huruf matan. Angka Arab ٠-٩ berhuruf itu kini tersalin dari PDF sebagai ٠-٩, bukan 0-9.
- Baru: `@rujukan_ulang: halaman` mencetak rujukan kitab lengkap (data cetak) di rujukan pertamanya pada tiap halaman PDF dan ringkas kalau kitab itu sudah dirujuk di halaman yang sama («إذا تكرر المرجع في صفحة واحدة فيكتب الأول كاملا والثاني يختصر»); naskah cukup menulis rujukan lengkap sekali.
- Baru: `@kepala_letak: semua` mencetak kepala halaman `@kepala` juga di halaman depan (الإهداء، الشكر، فهرس di depan) dan belakang (المصادر، الفهارس), seperti hasil mesin sebelum 14.1.0.

## 14.2.0 — 2026-11-29

- Perbaikan: `#D مواريث` kini menulis أصل المسألة yang ada di kitab faraid: semuanya عصبة = jumlah kepala (الابن والبنت: ٣, bukan ١ lalu التصحيح ٣), ولد الأم dan الجدتان satu saham bersama yang dipecah lewat التصحيح (mis. ٦ وعالت إلى ٧ lalu التصحيح ١٤, bukan ١٢ وعالت إلى ١٤); waris yang terhalang عصبة مع الغير kini tercatat terhalang olehnya, bukan oleh waris yang ikut terhalang.
- Perbaikan: kalimat hormat yang ditulis «سبحانه وتعالي» atau dengan alif wasla («رحمه ٱلله»، «عليه ٱلسلام») kini dibuang `cek` seperti bentuk bakunya, jadi kutipan yang beda tulisan di situ tetap cocok dengan kitab; teks kitab yang sudah diunduh disiapkan ulang sekali secara otomatis.
- Perbaikan: angka superskrip seperti «²» di nomor juz/halaman (`halaman`, `edisi`, `takhrij`, …) kini dijawab seperti nomor yang tidak ada, bukan pesan galat Python «invalid literal for int()».
- Perbaikan: angka di rujukan Latin sesudah «]», teks tebal, atau tanda lain di tengah paragraf dan catatan kaki kini tetap 0-9 seperti angka Latin di sekitarnya, bukan ٠-٩ yang memotong rentang Latin-nya.
- Perbaikan: baris `#R` Latin yang hanya berbeda di huruf transliterasi («Ḥasan» dan «Ṣasan») tidak lagi dianggap kembar dan GAGAL di `cek`.
- Perbaikan: rumus `#E`/`{E:…}` yang memuat U+FFFE atau U+FFFF kini GAGAL di `cek`, bukan lolos lalu ditolak Word di `rakit`.
- `cek` lebih cepat pada naskah yang banyak menyuruh menjalankan perintah lain (bahts besar dengan banyak perhatian).
- Perbaikan: `cek` (gambar `#D`) dan `diagram` yang kehabisan waktu, galat, atau dihentikan paksa kini ikut mematikan Node.js dan Chrome perendernya, jadi tidak ada lagi Chrome yatim yang terus memakan RAM sampai komputer dinyalakan ulang.
- Perbaikan: butir `#- alif` kini mulai «أ-» (أ ب ت ث), bukan «ا-»; `#D اشتقاق` dengan «أفعال:» kini satu baris per fi'il berkolom المصادر، اسم الفاعل، اسم المفعول (milik fi'il mazid dihitung, mis. مُسْتَكْتِب/مُسْتَكْتَب), jadi baris اسْتَفْعَلَ tidak lagi kosong; contoh `#D تعارض` di `tanda` memakai urutan الجمهور الجمع ثم النسخ ثم الترجيح ثم التوقف; draf `pustaka` menulis «د.م» kalau kartu tidak menyebut kota penerbit.
- Perbaikan: gambar `#D` kini benar-benar hitam-putih (tepi huruf tanpa bayang warna ClearType); tabel `#P` dan `#N` berbingkai luar garis ganda dan bergaris dalam seperti tabel `#D`, dan batang `#D جدول زمني` tidak lagi menempel ke bingkai gandanya.
- Perbaikan: label butir `#-` («أ-»، «ب-»، «١-») kini berjarak sama ke teksnya di semua tingkat; tanda baca sesudah `{U:…}` tercetak di baris alamatnya, bukan sendirian sesudah kode QR; baris lanjutan rujukan المصادر (Arab dan Latin) menjorok gantung.
- Perbaikan: `#D حجب` mencabangkan yang terhalang oleh seorang saja (ولد الأم oleh البنت) di bawah bentuk tunggalnya, bukan di bawah «البنتان»; `#D مواريث` tanpa kolom «سهام الواحد» yang hanya berisi «—»; `#D اشتقاق` menghitung sendiri masdar qiyasi fi'il mazid (تَكَاتُب، اسْتِكْتَاب، …) sebaris fi'ilnya.
- Perbaikan: label tempat di peta `#D رحلة` kini berlatar putih seluas teksnya, jadi arsir laut, garis pantai, dan jalur tidak lagi menembus sela hurufnya; letaknya didahulukan di daratan.
- Perbaikan: nomor catatan kaki di ujung lafaz `#T متن` kini tercetak sesudah kurung penutup «(…بالوضع)(١)», bukan di dalamnya.
- Perbaikan: rujukan Latin di المصادر kini terurut tanpa membedakan huruf besar-kecil, diakritik, dan ʿain/hamzah, dengan «al-» di depan tidak dihitung (al-Ṯurayyā di huruf T).
- Perbaikan: kepala halaman `@kepala: klasik` kini berhuruf Arabic Typesetting (judul dan nomor), bernomor tipis sebesar judul (bukan tebal sebesar matan), garisnya tepat di tengah tinggi angka, dan berjarak ±0,35 cm dari judul dan dari nomor; sebelumnya garis di bawah tengah angka dan ujungnya bisa menempel judul.
- Baru: delapan jenis `#D` lughah bergaya kitab cetak lama: تشبيه (rukun bernomor dan qism-nya dihitung), مخارج, صفات, حقل, اشتقاق (kata dari wazan akar shahih), إعراب (pohon), تصريف (dihitung Qutrub), dan تقطيع (bahr dan taf'ilah dihitung pyarud). Pustaka keduanya ikut `requirements.txt`; belum terpasang = GAGAL di jenis itu saja.
- Baru: المصادر bawaan (`@pustaka_gaya: judul_tebal`) kini bernomor ١، ٢، ٣ (القرآن الكريم «-» di atas tanpa nomor) dengan judul tetap tebal; bentuk berbutir «•» tanpa nomor tetap ada lewat `@pustaka_gaya: butir`.
- Baru: sembilan jenis sisipan `#D` lagi, bergaya kitab cetak lama: إسناد (pohon sanad, مدار ditandai sendiri), طبقات، نسب (النسب الأربع), خط زمني (wafayat Hijriah), مواريث (mesin menghitung sendiri فروض، تعصيب، حجب، عول، رد dan تصحيح; الجد مع الإخوة dan المشتركة GAGAL karena khilaf), حجب، بياني (أعمدة، نسبة، خط), جدول زمني (خطة البحث), dan رحلة (peta dari nama tempat saja, koordinat dari gazetir al-Thurayya). Contohnya di `tanda`.
- Baru: sisipan berdata `#D <jenis> | keterangan` lalu baris `#D kunci: nilai`: mahasiswa menulis datanya, mesin menggambar bagannya dan mencetaknya seperti `#G`. Jenis pertama: قياس، خلاف، مقاصد، تعارض، مراتب، شجرة (contohnya di `tanda`); butuh Node.js + Chrome/Edge untuk menggambar.
- Baru: sisipan bergaya kitab cetak lama (hitam putih, garis tipis/ganda, tanpa latar): kotak `#T فائدة|تنبيه|تعريف|خلاصة | teks` (boleh bercatatan kaki, ikut terpotong halaman; `#T تعريف | judul | teks`), daftar bernomor `#- abjad|alif|tartib|raqm teks` sampai tiga tingkat (`#--`, `#---`), tabel teks Arab dan terjemahnya `#P عربي | terjemah`, dan pemisah `#Z`. `#T` matan naskah muqarrar lama tetap GAGAL dengan jalan keluarnya.
- Baru: tahqiq dan syarah bergaya kitab cetak lama: `@nuskhah: أ = … | ب = …` + `#N` mencetak tabel rumuz naskah, `هدانا{F:ب|أرشدنا}` menebalkan kata itu dan menulis catatan kaki «في (ب): «أرشدنا».» (satu deret nomor dengan catatan kaki biasa), `{W:2/أ}` tercetak «[٢/أ]»; judul tepi `{SJ:قاعدة}` di tepi kiri halaman; lafaz matan `{MT:…}` tebal dalam kurung dan `#T متن | …` bergaris ganda di bawahnya; kode QR ke sumber daring `{U:https://…}` di catatan kaki dan `#U https://… | keterangan` di tengah halaman (bidang Word yang tetap hidup).
- Perbaikan: baris `#R` berhuruf Latin yang berbeda (mis. rujukan bahasa Inggris) tidak lagi dianggap kembar dan GAGAL di `cek`.
- Baru: `@isyraf: bawah` di sampul bawaan mencetak blok «إعداد الطالب:» lebih dulu, lalu «تحت إشراف:» dan pembimbing di bawahnya.
- Perbaikan: `@qism` di sampul bawaan (qism) kini benar-benar mengganti «قسم الشريعة»; sebelumnya baris itu tetap tercetak.
- Baru: baris `bentrok <istilah> | <sumber> <sumber>` di `riset.txt` untuk sumber yang saling berbeda; `cek` memberi perhatian sampai satu paragraf memuat istilah itu dan bukti dari semua sumbernya.
- Baru: bahts baru (`baru`) memakai `@kepala: -`: tanpa kepala halaman, nomor di tengah bawah. Naskah yang sudah ada tidak berubah; kepala bergaris berjudul tetap lewat `@kepala: klasik`.

## 14.1.0 — 2026-11-27

- Perbaikan: rumus `#E`/`{E:}` berisi huruf kendali (mis. «\beta» yang termakan escape skrip jadi U+0008) kini GAGAL di `cek` dengan barisnya, bukan menghentikan `rakit` di Word dengan «XML markup cannot be inserted».
- Perbaikan: nomor catatan kaki yang mulai ulang tiap halaman kembali mulai (١) di tiap halaman; sebelumnya sebagian halaman bisa mulai (٢)…(٧).
- Perbaikan: المصادر `@pustaka_gaya: judul_tebal` kini menebalkan judul baris «judul، pengarang، …» (teks sebelum «،» atau «.» pertama); rujukan asing tetap apa adanya.
- Perbaikan: pengantar «…:» yang disusul tabel `#J` di halaman yang sama tidak lagi diperingatkan «baris terakhir matan berakhir «:»».
- Perbaikan: titik-titik فهرس tanpa tabel (`@maudhuat: titik`, فهرس bertitik-titik) kini rata sepanjang baris, tanpa sambungan rapat di tengah.
- Perbaikan: PERINGATAN `rakit` yang memuat huruf Arab atau «» (mis. judul bagian yang tidak muat di kepala halaman) tidak lagi tercetak «????» atau membuat pemanggil gagal membaca keluaran `rakit` saat keluarannya ditangkap agent.
- Baru (أبو سليمان، كتابة البحث العلمي): `cek` memberi perhatian untuk «المصدر نفسه» yang sumbernya bukan sumber catatan kaki sebelumnya, «ص.32»/«ج.2» bertitik (kini juga terbaca sebagai halaman), «أقول/قلنا/نرجح» di matan di luar kutipan, الملخص lebih dari 300 kata, dan baris `#R` yang tidak dirujuk catatan kaki mana pun.
- Baru: `pustaka` menulis «د.ن، د.ط، د.ت» untuk data cetak yang tidak ada di `kartu`, «جمع وترتيب: …» untuk kitab berpengumpul, dan «المؤلف مجهول» untuk kitab tanpa pengarang.
- Baru: tabel `#J` boleh diberi judul bernomor «#J جدول: …» (tercetak «جدول (١): …» di atas tabel) dan sumber «#J المصدر: …» di bawahnya. Kerangka `baru` memuat «حدود البحث».
- Baru: bahts baru (`baru`) memakai `@format: baku`: Traditional Arabic matan 16, catatan kaki 12, ayat 14, judul 18, satu spasi, awal alinea 1,5 cm, tepi kanan 3 cm (pedoman كلية الآداب جامعة الملك سعود). Naskah yang sudah ada tidak berubah; pedoman Jāmiʿat al-Imām tetap lewat `@format: imam_ayat16`.
- Baru: sel tabel `#J` yang isinya angka saja (mis. «24»، «12,5٪»، «1442هـ/2021م»، «10-20») dicetak rata tengah; sel teks tetap rata kanan.
- Perbaikan: `periksa` tidak lagi menyebut huruf terpasang sebagai BELUM hanya karena namanya di Windows ditulis tanpa spasi («NotoNaskhArabic-Regular» untuk «Noto Naskh Arabic»).
- Baru: kutipan blok `#Q "…"[^…]` dicetak sebagai paragraf sendiri yang menjorok kanan-kiri dan dicek seperti kutipan biasa, tanpa batas 60 kata; `@anzhur: ينظر|راجع` mencetak satu kata nukilan makna di tiap catatan kaki; catatan kaki berakhir «بتصرف» menandai kutipan yang lafaznya diubah sedikit, dicek menurut kemiripan. Aturan cara menukil kini berbawaan parafrase (kalimat sendiri), kutip utuh hanya lima hal أبو سليمان ص112.
- Baru: kepala halaman (`@kepala` apa pun, juga `kotak` dan `@templat`) kini hanya di halaman isi (المقدمة s.d. الخاتمة); halaman depan (الإهداء، الشكر، الملخص، فهرس di depan) dan belakang (المصادر، الملاحق sesudahnya، الفهارس) hanya bernomor di tengah bawah. Bintang `@kepala: bintang` kini kecil setinggi baris judul, bergaris tipis. Judul bagian berjalan (`bagian`, `bagian_hias`, `bergantian`) memuat judul #F utuh walau dicetak dua baris; yang tidak muat satu baris kepala diberi PERINGATAN.
- Baru: bawaan tata letak berubah: `@judul_fasl: dua_baris` (#F tanpa titik dua tetap satu baris), `@fihris_ayat: terbuka`, `@fihris_hadits: terbuka` (bentuk baru: طرف الحديث | الراوي | الصفحة tanpa garis tegak), `@ihda: tengah` (kalau ada «#K الإهداء»), `@pustaka_gaya: judul_tebal` (baris #R yang bukan bentuk muallif tercetak apa adanya berbutir «•»), `@fihris_alam: nomor`, dan `@maudhuat: titik`. Tampilan lama tetap bisa dipilih: `@judul_fasl: -`, `@fihris_ayat: tabel`, `@fihris_hadits: tabel`, `@ihda: -`, `@pustaka_gaya: judul`, `@fihris_alam: tabel`, `@maudhuat: tabel`. GAGAL karena tempatnya tidak ada di naskah hanya kalau nilainya ditulis sendiri.
- Baru: judul المصادر dan tiap فهرس (juga فهرس الموضوعات) berjarak 14 pt dari tabel/daftar di bawahnya, dan semua tabel فهرس bergaris penuh (الآيات، الأحاديث، الأعلام، الأشعار، الموضوعات، …) berkepala abu-abu muda bertulisan tebal seperti `@fihris_alam: nomor`; tabel terbuka tetap tanpa latar.
- Perbaikan: المصادر `@pustaka_gaya: judul_tebal` yang hanya berisi satu kitab (selain القرآن الكريم) tidak lagi tercetak terpotong jadi huruf pertamanya saja.
- Baru: `@basmalah: utsmani` mencetak halaman basmalah sebagai teks «بسم الله الرحمن الرحيم» rasm Utsmani huruf mushaf, bukan ligatur ﷽ Arabic Typesetting.
- Perbaikan: urutan المصادر dan فهرس menaruh judul pendek sebelum judul lebih panjang yang diawali kata yang sama («الكتاب، سيبويه» sebelum «الكتاب الفريد»، «معاني القرآن، الفراء» sebelum «معاني القرآن وإعرابه»).
- Perbaikan: `@kepala: kotak` (juga `@templat` dan `@model: jakarta`) bersama persamaan `#E` yang turun ke baris kedua tidak lagi menggagalkan `rakit` («Specified cast is not valid»). Judul di kepala `kotak` kini rata kanan tanpa diregang dan tidak lagi menimpa kotak nomor halaman; judul yang tidak muat satu baris di samping kotak itu = PERINGATAN sesudah `rakit` (tulis `@kepala_judul`).
- Baru: فهرس tambahan dan bentuk فهرس pilihan dari katalog varian. `{AT:طرف|قائل|kunci}` = atsar di فهرس الآثار sendiri; `{B:}`, `{QB:}`, `{G:}` = فهرس الأماكن والبلدان، القبائل والطوائف، الغريب والمصطلحات (bertitik-titik); `{V:القائل}` di baris `#V` = فهرس الأشعار (م | صدر البيت | القافية | القائل | الصفحة, urut حرف الروي). `@fihris_ayat: baris_surah`/`terbuka`, `@fihris_hadits: titik`/`huruf`, dan `@fihris_alam: nomor` = bentuk tabel/daftar lain; rinciannya: `tanda`.
- Baru: tata letak pilihan dari katalog varian. `@judul_fasl: pemisah` = tiap #F di halaman pemisah sendiri tanpa nomor (judul besar, «وفيه مطلبان:» dan daftar sub-judulnya rata tengah), `pemisah_bingkai` = sama di dalam bingkai ganda bersudut bulat, `kotak` = judul #F di kotak bergaris ganda tebal-tipis di atas halaman. `@sampul: kop` (kop bertingkat kanan atas tanpa logo, semua tebal) dan `@sampul: tanpa_kop` (judul di atas, إعداد/إشراف di tengah, kampus dan tahun di bawah). `@tamma: ya` = halaman penutup «تمّ بحمد الله وتوفيقه» sesudah الفهارس. `@pustaka_gaya: judul_tebal` = المصادر tanpa nomor, «•» lalu judul tebal, «لفلان (ت: …هـ)», dan data cetak, urut judul (baris #R ditulis seperti `muallif`). `@maudhuat: titik` kini menebalkan baris #K/#F dan nomornya, tanpa «❖».
- Perbaikan: sampul `@sampul: jakarta` mencetak «المشرف:» bertitik dua, selaras dengan «إعداد الطالب:».
- Baru: kepala halaman bawaan kini judul bahts di kanan, garis memanjang, dan nomor halaman tebal di pojok kiri atas (`@kepala: klasik`); bentuk lama (nomor di tengah bawah tanpa kepala) = `@kepala: -`. Bentuk baru lain: `@kepala: bagian` dan `bagian_hias` (judul bagian yang sedang berjalan, dengan atau tanpa hiasan kitab terbuka), `bintang` (nomor dalam bintang delapan, bergaris tebal-tipis), `bergantian` (genap judul bahts, ganjil judul bagian), dan `kaki` («- ١٢ -» di tengah bawah). Garis pemisah catatan kaki kini 4,5 cm di kanan. Judul kepala halaman yang tidak muat satu baris = PERINGATAN sesudah `rakit` (tulis `@kepala_judul`). PDF naskah tanpa baris `@kepala` dianggap usang (`tahap`) sampai dirakit ulang.
- Lebih cepat: `cari semua` tidak lagi membaca ulang seluruh pustaka kitab tiap pencarian hanya untuk memastikan berkasnya belum berubah, dan `cek` serta perintah lain tanpa internet mulai lebih cepat. Tiap folder kitab kini memuat `sidik.json` (ingatan pemeriksaan itu); aman dihapus.
- Perbaikan: rujukan Latin yang memuat elipsis «…» atau kurung siku, atau diawali/diakhiri tanda petik («“Essay”», «Coppens’»), tercetak utuh kiri-ke-kanan di catatan kaki dan المصادر, jadi potongannya tidak lagi tertukar («Société … al-Qāsimī’s») dan tanda petiknya tetap di tempatnya.
- Dihapus: tanda naskah muqarrar/syarah `#T` (kotak matn), `((…))` (lafaz matn merah), `@rumuz` (rumuz sumber dan catatan kaki bukti saja yang tidak dicetak), dan `@warna`. Naskah yang masih memakainya kini GAGAL di `cek` dengan jalan keluarnya (versi mesin b4dbc50 atau rilis v14.0.0); `))` tanpa `((` kini kurung biasa.
- Perbaikan: apostrof dan tanda petik tipografis di teks Latin («al-Qāsimī’s», “…”) tercetak Times New Roman di matan, catatan kaki, dan المصادر, jadi tidak lagi tampak bercelah («al-Qāsimī’ s»).
- Perbaikan: `hadits` hanya mencetak juz/halaman edisi lokal kalau matan riwayatnya terbaca di hadits bernomor itu. Nomor layanan yang di edisi lokal menunjuk hadits lain ditandai «LAFAZ TIDAK COCOK», dan halaman hadits yang lafaznya cocok di kitab itu ditunjukkan.
- Dihapus: `@bentuk: kitab` (naskah kitab/muqarrar tanpa sampul bahts). Naskah yang masih menulis `@bentuk` kini GAGAL di `cek`; naskah kitab/muqarrar lama dirakit dengan versi mesin b4dbc50 (atau rilis v14.0.0).
- Dihapus: perintah `ekspor` (seluruh kitab jadi satu .txt untuk dibaca). Mesin ini khusus menulis bahts; kitab tetap dibaca lewat `cari`, `teks`, `bab`, dan `halaman`.
- Baru: `ubah <folder> [pembanding]` membandingkan `naskah.txt` dengan salinan terakhir hasil `rakit` (atau berkas pembanding / git HEAD) tanpa internet, mencetak rentang baris berubah untuk `bukti` ulang serta token penting yang hilang atau bertambah (bukti `<<…>>`, penanda `{Q/H/P/A/E/X}`, `#E`, angka, dan syarat/qayd fikih seperti «إلا», «بشرط», «على الراجح»). `rakit` menyimpan salinan acuan otomatis di `mesin/_tmp/revisi/`.
- Perbaikan: pemeriksaan integritas struktur PDF lokal (`%%EOF`, peringatan perbaikan `pypdf`, dan kecocokan jumlah halaman `/Count` terhadap pohon halaman) kini memberi `perhatian` di `cek`, peringatan di `bukti`, dan peringatan saat `dirasat-pdf` menyimpan PDF bermasalah.
- Baru: connector `qaf` (qaf.ai, perlu akun gratis) di `.mcp.json` dan `opencode.json` untuk mencari nash menurut makna, termasuk pertanyaan berbahasa Inggris; lafaz dan halamannya tetap dipastikan lewat `shamela`.
- Perbaikan: rujukan berhuruf Latin di catatan kaki dan المصادر والمراجع dicetak kiri-ke-kanan dengan angka 0-9, jadi titik dan potongan judul tidak lagi berpindah tempat; nomor catatan kaki dan «انظر:» tetap Arab di kanan. المصادر kini mendahulukan rujukan Arab, lalu rujukan asing.
- Baru: `@fihris_ayat: titik` mencetak فهرس الآيات tanpa tabel: nama tiap surat tebal, lalu tiap ayat «﴿… n﴾» (nomor ayat bermotif seperti di mushaf, di dalam kurung) dengan titik-titik ke nomor halamannya. Bawaan tetap tabel.
- Performa: perintah rutin (`cek`, `bukti`, `tahap`, `tafsir`, `edisi`, `kitab`, dan `cari semua`) berjalan lebih cepat lewat pembacaan PDF per halaman, cache katalog dan indeks tafsir terverifikasi, pencarian biner katalog dan daftar isi, serta pemindaian pustaka lokal paralel tanpa mengubah hasil pemeriksaan.
- Perbaikan: `tahap` tetap baca-saja meski kutipan salah dan cache kitab belum ada. Cache katalog dengan data rusak dibaca ulang dari katalog asli.
- Perbaikan: pencocokan teks Arab menoleransi harakat bentuk sajian terpisah, varian huruf Persia/Urdu (`ۂ`/`ۍ`), dan harakat pada tanda takhrij/ayat/judul; judul kitab Shamela ber-span bersarang tetap terbaca utuh.
- Perbaikan: `cek` tidak lagi salah membaca tahun terbit di dekat nomor halaman, mendahulukan «مادة» eksplisit pada kamus, memisahkan klausa `<<luar>>` di catatan kaki majemuk, memeriksa cara menukil pada kutipan bersisipan catatan penjelas, dan melindungi berkas `<@berkas> - الخلاصات.pdf` dari tertimpa.
- Perbaikan: pembaca PDF `<<luar|berkas.pdf|hal>>` memulihkan baris Arab visual-terbalik sebelum normalisasi NFKC sehingga ligatur lam-alif tetap utuh; `dirasat-cek` mengenali peringatan Crossref (`expression-of-concern`, `withdrawal`) serta status `reinstatement` terbaru.
- Perbaikan: rumus LaTeX (`#E`/`{E:…}`) mendukung `\lim\limits`/`\nolimits`, `\left\|…\right\|`, `\tag{…}`/`\begin{…}` bersarang tanpa membalik rumus Arab, subskrip/superskrip pada `\overbrace`/`\underbrace`, serta gaya bersarang di `\text{…}`.
- Perbaikan: catatan kaki menjaga tebal (`**…**`), matan merah (`((…))`), dan ukuran nomor di tabel `#J`; `@sampul: jakarta` menata sel tabel sampul; `@templat` membaca kepala halaman dari section isi dan mengganti judul di atas 255 aksara; `cek`/`rakit` menangkap nomor halaman Hindi pada `@angka: latin` dengan `@nomor: abjad`/`mukadimah`; `pratinjau` berjalan baca-saja dan membersihkan folder sementara lama; CLI menolak nama perangkat Windows di `baru` dan bendera ganda di `--fasl`.
- Baru: `@tahun` menerima dua tahun hijriah satu tahun ajaran (mis. «١٤٤٨/١٤٤٩»), dicetak apa adanya dengan «هـ» di sampul.
- Perbaikan: baris معاني المفردات sesudah bait («الكلمة: معناها.») menempel satu sama lain dan ke syarahnya, jadi daftar مفردات tidak terpotong antarhalaman.
- Perbaikan: bait syair `#V` terakhir dari deretan bait menempel ke paragraf sesudahnya, jadi bait di baris akhir halaman tidak lagi terpisah dari syarahnya; deretan bait yang panjang tetap boleh terpotong antarhalaman.
- Perbaikan: catatan kaki gabungan beberapa kitab kini mengenali judul katalog yang ditempeli nisbah pengarang (mis. «الأعلام للزركلي» ditulis «الزركلي، الأعلام»), jadi halaman tiap kitab dicocokkan dengan buktinya sendiri.
- Baru: `@sampul: tengah` mencetak sampul model خطة dosen معهد العلوم الإسلامية والعربية في إندونيسيا: logo berwarna di tengah atas dengan rasio aslinya, lalu nama المعهد, `@qism`, judul, «إعداد الطالب/الطالبة», «إشراف», dan tahun, semuanya rata tengah; `@judul_sampul` menentukan tempat judul pindah baris di sampul (kata-katanya harus sama dengan `@judul`).
- Baru: `@judul_fasl: dua_baris` mencetak judul «#F الفصل الأول: المقدمة» dua baris di tengah («الفصل الأول» lalu «المقدمة»), sementara فهرس الموضوعات tetap satu baris; `@ihda: tengah` mencetak paragraf الإهداء rata tengah, tebal, berjarak, tanpa awal alinea menjorok.
- Baru: `@format: tatbiqi_16_berjarak` = `tatbiqi_16` dengan matan satu spasi dan celah 6 pt sesudah tiap paragraf, ±satu baris kosong (34 pt) sesudah judul #K/#F, dan celah 24 pt sebelum judul مبحث yang menyusul isi (kunci profil baru `jarak_sebelum_sub`).

## 14.0.0 — 2026-11-22

- Baru: `@ayat_pembuka: s:a` mencetak satu halaman ayat (rasm Utsmani, dengan «[السورة: a]») sesudah sampul, tanpa nomor halaman; `@maudhuat_letak: awal` menaruh فهرس الموضوعات di depan, sesudah الإهداء/الشكر dan tepat sebelum المقدمة; `@tanpa: anzhur` membuang «انظر:»/«ينظر:»/«راجع:» dari catatan kaki yang tercetak, sementara naskah tetap menulisnya untuk `cek`.
- `@tahun` kini menerima tahun hijriah dan masehi sekaligus («١٤٤٨ - ٢٠٢٦»), dicetak di sampul «١٤٤٨هـ – ٢٠٢٦م».
- Perbaikan: persamaan Arab baris sendiri (`#E`) yang lebar (terutama pecahan pada `@format: imam_ayat16`) kini memakai kolom rumus 84% (bukan 76%) dan otomatis diperkecil bertahap sampai muat satu baris, sehingga Word tidak melipatnya lalu membalik urutan huruf Arab di dalam pecahan; kalau tetap melebihi satu baris di 11 pt, `rakit` mencetak PERINGATAN.
- Perbaikan: `dirasat-cek` tidak lagi mencampur tahun di matan atau catatan kaki kitab lain ke pemeriksaan penelitian di baris yang sama, memisahkan dua penelitian yang dipisah «؛» dalam satu catatan kaki, menerima rujukan ulang «المرجع السابق»/«المصدر السابق», mengabaikan perintah LaTeX di dalam `{E:…}`, dan menerima baris `#R` berpenulis Arab dengan judul Inggris di dalam kurung.
- Perbaikan: pencocokan judul kitab di `pustaka`/`cek` kini mengenali judul katalog yang memakai kurung siku di bagian awal (mis. `[العِبَر و] ديوان المبتدأ…` ↔ `العبر وديوان المبتدأ…`), dan draf `#R` dari `pustaka` tidak lagi meninggalkan koma sebelum tanda tutup kurung sesudah tahun wafat dihapus (mis. `[الظاهري]`, bukan `[الظاهري،]`).
- `cek` kini memberi perhatian untuk kitab yang dirujuk di catatan kaki (bukti Shamela, Waqfeya, atau PDF `<<luar>>`) tetapi tidak ditulis di المصادر والمراجع (`#R`), dan menyuruh menjalankan `pustaka <folder>`; `@tanpa: pustaka` tidak dinilai.
- `rakit` dengan `@templat` mengganti penanda «عنوان البحث» di kepala halaman Word itu dengan judul bahts, dan memberi PERINGATAN kalau penanda itu masih tercetak.
- Perbaikan: sampul `@templat` yang meluap ke halaman kedua sesudah diisi tidak lagi kehilangan baris akhirnya (mis. «العام الجامعي») diam-diam: sampul dipotong di pemisah halaman Word itu, dan `rakit` memberi PERINGATAN kalau sampulnya lebih dari satu halaman.
- Pemeriksaan PDF sesudah `rakit` kini memperingatkan halaman sisa di المصادر/الفهارس: halaman tanpa judul berisi kurang dari 40 kata atau paling banyak 5 baris lanjutan tabel atau daftar (mis. فهرس الموضوعات yang meluap beberapa baris), dengan saran `@maudhuat: titik` atau `@fihris: sambung`.
- `AGENTS.md`: judul yang tidak diberikan dosen/خطة/pemakai ditanyakan, bukan dikarang; data sampul yang disalin `baru` dari bahts terakhir orang yang sama ditunjukkan ke pemakai untuk dipastikan, dan `@jenis` ditanyakan ulang; permintaan «jangan mirip bahts lain» dibedakan lewat خطة, isi, dan sumber, bukan `@format`/huruf/gaya.
- Perbaikan: `pustaka` tidak lagi mencetak gelar «د»/«أ د» tanpa titik, kurung kosong, atau tahun wafat muhaqqiq di draf `#R`, dan menilai edisi dari muhaqqiq, nama penerbit, nomor cetakan, serta tahun hijriah dan masehi (angka Latin atau ٠١٢٣, nama pengarang boleh lebih pendek), lalu menyebut bidang yang berbeda. `kartu` dan `cek` juga mengenali gelar «د» tanpa titik di depan nama.
- Perbaikan: `dirasat-cek` menerima rujukan ringkas kedua dan seterusnya (nama keluarga + judul pokok), menilai tiap catatan kaki sendiri kalau satu baris merujuk dua penelitian, dan tidak menyalahkan tahun naskah yang tercetak di kepala PDF penelitian itu walau katalog menulis tahun lain sampai dua tahun.
- Perintah baru `peta <folder>` (tanpa internet, tidak membebani `cek`) untuk melihat peta struktur/kata/catatan kaki, daftar sumber urut wafat dan inventaris kitab mazhab, busur argumen (`المقدمة` ↔ `الترجيح/الخلاف` ↔ `الخاتمة`), daftar `{H:…}`, dan seluruh baris `terima` di `riset.txt` dalam satu layar (didampingi panduan audit langkah 5 `dok/audit.md`).
- Perintah baru `edisi <judul|id|w…> [pengarang]` (tanpa internet) untuk menyatukan pencarian kandidat cetakan lintas katalog Shamela dan Waqfeya, memisahkan riwayat lain dan karya terkait, menjembatani judul alternatif (`=` / `المسمى` / kurung), serta meningkatkan ketepatan pencocokan kitab Shamela pada `waqfeya`.
- `rawi <id> <juz> <hal>` memperlihatkan posisi rawi yang nomornya kosong di indeks sanad Shamela.
- Perintah baru `pustaka <folder>` menyusun draf `#R` (المصادر والمراجع) siap tempel langsung dari `kartu` kitab lokal yang berbukti di catatan kaki (sesuai `@pustaka_gaya`, tanpa gelar, urut abjad). Perintah ini menunjukkan padanan data cetak dan judul yang masih perlu dicocokkan edisinya.
- Perintah baru `dirasat-cek <folder>` menunjukkan status DOI/nomor OpenAlex, pencabutan karya, dan petunjuk metadata per baris. DOI yang tidak tercatat di OpenAlex/Crossref diperiksa registrasinya di doi.org; `dirasat` juga menandai karya yang dicabut.
- Pembaca PDF penelitian (`<<luar|berkas.pdf|hal>>` di `cek` dan `bukti`) kini memulihkan baris PDF Arab yang tersimpan dalam urutan huruf visual terbalik serta ligatur Word yang pasti terbalik («هللا» → «الله»).
- Pesan perhatian `cek` kini selalu menyebut tindakannya (kutipan tanpa catatan kaki sendiri, nomor hadits yang lafaznya tidak cocok, judul tercetak sendirian), dan perhatian 8 kata serta المقدمة menyuruh `terima` untuk yang memang tidak dibereskan; kode kelima jenis perhatian itu ikut berubah, jadi baris `terima` lamanya perlu ditulis ulang dengan kode barunya.
- Perbaikan: PDF bahts tanpa المصادر dan فهرس (mis. `@tanpa: …, pustaka` dan tanpa #R) tidak lagi berakhir dengan halaman kosong bernomor saat baris terakhirnya tepat di tepi bawah halaman.
- `dirasat` kini mendukung saringan tanggal (`--dari`, `--sampai`), bahasa (`--bahasa`), dan perankingan ulang kolam relevan (`--urut terbaru|terlama|dikutip`) di OpenAlex maupun DOAJ, mencetak jilid/nomor/halaman jurnal, menggabungkan duplikat judul lintas sumber, serta menerima nomor `W…` atau DOI langsung untuk melihat rincian dan ringkasan utuh satu penelitian.
- `dirasat-pdf` kini menerima nomor `W…` maupun DOI dan otomatis mencoba tautan PDF akses terbuka karya itu bila salinan OpenAlex tidak tersedia atau tanpa kunci; kalau semuanya gagal, alasan tiap tempat disebut.
- `bukti <folder>` kini mencetak juga cuplikan teks halaman PDF penelitian `<<luar|berkas.pdf|hal>>` (bukan hanya kitab Shamela dan Waqfeya) untuk pemeriksa langkah 5.
- Pemeriksaan PDF sesudah `rakit` kini memperingatkan halaman kosong dan teks/rumus yang meluap mendekati tepi kertas.

## 13.1.0 — 2026-11-20

- Huruf Latin di tengah teks Arab (paragraf, tabel, catatan kaki, المصادر) dicetak Times New Roman dengan ukuran sebanding (matan 18 → 12, catatan kaki 14 → 10), tidak lagi dengan glyph Latin huruf Arab yang lebar dan seukuran teks Arabnya.

## 13.0.0 — 2026-11-20

- `ekspor` sekarang menulis `.txt` (UTF-8), bukan `.docx`: satu paragraf satu baris, judul kitab `#` dan judul bab `##` ke bawah, penanda juz/halaman di baris sendiri, حاشية di bawah garis pemisah. Isinya sekarang urut kitab juga di kitab yang berkas unduhannya tidak urut (mis. صحيح البخاري).
- Rumus LaTeX di naskah: `#E <latex>` (baris sendiri; `\tag{1}` = nomor persamaan di tepi kiri) dan `{E:<latex>}` (sebaris, juga di tabel `#J` dan catatan kaki) dirakit jadi persamaan Word asli tanpa TeX. Rumus tanpa huruf Latin (nama Arab, angka) dicetak kanan-ke-kiri; sintaks yang rusak = `GAGAL` di `cek`.
- Perintah baru `pratinjau <folder> [halaman]`: halaman PDF yang terakhir dirakit (juga potongan `--fasl`) jadi gambar PNG grid 2×2 atau satu halaman penuh di TEMP, untuk memeriksa tata letak.
- `cek` memberi perhatian `sub-bagian tunggal` bila satu `#B` sendirian di bawah `#F` atau satu `#M` sendirian di bawah `#B` (تمهيد/مدخل tidak dihitung; `@bentuk: kitab` tidak dinilai).
- `AGENTS.md`: tabel pilih alat mencakup alat tanpa internet, `waqfeya`, `dirasat`, rumus, diagram, grafik, dan `pratinjau`; pemeriksa langkah 5 menilai isi dan tata letak sebagai dua fokus.

## 12.0.0 — 2026-11-20

- `@malahiq: akhir` tanpa `#R` (`@tanpa: pustaka` atau `@bentuk: kitab`) kini GAGAL di `cek`: الملاحق dicetak sesudah المصادر, jadi tanpa المصادر barisnya tidak berefek. Hapus `@malahiq: akhir` atau tulis `#R`.
- Catatan kaki di dalam tabel `#J` tidak lagi menjatuhkan Word saat `rakit`.
- `rakit --fasl n` untuk potongan sesudah yang pertama kini ikut menghasilkan `<@berkas> - الخلاصات.pdf` kalau potongannya memuat `{X}`.
- `@rujukan_ayat: matan` (juga lewat `@model: jakarta`) kini berlaku di dalam tabel `#J`, dan `bukti` tidak lagi menyebut paragraf ayatnya «tanpa catatan kaki».
- `@logo: berwarna` dengan `@sampul: QISM` (huruf besar) tidak lagi GAGAL.
- `keluaran_saya.txt` yang kosong tidak lagi menyalin PDF ke folder kerja; PDF الخلاصات lama yang sedang terbuka tidak lagi membuat hasil rakit tercampur dengan versi sebelumnya.
- Bendera yang ditulis dua kali (`--jejak --jejak`) dan `cari w… --potongan` kini ditolak dengan pesan yang jelas; `periksa` menyebut huruf judul tiap profil `@format`; gambar JPEG berbyte pengisi terbaca ukurannya.
- Susunan kode mesin dirapikan (keputusan cetak ditulis sekali di Python, satu tabel perintah, bukti dan catatan kaki bertipe); keluaran `cek` untuk naskah yang ada tidak berubah. Letak kode yang baru: AGENTS.md «Untuk yang mengubah mesin».
- Kunci baru `@logo: berwarna`: sampul bawaan (قسم الشريعة) tetap seperti biasa, hanya logonya diganti logo جامعة الإمام berwarna seperti di sampul jakarta.
- Connector baru `qurangallery` (tanpa akun) di `.mcp.json` dan `opencode.json`: seluruh Shamela dengan nomor kitab yang sama, dipakai saat kuota `shamela` habis, layanannya mati, atau `shamela_verify_quote` tidak menemukan kutipan. AGENTS.md kini memuat tabel «butuh apa → alat mana».
- Perintah baru `ekspor <id|w…> [--ke <folder>]`: satu kitab Shamela atau Waqfeya jadi satu .docx yang rapi dibuka di Word (kanan-ke-kiri, judul bab di Navigation Pane, penanda juz/halaman, حاشية sesudah halamannya, lambang ﵁ dan sejenisnya ditulis kalimatnya); bawaan ke folder Downloads. Judul beberapa baris tetap utuh, tanda perbandingan tetap terbaca, dan angka serta aksara lain dalam OCR dipertahankan.
- `#L **Abstract**` yang ditulis sesudah isi (mis. الملخص Arab) kini mulai halaman baru, jadi الملخص dan Abstract tidak tercetak sehalaman; langsung di bawah judul `#K` tetap sehalaman dengan judulnya.
- README utama kini berbahasa Inggris (`README.md`); versi Indonesia pindah ke `README.id.md`. Ketiga README dibuka dengan satu kalimat tentang mesin ini, tabel ringkas, perintah mulai, dan bagian «Batasan».
- `bukti` mencetak paragraf matan tiap catatan kaki berbukti Shamela/Waqfeya beserta isi catatan kaki utuh, supaya pemeriksa dapat membandingkan parafrase dan syaratnya dengan sumber, termasuk bila catatan penjelasan berada di tengah kutipan.
- Pemeriksa langkah 5 kini menyertakan bukti di tiap temuan (perintah yang dijalankan, potongan keluarannya, aturan yang dilanggar); temuan yang tidak terbukti saat dijalankan ulang dibuang dan disebut di laporan akhir.

## 11.0.0 — 2026-11-15

- Kurung siku di dalam catatan kaki («[هكذا]», kata pembetul di kutipan) berpasangan dan tidak menutup catatan kakinya, jadi sisa catatan kaki tidak tercetak di matan; kurung siku yang tidak ditutup di dalam catatan kaki = `GAGAL`.
- Sampul dari `@templat` kini berkertas A4 seperti halaman isi walau Word mahasiswa memakai Letter; bidang teks dan letak gambar sampulnya tetap, jadi PDF tidak lagi bercampur dua ukuran kertas.
- `rakit` memberi PERINGATAN kalau halaman-halaman PDF hasilnya tidak berukuran kertas sama.
- Langkah riset baru di `riset.txt`: `cari <istilah> | <catatan>` mencatat istilah kunci tiap مبحث yang sudah dicari di connector `shamela`. Tiap مبحث (bahts berفصل atau tanpa #F: tiap #B, ditambah #F tanpa #B seperti التمهيد; bahts tanpa فصل: tiap #F) yang belum punya baris `cari` berisi istilah yang tertulis di judul atau matannya jadi perhatian `cek` yang tidak bisa diterima; langkah yang tidak bisa dijalankan ditulis `belum cari <istilah> | <alasan>`. Bahts lama akan mendapat perhatian ini sampai barisnya ditambah.
- Tanda baru `{M:nama}` untuk فهرس الفرق والمذاهب (sama dengan `{N:}` untuk فهرس الأعلام): tidak tercetak, dan `rakit` mencetak فهرس itu sesudah فهرس الأعلام; `@tanpa: firaq` membuangnya.
- Tanda baru `{X}` di awal paragraf خلاصة: tidak tercetak, dan `rakit` kini membuat juga `<@berkas> - الخلاصات.pdf` yang hanya berisi halaman-halaman ber-khulasah, dengan paragraf khulasahnya distabilo kuning; `.docx` dan PDF utama tetap tanpa stabilo. `{X}` di tengah paragraf atau di catatan kaki = `GAGAL`.
- Perakit hanya membersihkan proses Word yang identitasnya cocok dengan jendela Word miliknya; proses Word aplikasi lain dan nomor proses yang sudah dipakai ulang tidak disentuh.
- `diagram` mempertahankan PNG lama kalau perender gagal atau melewati batas waktu, lalu tetap mencoba diagram berikutnya.
- `cek` memberi perhatian kalau `riset.txt` tidak bisa dibaca sebagai UTF-8, termasuk pada `@bentuk: kitab`.
- Sesudah pembaruan ini tiap kitab yang sudah diunduh membangun ulang indeks pencariannya sekali (beberapa detik untuk kitab besar); indeks yang rusak kini dikenali dan dibangun ulang, bukan dipakai.
- Pemeriksaan ayat memakai pustaka `rapidfuzz` yang tercantum di `requirements.txt`; `periksa` menilainya sebagai kebutuhan `cek`.
- `cek` tidak lagi menolak ayat yang dikutip kitab dengan ejaan imla'i persis: ayat yang memuat «سبحانه وتعالى»، «رضي الله عنهم»، atau «سيرحمهم الله» (mis. 16:1, 39:67, 98:8) tidak lagi `GAGAL` «ayat yang tercetak … tidak sama», dan ayat berlafaz «الليل»، «اللاتي»، «اللائي» tidak lagi diberi perhatian «salah ketik?».
- `rawi <id> <juz> <hal>` kini mencetak juga ±800 sanad صحيح البخاري yang dulu terlewat (mis. ٢٨٠٤ يحيى بن بكير عن الليث di ج4 ص19, dan atsar seperti كتاب عمر بن عبد العزيز di ج1 ص31) sebagai rantai lengkap, bukan sekadar daftar rawi «di luar data sanad Shamela».
- Perintah baru tanpa internet: `akar <id> "<akar>"` mencetak bentuk kata berakar itu di satu kitab beserta jumlahnya, dikelompokkan seperti `cari` mencocokkan kata (mis. akar شفع di المغني: kelompok «شفيع» 325×, di antaranya «الشفيع» 244×، lalu «المشفوع»، «الشفعاء»), dengan perintah `cari` untuk tiap kelompok; kata yang di kamus juga berakar lain ditandai «[juga akar …]». Datanya kamus akar Shamela; `siapkan` kini mengunduh ±19 MB tabel layanan.

## 10.0.0 — 2026-11-14

- Jadi `GAGAL`: takhrij di luar Shahihain yang tidak menulis derajat hadits (tulis derajatnya, atau «ولم أقف على حكم …»), dan baris kembar di المصادر والمراجع.
- Perhatian `cek` kini wajib ditangani: tiap perhatian dicetak dengan kode, lalu dibereskan di naskah atau diterima dengan `terima <kode> <alasan>` di `riset.txt` (perhatian `riset.txt` sendiri tidak bisa diterima). `tahap` baru mencetak `NASKAH=LOLOS` dan menyuruh ke pemeriksa sesudah semuanya ditangani, dan `rakit` mencetak «BELUM SELESAI» selama masih ada; perhatian yang diterima didaftar terpisah beserta alasannya.
- `cek` menolak nama hasil perangkat Windows (`NUL`, `CON`, `COM1`, dan yang sejenis) serta karakter kontrol pada `@berkas`, termasuk nama bawaan dari folder bahts.
- Gambar `#G` PNG/JPEG yang terpotong atau berdimensi nol ditolak `cek` sebelum Word dipanggil.
- Kitab yang tidak ada di Shamela bisa diambil dari Waqfeya (±10.000 kitab scan cetakan + OCR): `waqfeya "<judul>"`, `ambil w<nomor>`, `kartu`/`cari`/`halaman w<nomor>` (scan halaman jadi PDF, atau PNG kalau `pymupdf` terpasang); `ambil w…` yang terputus dilanjutkan dengan menjalankannya lagi. Bukti `<<w…|berkas|hal>>`: `cek` hanya menjaga kitab, halaman, dan kutipan yang jelas ada di halaman lain; lafaznya dibaca pemeriksa di scan, karena OCR bisa salah huruf.
- Perintah baru tanpa internet dan tanpa kuota: `tafsir <surat:ayat>` menunjuk kitab tafsir yang menafsirkan ayat itu (14 kitab, mis. الطبري، زاد المسير، ابن كثير) beserta juz/halaman cetaknya; `takhrij <id> <juz> <hal>` menunjuk hadits di halaman itu di 8 kitab hadits (البخاري، مسلم، أبو داود، الترمذي، النسائي، الموطأ، الطيالسي، ابن الجارود) beserta nomor dan juz/halamannya; edisi lain kitab itu (mis. صحيح مسلم ت عبد الباقي) dijembatani lewat nomor hadits. Datanya indeks layanan Shamela sendiri, diunduh `siapkan`.
- Perintah baru tanpa internet: `rawi <id> <juz> <hal>` mencetak sanad tiap hadits di halaman itu berurutan dari pengarang, lalu rutbah ringkas tiap rawi (ابن حجر، الذهبي، wafat); `rawi <nomor>` mencetak ucapan جرح وتعديل rawi itu dan tempat lafaznya di edisi lokal kitab rijalnya (dicari ulang, karena juz/halaman di data Shamela sering dari edisi lain; hanya ditunjuk kalau letaknya di tarjamah rawi itu); `rawi "<nama>"` mencari nomor rawi. `siapkan` kini mengunduh ±8,6 MB tabel layanan.
- Gambar di naskah: `#G berkas.png | keterangan` mencetak PNG/JPG dari folder bahts di tengah halaman, dikecilkan agar muat, dengan keterangan di bawahnya. Diagram Mermaid (`<nama>.mmd`) dijadikan PNG dengan perintah baru `diagram <folder>` (butuh Node.js + Chrome/Edge); `cek` dan `rakit` tetap tanpa internet.
- `@malahiq: akhir` mencetak bagian `#K الملاحق` sesudah المصادر والمراجع dan sebelum فهرس; halamannya tidak masuk `HALAMAN_ISI`.
- `cek --jejak`: kutipan yang tiap potongannya kena salah ketik kini tetap mendapat «Paling mirip» di kitab yang dirujuk (pustaka `rapidfuzz`; belum terpasang → `periksa` menyebut perintahnya, dan petunjuk ini saja yang dilewati).
- Rentang ayat `tafsir` yang tidak ada dan rentang `takhrij` berlebih ditolak sebelum diperluas, termasuk angka yang sangat besar.
- `rakit` tidak lagi gagal («Specified cast is not valid») pada tabel `#J` empat kolom atau lebih.
- Isi sel tabel `#J` kini rata kanan; dulu tercetak rata kiri. Rakit ulang bahts bertabel untuk mendapat PDF yang benar.

## 9.3.0 — 2026-11-13

- `#L` (Abstract bahasa Inggris) dicetak Times New Roman 12, judulnya 14; dulu sebesar matan Arab (18 di `imam`) sehingga Abstract satu halaman luber ke halaman berikutnya. Profil bisa mengubahnya lewat kunci `latin` di `mesin/format.json`.
- `tahap`: naskah yang berubah hanya di yang tidak tercetak (mis. `@minimal_halaman`, baris kosong) tidak membuat PDF USANG: laporan `rakit` kini mencatat `CETAK_SHA256`, jadi tidak perlu rakit ulang. Laporan lama tanpa sidik itu tetap dinilai dari naskah.
- Jumlah halaman dinilai: seluruh PDF kurang dari 25 halaman = perhatian `cek` (perkiraan) dan PERINGATAN sesudah `rakit`; potongan `--fasl` dan `@bentuk: kitab` tidak dinilai. Batas dosen: `@minimal_halaman: n`; `0` = tidak dinilai; kosong atau bukan bilangan = GAGAL.
- Jumlah kitab di المصادر dinilai hanya kalau dosen menulis batasnya: `@minimal_kitab: n`; kosong = GAGAL. Baris `#R` kembar dihitung sekali. Mushaf ditulis «القران الكريم»/«المصحف الشريف» tetap bukan kitab; kitab berjudul «القرآن…» (mis. «القرآن والسنة…») kini dihitung dan diurutkan seperti kitab lain.
- `cek` menjaga cara menukil (أبو سليمان ص112-114، 123، 173): perhatian untuk 8 kata atau lebih yang sama persis dengan kitab di luar tanda petik, nukilan makna tanpa «انظر:», kutipan lafaz yang dirujuk «انظر:», dan kutipan lebih dari 60 kata. Naskah lama bisa mendapat perhatian baru (bukan GAGAL).
- `rakit` lebih cepat ±18% (BarisPendek dan putaran rujukan halaman); PDF sama persis.
- Tabel di isi bahts: `#J sel | sel | sel` (baris pertama = kepala tabel). Baris `#J` dengan satu sel, sel kosong, atau jumlah sel berbeda dari baris sebelumnya di tabel itu = GAGAL.
- `bukti` mencetak tiap paragraf isi tanpa catatan kaki; pemeriksa langkah 5 wajib menilainya.
- Agent wajib membaca seluruh bab sebelum mengutip satu halaman kitab.
- README berbahasa Arab (`README.ar.md`), README ditulis ulang untuk agent; Command Code bisa memakai connector `shamela`.

## 9.2.1 — 2026-11-11

- AGENTS.md: tujuh cara menukil menurut أبو سليمان dengan urutan pemakaiannya. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v9.2.1)

## 9.2.0 — 2026-11-10

- Baru: فهرس الأعلام (`{N:nama}`), `tahap <folder>`, `@qism`, `@format: tatbiqi_16`, `@basmalah: ya`; standar أبو سليمان untuk الدراسات السابقة, rujukan pertama, pemisah sumber, gelar, المقدمة, dan الخاتمة (semua perhatian). Perbaikan rakit (`.rakit-*`, `{P:}`, nomor catatan kaki ulang). [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v9.2.0)

## 9.1.0 — 2026-11-07

- Baru: kaidah أبو سليمان di `cek`, perhatian «standar sumber», `@rujukan_ayat: matan`, tata letak per bagian (`@kepala`, `@fihris_*`, dll.); logo sampul jakarta tidak gepeng. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v9.1.0)

## 9.0.0 — 2026-11-05

- **Naskah lama bisa GAGAL** (ayat diketik tanpa `{Q:}`, juz/halaman tercetak). Baru: `bukti`, `rakit --fasl`, `@catatan_kaki`, `@spasi`, `@nomor: mukadimah`, profil `tatbiqi_15`/`tatbiqi_mulakhas`, `#L **Abstract**`; derajat hadits di takhrij dicek; perkiraan halaman seluruh PDF. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v9.0.0)

## 8.0.0 — 2026-11-04

- Lisensi kode MIT → AGPLv3 atau sesudahnya; `riset.txt` mencatat langkah riset connector. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v8.0.0)

## 7.0.0 — 2026-11-03

- `cek`/`cari` jauh lebih cepat dan hemat memori; `rakit` antre; `halaman` membaca rentang; `temukan --mazhab`. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v7.0.0)

## 6.2.0 — 2026-11-02

- `#V` bait syair, `@nomor: abjad`, `@format: tatbiqi`, `@pustaka: akhir`, `bahts/<orang>/<topik>`, `keluaran_saya.txt`. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v6.2.0)

## 6.1.0 — 2026-10-31

- `cek --jejak`; sampul bawaan model قسم الشريعة; kunci OpenAlex wajib untuk الدراسات السابقة. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v6.1.0)

## 6.0.0 — 2026-10-31

- `cek` lebih ketat (nomor takhrij, `@kunci` tidak dikenal, `#H`); sampul `@sampul: qism`; profil `imam_ayat16_bersambung`. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v6.0.0)

## 5.2.0 — 2026-10-29

- Connector `shamela` wajib; `@templat`, `@halaman_baru`; perapatan baris pendek. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v5.2.0)

## 5.1.0 — 2026-10-27

- `<<luar|berkas.pdf|hal>>`, `ambil <folder>`, `@angka_ayat: latin`. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v5.1.0)

## 5.0.0 — 2026-10-18

- `cek` lebih ketat mencocokkan kata, angka, ayat, dan juz/halaman tercetak. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v5.0.0)

## 4.0.1 — 2026-10-18

- `cek` dan `rakit` lebih cepat. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v4.0.1)

## 4.0.0 — 2026-10-17

- `scan`, OpenCode, `@bentuk: kitab`, `#T`, `((…))`, `@rumuz`, `@warna`. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v4.0.0)

## 3.1.0 — 2026-10-15

- Angka PDF seragam ٠١٢٣; teks Arab PDF benar saat disalin. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v3.1.0)

## 3.0.0 — 2026-10-15

- `cek` menutup celah makna terbalik dan menyebut barisnya; tes di Windows dan Ubuntu. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v3.0.0)

## 2.1.0 — 2026-10-15

- `<<luar>>`, `@tanpa: pustaka`, baris `perhatian`. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v2.1.0)

## 0.2.4 — 2026-10-10

- Juz `-` untuk kitab satu jilid bernama bagian. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v0.2.4)

## 0.2.3 — 2026-10-10

- Kunci OpenAlex dari `OPENALEX_API_KEY`. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v0.2.3)

## 0.2.2 — 2026-10-10

- `cek` lebih cepat dan memeriksa seluruh kutipan terakhir. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v0.2.2)

## 0.2.1 — 2026-10-10

- `cek` menolak bukti tanpa juz dan `<<...>>` di luar catatan kaki. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v0.2.1)

## 0.2.0 — 2026-10-10

- `dirasat` mencari menurut makna; `dirasat-pdf`. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v0.2.0)

## 0.1.0 — 2026-10-10

- `temukan "<frasa>"`: mencari frasa di isi semua kitab Shamela (lewat turath.io, tanpa akun), termasuk kitab yang belum diunduh; hasilnya nomor kitab untuk `ambil` dan juz/halaman.
- `hadits "<طرف>"`: penunjuk takhrij dari «المنصة الحديثية»: kitab, كتاب/باب, nomor, juz/halaman, dan hukum ulama beserta kitabnya. Isinya tetap dibaca di kitabnya sendiri.
- `cek` punya baris `perhatian` untuk yang lolos tetapi harus dilihat: bukti yang hanya ada di حاشية المحقق, dan kitab yang nomor halamannya buatan Shamela («مرقم آليا»).
- `cek`: petunjuk «ketemu di ج… ص…» sekarang juga mencari di حاشية dan menyebut halaman tepatnya.
- `dirasat` mencari di dua katalog (OpenAlex dan DOAJ) dan menerima kunci OpenAlex gratis di `kunci_openalex.txt`; satu katalog mati tidak menghentikan yang lain.
- Perbaikan: ayat 95:1 dan 97:1 tercetak dengan basmalah di depannya, dan `{Q:95:1:i-j}` / `{Q:97:1:i-j}` bergeser empat kata. Naskah yang memakai nomor kata di dua ayat itu perlu disesuaikan.
- `.mcp.json` mendaftarkan connector `turath` (pilihan, tanpa akun).

## 0.0.2 — 2026-10-09

- `@tanpa`, `HALAMAN_ISI`, bagian «Pemakai baru». [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v0.0.2)

## 0.0.1 — 2026-10-09

- `siapkan`, `baru`, `cek`, `rakit`, perpustakaan Shamela lokal, `dirasat`. [Rincian](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v0.0.1)
