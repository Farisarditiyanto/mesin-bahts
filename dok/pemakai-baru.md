# Pemakai baru

Anggap pemakai belum membaca README dan hanya memberi tautan repo plus permintaan bahts; kerjakan pemasangan dengan bahasa awam agar pemakai cukup menjawab pertanyaan.

1. **Unduh repo.** Cek `mesin-bahts` di Dokumen pemakai (Windows bisa di OneDrive). Jika belum ada, jalankan `git clone https://github.com/Farisarditiyanto/mesin-bahts`, atau tanpa `git` unduh `https://github.com/Farisarditiyanto/mesin-bahts/archive/refs/heads/main.zip` dan ekstrak sebagai `mesin-bahts`. Hindari folder sistem, program, atau akun lain.
2. **Syarat komputer.** Jalankan `python mesin/bahts.py periksa` (`python3` di Linux/macOS; Windows tanpa `python` bisa mencoba `py` atau `winget install Python.Python.3.12`). Bereskan baris `BELUM` sesuai petunjuk `periksa`; lewati font bertanda «(hanya untuk @format …)» kecuali profil itu dipakai. Beri tahu bahwa `siapkan` memasang satu font mushaf dan pemasangan Traditional Arabic memunculkan izin admin (klik Yes).
3. **Tanpa Windows/Word.** Jika `rakit` `BELUM` karena OS/Word, beri tahu sebelum menulis bahwa hasil berhenti di naskah yang lolos `cek` (tanpa Word/PDF) dan tanyakan lanjut atau pasang Word dulu. Jangan memasang Word atau memakai penggantinya.
4. **Connector `shamela` (wajib sebelum riset).**
   - Cari alat `shamela_*` lewat pencari alat agent. Tanda tersambung adalah adanya `shamela_search_phrase`; yang hanya punya `shamela_search`/`shamela_find` adalah `qurangallery`, bukan `shamela`.
   - Jika belum tersambung, jelaskan gunanya dan minta izin mengubah konfigurasi agent di luar repo:
     - **Claude Code.** Baca `.mcp.json`, masuk lewat `/mcp`.
     - **OpenCode.** Baca `opencode.json`, masuk lewat `opencode mcp auth shamela`.
     - **Command Code.** Baca `.mcp.json`, lalu timpa entri lokal `shamela` dengan `clientId` repo dari bash atau `pwsh` (jangan PowerShell 5.1 yang membuang kutip JSON):
       ```bash
       commandcode mcp add-json --scope local shamela '{"type":"http","url":"https://shamela.link/mcp","oauth":{"clientId":"XibdiamYnAOtrCxycxRltQsDFisFhAWc","authorizationUrl":"https://shamela.link/api/auth/oauth2/authorize","tokenUrl":"https://shamela.link/api/auth/oauth2/token","scopes":["openid","offline_access"],"resource":"https://shamela.link/mcp","callbackPort":8085}}'
       ```
       Cek `commandcode mcp list` sampai `shamela … local ✔` (atau `commandcode mcp auth shamela`), lalu mulai sesi baru.
     - **Codex.** `codex mcp add shamela --url https://shamela.link/mcp` lalu `codex mcp login shamela`.
     - **Hermes Agent.** `hermes mcp add shamela --url https://shamela.link/mcp --auth oauth`.
     - **Agent lain.** Daftarkan alamat `.mcp.json` lewat pengaturan MCP agent tersebut.
   - Jika pemakai menolak atau gagal masuk `shamela`, berhenti sebelum mengumpulkan bahan.
5. **Connector pelengkap (`.mcp.json`).** Pasang connector pelengkap lain di `.mcp.json` sekaligus dengan satu izin (`qaf` butuh akun gratis dan boleh dilewati; lainnya tanpa akun). Kegagalan connector pelengkap tidak menahan pekerjaan; sebut di laporan akhir.
