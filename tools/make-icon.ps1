#Requires -Version 5.1
# Рисует иконку приложения (пешка на тёмном фоне) и сохраняет .ico
param([string]$Out = "")
$root = Split-Path $PSScriptRoot -Parent
if (-not $Out) { $Out = Join-Path $root "assets\poe2pawn.ico" }
$dir = Split-Path $Out -Parent
if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }

Add-Type -AssemblyName System.Drawing

function New-PawnBitmap([int]$size) {
    $bmp = New-Object System.Drawing.Bitmap($size, $size)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAlias
    $g.Clear([System.Drawing.Color]::Transparent)

    $s = $size / 256.0
    $pad = 8 * $s
    $rect = New-Object System.Drawing.RectangleF($pad, $pad, ($size - 2 * $pad), ($size - 2 * $pad))
    $r = 48 * $s

    # фон
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $d = $r * 2
    $path.AddArc($rect.X, $rect.Y, $d, $d, 180, 90)
    $path.AddArc(($rect.Right - $d), $rect.Y, $d, $d, 270, 90)
    $path.AddArc(($rect.Right - $d), ($rect.Bottom - $d), $d, $d, 0, 90)
    $path.AddArc($rect.X, ($rect.Bottom - $d), $d, $d, 90, 90)
    $path.CloseFigure()

    $bg = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
        $rect,
        [System.Drawing.Color]::FromArgb(255, 26, 22, 14),
        [System.Drawing.Color]::FromArgb(255, 12, 10, 7),
        90)
    $g.FillPath($bg, $path)
    $border = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(255, 168, 132, 62), (3 * $s))
    $g.DrawPath($border, $path)

    # пешка: золотой силуэт
    $gold1 = [System.Drawing.Color]::FromArgb(255, 240, 206, 128)
    $gold2 = [System.Drawing.Color]::FromArgb(255, 168, 120, 40)
    $gp = New-Object System.Drawing.Drawing2D.GraphicsPath

    $cx = 128 * $s
    $headR = 30 * $s
    $gp.AddEllipse(($cx - $headR), (54 * $s), ($headR * 2), ($headR * 2))

    # тело
    $neckY = 108 * $s
    $bodyTopW = 22 * $s
    $bodyBotW = 40 * $s
    $bodyBotY = 176 * $s
    $gp.AddPolygon(@(
        (New-Object System.Drawing.PointF(($cx - $bodyTopW), $neckY)),
        (New-Object System.Drawing.PointF(($cx + $bodyTopW), $neckY)),
        (New-Object System.Drawing.PointF(($cx + $bodyBotW), $bodyBotY)),
        (New-Object System.Drawing.PointF(($cx - $bodyBotW), $bodyBotY))
    ))

    # база
    $gp.AddEllipse(($cx - 52 * $s), (170 * $s), (104 * $s), (26 * $s))
    $gp.AddRectangle((New-Object System.Drawing.RectangleF(($cx - 52 * $s), (170 * $s), (104 * $s), (13 * $s))))

    $grad = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
        (New-Object System.Drawing.RectangleF(0, (50 * $s), $size, (150 * $s))),
        $gold1, $gold2, 90)
    $g.FillPath($grad, $gp)

    $pen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(255, 88, 62, 20), (2.5 * $s))
    $g.DrawPath($pen, $gp)

    $g.Dispose()
    return $bmp
}

# предпросмотр 256
$preview = New-PawnBitmap 256
$preview.Save((Join-Path $root "..\mockups\icon-preview.png"), [System.Drawing.Imaging.ImageFormat]::Png)

# собираем ICO из PNG
$sizes = @(256, 64, 48, 32, 16)
$blobs = @()
foreach ($sz in $sizes) {
    $bmp = New-PawnBitmap $sz
    $ms = New-Object System.IO.MemoryStream
    $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
    $blobs += , @{ size = $sz; bytes = $ms.ToArray() }
    $ms.Dispose(); $bmp.Dispose()
}

$fs = [System.IO.File]::Create($Out)
$bw = New-Object System.IO.BinaryWriter($fs)
$bw.Write([UInt16]0)
$bw.Write([UInt16]1)
$bw.Write([UInt16]$blobs.Count)
$offset = 6 + 16 * $blobs.Count
foreach ($b in $blobs) {
    $dim = if ($b.size -ge 256) { 0 } else { $b.size }
    $bw.Write([Byte]$dim)
    $bw.Write([Byte]$dim)
    $bw.Write([Byte]0)
    $bw.Write([Byte]0)
    $bw.Write([UInt16]1)
    $bw.Write([UInt16]32)
    $bw.Write([UInt32]$b.bytes.Length)
    $bw.Write([UInt32]$offset)
    $offset += $b.bytes.Length
}
foreach ($b in $blobs) { $bw.Write($b.bytes) }
$bw.Flush(); $bw.Close(); $fs.Close()
"иконка: $Out ($((Get-Item $Out).Length) байт)"
