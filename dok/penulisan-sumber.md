# Standar sumber dan aturan penulisan

Lanjutan `AGENTS.md` bagian «Standar sumber & larangan mutlak». Aturan sintaks (`{Q:}`, `{A:}`, `{P:}`, `#Q`, `<<…>>`, `بتصرف`, kamus, pemisah `؛`, data cetak pertama, batas 8/60 kata, derajat hadits di luar Shahihain, kata ganti penulis, label الدراسات السابقة) sudah dijaga `cek` dan dirinci di `python mesin/bahts.py tanda` — berkas ini memuat standar ilmiah dan penilaian yang tidak bisa diputuskan mesin.

## Standar sumber (selalu yang tertinggi)

Berlandaskan عبد الوهاب أبو سليمان، «كتابة البحث العلمي صياغة جديدة» (Shamela 8350، ط6، 1416هـ; semua rujukan «ص…» mengikuti cetakan ini):
- **المصدر الأساسي** = sumber tertua tentang suatu bahasan (karya ulama sendiri untuk pendapatnya; syarah/hasyiah/ringkasan = sekunder, ص70-71). Buku modern tentang masalah klasik dipakai استئناسًا saja kecuali untuk mendiskusikan/mengkritik gagasannya (ص72; repo memberlakukannya ke semua jenjang bahts).
- Bila ada beberapa sumber, pakai yang tertua dan urutkan dari pengarang yang paling dulu wafat (ص73). Pakai yang lebih baru hanya bila yang lama hilang, manuskrip tak terjangkau, atau memuat tambahan penting.

| Klaim | Sumber utama | Perantara (hanya bila asal tak bisa didapat) |
|---|---|---|
| Pendapat mazhab | Kitab mu'tamad mazhab itu (`dok/mutamad.md`) | Kitab mazhab lain, fiqh muqaran, ensiklopedi |
| Ijmak, ittifaq, jumhur | Penukil tertua dengan menyebut namanya | Kitab modern |
| Ucapan seorang ulama | Kitab ulama itu sendiri | Kitab penukilnya |
| Hadits | Kitab asal (`أخرجه …`) + derajat dari muhaddits | Kitab takhrij hanya untuk derajat |
| Tafsir ayat | Kitab tafsir | — |
| Makna kata | معاجم اللغة | — |
| Masalah kontemporer | Keputusan المجامع/هيئة asli, penelitian primer | — |

Menukil lewat perantara wajib ditandai «مقتبس من …» atau «نقلا عن …» beserta nama sumber asalnya (ص162-163) dan disebut di laporan akhir; menulisnya tanpa mencari ke kitab asal dulu tetap jadi temuan pemeriksa langkah 5.

## Aturan penulisan

- **Dilarang mengarang:** nomor halaman, lafaz, penisbatan pendapat, dan derajat hadits wajib terbaca di sumber lokal (Waqfeya: dari scan, bukan OCR). Data `hadits` hanya penunjuk jalan (juz/halaman layanan bisa beda edisi; buka «edisi lokal»). Yang tidak ditemukan → jangan ditulis, atau nyatakan terus terang («ولم أقف على حكم …» / «belum dicek») di laporan akhir.
- **Rujukan dan catatan kaki:** rujukan pertama kitab non-hadits memuat data lengkap dari `kartu` tanpa gelar (data tak ada ditulis «د.ط/د.م/د.ن/د.ت», ص85-86، 175-176); rujukan berikutnya ringkas (`judul، pengarang، juz/hal.`, ص170). «المصدر نفسه» hanya untuk sumber catatan kaki tepat sebelumnya (ص170-172). Kutipan dari مقدمة التحقيق dinisbatkan ke muhaqqiq-nya; karya lembaga memakai nama lembaganya; keputusan resmi memuat lembaga, judul, nomor قرار, daurah/pasal, tahun (ص96-97); risalah memuat peneliti, judul, jenjang, jurusan, fakultas, kampus, negara, tahun (ص99). ترجمة الأعلام, definisi tambahan, dan komentar sampingan ditaruh di catatan kaki, bukan memotong alur matan (ص124-125).
- **Khilaf:** cari di kitab mu'tamad tiap mazhab (`dok/mutamad.md`), bukan satu-dua saja. Buka tiap masalah dengan gambaran masalah (صورة المسألة، تحرير محل النزاع) sebelum pendapat pertama (ص189). Susun **per pendapat**, bukan per mazhab («القول الأول: … وبه قال الشافعية والحنابلة»), diikuti dalilnya; tutup dengan المناقشة lalu الترجيح (sikap penulis, ص49-50). Mazhab yang hanya ditemukan lewat perantara atau tidak ditemukan disebut di laporan akhir.
- **Cara menukil (bawaan parafrase):** tubuh bahts ditulis dengan gaya penulis sendiri (ص31، 123). Kutip utuh (cara 1: نقل النص كاملًا, ص112-113) **hanya** untuk: (a) Al-Quran & hadits, (b) ungkapan penting (definisi istilah, nash pokok khilaf), (c) ungkapan yang sangat tepat, (d) makna yang rawan bergeser, (e) kalimat yang dibantah, ditambah lafaz kunci bila maknanya bergantung pada lafaz. Syarat dan pengecualian wajib ikut dalam potongan (ص113، 174).
  - **إعادة الصياغة / التلخيص / الاختصار:** baca lalu tulis ulang dengan gaya sendiri; sekadar mengganti satu-dua kata pengarang **bukan** parafrase (ص113) — tulis ulang sungguhan atau beri tanda petik. Cocokkan kembali ke sumber asalnya agar makna, syarat, dan pengecualian tidak bergeser (ص114). Bukti `<<sid|juz|hal|potongan>>` harus memuat potongan inti gagasan yang dirujuk, bukan sembarang kata di halaman itu.
  - **الشرح والتحليل:** pisahkan analisis penulis dengan penanda jelas («ويتبين من هذا النص…», ص173).
  - **«بتصرف»:** hanya untuk perubahan 1–2 kata penghubung pada kutipan bertanda petik (bukan Al-Quran/hadits, bukan pengganti parafrase).
  - Bila dosen meminta «parafrase semua», cara 1 tetap dikutip utuh (minimal ayat, hadits, definisi, dan kalimat yang dibantah) dan disebut di laporan akhir.
- **الدراسات السابقة:** `#S` di المقدمة, urut dari yang terlama, dikelompokkan/disintesis kritis (bukan daftar ringkasan terpisah), ditutup «الإضافة العلمية». Tiap penelitian satu paragraf: data lengkap (juga masuk `#R`), isi/temuan pokok (1–2 kalimat), «وجه الاتفاق:», «وجه الاختلاف:», dan «التقويم:» (kekuatan, kekurangan/celah, posisi bahts ini). بحث صفي: ringkas ±1 halaman (2–4 penelitian, 2–3 baris tiap penelitian); رسالة/بحث تكميلي: penuh. Wajib membaca PDF penuh (`dirasat-pdf`, bukti `<<luar|berkas.pdf|hal>>`), bukan abstrak saja; bila PDF tak bisa didapat, tulis «اطلعت على ملخصه» di catatan kaki dan sebut di laporan akhir. Waspadai peringatan `dirasat` «hanya MIRIP MAKNANYA» (baca judul & abstrak dulu) dan pastikan kutipan/angka PDF dicocokkan langsung pada halaman PDF-nya.
