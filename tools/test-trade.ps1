#Requires -Version 5.1
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $root "lib\Core.ps1")
. (Join-Path $root "lib\Advice.ps1")
. (Join-Path $root "lib\Trade.ps1")

$buildPath = Join-Path $root "..\mockups\build.xml"
$b = Load-Build -XmlPath $buildPath -BasesPath (Join-Path $root "data\bases.json")
$a = Get-BuildAdvice -Build $b
$plan = Get-PurchasePlan -Advice $a -Build $b

foreach ($p in $plan) {
    $statText = (@($p.stats) | ForEach-Object { "$($_.text)>=$($_.min)" }) -join '; '
    "{0}. {1,-10} cat={2,-16} {3}" -f $p.n, $p.slot, $p.cat, $statText
}

$row = $plan[1]
$url = New-TradeUrl -Row $row -League "Conquerors of Wraeclast" -StatsPath (Join-Path $root "data\trade-stats.json")
if (-not $url) { "URL NOT BUILT"; exit 1 }
$url | Set-Content (Join-Path $env:TEMP "pawn_trade_url.txt") -Encoding UTF8
"url len: $($url.Length)"
$q = [uri]::UnescapeDataString((($url -split '\?q=')[1]))
$q | Set-Content (Join-Path $env:TEMP "pawn_q.json") -Encoding UTF8
"q: " + $q
