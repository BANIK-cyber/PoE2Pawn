#Requires -Version 5.1
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $root "lib\Trade.ps1")
. (Join-Path $root "lib\TradePrice.ps1")

$row = [pscustomobject]@{
    n = 1; slot = "кольцо 1"; cat = "accessory.ring"
    stats = @(
        @{ text = "# to maximum Life"; min = 55 },
        @{ text = "#% to Lightning Resistance"; min = 35 }
    )
}
$q = New-TradeQueryJson -Row $row -StatsPath (Join-Path $root "data\trade-stats.json")
if (-not $q) { "НЕТ QUERY (не нашлись статы)"; exit 1 }
"query ok, $($q.Length) символов"

$job = Start-PriceJob -Payload @(@{ key = "test"; query = $q }) -League "Conquerors of Wraeclast"
"job started: $($job.Id)"
$job | Wait-Job -Timeout 90 | Out-Null
$res = @(Receive-Job $job)
Remove-Job $job -Force
if ($res.Count -eq 0) { "пусто" } else { $res | ForEach-Object { "price: $($_.price) (предложений: $($_.count))" } }
