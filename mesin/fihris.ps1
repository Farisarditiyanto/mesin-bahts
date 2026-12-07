# SPDX-License-Identifier: AGPL-3.0-or-later
# فهرس sesudah isi selain المصادر dan الموضوعات: الآيات dan الأحاديث.
# Di-dot-source rakit.ps1 dan memakai $word, $doc, $sel, $sec, Para, Tulis, Tabel, Sel, Huruf, Angka, Hal,
# serta huruf/ukuran profil miliknya. Yang dicetak, urutan, judul, dan bentuk tiap فهرس sudah diputuskan
# olah.bagian_akhir ($bg = satu butir $RENCANA.bagian); di sini hanya cara menulisnya.
# Tiap penulis mencatat tempat nomor halamannya lewat Catat-Isian; rakit.ps1 bagian 4 memanggil Isi-Fihris sampai tetap.

$script:isian = New-Object System.Collections.ArrayList
# satu isian: halaman bookmark $k (beberapa digabung «، »), ditulis di bookmark $tujuan.bm atau sel $tujuan.tbl/r/c
function Catat-Isian($k, $rentang, $tujuan) { [void]$script:isian.Add(@{ k = @($k); t = $tujuan; lama = $null }) }

# Isi tiap nomor halaman فهرس yang berubah; kembalikan jumlah yang berubah (0 = sudah tetap)
function Isi-Fihris {
    $ubah = 0
    foreach ($e in $script:isian) {
        $hal = @($e.k | ForEach-Object { Hal $_ } | Select-Object -Unique)
        $pg = Angka ($hal -join '، ')
        if ($e.lama -eq $pg) { continue }
        $e.lama = $pg; $ubah++
        $t = $e.t
        if ($t.bm) { $x = $doc.Bookmarks.Item($t.bm).Range; $x.Text = $pg; [void]$doc.Bookmarks.Add($t.bm, $x) }
        else { Sel $t.tbl $t.r $t.c $pg 1 ([int]$t.tebal) }
    }
    return $ubah
}

# akhiri baris bertitik-titik (spasi + tab titik + spasi + nomor halaman berbookmark + Catat-Isian + pindah baris)
function Tutup-Titik($k, $rentang, $tebal = 0, $spasi = $true) {
    if ($spasi) { Tulis ' ' $TA $uMatan $tebal 0 }
    TabTitik $uMatan $tebal
    if ($spasi) { Tulis ' ' $TA $uMatan $tebal 0 }
    $awal = $sel.Start; Tulis (Angka '00') $TA $uMatan $tebal 0
    $bm = "fi_$($script:isian.Count)"
    [void]$doc.Bookmarks.Add($bm, $doc.Range($awal, $sel.Start))
    Catat-Isian $k $rentang @{ bm = $bm }
    $sel.TypeParagraph()
}

# satu baris «teks (kecil) ...... ص» tanpa tabel: titik-titik sampai nomor halaman di tepi kiri; $kecil (راوٍ/قائل) dalam
# kurung sebesar catatan kaki
function Baris-Titik($teks, $kecil, $k, $rentang) {
    Para 3 0 0
    $pf = $sel.ParagraphFormat; $pf.Alignment = 0; $pf.SpaceAfter = 6
    $pf.TabStops.ClearAll(); [void]$pf.TabStops.Add($LEBAR_TEKS, 2, 1)   # 2 = rata ujung (kiri di teks kanan-ke-kiri), 1 = titik-titik
    Tulis $teks $TA $uMatan 0 0
    if ($kecil) { Tulis (' (' + $kecil + ')') $TA $uCatatan 0 0 }
    Tutup-Titik $k $rentang
}

# judul kelompok di dalam فهرس tanpa tabel («حرف الهمزة»): tengah, tebal, menempel ke baris pertamanya
function Judul-Kelompok($teks, $pertama) {
    Para 1 $(if ($pertama) { 0 } else { 12 }) 0
    $sel.ParagraphFormat.SpaceAfter = 6; $sel.ParagraphFormat.KeepWithNext = -1
    Tulis $teks $TJ $uJudulSub 1 0
    $sel.TypeParagraph()
}

# kepala tabel فهرس bergaris penuh (juga الموضوعات di rakit.ps1): berlatar abu-abu muda, tebal huruf judul, diulang di
# halaman sambungan. Tabel terbuka (Garis-Terbuka) tidak memakainya
function Kepala-Abu($tbl) {
    $baris = $tbl.Rows(1)
    Huruf $baris.Range.Font $TJ; $baris.Range.Font.Bold = 1
    $baris.Shading.BackgroundPatternColor = 14277081      # abu-abu muda (RGB 217,217,217)
    $baris.HeadingFormat = -1
}

# tabel bergaris dengan kepala berlatar abu-abu (seperti #J), diulang di halaman sambungan
function Tabel-Kepala($baris, $lebar, $kepala) {
    $tbl = Tabel ($baris + 1) $lebar 1
    for ($c = 1; $c -le $kepala.Count; $c++) { Sel $tbl 1 $c $kepala[$c - 1] 1 1 }
    Kepala-Abu $tbl
    return $tbl
}

# sel ayat «﴿potongan﴾»: huruf mushaf hanya untuk kata-kata ayat; titik-titik « ...» tetap huruf matan (huruf mushaf
# tidak punya titik)
function Sel-Ayat($tbl, $r, $c, $pot, $ekor) {
    $rg = $tbl.Cell($r, $c).Range; $rg.Text = '﴿' + $pot + '﴾' + $ekor; $rg.ParagraphFormat.Alignment = 3
    $nq = if ($pot.EndsWith(' ...')) { $pot.Length - 4 } else { $pot.Length }
    $q = $tbl.Cell($r, $c).Range; $q.SetRange($rg.Start + 1, $rg.Start + 1 + $nq); Huruf $q.Font $QF $uAyat
}

# فهرس الآيات: satu baris per ayat (ayat yang sama di beberapa tempat = satu baris), urut mushaf. Bentuk $bg.bentuk:
# tabel = الآية | السورة | رقمها | الصفحة; surah = السورة (digabung per surat) | الآية «… الآية n» | الصفحة;
# baris_surah = الآية | رقمها | الصفحة dengan baris surat «٢- سورة البقرة» selebar tabel;
# terbuka = kolom tabel tanpa garis tegak, garis hanya di atas/bawah kepala dan di akhir tabel
function Fihris-Ayat($bg) {
    $urut = @($RENCANA.fihris_ayat)
    switch ($bg.bentuk) {
    'surah' {
        $tAy = Tabel-Kepala $urut.Count @(2.6, 10.4, 2.0) @('السورة', 'الآية', 'الصفحة')
        $r = 1
        foreach ($a in $urut) {
            $r++
            Sel-Ayat $tAy $r 2 $a.pot (' الآية ' + (Angka $a.a))
            Huruf ($tAy.Cell($r, 2).Range.Font) $null $uCatatan   # contoh: sel ayat kecil (14)
            Sel $tAy $r 1 $a.surah 1 0
            Sel $tAy $r 3 (Angka '00') 1 0
            Catat-Isian $a.bm $false @{ tbl = $tAy; r = $r; c = 3; tebal = 1 }
        }
        Huruf ($tAy.Rows(1).Range.Font) $TJ
        $akhirS = $urut.Count + 1                        # gabung sel السورة yang sama, dari bawah supaya nomor baris tetap
        for ($r = $urut.Count + 1; $r -ge 2; $r--) {
            $atas = if ($r -gt 2) { $urut[$r - 3].s } else { -1 }
            if ($atas -ne $urut[$r - 2].s) {
                if ($akhirS -gt $r) {
                    $tAy.Cell($r, 1).Merge($tAy.Cell($akhirS, 1))
                    Sel $tAy $r 1 $urut[$r - 2].surah 1 0
                }
                $tAy.Cell($r, 1).VerticalAlignment = 1; $akhirS = $r - 1
            }
        }
    }
    'baris_surah' {
        $surat = @($urut | ForEach-Object { $_.s } | Select-Object -Unique)
        $tAy = Tabel-Kepala ($urut.Count + $surat.Count) @(10.0, 2.5, 2.5) @('الآية', 'رقمها', 'الصفحة')
        $r = 1; $sTadi = -1; $gabung = @()
        foreach ($a in $urut) {
            if ($a.s -ne $sTadi) {                       # baris surat: digabung selebar tabel sesudah semua sel ditulis
                $r++; $sTadi = $a.s; $gabung += , @($r, ((Angka $a.s) + '- سورة ' + $a.surah))
            }
            $r++
            Sel-Ayat $tAy $r 1 $a.pot ''
            Sel $tAy $r 2 (Angka $a.a) 1 0
            Sel $tAy $r 3 (Angka '00') 1 0
            Catat-Isian $a.bm $false @{ tbl = $tAy; r = $r; c = 3; tebal = 0 }
        }
        foreach ($g in $gabung) {
            $tAy.Cell($g[0], 1).Merge($tAy.Cell($g[0], 3))
            Sel $tAy $g[0] 1 $g[1] 1 1
            $tAy.Rows($g[0]).Range.ParagraphFormat.KeepWithNext = -1
        }
    }
    default {                                            # tabel dan terbuka
        $tAy = Tabel ($urut.Count + 1) @(7.9, 2.6, 2.5, 2.0) $(if ($bg.bentuk -eq 'terbuka') { 0 } else { 1 })
        Sel $tAy 1 1 'الآية' 1 1; Sel $tAy 1 2 'السورة' 1 1; Sel $tAy 1 3 'رقمها' 1 1; Sel $tAy 1 4 'الصفحة' 1 1
        $r = 1
        foreach ($a in $urut) {
            $r++
            Sel-Ayat $tAy $r 1 $a.pot ''
            Sel $tAy $r 2 $a.surah 1 0; Sel $tAy $r 3 (Angka $a.a) 1 0
            Sel $tAy $r 4 (Angka '00') 1 0
            Catat-Isian $a.bm $false @{ tbl = $tAy; r = $r; c = 4; tebal = 0 }
        }
        if ($bg.bentuk -eq 'terbuka') { Garis-Terbuka $tAy } else { Kepala-Abu $tAy }
    }
    }
}

# tabel tanpa garis (bentuk terbuka): garis mendatar hanya di atas dan bawah kepala dan di akhir tabel; kepala diulang
function Garis-Terbuka($tbl) {
    foreach ($g in @(@(1, -1), @(1, -3), @($tbl.Rows.Count, -3))) { $x = $tbl.Rows($g[0]).Borders.Item($g[1]); $x.LineStyle = 1; $x.LineWidth = 6 }
    $tbl.Rows(1).HeadingFormat = -1
}

# فهرس الأحاديث (jenis hadits) dan فهرس الآثار (jenis atsar, selalu titik dengan القائل): bentuk $bg.bentuk
# terbuka = طرف | الراوي | الصفحة tanpa garis tegak (Garis-Terbuka); tabel = kolom yang sama bergaris penuh; ringkas =
# الأحاديث | الصفحة; titik = «طرف ...... ص», atau «طرف (الراوي) ...... ص» kalau $bg.rawi; huruf = sama, dikelompokkan
# per حرف ($bg.kelompok)
function Fihris-Hadits($bg) {
    $baris = @($DATA.($bg.jenis))
    $kunci = { param($h) $ks = @($h.k); if ($h.lagi) { $ks += $h.lagi }; , $ks }
    if ($bg.bentuk -in 'terbuka', 'tabel', 'ringkas') {
        $ringkas = $bg.bentuk -eq 'ringkas'
        $cH = if ($ringkas) { 2 } else { 3 }
        if ($ringkas) { $tHd = Tabel ($baris.Count + 1) @(7.5, 7.5) 1; Sel $tHd 1 1 'الأحاديث' 1 1; Sel $tHd 1 2 'الصفحة' 1 1; Huruf ($tHd.Rows(1).Range.Font) $TJ }
        else { $tHd = Tabel ($baris.Count + 1) @(8.6, 4.4, 2.0) $(if ($bg.bentuk -eq 'terbuka') { 0 } else { 1 }); Sel $tHd 1 1 $bg.kolom 1 1; Sel $tHd 1 2 'الراوي' 1 1; Sel $tHd 1 3 'الصفحة' 1 1 }
        if ($bg.bentuk -eq 'terbuka') { Garis-Terbuka $tHd } else { Kepala-Abu $tHd }
        $r = 1
        foreach ($h in $baris) {
            $r++
            if ($ringkas) { Sel $tHd $r 1 ('(' + $h.t + ')') 3 0; Huruf ($tHd.Cell($r, 1).Range.Font) $null 12 } else { Sel $tHd $r 1 ('«' + $h.t + '»') 3 0; Sel $tHd $r 2 $h.r 1 0 }
            Sel $tHd $r $cH (Angka '00') 1 0
            Catat-Isian (& $kunci $h) $false @{ tbl = $tHd; r = $r; c = $cH; tebal = [int]$ringkas }
        }
        return
    }
    $i = 0
    foreach ($h in $baris) {
        if ($bg.kelompok -and $bg.kelompok[$i]) { Judul-Kelompok $bg.kelompok[$i] ($i -eq 0) }
        Baris-Titik $h.t $(if ($bg.rawi) { $h.r }) (& $kunci $h) $false
        $i++
    }
}
