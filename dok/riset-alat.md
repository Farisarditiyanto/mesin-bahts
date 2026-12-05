# Riset bahan, urutan alat, Waqfeya, dan jebakan connector

Lanjutan `AGENTS.md` bagian «Alur kerja» langkah 2. Daftar perintah CLI lengkap ada di `python mesin/bahts.py`, format baris `riset.txt` di `python mesin/bahts.py tanda` dan `mesin/riset_baru.txt`.

## Urutan pilih alat

1. **Perintah `mesin` luring** dulu bila sudah mencukupi (`tafsir`, `takhrij`, `rawi`, `akar`, `cari`/`teks`/`bab`/`halaman`, `edisi`).
2. **Connector `shamela` (wajib)** untuk kajian syar'i/turats dan istilah kunci tiap مبحث (sekalipun kitab lokal terasa cukup). Semua connector hanya penunjuk jalan: kitab tetap di-`ambil` dan kutipan wajib lolos `cek`. Cari alat connector dulu lewat pencari alat agent (awalan nama bisa berbeda di tiap gateway).
3. **Cadangan saat `shamela` mati/habis kuota:** `qurangallery` → `turath` → `mesin: temukan` (berjatah, jangan panggil ratusan kali).
4. **`qaf`** untuk mencari kitab berdasarkan **makna** saat lafaz kitab belum diketahui (Arab/Inggris).
5. **`waqfeya`** untuk kitab cetak yang tidak ada di Shamela (setelah dicek di `katalog` & `shamela_search_books`/`shamela_suggest_download`).
6. **`dirasat` + `dirasat-pdf`** (`<<luar|berkas.pdf|hal>>`) untuk jurnal/tesis modern dan bahts قسم العلوم الإدارية والمالية. مبحث kontemporer tetap dicek dulu istilah kuncinya di `shamela` (dicatat apa adanya di `riset.txt`).

## Langkah wajib `riset.txt` dan konflik sumber

- Catat segera begitu dijalankan (jangan tulis untuk langkah yang tidak dijalankan): `takhrij8 <kunci>`, `tafsir <s:a>`, `khilaf <istilah>`, `cari <istilah> | <catatan>`. Pakai istilah spesifik (bukan kata umum seperti «الله»). Bila layanan mati/kuota habis → `belum <langkah> <objek> <alasan>` lalu sebut di laporan akhir.
- **Sumber saling berbeda (`bentrok`):** jangan memilih salah satu diam-diam. Catat `bentrok <istilah> | <sumber1> <sumber2>`, tulis paragraf yang memuat istilah itu beserta bukti `<<…>>` tiap sumber dan tarjihnya (atau nyatakan belum bisa ditarjih). Hapus barisnya bila setelah membaca bab ternyata tidak bentrok.
- Laporan akhir wajib menyebut alat pencari yang dipakai/tidak dipakai, bagian yang memakai cadangan `qurangallery`/`turath`, dan `NASKAH_SHA256` dari `cek`.

## Konteks = bab

Sebelum mengutip atau menisbatkan pendapat dari satu halaman, baca seluruh bab-nya sekali untuk memastikan siapa pembicaranya, syarat/pengecualiannya, dan pendapat lawan yang dibantah:
1. Kitab sudah di-`ambil` → `bab <id> "<frasa>"`, lalu `halaman <id> <juz> <a-b>` (maks 20 halaman/panggilan) dari judul bab itu sampai judul bab berikutnya.
2. Belum di-`ambil` → `shamela_get_toc` (`containing_page_id`) → `shamela_get_book_section` (`title_id`) → `shamela_get_pages_range` sampai `end_page_id` (`has_more` tetap true sesudah bab habis).

## Prosedur khusus per jenis riset

- **Khilaf:** (1) `shamela_research_scope` (+ `synonyms`) — satu-satunya alat yang memberi status `silent`; status `found` hanya berarti kata-katanya sehalaman, pastikan frasa dengan `shamela_search_phrase`. (2) Untuk tiap mazhab, `shamela_search_phrase` dengan `scope.book_ids` dari `dok/mutamad.md` (`limit: 100`, lanjutkan `offset` sampai `has_more: false`, ulangi sinonim & kata tunggal spesifik). (3) `shamela_search_titles` dengan `scope.category_ids` (14 حنفي، 15 مالكي، 16 شافعي، 17 حنبلي). (4) Sebelum menyimpulkan «tidak ditemukan», cek `shamela_search_pages` dengan `options: {wildcards: true}` dan baca hasilnya. Cek `shamela_scan_consensus` sebelum menulis ijmak/khilaf dan baca saksinya.
- **Takhrij:** `hadits` + `takhrij <id> <juz> <hal>` (abaikan baris «LAFAZ TIDAK COCOK»; edisi beda nomor cari dulu di edisi pilihan Shamela) + `rawi` (kutip ucapan ulama hanya dari kitab rijal yang ditunjuk, abaikan baris «lafaznya tidak ditemukan»/«lafaz umum») + **selalu** `shamela_search_phrase` `scope.category_ids: [8]` (`التخريج والأطراف`); bila `hadits` 0 hasil, tambah `search_hadith`. Jangan andalkan kolom `takhrij` di `shamela_search_hadith`.
- **Tafsir:** `tafsir <s:a>` luring (14 kitab) dulu, lalu `shamela_list_tafsirs_for_aya` (`not_indexed_coverage_unknown` belum tentu kosong); teks panjang di `fetch_tafsir` baca tiap `part` sampai `has_more: false`.
- **Adab/tarajim:** `shamela_search_titles` lalu `shamela_search_phrase` `scope.category_ids` 25, 26, 32 (nama pendek ribuan hasil cukup 4 halaman/kategori; baca agar tidak tertukar kata mirip).
- **Waqfeya (`w<nomor>`):** OCR salah huruf di ±28% kutipan 15 kata dan sering berubah jadi kata sah lain. Salin **data cetak** (`kartu w…`), **lafaz kutipan**, dan **juz/halaman cetak** hanya dari scan (`halaman w…`, PNG/PDF), bukan OCR. Kamus berkolom / kitab berhamisy: cari lewat daftar isi scan, bukan `cari`. Bukti `<<w<nomor>|<berkas>|<hal PDF>>>`; bila digabung bukti Shamela di satu catatan kaki, bukti Shamela wajib berpotongan.

## Jebakan dan batas connector luar

- **MCP resmi `mcp.shamela.ws`:** jangan dipasang (pencariannya bukan frasa persis sehingga frasa karangan pun «ketemu»).
- **`shamela_resolve`:** selalu verifikasi judul dan pengarangnya (hasil pertama pernah salah kitab pada مواهب الجليل، تحفة المحتاج، أسنى المطالب، حاشية الدسوقي).
- **`shamela_get_citation`:** tidak mencetak penerbit/muhaqqiq (menebak dari judul); data cetak selalu dari `kartu`.
- **`shamela_suggest_download`:** status `downloaded` berarti ada di peladen shamela.link, bukan sudah di-`ambil` lokal.
- **`qaf`:** tanpa `filters.deathYearAH` (mis. `{"lt": 900}`) atau `filters.genres`, hasil teratas didominasi fatwa/kontemporer. `versionId` = nomor kitab Shamela, tetapi `pages` hanya perkiraan — pastikan lafaz dan juz/halaman cetak lewat `shamela_verify_quote` lalu `ambil`. Tidak ada frasa persis/status `silent`/ijmak, jadi tidak bisa menyimpulkan «tidak ditemukan» atau menggantikan langkah wajib `shamela` di `riset.txt`. (Pada gateway lokal: `cari`/`baca`/`katalog`, `wafat_sebelum`/`wafat_sesudah`, `shamela_id`, `halaman`.)
- **`qurangallery`:** `limit` maks 25 (±25.000 huruf, cek `rows_dropped`/`next_offset`/`candidate_cap_hit`). `match: "words"` melonggarkan pencarian kosong secara otomatis → matikan dengan `options: {relax_when_empty: false}`. Tidak ada status `silent` atau pengganti `research_scope`/`scan_consensus`. Langkah `takhrij8` dan `cari` lewat `qurangallery` dicatat biasa (`| lewat qurangallery`).
- **`turath` (`search_turath`):** maks 10 hasil, `cat_id` 14–17 (4 mazhab), tidak ada status `silent`; langkah yang hanya lewat `turath` dicatat `belum cari … | kuota shamela habis, dicari lewat turath`.
- **`quran`:** 1 panggilan/detik; panggil `fetch_grounding_rules` sekali lalu pakai `grounding_nonce` agar tidak membengkak ±33 KB per balasan. Jangan panggil `research_islamic_topic`/`research_quran_ayah` tanpa perlu (±66–160 KB), dan jangan pakai `interactive_study*` atau `relay_user_feedback`. Teks «Grounding» / kredit qurangallery/quran.ai tidak boleh masuk naskah.
