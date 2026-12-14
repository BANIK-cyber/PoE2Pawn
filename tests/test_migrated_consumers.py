"""Потребители, переведённые на corepy.store и corepy.engine в этапе 2.1.

Тесты офлайн: движок подменяется на уровне модуля, пути и конфиг уводятся во
временные каталоги, Lua, сеть и данные оператора не используются.
"""
import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from corepy.store import paths


@pytest.fixture
def launcher():
    from corepy.desktop import launcher as module

    return module


@pytest.fixture
def native_window():
    from corepy.desktop import native_window as module

    return module


def test_measure_delegates_item_equip_and_calc_many_to_engine(monkeypatch):
    from corepy.calc import dev as devmod

    equip_calls = []
    calc_calls = []

    def fake_equip(xml_text, item_text, slot):
        equip_calls.append((xml_text, item_text, slot))
        return f"{xml_text}<Equipped slot=\"{slot}\"/>"

    def fake_calc_many(xml_texts, workers=4):
        calc_calls.append((list(xml_texts), workers))
        return [{"dps": 120.0, "ehp": 110.0} for _ in xml_texts]

    monkeypatch.setattr(devmod, "load_gems", dict)
    build = {
        "slots": {"Ring 1": {"pobText": "Rarity: RARE\nTest Ring"}},
        "mainSkill": "Test",
        "mainSocketGroup": 0,
    }
    base = {"dps": 100.0, "ehp": 100.0}

    rows = devmod.measure(
        build,
        base,
        None,
        workers=3,
        xml_text="<PathOfBuilding2/>",
        calc_many=fake_calc_many,
        equip=fake_equip,
    )

    assert equip_calls, "измерение мода должно применять предмет через движок"
    assert {slot for _xml, _item, slot in equip_calls} == {"Ring 1"}
    assert len(calc_calls) == 1
    xml_texts, workers = calc_calls[0]
    assert xml_texts
    assert workers == 3
    assert {row["kind"] for row in rows} >= {"mod", "gem"}


def test_measure_supports_delegates_calc_many_to_engine(monkeypatch):
    from corepy.calc import dev as devmod

    calc_calls = []

    def fake_calc_many(xml_texts, workers=4):
        calc_calls.append((list(xml_texts), workers))
        return [{"dps": 120.0, "ehp": 0} for _ in xml_texts]

    monkeypatch.setattr(devmod, "support_swaps", lambda *_args: [(0, "Old", "New", "<changed/>")])
    base = {"dps": 100.0}

    rows = devmod.measure_supports(
        {"mainSkill": "Test"},
        base,
        "<PathOfBuilding2/>",
        workers=2,
        calc_many=fake_calc_many,
    )

    assert calc_calls == [(["<changed/>"], 2)]
    assert rows == [{"pos": 0, "old": "Old", "new": "New", "dps": 20.0}]


def test_measure_returns_empty_without_base_dps():
    from corepy.calc import dev as devmod

    def forbidden(*_args, **_kwargs):
        raise AssertionError("без базового DPS зависимости не вызываются")

    rows = devmod.measure(
        {},
        {"dps": 0.0, "dot": 0.0},
        None,
        xml_text="<PathOfBuilding2/>",
        calc_many=forbidden,
        equip=forbidden,
    )

    assert rows == []


def test_measure_supports_returns_empty_without_base_dps():
    from corepy.calc import dev as devmod

    def forbidden(*_args, **_kwargs):
        raise AssertionError("без базового DPS зависимости не вызываются")

    rows = devmod.measure_supports(
        {},
        {"dps": 0.0},
        "<PathOfBuilding2/>",
        calc_many=forbidden,
    )

    assert rows == []


def test_measure_supports_returns_empty_without_swaps(monkeypatch):
    from corepy.calc import dev as devmod

    def forbidden(*_args, **_kwargs):
        raise AssertionError("без замен поддержек зависимости не вызываются")

    monkeypatch.setattr(devmod, "support_swaps", lambda *_args: [])

    rows = devmod.measure_supports(
        {},
        {"dps": 100.0},
        "<PathOfBuilding2/>",
        calc_many=forbidden,
    )

    assert rows == []


def test_measure_applies_amulet_mods_through_passed_equip(monkeypatch):
    from corepy.calc import dev as devmod

    equip_calls = []
    calc_calls = []

    def fake_equip(xml_text, item_text, slot):
        equip_calls.append((xml_text, item_text, slot))
        return f"{xml_text}<Equipped slot=\"{slot}\"/>"

    def fake_calc_many(xml_texts, workers=4):
        calc_calls.append((list(xml_texts), workers))
        return [{"dps": 120.0, "ehp": 110.0} for _ in xml_texts]

    monkeypatch.setattr(devmod, "load_gems", dict)
    build = {
        "slots": {
            "Ring 1": {"pobText": "Rarity: RARE\nTest Ring"},
            "Amulet": {"pobText": "Rarity: RARE\nTest Amulet"},
        },
        "mainSkill": "Test",
        "mainSocketGroup": 0,
    }

    rows = devmod.measure(
        build,
        {"dps": 100.0, "ehp": 100.0},
        None,
        workers=2,
        xml_text="<PathOfBuilding2/>",
        calc_many=fake_calc_many,
        equip=fake_equip,
    )

    assert {slot for _xml, _item, slot in equip_calls} == {"Ring 1", "Amulet"}
    assert any(
        slot == "Amulet" and "+1 to Level of all Lightning Skills" in item_text
        for _xml, item_text, slot in equip_calls
    )
    assert len(calc_calls) == 1
    assert calc_calls[0][1] == 2
    assert rows


@pytest.mark.parametrize(
    ("mode", "expected_names"),
    [
        (
            "balanced",
            [
                "+40% к урону молнии",
                "+35% к урону заклинаний",
                "+25% к скорости каста",
            ],
        ),
        (
            "defense",
            [
                "+25% к скорости каста",
                "+35% к урону заклинаний",
                "+40% к урону молнии",
            ],
        ),
    ],
    ids=["balanced", "defense"],
)
def test_measure_sorts_mods_by_mode(monkeypatch, mode, expected_names):
    from corepy.calc import dev as devmod

    def fake_equip(xml_text, item_text, slot):
        return f"{xml_text}\n{item_text}<!-- {slot} -->"

    def fake_calc_many(xml_texts, workers=4):
        assert workers == 4
        rows = []
        for xml_text in xml_texts:
            if "40% increased Lightning Damage" in xml_text:
                rows.append({"dps": 200.0, "ehp": 100.0})
            elif "35% increased Spell Damage" in xml_text:
                rows.append({"dps": 150.0, "ehp": 200.0})
            elif "25% increased Cast Speed" in xml_text:
                rows.append({"dps": 100.0, "ehp": 300.0})
            else:
                rows.append({"dps": 100.0, "ehp": 100.0})
        return rows

    monkeypatch.setattr(devmod, "load_gems", dict)
    build = {
        "slots": {"Ring 1": {"pobText": "Rarity: RARE\nTest Ring"}},
        "mainSkill": "Test",
        "mainSocketGroup": 0,
    }

    rows = devmod.measure(
        build,
        {"dps": 100.0, "ehp": 100.0},
        None,
        xml_text="<PathOfBuilding2/>",
        mode=mode,
        calc_many=fake_calc_many,
        equip=fake_equip,
    )

    expected = [f"кольцо 1 · {name}" for name in expected_names]
    actual = [row["label"] for row in rows if row["label"] in expected]
    assert actual == expected


def test_load_gems_reads_gems_json_through_data_file(monkeypatch, tmp_path):
    from corepy.calc import dev as devmod

    gems_path = tmp_path / "gems.json"
    gems_path.write_text('{"Fireball": {"kind": "skill"}}', encoding="utf-8")
    data_file_calls = []

    def fake_data_file(name):
        data_file_calls.append(name)
        return str(gems_path)

    monkeypatch.setattr(devmod, "_gems", None)
    monkeypatch.setattr(paths, "data_file", fake_data_file)

    first = devmod.load_gems()
    second = devmod.load_gems()

    assert data_file_calls == ["gems.json"]
    assert first == {"Fireball": {"kind": "skill"}}
    assert second is first


@pytest.mark.parametrize("relative", ["corepy/calc/dev.py", "corepy/calc/whatif.py"])
def test_calc_modules_import_no_engine_market_config_or_network(relative):
    root = Path(__file__).resolve().parents[1]
    tree = ast.parse((root / relative).read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            imported.append(module)
            imported.extend(f"{module}.{alias.name}" for alias in node.names)

    forbidden = ("engine", "market", "pob_calc", "config", "socket", "requests", "urllib", "http")
    for name in imported:
        assert not any(token in name for token in forbidden), f"{relative}: запрещённый импорт {name}"


def test_launcher_appdata_reads_store_writable_path(
    monkeypatch, tmp_path, launcher
):
    writable = tmp_path / "writable"
    writable.mkdir()
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    assert launcher._appdata() == str(writable)


def test_native_window_uses_store_paths_and_falls_back_without_webview(
    monkeypatch, tmp_path, native_window
):
    writable = tmp_path / "writable"
    writable.mkdir()
    monkeypatch.setattr(paths, "WRITABLE", str(writable))
    monkeypatch.setitem(sys.modules, "webview", None)
    previous = os.getcwd()

    assert native_window.run() is False
    assert os.getcwd() == previous
    assert (writable / "tools").is_dir()


@pytest.mark.parametrize(
    ("argv", "env_value", "expected"),
    [
        (["launcher"], None, False),
        (["launcher", "--native"], None, True),
        (["launcher"], "1", True),
        (["launcher"], "0", False),
    ],
    ids=["default", "flag", "env", "env-other"],
)
def test_launcher_native_preferred_uses_flag_or_env(
    monkeypatch, argv, env_value, expected, launcher
):
    monkeypatch.setattr(sys, "argv", argv)
    if env_value is None:
        monkeypatch.delenv("PAWN_NATIVE", raising=False)
    else:
        monkeypatch.setenv("PAWN_NATIVE", env_value)

    assert launcher._native_preferred() is expected


@pytest.mark.parametrize(
    ("frozen", "flag", "arg", "expected"),
    [
        (
            False,
            "--overlay",
            None,
            [sys.executable, "-m", "corepy.overlay_app"],
        ),
        (
            False,
            "--overlay",
            '{"verdict":"yes"}',
            [sys.executable, "-m", "corepy.overlay_app", '{"verdict":"yes"}'],
        ),
        (
            False,
            "--hotkey",
            None,
            [sys.executable, "-m", "corepy.hotkey_app"],
        ),
        (
            False,
            "--hotkey",
            "ctrl+shift+d",
            [sys.executable, "-m", "corepy.hotkey_app", "ctrl+shift+d"],
        ),
        (True, "--overlay", None, [sys.executable, "--overlay"]),
        (
            True,
            "--overlay",
            '{"verdict":"yes"}',
            [sys.executable, "--overlay", '{"verdict":"yes"}'],
        ),
        (True, "--hotkey", None, [sys.executable, "--hotkey"]),
        (
            True,
            "--hotkey",
            "ctrl+shift+d",
            [sys.executable, "--hotkey", "ctrl+shift+d"],
        ),
    ],
    ids=[
        "source-overlay",
        "source-overlay-arg",
        "source-hotkey",
        "source-hotkey-arg",
        "frozen-overlay",
        "frozen-overlay-arg",
        "frozen-hotkey",
        "frozen-hotkey-arg",
    ],
)
def test_launcher_spawn_self_builds_process_command(
    monkeypatch, frozen, flag, arg, expected, launcher
):
    launched = []
    monkeypatch.setattr(
        subprocess,
        "Popen",
        lambda cmd, **kwargs: launched.append((cmd, kwargs)),
    )
    if frozen:
        monkeypatch.setattr(sys, "frozen", True, raising=False)
    else:
        monkeypatch.delattr(sys, "frozen", raising=False)

    launcher._spawn_self(flag, arg)

    assert launched == [(expected, {"creationflags": 0x08000000})]


def test_launcher_main_overlay_flag_runs_desktop_overlay_app(monkeypatch, launcher):
    from corepy.desktop import overlay_app

    calls = []

    def fake_main():
        calls.append(list(sys.argv))

    monkeypatch.setattr(overlay_app, "main", fake_main)
    monkeypatch.setattr(
        sys, "argv", ["launcher", "--overlay", '{"verdict": "yes"}']
    )

    assert launcher.main() == 0
    assert calls == [["overlay_app", '{"verdict": "yes"}']]


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--hotkey"], "ctrl+shift+d"),
        (["--hotkey", "ctrl+shift+o"], "ctrl+shift+o"),
    ],
    ids=["default-key", "explicit-key"],
)
def test_launcher_main_hotkey_flag_runs_desktop_hotkey_app(
    monkeypatch, args, expected, launcher
):
    from corepy.desktop import hotkey_app

    calls = []

    def fake_main():
        calls.append(list(sys.argv))
        return 0

    monkeypatch.setattr(hotkey_app, "main", fake_main)
    monkeypatch.setattr(sys, "argv", ["launcher", *args])

    assert launcher.main() == 0
    assert calls == [["hotkey_app", expected]]


def test_launcher_native_window_returns_false_without_webview(
    monkeypatch, tmp_path, launcher
):
    writable = tmp_path / "writable"
    writable.mkdir()
    monkeypatch.setattr(paths, "WRITABLE", str(writable))
    monkeypatch.setattr(sys, "argv", ["launcher", "--native"])
    monkeypatch.delenv("PAWN_NATIVE", raising=False)
    monkeypatch.setattr(launcher, "_alive", lambda: True)
    monkeypatch.setitem(sys.modules, "webview", None)
    previous = os.getcwd()

    assert launcher._native_window() is False
    assert os.getcwd() == previous
    assert (writable / "tools").is_dir()


def test_launcher_run_server_uses_lazy_main_app(monkeypatch, launcher):
    import uvicorn

    import corepy.main as mainmod

    fake_app = object()
    calls = []
    monkeypatch.setattr(mainmod, "app", fake_app)
    monkeypatch.setattr(
        uvicorn,
        "run",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )

    launcher.run_server()

    assert calls == [
        (
            (fake_app,),
            {
                "host": "127.0.0.1",
                "port": launcher.PORT,
                "log_level": "warning",
            },
        )
    ]


def test_overlay_save_position_writes_through_config_store(monkeypatch, tmp_path):
    from corepy.app import overlay

    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    overlay.save_position("40", "320")

    settings = overlay.get()
    assert (settings["overlayX"], settings["overlayY"]) == (40, 320)
    assert json.loads((writable / "config.json").read_text(encoding="utf-8")) == {
        "overlayX": 40,
        "overlayY": 320,
    }
