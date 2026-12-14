"""Глобальная горячая клавиша: предмет из буфера → вердикт в оверлее.

Запускается отдельным процессом (run-ui.cmd):
    python -m corepy.hotkey_app

По умолчанию Ctrl+Shift+D. Берёт текст из буфера обмена, отправляет в
/api/item и показывает оверлей с вердиктом. В игре: навести на предмет,
Ctrl+C, нажать хоткей.
"""
import ctypes
import ctypes.wintypes
import json
import re
import subprocess
import sys
import urllib.request

API = "http://127.0.0.1:8788"

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312

KEY_D = 0x44
KEY_O = 0x4F
KEY_P = 0x50


def read_clipboard():
    """Читает текст из буфера (через tkinter — без лишних зависимостей)."""
    try:
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            text = root.clipboard_get()
        except tk.TclError:
            text = ""
        root.destroy()
        return text or ""
    except Exception:  # noqa: BLE001
        return ""


def post_json(path, payload):
    req = urllib.request.Request(
        API + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def show_overlay(payload):
    try:
        subprocess.Popen(
            [sys.executable, "-m", "corepy.overlay_app", json.dumps(payload, ensure_ascii=False)],
            creationflags=0x08000000,
        )
    except Exception:  # noqa: BLE001
        pass


def _toggle_overlay():
    from .app import overlay
    settings = overlay.set_enabled(not overlay.get().get("overlayEnabled", True))
    state = "включён" if settings["overlayEnabled"] else "выключен"
    show_overlay({"verdict": "maybe", "label": f"ОВЕРЛЕЙ {state.upper()}",
                  "name": "Ctrl+Shift+O — переключить",
                  "reasons": [], "seconds": 4, "force": True})


def _toggle_lock():
    from .app import overlay
    settings = overlay.set_locked(not overlay.get().get("overlayLocked", True))
    state = "закреплён" if settings["overlayLocked"] else "можно тащить мышью"
    show_overlay({"verdict": "maybe", "label": f"ОВЕРЛЕЙ {state.upper()}",
                  "name": "Ctrl+Shift+P — закрепить/отпустить",
                  "reasons": [], "seconds": 4, "force": True})


def handle_text(text):
    """Возвращает (verdict, label, name, reasons) для оверлея или None."""
    if not text or "Rarity:" not in text or "--------" not in text:
        return None
    try:
        res = post_json("/api/item", {"text": text})
    except Exception:  # noqa: BLE001
        show_overlay({"verdict": "maybe", "label": "НЕТ СВЯЗИ", "name": "сервер не отвечает",
                      "reasons": ["запусти run-ui.cmd"], "seconds": 6})
        return None
    if not res.get("ok"):
        return None
    item = res.get("item") or {}
    result = res.get("result") or {}
    payload = {
        "verdict": result.get("verdict") or "maybe",
        "label": result.get("verdictLabel") or "СОМНИТЕЛЬНО",
        "name": item.get("name") or "",
        "reasons": (result.get("reasons") or [])[:2],
        "seconds": 9,
    }
    show_overlay(payload)
    return payload


def main():
    mods = MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT
    bindings = [(1, KEY_D), (2, KEY_O), (3, KEY_P)]
    registered = []
    for hid, vk in bindings:
        if ctypes.windll.user32.RegisterHotKey(None, hid, mods, vk):
            registered.append(hid)
    if 1 not in registered:
        print("не удалось занять горячую клавишу — возможно, она уже занята", flush=True)
        return 1

    print("хоткеи: Ctrl+Shift+D предмет · Ctrl+Shift+O оверлей · Ctrl+Shift+P закрепление", flush=True)
    try:
        msg = ctypes.wintypes.MSG()
        while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == WM_HOTKEY:
                if msg.wParam == 2:
                    _toggle_overlay()
                    continue
                if msg.wParam == 3:
                    _toggle_lock()
                    continue
                text = read_clipboard()
                if not text or "Rarity:" not in text or "--------" not in text:
                    show_overlay({"verdict": "maybe", "label": "НЕ ПРЕДМЕТ",
                                  "name": "в буфере нет предмета PoE2",
                                  "reasons": ["наведи на предмет и нажми Ctrl+C"], "seconds": 5})
                    continue
                handle_text(text)
    finally:
        for hid in registered:
            ctypes.windll.user32.UnregisterHotKey(None, hid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
