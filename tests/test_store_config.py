"""Тесты единого владельца config.json: слои, запись, атомарность, поиск PoB."""
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from corepy.store import config, paths

_ROOT = Path(__file__).resolve().parents[1]

_PROCESS_SAVE_SCRIPT = """
import json
import os
import sys
import time
from pathlib import Path

from corepy.store import paths

paths.BUNDLE = sys.argv[1]
paths.WRITABLE = sys.argv[2]
from corepy.store import config

_real_dump = json.dump
_real_dumps = json.dumps
_real_replace = os.replace


def _slow_dump(*args, **kwargs):
    time.sleep(0.2)
    return _real_dump(*args, **kwargs)


def _slow_dumps(*args, **kwargs):
    time.sleep(0.2)
    return _real_dumps(*args, **kwargs)


def _slow_replace(src, dst):
    time.sleep(0.2)
    return _real_replace(src, dst)


json.dump = _slow_dump
json.dumps = _slow_dumps
os.replace = _slow_replace

Path(sys.argv[3]).write_text("ready", encoding="utf-8")
deadline = time.time() + 30
while not Path(sys.argv[4]).exists():
    if time.time() > deadline:
        raise SystemExit("start timeout")
    time.sleep(0.005)
config.save({sys.argv[5]: sys.argv[6]})
"""


@pytest.fixture
def roots(monkeypatch, tmp_path):
    """Временно подменяет BUNDLE и WRITABLE, чтобы не трогать данные оператора."""
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))
    return bundle, writable


def _write_config(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _names_without_lock(writable):
    """Имена файлов в WRITABLE без ожидаемого config.lock."""
    return sorted(path.name for path in writable.iterdir() if path.name != "config.lock")


def _make_lua51_dir(directory):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "lua51.dll").write_bytes(b"")


def test_user_and_bundled_paths_point_to_temporary_roots(roots):
    bundle, writable = roots

    assert config.user_path() == os.path.join(str(writable), "config.json")
    assert config.bundled_path() == os.path.join(str(bundle), "config.json")
    store = config.ConfigStore()
    assert store.user_path() == config.user_path()
    assert store.bundled_path() == config.bundled_path()


def test_load_without_config_files_returns_defaults(roots):
    _bundle, _writable = roots

    assert config.load() == dict(config.DEFAULTS)


def test_load_merges_defaults_then_bundled_then_user(roots):
    bundle, writable = roots
    _write_config(
        bundle / "config.json",
        {"league": "Упакованная лига", "buildPath": "bundle.xml", "onlyBundled": "да"},
    )
    _write_config(
        writable / "config.json",
        {"league": "Пользовательская лига", "onlyUser": 1},
    )

    expected = {
        **config.DEFAULTS,
        "league": "Пользовательская лига",
        "buildPath": "bundle.xml",
        "onlyBundled": "да",
        "onlyUser": 1,
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_without_user_file_uses_bundled_and_defaults(roots):
    bundle, _writable = roots
    _write_config(bundle / "config.json", {"league": "Упакованная лига", "onlyBundled": 1})

    assert config.load() == {**config.DEFAULTS, "league": "Упакованная лига", "onlyBundled": 1}


def test_load_without_bundled_file_uses_user_and_defaults(roots):
    _bundle, writable = roots
    _write_config(writable / "config.json", {"league": "Пользовательская лига", "onlyUser": 1})

    assert config.load() == {
        **config.DEFAULTS,
        "league": "Пользовательская лига",
        "onlyUser": 1,
    }


def test_load_ignores_broken_and_non_dict_json(roots):
    bundle, writable = roots
    (bundle / "config.json").write_text("{не json", encoding="utf-8")
    _write_config(writable / "config.json", {"league": "Лига пользователя"})

    assert config.load() == {**config.DEFAULTS, "league": "Лига пользователя"}

    (bundle / "config.json").write_text(json.dumps(["не", "словарь"]), encoding="utf-8")
    (writable / "config.json").write_text(json.dumps("не словарь"), encoding="utf-8")

    assert config.load() == dict(config.DEFAULTS)


def test_load_user_pob_path_wins_over_user_pob_dir(roots):
    bundle, writable = roots
    _write_config(
        bundle / "config.json",
        {"pobPath": "bundle-pob-path", "pobDir": "bundle-pob-dir"},
    )
    _write_config(
        writable / "config.json",
        {"pobPath": "user-pob-path", "pobDir": "user-pob-dir"},
    )

    expected = {
        **config.DEFAULTS,
        "pobPath": "user-pob-path",
        "pobDir": "user-pob-dir",
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_user_pob_dir_used_when_user_pob_path_is_blank(roots):
    _bundle, writable = roots
    _write_config(
        writable / "config.json",
        {"pobPath": "", "pobDir": "user-pob-dir"},
    )

    expected = {
        **config.DEFAULTS,
        "pobPath": "user-pob-dir",
        "pobDir": "user-pob-dir",
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_user_pob_dir_used_when_user_pob_path_is_none(roots):
    _bundle, writable = roots
    _write_config(
        writable / "config.json",
        {"pobPath": None, "pobDir": "user-pob-dir"},
    )

    expected = {
        **config.DEFAULTS,
        "pobPath": "user-pob-dir",
        "pobDir": "user-pob-dir",
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_user_pob_dir_wins_over_bundled_pob_path(roots):
    bundle, writable = roots
    _write_config(bundle / "config.json", {"pobPath": "bundle-pob-path"})
    _write_config(writable / "config.json", {"pobDir": "user-pob-dir"})

    expected = {
        **config.DEFAULTS,
        "pobPath": "user-pob-dir",
        "pobDir": "user-pob-dir",
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_bundled_pob_path_wins_over_bundled_pob_dir_without_user_paths(roots):
    bundle, writable = roots
    _write_config(
        bundle / "config.json",
        {"pobPath": "bundle-pob-path", "pobDir": "bundle-pob-dir"},
    )
    _write_config(writable / "config.json", {"league": "Лига пользователя"})

    expected = {
        **config.DEFAULTS,
        "league": "Лига пользователя",
        "pobPath": "bundle-pob-path",
        "pobDir": "bundle-pob-dir",
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_bundled_pob_dir_used_when_bundled_pob_path_absent(roots):
    bundle, writable = roots
    _write_config(bundle / "config.json", {"pobDir": "bundle-pob-dir"})
    _write_config(writable / "config.json", {"league": "Лига пользователя"})

    expected = {
        **config.DEFAULTS,
        "league": "Лига пользователя",
        "pobPath": "bundle-pob-dir",
        "pobDir": "bundle-pob-dir",
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_bundled_pob_path_used_when_user_paths_are_blank(roots):
    bundle, writable = roots
    _write_config(
        bundle / "config.json",
        {"pobPath": "bundle-pob-path", "pobDir": "bundle-pob-dir"},
    )
    _write_config(
        writable / "config.json",
        {"pobPath": "", "pobDir": None, "league": "Лига пользователя"},
    )

    expected = {
        **config.DEFAULTS,
        "league": "Лига пользователя",
        "pobPath": "bundle-pob-path",
        "pobDir": None,
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_bundled_pob_dir_used_when_user_paths_are_blank(roots):
    bundle, writable = roots
    _write_config(bundle / "config.json", {"pobDir": "bundle-pob-dir"})
    _write_config(
        writable / "config.json",
        {"pobPath": None, "pobDir": "", "league": "Лига пользователя"},
    )

    expected = {
        **config.DEFAULTS,
        "league": "Лига пользователя",
        "pobPath": "bundle-pob-dir",
        "pobDir": "",
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_pob_path_is_none_when_both_layers_have_blank_paths(roots):
    bundle, writable = roots
    _write_config(
        bundle / "config.json",
        {"pobPath": "", "pobDir": None, "league": "Упакованная лига"},
    )
    _write_config(
        writable / "config.json",
        {"pobPath": None, "pobDir": "", "onlyUser": 1},
    )

    expected = {
        **config.DEFAULTS,
        "league": "Упакованная лига",
        "pobPath": None,
        "pobDir": "",
        "onlyUser": 1,
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_keeps_other_and_unknown_keys_from_both_layers(roots):
    bundle, writable = roots
    _write_config(
        bundle / "config.json",
        {
            "triggerMin": 1,
            "triggerMax": 100,
            "divineRate": 12.5,
            "overlayEnabled": False,
            "overlayLocked": False,
            "overlayX": 10,
            "overlayY": 20,
            "buildPath": "bundle.xml",
            "unknownBundled": "да",
            "pobPath": "bundle-pob-path",
        },
    )
    _write_config(
        writable / "config.json",
        {
            "triggerMax": 200,
            "overlayEnabled": True,
            "overlayY": 25,
            "unknownUser": 1,
            "pobDir": "user-pob-dir",
        },
    )

    expected = {
        **config.DEFAULTS,
        "triggerMin": 1,
        "triggerMax": 200,
        "divineRate": 12.5,
        "overlayEnabled": True,
        "overlayLocked": False,
        "overlayX": 10,
        "overlayY": 25,
        "buildPath": "bundle.xml",
        "unknownBundled": "да",
        "unknownUser": 1,
        "pobPath": "user-pob-dir",
        "pobDir": "user-pob-dir",
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_broken_user_config_falls_back_to_bundled_pob_dir(roots):
    bundle, writable = roots
    _write_config(bundle / "config.json", {"pobDir": "bundle-pob-dir"})
    (writable / "config.json").write_text("{не json", encoding="utf-8")

    expected = {
        **config.DEFAULTS,
        "pobPath": "bundle-pob-dir",
        "pobDir": "bundle-pob-dir",
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_non_dict_user_config_falls_back_to_bundled_pob_path(roots):
    bundle, writable = roots
    _write_config(
        bundle / "config.json",
        {"pobPath": "bundle-pob-path", "league": "Упакованная лига"},
    )
    (writable / "config.json").write_text(json.dumps(["не", "словарь"]), encoding="utf-8")

    expected = {
        **config.DEFAULTS,
        "league": "Упакованная лига",
        "pobPath": "bundle-pob-path",
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_load_keeps_pob_dir_value_verbatim(roots):
    _bundle, writable = roots
    raw_path = "  C:\\PoB\\PathOfBuilding\\  "
    _write_config(writable / "config.json", {"pobDir": raw_path})

    expected = {
        **config.DEFAULTS,
        "pobPath": raw_path,
        "pobDir": raw_path,
    }
    assert config.load() == expected
    assert config.ConfigStore().load() == expected


def test_defaults_have_no_pob_dir_key():
    assert config.DEFAULTS == {
        "pobPath": None,
        "league": "Conquerors of Wraeclast",
        "overlayEnabled": True,
        "overlayLocked": True,
        "overlayX": None,
        "overlayY": None,
        "buildPath": None,
    }
    assert "pobDir" not in config.DEFAULTS


def test_save_creates_missing_writable_directory(monkeypatch, tmp_path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    writable = tmp_path / "nested" / "writable"
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    result = config.save(changes={"league": "Новая лига"})

    assert result == {**config.DEFAULTS, "league": "Новая лига"}
    assert json.loads((writable / "config.json").read_text(encoding="utf-8")) == {
        "league": "Новая лига"
    }


def test_save_writes_only_user_file_and_returns_merged_config(roots):
    bundle, writable = roots
    bundled = bundle / "config.json"
    _write_config(bundled, {"league": "Упакованная лига", "unknownBundled": True})
    bundled_bytes = bundled.read_bytes()

    result = config.save(changes={"league": "Новая лига", "overlayX": 15})

    user = writable / "config.json"
    assert json.loads(user.read_text(encoding="utf-8")) == {
        "league": "Новая лига",
        "overlayX": 15,
    }
    assert bundled.read_bytes() == bundled_bytes
    assert _names_without_lock(writable) == ["config.json"]
    assert result == {
        **config.DEFAULTS,
        "league": "Новая лига",
        "overlayX": 15,
        "unknownBundled": True,
    }
    assert config.load() == result


def test_save_preserves_foreign_keys_and_none_removes_key(roots):
    _bundle, writable = roots
    user = writable / "config.json"
    _write_config(
        user,
        {"league": "Старая лига", "triggerMin": 1, "triggerMax": 10, "keep": "да"},
    )

    result = config.save(changes={"league": "Новая лига", "triggerMax": None, "absent": None})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"league": "Новая лига", "triggerMin": 1, "keep": "да"}
    assert "triggerMax" not in saved
    assert "absent" not in saved
    assert result == {**config.DEFAULTS, "league": "Новая лига", "triggerMin": 1, "keep": "да"}


def test_save_none_of_missing_key_does_not_add_it(roots):
    _bundle, writable = roots

    result = config.save(changes={"pobPath": None})

    assert json.loads((writable / "config.json").read_text(encoding="utf-8")) == {}
    assert result == dict(config.DEFAULTS)


def test_config_store_class_saves_only_user_file(roots):
    bundle, writable = roots
    _write_config(bundle / "config.json", {"league": "Упакованная лига", "onlyBundled": 1})
    _write_config(writable / "config.json", {"onlyUser": 2})
    store = config.ConfigStore()

    result = store.save(changes={"league": "Новая лига"})

    assert json.loads((writable / "config.json").read_text(encoding="utf-8")) == {
        "onlyUser": 2,
        "league": "Новая лига",
    }
    assert result == {
        **config.DEFAULTS,
        "league": "Новая лига",
        "onlyBundled": 1,
        "onlyUser": 2,
    }
    assert store.load() == result


def test_save_keeps_existing_file_and_removes_temp_on_replace_error(monkeypatch, roots):
    bundle, writable = roots
    bundled = bundle / "config.json"
    _write_config(bundled, {"league": "Упакованная лига", "unknownBundled": 1})
    bundled_bytes = bundled.read_bytes()
    user = writable / "config.json"
    _write_config(user, {"league": "Исходная лига", "keep": True})
    original = user.read_bytes()
    real_replace = os.replace

    def fail_replace(_src, _dst):
        raise OSError("сбой замены")

    monkeypatch.setattr(os, "replace", fail_replace)

    with pytest.raises(OSError, match="сбой замены"):
        config.save(changes={"league": "Новая лига"})

    assert user.read_bytes() == original
    assert bundled.read_bytes() == bundled_bytes
    assert _names_without_lock(writable) == ["config.json"]
    assert json.loads(user.read_text(encoding="utf-8")) == {
        "league": "Исходная лига",
        "keep": True,
    }

    monkeypatch.setattr(os, "replace", real_replace)
    result = config.save(changes={"league": "Новая лига"})

    assert result == {
        **config.DEFAULTS,
        "league": "Новая лига",
        "keep": True,
        "unknownBundled": 1,
    }
    assert json.loads(user.read_text(encoding="utf-8")) == {
        "league": "Новая лига",
        "keep": True,
    }
    assert _names_without_lock(writable) == ["config.json"]


def test_save_keeps_existing_file_and_removes_temp_on_write_error(monkeypatch, roots):
    _bundle, writable = roots
    user = writable / "config.json"
    _write_config(user, {"league": "Исходная лига", "keep": True})
    original = user.read_bytes()
    real_dump = json.dump
    real_dumps = json.dumps

    def fail_dump(*_args, **_kwargs):
        raise OSError("сбой записи")

    monkeypatch.setattr(json, "dump", fail_dump)
    monkeypatch.setattr(json, "dumps", fail_dump)

    with pytest.raises(OSError, match="сбой записи"):
        config.save(changes={"league": "Новая лига"})

    assert user.read_bytes() == original
    assert _names_without_lock(writable) == ["config.json"]

    monkeypatch.setattr(json, "dump", real_dump)
    monkeypatch.setattr(json, "dumps", real_dumps)
    result = config.save(changes={"league": "Новая лига"})

    assert result == {**config.DEFAULTS, "league": "Новая лига", "keep": True}
    assert json.loads(user.read_text(encoding="utf-8")) == {
        "league": "Новая лига",
        "keep": True,
    }
    assert _names_without_lock(writable) == ["config.json"]


def test_save_migrates_user_pob_dir_to_pob_path(roots):
    _bundle, writable = roots
    user = writable / "config.json"
    _write_config(user, {"pobDir": "/old", "keep": 1})

    result = config.save(changes={"league": "L"})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"pobPath": "/old", "keep": 1, "league": "L"}
    assert "pobDir" not in saved
    assert result == {**config.DEFAULTS, "pobPath": "/old", "keep": 1, "league": "L"}
    assert config.load() == result


def test_save_migrates_user_pob_dir_when_user_pob_path_is_blank(roots):
    _bundle, writable = roots
    user = writable / "config.json"
    _write_config(user, {"pobPath": "", "pobDir": "/old", "keep": 1})

    result = config.save(changes={"league": "L"})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"pobPath": "/old", "keep": 1, "league": "L"}
    assert "pobDir" not in saved
    assert result == {**config.DEFAULTS, "pobPath": "/old", "keep": 1, "league": "L"}


def test_save_migrates_user_pob_dir_when_user_pob_path_is_none(roots):
    _bundle, writable = roots
    user = writable / "config.json"
    _write_config(user, {"pobPath": None, "pobDir": "/old", "keep": 1})

    result = config.save(changes={"league": "L"})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"pobPath": "/old", "keep": 1, "league": "L"}
    assert "pobDir" not in saved
    assert result == {**config.DEFAULTS, "pobPath": "/old", "keep": 1, "league": "L"}


def test_save_without_changes_still_migrates_user_pob_dir(roots):
    _bundle, writable = roots
    user = writable / "config.json"
    _write_config(user, {"pobDir": "/old", "keep": 1})

    result = config.save(changes={})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"pobPath": "/old", "keep": 1}
    assert "pobDir" not in saved
    assert result == {**config.DEFAULTS, "pobPath": "/old", "keep": 1}


def test_save_keeps_user_pob_path_over_user_pob_dir(roots):
    _bundle, writable = roots
    user = writable / "config.json"
    _write_config(
        user,
        {"pobPath": "/old2", "pobDir": "/old", "triggerMin": 1},
    )

    result = config.save(changes={"triggerMax": 10})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"pobPath": "/old2", "triggerMin": 1, "triggerMax": 10}
    assert "pobDir" not in saved
    assert result == {
        **config.DEFAULTS,
        "pobPath": "/old2",
        "triggerMin": 1,
        "triggerMax": 10,
    }


def test_save_explicit_pob_path_wins_over_user_pob_dir(roots):
    _bundle, writable = roots
    user = writable / "config.json"
    _write_config(user, {"pobDir": "/old", "keep": 1})

    result = config.save(changes={"pobPath": "/new"})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"pobPath": "/new", "keep": 1}
    assert "pobDir" not in saved
    assert result == {**config.DEFAULTS, "pobPath": "/new", "keep": 1}


def test_save_none_pob_path_clears_user_values_and_uses_bundled(
    roots, monkeypatch, tmp_path
):
    bundle, writable = roots
    bundled_pob = tmp_path / "bundled-pob"
    _make_lua51_dir(bundled_pob)
    _write_config(bundle / "config.json", {"pobPath": str(bundled_pob)})
    user = writable / "config.json"
    _write_config(
        user,
        {"pobPath": "/user-path", "pobDir": "/user-dir", "keep": 1},
    )

    def fail_detect():
        raise AssertionError("detect_pob не должен вызываться")

    monkeypatch.setattr(config, "detect_pob", fail_detect)

    result = config.save(changes={"pobPath": None})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"keep": 1}
    assert "pobPath" not in saved
    assert "pobDir" not in saved
    assert result == {**config.DEFAULTS, "pobPath": str(bundled_pob), "keep": 1}
    assert config.load() == result
    assert config.effective_pob_path() == str(bundled_pob)


def test_save_empty_pob_path_clears_user_values_and_falls_back_to_detect(
    roots, monkeypatch
):
    bundle, writable = roots
    _write_config(bundle / "config.json", {"league": "Упакованная"})
    user = writable / "config.json"
    _write_config(
        user,
        {"pobPath": "/user-path", "pobDir": "/user-dir", "keep": 1},
    )
    monkeypatch.setattr(config, "detect_pob", lambda: "найденный PoB")

    result = config.save(changes={"pobPath": ""})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"keep": 1}
    assert "pobPath" not in saved
    assert "pobDir" not in saved
    assert result == {
        **config.DEFAULTS,
        "league": "Упакованная",
        "keep": 1,
    }
    assert config.load() == result
    assert config.effective_pob_path() == "найденный PoB"


def test_save_migration_and_clear_preserve_foreign_and_unknown_keys(roots):
    _bundle, writable = roots
    user = writable / "config.json"
    foreign = {
        "triggerMin": 1,
        "triggerMax": 500,
        "keep": "да",
        "unknown": {"nested": [1, 2]},
    }
    _write_config(user, {"pobDir": "/old", **foreign})

    result = config.save(changes={"league": "L"})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"pobPath": "/old", "league": "L", **foreign}
    assert result == {
        **config.DEFAULTS,
        "pobPath": "/old",
        "league": "L",
        **foreign,
    }

    result = config.save(changes={"pobPath": None})

    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"league": "L", **foreign}
    assert "pobPath" not in saved
    assert "pobDir" not in saved
    assert result == {**config.DEFAULTS, "league": "L", **foreign}


def test_save_frozen_layout_writes_only_writable_and_skips_bundled_pob_dir(roots):
    bundle, writable = roots
    bundled = bundle / "config.json"
    _write_config(
        bundled,
        {
            "league": "Упакованная лига",
            "pobPath": "bundle-pob-path",
            "pobDir": "bundle-pob-dir",
            "unknownBundled": True,
        },
    )
    bundled_bytes = bundled.read_bytes()

    result = config.save(changes={"league": "Новая лига", "keep": 1})

    user = writable / "config.json"
    assert user.exists()
    saved = json.loads(user.read_text(encoding="utf-8"))
    assert saved == {"league": "Новая лига", "keep": 1}
    assert "pobPath" not in saved
    assert "pobDir" not in saved
    assert bundled.read_bytes() == bundled_bytes
    assert sorted(path.name for path in bundle.iterdir()) == ["config.json"]
    assert _names_without_lock(writable) == ["config.json"]
    assert result == {
        **config.DEFAULTS,
        "league": "Новая лига",
        "keep": 1,
        "unknownBundled": True,
        "pobPath": "bundle-pob-path",
        "pobDir": "bundle-pob-dir",
    }


def test_save_replaces_broken_or_non_dict_user_config(roots):
    _bundle, writable = roots
    user = writable / "config.json"
    user.write_text("{не json", encoding="utf-8")

    result = config.save(changes={"league": "L"})

    assert json.loads(user.read_text(encoding="utf-8")) == {"league": "L"}
    assert result == {**config.DEFAULTS, "league": "L"}

    user.write_text(json.dumps(["не", "словарь"]), encoding="utf-8")

    result = config.save(changes={"keep": 1})

    assert json.loads(user.read_text(encoding="utf-8")) == {"keep": 1}
    assert result == {**config.DEFAULTS, "keep": 1}


def test_save_concurrent_threads_keep_all_changes(monkeypatch, roots):
    _bundle, writable = roots
    _write_config(writable / "config.json", {"keep": "да", "triggerMin": 1})
    real_dump = json.dump
    real_dumps = json.dumps

    def slow_dump(*args, **kwargs):
        time.sleep(0.1)
        return real_dump(*args, **kwargs)

    def slow_dumps(*args, **kwargs):
        time.sleep(0.1)
        return real_dumps(*args, **kwargs)

    monkeypatch.setattr(json, "dump", slow_dump)
    monkeypatch.setattr(json, "dumps", slow_dumps)

    count = 5
    barrier = threading.Barrier(count)

    def save_key(index):
        barrier.wait(timeout=10)
        return config.save({f"thread-{index}": index})

    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [pool.submit(save_key, index) for index in range(count)]
        for future in futures:
            future.result(timeout=30)

    saved = json.loads((writable / "config.json").read_text(encoding="utf-8"))
    assert saved == {
        "keep": "да",
        "triggerMin": 1,
        **{f"thread-{index}": index for index in range(count)},
    }


def test_save_concurrent_processes_keep_all_changes(roots, tmp_path):
    bundle, writable = roots
    _write_config(writable / "config.json", {"keep": "да", "triggerMin": 1})
    go = tmp_path / "go"
    ready = []
    processes = []
    for index in range(2):
        ready_path = tmp_path / f"ready-{index}"
        ready.append(ready_path)
        processes.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    _PROCESS_SAVE_SCRIPT,
                    str(bundle),
                    str(writable),
                    str(ready_path),
                    str(go),
                    f"process-{index}",
                    f"value-{index}",
                ],
                cwd=str(_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        )
    deadline = time.monotonic() + 30
    while not all(path.exists() for path in ready):
        if any(
            process.poll() is not None and not path.exists()
            for process, path in zip(processes, ready, strict=True)
        ):
            break
        if time.monotonic() > deadline:
            break
        time.sleep(0.01)
    if not all(path.exists() for path in ready):
        for process in processes:
            if process.poll() is None:
                process.kill()
        messages = [process.communicate()[1] for process in processes]
        pytest.fail(f"процессы не дошли до сохранения: {messages}")

    go.write_text("go", encoding="utf-8")
    for process in processes:
        try:
            _out, err = process.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            pytest.fail("сохранение в процессе зависло")
        assert process.returncode == 0, err

    saved = json.loads((writable / "config.json").read_text(encoding="utf-8"))
    assert saved == {
        "keep": "да",
        "triggerMin": 1,
        "process-0": "value-0",
        "process-1": "value-1",
    }


def test_get_reads_merged_config_and_fallback(roots):
    bundle, writable = roots
    _write_config(bundle / "config.json", {"onlyBundled": "из упаковки"})
    _write_config(writable / "config.json", {"league": "Лига пользователя", "unknown": 5})

    assert config.get(key="league") == "Лига пользователя"
    assert config.get(key="onlyBundled") == "из упаковки"
    assert config.get(key="absent", default="запас") == "запас"
    assert config.get(key="absent") is None


@pytest.mark.usefixtures("real_detect_pob")
def test_detect_pob_returns_candidate_with_lua51_dll(monkeypatch, tmp_path):
    pob_dir = tmp_path / "pob"
    _make_lua51_dir(pob_dir)
    monkeypatch.setenv("PAWN_POB", str(pob_dir))

    assert config.detect_pob() == str(pob_dir)


@pytest.mark.usefixtures("real_detect_pob")
def test_detect_pob_skips_candidate_without_lua51_dll(monkeypatch, tmp_path):
    without_dll = tmp_path / "without-dll"
    without_dll.mkdir()
    local = tmp_path / "local"
    found = local / "Programs" / "PathOfBuilding-PoE2"
    _make_lua51_dir(found)
    monkeypatch.setenv("PAWN_POB", str(without_dll))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setenv("PROGRAMFILES", str(tmp_path / "program-files"))
    monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path / "program-files-x86"))

    assert config.detect_pob() == str(found)


@pytest.mark.usefixtures("real_detect_pob")
def test_detect_pob_returns_none_when_lua51_dll_missing(monkeypatch, tmp_path):
    monkeypatch.delenv("PAWN_POB", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("PROGRAMFILES", str(tmp_path / "program-files"))
    monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path / "program-files-x86"))
    monkeypatch.setattr(os.path, "exists", lambda _path: False)

    assert config.detect_pob() is None


def test_effective_pob_path_uses_configured_path_with_lua51_dll(roots, monkeypatch, tmp_path):
    _bundle, writable = roots
    pob_dir = tmp_path / "pob"
    _make_lua51_dir(pob_dir)
    _write_config(writable / "config.json", {"pobPath": str(pob_dir)})

    def fail_detect():
        raise AssertionError("detect_pob не должен вызываться")

    monkeypatch.setattr(config, "detect_pob", fail_detect)

    assert config.effective_pob_path() == str(pob_dir)


def test_effective_pob_path_falls_back_when_configured_path_lacks_lua51_dll(
    roots, monkeypatch, tmp_path
):
    _bundle, writable = roots
    pob_dir = tmp_path / "pob"
    pob_dir.mkdir()
    _write_config(writable / "config.json", {"pobPath": str(pob_dir)})
    monkeypatch.setattr(config, "detect_pob", lambda: "найденный PoB")

    assert config.effective_pob_path() == "найденный PoB"


def test_effective_pob_path_falls_back_when_pob_path_absent(roots, monkeypatch):
    _bundle, _writable = roots
    monkeypatch.setattr(config, "detect_pob", lambda: "найденный PoB")

    assert config.effective_pob_path() == "найденный PoB"


def test_effective_pob_path_uses_user_pob_dir_with_lua51_dll(roots, monkeypatch, tmp_path):
    _bundle, writable = roots
    pob_dir = tmp_path / "user-pob"
    _make_lua51_dir(pob_dir)
    _write_config(writable / "config.json", {"pobDir": str(pob_dir)})

    def fail_detect():
        raise AssertionError("detect_pob не должен вызываться")

    monkeypatch.setattr(config, "detect_pob", fail_detect)

    assert config.effective_pob_path() == str(pob_dir)


def test_effective_pob_path_uses_bundled_pob_dir_with_lua51_dll(roots, monkeypatch, tmp_path):
    bundle, _writable = roots
    pob_dir = tmp_path / "bundled-pob"
    _make_lua51_dir(pob_dir)
    _write_config(bundle / "config.json", {"pobDir": str(pob_dir)})

    def fail_detect():
        raise AssertionError("detect_pob не должен вызываться")

    monkeypatch.setattr(config, "detect_pob", fail_detect)

    assert config.effective_pob_path() == str(pob_dir)


def test_effective_pob_path_user_pob_dir_wins_over_bundled_pob_path_with_lua51_dll(
    roots, monkeypatch, tmp_path
):
    bundle, writable = roots
    user_pob = tmp_path / "user-pob"
    bundled_pob = tmp_path / "bundled-pob"
    _make_lua51_dir(user_pob)
    _make_lua51_dir(bundled_pob)
    _write_config(bundle / "config.json", {"pobPath": str(bundled_pob)})
    _write_config(writable / "config.json", {"pobDir": str(user_pob)})

    def fail_detect():
        raise AssertionError("detect_pob не должен вызываться")

    monkeypatch.setattr(config, "detect_pob", fail_detect)

    assert config.effective_pob_path() == str(user_pob)


def test_effective_pob_path_falls_back_when_user_pob_dir_lacks_lua51_dll(
    roots, monkeypatch, tmp_path
):
    _bundle, writable = roots
    pob_dir = tmp_path / "user-pob"
    pob_dir.mkdir()
    _write_config(writable / "config.json", {"pobDir": str(pob_dir)})
    monkeypatch.setattr(config, "detect_pob", lambda: "найденный PoB")

    assert config.effective_pob_path() == "найденный PoB"


def test_effective_pob_path_falls_back_when_bundled_pob_dir_lacks_lua51_dll(
    roots, monkeypatch, tmp_path
):
    bundle, _writable = roots
    pob_dir = tmp_path / "bundled-pob"
    pob_dir.mkdir()
    _write_config(bundle / "config.json", {"pobDir": str(pob_dir)})
    monkeypatch.setattr(config, "detect_pob", lambda: "найденный PoB")

    assert config.effective_pob_path() == "найденный PoB"


def test_effective_pob_path_falls_back_when_pob_dir_is_blank(roots, monkeypatch):
    _bundle, writable = roots
    _write_config(writable / "config.json", {"pobDir": ""})
    monkeypatch.setattr(config, "detect_pob", lambda: "найденный PoB")

    assert config.effective_pob_path() == "найденный PoB"
