"""Запись наборов данных data/bases.json и data/gems.json."""
import contextlib
import json
import os
import tempfile
from datetime import datetime

from . import paths


def _read_envelope(path):
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except Exception:  # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def _write_atomic(path, data, **dump_args):
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(
            dir=os.path.dirname(path), prefix=".tmp-", suffix=".json"
        )
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, **dump_args)
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            with contextlib.suppress(OSError):
                os.remove(tmp_path)


class Datasets:
    """Единственный писатель пользовательских наборов баз и камней."""

    def write_bases(self, bases: dict):
        existing = _read_envelope(paths.data_file("bases.json"))
        existing["generatedAt"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        existing["count"] = len(bases)
        existing["bases"] = bases
        _write_atomic(
            paths.data_write("bases.json"),
            existing,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return len(bases)

    def write_gems(self, rows: dict):
        _write_atomic(
            paths.data_write("gems.json"),
            rows,
            ensure_ascii=False,
            indent=1,
        )
        return len(rows)


_DATASETS = Datasets()


def write_bases(bases: dict):
    return _DATASETS.write_bases(bases)


def write_gems(rows: dict):
    return _DATASETS.write_gems(rows)
