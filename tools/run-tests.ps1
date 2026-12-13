#Requires -Version 5.1
$root = Split-Path $PSScriptRoot -Parent
Import-Module Pester -RequiredVersion 3.4.0 -ErrorAction SilentlyContinue
$results = Invoke-Pester -Path (Join-Path $PSScriptRoot "tests") -PassThru -Quiet
"всего: $($results.TotalCount) / прошло: $($results.PassedCount) / упало: $($results.FailedCount)"
foreach ($t in $results.TestResult) {
    if (-not $t.Passed) { "  FAIL: $($t.Name) — $($t.FailureMessage)" }
}
if ($results.FailedCount -gt 0) { exit 1 }
