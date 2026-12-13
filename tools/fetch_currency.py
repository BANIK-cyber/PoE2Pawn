"""Скачивает официальные иконки валют из справочника трейда.

Запуск: python tools/fetch_currency.py
"""
import json
import os
import sys

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, "assets", "currency")
LOCAL = os.path.join(os.environ.get("LOCALAPPDATA", ""), "PoE2Pawn", "currency")
UA = "PoE2Pawn/1.0 (personal build advisor)"
STATIC = "https://www.pathofexile.com/api/trade2/data/static"
CDN = "https://web.poecdn.com"


def main():
    os.makedirs(DEST, exist_ok=True)
    os.makedirs(LOCAL, exist_ok=True)

    data = requests.get(STATIC, headers={"User-Agent": UA}, timeout=40).json()
    currency = next((s for s in data.get("result", []) if s.get("id") == "Currency"), None)
    if not currency:
        print("нет раздела Currency")
        return 1

    manifest = {}
    ok = skip = fail = 0
    for entry in currency.get("entries", []):
        cid = entry.get("id")
        image = entry.get("image")
        if not cid or not image or cid == "sep":
            continue
        name = f"{cid}.png"
        out = os.path.join(DEST, name)
        if os.path.exists(out):
            skip += 1
        else:
            try:
                with requests.get(CDN + image, headers={"User-Agent": UA}, timeout=40) as r:
                    r.raise_for_status()
                    with open(out, "wb") as f:
                        f.write(r.content)
                ok += 1
            except Exception as e:  # noqa: BLE001
                print(f"  не скачалось: {cid} — {e}")
                fail += 1
                continue
        manifest[cid] = name
        manifest[f"text:{cid}"] = entry.get("text", "")
        local_copy = os.path.join(LOCAL, name)
        try:
            if not os.path.exists(local_copy):
                with open(out, "rb") as src, open(local_copy, "wb") as dst:
                    dst.write(src.read())
        except Exception:  # noqa: BLE001
            pass

    with open(os.path.join(DEST, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    print(f"скачано: {ok}, уже было: {skip}, ошибок: {fail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
