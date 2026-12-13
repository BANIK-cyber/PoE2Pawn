param(
    [string]$PobDir = (Join-Path $env:LOCALAPPDATA "Programs\PathOfBuilding-PoE2"),
    [string]$OutFile = (Join-Path $PSScriptRoot "..\data\trade-stats.json")
)
$src = Join-Path $PobDir "Data\TradeSiteStats.lua"
if (-not (Test-Path $src)) { throw "нет $src" }
$text = Get-Content $src -Raw -Encoding UTF8

# приоритет категорий: явный мод важнее имплисита и прочего
$pref = @{ "explicit" = 0; "implicit" = 1; "crafted" = 2; "fractured" = 3; "desecrated" = 4; "pseudo" = 5; "enchant" = 6 }

$best = @{}   # text -> @{ id; type; rank }
foreach ($chunk in [regex]::Split($text, '\{\s*\[')) {
    $id = [regex]::Match($chunk, '^"id"\]\s*=\s*"([^"]+)"')
    if (-not $id.Success) { continue }
    $tid = $id.Groups[1].Value
    $t = [regex]::Match($chunk, '\["text"\]\s*=\s*"([^"]+)"')
    $ty = [regex]::Match($chunk, '\["type"\]\s*=\s*"([^"]+)"')
    if (-not $t.Success -or -not $ty.Success) { continue }
    $txt = $t.Groups[1].Value
    $type = $ty.Groups[1].Value
    $rank = if ($pref.ContainsKey($type)) { $pref[$type] } else { 9 }
    if (-not $best.ContainsKey($txt) -or $best[$txt].rank -gt $rank) {
        $best[$txt] = @{ id = $tid; type = $type; rank = $rank }
    }
}

$map = @{}
foreach ($k in $best.Keys) { $map[$k] = $best[$k].id }
[pscustomobject]@{ count = $map.Count; stats = $map } | ConvertTo-Json -Depth 4 -Compress | Set-Content $OutFile -Encoding UTF8
"stats: $($map.Count) -> $OutFile"
foreach ($k in @("#% to Fire Resistance", "#% to Lightning Resistance", "#% to Cold Resistance", "# to maximum Life", "+# to maximum Life")) {
    "{0,-34} => {1}" -f $k, $map[$k]
}
"--- варианты 'maximum Life' ---"
$map.Keys | Where-Object { $_ -like '*maximum Life*' } | Select-Object -First 8 | ForEach-Object { "  $_ => $($map[$_])" }
