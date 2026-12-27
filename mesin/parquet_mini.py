# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pembaca Parquet ringkas untuk katalog kitab (`_meta/book_metadata.parquet`) tanpa `pyarrow`.

Mendukung skema datar (kolom opsional/wajib), halaman v1/v2, penyandian PLAIN dan RLE/PLAIN_DICTIONARY,
tipe fisik BOOLEAN/INT32/INT64/FLOAT/DOUBLE/BYTE_ARRAY (UTF-8), serta kompresi UNCOMPRESSED/GZIP/ZSTD."""
from __future__ import annotations

import gzip
import importlib
import os
import struct
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

# Tipe fisik Parquet (parquet.thrift Type)
_BOOL, _INT32, _INT64, _FLOAT, _DOUBLE, _BYTE_ARRAY = 0, 1, 2, 4, 5, 6
# Kodek kompresi Parquet (CompressionCodec)
_UNCOMPRESSED, _GZIP, _ZSTD = 0, 2, 6
# Jenis halaman Parquet (PageType)
_DATA_PAGE, _DICT_PAGE, _DATA_PAGE_V2 = 0, 2, 3
# Penyandian Parquet (Encoding)
_PLAIN, _PLAIN_DICT, _RLE, _RLE_DICT = 0, 2, 3, 8


def _urai_zstd(data: bytes, panjang: int) -> bytes:
    """Dekompresi satu blok ZSTD memakai `compression.zstd` (Python 3.14+) atau `zstandard` (<3.14)."""
    if sys.version_info >= (3, 14):
        zstd = importlib.import_module("compression.zstd")
        return zstd.decompress(data)
    try:
        zstandard = importlib.import_module("zstandard")
    except ImportError as e:
        raise ImportError("zstandard") from e
    return zstandard.ZstdDecompressor().decompress(data, max_output_size=panjang)


def _dekompresi(codec: int, data: bytes, panjang: int) -> bytes:
    if codec == _UNCOMPRESSED:
        return data
    if codec == _GZIP:
        return gzip.decompress(data)
    if codec == _ZSTD:
        return _urai_zstd(data, panjang)
    raise ValueError(f"Kompresi Parquet tidak didukung: {codec}")


def _baca_varint(buf: memoryview, pos: int) -> tuple[int, int]:
    hasil = geser = 0
    while True:
        b = buf[pos]
        pos += 1
        hasil |= (b & 0x7F) << geser
        if not (b & 0x80):
            return hasil, pos
        geser += 7


def _baca_zigzag(buf: memoryview, pos: int) -> tuple[int, int]:
    v, pos = _baca_varint(buf, pos)
    return (v >> 1) ^ -(v & 1), pos


def _baca_nilai_thrift(buf: memoryview, pos: int, tipe: int) -> tuple[Any, int]:
    if tipe == 1:
        return True, pos
    if tipe == 2:
        return False, pos
    if tipe == 3:
        return struct.unpack_from("<b", buf, pos)[0], pos + 1
    if tipe in (4, 5, 6):
        return _baca_zigzag(buf, pos)
    if tipe == 7:
        return struct.unpack_from("<d", buf, pos)[0], pos + 8
    if tipe == 8:
        n, pos = _baca_varint(buf, pos)
        return bytes(buf[pos:pos + n]), pos + n
    if tipe in (9, 10):
        kepala = buf[pos]
        pos += 1
        n = (kepala >> 4) & 0xF
        et = kepala & 0xF
        if n == 15:
            n, pos = _baca_varint(buf, pos)
        keluar = []
        for _ in range(n):
            v, pos = _baca_nilai_thrift(buf, pos, et)
            keluar.append(v)
        return keluar, pos
    if tipe == 11:
        n, pos = _baca_varint(buf, pos)
        if n == 0:
            return {}, pos
        kv = buf[pos]
        pos += 1
        kt, vt = (kv >> 4) & 0xF, kv & 0xF
        keluar_map: dict[Any, Any] = {}
        for _ in range(n):
            k, pos = _baca_nilai_thrift(buf, pos, kt)
            v, pos = _baca_nilai_thrift(buf, pos, vt)
            keluar_map[k] = v
        return keluar_map, pos
    if tipe == 12:
        return _baca_struct_thrift(buf, pos)
    raise ValueError(f"Tipe Thrift Compact tidak dikenal: {tipe}")


def _baca_struct_thrift(buf: memoryview, pos: int) -> tuple[dict[int, Any], int]:
    hasil: dict[int, Any] = {}
    fid = 0
    while True:
        b = buf[pos]
        pos += 1
        if b == 0:
            return hasil, pos
        delta = (b >> 4) & 0xF
        tipe = b & 0xF
        if delta:
            fid += delta
        else:
            fid, pos = _baca_zigzag(buf, pos)
        hasil[fid], pos = _baca_nilai_thrift(buf, pos, tipe)


def _baca_rle_hybrid(buf: memoryview, pos: int, batas: int, lebar_bit: int, jumlah: int) -> tuple[list[int], int]:
    """Urai aliran RLE/Bit-Packing Hybrid Parquet sebanyak `jumlah` nilai (lebar bit `lebar_bit`)."""
    if lebar_bit == 0:
        return [0] * jumlah, batas
    out: list[int] = []
    append, extend = out.append, out.extend
    mask = (1 << lebar_bit) - 1
    lebar_byte = (lebar_bit + 7) // 8
    from_bytes = int.from_bytes
    while len(out) < jumlah and pos < batas:
        header, pos = _baca_varint(buf, pos)
        if header & 1:
            n_grup = header >> 1
            sisa = jumlah - len(out)
            for _ in range(n_grup):
                acc = from_bytes(buf[pos:pos + lebar_bit], "little")
                pos += lebar_bit
                if sisa >= 8:
                    extend((
                        acc & mask,
                        (acc >> lebar_bit) & mask,
                        (acc >> (lebar_bit * 2)) & mask,
                        (acc >> (lebar_bit * 3)) & mask,
                        (acc >> (lebar_bit * 4)) & mask,
                        (acc >> (lebar_bit * 5)) & mask,
                        (acc >> (lebar_bit * 6)) & mask,
                        (acc >> (lebar_bit * 7)) & mask,
                    ))
                    sisa -= 8
                else:
                    for _k in range(sisa):
                        append(acc & mask)
                        acc >>= lebar_bit
                    sisa = 0
                    break
        else:
            # RLE run: (header >> 1) pengulangan satu nilai LE sepanjang lebar_byte
            ulang = min(header >> 1, jumlah - len(out))
            val = from_bytes(buf[pos:pos + lebar_byte], "little")
            pos += lebar_byte
            extend([val] * ulang)
    if len(out) != jumlah:
        raise ValueError(f"Aliran RLE Parquet kurang nilai ({len(out)} < {jumlah})")
    return out, pos


def _baca_plain(buf: memoryview, pos: int, tipe: int, jumlah: int, teks: bool) -> tuple[list[Any], int]:
    if jumlah == 0:
        return [], pos
    if tipe == _INT64:
        akhir = pos + jumlah * 8
        return list(struct.unpack_from(f"<{jumlah}q", buf, pos)), akhir
    if tipe == _INT32:
        akhir = pos + jumlah * 4
        return list(struct.unpack_from(f"<{jumlah}i", buf, pos)), akhir
    if tipe == _FLOAT:
        akhir = pos + jumlah * 4
        return list(struct.unpack_from(f"<{jumlah}f", buf, pos)), akhir
    if tipe == _DOUBLE:
        akhir = pos + jumlah * 8
        return list(struct.unpack_from(f"<{jumlah}d", buf, pos)), akhir
    if tipe == _BOOL:
        n_byte = (jumlah + 7) // 8
        mentah = buf[pos:pos + n_byte]
        out = [bool((mentah[i >> 3] >> (i & 7)) & 1) for i in range(jumlah)]
        return out, pos + n_byte
    if tipe == _BYTE_ARRAY:
        out_ba: list[Any] = []
        for _ in range(jumlah):
            n = struct.unpack_from("<I", buf, pos)[0]
            pos += 4
            pot = bytes(buf[pos:pos + n])
            pos += n
            out_ba.append(pot.decode("utf-8") if teks else pot)
        return out_ba, pos
    raise ValueError(f"Tipe fisik Parquet tidak didukung: {tipe}")


def _baca_kolom_chunk(
    buf: memoryview, meta: dict[int, Any], opsional: bool, teks: bool
) -> list[Any]:
    tipe: int = meta[1]
    codec: int = meta[4]
    total_nilai: int = meta[5]
    data_off: int = meta[9]
    dict_off: int | None = meta.get(11)
    pos = dict_off if dict_off is not None and dict_off < data_off else data_off

    kamus: list[Any] | None = None
    hasil: list[Any] = []
    while len(hasil) < total_nilai:
        hdr, pos = _baca_struct_thrift(buf, pos)
        jenis = hdr[1]
        uncomp = hdr[2]
        comp = hdr[3]
        blok = buf[pos:pos + comp]
        pos += comp

        if jenis == _DICT_PAGE:
            dph = hdr[7]
            isi = memoryview(_dekompresi(codec, bytes(blok), uncomp))
            kamus, _ = _baca_plain(isi, 0, tipe, dph[1], teks)
            continue

        if jenis == _DATA_PAGE:
            dph = hdr[5]
            n_hal: int = dph[1]
            enc: int = dph[2]
            isi = memoryview(_dekompresi(codec, bytes(blok), uncomp))
            p = 0
            if opsional:
                n_def = struct.unpack_from("<I", isi, p)[0]
                p += 4
                def_levels, _ = _baca_rle_hybrid(isi, p, p + n_def, 1, n_hal)
                p += n_def
                n_ada = sum(def_levels)
            else:
                def_levels = None
                n_ada = n_hal
            nilai = _urai_nilai_halaman(isi, p, len(isi), tipe, enc, n_ada, teks, kamus)
        elif jenis == _DATA_PAGE_V2:
            dph2 = hdr[8]
            n_hal = dph2[1]
            n_null = dph2[2]
            enc = dph2[4]
            n_def = dph2[5]
            n_rep = dph2[6]
            kompres = dph2.get(7, True)
            p = n_rep
            if opsional and n_def:
                def_levels, _ = _baca_rle_hybrid(blok, p, p + n_def, 1, n_hal)
            else:
                def_levels = None
            p += n_def
            sisa = bytes(blok[p:])
            isi = memoryview(_dekompresi(codec, sisa, uncomp - p) if kompres else sisa)
            nilai = _urai_nilai_halaman(isi, 0, len(isi), tipe, enc, n_hal - n_null, teks, kamus)
        else:
            raise ValueError(f"Jenis halaman Parquet tidak didukung: {jenis}")

        if def_levels is None:
            hasil.extend(nilai)
        else:
            it = iter(nilai)
            hasil.extend(next(it) if d else None for d in def_levels)
    return hasil


def _urai_nilai_halaman(
    isi: memoryview,
    pos: int,
    batas: int,
    tipe: int,
    enc: int,
    n_ada: int,
    teks: bool,
    kamus: list[Any] | None,
) -> list[Any]:
    if n_ada == 0:
        return []
    if enc == _PLAIN:
        nilai, _ = _baca_plain(isi, pos, tipe, n_ada, teks)
        return nilai
    if enc in (_PLAIN_DICT, _RLE_DICT):
        if kamus is None:
            raise ValueError("Halaman kamus Parquet tidak ditemukan sebelum halaman data")
        lebar_bit = isi[pos]
        indeks, _ = _baca_rle_hybrid(isi, pos + 1, batas, lebar_bit, n_ada)
        return [kamus[i] for i in indeks]
    if enc == _RLE and tipe == _BOOL:
        n_byte = struct.unpack_from("<I", isi, pos)[0]
        bits, _ = _baca_rle_hybrid(isi, pos + 4, pos + 4 + n_byte, 1, n_ada)
        return [bool(b) for b in bits]
    raise ValueError(f"Penyandian Parquet tidak didukung: {enc}")


_FIELD_REPETITION_TYPE = 3
_FIELD_NAME = 4
_FIELD_NUM_CHILDREN = 5
_FIELD_CONVERTED_TYPE = 6
_FIELD_LOGICAL_TYPE = 10
_REPETITION_REQUIRED = 0
_REPETITION_REPEATED = 2
_CONVERTED_UTF8 = 0
_LOGICAL_STRING = 1


def _info_skema(footer: dict[int, Any]) -> dict[str, tuple[bool, bool]]:
    """{nama_kolom: (opsional?, teks_utf8?)} untuk kolom daun skema datar Parquet."""
    out: dict[str, tuple[bool, bool]] = {}
    for elem in footer.get(2, [])[1:]:
        if elem.get(_FIELD_NUM_CHILDREN) or elem.get(_FIELD_REPETITION_TYPE) == _REPETITION_REPEATED:
            raise ValueError("Skema Parquet bersarang/berulang tidak didukung")
        nama = elem[_FIELD_NAME].decode("utf-8")
        opsional = elem.get(_FIELD_REPETITION_TYPE, 1) != _REPETITION_REQUIRED
        teks = (
            elem.get(_FIELD_CONVERTED_TYPE) == _CONVERTED_UTF8
            or (isinstance(elem.get(_FIELD_LOGICAL_TYPE), dict) and _LOGICAL_STRING in elem[_FIELD_LOGICAL_TYPE])
        )
        out[nama] = (opsional, teks)
    return out


def baca_baris(jalur: str | os.PathLike[str], kolom: Sequence[str] | None = None) -> list[dict[str, Any]]:
    """Baca berkas Parquet datar menjadi daftar `{kolom: nilai}` (hanya kolom yang diminta)."""
    mentah = Path(jalur).read_bytes()
    if len(mentah) < 12 or mentah[:4] != b"PAR1" or mentah[-4:] != b"PAR1":
        raise ValueError(f"Bukan berkas Parquet yang sah: {jalur}")
    panjang_footer = struct.unpack_from("<I", mentah, len(mentah) - 8)[0]
    awal_footer = len(mentah) - 8 - panjang_footer
    if awal_footer < 4:
        raise ValueError(f"Panjang footer Parquet tidak sah: {jalur}")
    buf = memoryview(mentah)
    footer, _ = _baca_struct_thrift(buf, awal_footer)
    skema = _info_skema(footer)
    dipilih = list(skema) if kolom is None else list(kolom)
    perlu = set(dipilih)
    hilang = [k for k in dipilih if k not in skema]
    if hilang:
        raise KeyError(f"Kolom Parquet tidak ada: {hilang}")

    kolom_data: dict[str, list[Any]] = {k: [] for k in dipilih}
    for rg in footer.get(4, []):
        for col in rg.get(1, []):
            meta = col[3]
            nama = b".".join(meta[3]).decode("utf-8")
            if nama not in perlu:
                continue
            opsional, teks = skema[nama]
            kolom_data[nama].extend(_baca_kolom_chunk(buf, meta, opsional, teks))

    n_baris = len(kolom_data[dipilih[0]]) if dipilih else 0
    return [{k: kolom_data[k][i] for k in dipilih} for i in range(n_baris)]
