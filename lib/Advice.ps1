#Requires -Version 5.1
# Диагностика билда: проблемы, шмот по слотам, потенциал улучшений

$ARMOUR_SLOTS = @("Helmet", "Body Armour", "Gloves", "Boots")

function Get-EleMultiplier {
    param([double]$Res)
    # во сколько раз больше урона получаешь сейчас по сравнению с капом 75%
    if ($Res -ge 75) { return 1.0 }
    return (100 - $Res) / 25.0
}

function Get-BuildAdvice {
    param($Build)

    $st = $Build.stats
    $life = if ($st.ContainsKey("Life")) { [double]$st["Life"] } else { 0 }
    $es   = if ($st.ContainsKey("EnergyShield")) { [double]$st["EnergyShield"] } else { 0 }
    $arm  = if ($st.ContainsKey("Armour")) { [double]$st["Armour"] } else { 0 }
    $ev   = if ($st.ContainsKey("Evasion")) { [double]$st["Evasion"] } else { 0 }
    $fire = if ($st.ContainsKey("FireResist")) { [double]$st["FireResist"] } else { 0 }
    $cold = if ($st.ContainsKey("ColdResist")) { [double]$st["ColdResist"] } else { 0 }
    $light= if ($st.ContainsKey("LightningResist")) { [double]$st["LightningResist"] } else { 0 }
    $chaos= if ($st.ContainsKey("ChaosResist")) { [double]$st["ChaosResist"] } else { 0 }
    $crit = if ($st.ContainsKey("CritChance")) { [double]$st["CritChance"] } else { 0 }
    $ehp  = if ($st.ContainsKey("TotalEHP")) { [double]$st["TotalEHP"] } else { $life + $es }
    $pool = $life + $es

    $problems = New-Object System.Collections.ArrayList

    $GEN = @{ "Огонь" = "огня"; "Холод" = "холода"; "Молния" = "молнии" }

    # --- сопротивления
    $elems = @(
        @{ n = "Огонь"; v = $fire },
        @{ n = "Холод"; v = $cold },
        @{ n = "Молния"; v = $light }
    )
    $badRes = @()
    foreach ($e in $elems) {
        if ($e.v -lt 75) {
            $badRes += $e
            $mult = Get-EleMultiplier $e.v
            $gain = [math]::Round(($mult - 1) * 100, 0)
            [void]$problems.Add([pscustomobject]@{
                sev = "high"
                title = "$($e.n) $([int]$e.v)% — недокап $([int](75 - $e.v))"
                detail = "Сейчас урон $($e.n.ToString().ToLower()) бьёт в $([string]::Format([System.Globalization.CultureInfo]::InvariantCulture, '{0:0.#}', $mult)) раза больнее, чем при капе."
                fix = "Нужно +$([int](75 - $e.v))% на кольце, амулете или поясе."
                gain = "+$gain% живучести против $($GEN[$e.n])"
            })
        }
    }
    if ($chaos -lt 75) {
        [void]$problems.Add([pscustomobject]@{
            sev = "mid"
            title = "Хаос $([int]$chaos)% — ниже капа"
            detail = "Хаос-урон пробивает энергощит сильнее, а с 20% любая хаос-пачка опасна."
            fix = "Хаос-резист дорогой: 1–2 мода дают +20–30%."
            gain = "приоритет ниже элементалок"
        })
    }

    # --- пустые слоты
    $slotNames = @("Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt", "Ring 1", "Ring 2", "Weapon 1")
    $RU0 = @{ "Helmet" = "шлем"; "Body Armour" = "тело"; "Gloves" = "перчатки"; "Boots" = "ботинки"
              "Amulet" = "амулет"; "Belt" = "пояс"; "Ring 1" = "кольцо 1"; "Ring 2" = "кольцо 2"; "Weapon 1" = "оружие" }
    foreach ($sn in $slotNames) {
        if (-not $Build.slots.ContainsKey($sn)) {
            $gain = if ($sn -eq "Body Armour") { "+20–25% к пулу" } else { "+5–10% к пулу" }
            [void]$problems.Add([pscustomobject]@{
                sev = if ($sn -eq "Body Armour") { "high" } else { "mid" }
                title = "Пустой слот: $($RU0[$sn])"
                detail = "Любой приличный предмет сюда — самый дешёвый прирост."
                fix = if ($sn -eq "Body Armour") { "Доспех с жизнью или ES + резистами." } else { "Предмет с жизнью и резистами." }
                gain = $gain
            })
        }
    }

    # --- урон: DoT и крит
    $mainSkill = $Build.mainSkill
    if ($mainSkill -and $crit -gt 20 -and ($mainSkill -match "Essence Drain|Contagion|Bane|Withering|Ignite|Poison|Bleed|Bonestorm|Ravenous")) {
        [void]$problems.Add([pscustomobject]@{
            sev = "mid"
            title = "Крит $([int]$crit)% при DoT-скилле ($mainSkill)"
            detail = "Урон по времени не критует: крит-шанс и крит-множитель на него не работают."
            fix = "Точки и моды в крит можно переложить в DoT-множитель и хаос-урон."
            gain = "урон не растёт от крита"
        })
    }

    # --- броня
    if ($arm -eq 0 -and $ev -eq 0 -and $es -gt 0) {
        [void]$problems.Add([pscustomobject]@{
            sev = "low"
            title = "Нет ни брони, ни уклонения"
            detail = "Только энергощит: физический удар проходит почти целиком."
            fix = "Не обязательно: ES-билды живут на щите и реген."
            gain = "зависит от стиля игры"
        })
    }

    # --- шмот по слотам
    $rows = New-Object System.Collections.ArrayList
    $RU = @{
        "Helmet" = "шлем"; "Body Armour" = "тело"; "Gloves" = "перчатки"; "Boots" = "ботинки"
        "Amulet" = "амулет"; "Belt" = "пояс"; "Ring 1" = "кольцо 1"; "Ring 2" = "кольцо 2"
    }
    $GEAR = @("Helmet", "Body Armour", "Gloves", "Boots", "Amulet", "Belt", "Ring 1", "Ring 2")
    foreach ($k in ($Build.slots.Keys | Sort-Object)) {
        if ($GEAR -notcontains $k) { continue }
        $it = $Build.slots[$k]
        $issues = @()
        if ($it.stats.life -eq 0 -and $ARMOUR_SLOTS -notcontains $it.slot) { $issues += "нет жизни" }
        elseif ($it.stats.life -gt 0 -and $it.stats.life -lt 60) { $issues += "мало жизни ($([int]$it.stats.life))" }
        $resSum = $it.stats.fire + $it.stats.cold + $it.stats.light
        if ($resSum -eq 0) { $issues += "нет резистов" }
        elseif ($resSum -lt 40) { $issues += "слабые резисты" }
        if ($ARMOUR_SLOTS -contains $it.slot -and $it.stats.es -eq 0 -and $it.stats.armour -eq 0 -and $it.stats.evasion -eq 0) { $issues += "нет защиты" }
        if ($it.baseInfo -and $it.itemLevel -gt 0 -and $it.baseInfo.reqLevel -gt 0 -and $it.baseInfo.reqLevel -lt 50) { $issues += "низкая база" }
        if ($issues.Count -eq 0) { $issues += "в порядке" }
        [void]$rows.Add([pscustomobject]@{
            slot = $k; display = $RU[$k]; name = $it.name; base = $it.base
            issues = $issues; item = $it
        })
    }

    # порядок: сначала то, где больше проблем
    # третий ключ — слот: иначе порядок строк недетерминирован
    $rows = @($rows | Sort-Object @{ Expression = { if ($_.issues -contains "в порядке") { 1 } else { 0 } } }, @{ Expression = { $_.issues.Count }; Descending = $true }, @{ Expression = { $_.slot } })

    # --- рекомендации по слотам
    $tips = New-Object System.Collections.ArrayList
    foreach ($r in $rows) {
        if ($r.issues -contains "в порядке") { continue }
        $bad = @($r.issues | Where-Object { $_ -ne "в порядке" })
        [void]$tips.Add([pscustomobject]@{ slot = $r.slot; item = $r.name; why = ($bad -join ", ") })
    }

    [pscustomobject]@{
        life = $life; es = $es; pool = $pool; ehp = $ehp
        fire = $fire; cold = $cold; light = $light; chaos = $chaos
        crit = $crit; armour = $arm; evasion = $ev
        problems = @($problems)
        rows = @($rows)
        mainSkill = $mainSkill
        verdict = if (@($problems | Where-Object { $_.sev -eq "high" }).Count -gt 0) { "high" } elseif ($problems.Count -gt 0) { "mid" } else { "ok" }
    }
}

function Get-PurchasePlan {
    param($Advice, $Build)

    $plan = New-Object System.Collections.ArrayList
    $catBySlot = @{
        "Helmet" = "armour.helmet"; "Body Armour" = "armour.chest"; "Gloves" = "armour.gloves"; "Boots" = "armour.boots"
        "Amulet" = "accessory.amulet"; "Belt" = "accessory.belt"; "Ring 1" = "accessory.ring"; "Ring 2" = "accessory.ring"
    }
    $fire = [double]$Advice.fire; $cold = [double]$Advice.cold; $light = [double]$Advice.light
    $gapFire = [math]::Max(0, 75 - $fire); $gapCold = [math]::Max(0, 75 - $cold); $gapLight = [math]::Max(0, 75 - $light)
    $gapTotal = $gapFire + $gapCold + $gapLight
    $needed = @()
    if ($gapFire -gt 0) { $needed += "огонь $([int]$gapFire)%" }
    if ($gapLight -gt 0) { $needed += "молния $([int]$gapLight)%" }
    if ($gapCold -gt 0) { $needed += "холод $([int]$gapCold)%" }
    $needText = if ($needed.Count -gt 0) { $needed -join ", " } else { "резисты в порядке" }

    $hasBody = $Build.slots.ContainsKey("Body Armour")
    if (-not $hasBody) {
        $stats = @(@{ text = "# to maximum Life"; min = 80 })
        if ($gapFire -gt 0) { $stats += @{ text = "#% to Fire Resistance"; min = [math]::Min(35, [int]$gapFire) } }
        if ($gapLight -gt 0) { $stats += @{ text = "#% to Lightning Resistance"; min = [math]::Min(35, [int]$gapLight) } }
        [void]$plan.Add([pscustomobject]@{
            n = 1; slot = "тело"; target = "доспех с жизнью или ES"
            why = "слот пустой"; effect = "+20–25% пула"
            weight = 25
            cat = "armour.chest"; stats = $stats
        })
    }

    # где можно добрать резисты
    $RU_NAMES = @{
        "Ring 1" = "кольцо 1"; "Ring 2" = "кольцо 2"; "Amulet" = "амулет"; "Belt" = "пояс"
        "Helmet" = "шлем"; "Gloves" = "перчатки"; "Boots" = "ботинки"
    }
    $used = @("Body Armour")
    $simFire = $fire; $simLight = $light; $simCold = $cold
    $resSlots = @("Ring 1", "Ring 2", "Amulet", "Belt")
    $i = $plan.Count
    $addedRes = 0
    foreach ($rs in $resSlots) {
        if ($addedRes -ge 3) { break }
        $it = $null
        if ($Build.slots.ContainsKey($rs)) { $it = $Build.slots[$rs] }
        $curRes = if ($it) { $it.stats.fire + $it.stats.cold + $it.stats.light } else { 0 }
        if ($curRes -ge 70) { continue }
        $i++

        # прикидываем отдачу от одного предмета с +35 к недобранным резистам
        $gains = @()
        $weight = 0.0
        $sim = @(
            @{ n = "огня";    key = "fire" },
            @{ n = "молнии";  key = "light" },
            @{ n = "холода";  key = "cold" }
        )
        foreach ($el in $sim) {
            $cur = switch ($el.key) { "fire" { $simFire } "light" { $simLight } default { $simCold } }
            if ($cur -lt 75) {
                $after = [math]::Min(75, $cur + 35)
                if ($after -gt $cur) {
                    $gain = (((100 - $cur) / (100 - $after)) - 1) * 100
                    $weight += $gain
                    $gains += [pscustomobject]@{ g = $gain; n = $el.n }
                    switch ($el.key) {
                        "fire" { $simFire = $after }
                        "light" { $simLight = $after }
                        default { $simCold = $after }
                    }
                }
            }
        }
        $effText = "жизнь и запас"
        if ($gains.Count -gt 0) {
            $top = @($gains | Sort-Object -Property g -Descending | Select-Object -First 2)
            $effText = ($top | ForEach-Object { "+{0:N0}% {1}" -f $_.g, $_.n }) -join " · "
            if ($gains.Count -gt 2) { $effText += " · …" }
        }
        $stats = @(@{ text = "# to maximum Life"; min = 55 })
        if ($gapFire -gt 0) { $stats += @{ text = "#% to Fire Resistance"; min = [math]::Min(35, [int]$gapFire) } }
        if ($gapLight -gt 0) { $stats += @{ text = "#% to Lightning Resistance"; min = [math]::Min(35, [int]$gapLight) } }
        $catMap = @{
            "Ring 1" = "accessory.ring"; "Ring 2" = "accessory.ring"; "Amulet" = "accessory.amulet"; "Belt" = "accessory.belt"
        }
        [void]$plan.Add([pscustomobject]@{
            n = $i; slot = $RU_NAMES[$rs]
            target = "нужно: $needText и жизнь"
            why = if ($it) { "сейчас на нём резистов: $([int]$curRes)%" } else { "слот пустой" }
            effect = $effText
            weight = $weight
            cat = $catMap[$rs]; stats = $stats
        })
        $used += $rs
        $addedRes++
    }

    # предметы без жизни
    foreach ($r in $Advice.rows) {
        if ($used -contains $r.slot) { continue }
        if ($r.issues -contains "нет жизни") {
            $i++
            [void]$plan.Add([pscustomobject]@{
                n = $i; slot = $r.display; target = "то же, но с жизнью (+80…120)"
                why = "нет ни одного мода на жизнь"; effect = "+4–6% пула"
                weight = 4
                cat = $catBySlot[$r.slot]; stats = @(@{ text = "# to maximum Life"; min = 80 })
            })
            $used += $r.slot
        }
    }

    if ($plan.Count -eq 0) {
        [void]$plan.Add([pscustomobject]@{
            n = 1; slot = "—"; target = "ничего не менять"; why = "билд в порядке"; effect = "всё на месте"
            weight = 0
            cat = $null; stats = @()
        })
    }

    # сортировка по ожидаемому приросту
    $plan = @($plan | Sort-Object -Property @{ Expression = { if ($null -ne $_.weight) { [double]$_.weight } else { 0 } }; Descending = $true })
    $k = 0
    foreach ($p in $plan) { $k++; $p.n = $k }

    return @($plan)
}
