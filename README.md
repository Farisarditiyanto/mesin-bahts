# Mesin Bahts

Mesin Bahts is a toolkit for coding agents (Claude Code, Codex, OpenCode, and similar) to write a بحث, an Arabic Islamic studies paper. The agent writes `naskah.txt` per folder, `cek` verifies quotations against local Shamela (المكتبة الشاملة) pages, and `rakit` builds Word and PDF output.

<img src="dok/banner.jpg" width="100%" alt="A student in a hijab in a library with books flying around her">

[![tests](https://github.com/Farisarditiyanto/mesin-bahts/actions/workflows/tes.yml/badge.svg)](https://github.com/Farisarditiyanto/mesin-bahts/actions/workflows/tes.yml)
[![release](https://img.shields.io/github/v/release/Farisarditiyanto/mesin-bahts?label=release)](https://github.com/Farisarditiyanto/mesin-bahts/releases)
[![license](https://img.shields.io/badge/license-AGPLv3%2B-blue)](LICENSE)

A student only pastes this repository link into a [coding agent](#agents-and-connectors) and answers its questions. Rules live in [`AGENTS.md`](AGENTS.md), commands run via `python mesin/bahts.py`, releases are in [`CHANGELOG.md`](CHANGELOG.md), and the license is AGPLv3 or later ([`LICENSE`](LICENSE)).

CLI terms are Indonesian: bahts (بحث, research paper), naskah (manuscript), kitab (book), `GAGAL` (failed), perhatian (warning), and `BELUM` (not yet).

## Getting started

1. Read [`AGENTS.md`](AGENTS.md). For new users, start with [`dok/pemakai-baru.md`](dok/pemakai-baru.md).
2. Clone into the user's Documents folder (zip fallback in `dok/pemakai-baru.md` step 1) and run `periksa` (`python3` on Linux/macOS), fixing each `BELUM` line:

```bash
git clone https://github.com/Farisarditiyanto/mesin-bahts
cd mesin-bahts
python mesin/bahts.py periksa
```

3. Confirm `shamela_search_phrase` is connected (`dok/pemakai-baru.md` step 4). `rakit` requires Windows with desktop Microsoft Word; Linux and macOS support writing and `cek` only.

### Agents and connectors

| Agent | Connector config |
|---|---|
| [Claude Code](https://claude.com/claude-code) (and Claude app Code tab) | `.mcp.json` and Claude app Connectors menu |
| [OpenCode](https://opencode.ai) (free) | `opencode.json` |
| [Command Code](https://commandcode.ai) | `.mcp.json` plus local `shamela` entry with `clientId` |
| Codex (CLI and app) | registered by the agent |
| [Hermes Agent](https://hermes-agent.nousresearch.com) (free) | registered by the agent |

- Register and sign into `shamela` using `dok/pemakai-baru.md` step 4. Free models err more often, so the step 5 reviewer matters more.
- Optional connectors live in `.mcp.json` (mirrored to `opencode.json`); see `dok/pemakai-baru.md` step 5 and [`dok/riset-alat.md`](dok/riset-alat.md). Connectors only point to pages; books still go through `ambil` and `cek`.

### Tell the user

- The user's name goes on the cover, so the content is their responsibility; confirm with their lecturer whether AI help is allowed.
- `cek` does not replace reading; ask the user to verify main quotations.
- Some free models train on conversations.
- This project represents no campus.

### Limits

- Plain chat apps cannot run local commands and are unsupported.
- `cek` only verifies text on the cited volume and page; speaker, chapter context, and source quality belong to step 5 ([`dok/pemeriksaan.md`](dok/pemeriksaan.md)).
- Arabic-language bahts only ([Page standard](#page-standard)). Edit `naskah.txt`, never `.docx`. Without Windows and Word, no substitute builder is used.
- Manuscripts using features removed in `v15.0.0` (`#D`, `#E`, tahqiq, Waqfeya, extra layouts) can use release [`v14.3.0`](https://github.com/Farisarditiyanto/mesin-bahts/releases/tag/v14.3.0).

## How it works

The flow runs `periksa`, `baru`, MCP source search, `ambil`, `pustaka`, `naskah.txt`, `cek`, `rakit`, review (`bukti`, `pratinjau`), and final `cek` and `rakit`. Run `python mesin/bahts.py` for commands and `python mesin/bahts.py tanda` ([`dok/tanda.md`](dok/tanda.md)) for markers and `@format` profiles. Render diagrams or equations to PNG externally for `#G`. Smoke test with `ambil 11223` and `cek contoh` ([`contoh/naskah.txt`](contoh/naskah.txt)).

`cek` verifies quoted wording, volume and page numbers, book titles, hadith numbers and grades, Uthmani `{Q:}` verses, local PDFs, paraphrasing thresholds, bibliography, and `riset.txt`. Unhandled `perhatian` warnings block a final build until fixed or accepted via `terima`. See [`dok/pemeriksaan.md`](dok/pemeriksaan.md) for what `cek` cannot judge.

### Page standard

- Based on "[القواعد المنظمة لتسجيل الرسالة العلمية وكتابتها وطباعتها وتقديمها](https://units.imamu.edu.sa/colleges/cmc/AcademicDepts/SiteAssets/Pages/d_j_e_p/%D8%A7%D9%84%D9%82%D9%88%D8%A7%D8%B9%D8%AF%20%D8%A7%D9%84%D9%85%D9%86%D8%B8%D9%85%D8%A9%20%D9%84%D8%AA%D8%B3%D8%AC%D9%8A%D9%84%20%D8%A7%D9%84%D8%B1%D8%B3%D8%A7%D9%84%D8%A9%20%D8%A7%D9%84%D8%B9%D9%84%D9%85%D9%8A%D8%A9.pdf)" (جامعة الإمام, 1442 AH), lecturer notes at معهد العلوم الإسلامية والعربية في جاكرتا, and King Saud University كلية الآداب guide (pp. 26–28) for `@format: baku`. Provenance map: [`dok/standar.svg`](dok/standar.svg); active sizes: `python mesin/bahts.py tanda`.
- Official examples ("[دليل إعداد وكتابة الرسائل العلمية](https://units.imamu.edu.sa/shis/sij/FilesLibrary/Documents/Guide%20to%20preparing%20and%20writing%20scientific%20theses.pdf)", 2nd ed., and "[مجلة العلوم الشرعية](https://journals.imamu.edu.sa/index.php/jis)") use Arabic-Indic digits `٠١٢٣`, so `rakit` prints `٠١٢٣` except in URLs and DOIs. Override with `@angka: latin` or `@angka_ayat: latin`.
- Following the [2022 guide](https://units.imamu.edu.sa/deanships/GRADUATE/circulations/Documents/Law3A.pdf) (English Times New Roman 14 vs Arabic Sakkal Majalla 16), Latin spans print in scaled Times New Roman (`latin` in each profile) because Traditional Arabic Latin glyphs look oversized.

## Repository

| Path | Contents |
|---|---|
| `mesin/` | CLI (`bahts.py`), offline `cek`, OOXML builder, Word post-pass, mushaf, templates, `@format` profiles |
| `dok/` | Stage guides, runtime tables (`tanda.md`, `mutamad.md`), `standar.svg` |
| `contoh/` | Sample manuscript and `jebakan/` regression suite |
| `.github/` | Test suites (`uji_semua.py`, `uji_dasar.py`, `uji_*.py`) and CI workflows |
| `kitab/`, `bahts/`, `sampul_saya.txt`, `keluaran_saya.txt` | Untracked local user data |

Root config files are `.mcp.json`, `opencode.json`, and `pyproject.toml`.

### Changing the machine

Follow [`AGENTS.md`](AGENTS.md) and run `python .github/uji_semua.py` before pushing. File bug reports with `periksa` output, command, and error message.

### License

GNU AGPLv3 or later ([`LICENSE`](LICENSE)); commits up to 94d62d3 (including `v7.0.0`) remain MIT. Authored papers belong to their authors; copied templates have an additional permission, and mushaf, font, logo, and book terms live in [`NOTICE`](NOTICE).
