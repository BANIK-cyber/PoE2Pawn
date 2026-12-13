#Requires -Version 5.1
# Ставит бэкап в GitHub на расписание (каждый час). Запуск от текущего пользователя.

$root = Split-Path $PSScriptRoot -Parent
$script = Join-Path $PSScriptRoot "backup.ps1"
$taskName = "PoE2Pawn backup"

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" `
    -WorkingDirectory $root

$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) `
    -RepetitionInterval (New-TimeSpan -Hours 1)

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
    -Settings $settings -Description "Бэкап PoE2Pawn в GitHub (коммит + push)" -Force | Out-Null

Write-Output "задача установлена: $taskName (каждый час)"
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State | Format-Table -AutoSize
