# Catatan batas dan jebakan connector riset

Ringkasan perilaku connector luar yang pernah diuji terhadap `shamela` (`shamela.link`) dan `dok/mutamad.md`. Aturan pemilihan alat dan urutan riset yang berlaku ada di `dok/riset-alat.md`.

## MCP resmi Shamela (tidak dipasang)

`mcp.shamela.ws` pernah dicoba lalu dibuang: pencariannya mengurutkan kecocokan kata (bukan frasa persis), sehingga frasa karangan dan kalimat ngawur tetap memberi hasil dan balasan hampir tidak pernah kosong. Balasan kosong juga muncul di tengah paging walau `next_cursor` masih ada, `limit` dan `book_ids` terbatas 20, dan alat `silent`, `verify_quote`, wildcard, judul bab, tafsir per ayat, serta data kitab tidak ada. Kebutuhan tanpa akun dan pembacaan bab sudah tertutup `turath`, `qurangallery`, dan kitab lokal.

## Batas `qurangallery` dan `qaf`

- `qurangallery` (cadangan pertama `shamela`): nomor kitab dan kategori sama dengan `shamela`; punya `shamela_cite` (`printed_page` → `page_id`), `shamela_lookup_rijal`, dan akses tanpa akun (dengan batas jatah HTTP 429). Yang hanya ada di `shamela`: `shamela_research_scope` (status `silent`), `shamela_scan_consensus`, dan paging tanpa batas huruf. Mode `match: "words"` melonggarkan pencarian kosong secara otomatis kecuali `relax_when_empty: false`.
- `qaf` (pencari menurut makna): `versionId` cocok dengan nomor kitab Shamela, tetapi `pages`-nya hanya perkiraan (halaman cetak pasti tetap dari `shamela_verify_quote` / kitab lokal). Tanpa saringan `deathYearAH` / `genres`, hasil teratas didominasi fatwa dan kitab kontemporer. Tidak ada frasa persis, jumlah hasil, status `silent`, `verify_quote`, atau lebih dari 20 hasil per panggilan (lanjutan lewat `excludeIds`, maks 200).

## Jebakan alat

- `shamela_resolve` hasil pertama pernah salah kitab pada empat judul: `مواهب الجليل`, `تحفة المحتاج`, `أسنى المطالب`, `حاشية الدسوقي`. Selalu pastikan judul dan pengarangnya sebelum memakai `book_id`.
- `shamela_verify_quote` tanpa `book_id` berguna saat kitab belum diunduh, tetapi hasil teratasnya bisa kitab penukil atau حاشية kitab lain; `cek` lokal tetap putusan utama.
- Kolom `takhrij` di `shamela_search_hadith` sering kosong; takhrij tetap lewat `takhrij` lokal, `hadits`, dan `shamela_search_phrase` kategori 8.

## Belum diuji

- Pengaruh aturan riset ini pada mutu naskah akhir secara menyeluruh di luar fiqih mu'amalah, hadits, tafsir, dan biografi.
