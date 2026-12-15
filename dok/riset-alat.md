# Riset bahan, urutan alat, dan jebakan connector

Lanjutan `AGENTS.md` bagian «Alur kerja» langkah 2. Daftar perintah CLI lengkap ada di `python mesin/bahts.py`, format baris `riset.txt` di `python mesin/bahts.py tanda` (`dok/tanda.md`) dan `mesin/riset_baru.txt`.

## Urutan pilih alat

1. **Connector `shamela` (wajib)** untuk kajian syar'i/turats dan istilah kunci tiap مبحث (sekalipun kitab lokal terasa cukup). Semua connector hanya penunjuk jalan: kitab tetap di-`ambil` lokal dan kutipan wajib lolos `cek`. Cari alat connector dulu lewat pencari alat agent (awalan nama bisa berbeda di tiap gateway).
2. **Cadangan saat `shamela` mati/habis kuota:** `qurangallery` → `turath`.
3. **`qaf`** untuk mencari kitab berdasarkan **makna** saat lafaz kitab belum diketahui (Arab/Inggris), lalu verifikasi kutipan dan halaman cetak di `shamela` (`shamela_verify_quote`) sebelum `ambil`.
4. **Connector khusus:** `hadithunlocked` (`search_hadith`) untuk takhrij hadits, `tafsir` (`fetch_tafsir`) untuk tafsir ayat, `quran` (`search_quran`) untuk pencarian ayat.
5. **Jurnal, tesis, dan kitab PDF di luar Shamela:** untuk kitab Wakaf/PDF di luar Shamela, cari lewat connector **`aljam3`** (`search`/`list_books`/`get_page`, mencakup 3 perpustakaan: `المكتبة الشاملة الوقفية`, `المكتبة الوقفية`, dan `مكتبة المسجد النبوي`, serta menyertakan tautan `pdf_url` langsung); untuk jurnal/tesis, cari lewat pencarian web (mis. Exa / OpenAlex / archive.org). Unduh PDF-nya ke folder bahts (mis. `alat__unduh`), lalu rujuk dengan `<<luar|berkas.pdf|hal>>` — halaman PDF scan otomatis dibaca lewat OCR luring `waraqa` bila terpasang di `PATH` (di-cache di disk; batas 10 halaman per rentang sitasi; matikan dengan `BAHTS_TANPA_OCR=1`). مبحث kontemporer tetap dicek dulu istilah kuncinya di `shamela` (dicatat apa adanya di `riset.txt`).
6. **Dars, syarah lisan, dan fatwa ulama:** untuk mencari penjelasan lisan, syarah audio/video, atau fatwa ulama (terutama nawazil kontemporer), pakai connector **`faqieh`** (`search`, `list_speakers`, `get_transcript`, `list_transcripts`, mencakup 900 ribu+ rekaman dari 200+ ulama beserta tautan ber-penanda waktu dan unduhan transkrip `txt`/`srt`/`pdf`). `faqieh` bukan pengganti `shamela` atau `aljam3` untuk kitab cetak dan bukan dasar kutipan harfiah tanpa verifikasi kitab/rekaman.

## Langkah wajib `riset.txt` dan konflik sumber

- Catat segera begitu dijalankan (jangan tulis untuk langkah yang tidak dijalankan): `takhrij8 <kunci>`, `tafsir <s:a>`, `khilaf <istilah>`, `cari <istilah> | <catatan>`. Pakai istilah spesifik (bukan kata umum seperti «الله»). Bila layanan mati/kuota habis → `belum <langkah> <objek> <alasan>` lalu sebut di laporan akhir.
- **Sumber saling berbeda (`bentrok`):** jangan memilih salah satu diam-diam. Catat `bentrok <istilah> | <sumber1> <sumber2>`, tulis paragraf yang memuat istilah itu beserta bukti `<<…>>` tiap sumber dan tarjihnya (atau nyatakan belum bisa ditarjih). Hapus barisnya bila setelah membaca bab ternyata tidak bentrok.
- Laporan akhir wajib menyebut alat pencari yang dipakai/tidak dipakai, bagian yang memakai cadangan `qurangallery`/`turath`, dan `NASKAH_SHA256` dari `cek`.

## Konteks = bab

Sebelum mengutip atau menisbatkan pendapat dari satu halaman, baca seluruh bab-nya sekali untuk memastikan siapa pembicaranya, syarat/pengecualiannya, dan pendapat lawan yang dibantah:
1. Kitab sudah di-`ambil` → baca rentang halaman bab dengan `halaman <id> <juz> <a-b>` (maks 20 halaman/panggilan).
2. Belum di-`ambil` → `shamela_get_toc` (`containing_page_id`) → `shamela_get_book_section` (`title_id`) → `shamela_get_pages_range` sampai `end_page_id` (`has_more` tetap true sesudah bab habis).

### Putaran lanjutan kasus khusus (sebelum menulis `naskah.txt`)

Sesudah riset putaran pertama selesai, periksa lagi syarat, pengecualian (`إلا`, `ما لم`), dan kasus pinggiran (*far'* langka) yang muncul di bab yang baru dibaca. Bila ada kasus khusus yang belum terjawab atau baru muncul di satu mazhab, jalankan satu putaran pencarian lanjutan khusus sebelum mulai menulis `naskah.txt` agar celahnya tidak baru tertangkap saat pemeriksaan langkah 5.

## Prosedur khusus per jenis riset

- **Khilaf:** (1) `shamela_research_scope` (+ `synonyms`) — satu-satunya alat yang memberi status `silent`; status `found` hanya berarti kata-katanya sehalaman, pastikan frasa dengan `shamela_search_phrase`. (2) Untuk tiap mazhab, `shamela_search_phrase` dengan `scope.book_ids` dari `dok/mutamad.md` (`limit: 100`, lanjutkan `offset` sampai `has_more: false`, ulangi sinonim & kata tunggal spesifik). (3) `shamela_search_titles` dengan `scope.category_ids` (14 حنفي، 15 مالكي، 16 شافعي، 17 حنبلي). (4) Sebelum menyimpulkan «tidak ditemukan», cek `shamela_search_pages` dengan `options: {wildcards: true}` dan baca hasilnya. Cek `shamela_scan_consensus` sebelum menulis ijmak/khilaf dan baca saksinya.
- **Takhrij:** `hadithunlocked` (`search_hadith`) + **selalu** `shamela_search_phrase` `scope.category_ids: [8]` (`التخريج والأطراف`). Jangan andalkan kolom `takhrij` di `shamela_search_hadith`; pastikan lafaz, nomor hadits, dan derajat di kitab lokal hasil `ambil`.
- **Tafsir:** `tafsir` (`fetch_tafsir`, baca tiap `part` sampai `has_more: false`) dan `shamela_list_tafsirs_for_aya` (`not_indexed_coverage_unknown` belum tentu kosong), lalu `ambil` kitab tafsir yang dikutip.
- **Adab/tarajim:** `shamela_search_titles` lalu `shamela_search_phrase` `scope.category_ids` 25, 26, 32 (nama pendek ribuan hasil cukup 4 halaman/kategori; baca agar tidak tertukar kata mirip).

## Jebakan dan batas connector luar

- **MCP resmi `mcp.shamela.ws`:** jangan dipasang (pencariannya bukan frasa persis sehingga frasa karangan pun «ketemu»).
- **`shamela_resolve`:** selalu verifikasi judul dan pengarangnya (hasil pertama pernah salah kitab pada مواهب الجليل، تحفة المحتاج، أسنى المطالب، حاشية الدسوقي).
- **`shamela_get_citation`:** tidak mencetak penerbit/muhaqqiq (menebak dari judul); data cetak selalu dari `kartu`.
- **`shamela_suggest_download`:** status `downloaded` berarti ada di peladen shamela.link, bukan sudah di-`ambil` lokal.
- **`qaf`:** pecah pertanyaan besar menjadi beberapa kueri terfilter per mazhab atau ulama, bukan satu kueri umum. Pasang `filters.deathYearAH` (mis. `{"lt": 900}`), `filters.genres` (mis. `hanafi-fiqh`, `maliki-fiqh`, `shafii-fiqh`, `hanbali-fiqh`), atau `filters.authorIds` (pakai `katalog` dulu untuk mencari ID) agar hasil teratas tidak didominasi fatwa/kontemporer. Sebelum `ambil`, saring kandidat kitab dengan membaca 3 sampai 5 nash sebelum dan sesudahnya (di gateway lokal `baca(id, radius=3..5)`, tidak memakan jatah mingguan). `versionId` = nomor kitab Shamela, tetapi `pages` hanya perkiraan, jadi pastikan lafaz dan juz/halaman cetak lewat `shamela_verify_quote` lalu `ambil`. Tidak ada frasa persis, status `silent`, atau pindai ijmak, jadi tidak bisa menyimpulkan «tidak ditemukan» atau menggantikan langkah wajib `shamela` di `riset.txt`. (Pada gateway lokal: `cari`/`baca`/`katalog`, `genres`, `author_ids`/`book_ids`, `wafat_sebelum`/`wafat_sesudah`, `lewati`, `shamela_id`, `halaman`.)
- **`qurangallery`:** `limit` maks 25 (±25.000 huruf, cek `rows_dropped`/`next_offset`/`candidate_cap_hit`). `match: "words"` melonggarkan pencarian kosong secara otomatis → matikan dengan `options: {relax_when_empty: false}`. Tidak ada status `silent` atau pengganti `research_scope`/`scan_consensus`. Langkah `takhrij8` dan `cari` lewat `qurangallery` dicatat biasa (`| lewat qurangallery`).
- **`turath` (`search_turath`):** maks 10 hasil, `cat_id` 14–17 (4 mazhab), tidak ada status `silent`; langkah yang hanya lewat `turath` dicatat `belum cari … | kuota shamela habis, dicari lewat turath`.
- **`quran`:** 1 panggilan/detik; panggil `fetch_grounding_rules` sekali lalu pakai `grounding_nonce` agar tidak membengkak ±33 KB per balasan. Jangan panggil `research_islamic_topic`/`research_quran_ayah` tanpa perlu (±66–160 KB), dan jangan pakai `interactive_study*` atau `relay_user_feedback`. Teks «Grounding» / kredit qurangallery/quran.ai tidak boleh masuk naskah.
- **`aljam3`:** `per_page` maks 20; teks halaman berasal dari OCR koleksi perpustakaan Wakaf/Masjid Nabawi (bukan pengganti `shamela` untuk frasa persis atau status `silent`). Untuk mengutip kitab dari `aljam3`, unduh berkas `pdf_url`-nya ke folder bahts lalu verifikasi lewat `<<luar|berkas.pdf|hal>>`.
- **`faqieh`:** batas 60 pencarian/menit per IP; teks transkrip berasal dari transkripsi otomatis audio (ASR) sehingga lafaz ayat, hadits, atau istilah fikih bisa salah dengar (mis. «أجل مسمى» tertulis «أجل مسبق»). Jangan mengutip harfiah dari transkrip ASR tanpa memastikan lafaznya di kitab cetak (`shamela`/`aljam3`) atau rekaman aslinya (`url?t=...`). Tautan `download.pdf` mengembalikan HTTP 202 saat PDF sedang disiapkan (coba lagi setelah jeda atau pakai `download.txt`).
