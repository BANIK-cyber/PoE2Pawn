#Requires -Version 5.1
# Импорт билда: PoB-код (eJ...) или путь к xml

function ConvertFrom-PobCode {
    param([string]$Code)
    if (-not $Code) { return $null }
    $b64 = ($Code -replace '\s', '')
    $b64 = $b64.Replace('-', '+').Replace('_', '/')
    switch ($b64.Length % 4) {
        2 { $b64 += '==' }
        3 { $b64 += '=' }
    }
    try {
    $bytes = [Convert]::FromBase64String($b64)
    } catch { return $null }
    if ($bytes.Length -lt 4) { return $null }
    # zlib: первые 2 байта заголовок, дальше deflate
    $raw = [byte[]]($bytes[2..($bytes.Length - 1)])
    try {
        $ms = New-Object System.IO.MemoryStream(, $raw)
        $ds = New-Object System.IO.Compression.DeflateStream($ms, [System.IO.Compression.CompressionMode]::Decompress)
        $sr = New-Object System.IO.StreamReader($ds, [System.Text.Encoding]::UTF8)
        $xml = $sr.ReadToEnd()
        $sr.Close(); $ds.Close(); $ms.Close()
        return $xml
    } catch {
        return $null
    }
}

function Get-BuildFromText {
    param([string]$Text)
    if (-not $Text) { return $null }
    $t = $Text.Trim()

    # ссылка: пробуем вытащить код со страницы
    if ($t -match '^https?://') {
        try {
            $resp = Invoke-WebRequest -Uri $t -UseBasicParsing -TimeoutSec 20 -Headers @{
                "User-Agent" = "Pawn2/0.1 (personal build advisor)"
                "Accept" = "text/html,application/json"
            }
            $content = $resp.Content
            $candidates = @()
            $m = [regex]::Match($content, 'eJ[A-Za-z0-9_\-]{200,}')
            if ($m.Success) { $candidates += $m.Value }
            foreach ($jm in [regex]::Matches($content, '"code"\s*:\s*"([A-Za-z0-9_\-]{200,})"')) {
                $candidates += $jm.Groups[1].Value
            }
            if ($candidates.Count -eq 0) {
                return [pscustomobject]@{ ok = $false; error = "На странице не нашёл PoB-код. Ссылка ведёт на страницу, которая подгружает код скриптом." }
            }
            foreach ($cand in $candidates) {
                $xml = ConvertFrom-PobCode -Code $cand
                if ($xml -and $xml -match '<PathOfBuilding') {
                    return [pscustomobject]@{ ok = $true; xml = $xml; source = "link" }
                }
            }
            return [pscustomobject]@{ ok = $false; error = "Код на странице есть, но не разобрался. Пришли ссылку — посмотрю формат." }
        } catch {
            return [pscustomobject]@{ ok = $false; error = "Не удалось скачать страницу: $($_.Exception.Message)" }
        }
    }
    if ($t -match '^[A-Za-z]:\\' -or $t -match '^\\\\') {
        if (Test-Path $t) {
            return [pscustomobject]@{ ok = $true; xml = (Get-Content $t -Raw -Encoding UTF8); source = "file" }
        }
        return [pscustomobject]@{ ok = $false; error = "Файл не найден: $t" }
    }

    # уже XML
    if ($t.StartsWith('<?xml') -or $t.StartsWith('<PathOfBuilding')) {
        return [pscustomobject]@{ ok = $true; xml = $t; source = "xml" }
    }

    # PoB-код
    if ($t.Length -gt 60 -and $t -match '^[A-Za-z0-9_\-+/=\s]+$') {
        $xml = ConvertFrom-PobCode -Code $t
        if ($xml -and $xml -match '<PathOfBuilding') {
            return [pscustomobject]@{ ok = $true; xml = $xml; source = "code" }
        }
        return [pscustomobject]@{ ok = $false; error = "Код не разобрался — проверь, что скопирован целиком" }
    }

    return [pscustomobject]@{ ok = $false; error = "Не понял формат: нужен PoB-код (eJ…) или путь к .xml" }
}
