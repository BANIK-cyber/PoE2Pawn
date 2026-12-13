#Requires -Version 5.1
<#
  Локальный HTTP-API PoE2Pawn.
  Отдаёт данные ядра (lib/*.ps1 + Python-мост PoB) в JSON, чтобы UI мог быть любым:
  Electron, Avalonia, браузер. Слушает только 127.0.0.1.
#>
param(
    [int]$Port = 8787,
    [string]$Root = ""
)

$ErrorActionPreference = "Stop"
if (-not $Root) { $Root = Split-Path $PSScriptRoot -Parent }

. (Join-Path $Root "lib\ItemParser.ps1")
. (Join-Path $Root "lib\Core.ps1")
. (Join-Path $Root "lib\Advice.ps1")
. (Join-Path $Root "lib\Combat.ps1")
. (Join-Path $Root "lib\Compare.ps1")
. (Join-Path $Root "lib\Trade.ps1")
. (Join-Path $Root "lib\TradePrice.ps1")
. (Join-Path $Root "lib\BuildImport.ps1")
. (Join-Path $Root "lib\PobBridge.ps1")
. (Join-Path $Root "lib\PobWorker.ps1")
. (Join-Path $Root "lib\Development.ps1")

$cfgPath = Join-Path $Root "config.json"
$cfg = if (Test-Path $cfgPath) { Get-Content $cfgPath -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
$buildFile = if ($cfg.PSObject.Properties["buildPath"]) { $cfg.buildPath } else { $null }
$basesPath = Join-Path $Root "data\bases.json"
$gemsPath = Join-Path $Root "data\gems.json"
$statsPath = Join-Path $Root "data\trade-stats.json"
$league = if ($cfg.PSObject.Properties["league"]) { $cfg.league } else { "" }

$pythonPath = $null
if ($cfg.PSObject.Properties["pythonPath"]) { $pythonPath = $cfg.pythonPath }
if (-not $pythonPath) {
    $cand = Join-Path $env:USERPROFILE ".dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
    if (Test-Path $cand) { $pythonPath = $cand }
}
$workerScript = Join-Path $Root "tools\pob_worker.py"
$calcScript = Join-Path $Root "tools\pob_calc.py"

Rotate-PoeLog
if ($pythonPath -and $buildFile) {
    Start-PobWorker -PythonPath $pythonPath -WorkerScript $workerScript | Out-Null
}

function Get-BuildSafe {
    if (-not $buildFile -or -not (Test-Path $buildFile)) { return $null }
    try { return (Load-Build -XmlPath $buildFile -BasesPath $basesPath) } catch { return $null }
}

function Get-BasePob {
    if (-not ($script:PobWorker -and -not $script:PobWorker.HasExited)) { return $null }
    $raw = Invoke-PobWorker -BuildPath $buildFile -ItemText "" -PobSlots @() -TimeoutMs 30000
    if ($raw -and $raw.ok) { return $raw.base }
    return $null
}

function Write-Json {
    param($Response, $Object, [int]$Code = 200)
    $json = $Object | ConvertTo-Json -Depth 8 -Compress
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($json)
    $Response.StatusCode = $Code
    $Response.ContentType = "application/json; charset=utf-8"
    $Response.ContentLength64 = $bytes.Length
    $Response.OutputStream.Write($bytes, 0, $bytes.Length)
    $Response.OutputStream.Close()
}

function Send-Static {
    param($Response, [string]$File, [string]$Type)
    if (-not (Test-Path $File)) { Write-Json $Response @{ ok = $false; error = "нет файла" } 404; return }
    $bytes = [System.IO.File]::ReadAllBytes($File)
    $Response.StatusCode = 200
    $Response.ContentType = $Type
    $Response.ContentLength64 = $bytes.Length
    $Response.OutputStream.Write($bytes, 0, $bytes.Length)
    $Response.OutputStream.Close()
}

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://127.0.0.1:$Port/")
try { $listener.Start() } catch { "не удалось занять порт $Port`: $($_.Exception.Message)"; exit 1 }
"API готов: http://127.0.0.1:$Port/"

while ($listener.IsListening) {
    try { $ctx = $listener.GetContext() } catch { break }
    $req = $ctx.Request
    $res = $ctx.Response
    $path = $req.Url.AbsolutePath.TrimEnd('/').ToLower()
    if (-not $path) { $path = "/" }
    try {
        # картинки валют: /assets/currency/divine.png
        if ($path -like "/assets/currency/*") {
            $name = $req.Url.AbsolutePath.Split('/')[-1]
            if ($name -match '^[a-z0-9\-]+\.png$') {
                Send-Static $res (Join-Path $Root ("assets\currency\" + $name)) "image/png"
                continue
            }
            Write-Json $res @{ ok = $false } 404
            continue
        }
        switch ($path) {
            "/api/status" {
                Write-Json $res ([pscustomobject]@{
                    ok = [bool]$buildFile
                    buildPath = $buildFile
                    league = $league
                    worker = [bool]($script:PobWorker -and -not $script:PobWorker.HasExited)
                })
            }
            "/api/build" {
                $b = Get-BuildSafe
                if (-not $b) { Write-Json $res @{ ok = $false; error = "билд не загружен" } 404; break }
                $slots = @()
                foreach ($k in $b.slots.Keys) {
                    $it = $b.slots[$k]
                    $slots += [pscustomobject]@{ slot = $k; name = $it.name; base = $it.base; rarity = $it.rarity }
                }
                Write-Json $res ([pscustomobject]@{
                    ok = $true; class = $b.class; ascendancy = $b.ascendancy; level = $b.level
                    mainSkill = $b.mainSkill; mainGemLevel = $b.mainGemLevel; supports = $b.supportCount
                    hasTrigger = $b.hasTrigger; triggerSources = @($b.triggerSources)
                    stats = $b.stats; slots = $slots
                })
            }
            "/api/advice" {
                $b = Get-BuildSafe
                if (-not $b) { Write-Json $res @{ ok = $false } 404; break }
                $a = Get-BuildAdvice -Build $b
                Write-Json $res ([pscustomobject]@{
                    ok = $true; life = $a.life; es = $a.es; pool = $a.pool; ehp = $a.ehp
                    fire = $a.fire; cold = $a.cold; light = $a.light; chaos = $a.chaos
                    crit = $a.crit; armour = $a.armour; evasion = $a.evasion
                    mainSkill = $a.mainSkill; verdict = $a.verdict
                    problems = @($a.problems); rows = @($a.rows)
                })
            }
            "/api/plan" {
                $b = Get-BuildSafe
                if (-not $b) { Write-Json $res @{ ok = $false } 404; break }
                $a = Get-BuildAdvice -Build $b
                $plan = Get-PurchasePlan -Advice $a -Build $b
                Write-Json $res ([pscustomobject]@{ ok = $true; plan = @($plan) })
            }
            "/api/analyze" {
                $b = Get-BuildSafe
                if (-not $b) { Write-Json $res @{ ok = $false } 404; break }
                $base = Get-BasePob
                $an = Get-CombatAnalysis -Build $b -Pob $base
                Write-Json $res ([pscustomobject]@{ ok = $true; survival = @($an.survival); damage = @($an.damage) })
            }
            "/api/dev" {
                $b = Get-BuildSafe
                $base = Get-BasePob
                if (-not $b -or -not $base) { Write-Json $res @{ ok = $false; error = "нет базы PoB" } 503; break }
                $cb = { param($bp, $item, $slots) Invoke-PobWorker -BuildPath $bp -ItemText $item -PobSlots $slots -TimeoutMs 30000 }
                $rows = Invoke-DevMeasure -Build $b -BasePob $base -BuildFile $buildFile -WorkerCall $cb -GemsPath $gemsPath
                Write-Json $res ([pscustomobject]@{ ok = $true; rows = @($rows | Select-Object -First 12) })
            }
            "/api/tree" {
                $raw = Invoke-PobTreeMeasure -BuildPath $buildFile -Depth 3 -Limit 50
                if (-not $raw -or -not $raw.ok) { Write-Json $res @{ ok = $false } 503; break }
                Write-Json $res ([pscustomobject]@{ ok = $true; nodes = @($raw.tree) })
            }
            "/api/item" {
                if ($req.HttpMethod -ne "POST") { Write-Json $res @{ ok = $false; error = "нужен POST" } 405; break }
                $body = (New-Object System.IO.StreamReader($req.InputStream, [System.Text.Encoding]::UTF8)).ReadToEnd()
                $payload = $body | ConvertFrom-Json
                $text = [string]$payload.text
                $b = Get-BuildSafe
                if (-not (Test-IsItemText -Text $text)) { Write-Json $res @{ ok = $false; error = "это не предмет" } 400; break }
                $item = ConvertFrom-ItemText -Text $text -BaseDb (Get-BaseDb -Path $basesPath)
                $result = if ($b) { Compare-Item -Build $b -Candidate $item } else { $null }
                $pob = $null
                $slotsForPob = Get-PobSlotNames -Slot $item.slot
                if ($slotsForPob -and $buildFile) {
                    $raw = Invoke-PobWorker -BuildPath $buildFile -ItemText $item.pobText -PobSlots $slotsForPob -TimeoutMs 30000
                    if ($raw -and $raw.ok) {
                        $best = Select-PobBest -Data $raw
                        if ($best) { $pob = $best }
                    }
                }
                Write-Json $res ([pscustomobject]@{
                    ok = $true; item = $item; result = $result; pob = $pob
                })
            }
            "/api/ref" {
                if ($req.HttpMethod -ne "POST") { Write-Json $res @{ ok = $false } 405; break }
                $body = (New-Object System.IO.StreamReader($req.InputStream, [System.Text.Encoding]::UTF8)).ReadToEnd()
                $payload = $body | ConvertFrom-Json
                $mine = Get-BuildSafe
                if (-not $mine) { Write-Json $res @{ ok = $false; error = "текущий билд не загружен" } 400; break }

                $refXml = $null
                if ($payload.path -and (Test-Path $payload.path)) {
                    $refXml = [System.IO.File]::ReadAllText($payload.path, [System.Text.Encoding]::UTF8)
                } elseif ($payload.code) {
                    $conv = ConvertFrom-PobCode -Code ([string]$payload.code)
                    if ($conv -and $conv.xml) { $refXml = $conv.xml }
                }
                if (-not $refXml) { Write-Json $res @{ ok = $false; error = "не разобрал код или путь" } 400; break }

                $dir = Join-Path $Root "data\builds"
                if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
                $bytes = (New-Object System.Text.UTF8Encoding($false)).GetBytes($refXml)
                $sha = [System.Security.Cryptography.SHA1]::Create()
                $hash = ([BitConverter]::ToString($sha.ComputeHash($bytes)) -replace '-', '').Substring(0, 12).ToLower()
                $refPath = Join-Path $dir "ref-$hash.xml"
                [System.IO.File]::WriteAllText($refPath, $refXml, (New-Object System.Text.UTF8Encoding($false)))

                $refBuild = Load-Build -XmlPath $refPath -BasesPath $basesPath
                $minePob = Get-BasePob
                $refRaw = Invoke-PobWorker -BuildPath $refPath -ItemText "" -PobSlots @() -TimeoutMs 60000
                $refPob = if ($refRaw -and $refRaw.ok) { $refRaw.base } else { $null }
                $rows = Compare-Builds -Mine $mine -Ref $refBuild -MinePob $minePob -RefPob $refPob
                Write-Json $res ([pscustomobject]@{
                    ok = $true
                    ref = [pscustomobject]@{ class = $refBuild.class; ascendancy = $refBuild.ascendancy; level = $refBuild.level }
                    rows = @($rows)
                })
            }
            "/api/prices" {
                if ($req.HttpMethod -ne "POST") { Write-Json $res @{ ok = $false } 405; break }
                $body = (New-Object System.IO.StreamReader($req.InputStream, [System.Text.Encoding]::UTF8)).ReadToEnd()
                $payload = $body | ConvertFrom-Json
                $payloadRows = @()
                foreach ($r in @($payload.rows)) {
                    $row = [pscustomobject]@{ cat = $r.cat; stats = @($r.stats) }
                    $q = New-TradeQueryJson -Row $row -StatsPath $statsPath -Status "any"
                    if (-not $q) { continue }
                    $payloadRows += @{ key = $r.key; query = $q }
                }
                if ($payloadRows.Count -eq 0) { Write-Json $res @{ ok = $true; prices = @{} }; break }
                . (Join-Path $Root "lib\TradePrice.ps1")
                $job = Start-PriceJob -Payload $payloadRows -League $league
                $job | Wait-Job -Timeout 120 | Out-Null
                $results = @(Receive-Job $job -ErrorAction SilentlyContinue)
                Remove-Job $job -Force -ErrorAction SilentlyContinue
                $map = @{}
                foreach ($r in $results) {
                    if ($r.key) { $map[$r.key] = [pscustomobject]@{ text = $r.price; amount = $r.amount; currency = $r.currency } }
                }
                Write-Json $res ([pscustomobject]@{ ok = $true; prices = $map })
            }
            "/" { Send-Static $res (Join-Path $Root "ui-web\index.html") "text/html; charset=utf-8" }
            "/index.html" { Send-Static $res (Join-Path $Root "ui-web\index.html") "text/html; charset=utf-8" }
            "/app.js" { Send-Static $res (Join-Path $Root "ui-web\app.js") "application/javascript; charset=utf-8" }
            "/styles.css" { Send-Static $res (Join-Path $Root "ui-web\styles.css") "text/css; charset=utf-8" }
            default {
                Write-Json $res @{ ok = $false; error = "неизвестный путь" } 404
            }
        }
    } catch {
        try { Write-Json $res @{ ok = $false; error = $_.Exception.Message } 500 } catch { }
    }
}
