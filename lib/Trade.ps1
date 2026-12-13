#Requires -Version 5.1
# Ссылка на поиск по трейду для строки плана закупки

$script:TradeStatsMap = $null

function Get-TradeStatsMap {
    param([string]$Path)
    if ($script:TradeStatsMap) { return $script:TradeStatsMap }
    if (-not (Test-Path $Path)) { return @{} }
    $json = Get-Content $Path -Raw -Encoding UTF8 | ConvertFrom-Json
    $map = @{}
    foreach ($p in $json.stats.PSObject.Properties) { $map[$p.Name] = $p.Value }
    $script:TradeStatsMap = $map
    return $map
}

function New-TradeQueryJson {
    param(
        $Row,
        [string]$StatsPath,
        [string]$Status = "online"
    )
    if (-not $Row -or -not $Row.cat -or -not $Row.stats -or @($Row.stats).Count -eq 0) { return $null }
    $map = Get-TradeStatsMap -Path $StatsPath

    $filters = @()
    foreach ($s in @($Row.stats)) {
        $id = $map[$s.text]
        if (-not $id) { continue }
        $filters += [pscustomobject]@{
            id = $id
            value = [pscustomobject]@{ min = [int]$s.min }
            disabled = $false
        }
    }
    if ($filters.Count -eq 0) { return $null }

    $query = [pscustomobject]@{
        query = [pscustomobject]@{
            status = [pscustomobject]@{ option = $Status }
            stats = @([pscustomobject]@{ type = "and"; filters = [object[]]$filters })
            filters = [pscustomobject]@{
                type_filters = [pscustomobject]@{
                    filters = [pscustomobject]@{
                        category = [pscustomobject]@{ option = $Row.cat }
                    }
                }
            }
        }
        sort = [pscustomobject]@{ price = "asc" }
    }

    return ($query | ConvertTo-Json -Depth 10 -Compress)
}

function New-TradeUrl {
    param(
        $Row,
        [string]$League,
        [string]$StatsPath
    )
    $json = New-TradeQueryJson -Row $Row -StatsPath $StatsPath
    if (-not $json) { return $null }
    $enc = [uri]::EscapeDataString($json)
    $leagueEnc = [uri]::EscapeDataString($League)
    return "https://www.pathofexile.com/trade2/search/poe2/$leagueEnc`?q=$enc"
}
