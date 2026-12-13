#Requires -Version 5.1
# Собирает портативную версию для передачи: exe + ярлык запуска + краткая инструкция.
# Результат: release\PoE2Pawn-portable-<дата>.zip

param(
    [switch]$NoBuild
)

$root = Split-Path $PSScriptRoot -Parent
$release = Join-Path $root "release"
$stage = Join-Path $release "PoE2Pawn"
$dist = Join-Path $root "dist\PoE2Pawn"

if (-not $NoBuild -and -not (Test-Path (Join-Path $dist "PoE2Pawn.exe"))) {
    Write-Output "собираю exe…"
    & cmd /c "`"$root\tools\build-exe.cmd`""
}

if (-not (Test-Path (Join-Path $dist "PoE2Pawn.exe"))) {
    throw "нет собранного exe: $dist"
}

if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage -Force | Out-Null
Copy-Item (Join-Path $dist "*") $stage -Recurse -Force -Exclude "userdata"

$launcher = @'
@echo off
start "" "%~dp0PoE2Pawn.exe"
'@
Set-Content (Join-Path $stage "ЗАПУСТИТЬ.cmd") $launcher -Encoding OEM

$readme = @'
PoE2Pawn — советник по билдам Path of Exile 2
============================================

Запуск
------
Двойной клик по «ЗАПУСТИТЬ.cmd» (или по PoE2Pawn.exe).
Откроется окно приложения. Второй запуск не создаёт второе окно — поднимает уже открытое.

Что нужно
---------
1. Path of Building (PoE 2) — программа считает цифры его движком.
   Если PoB не установлен, интерфейс откроется, но расчёты DPS/EHP будут недоступны.
2. Браузер Chrome или Edge — на нём построено окно приложения.

Первые шаги
-----------
1. Вкладка «ПРЕДМЕТ»: скопируй предмет в игре (Ctrl+C), нажми «Прочитать буфер» → вердикт.
2. Кнопка «＋ билд» в шапке: вставь свой PoB-код (начинается на eJ...) → загрузятся твои цифры.
3. Вкладка «РАЗБОР»: почему умираю и почему нет урона.
4. Вкладка «ПЛАН ЗАКУПКИ»: что купить, с ценами трейда.
5. Вкладка «РАЗВИТИЕ»: что даст больше всего (моды, гемы, поддержки, узлы дерева).

Горячие клавиши (работают из игры)
----------------------------------
Ctrl+Shift+D — проверить предмет из буфера
Ctrl+Shift+O — включить/выключить оверлей
Ctrl+Shift+P — закрепить/отпустить оверлей

Где лежат данные
----------------
Рядом с программой, папка userdata: настройки, история билдов, кэш цен.
Удалить папку = сбросить настройки.
'@
Set-Content (Join-Path $stage "КАК ПОЛЬЗОВАТЬСЯ.txt") $readme -Encoding UTF8

$stamp = Get-Date -Format "yyyy-MM-dd"
$zip = Join-Path $release "PoE2Pawn-portable-$stamp.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path $stage -DestinationPath $zip -CompressionLevel Optimal

$mb = [math]::Round((Get-Item $zip).Length / 1MB, 1)
Write-Output "готово: $zip ($mb МБ)"
Write-Output "внутри: $((Get-ChildItem $stage -Recurse -File | Measure-Object).Count) файлов"
