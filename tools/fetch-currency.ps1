#Requires -Version 5.1
# Скачивает официальные иконки валют из справочника трейда (web.poecdn.com)
$root = Split-Path $PSScriptRoot -Parent
$dest = Join-Path $root "assets\currency"
$local = Join-Path $env:LOCALAPPDATA "PoE2Pawn\currency"
foreach ($d in @($dest, $local)) { if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null } }

$ua = "PoE2Pawn/1.0 (personal build advisor)"
$static = (Invoke-WebRequest -Uri "https://www.pathofexile.com/api/trade2/data/static" -UserAgent $ua -TimeoutSec 30 -UseBasicParsing).Content | ConvertFrom-Json
$currency = $static.result | Where-Object { $_.id -eq "Currency" }
if (-not $currency) { "НЕТ РАЗДЕЛА Currency"; exit 1 }

$manifest = @{}
$ok = 0; $skip = 0
foreach ($e in $currency.entries) {
    if (-not $e.id -or -not $e.image) { continue }
    if ($e.id -eq "sep") { continue }
    $name = "$($e.id).png"
    $outFile = Join-Path $dest $name
    if (-not (Test-Path $outFile)) {
        try {
            $bytes = (Invoke-WebRequest -Uri ("https://web.poecdn.com" + $e.image) -UserAgent $ua -TimeoutSec 30 -UseBasicParsing).Content
            [System.IO.File]::WriteAllBytes($outFile, $bytes)
            $ok++
            Start-Sleep -Milliseconds 150
        } catch {
            "  не скачалось: $($e.id) — $($_.Exception.Message)"
            $skip++
            continue
        }
    } else { $skip++ }
    $manifest[$e.id] = $name
    $manifest["text:$($e.id)"] = $e.text
}

Copy-Item (Join-Path $dest "*.png") $local -Force -ErrorAction SilentlyContinue
$manifest | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $dest "manifest.json") -Encoding UTF8
Copy-Item (Join-Path $dest "manifest.json") (Join-Path $local "manifest.json") -Force -ErrorAction SilentlyContinue

"скачано: $ok, уже было: $skip, записей в манифесте: $(($manifest.Keys | Measure-Object).Count)"
"каталог: $dest"
