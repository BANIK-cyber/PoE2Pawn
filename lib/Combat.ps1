#Requires -Version 5.1
# Разбор: почему умираю и почему нет урона

function New-Row {
    param([string]$t, [string]$v, [string]$d, [string]$sev = "mid")
    return [pscustomobject]@{ t = $t; v = $v; d = $d; sev = $sev }
}

function Format-Delta {
    param($Before, $After, [string]$Fmt = "{0:N0}")
    $b = [double]$Before
    if ($null -eq $After -or [double]$After -le 0) { return ($Fmt -f $b) }
    $a = [double]$After
    $pct = if ($b -gt 0) { (($a - $b) / $b) * 100 } else { 0 }
    return ("{0} → {1} ({2:+0;-0}%)" -f ($Fmt -f $b), ($Fmt -f $a), $pct)
}

function Get-CombatAnalysis {
    param($Build, $Pob, $After = $null)

    $survival = New-Object System.Collections.ArrayList
    $damage = New-Object System.Collections.ArrayList

    if ($Pob) {
        # самый слабый удар
        $hits = @(
            @{ n = "физика"; b = [double]$Pob.hitPhys; a = if ($After) { [double]$After.hitPhys } else { $null } },
            @{ n = "огонь";  b = [double]$Pob.hitFire; a = if ($After) { [double]$After.hitFire } else { $null } },
            @{ n = "холод";  b = [double]$Pob.hitCold; a = if ($After) { [double]$After.hitCold } else { $null } },
            @{ n = "молния"; b = [double]$Pob.hitLight; a = if ($After) { [double]$After.hitLight } else { $null } },
            @{ n = "хаос";   b = [double]$Pob.hitChaos; a = if ($After) { [double]$After.hitChaos } else { $null } }
        )
        $worst = $hits | Sort-Object { $_.b } | Select-Object -First 1
        if ($worst -and $worst.b -gt 0) {
            $val = if ($null -ne $worst.a -and $worst.a -gt 0) {
                Format-Delta -Before $worst.b -After $worst.a
            } else { "{0:N0}" -f $worst.b }
            $sev = if ($worst.b -lt 2000) { "high" } elseif ($worst.b -lt 3500) { "mid" } else { "ok" }
            [void]$survival.Add((New-Row "Самый слабый удар" ("{0} · {1}" -f $val, $worst.n) `
                "Удар такого типа убивает быстрее всего. Это реальная планка, а не EHP." $sev))
        }

        # резисты
        $parts = @()
        $badCount = 0
        $multBefore = 0.0
        $multAfter = 0.0
        foreach ($e in @(
            @{ n = "огонь";  b = [double]$Pob.fire;  a = if ($After) { [double]$After.fire } else { $null } },
            @{ n = "холод";  b = [double]$Pob.cold;  a = if ($After) { [double]$After.cold } else { $null } },
            @{ n = "молния"; b = [double]$Pob.light; a = if ($After) { [double]$After.light } else { $null } })) {
            if ($e.b -lt 75) {
                $badCount++
                $multBefore = [math]::Max($multBefore, (100 - $e.b) / 25.0)
                if ($null -ne $e.a -and $e.a -gt 0) {
                    $multAfter = [math]::Max($multAfter, (100 - $e.a) / 25.0)
                    $parts += ("{0} {1}→{2}%" -f $e.n, [int]$e.b, [int]$e.a)
                } else {
                    $parts += ("{0} {1}%" -f $e.n, [int]$e.b)
                }
            }
        }
        if ($parts.Count -gt 0) {
            $detail = if ($multAfter -gt 0) {
                "Сейчас урон ×{0:N1}, после предмета ×{1:N1}. Закрывается кольцами, амулетом, поясом." -f $multBefore, $multAfter
            } else {
                "Во столько раз больше урона ты получаешь. Закрывается кольцами, амулетом, поясом." -f $multBefore
            }
            [void]$survival.Add((New-Row "Резисты ниже капа" ($parts -join " · ") `
                $detail "high"))
        } else {
            [void]$survival.Add((New-Row "Резисты" "кап взят" "Все стихии на 75% — урон режется как надо." "ok"))
        }

        # блок и подавление
        $block = [double]$Pob.block
        $supp = [double]$Pob.suppress
        if ($block -eq 0 -and $supp -eq 0) {
            [void]$survival.Add((New-Row "Нет блока и подавления" "0% / 0%" `
                "Каждый удар проходит целиком. Уклонение и щит тут не заменяют блок." "mid"))
        } else {
            $bv = if ($After) { Format-Delta -Before $block -After ([double]$After.block) -Fmt "{0:N0}%" } else { "{0:N0}%" -f $block }
            [void]$survival.Add((New-Row "Блок и подавление" ("{0} / {1:N0}%" -f $bv, $supp) `
                "Часть ударов гасится до расчёта урона." "ok"))
        }

        # восстановление
        $regen = [double]$Pob.lifeRegen + [double]$Pob.esRegen
        $regenA = if ($After) { [double]$After.lifeRegen + [double]$After.esRegen } else { $null }
        $leech = [double]$Pob.leech
        if ($regen -lt 1 -and $leech -lt 1) {
            [void]$survival.Add((New-Row "Нет восстановления" "реген 0 / лич 0" `
                "После удара жизнь и щит не возвращаются. Любая затяжная драка — смерть." "high"))
        } else {
            $rv = if ($After) { Format-Delta -Before $regen -After $regenA -Fmt "{0:N1}/с" } else { "{0:N1}/с" -f $regen }
            if ($leech -gt 0) { $rv += (" · лич {0:N0}" -f $leech) }
            [void]$survival.Add((New-Row "Восстановление" $rv "Реген и/или лич работают — можно отходить и восстанавливаться." "ok"))
        }

        # мана
        $manaPerSec = [double]$Pob.manaPerSec
        $manaRegen = [double]$Pob.manaRegen
        if ($manaPerSec -gt 0 -and $manaRegen -gt 0 -and $manaPerSec -gt $manaRegen) {
            [void]$survival.Add((New-Row "Мана не успевает" ("расход {0:N0}/с · реген {1:N0}/с" -f $manaPerSec, $manaRegen) `
                "Скилл съедает ману быстрее, чем она возвращается — бой обрывается." "high"))
        } elseif ($manaPerSec -gt 0) {
            [void]$survival.Add((New-Row "Мана в норме" ("расход {0:N0}/с · реген {1:N0}/с" -f $manaPerSec, $manaRegen) `
                "Ресурса хватает на постоянный каст." "ok"))
        }

        # пул
        $pool = [double]$Pob.life + [double]$Pob.es
        $poolA = if ($After) { [double]$After.life + [double]$After.es } else { $null }
        $sev = if ($pool -lt 2500) { "high" } elseif ($pool -lt 4000) { "mid" } else { "ok" }
        [void]$survival.Add((New-Row "Пул жизни и ES" (Format-Delta -Before $pool -After $poolA) `
            "Столько урона ты впитываешь до смерти. Растёт от жизни, ES и процентов на дереве." $sev))
    }

    # ---------- урон ----------
    $lvl = [int]$Build.level
    $gem = if ($Pob -and $Pob.PSObject.Properties["gemLevel"] -and [double]$Pob.gemLevel -gt 0) {
        [int]$Pob.gemLevel
    } else { [int]$Build.mainGemLevel }
    $sup = [int]$Build.supportCount
    $skill = if ($Build.mainSkill) { $Build.mainSkill } else { "не выбран" }

    if ($gem -gt 0) {
        $sev = "ok"
        $note = "Уровень с учётом бонусов с экипировки. База — до 20."
        if ($gem -lt 15) { $sev = "high"; $note = "Это мало: уровень гема — главный множитель урона." }
        elseif ($gem -lt 20) { $sev = "mid"; $note = "Ниже базового максимума (20) — есть куда расти." }
        if ($Build.hasTrigger) { $note = "Триггерный скилл: PoB считает один каст, а не поток срабатываний." }
        [void]$damage.Add((New-Row "Основной скилл" ("$skill · $gem ур.") $note $sev))
    } else {
        [void]$damage.Add((New-Row "Основной скилл" $skill "В билде не выбрана группа скиллов — PoB считает не то." "high"))
    }

    if ($sup -lt 3) {
        [void]$damage.Add((New-Row "Поддержки" ("$sup") `
            "Мало поддержек в группе: каждая добавляет множитель. Обычно их 4–5." "high"))
    } elseif ($sup -lt 4) {
        [void]$damage.Add((New-Row "Поддержки" ("$sup") `
            "Это минимум. Четвёртая и пятая поддержки обычно дают больше, чем любой мод на шмоте." "mid"))
    } else {
        [void]$damage.Add((New-Row "Поддержки" ("$sup") "Группа укомплектована." "ok"))
    }

    if ($Pob) {
        $full = if ($Pob.PSObject.Properties["full"]) { [double]$Pob.full } else { 0 }
        $dps = [double]$Pob.dps + [double]$Pob.dot
        $shown = if ($full -gt 0) { $full } else { $dps }
        $dotShare = if ($dps -gt 0) { [double]$Pob.dot / $dps * 100 } else { 0 }
        $kind = if ($dotShare -ge 95) { "только урон по времени" } elseif ($dotShare -le 5) { "только удар" } else { "удар + урон по времени" }
        $label = if ($full -gt 0) { "Full DPS" } else { "DPS" }
        if ($Build.hasTrigger) { $label = "за каст" }
        [void]$damage.Add((New-Row "Урон" ("{0:N0} {1} · {2}" -f $shown, $label, $kind) `
            $(if ($Build.hasTrigger) { "Столько PoB даёт за одно срабатывание основного скилла." }
              elseif ($full -gt 0) { "Суммарный урон всех скиллов с «Include in Full DPS»." }
              else { "Считает движок PoB для основного скилла." }) "ok"))

        if ($full -le 0 -and [int]$Build.skillGroupCount -ge 3 -and -not $Build.hasTrigger) {
            [void]$damage.Add((New-Row "Full DPS выключен" ("групп: $($Build.skillGroupCount)") `
                "У тебя несколько групп скиллов, но ни одна не отмечена Include in Full DPS — суммарный урон не считается." "mid"))
        }

        # урон по группам скиллов — видно, что реально даёт урон
        $groups = $null
        if ($Pob.PSObject.Properties["groups"]) { $groups = $Pob.groups }
        if ($groups -and $groups.Count -ge 2) {
            $top = @($groups | Sort-Object { [double]$_[1] } -Descending | Select-Object -First 2)
            $txt = ($top | ForEach-Object {
                $v = [double]$_[1]
                $vv = if ($v -ge 1000) { "{0:N1}k" -f ($v / 1000) } else { "{0:N0}" -f $v }
                "{0} {1}" -f $_[0], $vv
            }) -join " · "
            if ($txt.Length -gt 46) { $txt = $txt.Substring(0, 45) + "…" }
            [void]$damage.Add((New-Row "Урон по группам" $txt `
                "PoB посчитал каждую группу скиллов отдельно. Смотри, что реально бьёт." "ok"))

            # оценка суммарного урона
            $main = "$skill"
            $baseSum = 0.0
            $trigHit = 0.0
            $trigCd = 0.0
            $bestMatch = $null
            foreach ($g in $groups) {
                $label = [string]$g[0]
                $gdps = [double]$g[1]
                $ghit = [double]$g[2]
                $gcd = if ($g.Count -ge 5) { [double]$g[4] } else { 0.0 }
                if ($main -and $label -like "*$main*") {
                    # берём самую сильную группу с этим скиллом — это и есть триггер
                    if (-not $bestMatch -or $gdps -gt [double]$bestMatch[1]) { $bestMatch = $g }
                } else {
                    $baseSum += $gdps
                }
            }
            if ($bestMatch) {
                $trigHit = [double]$bestMatch[2]
                if ($bestMatch.Count -ge 5) { $trigCd = [double]$bestMatch[4] }
            }
            $fmtK = {
                param([double]$v)
                if ($v -ge 1000) { return ("{0:N0}k" -f ($v / 1000)) }
                return ("{0:N0}" -f $v)
            }
            if ($Build.hasTrigger -and $trigHit -gt 0) {
                $tMin = 1.0; $tMax = 3.0
                try {
                    if ($script:cfg -and $script:cfg.PSObject.Properties["triggerMin"]) { $tMin = [double]$script:cfg.triggerMin }
                    if ($script:cfg -and $script:cfg.PSObject.Properties["triggerMax"]) { $tMax = [double]$script:cfg.triggerMax }
                } catch { }
                if ($trigCd -gt 0) {
                    $cdCap = 1.0 / $trigCd
                    if ($tMax -gt $cdCap) { $tMax = $cdCap }
                    if ($tMin -gt $tMax) { $tMin = $tMax }
                }
                if ($tMax -lt $tMin) { $tMax = $tMin }
                $lo = $baseSum + $trigHit * $tMin
                $hi = $baseSum + $trigHit * $tMax
                $src = if ($Build.triggerSources -and $Build.triggerSources.Count -gt 0) { ($Build.triggerSources -join ", ") } else { "триггер" }
                [void]$damage.Add((New-Row "Урон (оценка)" ("≈ {0}–{1}" -f (& $fmtK $lo), (& $fmtK $hi)) `
                    ("Сумма групп {0} + {1} за срабатывание, {2:N1}–{3:N1} раза в секунду (от: {4}). Оценка, не расчёт PoB." -f (& $fmtK $baseSum), (& $fmtK $trigHit), $tMin, $tMax, $src) "ok"))
            } else {
                [void]$damage.Add((New-Row "Урон (сумма групп)" ("≈ {0}" -f (& $fmtK $baseSum)) `
                    "Все группы скиллов вместе, как если бы работали одновременно." "ok"))
            }
        }

        # конфиг PoB: сколько условий включено
        $cfgTrue = 0
        if ($Build.config) {
            foreach ($k in $Build.config.Keys) {
                if ("$($Build.config[$k])" -eq "true") { $cfgTrue++ }
            }
        }
        if ($cfgTrue -eq 0) {
            [void]$damage.Add((New-Row "Конфиг PoB" "0 условий" `
                "PoB считает только включённое. Заряды и состояния врага не отмечены — DPS может быть занижен." "mid"))
        } else {
            [void]$damage.Add((New-Row "Конфиг PoB" "$cfgTrue вкл." `
                "Столько условий включено в расчёте. Если в игре есть ещё — отметь в PoB." "ok"))
        }

        $crit = if ($Build.stats.ContainsKey("CritChance")) { [double]$Build.stats["CritChance"] } else { 0 }
        if ($dotShare -ge 80 -and $crit -gt 20) {
            [void]$damage.Add((New-Row "Крит при DoT" ("{0:N0}%" -f $crit) `
                "Урон по времени не критует: эти вложения в крит не работают." "mid"))
        }

        # очки в крит на дереве
        $totalNodes = if ($Pob.PSObject.Properties["totalNodes"]) { [double]$Pob.totalNodes } else { 0 }
        $critNodes = if ($Pob.PSObject.Properties["critNodes"]) { [double]$Pob.critNodes } else { 0 }
        $dotNodes = if ($Pob.PSObject.Properties["dotNodes"]) { [double]$Pob.dotNodes } else { 0 }
        if ($totalNodes -gt 0 -and $critNodes -gt 0) {
            $share = $critNodes / $totalNodes * 100
            $sev = "ok"
            $note = "Узлы крита на дереве. Для билда на удары это нормальные вложения."
            if ($dotShare -ge 80 -and $share -ge 12) {
                $sev = "high"
                $note = "Это $([int]$critNodes) узлов из $([int]$totalNodes). При DoT они не работают — очки можно переложить в DoT-множитель."
            } elseif ($dotShare -ge 80) {
                $sev = "mid"
                $note = "Немного, но для DoT-билда эти узлы всё равно бесполезны."
            }
            $val = "$([int]$critNodes) крит"
            if ($dotNodes -gt 0) { $val += " · $([int]$dotNodes) DoT" }
            $val += " из $([int]$totalNodes)"
            [void]$damage.Add((New-Row "Дерево: крит и DoT" $val $note $sev))
        } elseif ($totalNodes -gt 0 -and $dotNodes -gt 0) {
            $dotNote = if ($dotShare -ge 80) { "Работают на твой урон по времени." } else { "Для билда на удары почти не работают." }
            $dotSev = if ($dotShare -ge 80) { "ok" } else { "mid" }
            [void]$damage.Add((New-Row "Узлы DoT и хаоса" ("$([int]$dotNodes) из $([int]$totalNodes)") $dotNote $dotSev))
        }
    }

    if ($Build.slots -and -not $Build.slots.ContainsKey("Body Armour")) {
        [void]$survival.Add((New-Row "Пустой слот тела" "—" "Самый дешёвый прирост живучести: доспех с жизнью или ES." "mid"))
    }

    [pscustomobject]@{
        survival = @($survival)
        damage = @($damage)
    }
}
