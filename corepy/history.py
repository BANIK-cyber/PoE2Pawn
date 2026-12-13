"""Порт BuildHistory.ps1 + BuildImport.ps1: импорт билда и история."""
import hashlib
import json
import os
from datetime import datetime

from . import importcodes, build as buildmod
from .pob import pob_calc  # noqa: F401  (движок прогревается при импорте)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HISTORY_PATH = os.path.join(ROOT, "data", "builds.json")
BUILDS_DIR = os.path.join(ROOT, "data", "builds")


def read_history():
    if not os.path.exists(HISTORY_PATH):
        return []
    try:
        with open(HISTORY_PATH, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:  # noqa: BLE001
        return []


def save_history(items):
    os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def add_entry(title, path, source="import"):
    items = [e for e in read_history() if e.get("path") and e.get("path") != path]
    entry = {
        "title": title,
        "path": path,
        "source": source,
        "added": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
    }
    items = [entry] + items
    save_history(items[:12])
    return entry


def _cfg_path():
    return os.path.join(ROOT, "config.json")


def _load_cfg():
    with open(_cfg_path(), encoding="utf-8-sig") as f:
        return json.load(f)


def set_current_build(path):
    cfg = _load_cfg()
    cfg["buildPath"] = path
    with open(_cfg_path(), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def build_title(xml_path):
    b = buildmod.load_build(xml_path)
    return b, f"{b['class']} · {b['ascendancy']} · {b['level']} ур."


def import_build(code=None, path=None):
    """Принимает PoB-код или путь к XML, сохраняет копию и делает её текущей."""
    xml_text = None
    if path and os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            xml_text = f.read()
    elif code:
        xml_text = importcodes.decode_pob_code(code)

    if not xml_text or "<PathOfBuilding" not in xml_text:
        return {"ok": False, "error": "не разобрал код или путь"}

    os.makedirs(BUILDS_DIR, exist_ok=True)
    digest = hashlib.sha1(xml_text.encode("utf-8")).hexdigest()[:12]
    out_path = os.path.join(BUILDS_DIR, f"build-{digest}.xml")
    if not os.path.exists(out_path) or os.path.getsize(out_path) != len(xml_text.encode("utf-8")):
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(xml_text)

    try:
        b, title = build_title(out_path)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"PoB не разобрал XML: {e}"}

    set_current_build(out_path)
    entry = add_entry(title, out_path, "import")
    return {"ok": True, "path": out_path, "title": title, "entry": entry,
            "build": {"class": b["class"], "ascendancy": b["ascendancy"], "level": b["level"]}}


def switch_build(path):
    if not path or not os.path.exists(path):
        return {"ok": False, "error": "файл не найден"}
    try:
        b, title = build_title(path)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"PoB не разобрал XML: {e}"}
    set_current_build(path)
    add_entry(title, path, "switch")
    return {"ok": True, "title": title, "path": path}
