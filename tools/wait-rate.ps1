#Requires -Version 5.1
# Ждём снятия лимита трейда и проверяем цены
$root = "C:\Users\qweas\OneDrive\Documents\deepseek-harness\default-workspace\pawn2"
. (Join-Path $root "lib\Trade.ps1")
$stats = Join-Path $root "data\trade-stats.json"
$row = [pscustomobject]@{ cat = "accessory.belt"; stats = @(@{ text = "# to maximum Life"; min = 80 }) }
$q = New-TradeQueryJson -Row $row -StatsPath $stats

for ($i = 1; $i -le 6; $i++) {
    try {
        $r = Invoke-WebRequest -Uri "https://www.pathofexile.com/api/trade2/search/Conquerors%20of%20Wraeclast" -Method POST -Body $q -ContentType "application/json" -UserAgent "Pawn2/0.1 (build advisor)" -TimeoutSec 20 -UseBasicParsing
        "попытка $i : HTTP $($r.StatusCode) — лимит снят"
        exit 0
    } catch {
        $code = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 0 }
        "попытка $i : код $code, ждём 30 с"
        Start-Sleep -Seconds 30
    }
}
"лимит не снялся"
