#Requires -Version 5.1
# Тест парсера и расчёта без GUI
param(
    [string]$BuildXml = (Join-Path $env:LOCALAPPDATA "Programs\PathOfBuilding-PoE2\Builds\BobTrollsssssss (Blood Mage 67).xml")
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $root "lib\Core.ps1")

$basesPath = Join-Path $root "data\bases.json"
$build = Load-Build -XmlPath $BuildXml -BasesPath $basesPath

"=== BUILD ==="
"$($build.class) / $($build.ascendancy), lvl $($build.level)"
"Life=$($build.stats['Life'])  ES=$($build.stats['EnergyShield'])  Armour=$($build.stats['Armour'])"
"Res: fire=$($build.stats['FireResist']) cold=$($build.stats['ColdResist']) light=$($build.stats['LightningResist']) chaos=$($build.stats['ChaosResist'])"
""
"=== SLOTS (parsed) ==="
foreach ($k in ($build.slots.Keys | Sort-Object)) {
    $p = $build.slots[$k]
    "{0,-12} {1,-26} slot={2,-12} life={3,4} es={4,4} fire={5,3} cold={6,3} light={7,3}" -f $k, $p.base, $p.slot, $p.stats.life, $p.stats.es, $p.stats.fire, $p.stats.cold, $p.stats.light
}

""
"=== SELF-COMPARE (helmet: должен быть ~0) ==="
$helm = $build.slots["Helmet"]
$r = Compare-Item -Build $build -Candidate $helm
"slot=$($r.slot)  dLife=$($r.dLife)  dES=$([math]::Round($r.dES,1))  fire $($build.stats['FireResist']) -> $($r.newFire)"
""
"=== CANDIDATE BODY ARMOUR ==="
$candText = @"
Rarity: RARE
Doom Shelter
Expert Vaal Cuirass
--------
Quality: +20% (augmented)
Armour: 812 (augmented)
--------
Requirements:
Level: 65
Str: 122
--------
Item Level: 82
--------
+118 to maximum Life
+42% to Fire Resistance
+38% to Cold Resistance
+31 to Strength
12% increased Stun Threshold
"@
$cand = ConvertFrom-ItemText -Text $candText -BaseDb (Get-BaseDb -Path $basesPath)
"parsed: $($cand.name) / $($cand.base) slot=$($cand.slot) life=$($cand.stats.life) fire=$($cand.stats.fire) armour=$($cand.stats.armour)"
$r2 = Compare-Item -Build $build -Candidate $cand
"result: slot=$($r2.slot) score=$([math]::Round($r2.score,1))"
"  life  $($build.stats['Life']) -> $([math]::Round($r2.newLife,0))"
"  es    $($build.stats['EnergyShield']) -> $([math]::Round($r2.newES,0))"
"  fire  $($build.stats['FireResist']) -> $([math]::Round($r2.newFire,0))"
"  cold  $($build.stats['ColdResist']) -> $([math]::Round($r2.newCold,0))"
"  light $($build.stats['LightningResist']) -> $([math]::Round($r2.newLight,0))"
