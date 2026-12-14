"""Потребители, переведённые на corepy.store и corepy.engine в этапе 2.1.

Тесты офлайн: движок подменяется на уровне модуля, пути и конфиг уводятся во
временные каталоги, Lua, сеть и данные оператора не используются.
"""
import json
import os
import sys


def test_measure_delegates_item_equip_and_calc_many_to_engine(monkeypatch):
    from corepy import dev as devmod

    equip_calls = []
    calc_calls = []

    def fake_equip(xml_text, item_text, slot):
        equip_calls.append((xml_text, item_text, slot))
        return f"{xml_text}<Equipped slot=\"{slot}\"/>"

    def fake_calc_many(xml_texts, workers=4):
        calc_calls.append((list(xml_texts), workers))
        return [{"dps": 120.0, "ehp": 110.0} for _ in xml_texts]

    monkeypatch.setattr(devmod.enginemod, "equip", fake_equip)
    monkeypatch.setattr(devmod.enginemod, "calc_many", fake_calc_many)
    monkeypatch.setattr(devmod, "load_gems", dict)
    build = {
        "slots": {"Ring 1": {"pobText": "Rarity: RARE\nTest Ring"}},
        "mainSkill": "Test",
        "mainSocketGroup": 0,
    }
    base = {"dps": 100.0, "ehp": 100.0}

    rows = devmod.measure(build, base, None, workers=3, xml_text="<PathOfBuilding2/>")

    assert equip_calls, "измерение мода должно применять предмет через движок"
    assert {slot for _xml, _item, slot in equip_calls} == {"Ring 1"}
    assert len(calc_calls) == 1
    xml_texts, workers = calc_calls[0]
    assert xml_texts
    assert workers == 3
    assert {row["kind"] for row in rows} >= {"mod", "gem"}


def test_measure_supports_delegates_calc_many_to_engine(monkeypatch):
    from corepy import dev as devmod

    calc_calls = []

    def fake_calc_many(xml_texts, workers=4):
        calc_calls.append((list(xml_texts), workers))
        return [{"dps": 120.0, "ehp": 0} for _ in xml_texts]

    monkeypatch.setattr(devmod.enginemod, "calc_many", fake_calc_many)
    monkeypatch.setattr(devmod, "support_swaps", lambda *_args: [(0, "Old", "New", "<changed/>")])
    base = {"dps": 100.0}

    rows = devmod.measure_supports(
        {"mainSkill": "Test"}, base, "<PathOfBuilding2/>", workers=2
    )

    assert calc_calls == [(["<changed/>"], 2)]
    assert rows == [{"pos": 0, "old": "Old", "new": "New", "dps": 20.0}]


def test_launcher_appdata_reads_store_writable_path(monkeypatch, tmp_path):
    from corepy import launcher
    from corepy.store import paths

    writable = tmp_path / "writable"
    writable.mkdir()
    monkeypatch.setattr(paths, "WRITABLE", str(writable))

    assert launcher._appdata() == str(writable)


def test_native_window_uses_store_paths_and_falls_back_without_webview(monkeypatch, tmp_path):
    from corepy import native_window
    from corepy.store import paths

    writable = tmp_path / "writable"
    writable.mkdir()
    monkeypatch.setattr(paths, "WRITABLE", str(writable))
    monkeypatch.setitem(sys.modules, "webview", None)
    previous = os.getcwd()

    assert native_window.run() is False
    assert os.getcwd() == previous
    assert (writable / "tools").is_dir()


def test_overlay_save_position_writes_through_config_store(monkeypatch, tmp_path):
    from corepy import overlay
    from corepy.store import paths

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
