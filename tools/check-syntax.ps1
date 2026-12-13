#Requires -Version 5.1
$root = Split-Path $PSScriptRoot -Parent
$files = Get-ChildItem $root -Recurse -Filter *.ps1 | Where-Object { $_.FullName -notlike "*tools\check-syntax.ps1" }
$bad = 0
foreach ($f in $files) {
    $errs = $null
    [System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$null, [ref]$errs) | Out-Null
    if ($errs -and $errs.Count -gt 0) {
        $bad++
        "$($f.Name):"
        $errs | Select-Object -First 3 | ForEach-Object { "  line $($_.Extent.StartLineNumber): $($_.Message)" }
    }
}
if ($bad -eq 0) { "SYNTAX OK ($($files.Count) files)" }
