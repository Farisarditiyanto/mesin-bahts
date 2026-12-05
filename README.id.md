# Mesin Bahts

**Bahasa:** [English](README.md) · Indonesia · [العربية](README.ar.md)

**Mesin Bahts adalah perkakas bagi coding agent (Claude Code, Codex, OpenCode, dan sejenisnya) untuk menulis بحث, makalah syar'i berbahasa Arab: tiap kutipan dicocokkan ke halaman kitab Shamela (المكتبة الشاملة) yang dirujuk, lalu naskahnya dirakit jadi Word dan PDF.**

<img src="dok/banner.jpg" width="100%" alt="Mahasiswi berjilbab di perpustakaan, kitab-kitab beterbangan di sekitarnya">

[![tes](https://github.com/Farisarditiyanto/mesin-bahts/actions/workflows/tes.yml/badge.svg)](https://github.com/Farisarditiyanto/mesin-bahts/actions/workflows/tes.yml)
[![rilis](https://img.shields.io/github/v/release/Farisarditiyanto/mesin-bahts?label=rilis)](https://github.com/Farisarditiyanto/mesin-bahts/releases)
[![lisensi](https://img.shields.io/badge/lisensi-AGPLv3%2B-blue)](LICENSE)

Agent menulis bahts di `naskah.txt`, satu folder per bahts. `cek` menolak kutipan yang tidak ada di halaman kitab yang dirujuk, lalu `rakit` menjadikan naskah itu Word dan PDF.

README ini peta untuk agent. Pemakai cukup menempel tautan repo ini ke [coding agent](#agent-dan-connector), lalu menjawab pertanyaannya.

| | |
|---|---|
| Untuk | coding agent yang bisa menjalankan perintah; pemakainya mahasiswa penulis bahts |
| Aturan kerja | [`AGENTS.md`](AGENTS.md) |
| Pintu perintah | `python mesin/bahts.py <perintah>` |
| Alur | `periksa` → `baru` → cari bahan → `ambil` → tulis `naskah.txt` & `pustaka` → `cek` (`dirasat-cek` bila perlu) → `rakit` → pemeriksa (`peta`, `bukti`, `pratinjau`) → `cek` dan `rakit` ulang (`tahap` memeriksa kemajuan) |
| Connector MCP | `shamela` (wajib), `qurangallery`, `turath`, `hadithunlocked`, `tafsir`, `quran`, `qaf` |
| Kebutuhan | disebut `python mesin/bahts.py periksa`; `rakit` butuh Windows + Microsoft Word |
| Versi | [rilis](https://github.com/Farisarditiyanto/mesin-bahts/releases), [`CHANGELOG.md`](CHANGELOG.md) |
| Lisensi | AGPLv3 atau sesudahnya ([`LICENSE`](LICENSE)) |

## Mulai

1. Baca [`AGENTS.md`](AGENTS.md) seluruhnya. Itu aturan kerjanya. Untuk pemakai baru, mulai dari [`dok/pemakai-baru.md`](dok/pemakai-baru.md).
2. Jalankan `python mesin/bahts.py periksa` (Linux/macOS: `python3`). Bereskan tiap baris `BELUM` dengan perintah yang disebutnya.
3. Pastikan connector `shamela` tersambung: ada alat `shamela_search_phrase`. Cara mendaftarkan dan masuk per agent: `dok/pemakai-baru.md` langkah 4.
4. Sesi lanjutan, atau tidak tahu bahts sampai mana: `python mesin/bahts.py tahap <folder>`. Ikuti baris `BERIKUTNYA`.

Repo belum ada di komputer: jalankan blok ini dari folder Dokumen pemakai, sebelum langkah 2. Folder tujuan dan cara tanpa `git`: `dok/pemakai-baru.md` langkah 1.

```bash
git clone https://github.com/Farisarditiyanto/mesin-bahts
cd mesin-bahts
python mesin/bahts.py periksa
```

Kebutuhan komputer dan cara membereskannya ada di satu tempat: `python mesin/bahts.py periksa`. `rakit` butuh Windows + Microsoft Word desktop; Linux/macOS bisa menulis dan `cek`, tanpa Word dan PDF. Bahan butuh connector `shamela` (akun shamela.link); الدراسات السابقة butuh kunci OpenAlex (`dok/pemakai-baru.md` langkah 6).

### Agent dan connector

| Agent | Membaca daftar connector dari |
|---|---|
| [Claude Code](https://claude.com/claude-code) (juga tab Code aplikasi Claude) | `.mcp.json`, plus menu Connectors aplikasi Claude |
| [OpenCode](https://opencode.ai) (gratis) | `opencode.json` |
| [Command Code](https://commandcode.ai) | `.mcp.json`, plus entri `shamela` lokal yang membawa `clientId` |
| Codex (CLI dan aplikasinya) | didaftarkan agent |
| [Hermes Agent](https://hermes-agent.nousresearch.com) (gratis) | didaftarkan agent |

- Perintah mendaftarkan dan masuk `shamela` per agent: `dok/pemakai-baru.md` langkah 4 (satu-satunya tempat).
- Model gratis lebih sering salah langkah, jadi pemeriksa langkah 5 makin penting.
- Connector: `shamela` wajib; `qurangallery`, `turath`, `hadithunlocked`, `tafsir`, `quran` tanpa akun; `qaf` (pencarian menurut makna) perlu akun Qaf gratis. Gunanya, urutan cadangan, dan batas tiap connector (termasuk alasan MCP resmi shamela.ws tidak dipasang): `dok/pemakai-baru.md` langkah 4-5 dan [`dok/riset-alat.md`](dok/riset-alat.md).
- Semua connector hanya penunjuk jalan: kitabnya tetap di-`ambil`, kutipannya tetap harus lolos `cek`.

### Sampaikan ke pemakai

- Nama di sampul nama pemakai: isinya tanggung jawabnya. Ia perlu bertanya ke dosen apakah bantuan AI dibolehkan.
- `cek` tidak menggantikan membaca: minta pemakai memeriksa sendiri kutipan utamanya.
- Sebagian model gratis memakai isi obrolan untuk melatih modelnya.
- Proyek ini tidak mewakili kampus mana pun.

### Batasan

- Bukan untuk mode obrolan biasa (Claude chat, ChatGPT): agent harus bisa menjalankan perintah di komputer pemakai.
- Bukan penjamin isi: `cek` hanya membuktikan teksnya ada di juz/halaman itu. Pembicara, konteks bab, dan mutu sumber dinilai pemeriksa langkah 5 (`AGENTS.md` «Alur kerja»).
- Bukan untuk makalah berbahasa selain Arab: bentuk halaman, rujukan, dan الفهارس mengikuti pedoman bahts berbahasa Arab ([Standar halaman](#standar-halaman)).
- Bukan pengolah kata: isi diubah lewat `naskah.txt`, bukan lewat `.docx`.
- Tanpa Windows + Microsoft Word tidak ada Word dan PDF, dan pengganti Word tidak dipakai.

## Cara kerja

| Langkah | Perintah | Hasil |
|---|---|---|
| Buat folder | `baru <folder> "<judul>"` | `naskah.txt` (kerangka), `riset.txt` |
| Cari bahan | connector `shamela_*`, `temukan`, `katalog`, `edisi`, `hadits`, `dirasat`; tanpa internet: `tafsir <surat:ayat>`, `takhrij <id> <juz> <hal>`, `rawi <id> <juz> <hal>`, `akar <id> "<akar>"`; kitab yang tidak ada di Shamela: `waqfeya "<judul>"` | nomor kitab + juz/halaman (penunjuk) |
| Unduh kitab | `ambil <id>` atau `ambil <folder>`; Waqfeya: `ambil w<nomor>` | `kitab/<id>/`, `kitab/waqfeya/w<nomor>/` |
| Data cetak | `kartu <id>`, `pustaka <folder>` | rujukan pertama dan draf المصادر dari kitab berbukti |
| Baca teks | `cari`, `teks`, `bab`, `halaman` | teks lokal untuk disalin persis |
| Periksa | `cek <folder>` (`--jejak` untuk kutipan yang tidak ketemu); cek DOI online: `dirasat-cek <folder>` | `GAGAL: n`, perhatian, `NASKAH_SHA256` |
| Pemeriksa | opsional `peta <folder>`, `bukti <folder> [awal-akhir]`, `ubah <folder> [pembanding]` | peta struktur/sumber/busur argumen offline ([`dok/pemeriksaan.md`](dok/pemeriksaan.md)), teks halaman di sekitar tiap catatan kaki (Shamela, Waqfeya, dan PDF penelitian), paragraf isi tanpa catatan kaki, dan diff revisi beserta konservasi token |
| Rakit | `rakit <folder> [--fasl n]` (Windows + Word) | `.docx` + `.pdf` (sampul, catatan kaki, المصادر والمراجع, الفهارس), `HALAMAN_ISI`, `HALAMAN` |
| Status | `tahap <folder>` | `NASKAH=`, `HASIL=`, `RAKIT=`, `BERIKUTNYA` |
| Diagram | `diagram <folder>` (Node.js + Chrome/Edge) | tiap `<nama>.mmd` (Mermaid) jadi `<nama>.png`, dicetak lewat `#G` |
| Pratinjau visual | `pratinjau <folder> [halaman]` | halaman PDF hasil `rakit` jadi gambar PNG grid 2×2 di TEMP (atau 1 halaman penuh) untuk cek tata letak |

Semua perintah = `python mesin/bahts.py <perintah>`. Daftar lengkap dan argumennya: `python mesin/bahts.py`. Daftar tanda naskah (`#F`, `{Q:}`, `{H:}`, `@format`, …): `python mesin/bahts.py tanda`. Naskah contoh yang lolos `cek`: [`contoh/naskah.txt`](contoh/naskah.txt) (`ambil 11223`, lalu `cek contoh`).

### Yang dibuktikan `cek`

- Tiap kutipan bertanda petik harus terbaca di juz/halaman kitab yang dirujuk. Tidak ada di sana, atau tanpa alamat = `GAGAL`.
- Juz/halaman yang tercetak di catatan kaki dicocokkan dengan alamat buktinya. Nama kitab di catatan kaki harus sesuai buktinya, dan derajat hadits di takhrij harus terbaca di halaman bukti. Kutipan di حاشية المحقق, atau yang di kitab diantar «قال …» orang lain, jadi perhatian.
- Ayat dan angka di kutipan dicocokkan pada kemunculan kata utuh di halaman bukti; angka dari halaman tetangga tidak dihitung.
- Ayat dicetak dari mushaf Hafs rasm Utsmani (`mesin/quran_hafs_v22.json`) lewat `{Q:surah:ayat}`. Ayat yang diketik sendiri dalam ﴿…﴾ dengan rujukan «سورة …» = `GAGAL`; tanpa rujukan = perhatian. Ayat tanpa ﴿…﴾ sesudah «قال الله تعالى» yang dirujuk «سورة …» juga `GAGAL`.
- `<<sid|juz|hal|#123>>` lolos hanya kalau 123 kepala hadits di awal baris halaman itu («123 - حدثنا», «36 - (123)», «(123) - حدثنا»); nomor ayat dan nomor catatan ditolak. Ini membuktikan nomornya ada, bukan lafaznya.
- Takhrij «رقم الحديث (123)، 4/56.» yang langsung diikuti bukti: nomornya harus kepala hadits di sekitar halaman itu, lafaz buktinya harus di hadits bernomor itu. Hasilnya perhatian, bukan `GAGAL`.
- `cek --jejak`: kutipan yang tidak ketemu dicari di kitab lain yang sudah diunduh, paling banyak 3 kitab per teks; lafaz yang sedikit berbeda ditunjuk sebagai «Paling mirip»; kutipan yang menyambung ke halaman berikutnya ditunjuk rentangnya (ص21-22). Hanya petunjuk. Kitab yang tidak terbaca dilewati dengan peringatan «jejak belum lengkap». Pencarian pertama menyiapkan teks kitab, jadi bisa lama.
- Sumber di luar Shamela: `<<luar|berkas.pdf|hal>>` hanya ditunjuk halamannya, tidak pernah diloloskan. Kitab Waqfeya `<<w…|berkas|hal>>`: lafaznya tidak dinilai `cek` karena OCR salah huruf; pemeriksa membacanya di scan. `GAGAL` hanya kalau penandanya rusak, kitab belum diunduh, berkas atau halamannya tidak ada, atau kutipan paling sedikit 25 huruf dengan kecocokan OCR di halaman itu kurang dari 60% terbaca persis di halaman lain.
- Cara menukil (perhatian, bukan `GAGAL`): kalimat di luar tanda petik yang 8 kata atau lebih berurutan sama persis dengan halaman buktinya, nukilan makna tanpa «انظر:», kutipan lafaz yang hanya diantar «قال …:» tetapi dirujuk «انظر:», dan kutipan lebih dari 60 kata di luar kutipan blok `#Q`. Kutipan yang catatan kakinya berakhir «بتصرف» (lafaz diubah sedikit) dicocokkan menurut kemiripan, bukan per kata: terlalu jauh atau terlalu pendek = `GAGAL`. Batas kata = aturan repo. Apakah nukilan makna setia pada halaman buktinya tidak dinilai: bukti berpotongan hanya membuktikan potongannya.
- Takhrij di luar Shahihain tanpa derajat (dan tanpa «ولم أقف على حكم …») = `GAGAL`.
- Perhatian wajib ditangani: tiap baris dicetak dengan kodenya («! 3f9a2c baris …»), lalu dibereskan di naskah, atau diterima dengan `terima <kode> <alasan>` di `riset.txt` kalau memang tidak bisa dibereskan. Selama ada yang belum ditangani, `tahap` mencetak `NASKAH=PERHATIAN` dan `rakit` mencetak «BELUM SELESAI». Perhatian `riset.txt` tidak bisa diterima. Alasannya tidak dinilai mesin: itu tugas pemeriksa langkah 5.
- Yang tidak bisa dinilai `cek` (pembicara, mu'tamad tidaknya kitab, kutipan tanpa catatan kaki): `dok/pemeriksaan.md` (batas `cek`). Itu tugas pemeriksa langkah 5.

`cek` dan `rakit` tidak memakai internet atau connector: hasilnya harus sama tanpa jaringan.

### Standar halaman

- Dasarnya «[القواعد المنظمة لتسجيل الرسالة العلمية وكتابتها وطباعتها وتقديمها](https://units.imamu.edu.sa/colleges/cmc/AcademicDepts/SiteAssets/Pages/d_j_e_p/%D8%A7%D9%84%D9%82%D9%88%D8%A7%D8%B9%D8%AF%20%D8%A7%D9%84%D9%85%D9%86%D8%B8%D9%85%D8%A9%20%D9%84%D8%AA%D8%B3%D8%AC%D9%8A%D9%84%20%D8%A7%D9%84%D8%B1%D8%B3%D8%A7%D9%84%D8%A9%20%D8%A7%D9%84%D8%B9%D9%84%D9%85%D9%8A%D8%A9.pdf)» (جامعة الإمام, 1442 H) dan catatan dosen bahts kelas معهد العلوم الإسلامية والعربية في جاكرتا. Asal tiap aturan: [`dok/standar.svg`](dok/standar.svg).
- Bahts baru mulai dengan `@format: baku`: Traditional Arabic, matan 16, catatan kaki 12, ayat 14, judul 18, satu spasi, awal alinea 1,5 cm, tepi kanan 3 cm (pedoman «دليل كتابة خطة البحث والرسائل العلمية» كلية الآداب جامعة الملك سعود hlm. 26–28; ukuran ayat dan judul pilihan pemakai). Naskah tanpa `@format` tetap `imam` (matan 18, catatan kaki 14, judul 20, awal alinea 0,8 cm, tepi kanan 3,5 cm).
- Dosen minta bentuk lain: lihat `dok/pengaturan-bahts.md` «Sebelum tiap bahts» (`@format`, `@templat`, `@sampul`, `@spasi`, `@catatan_kaki`). Di folder pemakai jangan mengubah berkas `mesin/`; profil baru di `mesin/format.json` = perubahan mesin.
- Angka: aturan kampus dan catatan dosen tidak menyebut jenis angka. Contoh resmi kampus memakai ٠١٢٣ di nomor halaman, catatan kaki, rujukan, tahun, nomor ayat, dan فهرس: «[دليل إعداد وكتابة الرسائل العلمية](https://units.imamu.edu.sa/shis/sij/FilesLibrary/Documents/Guide%20to%20preparing%20and%20writing%20scientific%20theses.pdf)» (جامعة الإمام, cetakan kedua) dan «[مجلة العلوم الشرعية](https://journals.imamu.edu.sa/index.php/jis)». Jadi PDF mencetak ٠١٢٣ di semua tempat itu, apa pun angka yang diketik di naskah. Tautan dan DOI (`https://…`, `www.…`, `doi.org/…`, `10.xxxx/…`) dicetak kiri-ke-kanan apa adanya.
- Huruf Latin di tengah teks Arab: dua sumber itu tidak menyebut ukurannya. Aturan 1442 hanya menyebut huruf Arabnya; [pedoman 2022](https://units.imamu.edu.sa/deanships/GRADUATE/circulations/Documents/Law3A.pdf) kampus itu mencetak risalah berbahasa Inggris dengan Times New Roman 14 (catatan kaki 12), dan risalah Arab dengan Sakkal Majalla 16 (catatan kaki 12). Pilihan mesin sendiri: kata Latin dicetak Times New Roman seukuran `latin` profil terhadap matan, dibulatkan ke atas (`imam`: matan 18 → 12, catatan kaki 14 → 10), karena di ukuran yang sama glyph Latin Traditional Arabic lebar dan tampak jauh lebih besar daripada huruf Arabnya.
- Dosen minta 0123 → `@angka: latin`. Hanya nomor ayat di catatan kaki → `@angka_ayat: latin`.

## Repo

| Letak | Isi |
|---|---|
| `mesin/bahts.py` | satu-satunya pintu perintah |
| `mesin/olah.py`, `naskah.py`, `cek_*.py`, dan modul pembantunya | `cek` (invarian arsitektur dijaga `.github/uji_arsitektur.py`) |
| `mesin/quran_hafs_v22.json`, `nama_surah.json` | teks mushaf dan nama surat |
| `mesin/shamela.py` | unduh kitab, katalog, `cari`, `teks`, `bab`, `halaman` |
| `mesin/turath.py` | klien turath.io: `temukan`, `scan` |
| `mesin/jaringan.py` | transport layanan luar, pengalihan aman, jatah, dan unduhan utuh |
| `mesin/hadits.py`, `dirasat.py` | penunjuk takhrij, penelitian terdahulu dan verifikasi DOI/retraksi (`dirasat-cek`) |
| `mesin/pustaka.py` | penyusun draf `#R` dari kitab berbukti (`pustaka`) |
| `mesin/waqfeya.py` | kitab Waqfeya: katalog, `ambil w…`, OCR, potongan scan (PDF/PNG) |
| `mesin/layanan.py` | `tafsir`, `takhrij`, `rawi`, dan `akar` tanpa internet (tabel layanan Shamela di `kitab/_meta`) |
| `mesin/diagram.py`, `proses.py` | diagram Mermaid jadi PNG (`diagram`) dan pelari proses perender luar aman tanpa proses yatim |
| `mesin/sisipan/` | sisipan berdata `#D` bergaya kitab cetak lama (قياس، خلاف، مواريث، رحلة، تقطيع، تصريف, …) jadi PNG 300 DPI lewat `puppeteer-core` |
| `mesin/rumus.py` | pengurai rumus LaTeX (`#E` / `{E:…}`) menjadi persamaan OMML Word asli, tanpa TeX |
| `mesin/peta.py`, `edisi.py`, `revisi.py`, `rujukan_ulang.py` | peta naskah offline (`peta`), pembanding edisi lintas katalog (`edisi`), diff revisi (`ubah`), dan rujukan lengkap per halaman (`@rujukan_ulang: halaman`) |
| `mesin/pratinjau.py` | halaman PDF jadi gambar grid PNG 2×2 di TEMP (`pratinjau`) |
| `mesin/tahap.py`, `rakit.py`, `produk.py` | keadaan bahts; alur `rakit` sisi Python (kunci, folder `.rakit-*`, pemasangan hasil); nama berkas hasil dan baris laporannya |
| `mesin/rakit.ps1`, `word.ps1`, `teks_pdf.py` | perakit Word/PDF, identitas proses Word miliknya, dan teks PDF |
| `mesin/format.json` | profil bentuk halaman (`@format`) |
| `mesin/sampul_qism.docx`, `sampul.doc`, `sampul_jakarta.docx`, `kepala_kotak.docx` | templat sampul dan kepala halaman |
| `mesin/kepala.ps1`, `hias_kitab.png` | kepala dan kaki halaman tiap `@kepala`, garis pemisah catatan kaki |
| `mesin/pemisah.ps1` | halaman pemisah tiap #F (`@judul_fasl`) dan halaman penutup (`@tamma`) tanpa nomor |
| `mesin/fihris.ps1` | فهرس ayat, hadits, atsar, nama, tempat, kabilah, gharib, dan syair (`@fihris_ayat`, `@fihris_hadits`, `@fihris_alam`) |
| `mesin/sisipan.ps1` | sisipan bergaya kitab cetak lama: kotak bergaris `#T`, daftar bernomor `#-`, teks Arab dan terjemahnya `#P`, pemisah `#Z`, tabel naskah tahqiq `#N`, judul tepi `{SJ:}`, kode QR `#U`/`{U:}` |
| `mesin/naskah_baru.txt`, `riset_baru.txt` | kerangka dari `baru` |
| `contoh/` | `naskah.txt` + `riset.txt` contoh dan `jebakan/` untuk tes |
| `.mcp.json`, `opencode.json` | daftar connector (`opencode.json` = salinan untuk OpenCode) |
| `.ruff.toml`, `ty.toml` | konfigurasi pemeriksa bug (`ruff`) dan pemeriksa tipe statis (`ty`, `win32` + `linux`) |
| `dok/` | [`pemakai-baru.md`](dok/pemakai-baru.md), [`pengaturan-bahts.md`](dok/pengaturan-bahts.md), [`riset-alat.md`](dok/riset-alat.md), [`pemeriksaan.md`](dok/pemeriksaan.md), [`penulisan-sumber.md`](dok/penulisan-sumber.md), [`mutamad.md`](dok/mutamad.md), [`standar.svg`](dok/standar.svg) |
| `.github/` | `uji_*.py`, [`bantu.py`](.github/bantu.py), [`workflows/tes.yml`](.github/workflows/tes.yml), [`workflows/rilis.yml`](.github/workflows/rilis.yml), [`uji_word_startup.ps1`](.github/uji_word_startup.ps1), [`uji_pemeriksa/prompt.md`](.github/uji_pemeriksa/prompt.md) (`.github/uji_pemeriksa/`) |
| `kitab/`, `bahts/`, `sampul_saya.txt`, `keluaran_saya.txt`, `kunci_openalex.txt` | data pemakai di komputernya, tidak di git |

### Mengubah mesin

- Aturannya: [`AGENTS.md`](AGENTS.md) («Mengubah mesin») dan `.github/uji_arsitektur.py`.
- Tes & gerbang cek: `python .github/uji_semua.py` (membaca `.github/workflows/tes.yml`, termasuk `.github/uji_arsitektur.py`, `ruff`, dan `ty`; kitab tes: `.github/kitab-ci.txt`).
- Perubahan yang dirasakan pemakai masuk [`CHANGELOG.md`](CHANGELOG.md) bagian «Belum dirilis».
- Berkas ini dan [`README.ar.md`](README.ar.md) = terjemahan [`README.md`](README.md): ubah ketiganya bersamaan (`.github/uji_readme.py` mencocokkannya).
- Masalah: issue berisi keluaran `periksa`, perintahnya, dan pesannya.

### Lisensi

Kode: GNU AGPLv3 atau versi sesudahnya ([`LICENSE`](LICENSE)); versi sampai 94d62d3 (termasuk rilis 7.0.0) tetap MIT. Bahts hasil mesin milik penulisnya; templat yang tersalin ke bahts boleh dipakai tanpa syarat (izin tambahan di `NOTICE`). Teks mushaf, font, logo, dan teks kitab: [`NOTICE`](NOTICE).
