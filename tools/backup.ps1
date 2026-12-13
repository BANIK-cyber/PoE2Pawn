#Requires -Version 5.1
# Бэкап PoE2Pawn в GitHub: коммит + push.
# Запускается вручную или по расписанию (см. tools\install-backup-task.ps1).

$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

if (-not (Test-Path (Join-Path $root ".git"))) {
    Write-Output "$(Get-Date -Format 'HH:mm:ss') это не git-репозиторий: $root"
    exit 1
}

$remote = (& git remote) 2>$null
if (-not $remote) {
    Write-Output "$(Get-Date -Format 'HH:mm:ss') нет remote — сначала создай репозиторий на GitHub"
    exit 1
}

$changed = (& git status --porcelain) 2>$null
if ($changed) {
    & git add -A | Out-Null
    $msg = "бэкап $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
    & git commit -m $msg | Out-Null
    Write-Output "$(Get-Date -Format 'HH:mm:ss') коммит: $msg"
} else {
    Write-Output "$(Get-Date -Format 'HH:mm:ss') изменений нет"
}

& git push origin HEAD 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-Output "$(Get-Date -Format 'HH:mm:ss') запушено в GitHub"
} else {
    Write-Output "$(Get-Date -Format 'HH:mm:ss') push не прошёл (проверь авторизацию gh)"
    exit 1
}
