# Mengubah mesin

Aturan kebijakan dan rasional untuk mengubah `mesin/`, `.github/`, README, atau `AGENTS.md` (bukan untuk mengerjakan bahts). Invarian arsitektur (graf impor bebas siklus, batas `cocok`/pencarian, perintah luring tanpa impor jaringan, `proses.jalankan`, BOM `.ps1`, sinkron `.hoplite`/`.mcp.json`/`produk`/`$uTabel`/`GAYA`/`tanda`, CSS sisipan, atribusi `rihlah`, berkas pribadi) dijaga otomatis oleh `.github/uji_arsitektur.py` dan `.github/uji_dok.py`.

## Alur perubahan, tes, dan rilis

- Repo ini publik: jangan pernah melacak nama orang, nomor mahasiswa, atau naskah siapa pun di git.
- Kerjakan perubahan di cabang `agent/<topik>` baru dari `main`, uji lewat pintu pemakai (`periksa`, `cek contoh`, `rakit contoh`), lalu gabung ke `main` lewat PR squash; jangan pakai ulang cabang yang sudah tergabung.
- Sebelum push, jalankan `python .github/uji_semua.py` (membaca semua langkah dari `.github/workflows/tes.yml`). Di komputer tanpa Windows/Word, tes `*_word.py` melaporkan «lewati», bukan bukti rakit teruji.
- Tes masuk lewat pintu pemakai (`bahts.py`, keluaran `cek`, berkas hasil), bukan memanggil fungsi internal `mesin/` (kecuali tes properti/invarian fungsi murni di `uji_invarian.py`). Pembantu bersama tes: `.github/bantu.py`.
- Celah `cek` yang ditutup = baris baru di `contoh/jebakan/naskah.txt` (`#S GAGAL`); GAGAL palsu yang diperbaiki = baris baru di `#S lolos`. Kitab rujukannya harus ada di `.github/kitab-ci.txt` (utamakan 11223 bila cukup); jebakan baru ber-`{H:}`/`{Q:}` di luar jebakan riset tambah barisnya di `contoh/jebakan/riset.txt`.
- Mengubah langkah 5 atau memangkas/menambah aturan yang dibaca pemeriksa → ukur sebelum dan sesudahnya dengan `python .github/uji_pemeriksa.py jalan` (agen CLI sungguhan, berbayar; aturan perbandingan ada di docstring-nya) dan tulis angkanya di PR. Jebakan yang mulai tertangkap `cek` dipindah ke `contoh/jebakan` lalu diganti jebakan baru.
- Perubahan yang dirasakan pemakai ditulis di `CHANGELOG.md` bagian «Belum dirilis»: 1–2 kalimat tentang dampaknya bagi pemakai (tanpa angka uji atau latar PR). Versi dan rilis GitHub dibuat sekali per kumpulan perubahan (`.github/workflows/rilis.yml`).
- `README.md` (Inggris) untuk pencari & agent baru; `README.id.md` dan `README.ar.md` terjemahannya (ubah ketiganya bersama, dijaga `uji_readme.py`). Bila `mesin/format.json` atau bentuk halaman berubah, perbarui `dok/standar.svg`.

## Batasan desain yang tidak tercek lint

- **Putusan luring:** layanan luar (`temukan`, `hadits`, `dirasat`, `waqfeya`, connector MCP) hanya penunjuk jalan. Putusan `cek` (GAGAL/lolos) dan `rakit` tidak boleh bergantung pada internet.
- **Keputusan cetak satu pintu:** taruh keputusan cetak baru (urutan bagian, pindah halaman, profil, sampul) di `olah.rencana_cetak`, bukan di `rakit.ps1`. Tanda/opsi baru masuk ke tabelnya (`olah.DATA`, `olah.GAYA`, `Pengurai.PENANGAN`, `olah.TANDA_BARIS`, `bahts.DAFTAR`, `tahap.py`); tanda/opsi yang dicabut masuk `dasar.DICABUT` dengan pesan jalan keluarnya.
- **Alasan implementasi Word COM (jangan diubah ke fitur bawaan Word tanpa uji):**
  - Judul kepala berjalan memakai teks tetap per bagian Word, bukan `STYLEREF` (judul `#F` dua baris dan pindah baris manual ikut tercetak di kepala).
  - Kepala ganjil/genap memakai field `IF`, bukan odd/even headers Word (Word menyisipkan halaman kosong sesudah sampul).
  - Garis kotak `#T` dipasang sesudah teks ditulis (paragraf baru mewarisi garis, dan `Borders.Enable = 0` menghapus seluruh bingkai); awal paragraf RTL = `LeftIndent`.
  - Pembersih `.rakit-*` hanya menghapus folder asli dengan penanda sementara asli (junction/symlink = ASING); `tahap` baca-saja tanpa menulis metadata kunci.
  - Penulis teks baru di `rakit.ps1` wajib memanggil `Latin` untuk rentang huruf Latin (Times New Roman).
  - `berkas.cap` Windows memakai NTFS ChangeTime karena `os.stat().st_ctime` Windows adalah waktu dibuat.
- **OAuth `shamela`:** `oauth.clientId` di `opencode.json` adalah klien publik terdaftar di shamela.link (OpenCode/Command Code ditolak pendaftaran dinamis tanpa `application_type: native`). Jangan menaruh kunci `oauth` di `.mcp.json` karena ikut dibaca Claude Code.
