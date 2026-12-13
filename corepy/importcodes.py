"""Импорт PoB-кода: base64 (url-safe) + zlib → XML."""
import base64
import re
import zlib


def decode_pob_code(code: str):
    if not code:
        return None
    text = re.sub(r"\s+", "", code)
    text = text.replace("-", "+").replace("_", "/")
    pad = len(text) % 4
    if pad == 2:
        text += "=="
    elif pad == 3:
        text += "="
    try:
        raw = base64.b64decode(text)
    except Exception:  # noqa: BLE001
        return None
    for wbits in (15, -15, 47):
        try:
            data = zlib.decompress(raw, wbits)
        except Exception:  # noqa: BLE001
            continue
        try:
            xml = data.decode("utf-8")
        except UnicodeDecodeError:
            xml = data.decode("latin-1")
        if "<PathOfBuilding" in xml:
            return xml
    return None
