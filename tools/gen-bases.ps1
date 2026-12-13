param(
    [string]$PobDir = (Join-Path $env:LOCALAPPDATA "Programs\PathOfBuilding-PoE2"),
    [string]$OutFile = (Join-Path $PSScriptRoot "..\data\bases.json")
)

# Какие файлы баз соответствуют каким слотам
$map = @{
    amulet = "Amulet"; talisman = "Amulet"
    belt = "Belt"; ring = "Ring"
    body = "Body Armour"; helmet = "Helmet"; gloves = "Gloves"; boots = "Boots"
    shield = "Shield"; focus = "Focus"; quiver = "Quiver"
    flask = "Flask"; jewel = "Jewel"
    wand = "Weapon"; bow = "Weapon"; staff = "Weapon"; sword = "Weapon"; axe = "Weapon"
    mace = "Weapon"; claw = "Weapon"; dagger = "Weapon"; sceptre = "Weapon"; spear = "Weapon"
    crossbow = "Weapon"; flail = "Weapon"; traptool = "Weapon"; fishing = "Weapon"; incursionlimb = "Weapon"
}

$bases = @{}
$srcDir = Join-Path $PobDir "Data\Bases"
if (-not (Test-Path $srcDir)) { throw "Не найдена папка баз PoB: $srcDir" }

foreach ($f in Get-ChildItem $srcDir -Filter *.lua) {
    $slot = $map[$f.BaseName]
    if (-not $slot) { continue }
    $text = Get-Content $f.FullName -Raw -Encoding UTF8
    # каждый блок начинается с itemBases["..."]
    $chunks = [regex]::Split($text, 'itemBases\[') | Select-Object -Skip 1
    foreach ($c in $chunks) {
        $mName = [regex]::Match($c, 'name\s*=\s*"([^"]+)"')
        if (-not $mName.Success) { continue }
        $name = $mName.Groups[1].Value
        if ($name -eq "") { continue }

        $arm = 0; $ev = 0; $es = 0
        $mArm = [regex]::Match($c, 'armour\s*=\s*\{([^}]*)\}')
        if ($mArm.Success) {
            $inner = $mArm.Groups[1].Value
            $a = [regex]::Match($inner, 'Armour\s*=\s*(\d+)');          if ($a.Success) { $arm = [int]$a.Groups[1].Value }
            $e = [regex]::Match($inner, 'Evasion\s*=\s*(\d+)');         if ($e.Success) { $ev = [int]$e.Groups[1].Value }
            $s = [regex]::Match($inner, 'EnergyShield\s*=\s*(\d+)');    if ($s.Success) { $es = [int]$s.Groups[1].Value }
        }
        $reqLevel = 0
        $mReq = [regex]::Match($c, 'req\s*=\s*\{([^}]*)\}')
        if ($mReq.Success) {
            $l = [regex]::Match($mReq.Groups[1].Value, 'level\s*=\s*(\d+)')
            if ($l.Success) { $reqLevel = [int]$l.Groups[1].Value }
        }
        # приоритет у записи с заполненными данными, если дубликат имени
        $prev = $bases[$name]
        if (-not $prev -or ($prev.armour + $prev.es + $prev.evasion) -lt ($arm + $es + $ev)) {
            $bases[$name] = [pscustomobject]@{
                slot = $slot; armour = $arm; evasion = $ev; es = $es; reqLevel = $reqLevel
            }
        }
    }
}

$out = [pscustomobject]@{
    generatedAt = (Get-Date).ToString("s")
    count = $bases.Count
    bases = $bases
}
$dir = Split-Path $OutFile -Parent
if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
$out | ConvertTo-Json -Depth 5 -Compress | Set-Content $OutFile -Encoding UTF8
"bases: $($bases.Count) -> $OutFile"
$bases.Keys | Where-Object { $_ -match "Skycrown|Vaal Cuirass|Keth" } | ForEach-Object { "  $_ => $($bases[$_].slot) arm=$($bases[$_].armour) es=$($bases[$_].es)" }
