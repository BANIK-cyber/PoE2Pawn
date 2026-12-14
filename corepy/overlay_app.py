"""Оверлей поверх игры: always-on-top, click-through, сам закрывается.

Запускается сервером как отдельный процесс:
    python -m corepy.overlay_app '<json>'
"""
import ctypes
import json
import sys

import tkinter as tk

DEFAULT_SECONDS = 9

COLORS = {
    "yes": ("#3f7a4a", "#d8f0d8", "НУЖЕН"),
    "no": ("#7a3f3f", "#f0d8d8", "НЕ НУЖЕН"),
    "maybe": ("#7a663f", "#f0e6d8", "СОМНИТЕЛЬНО"),
}

BG = "#11100b"
TEXT = "#e8e0cd"
MUTED = "#8a806c"


def make_click_through(root):
    try:
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_NOACTIVATE = 0x08000000

        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        if not hwnd:
            hwnd = root.winfo_id()
        ex = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ex |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
    except Exception:  # noqa: BLE001
        pass


def main():
    if len(sys.argv) < 2:
        return
    data = json.loads(sys.argv[1])

    from .app import overlay
    settings = overlay.get()
    if not settings.get("overlayEnabled", True) and not data.get("force"):
        return

    verdict = (data.get("verdict") or "maybe").lower()
    color, light, label = COLORS.get(verdict, COLORS["maybe"])
    name = data.get("name") or ""
    reasons = data.get("reasons") or []
    seconds = int(data.get("seconds") or DEFAULT_SECONDS)
    pos = data.get("position") or {}
    if settings.get("overlayX") is not None and settings.get("overlayY") is not None:
        pos = {"x": settings["overlayX"], "y": settings["overlayY"]}

    root = tk.Tk()
    root.title("PoE2PawnOverlay")
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=color)

    frame = tk.Frame(root, bg=BG, highlightthickness=0)
    frame.pack(fill="both", expand=True, padx=3, pady=3)

    tk.Label(frame, text=label, bg=BG, fg=light,
             font=("Georgia", 18, "bold"), anchor="w").pack(fill="x", padx=14, pady=(12, 2))

    if name:
        tk.Label(frame, text=name, bg=BG, fg=MUTED,
                 font=("Segoe UI", 9), anchor="w").pack(fill="x", padx=14)

    for line in reasons[:2]:
        tk.Label(frame, text="· " + str(line), bg=BG, fg=TEXT,
                 font=("Segoe UI", 9), anchor="w", justify="left").pack(fill="x", padx=14, pady=(4, 0))

    root.update_idletasks()
    w = max(360, root.winfo_reqwidth())
    h = root.winfo_reqheight()

    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    x = int(pos.get("x", screen_w - w - 48))
    y = int(pos.get("y", screen_h - h - 96))
    root.geometry(f"{w}x{h}+{x}+{y}")

    root.update_idletasks()
    locked = settings.get("overlayLocked", True)
    if locked:
        make_click_through(root)
    else:
        # незакреплённый оверлей можно тащить мышью, позиция запоминается
        def start_move(event):
            root._dx = event.x_root - root.winfo_x()
            root._dy = event.y_root - root.winfo_y()

        def on_move(event):
            root.geometry(f"+{event.x_root - root._dx}+{event.y_root - root._dy}")

        def finish_move(_event):
            try:
                overlay.save_position(root.winfo_x(), root.winfo_y())
            except Exception:  # noqa: BLE001
                pass

        for w in (root, frame):
            w.bind("<Button-1>", start_move)
            w.bind("<B1-Motion>", on_move)
            w.bind("<ButtonRelease-1>", finish_move)
    root.after(seconds * 1000, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
