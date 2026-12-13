#Requires -Version 5.1
# План развития: измеряем, что даст каждое изменение (через PoB)

function Get-DevCandidates {
    param($Build)
    $list = @()
    $ru = @{ "Ring 1" = "кольцо 1"; "Ring 2" = "кольцо 2"; "Amulet" = "амулет" }
    foreach ($slot in @("Ring 1", "Ring 2", "Amulet")) {
        if (-not $Build.slots.ContainsKey($slot)) { continue }
        $list += [pscustomobject]@{
            kind = "mod"; slot = $slot
            mod = "30% increased Critical Damage Bonus"
            label = "$($ru[$slot]) · крит-множитель +30%"
            name = "крит-множитель +30%"; slotRu = $ru[$slot]
            stat = "#% increased Critical Damage Bonus"
            min = 25
        }
        $list += [pscustomobject]@{
            kind = "mod"; slot = $slot
            mod = "40% increased Lightning Damage"
            label = "$($ru[$slot]) · +40% к урону молнии"
            name = "+40% к урону молнии"; slotRu = $ru[$slot]
            stat = "#% increased Lightning Damage"
            min = 35
        }
    }
    if ($Build.slots.ContainsKey("Amulet")) {
        $list += [pscustomobject]@{
            kind = "mod"; slot = "Amulet"
            mod = "+1 to Level of all Lightning Skills"
            label = "амулет · +1 к уровню камней молнии"
            name = "+1 к уровню камней молнии"; slotRu = "амулет"
            stat = "# to Level of all Lightning Skills"
            min = 1
        }
    }
    $list += [pscustomobject]@{ kind = "gem"; slot = ""; mod = ""; label = "уровень основного гема +1"; stat = "" }
    return $list
}

function Get-ItemWithMod {
    param($Item, [string]$Mod)
    if (-not $Item -or -not $Item.pobText) { return $null }
    $text = $Item.pobText.TrimEnd()
    return ($text + "`n" + $Mod)
}

$script:GemMap = $null

function Get-GemMap {
    param([string]$Path)
    if ($script:GemMap) { return $script:GemMap }
    $map = @{}
    if (Test-Path $Path) {
        try {
            $json = Get-Content $Path -Raw -Encoding UTF8 | ConvertFrom-Json
            foreach ($p in $json.PSObject.Properties) { $map[$p.Name] = $p.Value }
        } catch { }
    }
    $script:GemMap = $map
    return $map
}

function Get-SupportCandidates {
    param($Build, [string]$GemsPath)
    $map = Get-GemMap -Path $GemsPath
    if ($map.Count -eq 0) { return @() }

    # что уже стоит в основной группе — не предлагаем
    $used = @{}
    try {
        $doc = New-Object System.Xml.XmlDocument
        $doc.Load($Build.path)
        $skills = $doc.SelectNodes("//Skills/SkillSet/Skill")
        $group = [int]$Build.mainSocketGroup
        if ($group -ge 1 -and $group -le $skills.Count) {
            foreach ($g in $skills[$group - 1].SelectNodes("Gem")) {
                $used[$g.GetAttribute("nameSpec")] = $true
            }
        }
    } catch { }

    # теги основного скилла: по ним подбираем «смысловые» поддержки
    $skillTags = @{}
    $sk = if ($Build.mainSkill) { $map[$Build.mainSkill] } else { $null }
    if ($sk -and $sk.tags) { foreach ($t in $sk.tags) { $skillTags["$t"] = 1 } }

    $interest = @("lightning", "spell", "projectile", "area", "critical", "damage", "elemental", "penetration", "duration")

    $scored = @()
    foreach ($name in $map.Keys) {
        $info = $map[$name]
        if (-not $info -or $info.kind -ne "support") { continue }
        if ($used.ContainsKey($name)) { continue }
        $tags = @($info.tags)
        $score = 0.0
        foreach ($t in $tags) {
            if ($skillTags.ContainsKey("$t")) { $score += 2 }
            elseif ($interest -contains "$t") { $score += 1 }
        }
        if ($score -gt 0) { $scored += [pscustomobject]@{ name = $name; info = $info; score = $score } }
    }
    # сначала проверенные «сильные» поддержки, потом добор по тегам
    $curated = @("Concentrated Area", "Lightning Penetration", "Controlled Destruction",
        "Elemental Focus", "Unleash", "Chain II", "Pierce III")
    $out = @()
    foreach ($name in $curated) {
        $info = $map[$name]
        if (-not $info -or $info.kind -ne "support") { continue }
        if ($used.ContainsKey($name)) { continue }
        $out += [pscustomobject]@{ name = $name; info = $info; score = 99 }
    }
    foreach ($s in ($scored | Sort-Object -Property score -Descending)) {
        if ($out.Count -ge 6) { break }
        if (@($out | Where-Object { $_.name -eq $s.name }).Count -gt 0) { continue }
        $out += $s
    }
    return $out
}

function Invoke-DevMeasure {
    param($Build, $BasePob, [string]$BuildFile, [scriptblock]$WorkerCall, [string]$GemsPath)

    if (-not $BasePob) { return @() }
    $baseDps = [double]$BasePob.dps + [double]$BasePob.dot
    $baseEhp = [double]$BasePob.ehp
    if ($baseDps -le 0) { return @() }

    $agg = @{}
    $order = New-Object System.Collections.ArrayList
    foreach ($opt in (Get-DevCandidates -Build $Build)) {
        if ($opt.kind -eq "mod") {
            $item = $Build.slots[$opt.slot]
            $text = Get-ItemWithMod -Item $item -Mod $opt.mod
            if (-not $text) { continue }
            $raw = & $WorkerCall $BuildFile $text @($opt.slot)
            if (-not $raw -or -not $raw.ok) { continue }
            $best = Select-PobBest -Data $raw
            if (-not $best) { continue }
            $dpsPct = (($best.new.dps + $best.new.dot) - $baseDps) / $baseDps * 100
            $ehpPct = if ($baseEhp -gt 0) { ($best.new.ehp - $baseEhp) / $baseEhp * 100 } else { 0 }
            if (-not $agg.ContainsKey($opt.name)) {
                $agg[$opt.name] = [pscustomobject]@{
                    name = $opt.name; slots = @(); dps = $dpsPct; ehp = $ehpPct
                    stat = $opt.stat; min = $opt.min; kind = $opt.kind; label = $opt.label
                    cat = if ($opt.slot -eq "Amulet") { "accessory.amulet" } else { "accessory.ring" }
                }
                [void]$order.Add($opt.name)
            }
            $agg[$opt.name].slots += $opt.slotRu
        }
    }

    # уровень гема: правим XML и считаем заново
    try {
        $tmp = Join-Path $env:TEMP ("pawn_lvl_" + [guid]::NewGuid().ToString("N") + ".xml")
        $doc = New-Object System.Xml.XmlDocument
        $doc.Load($BuildFile)
        $skills = $doc.SelectNodes("//Skills/SkillSet/Skill")
        $group = [int]$Build.mainSocketGroup
        $changed = $false
        if ($group -ge 1 -and $group -le $skills.Count) {
            $gems = $skills[$group - 1].SelectNodes("Gem")
            if ($gems.Count -gt 0) {
                $gem = $gems[0]
                $lvl = [int]$gem.GetAttribute("level")
                if ($lvl -gt 0) {
                    $gem.SetAttribute("level", [string]($lvl + 1))
                    $changed = $true
                }
            }
        }
        if ($changed) {
            $doc.Save($tmp)
            $raw = & $WorkerCall $tmp ""
            if ($raw -and $raw.ok -and $raw.base) {
                $d2 = [double]$raw.base.dps + [double]$raw.base.dot
                $e2 = [double]$raw.base.ehp
                $agg["уровень основного гема +1"] = [pscustomobject]@{
                    name = "уровень основного гема +1"
                    slots = @()
                    dps = ($d2 - $baseDps) / $baseDps * 100
                    ehp = if ($baseEhp -gt 0) { ($e2 - $baseEhp) / $baseEhp * 100 } else { 0 }
                    stat = ""; kind = "gem"; label = "уровень основного гема +1"
                }
                [void]$order.Add("уровень основного гема +1")
            }
        }
        Remove-Item $tmp -Force -ErrorAction SilentlyContinue
    } catch { }

    # замена поддержки: перебираем каждую позицию в группе
    try {
        $cands = @(Get-SupportCandidates -Build ([pscustomobject]@{
            path = $BuildFile; mainSocketGroup = $Build.mainSocketGroup; mainSkill = $Build.mainSkill
        }) -GemsPath $GemsPath | Select-Object -First 2)

        $docBase = New-Object System.Xml.XmlDocument
        $docBase.Load($BuildFile)
        $skBase = $docBase.SelectNodes("//Skills/SkillSet/Skill")
        $gi = [int]$Build.mainSocketGroup
        $supportNames = @()
        if ($gi -ge 1 -and $gi -le $skBase.Count) {
            $gb = $skBase[$gi - 1].SelectNodes("Gem")
            for ($i = 1; $i -lt $gb.Count; $i++) { $supportNames += $gb[$i].GetAttribute("nameSpec") }
        }

        # все позиции, но по два самых сильных кандидата — так ловим «виновника»
        $positions = @()
        if ($supportNames.Count -ge 1) { $positions = @(0..($supportNames.Count - 1)) }
        $runs = 0
        foreach ($pos in $positions) {
            if ($supportNames.Count -eq 0) { break }
            foreach ($cand in $cands) {
                if ($runs -ge 8) { break }
                $oldName = $supportNames[$pos]
                if (-not $oldName) { continue }
                $tmp2 = Join-Path $env:TEMP ("pawn_sup_" + [guid]::NewGuid().ToString("N") + ".xml")
                $doc2 = New-Object System.Xml.XmlDocument
                $doc2.Load($BuildFile)
                $sk = $doc2.SelectNodes("//Skills/SkillSet/Skill")
                $gems = $sk[$gi - 1].SelectNodes("Gem")
                if ($gems.Count -le ($pos + 1)) { break }
                $node = $gems[$pos + 1]
                $node.SetAttribute("nameSpec", $cand.name)
                $node.SetAttribute("gemId", [string]$cand.info.gemId)
                $node.SetAttribute("skillId", [string]$cand.info.skillId)
                $node.SetAttribute("variantId", [string]$cand.info.variant)
                $doc2.Save($tmp2)
                $raw2 = & $WorkerCall $tmp2 ""
                Remove-Item $tmp2 -Force -ErrorAction SilentlyContinue
                $runs++
                if (-not $raw2 -or -not $raw2.ok -or -not $raw2.base) { continue }
                $d3 = [double]$raw2.base.dps + [double]$raw2.base.dot
                if ($d3 -le 1) { continue }
                $key = "$oldName → $($cand.name)"
                $dPct = ($d3 - $baseDps) / $baseDps * 100
                if ([math]::Abs($dPct) -lt 0.1) { continue }
                $agg[$key] = [pscustomobject]@{
                    name = $key; slots = @()
                    dps = $dPct
                    ehp = 0; stat = ""; min = 0
                    kind = "support"; label = ""; cat = $null
                }
                [void]$order.Add($key)
            }
            if ($runs -ge 8) { break }
        }
    } catch { }

    # собираем строки: одинаковый мод на разных слотах -> одна строка
    $rows = @()
    foreach ($name in $order) {
        $a = $agg[$name]
        if (-not $a) { continue }
        $label = if ($a.slots.Count -gt 0) { "$(($a.slots | Select-Object -Unique) -join ', ') · $($a.name)" } else { $a.name }
        $rows += [pscustomobject]@{
            label = $label; dps = $a.dps; ehp = $a.ehp
            stat = $a.stat; min = $a.min; cat = $a.cat; kind = $a.kind
        }
    }
    # второй ключ — подпись: иначе при равном dps порядок недетерминирован
    return @($rows | Sort-Object -Property @{ Expression = { [double]$_.dps }; Descending = $true }, @{ Expression = { $_.label } })
}
