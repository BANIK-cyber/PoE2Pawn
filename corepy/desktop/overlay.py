"""Единая команда запуска отдельного процесса оверлея."""
import json
import sys

from corepy.store import paths


def overlay_command(payload, *, frozen=None):
    """Собирает команду запуска окна оверлея с переданными данными.

    В собранном .exe процесс запускается флагом --overlay у самого
    интерпретатора, из исходников — модулем corepy.overlay_app. По умолчанию
    режим берётся из путей приложения.
    """
    if frozen is None:
        frozen = paths.FROZEN
    arg = json.dumps(payload, ensure_ascii=False)
    if frozen:
        return [sys.executable, "--overlay", arg]
    return [sys.executable, "-m", "corepy.overlay_app", arg]
