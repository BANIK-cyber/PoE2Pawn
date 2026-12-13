#Requires -Version 5.1
# Один прогон цен по текущему плану -> data/prices.json
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $root "lib\Core.ps1")
. (Join-Path $root "lib\Advice.ps1")
. (Join-Path $root "lib\Trade.ps1")
. (Join-Path $root "lib\TradePrice.ps1")

$cfg = Get-Content (Join-Path $root "config.json") -Raw | ConvertFrom-Json
$build = Load-Build -XmlPath $cfg.buildPath -BasesPath (Join-Path $root "data\bases.json")
$advice = Get-BuildAdvice -Build $build
$plan = Get-PurchasePlan -Advice $advice -Build $build
$stats = Join-Path $root "data\trade-stats.json"

$payload = @()
foreach ($r in $plan) {
    if (-not $r.cat -or -not $r.stats) { continue }
    $q = New-TradeQueryJson -Row $r -StatsPath $stats -Status "any"
    if (-not $q) { continue }
    $payload += @{ key = "$($r.slot)|$($r.target)"; query = $q }
}
"строк к запросу: $($payload.Count)"

$job = Start-PriceJob -Payload $payload -League $cfg.league
$job | Wait-Job -Timeout 180 | Out-Null
$res = @(Receive-Job $job)
Remove-Job $job -Force

$map = @{}
foreach ($r in $res) {
    "  $($r.key) -> $($r.price)"
    if ($r.key) {
        $map[$r.key] = [pscustomobject]@{ price = $r.price; amount = $r.amount; amount2 = $r.amount2; currency = $r.currency; count = $r.count }
    }
}
[pscustomobject]@{ savedAt = (Get-Date).ToString("o"); prices = $map } |
    ConvertTo-Json -Depth 5 | Set-Content (Join-Path $root "data\prices.json") -Encoding UTF8
"сохранено в data\prices.json"
