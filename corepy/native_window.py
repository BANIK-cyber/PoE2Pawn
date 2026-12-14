"""Нативное окно приложения на WebView2 (через pywebview).

Если WebView2 недоступен — вызывающий код откатывается на окно браузера.
"""
import os
import sys
import threading
import time
import urllib.request

BASE = "http://127.0.0.1:8788"


def _wait_server(timeout=40.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE}/api/status", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:  # noqa: BLE001
            time.sleep(0.4)
    return False


def run(host="127.0.0.1", port=8788, title="PoE2Pawn"):
    """Поднимает сервер в фоне и открывает нативное окно.

    Возвращает True, если окно было показано (и закрыто пользователем),
    False — если нативное окно недоступно.
    """
    # pywebview вычисляет базовый путь при импорте и ищет рядом папку tools/.
    # Ядро к этому моменту уже перешло в папку PoB, поэтому каталог выставляем
    # ДО импорта webview.
    from corepy.store import paths
    workdir = paths.WRITABLE
    os.makedirs(os.path.join(workdir, "tools"), exist_ok=True)
    previous = os.getcwd()
    os.chdir(workdir)

    try:
        import webview
    except Exception:  # noqa: BLE001
        os.chdir(previous)
        return False

    import uvicorn
    from corepy.main import app

    def serve():
        uvicorn.run(app, host=host, port=port, log_level="warning")

    server = threading.Thread(target=serve, daemon=True)
    server.start()

    if not _wait_server():
        return False

    try:
        webview.create_window(title, BASE + "/", width=1240, height=860,
                              min_size=(900, 620), background_color="#11100B")
        webview.start()
        return True
    except Exception:  # noqa: BLE001
        return False
    finally:
        try:
            os.chdir(previous)
        except Exception:  # noqa: BLE001
            pass
