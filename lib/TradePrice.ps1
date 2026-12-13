#Requires -Version 5.1
# Оценка цены строки плана по официальному трейду (фоново, без блокировки окна)

function Start-PriceJob {
    param($Payload, [string]$League)

    return Start-Job -ArgumentList $Payload, $League -ScriptBlock {
        param($Payload, $League)

        $ua = "Pawn2/0.1 (build advisor)"
        $base = "https://www.pathofexile.com/api/trade2"
        $leagueEnc = [uri]::EscapeDataString($League)
        $out = @()

        function Request($uri, $method, $body) {
            for ($try = 0; $try -lt 3; $try++) {
                try {
                    if ($method -eq "POST") {
                        return Invoke-WebRequest -Uri $uri -Method POST -Body $body -ContentType "application/json" `
                            -UserAgent $ua -TimeoutSec 25 -UseBasicParsing
                    }
                    return Invoke-WebRequest -Uri $uri -UserAgent $ua -TimeoutSec 25 -UseBasicParsing
                } catch {
                    $code = 0
                    $wait = 0
                    if ($_.Exception.Response) {
                        $code = [int]$_.Exception.Response.StatusCode
                        $ra = $_.Exception.Response.Headers["Retry-After"]
                        if ($ra) { [int]::TryParse($ra, [ref]$wait) | Out-Null }
                    }
                    if ($code -eq 429 -and $try -lt 2) {
                        if ($wait -le 0) { $wait = 30 + $try * 30 }
                        if ($wait -gt 600) { $wait = 600 }
                        Start-Sleep -Seconds $wait
                        continue
                    }
                    throw
                }
            }
        }

        foreach ($p in $Payload) {
            try {
                $resp = Request "$base/search/$leagueEnc" "POST" $p.query
                $search = $resp.Content | ConvertFrom-Json
                if (-not $search.id -or -not $search.result -or $search.result.Count -eq 0) {
                    $out += @{ key = $p.key; price = "нет предложений"; amount = ""; amount2 = ""; currency = ""; count = 0 }
                    continue
                }
                $ids = @($search.result | Select-Object -First 10) -join ","
                Start-Sleep -Milliseconds 4000
                $fr = Request "$base/fetch/$ids`?query=$($search.id)" "GET" $null
                $fetch = $fr.Content | ConvertFrom-Json

                $prices = @()
                foreach ($r in $fetch.result) {
                    if ($r.listing -and $r.listing.price) {
                        $prices += [pscustomobject]@{
                            amount = [double]$r.listing.price.amount
                            currency = [string]$r.listing.price.currency
                            online = [bool]$r.listing.account.online
                        }
                    }
                }
                if ($prices.Count -eq 0) {
                    $out += @{ key = $p.key; price = "цена скрыта"; amount = ""; amount2 = ""; currency = ""; count = 0 }
                    continue
                }

                # самая частая валюта среди выборки -> её медиана
                $cur = ($prices | Group-Object currency | Sort-Object Count -Descending | Select-Object -First 1).Name
                $same = @($prices | Where-Object { $_.currency -eq $cur } | Sort-Object amount)
                $med = $same[[math]::Floor($same.Count / 2)].amount
                $min = $same[0].amount

                $onlineSame = @($same | Where-Object { $_.online })
                $onlineMed = if ($onlineSame.Count -gt 0) { $onlineSame[[math]::Floor(($onlineSame.Count - 1) / 2)].amount } else { $null }

                $ratio = if ($min -gt 0) { $med / $min } else { 1 }
                $main = if ($null -ne $onlineMed) { $onlineMed } else {
                    if ($ratio -ge 3) { $min } else { $med }
                }
                $mainText = if ($null -ne $onlineMed) { "{0:0.#}" -f $onlineMed }
                    elseif ($ratio -ge 3) { "от {0:0.#}" -f $min }
                    elseif ($min -eq $med) { "{0:0.#}" -f $med }
                    else { "{0:0.#}–{1:0.#}" -f $min, $med }

                # офлайн-минимум показываем, только если он заметно ниже
                $second = ""
                if ($null -ne $onlineMed -and $min -le ($onlineMed * 0.75)) { $second = "{0:0.#}" -f $min }
                $out += @{
                    key = $p.key
                    price = ("{0} {1}" -f $mainText, $cur)
                    amount = $mainText
                    amount2 = $second
                    currency = $cur
                    count = $prices.Count
                }
            } catch {
                $out += @{ key = $p.key; price = "ошибка"; amount = ""; amount2 = ""; currency = ""; count = 0 }
            }
            Start-Sleep -Milliseconds 3000
        }
        return $out
    }
}
