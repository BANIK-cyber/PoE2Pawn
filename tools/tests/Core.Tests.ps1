#Requires -Version 5.1
# Базовые проверки ядра: парсинг предмета, диагностика, отсутствие «затирания» палитры.

$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
. (Join-Path $root "lib\ItemParser.ps1")
. (Join-Path $root "lib\Core.ps1")
. (Join-Path $root "lib\Advice.ps1")

Describe "Парсинг предмета" {
    It "находит слот и базу у кольца" {
        $text = @"
Rarity: RARE
Test Ring
Prismatic Ring
--------
+50 to maximum Life
+40% to Fire Resistance
"@
        $item = ConvertFrom-ItemText -Text $text -BaseDb (Get-BaseDb -Path (Join-Path $root "data\bases.json"))
        $item | Should Not BeNullOrEmpty
        $item.slot | Should Be "Ring"
        $item.stats.life | Should Be 50
    }

    It "не считает не-предмет предметом" {
        (Test-IsItemText -Text "просто текст") | Should Be $false
        (Test-IsItemText -Text "Rarity: RARE`nX`nBase`n--------`n+5 to Life") | Should Be $true
    }

    It "узнаёт русский клиент" {
        (Test-RussianItem -Text "Редкость: Редкий`n--------`n+5 к здоровью") | Should Be $true
    }
}

Describe "Диагностика билда" {
    It "считает недокап резистов" {
        $cfg = Get-Content (Join-Path $root "config.json") -Raw | ConvertFrom-Json
        if (-not (Test-Path $cfg.buildPath)) { return }
        $build = Load-Build -XmlPath $cfg.buildPath -BasesPath (Join-Path $root "data\bases.json")
        $advice = Get-BuildAdvice -Build $build
        $advice.pool | Should BeGreaterThan 0
        ($advice.fire -ge 0) | Should Be $true
    }
}

Describe "Защита от затирания палитры" {
    It "нигде не присваивает переменную c (PowerShell не различает регистр)" {
        $files = Get-ChildItem $root -Recurse -Filter *.ps1 | Where-Object { $_.FullName -notlike "*\.git\*" }
        foreach ($f in $files) {
            # ищем именно строчную c: палитра $C объявлена заглавной и это нормально
            $hits = Select-String -Path $f.FullName -Pattern '^\s*\$c\s*=' -CaseSensitive
            ($hits.Count) | Should Be 0
        }
    }
}
