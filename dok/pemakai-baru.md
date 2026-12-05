# Pemakai baru

Lanjutan `AGENTS.md` bagian «Sebelum tiap bahts». Anggap pemakai baru belum membaca README dan hanya memberi tautan repo plus permintaan bahts; kerjakan sendiri dengan bahasa awam, pemakai cukup menjawab pertanyaan.

1. **Unduh repo:** cek `mesin-bahts` di folder Dokumen pemakai (di Windows bisa di dalam OneDrive). Belum ada → `git clone https://github.com/Farisarditiyanto/mesin-bahts`, atau tanpa `git` unduh `https://github.com/Farisarditiyanto/mesin-bahts/archive/refs/heads/main.zip` dan ekstrak sebagai `mesin-bahts`. Jangan taruh di folder sistem/program/orang lain.
2. **Syarat komputer:** jalankan `python mesin/bahts.py periksa` (Linux/macOS: `python3`; Windows tanpa `python` → `winget install Python.Python.3.12` atau coba `py`). Bereskan tiap baris `BELUM` mengikuti perintah yang dicetak `periksa` sendiri; lewati baris huruf bertanda «(hanya untuk @format …)» kecuali profil itu dipakai. Beri tahu pemakai bahwa `siapkan` memasang satu font mushaf dan perintah huruf Traditional Arabic memunculkan jendela izin admin (klik Yes).
3. **Tanpa Windows/Word:** bila `periksa` melaporkan `rakit` BELUM karena OS/Word, beri tahu pemakai sebelum mulai menulis bahwa hasil berhenti di naskah yang lolos `cek` (tanpa Word/PDF) dan tanyakan lanjut atau pasang Word dulu. Jangan memasang Word sendiri atau memakai pengganti Word.
4. **Connector `shamela` (wajib sebelum mengumpulkan bahan):**
   - Cari dulu alat `shamela_*` lewat pencari alat agent (tanda tersambung = ada `shamela_search_phrase`; yang hanya punya `shamela_search`/`shamela_find` adalah `qurangallery`, bukan `shamela`).
   - Belum tersambung → jelaskan gunanya dan minta izin mengubah konfigurasi agent di luar repo:
     - **Claude Code:** baca `.mcp.json`; masuk lewat `/mcp`.
     - **OpenCode:** baca `opencode.json`; masuk lewat `opencode mcp auth shamela`.
     - **Command Code:** baca `.mcp.json`, lalu timpa entri lokal `shamela` dengan `clientId` repo (jalankan dari bash atau `pwsh`, bukan PowerShell 5.1 yang membuang tanda kutip JSON; browser akan terbuka untuk login):
       ```bash
       commandcode mcp add-json --scope local shamela '{"type":"http","url":"https://shamela.link/mcp","oauth":{"clientId":"XibdiamYnAOtrCxycxRltQsDFisFhAWc","authorizationUrl":"https://shamela.link/api/auth/oauth2/authorize","tokenUrl":"https://shamela.link/api/auth/oauth2/token","scopes":["openid","offline_access"],"resource":"https://shamela.link/mcp","callbackPort":8085}}'
       ```
       Cek `commandcode mcp list` sampai `shamela … local ✔` (atau `commandcode mcp auth shamela`), lalu mulai sesi baru.
     - **Codex:** `codex mcp add shamela --url https://shamela.link/mcp` lalu `codex mcp login shamela`.
     - **Hermes Agent:** `hermes mcp add shamela --url https://shamela.link/mcp --auth oauth`.
     - **Agent lain:** daftarkan alamat dari `.mcp.json` lewat pengaturan MCP agent itu.
   - Bila pemakai menolak atau belum bisa masuk `shamela`, jangan mulai mengumpulkan bahan; tunggu sampai tersambung.
5. **Connector pelengkap di `.mcp.json`:** pasang sekaligus bersama `shamela` (minta izin sekali untuk semua): `qurangallery`, `turath`, `hadithunlocked`, `tafsir`, `quran` (tanpa akun), dan `qaf` (akun Qaf gratis; lewati bila tidak punya/menolak). Berbeda dari `shamela`, kegagalan connector ini tidak menahan pekerjaan — lanjut dan sebut di laporan akhir.
6. **Kunci OpenAlex:** hanya diminta bila dosen meminta الدراسات السابقة dan `kunci_openalex.txt` + `OPENALEX_API_KEY` kosong. Minta kunci gratis (openalex.org > Settings > API key) dan simpan satu baris di `kunci_openalex.txt` saja.
