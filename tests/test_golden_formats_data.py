"""Golden-снимки форматов данных: builds.json, applied.json, prices.json, poe.log.

Файлы пишутся во временный WRITABLE, время заморожено подменой datetime в
модулях history/applog/trade. Полные ожидаемые файлы и результаты лежат в
tests/fixtures/golden_formats/.
"""
import json
from datetime import datetime
from pathlib import Path

import pytest

from corepy.app import builds as app_builds
from corepy.calc import applied as calc_applied
from corepy.store import applied, applog, config, history, paths

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "golden_formats"
FIXED_NOW = datetime(2026, 12, 14, 12, 0, 0)

from corepy.market import trade  # noqa: E402


class _FrozenDateTime(datetime):
    """datetime с замороженным now(), чтобы added/savedAt/строка лога были стабильны."""

    @classmethod
    def now(cls):
        return FIXED_NOW


@pytest.fixture
def writable(monkeypatch, tmp_path):
    """Временный WRITABLE: ни один тест не пишет в data/ и config.json репозитория."""
    target = tmp_path / "writable"
    (target / "data").mkdir(parents=True)
    monkeypatch.setattr(paths, "WRITABLE", str(target))
    return target


def _golden(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _write(target, name, text):
    (target / "data" / name).write_text(text, encoding="utf-8")


# ---------- history.py: builds.json ----------


def test_history_read_history_reads_golden_file(writable):
    """read_history возвращает полный список записей из builds.json."""
    _write(writable, "builds.json", (FIXTURES / "builds.json").read_text(encoding="utf-8"))

    assert history.read_history() == _golden("builds.json")


def test_history_read_history_without_file_is_empty(writable):
    """Нет builds.json — пустая история, без исключения."""
    assert not (writable / "data" / "builds.json").exists()
    assert history.read_history() == []


def test_history_save_history_writes_golden_file(writable):
    """save_history пишет полный список в формате снимка builds.json."""
    items = _golden("builds.json")

    history.save_history(items)

    assert (writable / "data" / "builds.json").read_text(encoding="utf-8") == (
        FIXTURES / "builds.json"
    ).read_text(encoding="utf-8")
    assert history.read_history() == items


def test_history_add_entry_keeps_twelve_and_drops_duplicate_path(monkeypatch, writable):
    """add_entry ставит запись первой, убирает дубль пути и хранит не больше 12."""
    golden = _golden("history_golden.json")
    _write(writable, "builds.json", json.dumps(golden["existing_items"], ensure_ascii=False, indent=2))
    monkeypatch.setattr(history, "datetime", _FrozenDateTime)
    add = golden["add"]

    entry = history.add_entry(add["title"], add["path"], add["source"])

    assert entry == add["entry"]
    assert history.read_history() == add["items"]
    assert (writable / "data" / "builds.json").read_text(encoding="utf-8") == (
        FIXTURES / "builds_added.json"
    ).read_text(encoding="utf-8")


def test_history_add_entry_to_empty_history(monkeypatch, writable):
    """На пустой истории add_entry создаёт запись с source='import' по умолчанию."""
    golden = _golden("history_golden.json")["empty_add"]
    monkeypatch.setattr(history, "datetime", _FrozenDateTime)
    assert not (writable / "data" / "builds.json").exists()

    entry = history.add_entry(golden["title"], golden["path"])

    assert entry == golden["entry"]
    assert history.read_history() == [golden["entry"]]


def test_history_set_current_build_writes_only_user_config(monkeypatch, writable, tmp_path):
    """set_current_build сохраняет чужие ключи и не меняет упакованный config.json."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    bundled = bundle / "config.json"
    bundled_text = json.dumps(
        {"league": "Упакованная лига", "unknownBundled": True}, ensure_ascii=False
    )
    bundled.write_text(bundled_text, encoding="utf-8")
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    user = writable / "config.json"
    user.write_text(
        json.dumps({"triggerMin": 1, "triggerMax": 9}, ensure_ascii=False), encoding="utf-8"
    )

    app_builds.set_current_build("/tmp/build.xml")

    assert json.loads(user.read_text(encoding="utf-8")) == {
        "triggerMin": 1,
        "triggerMax": 9,
        "buildPath": "/tmp/build.xml",
    }
    assert bundled.read_text(encoding="utf-8") == bundled_text
    assert config.load()["buildPath"] == "/tmp/build.xml"


# ---------- applied.py: applied.json ----------


def test_applied_save_and_load_golden_file(writable):
    """save() и load() сохраняют полный список в формате снимка applied.json."""
    items = _golden("applied.json")

    applied.save(items)

    assert (writable / "data" / "applied.json").read_text(encoding="utf-8") == (
        FIXTURES / "applied.json"
    ).read_text(encoding="utf-8")
    assert applied.load() == items


def test_applied_load_corrupt_file_returns_empty(writable):
    """Повреждённый applied.json не роняет загрузку — пустой список."""
    _write(writable, "applied.json", "{broken")

    assert applied.load() == []


def test_applied_add_replaces_same_slot_and_appends(writable):
    """add() заменяет запись того же слота и добавляет новую в конец списка."""
    golden = _golden("applied_golden.json")
    _write(writable, "applied.json", json.dumps(golden["items"], ensure_ascii=False, indent=1))
    add = golden["add"]

    result = applied.add(add["slot"], add["item"], add["name"])

    assert result == add["items"]
    assert applied.load() == add["items"]


def test_applied_remove_by_slot(writable):
    """remove(slot) удаляет только записи указанного слота."""
    golden = _golden("applied_golden.json")
    _write(writable, "applied.json", json.dumps(golden["items"], ensure_ascii=False, indent=1))
    remove = golden["remove_by_slot"]

    result = applied.remove(remove["slot"])

    assert result == remove["items"]
    assert applied.load() == remove["items"]


def test_applied_remove_all_slots(writable):
    """remove() без слота очищает весь список."""
    golden = _golden("applied_golden.json")
    _write(writable, "applied.json", json.dumps(golden["items"], ensure_ascii=False, indent=1))

    result = applied.remove()

    assert result == golden["remove_all"]["items"]
    assert applied.load() == golden["remove_all"]["items"]


def test_applied_effective_xml_without_items_returns_xml_as_is(writable):
    """Без переданных предметов XML возвращается как есть, equip не вызывается."""
    applied.save([{"slot": "Store Only", "item": "stored", "name": "Stored"}])
    assert (writable / "data" / "applied.json").exists()
    equip_calls = []

    def equip(xml, item, slot):
        equip_calls.append((xml, item, slot))
        return xml + "changed"

    xml = "<PathOfBuilding2/>"

    assert calc_applied.effective_xml(xml, [], equip) == xml
    assert equip_calls == []


def test_applied_effective_xml_applies_equip_to_slots_and_skips_failures(writable):
    """effective_xml применяет переданный equip к явным items и пропускает ошибки слота."""
    applied.save([{"slot": "Store Only", "item": "stored", "name": "Stored"}])
    assert (writable / "data" / "applied.json").exists()
    items = [
        {"slot": "Ring 1", "item": "item-1", "name": "Ring"},
        {"slot": "", "item": "item-2", "name": "empty-slot"},
        {"slot": "Helmet", "item": "item-3", "name": "Helm"},
        {"slot": "Boots", "item": "item-4", "name": "Boots"},
        {"slot": "Gloves", "item": "", "name": "empty-item"},
    ]
    equip_calls = []

    def equip(xml, item, slot):
        equip_calls.append((xml, item, slot))
        if slot == "Boots":
            raise RuntimeError("слот не найден")
        return f"{xml}|{slot}:{item}"

    result = calc_applied.effective_xml("<base>", items, equip)

    assert result == "<base>|Ring 1:item-1|Helmet:item-3"
    assert equip_calls == [
        ("<base>", "item-1", "Ring 1"),
        ("<base>|Ring 1:item-1", "item-3", "Helmet"),
        ("<base>|Ring 1:item-1|Helmet:item-3", "item-4", "Boots"),
    ]


def test_calc_applied_effective_xml_skips_entries_without_slot_or_item():
    """Записи без slot или item пропускаются, не доходя до equip."""
    items = [
        {"name": "без ключей"},
        {"slot": None, "item": "item-1", "name": "пустой слот"},
        {"slot": "Helmet", "item": None, "name": "пустой предмет"},
        {"slot": "Ring 1", "item": "item-2", "name": "Ring"},
    ]
    equip_calls = []

    def equip(xml, item, slot):
        equip_calls.append((xml, item, slot))
        return f"{xml}|{slot}:{item}"

    result = calc_applied.effective_xml("<base>", items, equip)

    assert result == "<base>|Ring 1:item-2"
    assert equip_calls == [("<base>", "item-2", "Ring 1")]


def test_calc_applied_stats_from_pob_returns_all_fields():
    calc = {
        "life": 100,
        "es": 50,
        "ehp": 500,
        "fire": 75,
        "cold": 74,
        "light": 73,
        "chaos": 10,
        "armour": 200,
        "evasion": 150,
        "crit": 12.5,
        "str": 20,
        "dex": 21,
        "int": 22,
        "mana": 80,
    }

    result = calc_applied.stats_from_pob(calc)

    assert result == {
        "Life": 100.0,
        "EnergyShield": 50.0,
        "TotalEHP": 500.0,
        "FireResist": 75.0,
        "ColdResist": 74.0,
        "LightningResist": 73.0,
        "ChaosResist": 10.0,
        "Armour": 200.0,
        "Evasion": 150.0,
        "CritChance": 12.5,
        "Str": 20.0,
        "Dex": 21.0,
        "Int": 22.0,
        "Mana": 80.0,
    }
    assert all(isinstance(value, float) for value in result.values())


def test_calc_applied_stats_from_pob_defaults_missing_fields_to_zero():
    result = calc_applied.stats_from_pob({})

    assert result == {
        "Life": 0.0,
        "EnergyShield": 0.0,
        "TotalEHP": 0.0,
        "FireResist": 0.0,
        "ColdResist": 0.0,
        "LightningResist": 0.0,
        "ChaosResist": 0.0,
        "Armour": 0.0,
        "Evasion": 0.0,
        "CritChance": 0.0,
        "Str": 0.0,
        "Dex": 0.0,
        "Int": 0.0,
        "Mana": 0.0,
    }
    assert all(isinstance(value, float) for value in result.values())


def test_calc_applied_stats_from_pob_converts_numeric_strings():
    calc = {
        "life": "100.5",
        "es": "50",
        "ehp": "500",
        "fire": "75",
        "cold": "0",
        "light": 0,
        "chaos": "45",
        "armour": "100",
        "evasion": "150",
        "crit": "12.5",
        "str": "10",
        "dex": "14",
        "int": "22",
        "mana": 80,
    }

    assert calc_applied.stats_from_pob(calc) == {
        "Life": 100.5,
        "EnergyShield": 50.0,
        "TotalEHP": 500.0,
        "FireResist": 75.0,
        "ColdResist": 0.0,
        "LightningResist": 0.0,
        "ChaosResist": 45.0,
        "Armour": 100.0,
        "Evasion": 150.0,
        "CritChance": 12.5,
        "Str": 10.0,
        "Dex": 14.0,
        "Int": 22.0,
        "Mana": 80.0,
    }


@pytest.mark.parametrize(
    "xml_text",
    ["", "<PathOfBuilding2/>", "<PathOfBuilding2>Кириллица</PathOfBuilding2>"],
)
def test_calc_applied_key_for_matches_sha1_prefix(xml_text):
    import hashlib

    expected = hashlib.sha1(xml_text.encode("utf-8")).hexdigest()[:12]

    assert calc_applied.key_for(xml_text) == expected


# ---------- trade.py: prices.json ----------


def test_prices_load_prices_reads_golden_file(monkeypatch, writable):
    """load_prices возвращает полный dict цен из свежего prices.json."""
    content = (FIXTURES / "prices.json").read_text(encoding="utf-8")
    _write(writable, "prices.json", content)
    monkeypatch.setattr(trade, "_prices", None)
    monkeypatch.setattr(trade, "datetime", _FrozenDateTime)

    result = trade.load_prices()

    assert result == json.loads(content)["prices"]
    # В снимке есть реальные пустые amount/currency и onlineMedian: null.
    prices = list(result.values())
    assert prices[0]["onlineMedian"] is None
    assert prices[1]["amount"] == ""
    assert prices[1]["currency"] == ""


def test_prices_save_prices_writes_golden_file(monkeypatch, writable):
    """save_prices пишет полный файл {"savedAt", "prices"} в формате снимка."""
    content = (FIXTURES / "prices.json").read_text(encoding="utf-8")
    monkeypatch.setattr(trade, "_prices", json.loads(content)["prices"])
    monkeypatch.setattr(trade, "datetime", _FrozenDateTime)

    trade.save_prices()

    assert (writable / "data" / "prices.json").read_text(encoding="utf-8") == content


# ---------- applog.py: poe.log ----------


def test_applog_log_writes_golden_line(monkeypatch, writable):
    """log() пишет строку формата <YYYY-MM-DD HH:MM:SS> [level] message."""
    monkeypatch.setattr(applog, "datetime", _FrozenDateTime)

    applog.log("старт приложения")

    assert (writable / "poe.log").read_text(encoding="utf-8") == (
        FIXTURES / "poe_log_line.txt"
    ).read_text(encoding="utf-8")


def test_applog_tail_returns_last_two_hundred_lines(writable):
    """tail(200) и tail() по умолчанию отдают полный хвост из последних 200 строк."""
    content = (FIXTURES / "poe_log_tail.txt").read_text(encoding="utf-8")
    (writable / "poe.log").write_text(content, encoding="utf-8")
    last_200 = "".join(content.splitlines(keepends=True)[-200:])

    assert applog.tail(200) == last_200
    assert applog.tail() == last_200


def test_applog_tail_without_file_is_empty(writable):
    """Нет poe.log — tail() возвращает пустую строку."""
    assert not (writable / "poe.log").exists()
    assert applog.tail() == ""


def test_applog_log_rotates_oversized_file(monkeypatch, writable):
    """Журнал больше 1 МБ уходит в poe.log.1, новый файл начинается с новой строки."""
    monkeypatch.setattr(applog, "datetime", _FrozenDateTime)
    oversized = "x" * (applog.MAX_BYTES + 1)
    log_path = writable / "poe.log"
    log_path.write_text(oversized, encoding="utf-8")

    applog.log("старт приложения")

    assert log_path.read_text(encoding="utf-8") == (
        FIXTURES / "poe_log_line.txt"
    ).read_text(encoding="utf-8")
    assert (writable / "poe.log.1").read_text(encoding="utf-8") == oversized
