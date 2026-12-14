"""Сценарные unit-тесты BuildsService и хранения истории без FastAPI и PoB.

Сервис получает фейковые зависимости; файлы пишутся только во временные
каталоги pytest. Реальный PoB, Lua и сеть не используются.
"""
import ast
import hashlib
import sys
from pathlib import Path

from corepy.app import builds as app_builds
from corepy.store import history as store_history
from corepy.store import paths as store_paths

ROOT = Path(__file__).resolve().parents[1]
HISTORY_SOURCE = ROOT / "corepy" / "store" / "history.py"
HISTORY_FUNCTIONS = {"_history_path", "read_history", "save_history", "add_entry"}
OLD_HISTORY_SCENARIOS = {"set_current_build", "build_title", "import_build", "switch_build"}
XML = '<PathOfBuilding><Build className="Ведьма" ascendClassName="Кровь" level="84"/></PathOfBuilding>'
ENTRY_ADDED = "2026-12-14T12:00:00"


class FakeSession:
    def __init__(self, *, effective=(None, None, None), build=None):
        self.effective = effective
        self.build = build
        self.effective_calls = 0
        self.load_build_calls = 0
        self.invalidate_calls = 0
        self.reset_parser_cache_calls = 0
        self.events = []

    def load_effective(self):
        self.effective_calls += 1
        self.events.append("load_effective")
        return self.effective

    def load_build(self):
        self.load_build_calls += 1
        self.events.append("load_build")
        return self.build

    def invalidate(self):
        self.invalidate_calls += 1
        self.events.append("invalidate")

    def reset_parser_cache(self):
        self.reset_parser_cache_calls += 1
        self.events.append("reset_parser_cache")


class FakeConfig:
    def __init__(self):
        self.saved_changes = []

    def save(self, changes):
        self.saved_changes.append(dict(changes))
        return dict(changes)


class FakeHistory:
    def __init__(self, items=None):
        self.items = [] if items is None else list(items)
        self.added = []
        self.read_calls = 0

    def read_history(self):
        self.read_calls += 1
        return list(self.items)

    def add_entry(self, title, path, source="import"):
        entry = {
            "title": title,
            "path": path,
            "source": source,
            "added": ENTRY_ADDED,
        }
        self.added.append(entry)
        return dict(entry)


class FakeBuildmod:
    def __init__(self, build=None, error=None):
        self.build = (
            {"class": "Witch", "ascendancy": "Blood Mage", "level": 84}
            if build is None
            else dict(build)
        )
        self.error = error
        self.paths = []

    def load_build(self, xml_path):
        self.paths.append(xml_path)
        if self.error is not None:
            raise self.error
        return dict(self.build)


class FakeImportcodes:
    def __init__(self, xml_text=None):
        self.xml_text = xml_text
        self.codes = []

    def decode_pob_code(self, code):
        self.codes.append(code)
        return self.xml_text


class FakePaths:
    def __init__(self, builds_dir):
        self._builds_dir = str(builds_dir)
        self.calls = 0

    def builds_dir(self):
        self.calls += 1
        return self._builds_dir


def _service(*, session=None, config=None, history=None, buildmod=None,
             importcodes=None, paths=None):
    return app_builds.BuildsService(
        session=FakeSession() if session is None else session,
        config=FakeConfig() if config is None else config,
        history=FakeHistory() if history is None else history,
        buildmod=FakeBuildmod() if buildmod is None else buildmod,
        importcodes=FakeImportcodes() if importcodes is None else importcodes,
        paths=FakePaths("unused-builds") if paths is None else paths,
    )


def _entry(title, path, source):
    return {"title": title, "path": path, "source": source, "added": ENTRY_ADDED}


def test_build_without_build_returns_error():
    """Без загруженного билда build() отдаёт прежнюю ошибку."""
    session = FakeSession()
    service = _service(session=session)

    result = service.build()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert session.effective_calls == 1
    assert session.load_build_calls == 0


def test_build_returns_minimal_effective_build_fields():
    """Минимальный эффективный билд отдаёт все поля и пустые слоты."""
    build = {
        "class": "",
        "ascendancy": "",
        "level": 0,
        "mainSkill": None,
        "mainGemLevel": 0,
        "supportCount": 0,
        "hasTrigger": False,
        "triggerSources": [],
        "stats": {},
        "slots": {},
        "path": "/builds/minimal.xml",
    }
    session = FakeSession(effective=(build, "<xml/>", None))
    service = _service(session=session)

    result = service.build()

    assert result == {
        "ok": True,
        "class": "",
        "ascendancy": "",
        "level": 0,
        "mainSkill": None,
        "mainGemLevel": 0,
        "supports": 0,
        "hasTrigger": False,
        "triggerSources": [],
        "stats": {},
        "slots": [],
    }
    assert session.effective_calls == 1


def test_build_returns_full_effective_build_with_slots():
    """Полный эффективный билд переносит поля и слоты с виртуальным предметом."""
    build = {
        "class": "Witch",
        "ascendancy": "Blood Mage",
        "level": 84,
        "mainSkill": "Lightning Bolt",
        "mainGemLevel": 18,
        "supportCount": 2,
        "hasTrigger": True,
        "triggerSources": ["Test Ring"],
        "stats": {"Life": 1500.0, "EnergyShield": 500.0},
        "slots": {
            "Ring 1": {
                "name": "Test Ring",
                "base": "Prismatic Ring",
                "rarity": "RARE",
                "pobSlot": "Ring 1",
                "stats": {"life": 50.0},
            },
            "Ring 2": {
                "name": "Virtual Ring",
                "base": "Prismatic Ring",
                "rarity": "RARE",
            },
        },
        "path": "/builds/current.xml",
    }
    session = FakeSession(effective=(build, "<effective/>", {"dps": 100.0}))
    service = _service(session=session)

    result = service.build()

    assert result == {
        "ok": True,
        "class": "Witch",
        "ascendancy": "Blood Mage",
        "level": 84,
        "mainSkill": "Lightning Bolt",
        "mainGemLevel": 18,
        "supports": 2,
        "hasTrigger": True,
        "triggerSources": ["Test Ring"],
        "stats": {"Life": 1500.0, "EnergyShield": 500.0},
        "slots": [
            {
                "slot": "Ring 1",
                "name": "Test Ring",
                "base": "Prismatic Ring",
                "rarity": "RARE",
            },
            {
                "slot": "Ring 2",
                "name": "Virtual Ring",
                "base": "Prismatic Ring",
                "rarity": "RARE",
            },
        ],
    }
    assert session.effective_calls == 1
    assert session.load_build_calls == 0


def test_history_returns_items_from_store_history():
    """history() отдаёт список из переданного хранилища истории."""
    items = [
        _entry("Первый билд", "/builds/first.xml", "import"),
        _entry("Второй билд", "/builds/second.xml", "switch"),
    ]
    history = FakeHistory(items=items)
    service = _service(history=history)

    result = service.history()

    assert result == {"ok": True, "items": items}
    assert history.read_calls == 1


def test_store_history_keeps_twelve_newest_entries_in_order(monkeypatch, tmp_path):
    """Хранилище хранит 12 последних записей, новые идут первыми."""
    monkeypatch.setattr(store_paths, "WRITABLE", str(tmp_path / "writable"))

    for index in range(13):
        store_history.add_entry(f"Билд {index}", f"/builds/{index}.xml", "import")

    service = _service(history=store_history)

    result = service.history()

    assert result["ok"] is True
    items = result["items"]
    assert len(items) == 12
    assert [item["title"] for item in items] == [
        f"Билд {index}" for index in range(12, 0, -1)
    ]
    assert [item["path"] for item in items] == [
        f"/builds/{index}.xml" for index in range(12, 0, -1)
    ]


def test_read_history_returns_empty_for_corrupt_or_non_list_file(monkeypatch, tmp_path):
    """Повреждённый или несписочный builds.json читается как пустая история."""
    writable = tmp_path / "writable"
    data_dir = writable / "data"
    data_dir.mkdir(parents=True)
    monkeypatch.setattr(store_paths, "WRITABLE", str(writable))
    history_file = data_dir / "builds.json"

    history_file.write_text("{broken", encoding="utf-8")
    assert store_history.read_history() == []

    history_file.write_text('{"title": "не список"}', encoding="utf-8")
    assert store_history.read_history() == []


def test_set_current_build_saves_build_path_through_config():
    """set_current_build сохраняет путь в конфиг через config.save."""
    config = FakeConfig()

    result = app_builds.set_current_build("/builds/current.xml", config=config)

    assert result is None
    assert config.saved_changes == [{"buildPath": "/builds/current.xml"}]


def test_build_title_loads_build_and_formats_title():
    """build_title возвращает билд и строку «класс · возвышение · уровень ур.»."""
    build = {
        "class": "Witch",
        "ascendancy": "Blood Mage",
        "level": 84,
        "stats": {},
        "slots": {},
    }
    buildmod = FakeBuildmod(build=build)

    result = app_builds.build_title("/builds/current.xml", buildmod=buildmod)

    assert result == (build, "Witch · Blood Mage · 84 ур.")
    assert buildmod.paths == ["/builds/current.xml"]


def test_save_reference_writes_sha1_named_xml_in_builds_dir(tmp_path):
    """save_reference пишет data/builds/ref-<sha1[:12]>.xml в UTF-8."""
    paths = FakePaths(tmp_path / "builds")
    digest = hashlib.sha1(XML.encode("utf-8")).hexdigest()[:12]

    result = app_builds.save_reference(XML, paths=paths)

    expected = tmp_path / "builds" / f"ref-{digest}.xml"
    assert result == str(expected)
    assert expected.read_text(encoding="utf-8") == XML
    assert paths.calls == 1


def test_import_build_by_path_copies_xml_and_updates_state(tmp_path):
    """Импорт по пути копирует XML, делает копию текущей и пишет историю."""
    source = tmp_path / "source.xml"
    source.write_text(XML, encoding="utf-8-sig")
    builds_dir = tmp_path / "builds"
    builds_dir.mkdir()
    build = {"class": "Witch", "ascendancy": "Blood Mage", "level": 84}
    buildmod = FakeBuildmod(build=build)
    importcodes = FakeImportcodes(xml_text="<unused/>")
    config = FakeConfig()
    history = FakeHistory()
    session = FakeSession()
    paths = FakePaths(builds_dir)
    service = _service(
        session=session,
        config=config,
        history=history,
        buildmod=buildmod,
        importcodes=importcodes,
        paths=paths,
    )

    result = service.import_build(path=str(source))

    digest = hashlib.sha1(XML.encode("utf-8")).hexdigest()[:12]
    copied = builds_dir / f"build-{digest}.xml"
    title = "Witch · Blood Mage · 84 ур."
    entry = _entry(title, str(copied), "import")
    assert result == {
        "ok": True,
        "path": str(copied),
        "title": title,
        "entry": entry,
        "build": build,
    }
    assert copied.read_text(encoding="utf-8") == XML
    assert buildmod.paths == [str(copied)]
    assert config.saved_changes == [{"buildPath": str(copied)}]
    assert history.added == [entry]
    assert session.invalidate_calls == 1
    assert session.reset_parser_cache_calls == 0
    assert importcodes.codes == []
    assert paths.calls == 1


def test_import_build_by_code_decodes_and_copies_xml(tmp_path):
    """Импорт по PoB-коду декодирует XML и сохраняет копию."""
    xml_text = '<PathOfBuilding><Build className="Real" ascendClassName="Real" level="1"/></PathOfBuilding>'
    builds_dir = tmp_path / "builds"
    builds_dir.mkdir()
    build = {"class": "Witch", "ascendancy": "Blood Mage", "level": 84}
    buildmod = FakeBuildmod(build=build)
    importcodes = FakeImportcodes(xml_text=xml_text)
    config = FakeConfig()
    history = FakeHistory()
    session = FakeSession()
    service = _service(
        session=session,
        config=config,
        history=history,
        buildmod=buildmod,
        importcodes=importcodes,
        paths=FakePaths(builds_dir),
    )

    result = service.import_build(code="pob-code")

    digest = hashlib.sha1(xml_text.encode("utf-8")).hexdigest()[:12]
    copied = builds_dir / f"build-{digest}.xml"
    title = "Witch · Blood Mage · 84 ур."
    entry = _entry(title, str(copied), "import")
    assert result == {
        "ok": True,
        "path": str(copied),
        "title": title,
        "entry": entry,
        "build": build,
    }
    assert copied.read_text(encoding="utf-8") == xml_text
    assert importcodes.codes == ["pob-code"]
    assert config.saved_changes == [{"buildPath": str(copied)}]
    assert history.added == [entry]
    assert session.invalidate_calls == 1


def test_import_build_uses_code_when_path_is_missing(tmp_path):
    """Отсутствующий путь не мешает импорту по переданному коду."""
    xml_text = '<PathOfBuilding><Build className="Real" level="1"/></PathOfBuilding>'
    builds_dir = tmp_path / "builds"
    builds_dir.mkdir()
    importcodes = FakeImportcodes(xml_text=xml_text)
    service = _service(importcodes=importcodes, paths=FakePaths(builds_dir))

    result = service.import_build(
        code="pob-code",
        path=str(tmp_path / "missing.xml"),
    )

    digest = hashlib.sha1(xml_text.encode("utf-8")).hexdigest()[:12]
    copied = builds_dir / f"build-{digest}.xml"
    assert result["ok"] is True
    assert result["path"] == str(copied)
    assert copied.read_text(encoding="utf-8") == xml_text
    assert importcodes.codes == ["pob-code"]


def test_import_build_prefers_existing_path_over_code(tmp_path):
    """Если путь существует, код не декодируется и берётся файл с диска."""
    xml_text = '<PathOfBuilding><Build className="Path" level="1"/></PathOfBuilding>'
    source = tmp_path / "source.xml"
    source.write_text(xml_text, encoding="utf-8")
    builds_dir = tmp_path / "builds"
    builds_dir.mkdir()
    importcodes = FakeImportcodes(xml_text="<PathOfBuilding><Build level=\"99\"/></PathOfBuilding>")
    service = _service(importcodes=importcodes, paths=FakePaths(builds_dir))

    result = service.import_build(code="pob-code", path=str(source))

    digest = hashlib.sha1(xml_text.encode("utf-8")).hexdigest()[:12]
    copied = builds_dir / f"build-{digest}.xml"
    assert result["ok"] is True
    assert copied.read_text(encoding="utf-8") == xml_text
    assert importcodes.codes == []


def test_import_build_rewrites_copy_when_size_differs(tmp_path):
    """Если размер копии не совпадает с размером XML в UTF-8, копия перезаписывается."""
    source = tmp_path / "source.xml"
    source.write_text(XML, encoding="utf-8")
    builds_dir = tmp_path / "builds"
    builds_dir.mkdir()
    digest = hashlib.sha1(XML.encode("utf-8")).hexdigest()[:12]
    copied = builds_dir / f"build-{digest}.xml"
    copied.write_text("x" * len(XML), encoding="utf-8")
    service = _service(paths=FakePaths(builds_dir))

    result = service.import_build(path=str(source))

    assert result["ok"] is True
    assert copied.read_text(encoding="utf-8") == XML


def test_import_build_keeps_copy_when_size_matches(tmp_path):
    """При совпадении размера существующая копия не перезаписывается."""
    source = tmp_path / "source.xml"
    source.write_text(XML, encoding="utf-8")
    builds_dir = tmp_path / "builds"
    builds_dir.mkdir()
    digest = hashlib.sha1(XML.encode("utf-8")).hexdigest()[:12]
    copied = builds_dir / f"build-{digest}.xml"
    stale = "y" * len(XML.encode("utf-8"))
    copied.write_text(stale, encoding="utf-8")
    service = _service(paths=FakePaths(builds_dir))

    result = service.import_build(path=str(source))

    assert result["ok"] is True
    assert copied.read_text(encoding="utf-8") == stale


def test_import_build_invalid_input_returns_error_and_keeps_state(tmp_path):
    """Пустой вход, нет пути, плохой код или XML без PathOfBuilding — ошибка входа."""
    junk = tmp_path / "junk.xml"
    junk.write_text("<not-a-build/>", encoding="utf-8")
    builds_dir = tmp_path / "builds"
    importcodes = FakeImportcodes(xml_text=None)
    config = FakeConfig()
    history = FakeHistory()
    session = FakeSession()
    service = _service(
        session=session,
        config=config,
        history=history,
        importcodes=importcodes,
        paths=FakePaths(builds_dir),
    )

    payloads = [
        {},
        {"path": str(tmp_path / "missing.xml")},
        {"code": "не-код"},
        {"path": str(junk)},
    ]
    for payload in payloads:
        assert service.import_build(**payload) == {
            "ok": False,
            "error": "не разобрал код или путь",
        }

    assert importcodes.codes == ["не-код"]
    assert not builds_dir.exists()
    assert config.saved_changes == []
    assert history.added == []
    assert session.invalidate_calls == 0


def test_import_build_code_without_xml_marker_returns_error(tmp_path):
    """Декодированный текст без PathOfBuilding не сохраняется."""
    builds_dir = tmp_path / "builds"
    importcodes = FakeImportcodes(xml_text="<not-a-build/>")
    config = FakeConfig()
    history = FakeHistory()
    session = FakeSession()
    service = _service(
        session=session,
        config=config,
        history=history,
        importcodes=importcodes,
        paths=FakePaths(builds_dir),
    )

    result = service.import_build(code="плохой")

    assert result == {"ok": False, "error": "не разобрал код или путь"}
    assert not builds_dir.exists()
    assert config.saved_changes == []
    assert history.added == []
    assert session.invalidate_calls == 0


def test_import_build_parse_error_returns_error_and_keeps_state(tmp_path):
    """Ошибка разбора XML возвращает прежний текст и не меняет состояние."""
    source = tmp_path / "source.xml"
    source.write_text(XML, encoding="utf-8")
    builds_dir = tmp_path / "builds"
    builds_dir.mkdir()
    buildmod = FakeBuildmod(error=ValueError("в XML нет узла Build"))
    config = FakeConfig()
    history = FakeHistory()
    session = FakeSession()
    service = _service(
        session=session,
        config=config,
        history=history,
        buildmod=buildmod,
        paths=FakePaths(builds_dir),
    )

    result = service.import_build(path=str(source))

    digest = hashlib.sha1(XML.encode("utf-8")).hexdigest()[:12]
    copied = builds_dir / f"build-{digest}.xml"
    assert result == {
        "ok": False,
        "error": "PoB не разобрал XML: в XML нет узла Build",
    }
    assert buildmod.paths == [str(copied)]
    assert config.saved_changes == []
    assert history.added == []
    assert session.invalidate_calls == 0


def test_switch_success_updates_state_and_invalidates(tmp_path):
    """Успешное переключение меняет текущий билд, пишет историю и сбрасывает кэш."""
    path = tmp_path / "switched.xml"
    path.write_text("<PathOfBuilding/>", encoding="utf-8")
    build = {"class": "Witch", "ascendancy": "Blood Mage", "level": 90}
    buildmod = FakeBuildmod(build=build)
    config = FakeConfig()
    history = FakeHistory()
    session = FakeSession()
    service = _service(
        session=session,
        config=config,
        history=history,
        buildmod=buildmod,
    )

    result = service.switch(str(path))

    title = "Witch · Blood Mage · 90 ур."
    entry = _entry(title, str(path), "switch")
    assert result == {"ok": True, "title": title, "path": str(path)}
    assert buildmod.paths == [str(path)]
    assert config.saved_changes == [{"buildPath": str(path)}]
    assert history.added == [entry]
    assert session.invalidate_calls == 1
    assert session.reset_parser_cache_calls == 0


def test_switch_missing_file_returns_error_without_state_changes(tmp_path):
    """Пустой путь или отсутствующий файл — ошибка «файл не найден»."""
    buildmod = FakeBuildmod()
    config = FakeConfig()
    history = FakeHistory()
    session = FakeSession()
    service = _service(
        session=session,
        config=config,
        history=history,
        buildmod=buildmod,
    )

    for path in ("", str(tmp_path / "missing.xml")):
        assert service.switch(path) == {"ok": False, "error": "файл не найден"}

    assert buildmod.paths == []
    assert config.saved_changes == []
    assert history.added == []
    assert session.invalidate_calls == 0


def test_switch_parse_error_returns_error_without_state_changes(tmp_path):
    """Ошибка разбора XML при переключении возвращает прежний текст."""
    path = tmp_path / "broken.xml"
    path.write_text("<not-a-build/>", encoding="utf-8")
    buildmod = FakeBuildmod(error=ValueError("в XML нет узла Build"))
    config = FakeConfig()
    history = FakeHistory()
    session = FakeSession()
    service = _service(
        session=session,
        config=config,
        history=history,
        buildmod=buildmod,
    )

    result = service.switch(str(path))

    assert result == {
        "ok": False,
        "error": "PoB не разобрал XML: в XML нет узла Build",
    }
    assert buildmod.paths == [str(path)]
    assert config.saved_changes == []
    assert history.added == []
    assert session.invalidate_calls == 0


def test_reload_without_build_clears_caches_and_returns_error():
    """reload без билда сбрасывает кэш и парсер и возвращает ошибку."""
    session = FakeSession()
    service = _service(session=session)

    result = service.reload()

    assert result == {"ok": False, "error": "билд не загружен"}
    assert session.events == ["invalidate", "reset_parser_cache", "load_build"]
    assert session.invalidate_calls == 1
    assert session.reset_parser_cache_calls == 1


def test_reload_with_build_returns_title_and_clears_caches():
    """reload перечитывает билд и возвращает прежний заголовок."""
    build = {
        "class": "Witch",
        "ascendancy": "Blood Mage",
        "level": 84,
        "stats": {},
        "slots": {},
    }
    session = FakeSession(build=build)
    service = _service(session=session)

    result = service.reload()

    assert result == {"ok": True, "title": "Witch · Blood Mage · 84 ур."}
    assert session.events == ["invalidate", "reset_parser_cache", "load_build"]


def _import_targets(path, package):
    targets = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            targets.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                up = node.level - 1
                base_parts = list(package[:-up] if up else package)
                if node.module:
                    base_parts.extend(node.module.split("."))
                base = ".".join(base_parts)
            else:
                base = node.module or ""
            if base and (not node.names or any(alias.name == "*" for alias in node.names)):
                targets.append(base)
            for alias in node.names:
                if alias.name == "*":
                    continue
                targets.append(f"{base}.{alias.name}" if base else alias.name)
    return targets


def test_store_history_keeps_only_storage_functions():
    """В store/history.py остались только чтение, запись и добавление записи."""
    tree = ast.parse(HISTORY_SOURCE.read_text(encoding="utf-8"))
    top_level = {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    all_functions = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }

    assert top_level == HISTORY_FUNCTIONS
    assert all_functions.isdisjoint(OLD_HISTORY_SCENARIOS)


def test_store_history_imports_only_stdlib_and_paths():
    """store/history.py не импортирует calc/config — только stdlib и paths."""
    targets = _import_targets(HISTORY_SOURCE, ["corepy", "store"])
    stdlib = set(sys.stdlib_module_names)

    offenders = [
        target
        for target in targets
        if target.split(".")[0] not in stdlib
        and not (target == "corepy.store.paths" or target.startswith("corepy.store.paths."))
    ]

    assert offenders == []
