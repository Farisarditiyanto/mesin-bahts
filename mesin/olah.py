# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fasad `olah`: koordinasi penguraian (`blok`), pemeriksaan dokumen (`cek_dokumen`), rencana cetak (`rencana`), dan laporan `cek`."""
from __future__ import annotations

import hashlib, os
from pathlib import Path

import norma, produk
from blok import (GAYA, LATIN, TANDA, TANPA, TAUTAN, awal_halaman, baca_naskah, hindi, kitab_dirujuk, sel_angka,
                  sumber_tertimpa, ukuran_gambar, urai_baris)
from cek_dokumen import (adalah_mushaf, cek_bahan_sumber, cek_bentuk, cek_jumlah_halaman, cek_jumlah_kitab,
                         cek_kitab_pustaka, cek_minimal_rusak, cek_sampul, cek_sesudah_naskah, cek_tata_letak,
                         hitung_kata, judul_dua_baris, kunci_urut, kurang_halaman, perkiraan_halaman,
                         pustaka_judul_dulu, terapkan_model_gaya, urutkan_fihris)
from cek_rujukan import rujukan_halaman
from cek_seluruh import KEPALA_PERHATIAN, RISET, periksa_riset
from dasar import BUKAN_RUJUKAN, HERE, LUAR, perintah
from laporan import gabung_kembar
from naskah import Pemeriksaan
from rencana import (BahanRakit, HasilCek, _jarak_sub, _pangkas_tmp, _sampul_susun, alamat_bahan, angka_cetak,
                     bagian_akhir, bait_syair, batas_kepala, buat_bahan, pindah_malahiq, potong, profil_aktif,
                     rencana_cetak, sidik_cetak, tulis_bahan)

__all__ = [
    "BahanRakit", "GAYA", "HasilCek", "LATIN", "TANDA", "TANPA", "TAUTAN",
    "_jarak_sub", "_pangkas_tmp", "_sampul_susun",
    "adalah_mushaf", "alamat_bahan", "awal_halaman", "bagian_akhir", "batas_kepala", "cetak",
    "hindi", "judul_dua_baris", "kepala_tanpa_bukti", "kitab_dirujuk", "kunci_urut", "kurang_halaman",
    "periksa", "potong", "pustaka_judul_dulu", "rencana_cetak", "sel_angka", "sumber_tertimpa",
    "tulis_bahan", "ukuran_gambar", "urai_struktur",
]


def urai_struktur(folder: str | os.PathLike[str]) -> Pemeriksaan:
    """Urai struktur naskah (meta, blok, penunjuk, pustaka_baris, ayat_idx, ayat_matan) tanpa menjalankan pemeriksaan
    Shamela/PDF/naql/riset: dipakai `bukti` dan `pustaka` agar selesai dalam milidetik."""
    folder = Path(folder)
    _, baris = baca_naskah(folder)
    ctx = Pemeriksaan(folder=folder, meta={"berkas": folder.name}, verifikasi=False)
    urai_baris(ctx, baris)
    terapkan_model_gaya(ctx)
    angka_cetak(ctx)
    return ctx


def periksa(folder: str | os.PathLike[str]) -> HasilCek:
    """Urai dan periksa naskah di `folder`. Kembalikan HasilCek.
    Tahapannya urut; urutan itu juga urutan galat dan perhatian di laporan."""
    folder = Path(folder)
    naskah, baris = baca_naskah(folder)
    ctx = Pemeriksaan(folder=folder, meta={"berkas": folder.name})
    urai_baris(ctx, baris)
    cek_sesudah_naskah(ctx)
    terapkan_model_gaya(ctx)
    cek_bentuk(ctx)
    cek_minimal_rusak(ctx)
    quran = urutkan_fihris(ctx)
    cek_jumlah_kitab(ctx, quran)
    cek_kitab_pustaka(ctx)
    n_matan, n_fn = hitung_kata(ctx)
    cek_sampul(ctx)
    sumber = cek_bahan_sumber(ctx, naskah)
    cek_tata_letak(ctx)
    pindah_malahiq(ctx)
    profil = profil_aktif(ctx)
    angka_cetak(ctx)
    sidik_naskah = hashlib.sha256(naskah).hexdigest()
    d = buat_bahan(ctx, bait_syair(ctx.blok), profil, quran, sumber)
    cek_jumlah_halaman(ctx, d)
    ctx.perhatian, ctx.diterima, ctx.kode = periksa_riset(folder, baris, gabung_kembar(ctx.perhatian))
    sidik_isi = sidik_cetak(d)
    tanpa_bukti = _tanpa_bukti(ctx)
    return HasilCek(ctx, d, _laporan(ctx, n_matan, n_fn, tanpa_bukti, sidik_naskah, sidik_isi), sidik_naskah, sidik_isi,
                    tanpa_bukti)


def _tanpa_bukti(ctx: Pemeriksaan) -> list[str]:
    """Awal teks tiap catatan kaki tanpa bukti."""
    fn_teks = [(c, "".join(r.get("t", "") for r in c["runs"])) for c in ctx.catatan if not c.get("matan") and not c.get("farq")]
    return [norma.HARAKAT.sub("", t)[:60] for c, t in fn_teks if c["bukti"] == 0 and not c["pdf"]
            and not t.startswith(BUKAN_RUJUKAN) and (c["luar"] or not rujukan_halaman(t))]


def kepala_tanpa_bukti(n: int) -> str:
    return f"catatan kaki tanpa bukti (selain rujukan ayat dan rujukan kitab di atas): {n}"


def _laporan(
    ctx: Pemeriksaan, n_matan: int, n_fn: int, fn_tanpa: list[str], sidik_naskah: str, sidik_isi: str
) -> list[str]:
    """Baris laporan `cek`: ringkasan, GAGAL, perhatian, catatan kaki tanpa bukti."""
    blok, pustaka, catatan, ayat_idx = ctx.blok, ctx.pustaka, ctx.catatan, ctx.ayat_idx
    hadits_idx, galat, perhatian, folder = ctx.hadits_idx, ctx.galat, ctx.perhatian, ctx.folder
    aktif = [c for c in catatan if not c.get("matan")]
    n_bukti = sum(c["bukti"] for c in aktif)
    n_luar = sum(c["luar"] for c in aktif)
    n_pdf = sum(c["pdf"] for c in aktif)
    lap = [f"blok={len(blok)} | kata matan={n_matan} | catatan kaki={len(aktif)} ({n_fn} kata) | ayat={len(ayat_idx)} | hadits={len(hadits_idx)} | pustaka={len(pustaka)}",
           f"bukti dicek ke Shamela lokal: {n_bukti}{f' | ditunjuk di PDF (bukan bukti): {n_pdf}' if n_pdf else ''}"
           f"{f' | <<{LUAR}>> (tidak dicek mesin): {n_luar}' if n_luar else ''} | GAGAL: {len(galat)}"]
    belum = list(dict.fromkeys(ctx.belum_diunduh))
    if belum:
        assert folder is not None
        rel = folder.resolve().relative_to(HERE.parent.resolve()).as_posix()
        lap.append(f"  → {len(belum)} kitab belum diunduh; unduh semuanya sekaligus: "
                   + perintah("ambil " + (f'"{rel}"' if " " in rel else rel)))
    lap += [f"  ✗ {g}" for g in galat]
    lap.append(f"{KEPALA_PERHATIAN}: {len(perhatian)}")
    lap += [f"  ! {ctx.kode[p]} {p}" for p in perhatian]
    if ctx.diterima:
        lap.append(f"perhatian diterima (alasan di {RISET}, dinilai pemeriksa): {len(ctx.diterima)}")
        lap += [f"  ✓ {k} {p}\n      alasan: {alasan}" for k, p, alasan in ctx.diterima]
    lap.append(kepala_tanpa_bukti(len(fn_tanpa)))
    lap += [f"  - {f}" for f in fn_tanpa]
    lap.append(produk.baris(produk.CETAK, sidik_isi))
    lap.append(produk.baris(produk.NASKAH, sidik_naskah))
    return lap


def cetak(hasil: HasilCek) -> None:
    """Laporan `cek` ke layar: baris laporan dan perkiraan halaman."""
    print("\n".join(hasil.laporan))
    n = perkiraan_halaman(hasil.bahan)
    if n:
        isi, total, rinci = n
        print(f"perkiraan halaman isi (المقدمة s.d. الخاتمة): ±{isi}; seluruh PDF: ±{total} ("
              + ", ".join(f"{k} {v}" for k, v in rinci.items()) + f", isi {isi}) "
              "(kasar, dari jumlah kata; angka pasti = HALAMAN_ISI dan HALAMAN sesudah `rakit`)")
