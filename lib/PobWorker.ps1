#Requires -Version 5.1
# Постоянный процесс расчёта PoB (чтобы не поднимать движок на каждый предмет)

$script:PobWorker = $null
$script:PobWorkerReady = $false

function Write-PoeLog {
    param([string]$Message)
    try {
        $logPath = Join-Path (Join-Path (Split-Path $PSScriptRoot -Parent) "data") "poe.log"
        "[{0}] [ps] {1}" -f (Get-Date).ToString("HH:mm:ss"), $Message |
            Add-Content -Path $logPath -Encoding UTF8
    } catch { }
}

function Rotate-PoeLog {
    try {
        $logPath = Join-Path (Join-Path (Split-Path $PSScriptRoot -Parent) "data") "poe.log"
        if (Test-Path $logPath) {
            if ((Get-Item $logPath).Length -gt 1MB) {
                $old = "$logPath.1"
                if (Test-Path $old) { Remove-Item $old -Force -ErrorAction SilentlyContinue }
                Move-Item $logPath $old -Force
            }
        }
    } catch { }
}

function Start-PobWorker {
    param([string]$PythonPath, [string]$WorkerScript)

    if ($script:PobWorker -and -not $script:PobWorker.HasExited) { return $true }
    if (-not (Test-Path $PythonPath) -or -not (Test-Path $WorkerScript)) { return $false }

    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $PythonPath
        $psi.Arguments = '"' + $WorkerScript + '"'
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $psi.RedirectStandardInput = $true
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
        $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
        $psi.WorkingDirectory = Split-Path $WorkerScript -Parent

        $proc = [System.Diagnostics.Process]::Start($psi)
        $script:PobWorker = $proc
        $script:PobWorkerReady = $false
        return $true
    } catch {
        Write-PoeLog "start worker failed: $($_.Exception.Message)"
        $script:PobWorker = $null
        return $false
    }
}

function Stop-PobWorker {
    if ($script:PobWorker) {
        try {
            $script:PobWorker.StandardInput.WriteLine('{"cmd":"quit"}')
            $script:PobWorker.StandardInput.Flush()
            Start-Sleep -Milliseconds 200
            if (-not $script:PobWorker.HasExited) { $script:PobWorker.Kill() }
        } catch { }
        $script:PobWorker = $null
    }
}

function Invoke-PobWorker {
    param(
        [string]$BuildPath,
        [string]$ItemText,
        [string[]]$PobSlots,
        $Applied = @(),
        [int]$TimeoutMs = 20000
    )
    if (-not $script:PobWorker -or $script:PobWorker.HasExited) { return $null }

    $payload = @{
        build = $BuildPath
        item = $ItemText
        slots = @($PobSlots)
        applied = @($Applied)
    } | ConvertTo-Json -Compress -Depth 5
    try {
        $stdin = $script:PobWorker.StandardInput
        $stdin.WriteLine($payload)
        $stdin.Flush()

        $deadline = (Get-Date).AddMilliseconds($TimeoutMs)
        while ((Get-Date) -lt $deadline) {
            $task = $script:PobWorker.StandardOutput.ReadLineAsync()
            $left = [int]($deadline - (Get-Date)).TotalMilliseconds
            if ($left -lt 100) { $left = 100 }
            if (-not $task.Wait($left)) { return $null }
            $line = $task.Result
            if ($null -eq $line) {
                $code = "?"
                try { if ($script:PobWorker.HasExited) { $code = $script:PobWorker.ExitCode } } catch { }
                Write-PoeLog "worker closed stdout (exited code: $code)"
                return $null
            }
            if ($line -like '*"ready"*') { continue }
            if ($line -like '{"ok"*') { return ($line | ConvertFrom-Json) }
        }
        return $null
    } catch {
        Write-PoeLog "worker request error: $($_.Exception.Message)"
        return $null
    }
}

function Invoke-PobTreeMeasure {
    param(
        [string]$BuildPath,
        [int]$Depth = 2,
        [int]$Limit = 40,
        $Applied = @(),
        [int]$TimeoutMs = 90000
    )
    if (-not $script:PobWorker -or $script:PobWorker.HasExited) { return $null }
    $payload = @{ build = $BuildPath; tree = $true; depth = $Depth; limit = $Limit; applied = @($Applied) } |
        ConvertTo-Json -Compress -Depth 4
    try {
        $stdin = $script:PobWorker.StandardInput
        $stdin.WriteLine($payload)
        $stdin.Flush()
        $deadline = (Get-Date).AddMilliseconds($TimeoutMs)
        while ((Get-Date) -lt $deadline) {
            $task = $script:PobWorker.StandardOutput.ReadLineAsync()
            $left = [int]($deadline - (Get-Date)).TotalMilliseconds
            if ($left -lt 100) { $left = 100 }
            if (-not $task.Wait($left)) { return $null }
            $line = $task.Result
            if ($null -eq $line) { return $null }
            if ($line -like '{"ok"*') { return ($line | ConvertFrom-Json) }
        }
        return $null
    } catch {
        Write-PoeLog "tree request error: $($_.Exception.Message)"
        return $null
    }
}
