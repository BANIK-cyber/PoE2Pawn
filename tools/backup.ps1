#Requires -Version 5.1
# Бэкап PoE2Pawn в GitHub БЕЗ коммитов в основную ветку.
#
# Как работает: снимает текущее состояние файлов в отдельный коммит через
# git write-tree / commit-tree и пушит его в ветку auto-backup. Рабочая ветка
# (main) не трогается — в неё попадает только проверенный код, вручную.
#
# Запуск: вручную или по расписанию (tools\install-backup-task.ps1).

$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$branch = "auto-backup"

if (-not (Test-Path (Join-Path $root ".git"))) {
    Write-Output "$(Get-Date -Format 'HH:mm:ss') это не git-репозиторий: $root"
    exit 1
}
if (-not (git remote)) {
    Write-Output "$(Get-Date -Format 'HH:mm:ss') нет remote — сначала создай репозиторий на GitHub"
    exit 1
}

# фиксируем рабочее дерево в индексе (без коммита в текущую ветку)
git add -A 2>$null | Out-Null
$tree = (git write-tree).Trim()
if (-not $tree) {
    Write-Output "$(Get-Date -Format 'HH:mm:ss') не удалось взять дерево файлов"
    exit 1
}

# предыдущий снапшот из ветки бэкапа
$parent = $null
git fetch origin $branch --quiet 2>$null
$parent = (git rev-parse --verify --quiet "refs/remotes/origin/$branch") 2>$null
if ($parent) { $parent = $parent.Trim() }

if ($parent) {
    $parentTree = (git rev-parse "$parent^{tree}").Trim()
    if ($parentTree -eq $tree) {
        Write-Output "$(Get-Date -Format 'HH:mm:ss') изменений с прошлого снапшота нет"
        exit 0
    }
}

$msg = "автобэкап $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
if ($parent) {
    $commit = (git commit-tree $tree -p $parent -m $msg).Trim()
} else {
    $commit = (git commit-tree $tree -m $msg).Trim()
}

# отправляем снапшот в ветку бэкапа, основная ветка не меняется
git push --quiet origin "$($commit):refs/heads/$branch" 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-Output "$(Get-Date -Format 'HH:mm:ss') снапшот ${commit}: $branch"
} else {
    Write-Output "$(Get-Date -Format 'HH:mm:ss') push не прошёл (проверь авторизацию gh)"
    exit 1
}
