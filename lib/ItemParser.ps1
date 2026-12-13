#Requires -Version 5.1
# Парсер текста предмета PoE2 (то, что кладёт Ctrl+C)

function New-EmptyStats {
    [pscustomobject]@{
        life = 0; es = 0; armour = 0; evasion = 0
        fire = 0; cold = 0; light = 0; chaos = 0; allEle = 0
        spirit = 0; mana = 0; str = 0; dex = 0; int = 0
        esPct = 0; armourPct = 0; evasionPct = 0
    }
}

function Get-BaseInfo {
    param([string]$BaseName, $BaseDb)
    if ($null -eq $BaseDb -or -not $BaseName) { return $null }
    $prop = $BaseDb.bases.PSObject.Properties[$BaseName]
    if ($prop) { return [pscustomobject]@{ slot = $prop.Value.slot; armour = $prop.Value.armour; evasion = $prop.Value.evasion; es = $prop.Value.es } }
    return $null
}

function Guess-Slot {
    param([string]$BaseName, [string]$Text)
    $b = "$BaseName"
    $rules = @(
        @("Ring", "Ring"), @("Amulet", "Amulet"), @("Talisman", "Amulet"), @("Belt", "Belt"),
        @("Gloves", "Gloves"), @("Boots", "Boots"),
        @("Helmet", "Helmet"), @("Tiara", "Helmet"), @("Crown", "Helmet"), @("Mask", "Helmet"),
        @("Cap", "Helmet"), @("Hood", "Helmet"), @("Greathelm", "Helmet"), @("Bascinet", "Helmet"),
        @("Armour", "Body Armour"), @("Vest", "Body Armour"), @("Raiment", "Body Armour"),
        @("Robe", "Body Armour"), @("Tunic", "Body Armour"), @("Coat", "Body Armour"),
        @("Jacket", "Body Armour"), @("Garb", "Body Armour"), @("Regalia", "Body Armour"),
        @("Plate", "Body Armour"), @("Mail", "Body Armour"), @("Cuirass", "Body Armour"),
        @("Shield", "Shield"), @("Focus", "Focus"), @("Quiver", "Quiver"),
        @("Flask", "Flask"), @("Jewel", "Jewel")
    )
    foreach ($r in $rules) { if ($b -match $r[0]) { return $r[1] } }
    if ($Text -match "Attacks per Second|Critical Hit Chance|Physical Damage") { return "Weapon" }
    return "Unknown"
}

function Find-BaseName {
    param([string]$Name, $BaseDb)
    if ($null -eq $BaseDb -or -not $Name) { return $null }
    $best = $null; $bestLen = 0
    foreach ($p in $BaseDb.bases.PSObject.Properties) {
        $n = $p.Name
        if ($n.Length -gt $bestLen -and $Name.IndexOf($n, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) {
            $best = $n; $bestLen = $n.Length
        }
    }
    return $best
}

function ConvertFrom-ItemText {
    param(
        [string]$Text,
        $BaseDb = $null
    )

    if (-not $Text) { return $null }
    $raw = $Text -replace "`r", ""
    $lines = @($raw -split "`n" | ForEach-Object { $_.Trim() })
    $first = $null
    for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i] -match '^Rarity:\s*(\w+)') { $first = $i; break } }
    if ($null -eq $first) { return $null }

    $rarity = $Matches[1]

    # шапка: имя, база — всё до первого разделителя
    $header = @()
    for ($i = $first + 1; $i -lt $lines.Count; $i++) {
        $l = $lines[$i]
        if (-not $l) { continue }
        if ($l -match '^-+$') { break }
        $header += $l
        if ($header.Count -ge 3) { break }
    }
    $name = if ($header.Count -ge 1) { $header[0] } else { "" }
    $base = $null
    $binfo = $null
    if ($rarity -eq "Normal") {
        $base = $name
        $binfo = Get-BaseInfo -BaseName $base -BaseDb $BaseDb
    } elseif ($header.Count -ge 2) {
        $base = $header[1]
        $binfo = Get-BaseInfo -BaseName $base -BaseDb $BaseDb
        if (-not $binfo) {
            $match = Find-BaseName -Name $base -BaseDb $BaseDb
            if ($match) { $binfo = Get-BaseInfo -BaseName $match -BaseDb $BaseDb; $script:pobBaseName = $match }
        }
    } else {
        $base = Find-BaseName -Name $name -BaseDb $BaseDb
        if ($base) { $binfo = Get-BaseInfo -BaseName $base -BaseDb $BaseDb }
    }
    if (-not $base) { $base = $name }

    $stats = New-EmptyStats
    $mods = New-Object System.Collections.ArrayList
    $props = @{}
    $itemLevel = 0; $quality = 0
    $inMods = $false

    foreach ($line in $lines) {
        $l = $line.Trim()
        if (-not $l) { continue }
        if ($l -match '^-+$') { $inMods = $true; continue }

        if ($l -match '^Item Level:\s*(\d+)') { $itemLevel = [int]$Matches[1]; continue }
        if ($l -match '^Quality:\s*\+?(\d+)') { $quality = [int]$Matches[1]; continue }
        if ($l -match '^Armour:\s*(\d+)')       { $props.armour = [int]$Matches[1]; continue }
        if ($l -match '^Evasion Rating:\s*(\d+)'){ $props.evasion = [int]$Matches[1]; continue }
        if ($l -match '^Energy Shield:\s*(\d+)'){ $props.es = [int]$Matches[1]; continue }
        if ($l -match '^Spirit:\s*(\d+)')       { $props.spirit = [int]$Matches[1]; continue }
        if ($l -match '^Mana:\s*(\d+)')         { $props.mana = [int]$Matches[1]; continue }
        if ($l -match '^(Sockets|Requirements|Level|Str|Dex|Int|Unique ID):') { continue }
        if ($l -match '^(Corrupted)$') { continue }

        # модификаторы
        if ($l -match '^[+\-]?\d' -or $l -match 'increased|reduced|Adds|Grants|Regenerate|Leech|Chance|Recover|Convert') {
            [void]$mods.Add($l)
        }
    }

    foreach ($m in $mods) {
        $s = $m
        if ($s -match '([+\-]?\d+(?:\.\d+)?)\s*to\s*maximum\s+Life')                 { $stats.life   += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)\s*to\s*maximum\s+Energy\s+Shield')   { $stats.es     += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)\s*to\s*maximum\s+Mana')              { $stats.mana   += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)\s*to\s*Spirit')                      { $stats.spirit += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)%\s*to\s*Fire\s+Resistance')          { $stats.fire   += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)%\s*to\s*Cold\s+Resistance')          { $stats.cold   += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)%\s*to\s*Lightning\s+Resistance')     { $stats.light  += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)%\s*to\s*Chaos\s+Resistance')         { $stats.chaos  += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)%\s*to\s*all\s+(?:Elemental\s+)?Resistances') { $stats.allEle += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)\s*to\s*Strength')                    { $stats.str    += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)\s*to\s*Dexterity')                   { $stats.dex    += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)\s*to\s*Intelligence')                { $stats.int    += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)%\s*increased\s+Energy\s+Shield')     { $stats.esPct  += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)%\s*increased\s+Armour')              { $stats.armourPct += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)%\s*increased\s+Evasion')             { $stats.evasionPct += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)\s*to\s*Evasion\s+Rating')            { $stats.evasion += [double]$Matches[1] }
        elseif ($s -match '([+\-]?\d+(?:\.\d+)?)\s*to\s*Armour')                      { $stats.armour += [double]$Matches[1] }
    }

    $stats.fire  += $stats.allEle
    $stats.cold  += $stats.allEle
    $stats.light += $stats.allEle

    if ($props.es)     { $stats.es = [double]$props.es }
    if ($props.armour) { $stats.armour = [double]$props.armour }
    if ($props.evasion){ $stats.evasion = [double]$props.evasion }
    if ($props.spirit){ $stats.spirit = [double]$props.spirit }

    $slot = if ($binfo) { $binfo.slot } else { Guess-Slot -BaseName $base -Text $raw }
    if ($base -match 'Charm') { $slot = "Charm" }
    $pobBase = if ($script:pobBaseName) { $script:pobBaseName } else { $base }
    $script:pobBaseName = $null
    $pobText = $raw
    if ($pobBase -ne $base) {
        $idx = [array]::IndexOf($lines, $base)
        if ($idx -ge 0) {
            $copy = @($lines)
            $copy[$idx] = $pobBase
            $pobText = ($copy -join "`n")
        }
    }

    [pscustomobject]@{
        rarity = $rarity
        name = $name
        base = $base
        slot = $slot
        itemLevel = $itemLevel
        quality = $quality
        stats = $stats
        mods = @($mods)
        raw = $raw
        pobText = $pobText
        pobBase = $pobBase
        baseInfo = $binfo
    }
}

function Test-IsItemText {
    param([string]$Text)
    if (-not $Text) { return $false }
    return ($Text -match '(?m)^Rarity:\s*\w+' -and $Text -match '--------')
}

function Test-RussianItem {
    param([string]$Text)
    if (-not $Text) { return $false }
    if ($Text -match '(?m)^(Редкость|Редкий|Уникальный|Волшебный|Обычный)\s*:') { return $true }
    if ($Text -match 'Уровень предмета') { return $true }
    return $false
}
