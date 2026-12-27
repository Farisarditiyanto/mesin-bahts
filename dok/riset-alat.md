# Riset bahan, urutan alat, dan jebakan connector

## Urutan pilih alat

1. **`shamela` (wajib).** Pakai untuk kajian syar'i, turats, dan istilah kunci tiap مبحث meski kitab lokal terasa cukup. Semua connector hanya penunjuk jalan karena kitab tetap di-`ambil` lokal dan wajib lolos `cek`. Cari alat lewat pencari alat agent (awalan nama bisa berbeda tiap gateway).
2. **Cadangan `shamela`.** Jika mati atau habis kuota, pakai `qurangallery`, lalu `turath`.
3. **`qaf`.** Pencarian berdasarkan makna (Arab/Inggris) saat lafaz belum diketahui; verifikasi kutipan dan halaman cetak di `shamela_verify_quote` sebelum `ambil` (lihat batas di bawah).
4. **Connector khusus.** `hadithunlocked` (`search_hadith`) untuk takhrij, `tafsir` (`fetch_tafsir`) untuk tafsir, `quran` (`search_quran`) untuk pencarian ayat.
5. **PDF luar, jurnal, dan tesis (`aljam3` dan web).** Untuk kitab Wakaf/PDF di luar Shamela, pakai `aljam3` (`search`/`list_books`/`get_page`; `per_page` maks 20; mencakup المكتبة الشاملة الوقفية, المكتبة الوقفية, مكتبة المسجد النبوي). Teksnya OCR sehingga bukan pengganti `shamela` untuk frasa persis atau `silent`; unduh `pdf_url`-nya ke folder bahts lalu rujuk `<<luar|berkas.pdf|hal>>`. Untuk jurnal/tesis, cari lewat web (Exa/OpenAlex/archive.org) dan unduh PDF-nya. PDF scan dibaca otomatis jika `waraqa` terpasang di `PATH`. Istilah kunci مبحث kontemporer tetap dicek dulu di `shamela`.
6. **Dars dan fatwa lisan (`faqieh`).** `search`/`list_speakers`/`get_transcript`/`list_transcripts` (900 ribu+ rekaman dari 200+ ulama; batas 60 pencarian/menit/IP). Transkrip ASR bisa salah dengar (mis. «أجل مسمى» jadi «أجل مسبق»), jadi jangan mengutip harfiah tanpa cek kitab cetak (`shamela`/`aljam3`) atau rekaman asli (`url?t=...`). `download.pdf` mengembalikan HTTP 202 saat disiapkan; coba lagi atau pakai `download.txt`.

## Pencatatan `riset.txt` dan konflik sumber

- Catat tiap langkah segera setelah dijalankan (jangan mengarang) dengan istilah spesifik, bukan kata umum seperti «الله». Sebut semua entri `belum` di laporan akhir.
- Jika sumber berbeda, jangan memilih diam-diam; catat `bentrok` di `riset.txt`, lalu paparkan kedua sisi dan tarjihnya.
- Laporan akhir wajib menyebut alat pencari yang dipakai/tidak dipakai, bagian yang memakai cadangan `qurangallery`/`turath`, dan `NASKAH_SHA256` dari `cek`.

## Konteks bab dan putaran lanjutan

Baca seluruh bab sebelum mengutip atau menisbatkan pendapat untuk memastikan pembicara, syarat, pengecualian, dan lawan yang dibantah.

1. Sudah di-`ambil`: baca rentang bab lewat `halaman <id> <juz> <a-b>`.
2. Belum di-`ambil`: `shamela_get_toc` (`containing_page_id`), lalu `shamela_get_book_section` (`title_id`), lalu `shamela_get_pages_range` sampai `end_page_id` (`has_more` tetap true sesudah bab habis).

Sesudah putaran pertama, periksa syarat, pengecualian (`إلا`, `ما لم`), dan kasus pinggiran (*far'* langka). Jika ada kasus yang belum terjawab atau baru muncul di satu mazhab, jalankan satu putaran pencarian lanjutan sebelum menulis `naskah.txt`.

## Prosedur per jenis riset

- **Khilaf.** (1) `shamela_research_scope` (+ `synonyms`), satu-satunya alat dengan status `silent`; status `found` hanya berarti sehalaman sehingga pastikan frasa dengan `shamela_search_phrase`. (2) Tiap mazhab: `shamela_search_phrase` dengan `scope.book_ids` dari `dok/mutamad.md` (`limit: 100`, lanjutkan `offset` sampai `has_more: false`, ulangi sinonim dan kata tunggal spesifik). (3) `shamela_search_titles` dengan `scope.category_ids` 14 (حنفي), 15 (مالكي), 16 (شافعي), 17 (حنبلي). (4) Sebelum menyimpulkan «tidak ditemukan», jalankan `shamela_search_pages` dengan `options: {wildcards: true}` dan baca hasilnya. Cek `shamela_scan_consensus` sebelum menulis ijmak/khilaf dan baca saksinya.
- **Takhrij.** `hadithunlocked` (`search_hadith`) dan selalu `shamela_search_phrase` `scope.category_ids: [8]` (التخريج والأطراف). Jangan andalkan kolom `takhrij` di `shamela_search_hadith`; cek lafaz, nomor hadits, dan derajat di kitab lokal.
- **Tafsir.** `tafsir` (`fetch_tafsir`, baca tiap `part` sampai `has_more: false`) dan `shamela_list_tafsirs_for_aya` (`not_indexed_coverage_unknown` belum tentu kosong), lalu `ambil` kitab tafsirnya.
- **Adab/tarajim.** `shamela_search_titles` lalu `shamela_search_phrase` `scope.category_ids` 25, 26, 32 (nama pendek ribuan hasil cukup 4 halaman/kategori; baca konteks agar tidak tertukar).

## Jebakan dan batas connector

- **`mcp.shamela.ws` resmi.** Jangan dipasang karena tidak mencari frasa persis sehingga frasa karangan pun bisa «ketemu».
- **`shamela_resolve`.** Verifikasi judul dan pengarang; hasil pertama pernah salah kitab pada مواهب الجليل, تحفة المحتاج, أسنى المطالب, dan حاشية الدسوقي.
- **`shamela_get_citation`.** Menebak penerbit/muhaqqiq dari judul; ambil data cetak selalu dari `kartu`.
- **`shamela_suggest_download`.** `downloaded` berarti ada di peladen shamela.link, bukan lokal.
- **`qaf`.** Pecah kueri per mazhab/ulama dengan `filters.deathYearAH` (mis. `{"lt": 900}`), `filters.genres` (`hanafi-fiqh`, `maliki-fiqh`, `shafii-fiqh`, `hanbali-fiqh`), atau `filters.authorIds` (cari ID di `katalog`) agar tidak didominasi fatwa kontemporer. Saring kandidat dengan membaca 3–5 nash sekitar (di gateway lokal `baca(id, radius=3..5)` tanpa kuota mingguan). `versionId` = ID Shamela, tetapi `pages` hanya perkiraan sehingga verifikasi di `shamela_verify_quote`. Tidak ada frasa persis, `silent`, atau pindai ijmak sehingga tidak menggantikan `shamela` di `riset.txt`. Parameter gateway lokal: `cari`, `baca`, `katalog`, `genres`, `author_ids`/`book_ids`, `wafat_sebelum`/`wafat_sesudah`, `lewati`, `shamela_id`, `halaman`.
- **`qurangallery`.** `limit` maks 25 (±25.000 huruf; cek `rows_dropped`, `next_offset`, `candidate_cap_hit`). Matikan pelonggaran otomatis `match: "words"` dengan `options: {relax_when_empty: false}`. Tidak ada `silent`/`research_scope`/`scan_consensus`; catat `takhrij8`/`cari` dengan `| lewat qurangallery`.
- **`turath` (`search_turath`).** Maks 10 hasil, `cat_id` 14–17, tanpa `silent`; catat `belum cari … | kuota shamela habis, dicari lewat turath`.
- **`quran`.** 1 panggilan/detik; panggil `fetch_grounding_rules` sekali lalu pakai `grounding_nonce` (hindari bengkak ±33 KB/balasan). Hindari `research_islamic_topic`/`research_quran_ayah` bila tak perlu (±66–160 KB), `interactive_study*`, dan `relay_user_feedback`.
