# SPDX-License-Identifier: AGPL-3.0-or-later
# Sisipan bergaya kitab cetak lama (hitam putih, garis tipis atau ganda 0,75 pt, tanpa latar, rapat): kotak #T dan butir
# daftar #-. Di-dot-source rakit.ps1 dan memakai $word, $doc, $sel, $DATA, $RENCANA, Para, Runs, Tulis, HalamanBaru, dan
# ukuran huruf profil miliknya. Label, nomor, dan judul kotak sudah diputuskan olah.py (_baris_kotak, _baris_daftar).

# Kotak = paragraf berbingkai, bukan kotak teks: Word menolak catatan kaki di kotak teks, dan bingkai paragraf ikut
# terpotong pindah halaman. Sisi garis COM = sisi fisik halaman, juga di paragraf kanan-ke-kiri (-1 atas, -2 kiri,
# -3 bawah, -4 kanan). Paragraf bersebelahan yang garisnya sama digabung Word jadi satu bingkai (judul + teks kotak).
# jenis -> sisi bergaris, LineStyle (1 tunggal, 7 ganda)
$KOTAK = @{
    'فائدة' = @(-1, -2, -3, -4), 1
    'تنبيه' = @(-1, -3), 7
    'تعريف' = @(-1, -2, -3, -4), 7
    'خلاصة' = @(-1, -3), 1
}
$JOROK_DAFTAR = 1.0                                    # cm tiap tingkat daftar, juga lebar jorok gantung «أ-»

# Garis dipasang sesudah teks kotak selesai ditulis, pada rentang paragrafnya: paragraf baru sesudah TypeParagraph
# mewarisi garis paragraf sebelumnya dan masuk bingkainya, lalu Borders.Enable = 0 di paragraf baru itu menghapus
# garis seluruh bingkai (diukur di Word)
function Bingkai($pf, $jenis) {
    $sisi, $gaya = $KOTAK[[string]$jenis]
    foreach ($s in $sisi) { $g = $pf.Borders.Item($s); $g.LineStyle = $gaya; $g.LineWidth = 6; $g.Color = 0 }   # 6 = 0,75 pt
    $pf.Borders.DistanceFromTop = 1; $pf.Borders.DistanceFromBottom = 1
    $pf.Borders.DistanceFromLeft = 4; $pf.Borders.DistanceFromRight = 4
    $pf.LeftIndent = 5; $pf.RightIndent = 5             # garis tegak di dalam bidang teks, bukan di tepi kertas
}

function Tulis-Kotak($i, $pb) {
    $blk = $DATA.blok[$i]
    if ($i -gt 0 -and $DATA.blok[$i - 1].kotak) {      # celah 4 pt: dua kotak berturut-turut tidak digabung Word
        Para 1 0 0; $sel.ParagraphFormat.LineSpacingRule = 4; $sel.ParagraphFormat.LineSpacing = 4; $sel.TypeParagraph()
    }
    $atas = 4; $awal = $sel.Start
    if ($blk.kotak.judul) {                             # judul tebal di tengah, menempel ke teks kotaknya
        Para 1 $atas 0; HalamanBaru $pb
        $sel.ParagraphFormat.KeepWithNext = -1
        Tulis ([string]$blk.kotak.judul) $TJ $uMatan 1 0
        $sel.TypeParagraph(); $atas = 0; $pb = $false
    }
    Para 3 $atas 0; HalamanBaru $pb
    $sel.ParagraphFormat.SpaceAfter = 4
    Runs $blk.runs $uMatan $false
    $sel.TypeParagraph()
    Bingkai $doc.Range($awal, $sel.Start - 1).ParagraphFormat $blk.kotak.jenis
}

# butir daftar: tingkat n menjorok (n-1) langkah dari kanan; label «أ-»/«١-» di jorok gantung selebar satu langkah,
# «أولًا:» tebal mengawali teks tanpa jorok gantung. Label gantung = tab, «أ-», tab: tab pertama ke penanda rata-akhir
# $SELA_DAFTAR sebelum teks (label menempel ke teks, jaraknya sama untuk «أ» yang sempit dan «ب» yang lebar), tab kedua
# ke awal teks. Sisi awal paragraf kanan-ke-kiri = LeftIndent COM: RightIndent tercetak di sisi kiri halaman (diukur
# di PDF); posisi tab diukur dari sisi awal itu, dan rata kanan (2) di paragraf kanan-ke-kiri = ujung label di penanda
$SELA_DAFTAR = 0.15                                    # cm antara ujung label «أ-» dan awal teks butir
function Tulis-Butir($i, $pb) {
    $blk = $DATA.blok[$i]; $d = $blk.daftar
    $w = $word.CentimetersToPoints($JOROK_DAFTAR)
    Para 3 0 0; HalamanBaru $pb
    $pf = $sel.ParagraphFormat
    $pf.TabStops.ClearAll()                             # paragraf baru mewarisi penanda tab butir sebelumnya
    if ($d.gantung) {
        $teks = [single]($w * $d.tingkat)
        $pf.LeftIndent = $teks; $pf.FirstLineIndent = [single](-$w)
        [void]$pf.TabStops.Add([single]($teks - $word.CentimetersToPoints($SELA_DAFTAR)), 2)
        [void]$pf.TabStops.Add($teks, 0)
    }
    else { $pf.LeftIndent = [single]($w * ($d.tingkat - 1)) }
    Runs $blk.runs $uMatan $false
    if ($i -in @($RENCANA.tempel)) { $sel.ParagraphFormat.KeepWithNext = -1 }
    $sel.TypeParagraph()
}
