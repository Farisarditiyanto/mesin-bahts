# SPDX-License-Identifier: AGPL-3.0-or-later
# Kepala dan kaki halaman isi (@kepala) dan garis pemisah catatan kaki; di-dot-source rakit.ps1 dan memakai $word,
# $doc, $TA, dan $FMT miliknya. Nilai @kepala sudah diputuskan olah.rencana_cetak ($RENCANA.kepala); bentuk tiap nilai
# ditulis di Pasang-Kepala saja (kotak dan @templat: kepala dari berkas Word, disalin rakit.ps1). Ukuran dari profil
# @format: ukuran_kepala (teks dan nomor), garis_catatan (cm).
#
# Huruf semua tulisan kepala halaman = huruf kepala_kotak.docx (Sakkal Majalla, bawaan Windows): judul dan nomor tiap
# @kepala bertulisan (klasik, bagian) seragam dengan kotak. Nomor di kaki tetap huruf profil
$HURUF_KEPALA = 'Sakkal Majalla'
# seperti kepala_kotak.docx: Sakkal Majalla hanya huruf teks kanan-ke-kiri (NameBi); huruf Latin tetap huruf profil. Nama
# Latin Sakkal Majalla membuat nomor halaman (field PAGE) tercetak 0123 walau run-nya kanan-ke-kiri (diuji di Word)
# Tebal juga seperti kotak (semua tulisan kepala halaman tebal)
function Huruf-Kepala($font, $ukuran) { Huruf $font $TA $ukuran 1; $font.NameBi = $HURUF_KEPALA }

# Di paragraf kanan-ke-kiri Word membaca perataan dan posisi tab dari kanan: Alignment 0 = rata kanan, tab 2 (rata
# «kanan») di posisi selebar bidang teks = ujung kirinya tepat di tepi kiri. LeftIndent = sisi kanan.

# Judul bagian berjalan (bagian) = judul #K/#F utuh sebagai teks tetap di kepala bagian Word-nya:
# tiap #K/#F halaman isi membuka bagian Word baru (rakit.ps1 Kepala-Berjalan; daftarnya olah.rencana_cetak
# judul_berjalan). Bukan STYLEREF: judul #F dua baris (@judul_fasl) ditulis dua paragraf, jadi STYLEREF hanya membaca baris
# pertamanya, dan pindah baris manual (Chr 11) di satu paragraf ikut tercetak sebagai pindah baris di kepala (dicoba di
# Word); SET/REF di kepala memberi nilai SET terakhir dokumen, bukan yang berlaku di halaman itu

# paragraf kepala/kaki yang kosong: kanan-ke-kiri, rata $rata (0 kanan, 1 tengah), huruf profil, tanpa tab dan garis
function HF-Baru($hf, $rata = 0) {
    $hf.LinkToPrevious = $false
    $hf.Range.Text = ''
    foreach ($sp in @($hf.Range.ShapeRange)) { try { $sp.Delete() } catch {} }
    $pf = $hf.Range.ParagraphFormat
    $pf.ReadingOrder = 0; $pf.Alignment = $rata
    $pf.LeftIndent = 0; $pf.RightIndent = 0; $pf.FirstLineIndent = 0; $pf.SpaceBefore = 0; $pf.SpaceAfter = 0
    $pf.LineSpacingRule = 0; $pf.TabStops.ClearAll(); $pf.Borders.Enable = 0
    Huruf $hf.Range.Font $TA ([single]$FMT.ukuran_kepala) 0
}

# rentang kosong tepat sebelum tanda paragraf akhir kepala/kaki: tempat teks berikutnya
function HF-Ujung($hf) { $r = $hf.Range; $r.Collapse(0); return $r }   # Word menaruhnya sebelum tanda paragraf akhir

function HF-Teks($hf, $teks, $ukuran = $FMT.ukuran_kepala, $huruf = $HURUF_KEPALA) {
    $r = HF-Ujung $hf; $r.InsertAfter($teks)
    if ($huruf -eq $HURUF_KEPALA) { Huruf-Kepala $r.Font ([single]$ukuran) } else { Huruf $r.Font $huruf ([single]$ukuran) 0 }
}

# $kode: 'PAGE' atau field lain
function HF-Field($hf, $kode, $ukuran = $FMT.ukuran_kepala, $huruf = $HURUF_KEPALA) {
    $f = $hf.Range.Fields.Add((HF-Ujung $hf), -1, $kode, $false)   # -1 = wdFieldEmpty: jenisnya dari kodenya
    $r = $hf.Range.Duplicate; $r.SetRange($f.Code.Start - 1, $f.Result.End + 1)
    if ($huruf -eq $HURUF_KEPALA) { Huruf-Kepala $r.Font ([single]$ukuran) } else { Huruf $r.Font $huruf ([single]$ukuran) 0 }
}

# garis di bawah paragraf kepala; $jenis = WdLineStyle (1 = tunggal), $tebal = WdLineWidth (4 = 0,5 pt)
function HF-Garis($hf, $jenis, $tebal) {
    $b = $hf.Range.ParagraphFormat.Borders(-3)           # -3 = wdBorderBottom
    $b.LineStyle = $jenis; $b.LineWidth = $tebal
    $hf.Range.ParagraphFormat.Borders.DistanceFromBottom = 2
}

# tab nomor halaman di ujung kiri bidang teks ($geser pt dari tepi kiri, rata $rata), dengan garis penghubung $isi
function HF-Tab($hf, $lebar, $rata, $isi = 0, $geser = 0) {
    [void]$hf.Range.ParagraphFormat.TabStops.Add([single]($lebar - $geser), $rata, $isi)
}

# tinggi baris paragraf kepala dipastikan (pt), supaya hiasan/bintang bisa diletakkan tepat terhadapnya
function HF-Tinggi($hf, $pt) { $pf = $hf.Range.ParagraphFormat; $pf.LineSpacingRule = 4; $pf.LineSpacing = [single]$pt }

# pedoman: nomor halaman di tengah bawah, huruf dan ukuran sama dengan matan
function KakiNomor($kaki) {
    HF-Baru $kaki 1
    Huruf $kaki.Range.Font $TA $uMatan 0
    HF-Field $kaki 'PAGE' $uMatan $TA
}

# kepala dan kaki halaman bagian isi $sec (bagian Word sesudahnya mewarisinya) menurut @kepala $jenis; $judul = judul bahts,
# $berjalan = judul #K/#F bagian Word ini (bagian)
function Pasang-Kepala($sec, $jenis, $judul, $berjalan = '') {
    $ps = $sec.PageSetup
    $lebar = $ps.PageWidth - $ps.LeftMargin - $ps.RightMargin
    $u = [single]$FMT.ukuran_kepala
    $hd = $sec.Headers(1); $ft = $sec.Footers(1)
    HF-Baru $hd; HF-Baru $ft
    switch ($jenis) {
        'klasik' {                                       # judul — garis memanjang — nomor di pojok kiri, sebesar judul
            HF-Tab $hd $lebar 2
            HF-Teks $hd "$judul " $u; $hd.Range.Characters.Last.Previous(1).Font.Spacing = 7
            $r = HF-Ujung $hd; $r.InsertAfter("`t"); Huruf-Kepala $r.Font $u
            $r.Font.Spacing = 0; $r.Font.StrikeThrough = 1
            $r = HF-Ujung $hd; $r.InsertAfter(' '); $r.Font.StrikeThrough = 0; $r.Font.Spacing = 6
            HF-Field $hd 'PAGE' $u
            $f = $hd.Range.Fields(1); $r = $hd.Range.Duplicate; $r.SetRange($f.Code.Start - 1, $f.Result.End + 1); $r.Font.Spacing = 0
        }
        'bagian' {                                       # judul bagian berjalan tebal kanan, nomor kiri, garis penuh
            $t = [Math]::Round($u * 1.6)
            HF-Tinggi $hd $t; HF-Tab $hd $lebar 2; HF-Garis $hd 1 8   # 8 = 1 pt
            if ($berjalan) { HF-Teks $hd $berjalan }; HF-Teks $hd "`t"; HF-Field $hd 'PAGE'
        }
        default { KakiNomor $ft }                        # '-' (dan kotak/@templat: kepala dari Word, nomor di kaki kalau kepala itu tanpa nomor)
    }
}

# kepala bagian Word $sec (salinan kepala bagian sebelumnya) memuat judul berjalan $berjalan: teks sebelum tab nomor diganti
function Ganti-Berjalan($sec, $jenis, $judul, $berjalan) {
    $hd = $sec.Headers(1)
    $i = $hd.Range.Text.IndexOf("`t")
    $r = $hd.Range.Duplicate; $r.SetRange($hd.Range.Start, $hd.Range.Start + [Math]::Max($i, 0))
    $r.Text = $berjalan; Huruf-Kepala $r.Font ([single]$FMT.ukuran_kepala)
}

# judul bahts di kepala (klasik, kotak) yang tidak muat satu baris mendorong nomor halaman keluar dari tempatnya
function Periksa-Kepala($sec, $jenis) {
    if ($jenis -notin 'klasik', 'kotak') { return }
    $baris = $sec.Headers(1).Range.Paragraphs(1).Range.ComputeStatistics(1)   # 1 = wdStatisticLines
    if ($baris -gt 1) { Write-Output "PERINGATAN: judul di kepala halaman (@kepala: $jenis) tidak muat satu baris ($baris baris): tulis judul pendeknya di @kepala_judul, lalu rakit lagi." }
}

# judul bagian berjalan (bagian: judul #K/#F utuh $judul) yang tidak muat satu baris kepala halaman
function Periksa-Berjalan($jenis, $judul, $bahts, $lebar) {
    if ($jenis -ne 'bagian') { return }
    $sisa = $lebar - $word.CentimetersToPoints(1.5)
    $uji = $word.Documents.Add(); $doc.Activate()
    try {
        $p = $uji.Paragraphs(1)
        $p.ReadingOrder = 0; $p.Alignment = 0; $p.LeftIndent = 0; $p.RightIndent = 0; $p.FirstLineIndent = 0
        $ps = $uji.Sections(1).PageSetup; $ps.LeftMargin = 36; $ps.RightMargin = [single]($ps.PageWidth - 36 - $sisa)
        foreach ($t in @($judul)) {
            $r = $uji.Range(0, $uji.Content.End - 1); $r.Text = [string]$t
            Huruf-Kepala $r.Font ([single]$FMT.ukuran_kepala)
            $baris = $uji.Paragraphs(1).Range.ComputeStatistics(1)   # 1 = wdStatisticLines
            if ($baris -gt 1) {
                Write-Output "PERINGATAN: judul bagian «$t» tidak muat satu baris di kepala halaman (@kepala: $jenis, $baris baris): pendekkan judul itu di naskah, atau pilih @kepala lain, lalu rakit lagi."
            }
        }
    } finally { $uji.Close(0); $doc.Activate() }
}

# garis pemisah catatan kaki: $FMT.garis_catatan cm di kanan. Tanda pemisah bawaan Word (lebarnya tetap) diganti garis
# atas paragraf yang ujung kirinya dimundurkan. Ceritanya baru ada sesudah catatan kaki pertama. Garis sambungan
# (catatan yang berlanjut ke halaman berikutnya) tetap selebar bidang teks, rata kanan
function Garis-Catatan($lebar) {
    $g = $doc.Footnotes.Separator
    if (-not $g) { return }                              # bahts tanpa catatan kaki
    $g.Text = ''
    $pf = $g.ParagraphFormat
    $pf.ReadingOrder = 0; $pf.Alignment = 0; $pf.LeftIndent = 0; $pf.FirstLineIndent = 0
    $pf.RightIndent = [single]($lebar - $word.CentimetersToPoints([single]$FMT.garis_catatan))
    $pf.SpaceBefore = 6; $pf.SpaceAfter = 0; $pf.LineSpacingRule = 4; $pf.LineSpacing = 6
    $b = $pf.Borders(-1); $b.LineStyle = 1; $b.LineWidth = 4     # -1 = wdBorderTop, 4 = 0,5 pt
    $s = $doc.Footnotes.ContinuationSeparator
    try { $s.ParagraphFormat.ReadingOrder = 0; $s.ParagraphFormat.Alignment = 0 } catch {}
}
