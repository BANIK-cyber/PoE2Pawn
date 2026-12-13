#Requires -Version 5.1
# Сравнение моего билда с эталонным

function New-DiffRow {
    param([string]$t, [string]$a, [string]$b, [string]$better = "=", [string]$note = "")
    return [pscustomobject]@{ t = $t; a = $a; b = $b; better = $better; note = $note }
}

function Format-Num {
    param($v)
    if ($null -eq $v) { return "—" }
    return ("{0:N0}" -f [double]$v)
}

function Format-ConfigKey {
    param([string]$Key)
    $s = $Key -replace '^(condition|multiplier|input)', ''
    $s = [regex]::Replace($s, '([a-z0-9])([A-Z])', '$1 $2')
    return $s
}

function Compare-Builds {
    param($Mine, $Ref, $MinePob = $null, $RefPob = $null)

    $rows = New-Object System.Collections.ArrayList

    # --- скилл
    $aSkill = if ($Mine.mainSkill) { "$($Mine.mainSkill) · $($Mine.mainGemLevel) ур." } else { "не выбран" }
    $bSkill = if ($Ref.mainSkill) { "$($Ref.mainSkill) · $($Ref.mainGemLevel) ур." } else { "не выбран" }
    $better = "="
    if ($Mine.mainGemLevel -lt $Ref.mainGemLevel) { $better = "b" } elseif ($Mine.mainGemLevel -gt $Ref.mainGemLevel) { $better = "a" }
    [void]$rows.Add((New-DiffRow "Основной скилл" $aSkill $bSkill $better "уровень гема — главный множитель урона"))

    $better = "="
    if ($Mine.supportCount -lt $Ref.supportCount) { $better = "b" } elseif ($Mine.supportCount -gt $Ref.supportCount) { $better = "a" }
    [void]$rows.Add((New-DiffRow "Поддержек в группе" "$($Mine.supportCount)" "$($Ref.supportCount)" $better "каждая поддержка — отдельный множитель"))

    # --- цифры PoB
    if ($MinePob) {
        $dpsA = [double]$MinePob.dps + [double]$MinePob.dot
        $dpsB = if ($RefPob) { [double]$RefPob.dps + [double]$RefPob.dot } else { $null }
        $better = "="
        if ($null -ne $dpsB) { if ($dpsA -lt $dpsB) { $better = "b" } elseif ($dpsA -gt $dpsB) { $better = "a" } }
        [void]$rows.Add((New-DiffRow "Урон (DPS)" (Format-Num $dpsA) (Format-Num $dpsB) $better "считает PoB для основного скилла"))

        $hitA = [double]$MinePob.hitPhys
        $hitB = if ($RefPob) { [double]$RefPob.hitPhys } else { $null }
        $better = "="
        if ($null -ne $hitB) { if ($hitA -lt $hitB) { $better = "b" } elseif ($hitA -gt $hitB) { $better = "a" } }
        [void]$rows.Add((New-DiffRow "Слабейший удар (физ.)" (Format-Num $hitA) (Format-Num $hitB) $better "планка выживаемости"))

        $poolA = [double]$MinePob.life + [double]$MinePob.es
        $poolB = if ($RefPob) { [double]$RefPob.life + [double]$RefPob.es } else { $null }
        $better = "="
        if ($null -ne $poolB) { if ($poolA -lt $poolB) { $better = "b" } elseif ($poolA -gt $poolB) { $better = "a" } }
        [void]$rows.Add((New-DiffRow "Пул жизни и ES" (Format-Num $poolA) (Format-Num $poolB) $better ""))

        $resA = "{0:N0}/{1:N0}/{2:N0}" -f $MinePob.fire, $MinePob.cold, $MinePob.light
        $resB = if ($RefPob) { "{0:N0}/{1:N0}/{2:N0}" -f $RefPob.fire, $RefPob.cold, $RefPob.light } else { "—" }
        $better = "="
        if ($RefPob) {
            $minA = [math]::Min([double]$MinePob.fire, [math]::Min([double]$MinePob.cold, [double]$MinePob.light))
            $minB = [math]::Min([double]$RefPob.fire, [math]::Min([double]$RefPob.cold, [double]$RefPob.light))
            if ($minA -lt $minB) { $better = "b" } elseif ($minA -gt $minB) { $better = "a" }
        }
        [void]$rows.Add((New-DiffRow "Резисты огонь/холод/молния" $resA $resB $better "кап 75%"))

        $na = if ($MinePob.totalNodes) { [int]$MinePob.totalNodes } else { 0 }
        $nb = if ($RefPob -and $RefPob.totalNodes) { [int]$RefPob.totalNodes } else { 0 }
        [void]$rows.Add((New-DiffRow "Узлов дерева" "$na" "$nb" "=" ""))

        $ca = if ($MinePob.critNodes) { [int]$MinePob.critNodes } else { 0 }
        $cb = if ($RefPob -and $RefPob.critNodes) { [int]$RefPob.critNodes } else { 0 }
        [void]$rows.Add((New-DiffRow "Из них в крит" "$ca" "$cb" "=" "меньше — лучше для DoT"))

        $da = if ($MinePob.dotNodes) { [int]$MinePob.dotNodes } else { 0 }
        $db = if ($RefPob -and $RefPob.dotNodes) { [int]$RefPob.dotNodes } else { 0 }
        $better = "="
        if ($da -lt $db) { $better = "b" } elseif ($da -gt $db) { $better = "a" }
        [void]$rows.Add((New-DiffRow "Из них в DoT и хаос" "$da" "$db" $better ""))
    }

    # --- предметы
    $slots = @("Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt", "Ring 1", "Ring 2", "Weapon 1")
    $ruSlot = @{
        "Helmet" = "шлем"; "Body Armour" = "тело"; "Gloves" = "перчатки"; "Boots" = "ботинки"
        "Amulet" = "амулет"; "Belt" = "пояс"; "Ring 1" = "кольцо 1"; "Ring 2" = "кольцо 2"; "Weapon 1" = "оружие"
    }
    $diffItems = New-Object System.Collections.ArrayList
    foreach ($s in $slots) {
        $ia = if ($Mine.slots.ContainsKey($s)) { $Mine.slots[$s] } else { $null }
        $ib = if ($Ref.slots.ContainsKey($s)) { $Ref.slots[$s] } else { $null }
        $na = if ($ia) { $ia.name } else { "пусто" }
        $nb = if ($ib) { $ib.name } else { "пусто" }
        if ($na -ne $nb) {
            $label = if ($ruSlot.ContainsKey($s)) { $ruSlot[$s] } else { $s }
            [void]$diffItems.Add((New-DiffRow $label $na $nb "=" ""))
        }
    }
    if ($diffItems.Count -eq 0) {
        [void]$rows.Add((New-DiffRow "Предметы" "как у эталона" "—" "=" "различий по слотам нет"))
    } else {
        $i = 0
        foreach ($d in $diffItems) {
            $i++
            if ($i -gt 6) {
                [void]$rows.Add((New-DiffRow "…и ещё" "$($diffItems.Count - 6)" "" "=" ""))
                break
            }
            [void]$rows.Add($d)
        }
    }

    # --- конфиг
    $keys = @()
    if ($Mine.config -and $Ref.config) {
        $keys = @($Mine.config.Keys) + @($Ref.config.Keys) | Sort-Object -Unique
    }
    $cfgDiff = @()
    foreach ($k in $keys) {
        $va = if ($Mine.config.ContainsKey($k)) { $Mine.config[$k] } else { "—" }
        $vb = if ($Ref.config.ContainsKey($k)) { $Ref.config[$k] } else { "—" }
        if ("$va" -ne "$vb") { $cfgDiff += ("{0}: {1} → {2}" -f (Format-ConfigKey $k), $va, $vb) }
    }
    if ($cfgDiff.Count -gt 0) {
        $shown = $cfgDiff | Select-Object -First 3
        [void]$rows.Add((New-DiffRow "Конфиг PoB" ($shown -join "; ") "различий: $($cfgDiff.Count)" "=" "часто именно тут разница в DPS"))
    }

    return @($rows)
}
