#Requires -Version 5.1
# Мост к headless-расчёту Path of Building

$script:PobSlotMap = @{
    "Helmet" = @("Helmet"); "Body Armour" = @("Body Armour"); "Gloves" = @("Gloves"); "Boots" = @("Boots")
    "Amulet" = @("Amulet"); "Belt" = @("Belt")
    "Ring" = @("Ring 1", "Ring 2")
    "Weapon" = @("Weapon 1", "Weapon 2")
    "Shield" = @("Weapon 2"); "Focus" = @("Weapon 2"); "Quiver" = @("Weapon 2")
    "Flask" = @("Flask 1", "Flask 2"); "Charm" = @("Charm 1")
}

function Get-PobSlotNames {
    param([string]$Slot)
    if ($script:PobSlotMap.ContainsKey($Slot)) { return $script:PobSlotMap[$Slot] }
    return $null
}

function Get-CalcDps {
    param($Calc)
    if (-not $Calc) { return 0.0 }
    return [double]$Calc.dps + [double]$Calc.dot
}

function Select-PobBest {
    param($Data)
    if (-not $Data -or -not $Data.base) { return $null }
    $bd = Get-CalcDps -Calc $Data.base
    $be = [double]$Data.base.ehp
    $best = $null
    $bestScore = [double]::NegativeInfinity
    foreach ($prop in $Data.new.PSObject.Properties) {
        $n = $prop.Value
        $nd = Get-CalcDps -Calc $n
        $ne = [double]$n.ehp
        $dpsPct = if ($bd -gt 0) { (($nd - $bd) / $bd) * 100 } else { 0 }
        $ehpPct = if ($be -gt 0) { (($ne - $be) / $be) * 100 } else { 0 }
        $caps = 0
        foreach ($pair in @(@($Data.base.fire, $n.fire), @($Data.base.cold, $n.cold), @($Data.base.light, $n.light))) {
            if ($pair[0] -lt 75 -and $pair[1] -ge 75) { $caps++ }
        }
        $score = 2 * [math]::Max(-100, [math]::Min(100, $dpsPct)) + [math]::Max(-100, [math]::Min(100, $ehpPct)) + 15 * $caps
        if ($score -gt $bestScore) {
            $bestScore = $score
            $best = [pscustomobject]@{
                slot = $prop.Name
                base = $Data.base
                new = $n
                dpsPct = $dpsPct
                ehpPct = $ehpPct
                capsClosed = $caps
                ms = $Data.ms
            }
        }
    }
    return $best
}

function Invoke-PobCalc {
    param(
        [string]$BuildPath,
        [string]$ItemText,
        [string[]]$PobSlots,
        [string]$PythonPath,
        [string]$ScriptPath
    )
    if (-not $PobSlots -or $PobSlots.Count -eq 0) { return $null }
    if (-not (Test-Path $PythonPath)) { return [pscustomobject]@{ ok = $false; error = "python не найден" } }
    if (-not (Test-Path $ScriptPath)) { return [pscustomobject]@{ ok = $false; error = "pob_calc.py не найден" } }

    $tmp = Join-Path $env:TEMP ("pawn_item_" + [guid]::NewGuid().ToString("N") + ".txt")
    try {
        [System.IO.File]::WriteAllText($tmp, $ItemText, (New-Object System.Text.UTF8Encoding($false)))
        $argv = @($ScriptPath, "--build", $BuildPath, "--item-file", $tmp)
        foreach ($s in $PobSlots) { $argv += @("--slot", $s) }
        $errFile = Join-Path $env:TEMP ("pawn_err_" + [guid]::NewGuid().ToString("N") + ".txt")
        $raw = & $PythonPath @argv 2>$errFile
        if (Test-Path $errFile) {
            $errText = Get-Content $errFile -Raw -ErrorAction SilentlyContinue
            if ($errText -and $errText.Trim()) {
                try {
                    $logPath = Join-Path (Join-Path (Split-Path $PSScriptRoot -Parent) "data") "poe.log"
                    "[{0}] [one-shot] {1}" -f (Get-Date).ToString("HH:mm:ss"), $errText.Trim() |
                        Add-Content -Path $logPath -Encoding UTF8
                } catch { }
            }
            Remove-Item $errFile -Force -ErrorAction SilentlyContinue
        }
        $line = @($raw | Where-Object { $_ -like '{"base"*' }) | Select-Object -Last 1
        if (-not $line) { return [pscustomobject]@{ ok = $false; error = "PoB не вернул результат" } }
        $data = $line | ConvertFrom-Json
        $best = Select-PobBest -Data $data
        if (-not $best) { return [pscustomobject]@{ ok = $false; error = "нет результатов по слотам" } }
        return [pscustomobject]@{ ok = $true; best = $best }
    } catch {
        return [pscustomobject]@{ ok = $false; error = $_.Exception.Message }
    } finally {
        Remove-Item $tmp -Force -ErrorAction SilentlyContinue
    }
}
