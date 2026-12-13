#Requires -Version 5.1
# Ставит бэкап в GitHub на расписание (каждые 30 минут). Ветка auto-backup, не main.

$root = Split-Path $PSScriptRoot -Parent
$script = Join-Path $PSScriptRoot "backup.ps1"
$taskName = "PoE2Pawn backup"

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" `
    -WorkingDirectory $root

$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) `
    -RepetitionInterval (New-TimeSpan -Minutes 30)

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
    -Settings $settings -Description "Бэкап PoE2Pawn в GitHub (коммит + push)" -Force | Out-Null

Write-Output "задача установлена: $taskName (каждые 30 минут, ветка auto-backup)"
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State | Format-Table -AutoSize
