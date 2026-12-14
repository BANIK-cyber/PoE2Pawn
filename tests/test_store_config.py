"""Тесты единого владельца config.json: слои, запись, атомарность, поиск PoB."""
import json
import os

import pytest

from corepy.store import config, paths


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
    assert sorted(p.name for p in writable.iterdir()) == ["config.json"]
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

    def fail_replace(_src, _dst):
        raise OSError("сбой замены")

    monkeypatch.setattr(os, "replace", fail_replace)

    with pytest.raises(OSError, match="сбой замены"):
        config.save(changes={"league": "Новая лига"})

    assert user.read_bytes() == original
    assert bundled.read_bytes() == bundled_bytes
    assert sorted(p.name for p in writable.iterdir()) == ["config.json"]
    assert json.loads(user.read_text(encoding="utf-8")) == {
        "league": "Исходная лига",
        "keep": True,
    }


def test_save_keeps_existing_file_and_removes_temp_on_write_error(monkeypatch, roots):
    _bundle, writable = roots
    user = writable / "config.json"
    _write_config(user, {"league": "Исходная лига", "keep": True})
    original = user.read_bytes()

    def fail_dump(*_args, **_kwargs):
        raise OSError("сбой записи")

    monkeypatch.setattr(json, "dump", fail_dump)
    monkeypatch.setattr(json, "dumps", fail_dump)

    with pytest.raises(OSError, match="сбой записи"):
        config.save(changes={"league": "Новая лига"})

    assert user.read_bytes() == original
    assert sorted(p.name for p in writable.iterdir()) == ["config.json"]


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
