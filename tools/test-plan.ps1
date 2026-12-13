#Requires -Version 5.1
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $root "lib\Core.ps1")
. (Join-Path $root "lib\Advice.ps1")

$cfg = Get-Content (Join-Path $root "config.json") -Raw | ConvertFrom-Json
$b = Load-Build -XmlPath $cfg.buildPath -BasesPath (Join-Path $root "data\bases.json")
"build: $($b.class) · $($b.ascendancy) · $($b.level)"

$a = Get-BuildAdvice -Build $b
$plan = Get-PurchasePlan -Advice $a -Build $b
foreach ($p in $plan) {
    "{0}. {1,-10} вес={2,-6} {3}" -f $p.n, $p.slot, [math]::Round($p.weight), $p.effect
}
