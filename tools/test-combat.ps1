#Requires -Version 5.1
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $root "lib\Core.ps1")
. (Join-Path $root "lib\Combat.ps1")

$build = Load-Build -XmlPath (Join-Path $root "..\mockups\build.xml") -BasesPath (Join-Path $root "data\bases.json")
"main skill: $($build.mainSkill), gem $($build.mainGemLevel), supports $($build.supportCount)"

$json = Get-Content (Join-Path $env:TEMP "pawn_base.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$pob = $json.base

try {
    $an = Get-CombatAnalysis -Build $build -Pob $pob
    "--- ВЫЖИВАЕМОСТЬ ---"
    foreach ($r in $an.survival) { "{0,-28} | {1,-34} | {2}" -f $r.t, $r.v, $r.sev }
    "--- УРОН ---"
    foreach ($r in $an.damage) { "{0,-28} | {1,-34} | {2}" -f $r.t, $r.v, $r.sev }
} catch {
    "ОШИБКА: $($_.Exception.Message)"
    "at: $($_.InvocationInfo.PositionMessage)"
}
