#Requires -Version 5.1
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $root "lib\Core.ps1")
. (Join-Path $root "lib\Advice.ps1")
. (Join-Path $root "lib\PobBridge.ps1")
. (Join-Path $root "lib\PobWorker.ps1")
. (Join-Path $root "lib\Development.ps1")

$cfg = Get-Content (Join-Path $root "config.json") -Raw | ConvertFrom-Json
$build = Load-Build -XmlPath $cfg.buildPath -BasesPath (Join-Path $root "data\bases.json")
$py = "C:\Users\qweas\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
$worker = Join-Path $root "tools\pob_worker.py"

Start-PobWorker -PythonPath $py -WorkerScript $worker | Out-Null
$raw = Invoke-PobWorker -BuildPath $cfg.buildPath -ItemText "" -PobSlots @() -TimeoutMs 60000
if (-not $raw -or -not $raw.ok) { "база не посчиталась"; Stop-PobWorker; exit 1 }
"база: dps=$([math]::Round($raw.base.dps + $raw.base.dot)) ehp=$([math]::Round($raw.base.ehp))"

$cb = { param($bp, $item, $slots) Invoke-PobWorker -BuildPath $bp -ItemText $item -PobSlots $slots -TimeoutMs 60000 }
$rows = Invoke-DevMeasure -Build $build -BasePob $raw.base -BuildFile $cfg.buildPath -WorkerCall $cb -GemsPath (Join-Path $root "data\gems.json")
if ($rows.Count -eq 0) { "нет вариантов" } else {
    foreach ($r in $rows) { "{0,-45} dps {1,7:+0.0;-0.0}%   ehp {2,6:+0.0;-0.0}%" -f $r.label, $r.dps, $r.ehp }
}
Stop-PobWorker
