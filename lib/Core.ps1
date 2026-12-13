#Requires -Version 5.1
# Загрузка билда из PoB-экспорта и расчёт дельты по предмету

. (Join-Path $PSScriptRoot "ItemParser.ps1")

$script:BaseDb = $null

function Get-BaseDb {
    param([string]$Path)
    if ($script:BaseDb) { return $script:BaseDb }
    $json = Get-Content $Path -Raw -Encoding UTF8 | ConvertFrom-Json
    $script:BaseDb = $json
    return $script:BaseDb
}

function Load-Build {
    param(
        [string]$XmlPath,
        [string]$BasesPath
    )

    $db = Get-BaseDb -Path $BasesPath
    [xml]$doc = Get-Content $XmlPath -Raw -Encoding UTF8
    $b = $doc.PathOfBuilding2.Build

    $stats = @{}
    foreach ($ps in $doc.SelectNodes("//PlayerStat")) {
        $k = $ps.stat
        if (-not $stats.ContainsKey($k)) { $stats[$k] = [double]$ps.value }
    }

    $itemTexts = @{}
    foreach ($it in $doc.SelectNodes("//Items/Item")) {
        $itemTexts[$it.id] = $it.InnerText
    }

    $slots = @{}
    foreach ($s in $doc.SelectNodes("//ItemSet/Slot")) {
        $iid = $s.itemId
        if ($iid -and $iid -ne "0" -and $itemTexts.ContainsKey($iid)) {
            $parsed = ConvertFrom-ItemText -Text $itemTexts[$iid] -BaseDb $db
            if ($parsed) {
                $parsed | Add-Member -NotePropertyName pobSlot -NotePropertyValue $s.name -Force
                $slots[$s.name] = $parsed
            }
        }
    }

    # конфиг PoB (условия, заряды, фласки) — для сравнения с эталоном
    $config = @{}
    foreach ($inp in $doc.SelectNodes("//Config/ConfigSet/Input")) {
        $nm = $inp.name
        if (-not $nm) { continue }
        $val = $null
        if ($inp.number) { $val = $inp.number }
        elseif ($inp.boolean) { $val = $inp.boolean }
        if ($null -ne $val) { $config[$nm] = $val }
    }

    # триггеры: предметы/поддержки, которые кастуют скилл сами
    $triggerSources = @()
    foreach ($it in $doc.SelectNodes("//Items/Item")) {
        $itText = $it.InnerText
        if ($itText -match 'Trigger [^\r\n]* on (Critical Hit|Hit|Kill|Block)') {
            $lines = @($itText -split "\r?\n" | Where-Object { $_ -and $_.Trim() })
            $nm = if ($lines.Count -gt 1) { $lines[1].Trim() } else { "предмет" }
            $triggerSources += $nm
        }
    }
    $castOnCrit = $false
    foreach ($g in $doc.SelectNodes("//Skills/SkillSet/Skill/Gem")) {
        if ($g.nameSpec -match '^Cast on Critical|Blasphemy|Cast when') { $castOnCrit = $true }
    }

    # основной скилл
    $mainSkill = $null
    $mainGemLevel = 0
    $supportCount = 0
    $skillGroupCount = 0
    $mainGroup = 0
    if ($b.mainSocketGroup) { $mainGroup = [int]$b.mainSocketGroup }
    $skillNodes = $doc.SelectNodes("//Skills/SkillSet/Skill")
    foreach ($sn in $skillNodes) {
        if ($sn.GetAttribute("enabled") -eq "true" -and $sn.SelectNodes("Gem").Count -gt 0) { $skillGroupCount++ }
    }
    if ($mainGroup -ge 1 -and $mainGroup -le $skillNodes.Count) {
        $gems = $skillNodes[$mainGroup - 1].SelectNodes("Gem")
        if ($gems.Count -gt 0) {
            $g = $gems[0]
            $mainSkill = $g.nameSpec
            if ($g.level) { $mainGemLevel = [int]$g.level }
            $supportCount = [math]::Max(0, $gems.Count - 1)
        }
    }

    [pscustomobject]@{
        class = $b.className
        ascendancy = $b.ascendClassName
        level = [int]$b.level
        stats = $stats
        slots = $slots
        config = $config
        triggerSources = @($triggerSources | Select-Object -Unique)
        hasTrigger = (($triggerSources.Count -gt 0) -or $castOnCrit)
        mainSkill = $mainSkill
        mainGemLevel = $mainGemLevel
        supportCount = $supportCount
        skillGroupCount = $skillGroupCount
        mainSocketGroup = $mainGroup
        path = $XmlPath
    }
}

function Get-SlotCandidates {
    param($Build, [string]$Slot)
    $map = @{
        "Helmet" = @("Helmet"); "Body Armour" = @("Body Armour"); "Gloves" = @("Gloves"); "Boots" = @("Boots")
        "Amulet" = @("Amulet"); "Belt" = @("Belt"); "Ring" = @("Ring 1", "Ring 2"); "Weapon" = @("Weapon 1", "Weapon 2")
        "Shield" = @("Weapon 2", "Weapon 1"); "Focus" = @("Weapon 2", "Weapon 1"); "Quiver" = @("Weapon 2", "Weapon 1")
        "Flask" = @("Flask 1", "Flask 2"); "Jewel" = @()
    }
    if ($map.ContainsKey($Slot)) { return $map[$Slot] }
    return @($Slot)
}

function Compare-Item {
    param(
        $Build,
        $Candidate
    )

    $st = $Build.stats
    $life = if ($st.ContainsKey("Life")) { $st["Life"] } else { 0 }
    $es   = if ($st.ContainsKey("EnergyShield")) { $st["EnergyShield"] } else { 0 }
    $fire = if ($st.ContainsKey("FireResist")) { $st["FireResist"] } else { 0 }
    $cold = if ($st.ContainsKey("ColdResist")) { $st["ColdResist"] } else { 0 }
    $light= if ($st.ContainsKey("LightningResist")) { $st["LightningResist"] } else { 0 }
    $chaos= if ($st.ContainsKey("ChaosResist")) { $st["ChaosResist"] } else { 0 }

    # множители: сколько в билде "накручено" сверх значений на предметах
    $esSum = 0.0; $armSum = 0.0
    # фиксированный порядок обхода: иначе сумма дробей зависит от порядка ключей
    foreach ($key in ($Build.slots.Keys | Sort-Object)) {
        $p = $Build.slots[$key]
        $esSum  += [double]$p.stats.es
        $armSum += [double]$p.stats.armour
    }
    $kES  = if ($esSum  -gt 0) { $es  / $esSum }  else { 1.0 }
    $armTotal = if ($st.ContainsKey("Armour")) { $st["Armour"] } else { 0 }
    $kArm = if ($armSum -gt 0) { $armTotal / $armSum } else { 1.0 }

    $cands = Get-SlotCandidates -Build $Build -Slot $Candidate.slot
    if (-not $cands -or $cands.Count -eq 0) { $cands = @("") }

    $best = $null
    foreach ($slotName in $cands) {
        $cur = if ($slotName -and $Build.slots.ContainsKey($slotName)) { $Build.slots[$slotName] } else { $null }
        $curLife = if ($cur) { [double]$cur.stats.life } else { 0 }
        $curES   = if ($cur) { [double]$cur.stats.es } else { 0 }
        $curFire = if ($cur) { [double]$cur.stats.fire } else { 0 }
        $curCold = if ($cur) { [double]$cur.stats.cold } else { 0 }
        $curLight= if ($cur) { [double]$cur.stats.light } else { 0 }
        $curChaos= if ($cur) { [double]$cur.stats.chaos } else { 0 }

        $dLife = [double]$Candidate.stats.life - $curLife
        $dES   = ([double]$Candidate.stats.es - $curES) * $kES
        $dFire = [double]$Candidate.stats.fire - $curFire
        $dCold = [double]$Candidate.stats.cold - $curCold
        $dLight= [double]$Candidate.stats.light - $curLight
        $dChaos= [double]$Candidate.stats.chaos - $curChaos

        $newLife = $life + $dLife
        $newES   = $es + $dES
        $rawFire = $fire + $dFire
        $rawCold = $cold + $dCold
        $rawLight= $light + $dLight
        $newChaos= $chaos + $dChaos
        # в игре кап 75%, излишек бесполезен
        $newFire = [math]::Min(75, $rawFire)
        $newCold = [math]::Min(75, $rawCold)
        $newLight= [math]::Min(75, $rawLight)
        $wasted = ($rawFire - $newFire) + ($rawCold - $newCold) + ($rawLight - $newLight)

        $score = ($newLife + $newES) - ($life + $es)
        # штрафуем потерю капов
        foreach ($pair in @(@($fire, $newFire), @($cold, $newCold), @($light, $newLight))) {
            $wasOk = $pair[0] -ge 75; $nowOk = $pair[1] -ge 75
            if ($wasOk -and -not $nowOk) { $score -= 300 }
            if (-not $wasOk -and $nowOk) { $score += 200 }
        }

        $res = [pscustomobject]@{
            slot = $slotName
            current = $cur
            dLife = $dLife; dES = $dES
            dFire = $dFire; dCold = $dCold; dLight = $dLight; dChaos = $dChaos
            newLife = $newLife; newES = $newES
            newFire = $newFire; newCold = $newCold; newLight = $newLight; newChaos = $newChaos
            wastedRes = $wasted
            score = $score
        }
        if (-not $best -or $res.score -gt $best.score) { $best = $res }
    }
    if (-not $best) { return $null }

    # ---- вердикт: нужен ли предмет этому билду ----
    $oldPool = $life + $es
    $newPool = $best.newLife + $best.newES
    $poolPct = if ($oldPool -gt 0) { (($newPool - $oldPool) / $oldPool) * 100 } else { 0 }

    $gaps = @(
        @{ n = "огонь";   gap = [math]::Max(0, 75 - $fire);  have = $fire;  item = [double]$Candidate.stats.fire },
        @{ n = "холод";   gap = [math]::Max(0, 75 - $cold);  have = $cold;  item = [double]$Candidate.stats.cold },
        @{ n = "молния";  gap = [math]::Max(0, 75 - $light); have = $light; item = [double]$Candidate.stats.light }
    )
    $gapTotal = 0.0; $coveredTotal = 0.0
    $reasons = New-Object System.Collections.ArrayList
    foreach ($gp in $gaps) {
        if ($gp.gap -le 0) { continue }
        $gapTotal += $gp.gap
        $covered = [math]::Min($gp.gap, $gp.item)
        if ($covered -le 0) { continue }
        $coveredTotal += $covered
        $left = [int]($gp.gap - $covered)
        if ($left -le 0) {
            [void]$reasons.Add("закрывает кап $($gp.n) полностью")
        } else {
            [void]$reasons.Add("добирает $($gp.n) +$([int]$covered), до капа останется $left")
        }
    }
    $coveredRatio = if ($gapTotal -gt 0) { $coveredTotal / $gapTotal } else { 0 }

    if ($poolPct -ge 0) { [void]$reasons.Add("пул +$([int]($newPool - $oldPool)) ($([math]::Round($poolPct,1))%)") }
    else { [void]$reasons.Add("пул $([int]($newPool - $oldPool)) ($([math]::Round($poolPct,1))%)") }

    if (-not $best.current) { [void]$reasons.Add("слот пустой — предмет его закроет") }
    if ($best.wastedRes -gt 0) { [void]$reasons.Add("$([int]$best.wastedRes)% резистов уйдёт в излишек") }

    $score = ($coveredRatio * 3) + ($poolPct / 5)
    if (-not $best.current -and $poolPct -gt 0) { $score += 1.5 }

    $verdict = "maybe"
    if ($score -ge 1.8) { $verdict = "yes" }
    elseif ($score -le 0.3) { $verdict = "no" }
    if ($poolPct -le -5 -and $coveredRatio -eq 0) { $verdict = "no" }

    $label = "СОМНИТЕЛЬНО"
    if ($verdict -eq "yes") { $label = "НУЖЕН" }
    elseif ($verdict -eq "no") { $label = "НЕ НУЖЕН" }

    $best | Add-Member -NotePropertyName verdict -NotePropertyValue $verdict -Force
    $best | Add-Member -NotePropertyName verdictLabel -NotePropertyValue $label -Force
    $best | Add-Member -NotePropertyName poolPct -NotePropertyValue $poolPct -Force
    $best | Add-Member -NotePropertyName reasons -NotePropertyValue @($reasons) -Force
    $best | Add-Member -NotePropertyName coveredRatio -NotePropertyValue $coveredRatio -Force

    return $best
}
