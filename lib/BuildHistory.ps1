#Requires -Version 5.1
# История загруженных билдов

function Get-HistoryFile {
    param([string]$Root)
    return (Join-Path $Root "data\builds.json")
}

function Read-BuildHistory {
    param([string]$Path)
    if (-not (Test-Path $Path)) { return @() }
    try {
        $data = Get-Content $Path -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($null -eq $data) { return @() }
        return @($data)
    } catch { return @() }
}

function Save-BuildHistory {
    param([string]$Path, $Items)
    $dir = Split-Path $Path -Parent
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    ConvertTo-Json -InputObject @($Items) -Depth 5 | Set-Content $Path -Encoding UTF8
}

function Add-BuildEntry {
    param(
        [string]$HistoryPath,
        [string]$Title,
        [string]$FilePath,
        [string]$Source = "file"
    )
    if (-not $FilePath) { return }
    $list = @(Read-BuildHistory -Path $HistoryPath)
    $list = @($list | Where-Object { $_ -and $_.path -and ($_.path -ne $FilePath) })
    $entry = [pscustomobject]@{
        title = $Title
        path = $FilePath
        source = $Source
        added = (Get-Date).ToString("s")
    }
    $list = @($entry) + $list
    if ($list.Count -gt 12) { $list = $list[0..11] }
    Save-BuildHistory -Path $HistoryPath -Items $list
}

function Clear-BuildHistory {
    param([string]$HistoryPath)
    Save-BuildHistory -Path $HistoryPath -Items @()
}
