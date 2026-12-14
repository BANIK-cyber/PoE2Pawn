"""Виртуально надетые предметы: план пересчитывается, будто они уже на тебе."""
import json
import os

from . import paths


def _file():
    return paths.data_write("applied.json")


def load():
    path = _file()
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:  # noqa: BLE001
        return []


def save(items):
    with open(_file(), "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)


def add(slot, item_text, name):
    items = load()
    items = [x for x in items if x.get("slot") != slot]
    items.append({"slot": slot, "item": item_text, "name": name})
    save(items)
    return items


def remove(slot=None):
    if slot is None:
        save([])
        return []
    items = [x for x in load() if x.get("slot") != slot]
    save(items)
    return items
