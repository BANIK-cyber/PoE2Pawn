#Requires -Version 5.1
param(
    [string]$BuildXml,
    [ValidateSet("build", "analysis", "dev", "plan", "item", "help", "ref")]
    [string]$StartTab = "build"
)

$ErrorActionPreference = "Stop"
if (-not $PSBoundParameters.ContainsKey("StartTab") -and
    $env:PAWN_TAB -in @("item", "build", "analysis", "dev", "plan", "help", "ref")) { $StartTab = $env:PAWN_TAB }
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class W32 {
  [DllImport("user32.dll")] public static extern bool ReleaseCapture();
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr hWnd, int Msg, IntPtr wParam, IntPtr lParam);
  [DllImport("dwmapi.dll")] public static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);
}
"@

$root = $PSScriptRoot
. (Join-Path $root "lib\Core.ps1")
. (Join-Path $root "lib\Advice.ps1")
. (Join-Path $root "lib\PobBridge.ps1")
. (Join-Path $root "lib\PobWorker.ps1")
. (Join-Path $root "lib\Trade.ps1")
. (Join-Path $root "lib\BuildImport.ps1")
. (Join-Path $root "lib\BuildHistory.ps1")
. (Join-Path $root "lib\Combat.ps1")
. (Join-Path $root "lib\Compare.ps1")
. (Join-Path $root "lib\TradePrice.ps1")
. (Join-Path $root "lib\Development.ps1")

$cfgPath = Join-Path $root "config.json"
$cfg = if (Test-Path $cfgPath) { Get-Content $cfgPath -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
$basesPath = Join-Path $root "data\bases.json"

# --- путь к Python и скрипту расчёта ---
$pythonPath = $null
if ($cfg.PSObject.Properties["pythonPath"]) { $pythonPath = $cfg.pythonPath }
if (-not $pythonPath -or -not (Test-Path $pythonPath)) {
    $cand = Join-Path $env:USERPROFILE ".dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
    if (Test-Path $cand) { $pythonPath = $cand }
    else {
        $cmd = Get-Command python -ErrorAction SilentlyContinue
        if ($cmd) { $pythonPath = $cmd.Source }
    }
}
$calcScript = Join-Path $root "tools\pob_calc.py"
$workerScript = Join-Path $root "tools\pob_worker.py"
$tradeStatsPath = Join-Path $root "data\trade-stats.json"
$tradeLeague = if ($cfg.PSObject.Properties["league"] -and $cfg.league) { $cfg.league } else { "Conquerors of Wraeclast" }
$historyPath = Join-Path $root "data\builds.json"
$appliedPath = Join-Path $root "data\applied.json"
$priceCachePath = Join-Path $root "data\prices.json"

function Find-BuildFile {
    param($Cfg, $Explicit)
    if ($Explicit -and (Test-Path $Explicit)) { return $Explicit }
    if ($Cfg.PSObject.Properties["buildPath"] -and (Test-Path $Cfg.buildPath)) { return $Cfg.buildPath }
    $dir = Join-Path $env:LOCALAPPDATA "Programs\PathOfBuilding-PoE2\Builds"
    if (Test-Path $dir) {
        $f = Get-ChildItem $dir -Filter *.xml | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($f) { return $f.FullName }
    }
    return $null
}

$buildFile = Find-BuildFile -Cfg $cfg -Explicit $BuildXml
$build = $null
$advice = $null
$buildError = $null

function Reload-Build {
    $script:build = $null; $script:advice = $null; $script:buildError = $null; $script:plan = @()
    $script:DevRows = $null
$script:DevTree = $null
$script:DevTreeBusy = $false
    if ($script:buildFile) {
        try {
            $script:build = Load-Build -XmlPath $script:buildFile -BasesPath $script:basesPath
            $script:advice = Get-BuildAdvice -Build $script:build
            $script:plan = Get-PurchasePlan -Advice $script:advice -Build $script:build
        } catch {
            $script:buildError = $_.Exception.Message
        }
    }
}

$script:buildFile = $buildFile
$script:basesPath = $basesPath
Reload-Build
$build = $script:build
$advice = $script:advice
$buildError = $script:buildError

# постоянный процесс расчёта — греется в фоне, пока открывается окно
Rotate-PoeLog
if ($buildFile) { Start-PobWorker -PythonPath $pythonPath -WorkerScript $workerScript | Out-Null }

# текущий билд — наверх истории
if ($script:build -and $script:buildFile) {
    try {
        $t = "$($script:build.class) · $($script:build.ascendancy) · $($script:build.level) ур."
        Add-BuildEntry -HistoryPath $historyPath -Title $t -FilePath $script:buildFile -Source "start"
    } catch { }
}

# эталон можно предзагрузить через окружение (для тестов и скриптов)
if ($env:PAWN_REF -and (Test-Path $env:PAWN_REF)) {
    $script:refFile = $env:PAWN_REF
    try { $script:refBuild = Load-Build -XmlPath $env:PAWN_REF -BasesPath $basesPath } catch { $script:refBuild = $null }
}

$C = @{
    bg      = [System.Drawing.Color]::FromArgb(10, 9, 7)
    panel   = [System.Drawing.Color]::FromArgb(16, 14, 11)
    line    = [System.Drawing.Color]::FromArgb(70, 58, 40)
    gold    = [System.Drawing.Color]::FromArgb(216, 181, 106)
    goldDim = [System.Drawing.Color]::FromArgb(140, 122, 84)
    text    = [System.Drawing.Color]::FromArgb(214, 205, 184)
    muted   = [System.Drawing.Color]::FromArgb(138, 128, 108)
    green   = [System.Drawing.Color]::FromArgb(111, 220, 122)
    red     = [System.Drawing.Color]::FromArgb(224, 96, 92)
    amber   = [System.Drawing.Color]::FromArgb(224, 166, 60)
    mod     = [System.Drawing.Color]::FromArgb(143, 144, 224)
    rare    = [System.Drawing.Color]::FromArgb(236, 217, 143)
    magic   = [System.Drawing.Color]::FromArgb(136, 136, 255)
    unique  = [System.Drawing.Color]::FromArgb(175, 96, 37)
    normal  = [System.Drawing.Color]::FromArgb(200, 200, 200)
}

$fonts = @{
    ui     = New-Object System.Drawing.Font("Segoe UI", 9)
    uiS    = New-Object System.Drawing.Font("Segoe UI", 8)
    uiB    = New-Object System.Drawing.Font("Segoe UI", 9.5, [System.Drawing.FontStyle]::Bold)
    caps   = New-Object System.Drawing.Font("Segoe UI", 7.5)
    big    = New-Object System.Drawing.Font("Segoe UI", 32, [System.Drawing.FontStyle]::Bold)
    mid    = New-Object System.Drawing.Font("Segoe UI", 15, [System.Drawing.FontStyle]::Bold)
    midS   = New-Object System.Drawing.Font("Segoe UI", 11, [System.Drawing.FontStyle]::Bold)
    serif  = New-Object System.Drawing.Font("Georgia", 13)
    serifB = New-Object System.Drawing.Font("Georgia", 17, [System.Drawing.FontStyle]::Bold)
    serifS = New-Object System.Drawing.Font("Georgia", 10)
}

$script:State = [pscustomobject]@{
    item = $null; result = $null; status = "Ждём Ctrl+C…"; lastText = ""; error = $null; pob = $null
    pinned = $null; compare = $null
    applied = @()
    buildPob = $null
    refPob = $null
    pobError = $null
    priceCache = @()
    buildLife = 0; buildES = 0; buildFire = 0; buildCold = 0; buildLight = 0
}

if ($build) {
    $script:State.buildLife  = $build.stats["Life"]
    $script:State.buildES    = $build.stats["EnergyShield"]
    $script:State.buildFire  = $build.stats["FireResist"]
    $script:State.buildCold  = $build.stats["ColdResist"]
    $script:State.buildLight = $build.stats["LightningResist"]
}

# восстановить виртуальные покупки прошлой сессии
$script:ItemCache = @{}
$script:CacheSig = $null
$script:PriceCache = @{}
$script:PriceJob = $null
$script:PriceSavedAt = $null
$script:DevRows = $null
$script:DevTree = $null
$script:DevTreeBusy = $false

if (Test-Path $priceCachePath) {
    try {
        $pc = Get-Content $priceCachePath -Raw -Encoding UTF8 | ConvertFrom-Json
        $age = (Get-Date) - [datetime]$pc.savedAt
        if ($age.TotalMinutes -lt 60) {
            foreach ($p in $pc.prices.PSObject.Properties) { $script:PriceCache[$p.Name] = $p.Value }
            $script:PriceSavedAt = [datetime]$pc.savedAt
        }
    } catch { }
}

if (Test-Path $appliedPath) {
    try {
        $saved = Get-Content $appliedPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($saved.buildPath -eq $buildFile -and $saved.items -and @($saved.items).Count -gt 0) {
            $script:State.applied = @($saved.items)
        }
    } catch { }
}

function Get-RarityColor {
    param([string]$R)
    switch ($R.ToUpper()) {
        "RARE" { return $C.rare }
        "MAGIC" { return $C.magic }
        "UNIQUE" { return $C.unique }
        "NORMAL" { return $C.normal }
        default { return $C.text }
    }
}

function Draw-Wrapped {
    param($g, [string]$text, $font, $brush, [single]$x, [single]$y, [single]$maxW, [int]$lh)
    if (-not $text) { return $y }
    $words = $text -split '\s+'
    $line = ""
    foreach ($w in $words) {
        $test = if ($line -eq "") { $w } else { "$line $w" }
        $sz = $g.MeasureString($test, $font)
        if ($sz.Width -gt $maxW -and $line -ne "") {
            $g.DrawString($line, $font, $brush, $x, $y)
            $y += $lh
            $line = $w
        } else { $line = $test }
    }
    if ($line -ne "") { $g.DrawString($line, $font, $brush, $x, $y); $y += $lh }
    return $y
}

function Wrap-Count {
    param($g, [string]$text, $font, [single]$maxW)
    if (-not $text) { return 0 }
    $words = $text -split '\s+'
    $line = ""; $n = 0
    foreach ($w in $words) {
        $test = if ($line -eq "") { $w } else { "$line $w" }
        if ($g.MeasureString($test, $font).Width -gt $maxW -and $line -ne "") { $n++; $line = $w } else { $line = $test }
    }
    if ($line -ne "") { $n++ }
    return $n
}

function Get-RoundRect {
    param([single]$x, [single]$y, [single]$w, [single]$h, [single]$r)
    $p = New-Object System.Drawing.Drawing2D.GraphicsPath
    $d = $r * 2
    $p.AddArc($x, $y, $d, $d, 180, 90)
    $p.AddArc($x + $w - $d, $y, $d, $d, 270, 90)
    $p.AddArc($x + $w - $d, $y + $h - $d, $d, $d, 0, 90)
    $p.AddArc($x, $y + $h - $d, $d, $d, 90, 90)
    $p.CloseFigure()
    return $p
}

function Draw-RoundBox {
    param($g, $brush, $pen, [single]$x, [single]$y, [single]$w, [single]$h, [single]$r = 6)
    $path = Get-RoundRect -x $x -y $y -w $w -h $h -r $r
    if ($brush) { $g.FillPath($brush, $path) }
    if ($pen) { $g.DrawPath($pen, $path) }
    $path.Dispose()
}

$script:OrbColors = @{
    "divine"       = @(255, 246, 214, 176, 132, 44)
    "exalted"      = @(168, 208, 255, 34, 78, 148)
    "chaos"        = @(206, 156, 236, 78, 34, 112)
    "alch"         = @(198, 226, 130, 84, 116, 26)
    "regal"        = @(226, 168, 214, 96, 34, 84)
    "mirror"       = @(206, 244, 252, 58, 118, 140)
    "ex"           = @(168, 208, 255, 34, 78, 148)
    "aug"          = @(200, 230, 200, 60, 110, 70)
    "transmutation"= @(206, 226, 236, 70, 96, 110)
    "alteration"   = @(196, 226, 250, 46, 90, 150)
    "chance"       = @(236, 220, 190, 120, 96, 60)
    "vaal"         = @(232, 150, 150, 130, 32, 32)
}

function Draw-CurrencyOrb {
    param($g, [single]$x, [single]$y, [single]$d, [string]$cur)
    $k = "$cur".ToLower()
    $img = Get-CurrencyImage -Id $k
    if ($img) {
        # тёмная «розетка» под иконкой, иначе тёмные орбы теряются на фоне
        $plate = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 26, 22, 15))
        $g.FillEllipse($plate, $x, $y, $d, $d)
        $plate.Dispose()
        $ring = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(255, 74, 62, 38), 1)
        $g.DrawEllipse($ring, $x, $y, $d - 0.5, $d - 0.5)
        $ring.Dispose()
        $old = $g.InterpolationMode
        $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $rectD = New-Object System.Drawing.RectangleF(($x + 1.5), ($y + 1.5), ($d - 3), ($d - 3))
        $g.DrawImage($img, $rectD)
        $g.InterpolationMode = $old
        return
    }
    $orbCol = if ($script:OrbColors.ContainsKey($k)) { $script:OrbColors[$k] } else { @(210, 200, 180, 90, 80, 60) }
    $c1 = [System.Drawing.Color]::FromArgb(255, $orbCol[0], $orbCol[1], $orbCol[2])
    $c2 = [System.Drawing.Color]::FromArgb(255, $orbCol[3], $orbCol[4], $orbCol[5])
    $rect = New-Object System.Drawing.RectangleF($x, $y, $d, $d)
    $br = New-Object System.Drawing.Drawing2D.LinearGradientBrush($rect, $c1, $c2, 135)
    $g.FillEllipse($br, $x, $y, $d, $d)
    $br.Dispose()
    $pen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(190, 18, 14, 8), 1)
    $g.DrawEllipse($pen, $x, $y, $d - 0.5, $d - 0.5)
    $pen.Dispose()
    $hl = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(110, 255, 255, 255))
    $g.FillEllipse($hl, ($x + $d * 0.24), ($y + $d * 0.16), ($d * 0.32), ($d * 0.24))
    $hl.Dispose()
}

$script:CurrencyImages = @{}
function Get-CurrencyImage {
    param([string]$Id)
    if (-not $Id) { return $null }
    if ($script:CurrencyImages.ContainsKey($Id)) { return $script:CurrencyImages[$Id] }
    $img = $null
    foreach ($p in @(
        (Join-Path $env:LOCALAPPDATA "PoE2Pawn\currency\$Id.png"),
        (Join-Path $root "assets\currency\$Id.png"))) {
        if (Test-Path $p) {
            try { $img = [System.Drawing.Image]::FromFile($p); break } catch { }
        }
    }
    $script:CurrencyImages[$Id] = $img
    return $img
}

# ================= окно =================
$form = New-Object System.Windows.Forms.Form
$form.Text = "PoE2Pawn"
$form.FormBorderStyle = "None"
$form.StartPosition = "CenterScreen"
$form.Size = New-Object System.Drawing.Size(1060, 700)
$form.BackColor = $C.bg
$form.KeyPreview = $true

if ($cfg.PSObject.Properties["windowX"] -and $cfg.PSObject.Properties["windowY"]) {
    $form.StartPosition = "Manual"
    $form.Location = New-Object System.Drawing.Point([int]$cfg.windowX, [int]$cfg.windowY)
}

$iconCandidates = @(
    (Join-Path $env:LOCALAPPDATA "PoE2Pawn\poe2pawn.ico"),
    (Join-Path $root "assets\poe2pawn.ico")
)
foreach ($ip in $iconCandidates) {
    if (Test-Path $ip) {
        try { $form.Icon = New-Object System.Drawing.Icon($ip); break } catch { }
    }
}

$header = New-Object System.Windows.Forms.Panel
$header.Location = New-Object System.Drawing.Point(0, 0)
$header.Size = New-Object System.Drawing.Size(1060, 64)
$header.BackColor = $C.bg
$header.Add_MouseDown({
    param($s, $e)
    if ($e.Button -eq [System.Windows.Forms.MouseButtons]::Left) {
        [W32]::ReleaseCapture() | Out-Null
        [W32]::SendMessage($form.Handle, 0xA1, [IntPtr]0x2, [IntPtr]0) | Out-Null
    }
})

$title = New-Object System.Windows.Forms.Label
$title.Text = "PoE2Pawn"
$title.Font = New-Object System.Drawing.Font("Georgia", 15)
$title.ForeColor = $C.gold
$title.AutoSize = $true
$title.Location = New-Object System.Drawing.Point(24, 12)
$header.Controls.Add($title)

$sub = New-Object System.Windows.Forms.Label
$sub.AutoSize = $true
$sub.Font = $fonts.uiS
$sub.ForeColor = $C.muted
$sub.Location = New-Object System.Drawing.Point(26, 38)
if ($build) { $sub.Text = "Билд: $($build.class) · $($build.ascendancy) · $($build.level) ур." }
elseif ($buildError) { $sub.Text = "Билд не загружен: $buildError" }
else { $sub.Text = "Билд не найден — сохрани сборку в PoB" }
$header.Controls.Add($sub)

# кнопка импорта билда
$btnHistory = New-Object System.Windows.Forms.Label
$btnHistory.Text = "история"
$btnHistory.AutoSize = $false
$btnHistory.TextAlign = "MiddleCenter"
$btnHistory.Size = New-Object System.Drawing.Size(96, 28)
$btnHistory.Location = New-Object System.Drawing.Point(756, 18)
$btnHistory.BackColor = [System.Drawing.Color]::FromArgb(24, 21, 15)
$btnHistory.ForeColor = $C.goldDim
$btnHistory.Font = $fonts.uiS
$btnHistory.Add_MouseEnter({ $this.BackColor = [System.Drawing.Color]::FromArgb(38, 32, 21) })
$btnHistory.Add_MouseLeave({ $this.BackColor = [System.Drawing.Color]::FromArgb(24, 21, 15) })
$btnHistory.Add_MouseClick({ Show-HistoryMenu })
$header.Controls.Add($btnHistory)

$btnImport = New-Object System.Windows.Forms.Label
$btnImport.Text = "＋ билд"
$btnImport.AutoSize = $false
$btnImport.TextAlign = "MiddleCenter"
$btnImport.Size = New-Object System.Drawing.Size(96, 28)
$btnImport.Location = New-Object System.Drawing.Point(864, 18)
$btnImport.BackColor = [System.Drawing.Color]::FromArgb(24, 21, 15)
$btnImport.ForeColor = $C.gold
$btnImport.Font = $fonts.uiS
$btnImport.Add_MouseEnter({ $this.BackColor = [System.Drawing.Color]::FromArgb(38, 32, 21) })
$btnImport.Add_MouseLeave({ $this.BackColor = [System.Drawing.Color]::FromArgb(24, 21, 15) })
$btnImport.Add_MouseClick({ Show-ImportDialog })
$header.Controls.Add($btnImport)

$btnMin = New-Object System.Windows.Forms.Label
$btnMin.Text = "—"; $btnMin.AutoSize = $false; $btnMin.TextAlign = "MiddleCenter"
$btnMin.Size = New-Object System.Drawing.Size(30, 30); $btnMin.Location = New-Object System.Drawing.Point(976, 16)
$btnMin.ForeColor = $C.goldDim; $btnMin.Font = $fonts.ui
$btnMin.Add_MouseEnter({ $this.ForeColor = $C.gold }); $btnMin.Add_MouseLeave({ $this.ForeColor = $C.goldDim })
$btnMin.Add_Click({ $form.WindowState = "Minimized" })
$header.Controls.Add($btnMin)

$btnClose = New-Object System.Windows.Forms.Label
$btnClose.Text = "✕"; $btnClose.AutoSize = $false; $btnClose.TextAlign = "MiddleCenter"
$btnClose.Size = New-Object System.Drawing.Size(30, 30); $btnClose.Location = New-Object System.Drawing.Point(1010, 16)
$btnClose.ForeColor = $C.goldDim; $btnClose.Font = $fonts.ui
$btnClose.Add_MouseEnter({ $this.ForeColor = $C.red }); $btnClose.Add_MouseLeave({ $this.ForeColor = $C.goldDim })
$btnClose.Add_Click({ $form.Close() })
$header.Controls.Add($btnClose)

# ------ табы ------
$script:Tab = $StartTab
$tabBar = New-Object System.Windows.Forms.Panel
$tabBar.Location = New-Object System.Drawing.Point(0, 64)
$tabBar.Size = New-Object System.Drawing.Size(1060, 36)
$tabBar.BackColor = $C.bg

$tabBar.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
    $tabs = @(
        @{ id = "build"; text = "БИЛД"; x = 24 },
        @{ id = "analysis"; text = "РАЗБОР"; x = 104 },
        @{ id = "dev";   text = "РАЗВИТИЕ"; x = 180 },
        @{ id = "plan";  text = "ПЛАН ЗАКУПКИ"; x = 276 },
        @{ id = "item";  text = "ПРЕДМЕТ"; x = 440 },
        @{ id = "ref";   text = "ЭТАЛОН"; x = 532 },
        @{ id = "help";  text = "КАК ПОЛЬЗОВАТЬСЯ"; x = 612 }
    )
    foreach ($t in $tabs) {
        $active = ($script:Tab -eq $t.id)
        $col = if ($active) { $C.gold } else { $C.muted }
        $g.DrawString($t.text, $fonts.caps, (New-Object System.Drawing.SolidBrush($col)), $t.x, 12)
        if ($active) {
            $sz = $g.MeasureString($t.text, $fonts.caps)
            $g.DrawLine((New-Object System.Drawing.Pen($C.gold, 2)), $t.x, 32, $t.x + $sz.Width, 32)
        }
    }
    $g.DrawLine((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(40, 36, 26))), 0, 35, 1060, 35)
})

$tabBar.Add_MouseClick({
    param($s, $e)
    if ($e.X -lt 100) { $script:Tab = "build" }
    elseif ($e.X -lt 176) { $script:Tab = "analysis" }
    elseif ($e.X -lt 268) { $script:Tab = "dev" }
    elseif ($e.X -lt 436) { $script:Tab = "plan" }
    elseif ($e.X -lt 528) { $script:Tab = "item" }
    elseif ($e.X -lt 608) { $script:Tab = "ref" }
    else { $script:Tab = "help" }
    $card.Visible = ($script:Tab -eq "item")
    $eval.Visible = ($script:Tab -eq "item")
    $buildLeft.Visible = ($script:Tab -eq "build")
    $buildRight.Visible = ($script:Tab -eq "build")
    $planPanel.Visible = ($script:Tab -eq "plan")
    $helpPanel.Visible = ($script:Tab -eq "help")
    $analysisPanel.Visible = ($script:Tab -eq "analysis")
    if ($script:Tab -eq "analysis") { Ensure-BuildBase; $analysisPanel.Invalidate() }
    $refPanel.Visible = ($script:Tab -eq "ref")
    if ($script:Tab -eq "ref") { Ensure-BuildBase; Ensure-RefBase; $refPanel.Invalidate() }
    $devPanel.Visible = ($script:Tab -eq "dev")
    if ($script:Tab -eq "dev") { Update-DevPlan; $devPanel.Invalidate() }
    $tabBar.Invalidate()
    $card.Invalidate(); $eval.Invalidate(); $buildLeft.Invalidate(); $buildRight.Invalidate(); $planPanel.Invalidate(); $helpPanel.Invalidate()
})

# ================= карточка предмета =================
$card = New-Object System.Windows.Forms.Panel
$card.Location = New-Object System.Drawing.Point(0, 100)
$card.Size = New-Object System.Drawing.Size(536, 600)
$card.BackColor = $C.bg

$card.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.SmoothingMode = "AntiAlias"
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
    $g.DrawRectangle((New-Object System.Drawing.Pen($C.line, 1)), 18, 10, 500, 570)
    $x = 34; $y = 24; $w = 470

    if (-not $script:State.item) {
        $g.DrawString("Наведи предмет в игре", $fonts.serifB, (New-Object System.Drawing.SolidBrush($C.muted)), $x, 40)
        $g.DrawString("и нажми Ctrl+C", $fonts.serifB, (New-Object System.Drawing.SolidBrush($C.muted)), $x, 70)
        $g.DrawString("Предмет появится здесь.", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x, 110)
        if ($script:State.status -like "*Клиент на русском*") {
            $g.DrawString("Клиент игры на русском", $fonts.serifB, (New-Object System.Drawing.SolidBrush($C.red)), $x, 170)
            $g.DrawString("Поставь английский язык в настройках игры —", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.muted)), $x, 206)
            $g.DrawString("тогда Ctrl+C даст текст, который поймут PoB и Pawn.", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.muted)), $x, 226)
        }
        return
    }

    $it = $script:State.item
    $rc = Get-RarityColor $it.rarity
    $g.DrawString($it.rarity.ToUpper(), $fonts.caps, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x, $y)
    $y += 16
    $g.DrawString($it.name, $fonts.serifB, (New-Object System.Drawing.SolidBrush($rc)), $x, $y)
    $y += 26
    if ($it.base -ne $it.name) { $g.DrawString($it.base, $fonts.serif, (New-Object System.Drawing.SolidBrush($C.text)), $x, $y); $y += 22 }
    $y += 6

    $pin = $script:State.pinned
    if ($pin -and $pin.item -and $pin.item.name -eq $it.name -and $pin.item.base -eq $it.base) {
        $g.DrawRectangle((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(120, 100, 60), 1)), $x + 396, 20, 74, 22)
        $g.DrawString("A · закреплён", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.gold)), $x + 402, 26)
    }
    $g.DrawLine((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(60, 52, 36))), $x, $y, $x + $w, $y)
    $y += 12

    $props = @()
    if ($it.stats.armour -gt 0) { $props += "Броня: $([int]$it.stats.armour)" }
    if ($it.stats.evasion -gt 0) { $props += "Уклонение: $([int]$it.stats.evasion)" }
    if ($it.stats.es -gt 0) { $props += "Энергощит: $([int]$it.stats.es)" }
    if ($it.stats.spirit -gt 0) { $props += "Spirit: $([int]$it.stats.spirit)" }
    if ($it.itemLevel -gt 0) { $props += "Item Level: $($it.itemLevel)" }
    foreach ($p in $props) { $g.DrawString($p, $fonts.serifS, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y); $y += 18 }
    if ($props.Count -gt 0) { $g.DrawLine((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(50, 44, 30))), $x, $y + 2, $x + $w, $y + 2); $y += 12 }

    foreach ($m in $it.mods) {
        $g.DrawString($m, $fonts.serifS, (New-Object System.Drawing.SolidBrush($C.mod)), $x, $y)
        $y += 19
        if ($y -gt 560) { break }
    }
})

# ================= оценка предмета =================
$eval = New-Object System.Windows.Forms.Panel
$eval.Location = New-Object System.Drawing.Point(536, 100)
$eval.Size = New-Object System.Drawing.Size(524, 600)
$eval.BackColor = $C.panel

$eval.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.SmoothingMode = "AntiAlias"
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
    $x = 26; $y = 22
    $r = $script:State.result
    $it = $script:State.item

    $g.DrawString("ВЕРДИКТ ПО ТВОЕМУ БИЛДУ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
    $y += 20
    if (-not $it -or -not $r) {
        $g.DrawString("—", $fonts.big, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
        $y += 72
        $g.DrawString("Как только прочитаю предмет,", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
        $g.DrawString("здесь появится разница с надетым.", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y + 20)
        return
    }

    # вердикт
    $vcol = switch ($r.verdict) { "yes" { $C.green } "no" { $C.red } default { $C.amber } }

    # кнопки
    $isPinned = [bool]($script:State.pinned)
    $chipTxt = if ($isPinned) { "A закреплён · снять" } else { "закрепить A" }
    $chipBg = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(30, 26, 18))
    $chipPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(80, 66, 42), 1)
    Draw-RoundBox -g $g -brush $chipBg -pen $chipPen -x ($x + 186) -y 12 -w 136 -h 26 -r 5
    $g.DrawString("надеть в план", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.green)), $x + 199, 19)
    Draw-RoundBox -g $g -brush $chipBg -pen $chipPen -x ($x + 330) -y 12 -w 140 -h 26 -r 5
    $g.DrawString($chipTxt, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.gold)), $x + 341, 19)

    # баннер вердикта
    $bandW = 340; $bandH = 56
    $bandBg = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(24, $vcol))
    Draw-RoundBox -g $g -brush $bandBg -pen $null -x ($x - 6) -y ($y - 10) -w $bandW -h $bandH -r 8
    $g.FillRectangle((New-Object System.Drawing.SolidBrush($vcol)), $x - 6, $y - 2, 4, $bandH - 16)
    $g.DrawString($r.verdictLabel, $fonts.big, (New-Object System.Drawing.SolidBrush($vcol)), $x + 10, $y - 8)
    $y += 54

    $reasons = @($r.reasons | Select-Object -First 3)
    foreach ($rs in $reasons) {
        $g.DrawString("· $rs", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.text)), $x, $y)
        $y += 17
    }
    $y += 4

    if ($script:State.compare) {
        $cmp = $script:State.compare
        $an = if ($cmp.aName) { $cmp.aName } else { "A" }
        if ($an.Length -gt 14) { $an = $an.Substring(0, 13) + "…" }
        $txt = ("{0}: EHP {1:+0.0;-0.0}%  ·  B: EHP {2:+0.0;-0.0}%" -f $an, $cmp.a.ehpPct, $cmp.b.ehpPct)
        if ($cmp.winner -ne "=") { $txt += "  →  лучше $($cmp.winner)" }
        $col = if ($cmp.winner -eq "A") { $C.amber } elseif ($cmp.winner -eq "B") { $C.green } else { $C.muted }
        $g.DrawString($txt, $fonts.uiS, (New-Object System.Drawing.SolidBrush($col)), $x, $y)
        $y += 18
    }
    $y += 2

    $slotName = if ($r.slot) { $r.slot } else { "?" }
    $slotLine = if ($r.current) { "слот: $slotName  ·  надето: $($r.current.name)" } else { "слот: $slotName  ·  пусто" }
    $g.DrawString($slotLine, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x, $y)
    $y += 22

    $g.DrawLine((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(50, 44, 30))), $x, $y, $x + 470, $y)
    $y += 14

    $pobOk = [bool]($script:State.pob -and $script:State.pob.ok)
    $pb = if ($pobOk) { $script:State.pob.best } else { $null }
    $rows = @()
    if ($pobOk) {
        $rows += @{ l = "Жизнь";     a = [int]$pb.base.life; b = [int]$pb.new.life; d = [int]($pb.new.life - $pb.base.life); cap = $false }
        $rows += @{ l = "Энергощит"; a = [int]$pb.base.es;   b = [int]$pb.new.es;   d = [int]($pb.new.es - $pb.base.es);     cap = $false }
        $rows += @{ l = "Огонь";     a = [int]$pb.base.fire; b = [int]$pb.new.fire; d = [int]($pb.new.fire - $pb.base.fire); cap = $true }
        $rows += @{ l = "Холод";     a = [int]$pb.base.cold; b = [int]$pb.new.cold; d = [int]($pb.new.cold - $pb.base.cold); cap = $true }
        $rows += @{ l = "Молния";    a = [int]$pb.base.light; b = [int]$pb.new.light; d = [int]($pb.new.light - $pb.base.light); cap = $true }
    } else {
        $rows += @{ l = "Жизнь";  a = [int]$script:State.buildLife; b = [int]$r.newLife; d = [int]$r.dLife; cap = $false }
        $rows += @{ l = "Энергощит"; a = [int]$script:State.buildES; b = [int]$r.newES; d = [int]$r.dES; cap = $false }
        $rows += @{ l = "Огонь";  a = [int]$script:State.buildFire;  b = [int]$r.newFire;  d = [int]$r.dFire;  cap = $true }
        $rows += @{ l = "Холод";  a = [int]$script:State.buildCold;  b = [int]$r.newCold;  d = [int]$r.dCold;  cap = $true }
        $rows += @{ l = "Молния"; a = [int]$script:State.buildLight; b = [int]$r.newLight; d = [int]$r.dLight; cap = $true }
    }

    foreach ($row in $rows) {
        $g.DrawString($row.l, $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), $x, $y)
        $g.DrawString("$($row.a) → $($row.b)", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), $x + 120, $y)
        $d = $row.d
        if ($d -ne 0) {
            $capped = ($row.cap -and $row.b -ge 75 -and $d -gt 0)
            $dtxt = if ($capped) { "излишек $d" } elseif ($d -gt 0) { "+$d" } else { "$d" }
            $dc = if ($capped) { $C.amber } elseif ($d -gt 0) { $C.green } else { $C.red }
            $g.DrawString($dtxt, $fonts.uiS, (New-Object System.Drawing.SolidBrush($dc)), $x + 300, $y + 1)
        }
        $y += 25
    }

    $y += 8
    $g.DrawLine((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(50, 44, 30))), $x, $y, $x + 470, $y)
    $y += 14

    # --- точный расчёт PoB ---
    $pob = $script:State.pob
    if ($pob -and $pob.ok) {
        $bd = [double]$pb.base.dot + [double]$pb.base.dps
        $nd = [double]$pb.new.dot + [double]$pb.new.dps
        $be = [double]$pb.base.ehp
        $ne = [double]$pb.new.ehp

        $g.DrawString("ТОЧНЫЙ РАСЧЁТ PoB", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x, $y)
        $y += 18

        $g.DrawString("Урон", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), $x, $y)
        $g.DrawString(("{0:N0} → {1:N0}" -f $bd, $nd), $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), $x + 120, $y)
        if ($bd -gt 0) {
            $pd = (($nd - $bd) / $bd) * 100
            $pt = if ($pd -ge 0) { "+{0:N1}%" -f $pd } else { "{0:N1}%" -f $pd }
            $pc = if ($pd -gt 0.05) { $C.green } elseif ($pd -lt -0.05) { $C.red } else { $C.muted }
            $g.DrawString($pt, $fonts.uiS, (New-Object System.Drawing.SolidBrush($pc)), $x + 300, $y + 1)
        }
        $y += 25

        $g.DrawString("EHP", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), $x, $y)
        $g.DrawString(("{0:N0} → {1:N0}" -f $be, $ne), $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), $x + 120, $y)
        if ($be -gt 0) {
            $pd = (($ne - $be) / $be) * 100
            $pt = if ($pd -ge 0) { "+{0:N1}%" -f $pd } else { "{0:N1}%" -f $pd }
            $pc = if ($pd -gt 0.05) { $C.green } elseif ($pd -lt -0.05) { $C.red } else { $C.muted }
            $g.DrawString($pt, $fonts.uiS, (New-Object System.Drawing.SolidBrush($pc)), $x + 300, $y + 1)
        }
        $y += 25
    } elseif ($pob -and -not $pob.ok) {
        $g.DrawString("PoB не посчитал: $($pob.error)", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.red)), $x, $y)
        $y += 20
    }

    $warns = @()
    if ($r.wastedRes -gt 0) { $warns += "Сопротивления: $([int]$r.wastedRes)% уйдёт в излишек сверх капа 75%" }
    $still = @()
    foreach ($pair in @(@("огонь", $r.newFire), @("холод", $r.newCold), @("молния", $r.newLight))) {
        if ($pair[1] -lt 75) { $still += "$($pair[0]) $([int]$pair[1])%" }
    }
    if ($still.Count -gt 0) { $warns += "После замены всё ещё ниже капа: $($still -join ', ')" }

    if ($warns.Count -eq 0) {
        $g.DrawString("Проблем не видно", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.green)), $x, $y)
    } else {
        foreach ($wtxt in $warns) {
            $g.FillEllipse((New-Object System.Drawing.SolidBrush($C.amber)), $x, $y + 5, 6, 6)
            $g.DrawString($wtxt, $fonts.uiS, (New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(200, 180, 150))), $x + 14, $y)
            $y += 23
        }
    }

    $hint = switch ($r.verdict) {
        "yes" { "Берёшь? Нажми «надеть в план» — план и диагностика пересчитаются." }
        "no" { "Лучше поискать другой вариант — смотри вкладку «План закупки»." }
        default { "Можно сравнить: закрепи этот предмет и скопируй второй." }
    }
    $g.DrawString($hint, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x, 524)
    $g.DrawString($script:State.status, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $x, 560)
})

$eval.Add_MouseClick({
    param($s, $e)
    if ($e.Y -ge 12 -and $e.Y -le 36) {
        if ($e.X -ge 212 -and $e.X -le 348) { Apply-ItemToPlan; return }
        if ($e.X -ge 356 -and $e.X -le 496) { Toggle-Pin; return }
    }
})

# ================= диагностика билда =================
$buildLeft = New-Object System.Windows.Forms.Panel
$buildLeft.Location = New-Object System.Drawing.Point(0, 100)
$buildLeft.Size = New-Object System.Drawing.Size(636, 600)
$buildLeft.BackColor = $C.bg

$buildLeft.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.SmoothingMode = "AntiAlias"
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
    $x = 24; $y = 14

    $g.DrawString("ДИАГНОЗ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
    $y += 20

    if (-not $script:advice) {
        $g.DrawString("Билд не загружен", $fonts.mid, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
        $g.DrawString("Проверь путь в config.json", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y + 30)
        return
    }

    $a = $script:advice
    $high = @($a.problems | Where-Object { $_.sev -eq "high" }).Count
    $mid  = @($a.problems | Where-Object { $_.sev -eq "mid" }).Count
    $verdictText = if ($high -gt 0) { "Требует внимания" } elseif ($mid -gt 0) { "Есть что подтянуть" } else { "Всё в порядке" }
    $verdictCol = if ($high -gt 0) { $C.red } elseif ($mid -gt 0) { $C.amber } else { $C.green }
    $g.DrawString($verdictText, $fonts.mid, (New-Object System.Drawing.SolidBrush($verdictCol)), $x, $y)
    $y += 28
    $subTxt = "$($a.problems.Count) проблем · пул $([int]$a.pool) · EHP $([int]$a.ehp)"
    $g.DrawString($subTxt, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
    $y += 22
    $g.DrawLine((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(50, 44, 30))), $x, $y, $x + 580, $y)
    $y += 12

    foreach ($p in $a.problems) {
        if ($y -gt 540) { break }
        $col = switch ($p.sev) { "high" { $C.red } "mid" { $C.amber } default { $C.muted } }
        $dLines = Wrap-Count -g $g -text $p.detail -font $fonts.ui -maxW 470
        $fLines = Wrap-Count -g $g -text $p.fix -font $fonts.uiS -maxW 470
        $h = 14 + 20 + ($dLines * 13) + ($fLines * 13) + 10

        $g.FillRectangle((New-Object System.Drawing.SolidBrush($col)), $x, $y + 2, 3, $h - 6)
        $g.DrawString($p.title, $fonts.uiB, (New-Object System.Drawing.SolidBrush($C.text)), $x + 12, $y)
        $yy = $y + 18
        $yy = Draw-Wrapped -g $g -text $p.detail -font $fonts.ui -brush (New-Object System.Drawing.SolidBrush($C.muted)) -x ($x + 12) -y $yy -maxW 470 -lh 13
        $yy = Draw-Wrapped -g $g -text $p.fix -font $fonts.uiS -brush (New-Object System.Drawing.SolidBrush($C.goldDim)) -x ($x + 12) -y ($yy + 2) -maxW 400 -lh 13
        if ($p.gain) {
            $gainTxt = $p.gain
            $sz = $g.MeasureString($gainTxt, $fonts.uiS)
            $gx = $x + 580 - $sz.Width
            $g.DrawString($gainTxt, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.green)), $gx, $y + 2)
        }
        $y += $h + 6
    }
})

# ================= шмот =================
$buildRight = New-Object System.Windows.Forms.Panel
$buildRight.Location = New-Object System.Drawing.Point(636, 100)
$buildRight.Size = New-Object System.Drawing.Size(424, 600)
$buildRight.BackColor = $C.panel

$buildRight.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.SmoothingMode = "AntiAlias"
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
    $x = 26; $y = 16
    $g.DrawString("ШМОТ: ЧТО НЕ ТАК", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
    $y += 22

    if (-not $script:advice) { return }
    $a = $script:advice

    $bad = @($a.rows | Where-Object { $_.issues -notcontains "в порядке" })
    $good = @($a.rows | Where-Object { $_.issues -contains "в порядке" })

    foreach ($r in $bad) {
        $g.DrawString($r.display, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
        $name = $r.name
        if ($name.Length -gt 24) { $name = $name.Substring(0, 23) + "…" }
        $g.DrawString($name, $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), $x + 92, $y - 1)
        $g.DrawString(($r.issues -join ", "), $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.amber)), $x + 92, $y + 13)
        $y += 34
        if ($y -gt 400) { break }
    }

    if ($good.Count -gt 0) {
        $y += 6
        $g.DrawLine((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(50, 44, 30))), $x, $y, $x + 372, $y)
        $y += 10
        $g.DrawString("ОСТАЛЬНОЕ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
        $y += 18
        foreach ($r in $good) {
            if ($y -gt 520) { break }
            $g.DrawString($r.display, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
            $g.DrawString($r.name, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x + 92, $y)
            $y += 18
        }
    }

    # порядок действий
    $oy = 452
    $g.DrawLine((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(50, 44, 30))), $x, $oy, $x + 372, $oy)
    $oy += 12
    $g.DrawString("ПОРЯДОК ДЕЙСТВИЙ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $oy)
    $oy += 20

    $steps = @()
    $badElems = @()
    if ($a.fire -lt 75) { $badElems += "огонь" }
    if ($a.cold -lt 75) { $badElems += "холод" }
    if ($a.light -lt 75) { $badElems += "молния" }
    if ($badElems.Count -gt 0) { $steps += "Закрыть капы: $($badElems -join ', ')" }
    if (-not ($a.rows | Where-Object { $_.slot -eq "Body Armour" })) { $steps += "Тело: доспех с жизнью/ES" }
    if ($a.crit -gt 20) { $steps += "Крит переложить в DoT-множитель" }
    if ($steps.Count -eq 0) { $steps += "Ничего не трогать — билд в порядке" }

    $i = 1
    foreach ($st in $steps) {
        if ($oy -gt 545) { break }
        $g.DrawString("$i.", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x, $oy)
        $g.DrawString($st, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.text)), $x + 16, $oy)
        $oy += 18
        $i++
    }

    $g.DrawString("F5 — перечитать билд", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $x, 570)
})

# ================= план закупки =================
$planPanel = New-Object System.Windows.Forms.Panel
$planPanel.Location = New-Object System.Drawing.Point(0, 100)
$planPanel.Size = New-Object System.Drawing.Size(1060, 600)
$planPanel.BackColor = $C.bg

$btnPrices = New-Object System.Windows.Forms.Button
$btnPrices.Text = "узнать цены"
$btnPrices.Size = New-Object System.Drawing.Size(140, 26)
$btnPrices.Location = New-Object System.Drawing.Point(880, 12)
$btnPrices.FlatStyle = "Flat"
$btnPrices.BackColor = [System.Drawing.Color]::FromArgb(24, 21, 15)
$btnPrices.ForeColor = $C.gold
$btnPrices.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(90, 74, 44)
$btnPrices.Add_Click({
    if ($script:PriceJob) { return }
    # принудительное обновление: чистим кэш и запрашиваем заново
    $script:PriceCache = @{}
    $script:State.status = "Считаю цены по трейду…"
    Start-Prices
})
$planPanel.Controls.Add($btnPrices)

$planPanel.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.SmoothingMode = "AntiAlias"
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
    $x = 28; $y = 16
    $g.DrawString("ПЛАН ЗАКУПКИ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
    $y += 18
    $g.DrawString("что искать в первую очередь и что это даст", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x, $y)
    $y += 26

    # что уже закрыто
    if ($script:advice) {
        $adv = $script:advice
        $minRes = [math]::Min([double]$adv.fire, [math]::Min([double]$adv.cold, [double]$adv.light))
        $resTxt = if ($minRes -ge 75) { "✓ резисты закрыты" } else { "✗ недокап: огонь $([int]$adv.fire), холод $([int]$adv.cold), молния $([int]$adv.light)" }
        $resCol = if ($minRes -ge 75) { $C.green } else { $C.red }
        $g.DrawString($resTxt, $fonts.uiS, (New-Object System.Drawing.SolidBrush($resCol)), $x, $y)

        $slotNames = @("Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt", "Ring 1", "Ring 2", "Weapon 1")
        $emptySlots = @($slotNames | Where-Object { -not $script:build.slots.ContainsKey($_) }).Count
        $slotTxt = if ($emptySlots -eq 0) { "✓ слоты заняты" } else { "✗ пустых слотов: $emptySlots" }
        $slotCol = if ($emptySlots -eq 0) { $C.green } else { $C.amber }
        $g.DrawString($slotTxt, $fonts.uiS, (New-Object System.Drawing.SolidBrush($slotCol)), ($x + 380), $y)

        $poolTxt = "пул: {0:N0}" -f ([double]$adv.life + [double]$adv.es)
        $g.DrawString($poolTxt, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), ($x + 700), $y)
        $y += 24
    } else {
        $y += 6
    }

    if (-not $script:plan -or $script:plan.Count -eq 0) {
        $g.DrawString("Нет данных по билду", $fonts.mid, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
        return
    }

    $i = 0
    foreach ($p in $script:plan) {
        if ($y -gt 520) { break }
        $i++
        Draw-RoundBox -g $g `
            -brush (New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(17, 15, 11))) `
            -pen (New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(38, 32, 21), 1)) `
            -x ($x - 10) -y ($y - 6) -w 1004 -h 68 -r 6
        $cy = $y + 18
        $g.FillEllipse((New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(40, 33, 22))), $x, $y + 6, 26, 26)
        $g.DrawEllipse((New-Object System.Drawing.Pen($C.goldDim, 1)), $x, $y + 6, 26, 26)
        $g.DrawString("$i", $fonts.uiB, (New-Object System.Drawing.SolidBrush($C.gold)), $x + 8, $y + 11)

        $g.DrawString($p.slot, $fonts.midS, (New-Object System.Drawing.SolidBrush($C.text)), $x + 42, $y + 4)
        $g.DrawString($p.target, $fonts.ui, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x + 42, $y + 26)
        $g.DrawString($p.why, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $x + 42, $y + 44)

        $eff = $p.effect
        $priceKey = "$($p.slot)|$($p.target)"
        $priceObj = $script:PriceCache[$priceKey]
        $rightEdge = $x + 840
        $priceW = 0

        if ($priceObj -and $priceObj.currency) {
            $d = 20
            $amtSize = $g.MeasureString($priceObj.amount, $fonts.uiB)
            $secTxt = if ($priceObj.PSObject.Properties["amount2"]) { "$($priceObj.amount2)" } else { "" }
            $secSize = if ($secTxt) { $g.MeasureString(" / $secTxt", $fonts.uiS) } else { $null }
            $priceW = $d + 7 + $amtSize.Width + $(if ($secSize) { $secSize.Width } else { 0 })
            Draw-CurrencyOrb -g $g -x ($rightEdge - $priceW) -y ($y + 7) -d $d -cur $priceObj.currency
            $g.DrawString($priceObj.amount, $fonts.uiB, (New-Object System.Drawing.SolidBrush($C.green)),
                ($rightEdge - $amtSize.Width - $(if ($secSize) { $secSize.Width } else { 0 })), ($y + 9))
            if ($secSize) {
                $g.DrawString(" / $secTxt", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)),
                    ($rightEdge - $secSize.Width), ($y + 12))
            }
            $priceW += 14
        } elseif ($priceObj -and $priceObj.price) {
            # старая запись кэша строкой
            $psz = $g.MeasureString($priceObj.price, $fonts.uiS)
            $priceW = $psz.Width + 14
            $g.DrawString($priceObj.price, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)),
                ($rightEdge - $psz.Width), ($y + 12))
        } elseif ($script:PriceJob) {
            $psz = $g.MeasureString("цена…", $fonts.uiS)
            $priceW = $psz.Width + 14
            $g.DrawString("цена…", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)),
                ($rightEdge - $psz.Width), ($y + 12))
        }

        $sz = $g.MeasureString($eff, $fonts.ui)
        $g.DrawString($eff, $fonts.ui, (New-Object System.Drawing.SolidBrush($C.green)),
            ($rightEdge - $priceW - $sz.Width), $y + 12)

        if ($p.cat) {
            $chipX = $x + 864; $chipY = $y + 6
            $g.DrawRectangle((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(110, 92, 58), 1)), $chipX, $chipY, 116, 28)
            $g.DrawString("трейд ↗", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.gold)), $chipX + 32, $chipY + 8)
        }

        $y += 72
    }

    # что уже надето виртуально — с крестиком
    $script:PlanAppliedHit = @()
    if ($script:State.applied -and $script:State.applied.Count -gt 0) {
        $y += 4
        $g.DrawString("ВИРТУАЛЬНО НАДЕТО", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
        $y += 20
        $idx = 0
        foreach ($a in $script:State.applied) {
            if ($y -gt 536) { break }
            $nm = if ($a.PSObject.Properties["name"] -and $a.name) { $a.name } else { "предмет" }
            $g.DrawString("$($a.slot) · $nm", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), $x, $y)
            $g.DrawString("✕ снять", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.red)), $x + 520, $y + 1)
            $script:PlanAppliedHit += @{ i = $idx; x = $x + 512; y = $y - 4; w = 64; h = 22 }
            $y += 22
            $idx++
        }
    }

    $note = "Проценты — прикидка. Цены — по фильтру плана (мин. моды), из живых лотов; не за конкретную вещь."
    if ($script:PriceJob) { $note = "Считаю цены по трейду… это занимает до минуты: у трейда жёсткие лимиты." }
    elseif ($script:PriceSavedAt) { $note = "Цены на " + $script:PriceSavedAt.ToString("HH:mm") + " · по фильтру плана, включая офлайн-продавцов · «узнать цены» обновит" }
    if ($script:State.applied -and $script:State.applied.Count -gt 0) {
        $n = $script:State.applied.Count
        $word = if ($n -eq 1) { "предмет" } else { "предметов" }
        $adj = if ($n -eq 1) { "надетый" } else { "надетых" }
        $note = "План учитывает $n виртуально $adj $word · R — сбросить"
    }
    $g.DrawString($note, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $x, 560)
})

$planPanel.Add_MouseClick({
    param($s, $e)
    # крестики у виртуально надетых
    if ($script:PlanAppliedHit) {
        foreach ($h in $script:PlanAppliedHit) {
            if ($e.X -ge $h.x -and $e.X -le ($h.x + $h.w) -and $e.Y -ge $h.y -and $e.Y -le ($h.y + $h.h)) {
                Remove-Applied -Index $h.i
                return
            }
        }
    }
    if (-not $script:plan -or $script:plan.Count -eq 0) { return }
    $idx = [math]::Floor(($e.Y - 64) / 72)
    if ($idx -lt 0 -or $idx -ge $script:plan.Count) { return }
    $row = $script:plan[$idx]
    try {
        $url = New-TradeUrl -Row $row -League $tradeLeague -StatsPath $tradeStatsPath
        if ($url) {
            $url | Set-Content (Join-Path $env:TEMP "pawn_last_trade.txt") -Encoding UTF8
            Start-Process $url
        }
    } catch { }
})

# ================= справка =================
$devPanel = New-Object System.Windows.Forms.Panel
$devPanel.Location = New-Object System.Drawing.Point(0, 100)
$devPanel.Size = New-Object System.Drawing.Size(1060, 600)
$devPanel.BackColor = $C.bg

$btnDevPrices = New-Object System.Windows.Forms.Button
$btnDevPrices.Text = "узнать цены"
$btnDevPrices.Size = New-Object System.Drawing.Size(140, 26)
$btnDevPrices.Location = New-Object System.Drawing.Point(880, 12)
$btnDevPrices.FlatStyle = "Flat"
$btnDevPrices.BackColor = [System.Drawing.Color]::FromArgb(24, 21, 15)
$btnDevPrices.ForeColor = $C.gold
$btnDevPrices.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(90, 74, 44)
$btnDevPrices.Add_Click({
    if ($script:PriceJob) { return }
    $script:State.status = "Считаю цены по трейду…"
    Start-DevPrices
})
$devPanel.Controls.Add($btnDevPrices)

$btnDevTree = New-Object System.Windows.Forms.Button
$btnDevTree.Text = "узлы дерева"
$btnDevTree.Size = New-Object System.Drawing.Size(140, 26)
$btnDevTree.Location = New-Object System.Drawing.Point(730, 12)
$btnDevTree.FlatStyle = "Flat"
$btnDevTree.BackColor = [System.Drawing.Color]::FromArgb(24, 21, 15)
$btnDevTree.ForeColor = $C.gold
$btnDevTree.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(90, 74, 44)
$btnDevTree.Add_Click({
    if (-not ($script:PobWorker -and -not $script:PobWorker.HasExited)) { return }
    if ($script:DevTreeBusy) { return }
    $script:DevTreeBusy = $true
    $script:State.status = "Перебираю узлы дерева…"
    try { $devPanel.Invalidate(); $form.Refresh() } catch { }
    try {
        $res = Invoke-PobTreeMeasure -BuildPath $script:buildFile -Depth 3 -Limit 50 -Applied $script:State.applied
        $script:DevTree = if ($res -and $res.ok) { @($res.tree) } else { @() }
        $script:State.status = "Узлов с приростом: $($script:DevTree.Count)"
    } catch {
        $script:DevTree = @()
        $script:State.status = "Не удалось перебрать узлы"
    }
    $script:DevTreeBusy = $false
    try { $devPanel.Invalidate() } catch { }
})
$devPanel.Controls.Add($btnDevTree)

$devPanel.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    try {
    $g.SmoothingMode = "AntiAlias"
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
    $x = 28; $y = 16
    $g.DrawString("ПЛАН РАЗВИТИЯ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
    $y += 18
    $g.DrawString("что даст больше всего — посчитано движком PoB для твоего билда", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x, $y)
    $y += 34

    if (-not $script:build) { $g.DrawString("Билд не загружен", $fonts.mid, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y); return }
    if (-not $script:DevRows) {
        $g.DrawString("Считаю варианты через PoB…", $fonts.mid, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x, $y)
        $g.DrawString("Около 10 прогонов движка: пара секунд.", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y + 30)
        return
    }

    $i = 0
    $script:DevHit = @()
    foreach ($r in $script:DevRows) {
        if ($y -gt 520) { break }
        $i++
        Draw-RoundBox -g $g `
            -brush (New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(17, 15, 11))) `
            -pen (New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(38, 32, 21), 1)) `
            -x ($x - 10) -y ($y - 6) -w 1004 -h 56 -r 6
        $g.FillEllipse((New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(40, 33, 22))), $x, ($y + 2), 24, 24)
        $g.DrawString("$i", $fonts.uiB, (New-Object System.Drawing.SolidBrush($C.gold)), ($x + 7), ($y + 6))
        $g.DrawString($r.label, $fonts.midS, (New-Object System.Drawing.SolidBrush($C.text)), ($x + 38), ($y - 2))

        $col = if ($r.dps -ge 5) { $C.green } elseif ($r.dps -gt 0) { $C.amber } else { $C.red }
        $txt = "{0:+0.0;-0.0}% урона" -f $r.dps
        $sz = $g.MeasureString($txt, $fonts.uiB)
        $g.DrawString($txt, $fonts.uiB, (New-Object System.Drawing.SolidBrush($col)), ($x + 990 - $sz.Width), ($y + 2))

        $note = if ($r.ehp -gt 0.5) { "{0:+0.0}% живучести" -f $r.ehp } else { "" }
        if ($note) { $g.DrawString($note, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), ($x + 38), ($y + 26)) }

        if ($r.stat -and $r.cat) {
            $chipX = $x + 800; $chipY = $y + 4
            $g.DrawRectangle((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(110, 92, 58), 1)), $chipX, $chipY, 96, 24)
            $g.DrawString("трейд ↗", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.gold)), $chipX + 22, $chipY + 6)
            $script:DevHit += @{ x = $chipX; y = $chipY; w = 96; h = 24; stat = $r.stat; min = $r.min; cat = $r.cat }

            $pk = "dev|$($r.label)"
            $po = $script:PriceCache[$pk]
            if ($po -and $po.currency) {
                $dOrb = 20
                $orbX = $chipX - 34
                Draw-CurrencyOrb -g $g -x $orbX -y ($y + 6) -d $dOrb -cur $po.currency
                $amt = "$($po.amount)"
                $asz = $g.MeasureString($amt, $fonts.uiB)
                $g.DrawString($amt, $fonts.uiB, (New-Object System.Drawing.SolidBrush($C.green)),
                    ($orbX - $asz.Width - 5), ($y + 8))
            }
        }
        $y += 64
    }

    # дерево
    if ($script:DevTreeBusy) {
        $g.DrawString("Перебираю узлы дерева…", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), 28, 470)
    } elseif ($script:DevTree -and $script:DevTree.Count -gt 0) {
        $g.DrawString("ДЕРЕВО: ЧТО ВЗЯТЬ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), 28, 462)
        $ty = 484
        $tn = 0
        foreach ($t in $script:DevTree) {
            if ($tn -ge 3) { break }
            $g.DrawString($t.name, $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), 28, $ty)
            $txt = "{0:+0.0} урона" -f [double]$t.dps
            if ([double]$t.ehp -gt 0.3) { $txt += (" · {0:+0.0} живучести" -f [double]$t.ehp) }
            $sz2 = $g.MeasureString($txt, $fonts.uiB)
            $g.DrawString($txt, $fonts.uiB, (New-Object System.Drawing.SolidBrush($C.green)), (1010 - $sz2.Width), $ty)
            $ty += 22
            $tn++
        }
    }

    $g.DrawString("Моды и гемы считаются автоматически; узлы дерева — по кнопке «узлы дерева».",
        $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), 28, 566)
    } catch {
        try {
            $ci = if ($null -eq $C) { "null" } else { $C.GetType().Name }
            $mi = if ($null -eq $C -or -not ($C -is [hashtable])) { "n/a" } else { "keys=$($C.Keys -join ',')" }
            Write-PoeLog "dev paint error: $($_.Exception.Message) | C=$ci $mi"
        } catch { }
        $g.DrawString("Ошибка отрисовки: $($_.Exception.Message)", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.red)), 28, 30)
    }
})

$devPanel.Add_MouseClick({
    param($s, $e)
    foreach ($h in $script:DevHit) {
        if ($e.X -ge $h.x -and $e.X -le ($h.x + $h.w) -and $e.Y -ge $h.y -and $e.Y -le ($h.y + $h.h)) {
            $row = [pscustomobject]@{
                cat = $h.cat
                stats = @(@{ text = $h.stat; min = $h.min })
            }
            try {
                $url = New-TradeUrl -Row $row -League $tradeLeague -StatsPath $tradeStatsPath
                if ($url) { Start-Process $url }
            } catch { }
            return
        }
    }
})

$refPanel = New-Object System.Windows.Forms.Panel
$refPanel.Location = New-Object System.Drawing.Point(0, 100)
$refPanel.Size = New-Object System.Drawing.Size(1060, 600)
$refPanel.BackColor = $C.bg

$btnRef = New-Object System.Windows.Forms.Button
$btnRef.Text = "загрузить эталон"
$btnRef.Size = New-Object System.Drawing.Size(180, 28)
$btnRef.Location = New-Object System.Drawing.Point(852, 12)
$btnRef.FlatStyle = "Flat"
$btnRef.BackColor = [System.Drawing.Color]::FromArgb(24, 21, 15)
$btnRef.ForeColor = $C.gold
$btnRef.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(90, 74, 44)
$btnRef.Add_Click({ Show-ImportDialog -Mode "ref" })
$refPanel.Controls.Add($btnRef)

$refPanel.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.SmoothingMode = "AntiAlias"
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit

    $g.DrawString("СРАВНЕНИЕ С ЭТАЛОНОМ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 16)

    if (-not $script:refBuild) {
        $g.DrawString("Вставь PoB-код эталонного билда", $fonts.mid, (New-Object System.Drawing.SolidBrush($C.goldDim)), 24, 56)
        $g.DrawString("Кнопка справа. Обычно это билд стримера или гайд, на который ты ориентируешься.", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 92)
        $g.DrawString("Покажу, чем он отличается: гемы, поддержки, предметы, дерево и конфиг PoB.", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 114)
        return
    }
    if (-not $script:State.buildPob) {
        $g.DrawString("Считаю мой билд…", $fonts.mid, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 56)
        return
    }
    if (-not $script:State.refPob) {
        $g.DrawString("Считаю эталон…", $fonts.mid, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 56)
        return
    }

    $mx = 640; $rx = 1000
    $g.DrawString("ПАРАМЕТР", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 60)
    $s1 = $g.MeasureString("У МЕНЯ", $fonts.caps)
    $g.DrawString("У МЕНЯ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $mx - $s1.Width, 60)
    $s2 = $g.MeasureString("У ЭТАЛОНА", $fonts.caps)
    $g.DrawString("У ЭТАЛОНА", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $rx - $s2.Width, 60)
    $g.DrawLine((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(45, 38, 26))), 24, 78, 1010, 78)

    $y = 88
    $rows = Compare-Builds -Mine $script:build -Ref $script:refBuild -MinePob $script:State.buildPob -RefPob $script:State.refPob
    foreach ($row in $rows) {
        if ($y -gt 540) { break }
        $col = switch ($row.better) { "a" { $C.green } "b" { $C.red } default { $C.text } }
        $g.DrawString($row.t, $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), 24, $y)

        $va = "$($row.a)"
        if ($va.Length -gt 34) { $va = $va.Substring(0, 33) + "…" }
        $sa = $g.MeasureString($va, $fonts.uiB)
        $g.DrawString($va, $fonts.uiB, (New-Object System.Drawing.SolidBrush($col)), $mx - $sa.Width, $y - 1)

        $vb = "$($row.b)"
        if ($vb.Length -gt 34) { $vb = $vb.Substring(0, 33) + "…" }
        $sb = $g.MeasureString($vb, $fonts.ui)
        $g.DrawString($vb, $fonts.ui, (New-Object System.Drawing.SolidBrush($C.goldDim)), $rx - $sb.Width, $y)

        $y += 32
    }
})

$analysisPanel = New-Object System.Windows.Forms.Panel
$analysisPanel.Location = New-Object System.Drawing.Point(0, 100)
$analysisPanel.Size = New-Object System.Drawing.Size(1060, 600)
$analysisPanel.BackColor = $C.bg

function Draw-CombatRows {
    param($g, $rows, [single]$x, [single]$y, [single]$w)
    foreach ($row in $rows) {
        $col = switch ($row.sev) { "high" { $C.red } "mid" { $C.amber } "ok" { $C.green } default { $C.muted } }
        Draw-RoundBox -g $g `
            -brush (New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(17, 15, 11))) `
            -pen (New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(38, 32, 21), 1)) `
            -x $x -y $y -w $w -h 66 -r 6
        $g.FillRectangle((New-Object System.Drawing.SolidBrush($col)), $x, $y + 10, 3, 46)

        $g.DrawString($row.t, $fonts.uiB, (New-Object System.Drawing.SolidBrush($C.text)), $x + 14, $y + 8)
        $vsz = $g.MeasureString($row.v, $fonts.uiB)
        $g.DrawString($row.v, $fonts.uiB, (New-Object System.Drawing.SolidBrush($col)), $x + $w - 14 - $vsz.Width, $y + 8)
        Draw-Wrapped -g $g -text $row.d -font $fonts.uiS -brush (New-Object System.Drawing.SolidBrush($C.muted)) `
            -x ($x + 14) -y ($y + 28) -maxW ($w - 28) -lh 14 | Out-Null
        $y += 74
    }
}

$analysisPanel.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.SmoothingMode = "AntiAlias"
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit

    $g.DrawString("ПОЧЕМУ УМИРАЮ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 16)
    $g.DrawString("ПОЧЕМУ НЕТ УРОНА", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), 548, 16)

    if (-not $script:build) {
        $g.DrawString("Билд не загружен", $fonts.mid, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 50)
        return
    }
    if (-not $script:State.buildPob) {
        if ($script:State.pobError) {
            $g.DrawString("PoB недоступен", $fonts.mid, (New-Object System.Drawing.SolidBrush($C.red)), 24, 50)
            $g.DrawString($script:State.pobError, $fonts.ui, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 84)
            $g.DrawString("F5 — попробовать снова. Пока можно пользоваться вкладками ПРЕДМЕТ и ПЛАН.", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), 24, 108)
        } else {
            $g.DrawString("Считаю PoB…", $fonts.mid, (New-Object System.Drawing.SolidBrush($C.goldDim)), 24, 50)
            $g.DrawString("Первое открытие вкладки поднимает движок: пара секунд.", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 84)
        }
        return
    }

    $after = $null
    $afterName = $null
    if ($script:State.pob -and $script:State.pob.ok -and $script:State.item) {
        $after = $script:State.pob.best.new
        $afterName = $script:State.item.name
    }
    if ($afterName) {
        $g.DrawString("до → после: $afterName", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), 700, 16)
    } else {
        $g.DrawString("скопируй предмет — покажу до/после", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), 700, 16)
    }

    $an = Get-CombatAnalysis -Build $script:build -Pob $script:State.buildPob -After $after
    try {
        Draw-CombatRows -g $g -rows $an.survival -x 24 -y 42 -w 500
        Draw-CombatRows -g $g -rows $an.damage -x 548 -y 42 -w 488
    } catch {
        $g.DrawString("Ошибка отрисовки: $($_.Exception.Message)", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.red)), 24, 560)
    }

    $g.DrawString("Считает движок PoB. Игровые механики и твой стиль он не видит — только цифры билда.",
        $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), 24, 566)
})

$helpPanel = New-Object System.Windows.Forms.Panel
$helpPanel.Location = New-Object System.Drawing.Point(0, 100)
$helpPanel.Size = New-Object System.Drawing.Size(1060, 600)
$helpPanel.BackColor = $C.bg

$helpPanel.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.SmoothingMode = "AntiAlias"
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
    $x = 28; $y = 16

    $g.DrawString("КАК ПОЛЬЗОВАТЬСЯ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $x, $y)
    $y += 18
    $g.DrawString("семь шагов и всё", $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), $x, $y)
    $y += 26

    $steps = @(
        @{ t = "Скопируй предмет"; d = "Наведи в игре и нажми Ctrl+C — окно само прочитает текст и посчитает." },
        @{ t = "Посмотри вердикт"; d = "НУЖЕН: +3% урона, +5% живучести или закрывает кап. НЕ НУЖЕН: отнимает. СОМНИТЕЛЬНО: по мелочи." },
        @{ t = "Сравни кандидатов"; d = "«Закрепить A» (или S), потом скопируй второй предмет того же слота — появится строка «лучше A / лучше B»." },
        @{ t = "Купил — примени"; d = "«Надеть в план»: план пересчитается, и PoB дальше считает от новой экипировки. R — сброс." },
        @{ t = "Иди по плану закупки"; d = "Там написано, что искать и в каком порядке, и кнопка «трейд ↗» с готовым поиском." },
        @{ t = "Загляни в РАЗБОР"; d = "Почему умираешь и почему нет урона — цифрами PoB, с пометкой «до → после» для скопированного предмета." },
        @{ t = "Сравни с эталоном"; d = "Вкладка ЭТАЛОН: вставь PoB-код стримера и увидишь разницу в гемах, поддержках, шмоте, дереве и конфиге." }
    )

    $i = 0
    foreach ($st in $steps) {
        $i++
        $g.FillEllipse((New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(38, 31, 21))), $x, $y + 2, 26, 26)
        $g.DrawEllipse((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(120, 100, 60), 1)), $x, $y + 2, 26, 26)
        $g.DrawString("$i", $fonts.uiB, (New-Object System.Drawing.SolidBrush($C.gold)), $x + 8, $y + 7)

        $g.DrawString($st.t, $fonts.midS, (New-Object System.Drawing.SolidBrush($C.text)), $x + 40, $y)
        Draw-Wrapped -g $g -text $st.d -font $fonts.ui -brush (New-Object System.Drawing.SolidBrush($C.muted)) -x ($x + 40) -y ($y + 22) -maxW 560 -lh 15 | Out-Null
        $y += 62
    }

    # правая колонка
    $rx = 660; $ry = 44
    Draw-RoundBox -g $g -brush (New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(18, 16, 12))) -pen (New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(45, 38, 26), 1)) -x $rx -y $ry -w 372 -h 214
    $g.DrawString("ЧТО ЗНАЧАТ ЦИФРЫ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $rx + 16, $ry + 14)
    $rows = @(
        @{ k = "Урон";   v = "DPS из PoB: удар + урон по времени" },
        @{ k = "EHP";    v = "сколько урона выдержишь до смерти" },
        @{ k = "Кап 75%";v = "резисты выше капа не работают" },
        @{ k = "излишек";v = "резист сверх капа — впустую" },
        @{ k = "пусто";  v = "слот не занят, любой предмет даст плюс" }
    )
    $yy = $ry + 40
    foreach ($r in $rows) {
        $g.DrawString($r.k, $fonts.uiB, (New-Object System.Drawing.SolidBrush($C.goldDim)), $rx + 16, $yy)
        $g.DrawString($r.v, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $rx + 120, $yy + 2)
        $yy += 32
    }

    $ry2 = 276
    Draw-RoundBox -g $g -brush (New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(18, 16, 12))) -pen (New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(45, 38, 26), 1)) -x $rx -y $ry2 -w 372 -h 140
    $g.DrawString("КЛАВИШИ", $fonts.caps, (New-Object System.Drawing.SolidBrush($C.muted)), $rx + 16, $ry2 + 14)
    $keys = @(
        @{ k = "S"; v = "закрепить / снять A" },
        @{ k = "R"; v = "сбросить применённое" },
        @{ k = "O"; v = "оверлей вкл/выкл" },
        @{ k = "P"; v = "перетащить оверлей" },
        @{ k = "F5"; v = "перечитать билд из PoB" },
        @{ k = "F7"; v = "пересобрать базы из PoB" },
        @{ k = "F8"; v = "открыть лог движка" }
    )
    $yy = $ry2 + 40
    foreach ($r in $keys) {
        $g.DrawString($r.k, $fonts.uiB, (New-Object System.Drawing.SolidBrush($C.gold)), $rx + 16, $yy)
        $g.DrawString($r.v, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $rx + 66, $yy + 2)
        $yy += 24
    }

    $g.DrawString("Если билд не обновился — нажми F5. Цифры считает настоящий движок Path of Building.",
        $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.muted)), $x, 556)
})

$form.Controls.Add($header)
$form.Controls.Add($tabBar)
$form.Controls.Add($card)
$form.Controls.Add($eval)
$form.Controls.Add($buildLeft)
$form.Controls.Add($buildRight)
$form.Controls.Add($planPanel)
$form.Controls.Add($helpPanel)
$form.Controls.Add($analysisPanel)
$form.Controls.Add($refPanel)
$form.Controls.Add($devPanel)

$card.Visible = $false; $eval.Visible = $false; $planPanel.Visible = $false; $helpPanel.Visible = $false; $analysisPanel.Visible = $false; $refPanel.Visible = $false
if ($StartTab -eq "item") {
    $card.Visible = $true
    $eval.Visible = $true
    $buildLeft.Visible = $false
    $buildRight.Visible = $false
} elseif ($StartTab -eq "plan") {
    $buildLeft.Visible = $false
    $buildRight.Visible = $false
    $planPanel.Visible = $true
} elseif ($StartTab -eq "help") {
    $buildLeft.Visible = $false
    $buildRight.Visible = $false
    $helpPanel.Visible = $true
} elseif ($StartTab -eq "analysis") {
    $buildLeft.Visible = $false
    $buildRight.Visible = $false
    $analysisPanel.Visible = $true
    } elseif ($StartTab -eq "ref") {
        $buildLeft.Visible = $false
        $buildRight.Visible = $false
        $refPanel.Visible = $true
    } elseif ($StartTab -eq "dev") {
        $buildLeft.Visible = $false
        $buildRight.Visible = $false
        $devPanel.Visible = $true
    }

$form.Add_KeyDown({
    param($s, $e)
    if ($e.KeyCode -eq "Escape") { $form.Close() }
    if ($e.KeyCode -eq "O") {
        $script:OverlayEnabled = -not $script:OverlayEnabled
        if (-not $script:OverlayEnabled) { $overlay.Hide() }
        $sub.Text = if ($script:OverlayEnabled) { "Оверлей включён" } else { "Оверлей выключен" }
    }
    if ($e.KeyCode -eq "P") {
        $script:OverlayLocked = -not $script:OverlayLocked
        try {
            $ex = [OverlayWin]::GetWindowLong($overlay.Handle, -20)
            if ($script:OverlayLocked) { $ex = $ex -bor 0x20 } else { $ex = $ex -band (-bnot 0x20) }
            [OverlayWin]::SetWindowLong($overlay.Handle, -20, $ex) | Out-Null
        } catch { }
        $sub.Text = if ($script:OverlayLocked) { "Оверлей закреплён" } else { "Оверлей: перетащи мышью, P — закрепить" }
    }
    if ($e.KeyCode -eq "S") {
        Toggle-Pin
    }
    if ($e.KeyCode -eq "R") {
        Reset-Applied
    }
    if ($e.KeyCode -eq "F5") {
        Reload-Build
        $script:State.buildPob = $null
        $script:DevRows = $null
$script:DevTree = $null
$script:DevTreeBusy = $false
        $buildLeft.Invalidate(); $buildRight.Invalidate(); $planPanel.Invalidate(); $analysisPanel.Invalidate()
        $sub.Text = if ($script:build) { "Билд: $($script:build.class) · $($script:build.ascendancy) · $($script:build.level) ур." } else { "Билд не загружен" }
    }
    if ($e.KeyCode -eq "F7") {
        $sub.Text = "Пересобираю базы и камни из PoB…"
        $form.Refresh()
        try {
            $gen = Join-Path $root "tools\gen-bases.ps1"
            $out = & powershell -NoProfile -ExecutionPolicy Bypass -File $gen 2>&1
            $genGems = Join-Path $root "tools\gen-gems.py"
            if ($pythonPath -and (Test-Path $pythonPath) -and (Test-Path $genGems)) {
                & $pythonPath -u $genGems 2>&1 | Out-Null
            }
            $script:BaseDb = $null
            $script:GemMap = $null
            Reload-Build
            $script:State.buildPob = $null
            $buildLeft.Invalidate(); $buildRight.Invalidate(); $planPanel.Invalidate(); $analysisPanel.Invalidate()
            $sub.Text = "Базы и камни обновлены из PoB"
        } catch {
            $sub.Text = "Не удалось пересобрать базы: $($_.Exception.Message)"
        }
    }
    if ($e.KeyCode -eq "F8") {
        $logPath = Join-Path $root "data\poe.log"
        if (-not (Test-Path $logPath)) { "PoE2Pawn · лог пуст`r`n`r`nПроблем с движком пока не было." | Set-Content $logPath -Encoding UTF8 }
        Start-Process notepad.exe $logPath
        $sub.Text = "Открыт лог: data\poe.log"
    }
})

$form.Add_FormClosing({
    try {
        $cfgPath4 = Join-Path $root "config.json"
        $cfgo = if (Test-Path $cfgPath4) { Get-Content $cfgPath4 -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
        $cfgo | Add-Member -NotePropertyName windowX -NotePropertyValue $form.Left -Force
        $cfgo | Add-Member -NotePropertyName windowY -NotePropertyValue $form.Top -Force
        $cfgo | ConvertTo-Json -Depth 5 | Set-Content $cfgPath4 -Encoding UTF8
    } catch { }
})

$form.Add_FormClosed({ try { $overlay.Close() } catch { }; Stop-PobWorker })

function Toggle-Pin {
    if (-not ($script:State.item -and $script:State.pob -and $script:State.pob.ok)) { return }
    if ($script:State.pinned) {
        $script:State.pinned = $null
        $script:State.compare = $null
        $sub.Text = "Закрепление снято"
    } else {
        $script:State.pinned = [pscustomobject]@{ item = $script:State.item; pob = $script:State.pob }
        $sub.Text = "Закреплён: $($script:State.item.name) · скопируй второй предмет"
    }
    $card.Invalidate(); $eval.Invalidate()
    try { $analysisPanel.Invalidate() } catch { }
}

function Update-BuildStatsOnly {
    param($Base)
    $b = $script:build
    if (-not $b -or -not $Base) { return }
    $map = @{
        "Life" = "life"; "EnergyShield" = "es"; "Armour" = "armour"; "Evasion" = "evasion"
        "FireResist" = "fire"; "ColdResist" = "cold"; "LightningResist" = "light"; "ChaosResist" = "chaos"
        "Mana" = "mana"; "TotalEHP" = "ehp"
    }
    foreach ($k in $map.Keys) {
        $v = $Base.($map[$k])
        if ($null -ne $v) { $b.stats[$k] = [double]$v }
    }
}

function Update-BuildFromPob {
    param($Base, $Item, $Slot)
    $b = $script:build
    if (-not $b -or -not $Base) { return }
    Update-BuildStatsOnly -Base $Base
    if ($Slot -and $Item) { $b.slots[$Slot] = $Item }
    $script:advice = Get-BuildAdvice -Build $b
    $script:plan = Get-PurchasePlan -Advice $script:advice -Build $b
}

function Reset-Prices {
    if ($script:PriceJob) {
        try { Remove-Job $script:PriceJob -Force } catch { }
        $script:PriceJob = $null
    }
    $script:PriceCache = @{}
}

function Update-DevPlan {
    if ($script:DevRows) { return }
    if (-not $script:build) { return }
    if (-not ($script:PobWorker -and -not $script:PobWorker.HasExited)) { return }
    Ensure-BuildBase
    if (-not $script:State.buildPob) { return }
    $script:State.status = "Считаю варианты развития…"
    try { $devPanel.Invalidate(); $form.Refresh() } catch { }
    $cb = {
        param($bp, $item, $slots)
        Invoke-PobWorker -BuildPath $bp -ItemText $item -PobSlots $slots -TimeoutMs 30000
    }
    try {
        $rows = Invoke-DevMeasure -Build $script:build -BasePob $script:State.buildPob `
            -BuildFile $script:buildFile -WorkerCall $cb -GemsPath (Join-Path $root "data\gems.json")
        # поддержки не должны вытеснять гемы и моды целиком
        $sup = @($rows | Where-Object { $_.kind -eq "support" } | Select-Object -First 2)
        $oth = @($rows | Where-Object { $_.kind -ne "support" } | Select-Object -First 4)
        $script:DevRows = @(@($sup + $oth) | Sort-Object -Property dps -Descending)
        $script:State.status = "Вариантов: $($script:DevRows.Count)"
    } catch {
        $script:DevRows = @()
        $script:State.status = "Не удалось посчитать варианты"
    }
    try { $devPanel.Invalidate() } catch { }
}

function Save-Prices {
    try {
        $script:PriceSavedAt = Get-Date
        $obj = [pscustomobject]@{ savedAt = (Get-Date).ToString("o"); prices = $script:PriceCache }
        $obj | ConvertTo-Json -Depth 5 | Set-Content $priceCachePath -Encoding UTF8
    } catch { }
}

function Start-Prices {
    if ($script:PriceJob) { return }
    if (-not $script:plan -or $script:plan.Count -eq 0) { return }
    $payload = @()
    foreach ($r in $script:plan) {
        if (-not $r.cat -or -not $r.stats) { continue }
        # цены собираем по всем продавцам, включая офлайн: предложений в 40 раз больше
        $q = New-TradeQueryJson -Row $r -StatsPath $tradeStatsPath -Status "any"
        if (-not $q) { continue }
        $key = "$($r.slot)|$($r.target)"
        if ($script:PriceCache.ContainsKey($key)) { continue }
        $payload += @{ key = $key; query = $q }
    }
    if ($payload.Count -eq 0) { return }
    try {
        $script:PriceJob = Start-PriceJob -Payload $payload -League $tradeLeague
        $planPanel.Invalidate()
    } catch { }
}

function Start-DevPrices {
    if ($script:PriceJob) { return }
    if (-not $script:DevRows) { return }
    $payload = @()
    foreach ($r in $script:DevRows) {
        if (-not $r.stat -or -not $r.cat) { continue }
        $row = [pscustomobject]@{ cat = $r.cat; stats = @(@{ text = $r.stat; min = $r.min }) }
        $q = New-TradeQueryJson -Row $row -StatsPath $tradeStatsPath -Status "any"
        if (-not $q) { continue }
        $key = "dev|$($r.label)"
        if ($script:PriceCache.ContainsKey($key)) { continue }
        $payload += @{ key = $key; query = $q }
    }
    if ($payload.Count -eq 0) { return }
    try {
        $script:PriceJob = Start-PriceJob -Payload $payload -League $tradeLeague
        $devPanel.Invalidate()
    } catch { }
}

function Save-Applied {
    try {
        $obj = [pscustomobject]@{ buildPath = $script:buildFile; items = @($script:State.applied) }
        $obj | ConvertTo-Json -Depth 6 | Set-Content $appliedPath -Encoding UTF8
    } catch { }
}

function Restore-Applied {
    if (-not $script:State.applied -or $script:State.applied.Count -eq 0) { return }
    if (Sync-Applied) {
        $script:State.status = "Восстановлены покупки: $($script:State.applied.Count)"
        $planPanel.Invalidate(); $buildLeft.Invalidate(); $buildRight.Invalidate(); $analysisPanel.Invalidate()
    }
}

function Sync-Applied {
    if (-not ($script:PobWorker -and -not $script:PobWorker.HasExited)) { return $false }
    $applied = @($script:State.applied)
    if ($applied.Count -eq 0) { return $false }
    try {
        $res = Invoke-PobWorker -BuildPath $script:buildFile -ItemText "" -PobSlots @() -Applied $applied -TimeoutMs 15000
        if (-not $res -or -not $res.ok -or -not $res.base) { return $false }
        Reload-Build
        Update-BuildStatsOnly -Base $res.base
        foreach ($a in $applied) {
            $parsed = ConvertFrom-ItemText -Text $a.item -BaseDb (Get-BaseDb -Path $basesPath)
            if ($parsed) { $script:build.slots[$a.slot] = $parsed }
        }
        $script:State.buildPob = $res.base
        $script:advice = Get-BuildAdvice -Build $script:build
        $script:plan = Get-PurchasePlan -Advice $script:advice -Build $script:build
        return $true
    } catch {
        return $false
    }
}

function Remove-Applied {
    param([int]$Index)
    $list = @($script:State.applied)
    if ($Index -lt 0 -or $Index -ge $list.Count) { return }
    $new = @()
    for ($i = 0; $i -lt $list.Count; $i++) { if ($i -ne $Index) { $new += $list[$i] } }
    $script:State.applied = $new
    Save-Applied
    if ($new.Count -eq 0) {
        Reload-Build
        $script:State.buildPob = $null
        $script:State.status = "Снято с плана · покупок нет"
    } else {
        if (Sync-Applied) { $script:State.status = "Снято с плана · осталось покупок: $($new.Count)" }
        else { $script:State.status = "Не удалось пересчитать покупки" }
    }
    Reset-Prices
    $planPanel.Invalidate(); $buildLeft.Invalidate(); $buildRight.Invalidate(); $analysisPanel.Invalidate()
}

function Ensure-BuildBase {
    if ($script:State.buildPob) { return }
    if (-not $script:buildFile) { $script:State.pobError = "Билд не загружен"; return }
    if (-not ($script:PobWorker -and -not $script:PobWorker.HasExited)) {
        Start-PobWorker -PythonPath $pythonPath -WorkerScript $workerScript | Out-Null
        if (-not ($script:PobWorker -and -not $script:PobWorker.HasExited)) {
            $script:State.pobError = "Движок PoB не запустился"
            return
        }
    }
    try {
        $raw = Invoke-PobWorker -BuildPath $script:buildFile -ItemText "" -PobSlots @() -Applied $script:State.applied -TimeoutMs 8000
        if ($raw -and $raw.ok -and $raw.base) {
            $script:State.buildPob = $raw.base
            $script:State.pobError = $null
        } else {
            $script:State.pobError = "PoB не ответил за 8 секунд"
        }
    } catch {
        $script:State.pobError = $_.Exception.Message
    }
}

function Ensure-RefBase {
    if (-not $script:refFile) { return }
    if ($script:State.refPob) { return }
    if (-not ($script:PobWorker -and -not $script:PobWorker.HasExited)) { return }
    try {
        $raw = Invoke-PobWorker -BuildPath $script:refFile -ItemText "" -PobSlots @() -TimeoutMs 15000
        if ($raw -and $raw.ok -and $raw.base) { $script:State.refPob = $raw.base }
    } catch { }
}

function Apply-ItemToPlan {
    $pob = $script:State.pob
    $it = $script:State.item
    if (-not ($pob -and $pob.ok -and $it)) { return }
    $slot = $pob.best.slot
    $entry = [pscustomobject]@{ slot = $slot; item = $it.pobText; name = $it.name }
    $script:State.applied = @($script:State.applied) + $entry
    Save-Applied
    if (-not (Sync-Applied)) {
        # откатываем, если не посчиталось
        $script:State.applied = @($script:State.applied | Select-Object -First ($script:State.applied.Count - 1))
        Save-Applied
        $script:State.status = "Не удалось применить предмет"
        $eval.Invalidate()
        return
    }
    $script:State.status = "Надет в план: $($it.name) · слотов: $($script:State.applied.Count)"
    Reset-Prices
    $buildLeft.Invalidate(); $buildRight.Invalidate(); $planPanel.Invalidate(); $eval.Invalidate()
}

function Reset-Applied {
    if (-not $script:State.applied -or $script:State.applied.Count -eq 0) { return }
    $script:State.applied = @()
    Reload-Build
    $script:State.buildPob = $null
    Save-Applied
    $script:State.status = "План сброшен к билду из PoB"
    Reset-Prices
    $buildLeft.Invalidate(); $buildRight.Invalidate(); $planPanel.Invalidate(); $eval.Invalidate()
}

function Get-BuildTitle {
    if (-not $script:build) { return "билд" }
    return "$($script:build.class) · $($script:build.ascendancy) · $($script:build.level) ур."
}

function Switch-Build {
    param([string]$Path, [string]$Source = "file")
    if (-not $Path -or -not (Test-Path $Path)) {
        $sub.Text = "Файл билда не найден"
        return
    }
    $script:buildFile = $Path
    $script:State.applied = @()
    $script:State.pinned = $null
    $script:State.compare = $null
    Reload-Build
    $script:State.buildPob = $null
    Save-Applied
    if ($script:build) {
        $sub.Text = "Билд: $($script:build.class) · $($script:build.ascendancy) · $($script:build.level) ур."
        try { Add-BuildEntry -HistoryPath $historyPath -Title (Get-BuildTitle) -FilePath $Path -Source $Source } catch { }
    } else {
        $sub.Text = "Билд не загружен"
    }
    $buildLeft.Invalidate(); $buildRight.Invalidate(); $planPanel.Invalidate(); $card.Invalidate(); $eval.Invalidate()
}

function Show-HistoryMenu {
    $menu = New-Object System.Windows.Forms.ContextMenuStrip
    $menu.BackColor = [System.Drawing.Color]::FromArgb(16, 14, 11)
    $menu.ForeColor = $C.text
    $menu.ShowImageMargin = $false

    $items = @(Read-BuildHistory -Path $historyPath)
    $alive = @($items | Where-Object { $_.path -and (Test-Path $_.path) })
    if ($alive.Count -ne $items.Count) {
        try { Save-BuildHistory -Path $historyPath -Items $alive } catch { }
        $items = $alive
    }
    if ($items.Count -eq 0) {
        $mi = $menu.Items.Add("пока пусто")
        $mi.Enabled = $false
    } else {
        foreach ($it in $items) {
            $mi = $menu.Items.Add($it.title)
            $mi.Tag = $it.path
            if ($it.path -eq $script:buildFile) { $mi.ForeColor = $C.gold } else { $mi.ForeColor = $C.text }
            $mi.Add_Click({ param($s, $e) Switch-Build -Path $s.Tag -Source "history" })
        }
        [void]$menu.Items.Add("-")
        $mi = $menu.Items.Add("очистить историю")
        $mi.ForeColor = $C.muted
        $mi.Add_Click({ Clear-BuildHistory -HistoryPath $historyPath })
    }
    $menu.Show($btnHistory, 0, $btnHistory.Height)
}

function Show-ImportDialog {
    param([string]$Mode = "build")
    $dlg = New-Object System.Windows.Forms.Form
    $dlg.Text = if ($Mode -eq "ref") { "Загрузить эталонный билд" } else { "Загрузить билд" }
    $dlg.Size = New-Object System.Drawing.Size(780, 470)
    $dlg.StartPosition = "CenterParent"
    $dlg.FormBorderStyle = "FixedDialog"
    $dlg.MaximizeBox = $false
    $dlg.MinimizeBox = $false
    $dlg.BackColor = [System.Drawing.Color]::FromArgb(12, 11, 8)
    $dlg.ForeColor = $C.text
    $dlg.Font = $fonts.ui

    $hint = New-Object System.Windows.Forms.Label
    $hint.Text = if ($Mode -eq "ref") { "PoB-код эталона (eJ...) или путь к .xml" } else { "Вставь PoB-код (начинается на eJ...) или путь к файлу .xml" }
    $hint.AutoSize = $true
    $hint.Location = New-Object System.Drawing.Point(16, 14)
    $hint.ForeColor = $C.goldDim
    $dlg.Controls.Add($hint)

    $box = New-Object System.Windows.Forms.TextBox
    $box.Multiline = $true
    $box.ScrollBars = "Vertical"
    $box.WordWrap = $true
    $box.Location = New-Object System.Drawing.Point(16, 40)
    $box.Size = New-Object System.Drawing.Size(732, 296)
    $box.BackColor = [System.Drawing.Color]::FromArgb(8, 7, 5)
    $box.ForeColor = $C.text
    $box.BorderStyle = "FixedSingle"
    $box.Font = New-Object System.Drawing.Font("Consolas", 8.5)
    $dlg.Controls.Add($box)

    $msg = New-Object System.Windows.Forms.Label
    $msg.AutoSize = $false
    $msg.Size = New-Object System.Drawing.Size(440, 26)
    $msg.Location = New-Object System.Drawing.Point(16, 346)
    $msg.BackColor = [System.Drawing.Color]::FromArgb(12, 11, 8)
    $msg.ForeColor = $C.red
    $dlg.Controls.Add($msg)

    $btnOk = New-Object System.Windows.Forms.Button
    $btnOk.Text = "Загрузить"
    $btnOk.Size = New-Object System.Drawing.Size(120, 32)
    $btnOk.Location = New-Object System.Drawing.Point(500, 380)
    $btnOk.BackColor = [System.Drawing.Color]::FromArgb(30, 40, 24)
    $btnOk.ForeColor = $C.green
    $btnOk.FlatStyle = "Flat"
    $btnOk.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(90, 74, 44)
    $dlg.Controls.Add($btnOk)

    $btnCancel = New-Object System.Windows.Forms.Button
    $btnCancel.Text = "Отмена"
    $btnCancel.Size = New-Object System.Drawing.Size(110, 32)
    $btnCancel.Location = New-Object System.Drawing.Point(632, 380)
    $btnCancel.BackColor = [System.Drawing.Color]::FromArgb(24, 21, 15)
    $btnCancel.ForeColor = $C.goldDim
    $btnCancel.FlatStyle = "Flat"
    $btnCancel.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(70, 58, 40)
    $btnCancel.Add_Click({ $dlg.Close() })
    $dlg.Controls.Add($btnCancel)

    $load = {
        $res = Get-BuildFromText -Text $box.Text
        if (-not $res -or -not $res.ok) {
            $msg.Text = if ($res) { $res.error } else { "Пустая строка" }
            return
        }
        $dir = Join-Path $root "data\builds"
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        $bytes = (New-Object System.Text.UTF8Encoding($false)).GetBytes($res.xml)
        $sha = [System.Security.Cryptography.SHA1]::Create()
        $hash = ([BitConverter]::ToString($sha.ComputeHash($bytes)) -replace '-', '').Substring(0, 12).ToLower()
        $prefix = if ($Mode -eq "ref") { "ref-" } else { "" }
        $path = Join-Path $dir "$prefix$hash.xml"
        [System.IO.File]::WriteAllText($path, $res.xml, (New-Object System.Text.UTF8Encoding($false)))

        if ($Mode -eq "ref") {
            $script:refFile = $path
            try { $script:refBuild = Load-Build -XmlPath $path -BasesPath $basesPath } catch { $script:refBuild = $null }
            $script:State.refPob = $null
            Ensure-RefBase
            $refPanel.Invalidate()
            $dlg.Close()
            return
        }

        try {
            $cfgPath2 = Join-Path $root "config.json"
            $cfgo = if (Test-Path $cfgPath2) { Get-Content $cfgPath2 -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
            $cfgo | Add-Member -NotePropertyName buildPath -NotePropertyValue $path -Force
            $cfgo | ConvertTo-Json -Depth 5 | Set-Content $cfgPath2 -Encoding UTF8
        } catch { }
        Switch-Build -Path $path -Source $res.source
        $dlg.Close()
    }
    $btnOk.Add_Click($load)

    $btnPaste = New-Object System.Windows.Forms.Button
    $btnPaste.Text = "Вставить из буфера"
    $btnPaste.Size = New-Object System.Drawing.Size(150, 32)
    $btnPaste.Location = New-Object System.Drawing.Point(336, 380)
    $btnPaste.BackColor = [System.Drawing.Color]::FromArgb(24, 21, 15)
    $btnPaste.ForeColor = $C.gold
    $btnPaste.FlatStyle = "Flat"
    $btnPaste.FlatAppearance.BorderColor = [System.Drawing.Color]::FromArgb(70, 58, 40)
    $btnPaste.Add_Click({
        $txt = Get-Clipboard -Raw -ErrorAction SilentlyContinue
        if ($txt) { $box.Text = $txt.Trim(); $msg.Text = "" } else { $msg.Text = "Буфер пустой" }
    })
    $dlg.Controls.Add($btnPaste)

    $dlg.AcceptButton = $btnOk
    $dlg.CancelButton = $btnCancel
    $dlg.Add_Shown({
        try {
            $one = 1
            [W32]::DwmSetWindowAttribute($dlg.Handle, 20, [ref]$one, 4) | Out-Null
        } catch { }
        $box.Focus()
    })
    [void]$dlg.ShowDialog()
}

function Update-FromText {
    param([string]$text)

    # кэш по тексту предмета: при переборе сташа повторные вещи не считаем заново
    $sig = "$($script:buildFile)|$($script:State.applied.Count)|$($script:State.buildPob -ne $null)"
    if ($script:CacheSig -ne $sig) {
        $script:ItemCache = @{}
        $script:CacheSig = $sig
    }
    $key = [System.BitConverter]::ToString(
        [System.Security.Cryptography.SHA1]::Create().ComputeHash([System.Text.Encoding]::UTF8.GetBytes($text)))
    if ($script:ItemCache.ContainsKey($key)) {
        $cached = $script:ItemCache[$key]
        $script:State.item = $cached.item
        $script:State.result = $cached.result
        $script:State.pob = $cached.pob
        $script:State.compare = $null
        $script:State.status = "из кэша · " + (Get-Date).ToString("HH:mm:ss")
        $card.Invalidate(); $eval.Invalidate()
        try { $analysisPanel.Invalidate() } catch { }
        if ($script:State.result) { Show-OverlayResult -item $script:State.item -result $script:State.result }
        return
    }

    try {
        $item = ConvertFrom-ItemText -Text $text -BaseDb (Get-BaseDb -Path $basesPath)
        if (-not $item) { return }
        $script:State.item = $item
        $script:State.result = if ($script:build) { Compare-Item -Build $script:build -Candidate $item } else { $null }
        $script:State.status = "Предмет прочитан в " + (Get-Date).ToString("HH:mm:ss")
        $script:State.pob = $null
        $pobSlots = Get-PobSlotNames -Slot $item.slot
        if ($pobSlots -and $script:buildFile) {
            $script:State.status = "Считаю PoB…"
            $resp = $null
            $workerAlive = ($script:PobWorker -and -not $script:PobWorker.HasExited)
            if (-not $workerAlive) {
                # движок упал: поднимаем заново, а текущий предмет считаем разово
                try { Start-PobWorker -PythonPath $pythonPath -WorkerScript $workerScript | Out-Null } catch { }
            }
            if ($workerAlive) {
                $raw = Invoke-PobWorker -BuildPath $script:buildFile -ItemText $item.pobText -PobSlots $pobSlots -Applied $script:State.applied
                if ($raw -and $raw.ok) {
                    $best = Select-PobBest -Data $raw
                    if ($best) { $resp = [pscustomobject]@{ ok = $true; best = $best } }
                }
            }
            if (-not $resp) {
                $resp = Invoke-PobCalc -BuildPath $script:buildFile -ItemText $item.pobText `
                    -PobSlots $pobSlots -PythonPath $pythonPath -ScriptPath $calcScript
            }
            $script:State.pob = $resp
            if ($resp -and -not $resp.ok) {
                $sub.Text = "PoB недоступен — оценка приблизительная (F5 — переподключить)"
            } else {
                $sub.Text = "Билд: $($script:build.class) · $($script:build.ascendancy) · $($script:build.level) ур."
            }
            $ms = if ($resp -and $resp.ok) { $resp.best.ms } else { 0 }
            $script:State.status = "PoB: $ms мс · " + (Get-Date).ToString("HH:mm:ss")
        }
        # вердикт по точным числам PoB
        if ($script:State.pob -and $script:State.pob.ok -and $script:State.result) {
            $b = $script:State.pob.best
            $r = $script:State.result
            $verdict = "maybe"
            if ($b.dpsPct -ge 3 -or $b.ehpPct -ge 5 -or $b.capsClosed -gt 0) { $verdict = "yes" }
            if (($b.dpsPct -le -3 -and $b.ehpPct -le -3) -or
                ($b.dpsPct -le -5 -and $b.ehpPct -lt 2) -or
                ($b.ehpPct -le -5 -and $b.dpsPct -lt 2)) { $verdict = "no" }
            $label = "СОМНИТЕЛЬНО"
            if ($verdict -eq "yes") { $label = "НУЖЕН" }
            elseif ($verdict -eq "no") { $label = "НЕ НУЖЕН" }

            $rs = @()
            if ([math]::Abs($b.dpsPct) -ge 0.5) { $rs += ("урон {0:+0.0;-0.0}%" -f $b.dpsPct) }
            if ([math]::Abs($b.ehpPct) -ge 0.5) { $rs += ("EHP {0:+0.0;-0.0}%" -f $b.ehpPct) }
            if ($b.capsClosed -gt 0) { $rs += "закрывает кап" }
            if (-not $r.current) { $rs += "слот пустой" }
            if ($rs.Count -eq 0) { $rs += "без изменений" }

            $r | Add-Member -NotePropertyName reasons -NotePropertyValue $rs -Force
            $r | Add-Member -NotePropertyName verdict -NotePropertyValue $verdict -Force
            $r | Add-Member -NotePropertyName verdictLabel -NotePropertyValue $label -Force
            $r | Add-Member -NotePropertyName slot -NotePropertyValue $b.slot -Force
        }

        # сравнение с закреплённым предметом
        $script:State.compare = $null
        $pin = $script:State.pinned
        if ($pin -and $pin.pob -and $pin.pob.ok -and $script:State.pob -and $script:State.pob.ok -and $pin.item.slot -eq $item.slot) {
            $a = $pin.pob.best
            $b = $script:State.pob.best
            $sa = [double]$a.dpsPct + [double]$a.ehpPct
            $sb = [double]$b.dpsPct + [double]$b.ehpPct
            $winner = "="
            if ($sb -gt $sa + 0.5) { $winner = "B" } elseif ($sa -gt $sb + 0.5) { $winner = "A" }
            $script:State.compare = [pscustomobject]@{ a = $a; b = $b; winner = $winner; aName = $pin.item.name; bName = $item.name }
        }
        if ($script:State.result) { Show-OverlayResult -item $script:State.item -result $script:State.result }
    } catch {
        $script:State.status = "Ошибка: $($_.Exception.Message)"
    }
    try {
        $script:ItemCache[$key] = [pscustomobject]@{
            item = $script:State.item; result = $script:State.result; pob = $script:State.pob
        }
    } catch { }
    $card.Invalidate(); $eval.Invalidate()
    try { $analysisPanel.Invalidate() } catch { }
}

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 400
$timer.Add_Tick({
    try {
        if ($script:PriceJob) {
            $st = $script:PriceJob.State
            if ($st -eq "Completed") {
                $res = @(Receive-Job $script:PriceJob -ErrorAction SilentlyContinue)
                try { Remove-Job $script:PriceJob -Force } catch { }
                $script:PriceJob = $null
                foreach ($r in $res) {
                    if ($r.key) {
                        $script:PriceCache[$r.key] = [pscustomobject]@{
                            price = $r.price; amount = $r.amount; amount2 = $r.amount2
                            currency = $r.currency; count = $r.count
                        }
                    }
                }
                if ($res.Count -gt 0) { Save-Prices }
                $planPanel.Invalidate()
            } elseif ($st -eq "Failed") {
                try { Remove-Job $script:PriceJob -Force } catch { }
                $script:PriceJob = $null
                $planPanel.Invalidate()
            }
        }
        $txt = Get-Clipboard -Raw -ErrorAction Stop
        if ($txt -and $txt -ne $script:State.lastText) {
            if (Test-RussianItem -Text $txt) {
                $script:State.lastText = $txt
                $script:State.status = "Клиент на русском: переключи язык игры на English, иначе предмет не прочитать"
                $card.Invalidate(); $eval.Invalidate()
                return
            }
            if (Test-IsItemText -Text $txt) {
                $script:State.lastText = $txt
                Update-FromText -text $txt
                if ($script:Tab -eq "item") { $card.Invalidate(); $eval.Invalidate() }
            }
        }
    } catch { }
})
$timer.Start()

# ================= оверлей поверх игры =================
$script:OverlayEnabled = $true
$script:OverlayLocked = $true
$script:OverlayResult = $null
$script:OverlayItem = $null

function Save-OverlayPos {
    try {
        $cfgPath3 = Join-Path $root "config.json"
        $cfgo = if (Test-Path $cfgPath3) { Get-Content $cfgPath3 -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
        $cfgo | Add-Member -NotePropertyName overlayX -NotePropertyValue $overlay.Left -Force
        $cfgo | Add-Member -NotePropertyName overlayY -NotePropertyValue $overlay.Top -Force
        $cfgo | ConvertTo-Json -Depth 5 | Set-Content $cfgPath3 -Encoding UTF8
    } catch { }
}

Add-Type @"
using System;
using System.Runtime.InteropServices;
public class OverlayWin {
  [DllImport("user32.dll", SetLastError=true)] public static extern int GetWindowLong(IntPtr hWnd, int nIndex);
  [DllImport("user32.dll", SetLastError=true)] public static extern int SetWindowLong(IntPtr hWnd, int nIndex, int dwNewLong);
}
"@

$overlay = New-Object System.Windows.Forms.Form
$overlay.FormBorderStyle = "None"
$overlay.ShowInTaskbar = $false
$overlay.TopMost = $true
$overlay.StartPosition = "Manual"
$overlay.Size = New-Object System.Drawing.Size(430, 126)
$overlay.BackColor = [System.Drawing.Color]::FromArgb(12, 11, 8)
$overlay.Opacity = 1.0

$overlay.Add_Shown({
    $ex = [OverlayWin]::GetWindowLong($overlay.Handle, -20)
    $ex = $ex -bor 0x80000 -bor 0x20 -bor 0x80 -bor 0x08000000
    [OverlayWin]::SetWindowLong($overlay.Handle, -20, $ex) | Out-Null
    $savedX = $cfg.PSObject.Properties["overlayX"]
    $savedY = $cfg.PSObject.Properties["overlayY"]
    if ($savedX -and $savedY) {
        $overlay.Location = New-Object System.Drawing.Point([int]$cfg.overlayX, [int]$cfg.overlayY)
    } else {
        $wa = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
        $overlay.Location = New-Object System.Drawing.Point(($wa.Right - $overlay.Width - 40), ($wa.Bottom - $overlay.Height - 60))
    }
})

$overlay.Add_MouseDown({
    param($s, $e)
    if ($script:OverlayLocked) { return }
    if ($e.Button -eq [System.Windows.Forms.MouseButtons]::Left) {
        [W32]::ReleaseCapture() | Out-Null
        [W32]::SendMessage($overlay.Handle, 0xA1, [IntPtr]0x2, [IntPtr]0) | Out-Null
    }
})

$overlay.Add_MouseUp({ param($s, $e) if (-not $script:OverlayLocked) { Save-OverlayPos } })

$overlay.Add_Paint({
    param($s, $e)
    $g = $e.Graphics
    $g.SmoothingMode = "AntiAlias"
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::ClearTypeGridFit
    $r = $script:OverlayResult
    $it = $script:OverlayItem

    $g.FillRectangle((New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(12, 11, 8))), 0, 0, 430, 126)
    $g.DrawRectangle((New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(120, 100, 60), 1)), 0, 0, 429, 125)
    $g.DrawLine((New-Object System.Drawing.Pen($C.gold, 2)), 0, 0, 429, 0)

    if (-not $r) {
        $g.DrawString("Жду Ctrl+C в игре", $fonts.ui, (New-Object System.Drawing.SolidBrush($C.muted)), 18, 52)
        return
    }

    $vcol = switch ($r.verdict) { "yes" { $C.green } "no" { $C.red } default { $C.amber } }
    $g.DrawString($r.verdictLabel, (New-Object System.Drawing.Font("Segoe UI", 20, [System.Drawing.FontStyle]::Bold)), (New-Object System.Drawing.SolidBrush($vcol)), 16, 12)

    $nm = if ($it) { $it.name } else { "" }
    if ($nm.Length -gt 26) { $nm = $nm.Substring(0, 25) + "…" }
    $g.DrawString($nm, $fonts.ui, (New-Object System.Drawing.SolidBrush($C.text)), 16, 52)

    $line = @($r.reasons | Select-Object -First 2) -join "  ·  "
    if ($script:State.compare) {
        $cw = $script:State.compare.winner
        $line = if ($cw -eq "=") { "A и B примерно равны" } else { "A vs B: лучше $cw" }
    }
    if ($line.Length -gt 78) { $line = $line.Substring(0, 77) + "…" }
    $g.DrawString($line, $fonts.uiS, (New-Object System.Drawing.SolidBrush($C.goldDim)), 16, 76)

    $ovPob = $script:State.pob
    if ($ovPob -and $ovPob.ok) {
        $ovb = $ovPob.best
        $dPool = [math]::Round(($ovb.new.life + $ovb.new.es) - ($ovb.base.life + $ovb.base.es), 0)
    } else {
        $dPool = [math]::Round(($r.newLife + $r.newES) - ($script:State.buildLife + $script:State.buildES), 0)
    }
    $ptxt = if ($dPool -ge 0) { "+$dPool пул" } else { "$dPool пул" }
    $sz = $g.MeasureString($ptxt, $fonts.uiB)
    $g.DrawString($ptxt, $fonts.uiB, (New-Object System.Drawing.SolidBrush($vcol)), 410 - $sz.Width, 20)
})

$overlayTimer = New-Object System.Windows.Forms.Timer
$overlayTimer.Interval = 9000
$overlayTimer.Add_Tick({ $overlayTimer.Stop(); $overlay.Hide() })

function Show-OverlayResult {
    param($item, $result)
    if (-not $script:OverlayEnabled -or -not $result) { return }
    $script:OverlayItem = $item
    $script:OverlayResult = $result
    $overlay.Invalidate()
    if (-not $overlay.Visible) { $overlay.Show() }
    $overlayTimer.Stop()
    $overlayTimer.Start()
}

$form.Add_Shown({
    $buildLeft.Invalidate(); $buildRight.Invalidate(); $planPanel.Invalidate()
    if ($script:State.applied -and $script:State.applied.Count -gt 0) {
        $script:State.status = "Восстанавливаю покупки…"
        $script:restoreTimer = New-Object System.Windows.Forms.Timer
        $script:restoreTimer.Interval = 600
        $script:restoreTimer.Add_Tick({
            $script:restoreTimer.Stop()
            Restore-Applied
            $planPanel.Invalidate(); $eval.Invalidate()
        })
        $script:restoreTimer.Start()
    }
    if ($script:Tab -eq "analysis") { Ensure-BuildBase; $analysisPanel.Invalidate() }
    if ($script:Tab -eq "ref") { Ensure-BuildBase; Ensure-RefBase; $refPanel.Invalidate() }
    if ($script:Tab -eq "dev") { Update-DevPlan; $devPanel.Invalidate() }
})
$form.Text = "PoE2Pawn"
[void]$form.ShowDialog()
$timer.Stop()
