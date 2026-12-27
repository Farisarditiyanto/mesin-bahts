# SPDX-License-Identifier: AGPL-3.0-or-later
# Post-pass Word COM ringkas dari draft.docx (dibangun ooxml.py): tata sampul/@templat, penomoran catatan kaki tiap
# halaman, BarisPendek, pembaruan {P:} dan فهرس, pemeriksaan kepala, penyematan font, serta ekspor .docx + .pdf.
# Dipanggil oleh rakit.py; jangan dijalankan langsung.
param(
    [Parameter(Mandatory)][string]$Build,        # dipertahankan demi kontrak uji_integritas.py
    [Parameter(Mandatory)][string]$Draft,
    [Parameter(Mandatory)][string]$Meta,
    [Parameter(Mandatory)][string]$Hasil,
    [Parameter(Mandatory)][string]$Laporan,
    [Parameter(Mandatory)][string]$PdfKhulasah,
    [Parameter(Mandatory)][string]$Kunci,
    [Parameter(Mandatory)][string]$Galat
)
$ErrorActionPreference = 'Stop'
if ([Console]::IsOutputRedirected) {
    $keluar = New-Object IO.StreamWriter([Console]::OpenStandardOutput(), (New-Object Text.UTF8Encoding $false))
    $keluar.AutoFlush = $true; [Console]::SetOut($keluar)
}
trap {
    $berkasGalat = if ($_.InvocationInfo.ScriptName) { Split-Path -Leaf $_.InvocationInfo.ScriptName } else { 'rakit.ps1' }
    [IO.File]::WriteAllText($Galat, "$($_.Exception.Message) ($berkasGalat baris $($_.InvocationInfo.ScriptLineNumber))", (New-Object Text.UTF8Encoding $false))
    break
}
$dir = $PSScriptRoot
. "$dir\word.ps1"
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$PP = Get-Content -LiteralPath $Meta -Raw -Encoding UTF8 | ConvertFrom-Json
$Out = Join-Path $Hasil ([string]$PP.berkas)
$TA = [string]$PP.ta
$TJ = [string]$PP.tj
$HINDI = [bool]$PP.hindi
$ABJAD = [bool]$PP.abjad
$ULANG = [int]$PP.ulang
$KEPALA = [string]$PP.kepala
$JUDUL_KEPALA = [string]$PP.kepala_judul
$LEBAR_TEKS = [single]$PP.lebar_pt
$HURUF_KEPALA = 'Sakkal Majalla'
$HURUF_NOMOR = 'أبتثجحخدذرزسشصضطظعغفقكلمنهوي'
$GESER_CATATAN = -0.1, -0.2, -0.3, 0.1, 0.2

function Angka($s) {
    $s = [string]$s
    if (-not $HINDI -or -not $s) { return $s }
    $c = $s.ToCharArray(); $ubah = $false
    for ($k = 0; $k -lt $c.Length; $k++) {
        $ch = $c[$k]
        if ($ch -ge '0' -and $ch -le '9') { $c[$k] = [char](0x0660 + [int]$ch - 48); $ubah = $true }
    }
    if ($ubah) { return [string]::new($c) }
    return $s
}
function Huruf($font, $nama, $ukuran, $tebal = $null) {
    if ($null -ne $nama) { $font.Name = $nama; $font.NameBi = $nama }
    if ($null -ne $ukuran) { $font.Size = [single]$ukuran; $font.SizeBi = [single]$ukuran }
    if ($null -ne $tebal) { $font.Bold = $tebal; $font.BoldBi = $tebal }
}
function Huruf-Kepala($font, $ukuran) { Huruf $font $TA ([single]$ukuran) 1; $font.NameBi = $HURUF_KEPALA }
function Kecilkan-Paragraf($p, $resetPbb = $true) {
    Huruf $p.Range.Font $null 1
    $p.SpaceBefore = 0; $p.SpaceAfter = 0; $p.LineSpacingRule = 4; $p.LineSpacing = 1
    if ($resetPbb) { $p.PageBreakBefore = 0 }
}
function SalinGaya($asal, $tujuan) {
    $n = [Math]::Min($asal.Paragraphs.Count, $tujuan.Paragraphs.Count)
    for ($i = 1; $i -le $n; $i++) {
        $pa = $asal.Paragraphs($i); $pt = $tujuan.Paragraphs($i)
        $pt.Format = $pa.Format
        $fa = $pa.Range.Font; $ft2 = $pt.Range.Font; $T = 9999999
        if ($fa.Size -ne $T) { $ft2.Size = [single]$fa.Size }; if ($fa.SizeBi -ne $T) { $ft2.SizeBi = [single]$fa.SizeBi }
        if ($fa.Bold -ne $T) { $ft2.Bold = $fa.Bold }; if ($fa.BoldBi -ne $T) { $ft2.BoldBi = $fa.BoldBi }
        if ($fa.Italic -eq -1) { $ft2.Italic = -1 }; if ($fa.ItalicBi -eq -1) { $ft2.ItalicBi = -1 }
        if ($fa.NameAscii) { $ft2.NameAscii = $fa.NameAscii }; if ($fa.NameOther) { $ft2.NameOther = $fa.NameOther }; if ($fa.NameBi) { $ft2.NameBi = $fa.NameBi }
    }
}
function Seimbang($p, $uk, $kecil) {
    while ($uk -gt $kecil -and $p.Range.ComputeStatistics(1) -gt 1) { $uk -= 2; Huruf $p.Range.Font $null $uk }
    $n = $p.Range.ComputeStatistics(1); if ($n -le 1) { return }
    $pf = $p.Range.ParagraphFormat
    $lo = 0; $hi = 30
    while ($lo -lt $hi) {
        $mid = [int][Math]::Ceiling(($lo + $hi) / 2)
        $t = [single]($mid * 6); $pf.LeftIndent = $t; $pf.RightIndent = $t
        if ($p.Range.ComputeStatistics(1) -gt $n) { $hi = $mid - 1 } else { $lo = $mid }
    }
    $t = [single]($lo * 6); $pf.LeftIndent = $t; $pf.RightIndent = $t
}
function TambalBookmarkXml($xml, $nm, $ubahBm) {
    $ns = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    $bms = $xml.SelectNodes('//w:bookmarkStart', $nm)
    for ($idx = 0; $idx -lt $bms.Count; $idx++) {
        $bm = $bms.Item($idx)
        $nama = $bm.GetAttribute('name', $ns)
        if (-not $ubahBm.ContainsKey($nama)) { continue }
        $bid = $bm.GetAttribute('id', $ns)
        $teksBaru = [string]$ubahBm[$nama]
        $terisi = $false
        $sib = $bm.NextSibling
        while ($sib) {
            if ($sib.LocalName -eq 'bookmarkEnd' -and $sib.GetAttribute('id', $ns) -eq $bid) { break }
            if ($sib.LocalName -eq 'r') {
                $tNode = $sib.SelectSingleNode('w:t', $nm)
                if ($tNode) {
                    if (-not $terisi) {
                        $tNode.InnerText = $teksBaru
                        if ($teksBaru.Length -gt 0 -and ($teksBaru[0] -eq ' ' -or $teksBaru[$teksBaru.Length - 1] -eq ' ' -or $teksBaru.Contains('  '))) {
                            $tNode.SetAttribute('space', 'http://www.w3.org/XML/1998/namespace', 'preserve')
                        }
                        $terisi = $true
                    } else {
                        $tNode.InnerText = ''
                    }
                }
            }
            $sib = $sib.NextSibling
        }
    }
}
function TambalZipGabungan($jalurZip, $ubahFn, $ubahBm, $ubahRuj) {
    $ns = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    $zip = [IO.Compression.ZipFile]::Open($jalurZip, [IO.Compression.ZipArchiveMode]::Update)
    try {
        $idKeTeks = @{}
        if ($ubahFn.Count -gt 0 -or $ubahBm.Count -gt 0) {
            $entDoc = $zip.GetEntry('word/document.xml')
            $sr = New-Object IO.StreamReader($entDoc.Open(), [Text.Encoding]::UTF8); $xmlDoc = [xml]$sr.ReadToEnd(); $sr.Close()
            $nm = New-Object Xml.XmlNamespaceManager($xmlDoc.NameTable); $nm.AddNamespace('w', $ns)
            if ($ubahFn.Count -gt 0) {
                $refs = $xmlDoc.SelectNodes('//w:footnoteReference', $nm)
                for ($idx = 0; $idx -lt $refs.Count; $idx++) {
                    $urutan = $idx + 1
                    if (-not $ubahFn.ContainsKey($urutan)) { continue }
                    $refNode = $refs.Item($idx)
                    $baru = [string]$ubahFn[$urutan]
                    $fid = $refNode.GetAttribute('id', $ns)
                    $idKeTeks[$fid] = $baru
                    $tNode = $refNode.ParentNode.SelectSingleNode('w:t', $nm)
                    if ($tNode) { $tNode.InnerText = $baru }
                }
            }
            if ($ubahBm.Count -gt 0) { TambalBookmarkXml $xmlDoc $nm $ubahBm }
            $entDoc.Delete()
            $entDocBaru = $zip.CreateEntry('word/document.xml')
            $sw = New-Object IO.StreamWriter($entDocBaru.Open(), (New-Object Text.UTF8Encoding $false))
            $xmlDoc.Save($sw); $sw.Close()
        }
        if ($idKeTeks.Count -gt 0 -or $ubahRuj.Count -gt 0) {
            $entFn = $zip.GetEntry('word/footnotes.xml')
            if ($entFn) {
                $sr2 = New-Object IO.StreamReader($entFn.Open(), [Text.Encoding]::UTF8); $xmlFn = [xml]$sr2.ReadToEnd(); $sr2.Close()
                $nm2 = New-Object Xml.XmlNamespaceManager($xmlFn.NameTable); $nm2.AddNamespace('w', $ns)
                if ($idKeTeks.Count -gt 0) {
                    $fnNodes = @{}
                    foreach ($fnN in $xmlFn.SelectNodes('//w:footnote', $nm2)) { $fnNodes[$fnN.GetAttribute('id', $ns)] = $fnN }
                    foreach ($fid in $idKeTeks.Keys) {
                        $fnNode = $fnNodes[$fid]
                        if (-not $fnNode) { continue }
                        $rRef = $fnNode.SelectSingleNode(".//w:r[w:rPr/w:rStyle[@w:val='FootnoteReference']]/w:t", $nm2)
                        if ($rRef) { $rRef.InnerText = $idKeTeks[$fid] }
                    }
                }
                if ($ubahRuj.Count -gt 0) { TambalBookmarkXml $xmlFn $nm2 $ubahRuj }
                $entFn.Delete()
                $entFnBaru = $zip.CreateEntry('word/footnotes.xml')
                $sw2 = New-Object IO.StreamWriter($entFnBaru.Open(), (New-Object Text.UTF8Encoding $false))
                $xmlFn.Save($sw2); $sw2.Close()
            }
        }
    }
    finally { $zip.Dispose() }
}

[IO.Directory]::CreateDirectory((Split-Path -Parent $Kunci)) | Out-Null
$pegangKunci = $null
for ($c = 0; $c -lt 20 -and -not $pegangKunci; $c++) {
    try { $pegangKunci = [IO.File]::Open($Kunci, 'OpenOrCreate', 'ReadWrite', 'None') }
    catch { if ($c -lt 19) { Start-Sleep -Milliseconds 50 } }
}
if (-not $pegangKunci) { throw "Rakit lain sedang jalan (memakai Word yang sama): tunggu sampai selesai, lalu ulangi." }
$CATATAN_WORD = "$dir\_tmp\rakit.word"
try { Bersihkan-WordRakit $CATATAN_WORD } catch { Write-Output "PERINGATAN: Word rakit lama belum bisa dihentikan; catatannya disimpan untuk rakit berikutnya: $($_.Exception.Message)" }
$tmp = "$Hasil\word\kerja.docx"
$word = $null; $doc = $null; $TPL = $null; $kepalaTpl = $false
$numeralLama = $null; $spellLama = $null; $gramLama = $null; $pagLama = $null
try {
    [IO.Directory]::CreateDirectory((Split-Path -Parent $tmp)) | Out-Null
    Copy-Item -LiteralPath $Draft -Destination $tmp -Force
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false; $word.ScreenUpdating = $false; $word.DisplayAlerts = 0
    try { [void](Catat-WordRakit $word $CATATAN_WORD) } catch { Write-Output "PERINGATAN: proses Word rakit ini tidak dikenali: $($_.Exception.Message)" }
    $numeralLama = $word.Options.ArabicNumeral
    $NUMERAL = if ($HINDI) { 2 } else { 0 }; $word.Options.ArabicNumeral = $NUMERAL
    $spellLama = $word.Options.CheckSpellingAsYouType; $gramLama = $word.Options.CheckGrammarAsYouType; $pagLama = $word.Options.Pagination
    $word.Options.CheckSpellingAsYouType = $false; $word.Options.CheckGrammarAsYouType = $false; $word.Options.Pagination = $false

    $doc = $word.Documents.Open($tmp, $false, $false)
    $doc.Activate(); $doc.ActiveWindow.View.Type = 3

    # ---------- 1. @templat (sampul + kepala halaman dari Word mahasiswa) ----------
    if ($PP.templat) {
        $TPL = $word.Documents.Open([string]$PP.templat, $false, $true)
        if (-not $PP.buang_sampul) {
            $akhir = $TPL.Content.End - 1; $pisah = $false
            $cari = $TPL.Content; $f = $cari.Find; $f.ClearFormatting()
            if ($f.Execute('^m')) { $akhir = $cari.Start; $pisah = $true }
            if ($TPL.Sections.Count -gt 1) { $akhir = [Math]::Min($akhir, $TPL.Sections(2).Range.Start - 1); $pisah = $true }
            if (-not $pisah -and $TPL.ComputeStatistics(2) -gt 1) {
                $akhir = $TPL.GoTo(1, 1, 2).Start - 1
                Write-Output "PERINGATAN: Word @templat lebih dari satu halaman tanpa pemisah halaman sesudah sampulnya: sampul dipotong di akhir halaman pertama dan teks sesudahnya tidak dicetak. Buka Word itu: sampul yang meluap → pendekkan isinya; sesudah sampul → sisipkan pemisah halaman (Ctrl+Enter)."
            }
            $s1End = $doc.Sections(1).Range.End - 1
            $doc.Range(0, $s1End).FormattedText = $TPL.Range(0, $akhir).FormattedText
            $doc.Activate()
            $pt = $TPL.Sections(1).PageSetup; $p1 = $doc.Sections(1).PageSetup
            $p1.SectionDirection = $pt.SectionDirection; $p1.PaperSize = 7
            $dW = ($p1.PageWidth - $pt.PageWidth) / 2; $tepiMin = $word.CentimetersToPoints(1)
            $p1.TopMargin = $pt.TopMargin; $p1.BottomMargin = [Math]::Max($tepiMin, $pt.BottomMargin + $p1.PageHeight - $pt.PageHeight)
            $p1.LeftMargin = [Math]::Max($tepiMin, $pt.LeftMargin + $dW); $p1.RightMargin = [Math]::Max($tepiMin, $pt.RightMargin + $dW)
            foreach ($h in 1..3) { try { $doc.Sections(1).Headers($h).Range.Text = '' } catch {}; try { $doc.Sections(1).Footers($h).Range.Text = '' } catch {} }
            $rS1 = $doc.Range(0, $doc.Sections(1).Range.End - 1)
            SalinGaya $TPL.Range(0, $akhir) $rS1
            $ka = @($TPL.Shapes | Where-Object { $_.TextFrame.HasText }); $kt = @($doc.Shapes | Where-Object { $_.TextFrame.HasText })
            for ($i = 0; $i -lt [Math]::Min($ka.Count, $kt.Count); $i++) { SalinGaya $ka[$i].TextFrame.TextRange $kt[$i].TextFrame.TextRange }
            foreach ($s in $doc.Shapes) {
                if ($s.RelativeHorizontalPosition -eq 1 -and $s.Left -gt -999000) { $s.Left = $s.Left + $dW }
            }
            $doc.Repaginate()
            $nSampul = if ($doc.Sections.Count -gt 1) { $s2 = $doc.Sections(2).Range.Start; $doc.Range($s2, $s2).Information(3) - 1 } else { $doc.ComputeStatistics(2) }
            if ($nSampul -gt 1) {
                Write-Output "PERINGATAN: sampul dari @templat jadi $nSampul halaman di kertas A4: baris akhirnya pindah ke halaman berikutnya. Pendekkan isi sampul di Word @templat (judul, nama kampus) atau kecilkan hurufnya sampai muat satu halaman, lalu rakit lagi."
            }
        }
        if ($KEPALA -eq 'templat') {
            function KepalaKosong($h) {
                $nShape = try { $h.Range.ShapeRange.Count } catch { 0 }
                return ($h.Range.Text.Trim() -eq '') -and ($h.Range.Fields.Count -eq 0) -and ($nShape -eq 0) -and ($h.Range.InlineShapes.Count -eq 0)
            }
            $sh0 = $TPL.Sections(1).Headers(1)
            if (KepalaKosong $sh0) {
                for ($s = 2; $s -le $TPL.Sections.Count; $s++) {
                    $cand = $TPL.Sections($s).Headers(1)
                    if (-not (KepalaKosong $cand)) { $sh0 = $cand; break }
                }
            }
            $secIsi = $doc.Sections([int]$PP.n_isi_sec)
            $hd = $secIsi.Headers(1); $ft = $secIsi.Footers(1)
            $hd.LinkToPrevious = $false; $hd.Range.FormattedText = $sh0.Range.FormattedText
            while ($hd.Range.Paragraphs.Count -gt $sh0.Range.Paragraphs.Count) {
                [void]$hd.Range.Paragraphs.Last.Previous(1).Range.Characters.Last.Delete()
            }
            SalinGaya $sh0.Range $hd.Range
            $adaPage = @($sh0.Range.Fields | Where-Object { $_.Code.Text -match 'PAGE' }).Count -gt 0
            foreach ($sp in @(try { @($sh0.Range.ShapeRange) } catch {})) {
                try { if ($sp.TextFrame.HasText -and @($sp.TextFrame.TextRange.Fields | Where-Object { $_.Code.Text -match 'PAGE' }).Count) { $adaPage = $true } } catch {}
            }
            if ($adaPage) { $ft.LinkToPrevious = $false; $ft.Range.Text = '' }
            $tempat = {
                $out = @($hd.Range)
                foreach ($sp in @(try { @($hd.Range.ShapeRange) } catch {})) {
                    try { if ($sp.TextFrame.HasText) { $out += $sp.TextFrame.TextRange } } catch {}
                }
                $out
            }
            foreach ($penanda in '(عنوان البحث)', 'عنوان البحث') {
                foreach ($r in & $tempat) {
                    $awal = $r.Start; $batas = $r.End
                    while ($awal -lt $batas) {
                        $cari = $r.Duplicate; $cari.SetRange($awal, $batas)
                        $f = $cari.Find; $f.ClearFormatting(); $f.Forward = $true; $f.Wrap = 0
                        if (-not $f.Execute($penanda, $true, $false, $false, $false, $false, $true, 0) -or $cari.Start -lt $awal -or $cari.End -gt $batas) { break }
                        $delta = $JUDUL_KEPALA.Length - $cari.Text.Length
                        $cari.Text = $JUDUL_KEPALA
                        $awal = $cari.End; $batas += $delta
                    }
                }
            }
            if ((@(& $tempat | ForEach-Object { $_.Text }) -join ' ') -match 'عنوان البحث' -and $JUDUL_KEPALA -notmatch 'عنوان البحث') {
                Write-Output "PERINGATAN: kepala halaman dari @templat masih mencetak «عنوان البحث» di halaman isi: tulis judul bahts di kepala halaman Word @templat, lalu rakit lagi."
            }
            $kepalaTpl = $true
        }
        $TPL.Close(0); $TPL = $null; $doc.Activate()
    }

    # ---------- 2. Penyesuaian sampul bawaan (Seimbang + MuatSampul) ----------
    if (-not $PP.buang_sampul -and @($PP.sampul_judul).Count -gt 0) {
        $pJudulT = @(); $celah = @()
        foreach ($sj in @($PP.sampul_judul)) {
            if ($doc.Bookmarks.Exists($sj.bm)) {
                $p = $doc.Bookmarks.Item($sj.bm).Range.Paragraphs(1)
                $pJudulT += $p
                Seimbang $p ([single]$sj.uk) ([single]$sj.min)
            }
        }
        foreach ($sc in @($PP.sampul_celah)) {
            if ($doc.Bookmarks.Exists($sc)) { $celah += $doc.Bookmarks.Item($sc).Range.Paragraphs(1) }
        }
        $targetHal = if ($PP.basmalah) { 2 } else { 1 }
        $hitungSampul = { $doc.Repaginate(); if ($doc.Sections.Count -gt 1) { $s2 = $doc.Sections(2).Range.Start; $doc.Range($s2, $s2).Information(3) - 1 } else { $doc.ComputeStatistics(2) } }
        if ($pJudulT.Count -gt 0) {
            # Ruang napas bawah 1 baris sementara lewat BottomMargin (nol sisipan karakter sehingga bookmark bagian berikut tidak bergeser)
            $p1Setup = $doc.Sections(1).PageSetup
            $bawahLama = [single]$p1Setup.BottomMargin
            $p1Setup.BottomMargin = [single]($bawahLama + 28)
            try {
                $hSampul = & $hitungSampul
                if ($hSampul -gt $targetHal) {
                    $uk = [single]$pJudulT[0].Range.Font.SizeBi; $kecil = $false
                    while ($uk -gt 14 -and $hSampul -gt $targetHal) {
                        $uk--; $kecil = $true
                        foreach ($q in $pJudulT) { if ($q.Range.Font.SizeBi -gt $uk) { Huruf $q.Range.Font $null $uk } }
                        $hSampul = & $hitungSampul
                    }
                    if ($kecil) {
                        foreach ($q in $pJudulT) { $q.LeftIndent = 0; $q.RightIndent = 0; $u = $q.Range.Font.SizeBi; Seimbang $q $u $u }
                        $hSampul = & $hitungSampul
                    }
                    $celahMin = if ($PP.sampul -eq 'tengah') { 6 } else { 0 }
                    foreach ($p in $celah) {
                        if ($hSampul -le $targetHal) { break }
                        $p.SpaceBefore = $celahMin
                        $hSampul = & $hitungSampul
                    }
                    if ($hSampul -gt $targetHal) {
                        Write-Output "PERINGATAN: judul terlalu panjang untuk sampul $($PP.sampul): sampulnya jadi dua halaman. Pendekkan @judul."
                    }
                }
            } finally {
                $p1Setup.BottomMargin = $bawahLama
            }
        }
        foreach ($sj in @($PP.sampul_judul)) { if ($doc.Bookmarks.Exists($sj.bm)) { $doc.Bookmarks.Item($sj.bm).Delete() } }
        foreach ($sc in @($PP.sampul_celah)) { if ($doc.Bookmarks.Exists($sc)) { $doc.Bookmarks.Item($sc).Delete() } }
    }

    $reKata = [regex]'[\p{L}\p{M}\p{Nd}]+'
    function AkhirKataKetiga([string]$teks) {
        $ms = $reKata.Matches($teks)
        $n = 0
        for ($k = $ms.Count - 1; $k -ge 0; $k--) {
            if ($ms[$k].Value -match '\p{L}') {
                $n++
                if ($n -eq 3) { return $ms[$k].Index + $ms[$k].Length }
            }
        }
        return -1
    }
    function BarisPendek {
        $doc.ActiveWindow.View.Type = 3; $doc.Repaginate()
        $rentang = if (-not $PP.buang_sampul -and $doc.Sections.Count -ge 2) {
            $doc.Range($doc.Sections(2).Range.Start, $doc.Content.End)
        } else { $doc.Content }
        foreach ($p in $rentang.Paragraphs) {
            if ($p.Alignment -ne 3) { continue }
            $r = $p.Range
            $st = $r.Start; $en = $r.End
            if ($en - $st -lt 40) { continue }
            if ($r.Information(12) -or $r.Font.Bold -eq -1) { continue }
            $all = $r.ComputeStatistics(1)
            if ($all -lt 2) { continue }
            $txt = $r.Text
            $batasAkhir = -1
            if ($txt.Length -eq ($en - $st)) {
                $off = AkhirKataKetiga $txt
                if ($off -ge 1) { $batasAkhir = $st + $off }
            } else {
                $ws = $r.Words; $wi = $ws.Count; $wn = 0
                while ($wi -ge 1) {
                    $wd = $ws.Item($wi); $wi--
                    if ($wd.Text -notmatch '\p{L}') { continue }
                    $wn++; if ($wn -eq 3) { $batasAkhir = $wd.End; break }
                }
            }
            if ($batasAkhir -le $st) { continue }
            $awalR = $doc.Range($st, $batasAkhir)
            if ($awalR.ComputeStatistics(1) -lt $all) {
                $ok = $false
                foreach ($sp in -0.1, -0.2, -0.3) {
                    $r.Font.Spacing = $sp
                    $allSp = $r.ComputeStatistics(1)
                    if ($allSp -lt 2 -or $awalR.ComputeStatistics(1) -ge $allSp) { $ok = $true; break }
                }
                if (-not $ok) { $r.Font.Spacing = 0 }
            }
        }
    }
    BarisPendek

    function BangunPetaHalaman {
        $doc.Repaginate()
        $nP = $doc.ComputeStatistics(2)
        $awal = @(for ($k = 1; $k -le $nP; $k++) { $doc.GoTo(1, 1, $k).Start })
        $urut = $true
        for ($k = 1; $k -lt $awal.Count; $k++) {
            if ($awal[$k] -le $awal[$k - 1]) { $urut = $false; break }
        }
        $secs = @()
        for ($s = 1; $s -le $doc.Sections.Count; $s++) {
            $sr = $doc.Sections($s).Range
            $rs = $doc.Range($sr.Start, $sr.Start)
            $secs += [pscustomobject]@{
                Start = $sr.Start
                Phys  = $rs.Information(3)
                Log   = $rs.Information(1)
                Style = $doc.Sections($s).Footers(1).PageNumbers.NumberStyle
            }
        }
        $bmStarts = @{}
        foreach ($bm in $doc.Bookmarks) { $bmStarts[$bm.Name] = $bm.Start }
        return [pscustomobject]@{ Pages = $nP; Awal = $awal; Urut = $urut; Secs = $secs; Bm = $bmStarts }
    }
    function PhysDiPos($peta, $pos) {
        if (-not $peta.Urut) { return $doc.Range($pos, $pos).Information(3) }
        $awal = $peta.Awal
        $lo = 0; $hi = $awal.Count - 1
        while ($lo -lt $hi) {
            $mid = [int][Math]::Floor(($lo + $hi + 1) / 2)
            if ($awal[$mid] -le $pos) { $lo = $mid } else { $hi = $mid - 1 }
        }
        return $lo + 1
    }
    function HalDiPos($peta, $pos) {
        $phys = PhysDiPos $peta $pos
        $sec = $peta.Secs[0]
        foreach ($s in $peta.Secs) { if ($s.Start -le $pos) { $sec = $s } else { break } }
        $n = $sec.Log + ($phys - $sec.Phys)
        if ($ABJAD -and $sec.Style -eq 46) { return [string]$HURUF_NOMOR[$n - 1] }
        return $n
    }
    function HalDariPeta($peta, $bmName) {
        if ($peta.Bm.ContainsKey($bmName)) { return HalDiPos $peta $peta.Bm[$bmName] }
        $r = $doc.Bookmarks.Item($bmName).Range; $n = $r.Information(1)
        if ($ABJAD -and $r.Sections(1).Footers(1).PageNumbers.NumberStyle -eq 46) { return [string]$HURUF_NOMOR[$n - 1] }
        return $n
    }
    function PhysDariPeta($peta, $bmName) {
        if ($peta.Bm.ContainsKey($bmName)) { return PhysDiPos $peta $peta.Bm[$bmName] }
        return $doc.Bookmarks.Item($bmName).Range.Information(3)
    }

    $konv = [pscustomobject]@{
        FnTeks    = @{}
        BmTeks    = @{}
        RujTeks   = @{}
        Geser     = @{}
        SalahLalu = @{}
        RapatFa   = 1.0
    }
    $awalFn = if ($ULANG -eq 2) { Angka 1 } else { $null }
    for ($k = 1; $k -le [int]$PP.n_catatan; $k++) { $konv.FnTeks[$k] = if ($awalFn) { $awalFn } else { Angka $k } }
    $rujKeys = @($PP.rujukan_hal.PSObject.Properties | ForEach-Object { $_.Name })
    $awal00 = Angka '00'
    foreach ($nama in $rujKeys) { $konv.RujTeks[$nama] = $awal00 }
    foreach ($e in @($PP.isian)) { $konv.BmTeks[$e.bm] = $awal00 }

    function RapatFihrisAwal {
        $bmEkor = [string]$PP.fihris_awal_ekor
        if (-not $bmEkor -or $konv.RapatFa -le 0.8 -or -not $doc.Bookmarks.Exists($bmEkor) -or -not $doc.Bookmarks.Exists('t_maudhuat')) { return $false }
        $pe = $doc.Bookmarks.Item($bmEkor).Range.Paragraphs(1)
        $hAkhir = $doc.Range($pe.Range.Start - 1, $pe.Range.Start - 1).Information(3)
        if ($pe.Range.Information(3) -le $hAkhir) { return $false }
        $konv.RapatFa = [Math]::Round($konv.RapatFa - 0.05, 2)
        $rFa = $doc.Range($doc.Bookmarks.Item('t_maudhuat').Range.End, $pe.Range.Start)
        if ($PP.fihris_awal_tabel -and $rFa.Tables.Count -gt 0) {
            $rf = $rFa.Tables(1).Range.ParagraphFormat; $rf.LineSpacingRule = 5; $rf.LineSpacing = $word.LinesToPoints($konv.RapatFa)
        } else {
            $rFa.ParagraphFormat.SpaceAfter = [single](6 * $konv.RapatFa - 2)
        }
        return $true
    }

    $peta = $null
    $ubahFn = @{}; $ubahRuj = @{}; $ubahBm = @{}
    for ($putaran = 1; $putaran -le 12; $putaran++) {
        $peta = BangunPetaHalaman
        $rapatUbah = RapatFihrisAwal
        $ubahFn = @{}; $ubahRuj = @{}; $ubahBm = @{}
        if ($ULANG -eq 2 -and $doc.Footnotes.Count -gt 0) {
            $hal = -1; $n = 0; $i = 0
            foreach ($fn in $doc.Footnotes) {
                $i++
                $p = PhysDiPos $peta $fn.Reference.Start
                if ($p -ne $hal) { $n = 0; $hal = $p }
                $n++; $nomorN = Angka $n
                if ($konv.FnTeks[$i] -ne $nomorN) { $ubahFn[$i] = $nomorN }
            }
        }
        foreach ($nama in $rujKeys) {
            $pg = Angka (HalDariPeta $peta ([string]$PP.rujukan_hal.$nama))
            if ($konv.RujTeks[$nama] -ne $pg) { $ubahRuj[$nama] = $pg }
        }
        foreach ($e in @($PP.isian)) {
            $hs = @()
            foreach ($k in $e.k) { $h = HalDariPeta $peta ([string]$k); if ($hs -notcontains $h) { $hs += $h } }
            $pg = Angka ($hs -join '، ')
            if ($konv.BmTeks[$e.bm] -ne $pg) { $ubahBm[$e.bm] = $pg }
        }
        if ($ubahFn.Count -eq 0 -and $ubahRuj.Count -eq 0 -and $ubahBm.Count -eq 0 -and -not $rapatUbah) { break }
        if ($ubahFn.Count -gt 0) {
            $kini = @{}
            foreach ($idx in $ubahFn.Keys) {
                $kini[$idx] = 1
                if ($konv.SalahLalu.ContainsKey($idx)) {
                    $k = [int]$konv.Geser[$idx]
                    if ($k -lt $GESER_CATATAN.Count) {
                        $konv.Geser[$idx] = $k + 1
                        $doc.Footnotes.Item($idx).Reference.Paragraphs(1).Range.Font.Spacing = $GESER_CATATAN[$k]
                    }
                }
            }
            $konv.SalahLalu = $kini
        } else {
            $konv.SalahLalu = @{}
        }
        if ($ubahFn.Count -gt 0 -or $ubahRuj.Count -gt 0 -or $ubahBm.Count -gt 0) {
            $doc.Save(); $doc.Close($false); $doc = $null
            TambalZipGabungan $tmp $ubahFn $ubahBm $ubahRuj
            foreach ($idx in $ubahFn.Keys) { $konv.FnTeks[$idx] = $ubahFn[$idx] }
            foreach ($k in $ubahRuj.Keys) { $konv.RujTeks[$k] = $ubahRuj[$k] }
            foreach ($k in $ubahBm.Keys) { $konv.BmTeks[$k] = $ubahBm[$k] }
            $doc = $word.Documents.Open($tmp, $false, $false)
            $doc.Activate(); $doc.ActiveWindow.View.Type = 3
        }
    }
    if ($ubahFn.Count -gt 0 -or $ubahRuj.Count -gt 0) {
        throw "Nomor halaman {P:...} atau nomor catatan kaki belum tetap sesudah 12 putaran."
    }
    if ($ubahBm.Count -gt 0) { Write-Output "PERINGATAN: nomor halaman فهرس belum tetap sesudah 12 putaran" }
    if ($PP.fihris_awal_ekor -and $doc.Bookmarks.Exists([string]$PP.fihris_awal_ekor)) {
        $doc.Bookmarks.Item([string]$PP.fihris_awal_ekor).Delete()
    }

    # ---------- 5. Pemeriksaan kepala, pemangkasan ekor, laporan, simpan & ekspor ----------
    $doc.ActiveWindow.View.Type = 3
    $nIsi = [int]$PP.n_isi_sec
    if ($KEPALA -in 'klasik', 'kotak') {
        $barisK = $doc.Sections($nIsi).Headers(1).Range.Paragraphs(1).Range.ComputeStatistics(1)
        if ($barisK -gt 1) { Write-Output "PERINGATAN: judul di kepala halaman (@kepala: $KEPALA) tidak muat satu baris ($barisK baris): tulis judul pendeknya di @kepala_judul, lalu rakit lagi." }
    } elseif ($KEPALA -eq 'bagian') {
        $judul0 = @($PP.toc | Where-Object { $_.lvl -eq 0 } | ForEach-Object { $_.t })
        $sisa = $LEBAR_TEKS - $word.CentimetersToPoints(1.5)
        $uji = $word.Documents.Add(); $doc.Activate()
        try {
            $p = $uji.Paragraphs(1)
            $p.ReadingOrder = 0; $p.Alignment = 0; $p.LeftIndent = 0; $p.RightIndent = 0; $p.FirstLineIndent = 0
            $ps = $uji.Sections(1).PageSetup; $ps.LeftMargin = 36; $ps.RightMargin = [single]($ps.PageWidth - 36 - $sisa)
            foreach ($t in $judul0) {
                $r = $uji.Range(0, $uji.Content.End - 1); $r.Text = [string]$t
                Huruf-Kepala $r.Font ([single]$PP.u_kepala)
                $barisB = $uji.Paragraphs(1).Range.ComputeStatistics(1)
                if ($barisB -gt 1) {
                    Write-Output "PERINGATAN: judul bagian «$t» tidak muat satu baris di kepala halaman (@kepala: $KEPALA, $barisB baris): pendekkan judul itu di naskah, atau pilih @kepala lain, lalu rakit lagi."
                }
            }
        } finally { $uji.Close(0); $doc.Activate() }
    }
    if ($kepalaTpl -or $KEPALA -eq 'kotak') {
        foreach ($sh in @(try { @($doc.Sections($nIsi).Headers(1).Range.ShapeRange) } catch {})) {
            try {
                if ($sh.TextFrame.HasText -and @($sh.TextFrame.TextRange.Fields | Where-Object { $_.Code.Text -match 'PAGE' }).Count) {
                    $sh.TextFrame.TextRange.Select(); $word.Selection.RtlRun()
                }
            } catch {}
        }
    }
    $ekor = $doc.Paragraphs.Last
    $ekorDiubah = $false
    $tanda = if ($ekor.Range.Start -gt 0) { $doc.Range($ekor.Range.Start - 1, $ekor.Range.Start) }
    if ($ekor.Range.Text.Trim().Length -eq 0 -and $tanda -and $tanda.Text -eq "`r" -and -not $tanda.Information(12)) {
        [void]$tanda.Delete(); $ekorDiubah = $true
    } elseif ($ekor.Range.Text.Trim().Length -eq 0) {
        Kecilkan-Paragraf $ekor $false; $ekorDiubah = $true
    }
    if ($ekorDiubah -or $null -eq $peta) { $peta = BangunPetaHalaman }
    $pages = $peta.Pages
    $bmMuq = [string]$PP.bm_muqaddimah; $bmSes = [string]$PP.bm_sesudah_isi
    if ($ABJAD -or $bmMuq) {
        $hAwal = if ($bmMuq -and $doc.Bookmarks.Exists($bmMuq)) { PhysDariPeta $peta $bmMuq } else { 1 }
        $hAkhir = if ($bmSes -and $doc.Bookmarks.Exists($bmSes)) { PhysDariPeta $peta $bmSes } else { $pages + 1 }
        $isi = $hAkhir - $hAwal
    } elseif ($bmSes -and $doc.Bookmarks.Exists($bmSes)) { $isi = (HalDariPeta $peta $bmSes) - 1 }
    else { $akhir = $doc.Content.End - 1; $isi = HalDiPos $peta $akhir }
    $lap = @("HALAMAN=$pages", "HALAMAN_ISI=$isi", "CATATAN_KAKI=$($doc.Footnotes.Count)", "KATA(termasuk catatan kaki)=$($doc.ComputeStatistics(0, $true))")
    foreach ($e in @($PP.toc)) { $lap += ("hal {0}: {1}" -f (HalDariPeta $peta ([string]$e.bm)), $e.t) }
    [IO.File]::AppendAllLines($Laporan, [string[]]$lap)

    $doc.EmbedTrueTypeFonts = $true; $doc.SaveSubsetFonts = $false; $doc.DoNotEmbedSystemFonts = $false
    $doc.ActiveWindow.View.Type = 3
    $doc.SaveAs2("$Out.docx", 16)
    $word.ScreenUpdating = $true
    $word.Options.ArabicNumeral = $NUMERAL
    $doc.ExportAsFixedFormat("$Out.pdf", 17)

    $khulasah = @()
    $xBm = @($doc.Bookmarks | Where-Object { $_.Name -match '^x_(\d+)$' } | Sort-Object { [int]($_.Name.Substring(2)) })
    foreach ($bm in $xBm) {
        $par = $bm.Range.Paragraphs(1).Range
        $par.HighlightColorIndex = 7
        $hA = $doc.Range($par.Start, $par.Start).Information(3); $hB = $doc.Range($par.End - 1, $par.End - 1).Information(3)
        $khulasah += "$hA-$hB"
    }
    if ($khulasah.Count) {
        $doc.ExportAsFixedFormat($PdfKhulasah, 17)
        [IO.File]::AppendAllLines($Laporan, [string[]]@("KHULASAH=" + ($khulasah -join ',')))
    }
    $doc.Close($false); $doc = $null
}
finally {
    try { if ($word) { $word.NormalTemplate.Saved = $true } } catch {}
    try { foreach ($d in @($word.Documents)) { $d.Close($false) } } catch {}
    try { if ($null -ne $numeralLama) { $word.Options.ArabicNumeral = $numeralLama } } catch {}
    try { if ($null -ne $spellLama) { $word.Options.CheckSpellingAsYouType = $spellLama } } catch {}
    try { if ($null -ne $gramLama) { $word.Options.CheckGrammarAsYouType = $gramLama } } catch {}
    try { if ($null -ne $pagLama) { $word.Options.Pagination = $pagLama } } catch {}
    try { if ($word) { $word.Quit([ref]0) } } catch {}
    foreach ($v in Get-Variable -Scope Local) {
        if ($null -ne $v.Value -and [Runtime.InteropServices.Marshal]::IsComObject($v.Value)) {
            try { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($v.Value) } catch {}
            try { $v.Value = $null } catch {}
        }
    }
    foreach ($nama in 'pJudulT', 'celah', 'xBm', 'ka', 'kt', 'peta') { Remove-Variable -Name $nama -ErrorAction SilentlyContinue }
    [GC]::Collect(); [GC]::WaitForPendingFinalizers(); [GC]::Collect()
    try { Bersihkan-WordRakit $CATATAN_WORD 3000 } catch { Write-Output "PERINGATAN: Word milik rakit belum berhenti; catatannya disimpan: $($_.Exception.Message)" }
    try { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue } catch {}
    try { $pegangKunci.Close() } catch {}
}
