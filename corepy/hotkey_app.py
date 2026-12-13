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
    hotkey = (sys.argv[1] if len(sys.argv) > 1 else "ctrl+shift+d").lower()
    key = "d"
    if re.match(r"^[a-z]$", hotkey.split("+")[-1]):
        key = hotkey.split("+")[-1]
    mods = MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT
    if "alt" in hotkey:
        mods |= MOD_ALT
    if "ctrl" not in hotkey and "control" not in hotkey:
        mods &= ~MOD_CONTROL
    if "shift" not in hotkey:
        mods &= ~MOD_SHIFT

    vk = ord(key.upper())
    if not ctypes.windll.user32.RegisterHotKey(None, 1, mods, vk):
        print("не удалось занять горячую клавишу — возможно, она уже занята", flush=True)
        return 1

    print(f"хоткей активен: {hotkey}", flush=True)
    try:
        msg = ctypes.wintypes.MSG()
        while ctypes.windll.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == WM_HOTKEY:
                text = read_clipboard()
                if not text or "Rarity:" not in text or "--------" not in text:
                    show_overlay({"verdict": "maybe", "label": "НЕ ПРЕДМЕТ",
                                  "name": "в буфере нет предмета PoE2",
                                  "reasons": ["наведи на предмет и нажми Ctrl+C"], "seconds": 5})
                    continue
                handle_text(text)
    finally:
        ctypes.windll.user32.UnregisterHotKey(None, 1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
