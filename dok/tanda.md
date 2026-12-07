# Tanda naskah (`naskah.txt`) dan `riset.txt`

Dicetak juga oleh `python mesin/bahts.py tanda`.

## Data awal (`@kunci: nilai`)
- **Sampul wajib/opsional:** `@judul`, `@nama` (`samaran` → nama/nim samaran + peringatan), `@jenis`, `@nim`, `@fasl`, `@musyrif`, `@jabatan`, `@thalibah` (`ya`), `@basmalah` (`ya` | `utsmani`), `@sampul` (`qism` | `mahad` | `tengah`), `@tahun`, `@qism`, `@sifat`, `@judul_sampul` (khusus `tengah`, pemisah ` // `), `@logo` (`-` | `berwarna`), `@isyraf` (`atas` | `bawah`), `@berkas`, `@templat` (berkas Word `.docx`/`.doc` di folder bahts).
- **Format & angka:** `@format` (lihat daftar profil di bawah), `@catatan_kaki` (`ulang` | `bersambung`), `@spasi` (`1` | `1.5`), `@angka` (`hindi` | `latin`), `@angka_ayat` (`hindi` | `latin`).
- **Kepala & halaman:** `@kepala` (`klasik` | `-` | `kotak` | `bagian`), `@kepala_judul`, `@kepala_letak` (`semua`), `@halaman_baru` (`B`, `M`), `@nomor` (`abjad` | `mukadimah`), `@judul_fasl` (`dua_baris` | `-`), `@judul_kanan` (`-` | `B` | `M` | `B, M`).
- **Bagian akhir & rujukan:** `@tanpa` (`ayat`, `hadits`, `maudhuat`, `pustaka`, `anzhur`), `@anzhur` (`انظر` | `ينظر` | `راجع`), `@rujukan_ayat` (`catatan` | `matan`), `@pustaka` (`akhir`), `@malahiq` (`akhir`), `@pustaka_gaya` (`judul_tebal` | `butir` | `judul` | `muallif`), `@fihris` (`baru` | `sambung`), `@fihris_ayat` (`terbuka` | `tabel` | `surah` | `baris_surah`), `@fihris_hadits` (`terbuka` | `tabel` | `ringkas` | `titik` | `huruf`), `@maudhuat` (`titik` | `tabel`), `@maudhuat_letak` (`akhir` | `awal`).
- **Batas cek:** `@minimal_halaman` (bawaan `25`, `0` = mati), `@minimal_kitab` (bawaan `0`).

## Tanda baris (`#…`)
- `#K` judul khusus (`المقدمة`، `الخاتمة`، `الملخص`…), `#F` bab/fasl, `#B` mabhath, `#M` mathlab, `#S` sub-judul kanan, `#R` awal `المصادر والمراجع` (satu rujukan per baris sesudahnya).
- `#H` pindah halaman baru.
- `#V` bait syair (paruh dipisah ` ... `, kata terbelah ` ...~ `, baris lanjutan ` // `).
- `#L` paragraf Latin kiri-ke-kanan (`#L **Judul**` = judul tengah).
- `#J` baris tabel (`sel | sel`; `#J جدول: …` judul tabel, `#J المصدر: …` sumber tabel).
- `#G berkas | keterangan` gambar PNG/JPG di folder bahts (diagram/rumus buat jadi PNG dulu lalu pakai `#G`).
- `#T jenis | teks` atau `#T jenis | judul | teks` kotak bergaris (`فائدة` / `تنبيه` / `تعريف` / `خلاصة`).
- `#- jenis teks`, `#--`, `#---` daftar bernomor hingga 3 tingkat (`abjad` | `alif` | `tartib` | `raqm`).

## Tanda sebaris & bukti
- `**...**` tebal.
- `{Q:s:a}`, `{Q:s:a-b}`, `{Q:s:a:i-j}` ayat mushaf resmi + masuk `فهرس الآيات`.
- `{H:طرف|راوٍ|kunci}` hadits masuk `فهرس الأحاديث` (kunci `a-z`); `{H2:kunci}` halaman tambahan.
- `{A:kunci}` titik rujukan silang; `{P:kunci}` nomor halaman `{H:}` atau `{A:}` (di catatan kaki).
- `{X}` awal paragraf khulasah (distabilo di `<berkas> - الخلاصات.pdf`).
- `[^isi catatan kaki <<bukti>>]` catatan kaki; bukti tidak ikut tercetak:
  - `<<sid|juz|hal>>` atau `<<sid|juz|hal|potongan>>` (juz `"-"` untuk kitab satu jilid; nomor hadits `#n`).
  - `<<luar>>` sumber di luar Shamela; `<<luar|berkas.pdf|hal>>` PDF di folder bahts.

## Bertahap per فصل (`--fasl`)
`rakit <folder> --fasl n` (atau `1-2`): merakit `#F` ke-n saja dari naskah utuh (`cek` tetap memeriksa seluruh naskah).

## `riset.txt`
Jejak langkah riset di samping `naskah.txt` (baris `#` = komentar):
- `takhrij8 <kunci>` — pencarian takhrij kategori 8 untuk `{H:…|kunci}`.
- `tafsir <s:a[-b]>` — tafsir ayat sudah dibaca.
- `khilaf <istilah>` — `shamela_research_scope` untuk masalah khilaf.
- `cari <istilah> | <catatan>` — istilah kunci مبحث sudah dicari di `shamela`.
- `belum <langkah> <objek> <alasan>` — langkah yang tidak bisa dijalankan.
- `bentrok <istilah> | <sumber> <sumber> …` — sumber yang berbeda dan ditarjih.
- `terima <kode> <alasan>` — terima perhatian `cek` (alasan ≥3 kata).
