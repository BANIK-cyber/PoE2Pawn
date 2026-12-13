#Requires -Version 5.1
$root = Split-Path $PSScriptRoot -Parent
. (Join-Path $root "lib\BuildImport.ps1")

$codePath = Join-Path $root "..\mockups\build_code.txt"
if (-not (Test-Path $codePath)) { "нет $codePath"; exit 1 }
$code = (Get-Content $codePath -Raw).Trim()

$res = Get-BuildFromText -Text $code
"ok=$($res.ok) source=$($res.source)"
if ($res.ok) {
    "xml length: $($res.xml.Length)"
    "has root: $($res.xml -match '<PathOfBuilding')"
    $res.xml.Substring(0, [math]::Min(200, $res.xml.Length))
} else {
    "error: $($res.error)"
}

"--- путь ---"
$p = Join-Path $root "..\mockups\build.xml"
$r2 = Get-BuildFromText -Text $p
"file ok=$($r2.ok) source=$($r2.source)"

"--- мусор ---"
$r3 = Get-BuildFromText -Text "просто текст"
"junk ok=$($r3.ok) error=$($r3.error)"
