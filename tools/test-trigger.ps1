#Requires -Version 5.1
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $root "lib\Core.ps1")
$cfg = Get-Content (Join-Path $root "config.json") -Raw | ConvertFrom-Json
$b = Load-Build -XmlPath $cfg.buildPath -BasesPath (Join-Path $root "data\bases.json")
"trigger   = $($b.hasTrigger)"
"sources   = $($b.triggerSources -join ', ')"
"skill     = $($b.mainSkill) / gem $($b.mainGemLevel)"
"groups    = $($b.skillGroupCount)"
