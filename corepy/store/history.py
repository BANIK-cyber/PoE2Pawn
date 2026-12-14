"""Хранение истории билдов в data/builds.json."""
import json
import os
from datetime import datetime

from . import paths


def _history_path():
    return paths.data_write("builds.json")


def read_history():
    HISTORY_PATH = _history_path()
    if not os.path.exists(HISTORY_PATH):
        return []
    try:
        with open(HISTORY_PATH, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:  # noqa: BLE001
        return []


def save_history(items):
    HISTORY_PATH = _history_path()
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
    items = [entry, *items]
    save_history(items[:12])
    return entry
