"""Архитектурные границы этапа 2.1–2.2: store/engine/market, calc и пересборка баз.

Исходники читаются через AST и ``inspect``, поэтому проверки не зависят от имён
приватных функций, не запускают Lua, сеть и не читают данные оператора.
"""
import ast
import inspect
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "corepy"
TOOLS = ROOT / "tools"
TESTS = ROOT / "tests"

BRIDGE = "pob" + "_calc"
LEGACY_FILE_NAMES = (
    "paths",
    "settings",
    "applog",
    "history",
    "applied",
    "pob",
    "trade",
    "rates",
    "parser",
    "build",
    "advice",
    "combat",
    "itemcompare",
    "importcodes",
    "psfmt",
    "dev",
    "doctor",
    "economy",
    "whatif",
    "compare",
    "baserebuild",
)
LEGACY_MODULES = tuple(f"corepy.{name}" for name in LEGACY_FILE_NAMES)
DATA_FILES = ("bases.json", "gems.json")
CALC_ALLOWED_STORE_IMPORT = "corepy.store.paths"
CALC_FORBIDDEN_IMPORTS = (
    "corepy.engine",
    "corepy.market",
    "corepy.store.config",
    "corepy.store.applied",
    "corepy.store",
    BRIDGE,
    "requests",
    "subprocess",
)
CALC_NETWORK_MODULES = ("socket", "urllib", "http", "httplib", "ftplib", "smtplib", "requests")
CALC_LUA_IMPORTS = ("ctypes",)
CALC_LUA_NAMES = (BRIDGE, "_LUA_LOCK", "lua_State")
APP_ALLOWED_IMPORTS = (
    "corepy.app",
    "corepy.calc",
    "corepy.engine",
    "corepy.market",
    "corepy.store",
    "corepy.desktop",
)
MAIN_ALLOWED_IMPORTS = (
    "fastapi",
    "pydantic",
    "corepy.app",
    "corepy.store.paths",
    "corepy.store.applog",
)
MAIN_FORBIDDEN_IMPORTS = (
    "corepy.calc",
    "corepy.engine",
    "corepy.market",
    "corepy.store.config",
    "corepy.store.datasets",
    "corepy.store.history",
    "corepy.store.applied",
)
MAIN_REMOVED_WRAPPERS = frozenset({
    "_load_build",
    "_effective",
    "_load_cfg",
    "_divine_rate",
    "_cache_key",
    "_cached",
    "_peek",
    "_move_text",
    "_build_path",
    "_heavy_cache",
})
HISTORY_ALLOWED_IMPORTS = ("corepy.store.paths",)
HISTORY_REMOVED_FUNCTIONS = frozenset({
    "import_build",
    "switch_build",
    "set_current_build",
    "build_title",
})
LOWER_LAYERS = ("calc", "engine", "market", "store")


def _py_files(*roots):
    files = set()
    for root in roots:
        files.update(root.rglob("*.py"))
    return sorted(files)


def _tree(path):
    return ast.parse(path.read_text(encoding="utf-8"))


def _relative(path):
    return path.relative_to(ROOT).as_posix()


def _imported_names(path):
    """Возвращает абсолютные имена модулей и импортированных из них имён."""
    package = list(path.relative_to(ROOT).with_suffix("").parts[:-1])
    names = []
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                up = node.level - 1
                base_parts = package[:-up] if up else package
                base_parts = list(base_parts)
                if node.module:
                    base_parts.extend(node.module.split("."))
                base = ".".join(base_parts)
            else:
                base = node.module or ""
            if base:
                names.append(base)
            for alias in node.names:
                if alias.name == "*":
                    continue
                names.append(f"{base}.{alias.name}" if base else alias.name)
    return names


def _import_targets(path):
    """Абсолютные цели импортов: модули и импортированные из них имена.

    База ``from ... import`` не считается отдельной целью, поэтому
    ``from ..store import paths`` даёт только ``corepy.store.paths``.
    """
    package = list(path.relative_to(ROOT).with_suffix("").parts[:-1])
    targets = []
    for node in ast.walk(_tree(path)):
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


def _top_level_functions(path):
    return {
        node.name
        for node in _tree(path).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _calc_import_allowed(name):
    if name.split(".")[0] in sys.stdlib_module_names:
        return True
    if name == "corepy.calc" or name.startswith("corepy.calc."):
        return True
    return name == CALC_ALLOWED_STORE_IMPORT or name.startswith(f"{CALC_ALLOWED_STORE_IMPORT}.")


def _is_module_or_child(name, module):
    return name == module or name.startswith(f"{module}.")


def _import_is_allowed(name, allowed_prefixes):
    root = name.split(".")[0]
    if root in sys.stdlib_module_names:
        return True
    return any(_is_module_or_child(name, prefix) for prefix in allowed_prefixes)


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return ""
    parts.append(node.id)
    return ".".join(reversed(parts))


def _call_name(node):
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _literal_strings(node):
    return [
        child.value
        for child in ast.walk(node)
        if isinstance(child, ast.Constant) and isinstance(child.value, str)
    ]


def _write_mode(call):
    modes = []
    if len(call.args) >= 2:
        modes.extend(_literal_strings(call.args[1]))
    for keyword in call.keywords:
        if keyword.arg == "mode":
            modes.extend(_literal_strings(keyword.value))
    return any(set(mode) & set("wax+") for mode in modes)


def test_lua_bridge_file_exists():
    assert (TOOLS / f"{BRIDGE}.py").is_file()


def test_lua_bridge_imported_only_by_engine():
    importers = []
    for path in _py_files(CORE, TOOLS, TESTS):
        if path == TOOLS / f"{BRIDGE}.py":
            continue
        for name in _imported_names(path):
            if name == BRIDGE or name.startswith(f"{BRIDGE}.") or name.endswith(f".{BRIDGE}"):
                importers.append(_relative(path))
                break
    assert importers == ["corepy/engine/pob.py"]


@pytest.mark.parametrize("name", LEGACY_FILE_NAMES)
def test_legacy_modules_are_removed(name):
    assert not (CORE / f"{name}.py").exists()


def test_no_legacy_module_imports():
    offenders = [
        (_relative(path), name)
        for path in _py_files(CORE, TOOLS, TESTS)
        for name in _imported_names(path)
        if any(name == old or name.startswith(f"{old}.") for old in LEGACY_MODULES)
    ]
    assert offenders == []


def test_no_legacy_corepy_attribute_references():
    offenders = []
    for path in _py_files(CORE, TOOLS, TESTS):
        for node in ast.walk(_tree(path)):
            if not isinstance(node, ast.Attribute):
                continue
            chain = _dotted(node).split(".")
            if len(chain) >= 2 and chain[0] == "corepy" and chain[1] in LEGACY_FILE_NAMES:
                offenders.append((_relative(path), ".".join(chain)))
    assert offenders == []


def test_tools_gen_gems_removed():
    assert not (TOOLS / "gen-gems.py").exists()


def test_rebuild_sources_have_no_subprocess_or_hardcoded_pob():
    from corepy.app import system as systemmod

    sources = {
        "corepy/calc/baserebuild.py": (CORE / "calc" / "baserebuild.py").read_text(encoding="utf-8"),
        "corepy/app/system.py:SystemService.rebuild": inspect.getsource(systemmod.SystemService.rebuild),
    }
    tokens = ("subprocess", "gen-gems", "POB_DIR", "PathOfBuilding", "rebuild_all")
    for where, source in sources.items():
        for token in tokens:
            assert token not in source, f"{token} найден в {where}"


def test_baserebuild_imports_only_stdlib_without_subprocess():
    names = _imported_names(CORE / "calc" / "baserebuild.py")
    roots = {name.split(".")[0] for name in names}
    assert roots <= set(sys.stdlib_module_names)
    assert "subprocess" not in roots
    assert not any(name == BRIDGE or name.startswith("corepy") for name in names)


def test_bases_and_gems_data_write_only_in_datasets():
    callers = set()
    for path in _py_files(CORE):
        for node in ast.walk(_tree(path)):
            if not isinstance(node, ast.Call) or _call_name(node) != "data_write" or not node.args:
                continue
            if set(_literal_strings(node.args[0])) & set(DATA_FILES):
                callers.add(_relative(path))
    assert callers == {"corepy/store/datasets.py"}


def test_bases_and_gems_not_written_elsewhere():
    offenders = []
    for path in _py_files(CORE):
        relative = _relative(path)
        if relative == "corepy/store/datasets.py":
            continue
        for node in ast.walk(_tree(path)):
            if not isinstance(node, ast.Call):
                continue
            name = _call_name(node)
            if (
                name == "open"
                and node.args
                and _write_mode(node)
                and any(
                    data_file in value
                    for value in _literal_strings(node.args[0])
                    for data_file in DATA_FILES
                )
            ):
                offenders.append(relative)
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr in {"write_text", "write_bytes"}
                and any(
                    data_file in value
                    for value in _literal_strings(node.func.value)
                    for data_file in DATA_FILES
                )
            ):
                offenders.append(relative)
    assert offenders == []


def test_dataset_writers_defined_only_in_datasets():
    definitions = set()
    for path in _py_files(CORE):
        for node in ast.walk(_tree(path)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in {"write_bases", "write_gems"}:
                definitions.add(_relative(path))
    assert definitions == {"corepy/store/datasets.py"}


def test_config_json_has_single_owner():
    config_path_attributes = []
    direct_opens = []
    for path in _py_files(CORE):
        relative = _relative(path)
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.Attribute) and node.attr == "config_path":
                config_path_attributes.append(relative)
            if not isinstance(node, ast.Call):
                continue
            name = _call_name(node)
            if (
                name == "open"
                and node.args
                and relative != "corepy/store/config.py"
                and any("config.json" in value for value in _literal_strings(node.args[0]))
            ):
                direct_opens.append(relative)
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr in {"read_text", "write_text", "read_bytes", "write_bytes"}
                and relative != "corepy/store/config.py"
                and any("config.json" in value for value in _literal_strings(node.func.value))
            ):
                direct_opens.append(relative)
    assert config_path_attributes == []
    assert direct_opens == []


def test_market_does_not_import_config():
    importers = [
        _relative(path)
        for path in _py_files(CORE / "market")
        for name in _imported_names(path)
        if name.startswith(("corepy.store.config", "corepy.settings"))
    ]
    assert importers == []


def test_calc_imports_only_stdlib_own_package_and_store_paths():
    offenders = [
        (_relative(path), name)
        for path in _py_files(CORE / "calc")
        for name in _import_targets(path)
        if not _calc_import_allowed(name)
    ]
    assert offenders == []


def test_calc_does_not_import_engine_market_config_bridge_network_or_lua():
    offenders = []
    for path in _py_files(CORE / "calc"):
        for name in _import_targets(path):
            if name == CALC_ALLOWED_STORE_IMPORT or name.startswith(f"{CALC_ALLOWED_STORE_IMPORT}."):
                continue
            root = name.split(".")[0]
            blocked = (
                any(name == bad or name.startswith(f"{bad}.") for bad in CALC_FORBIDDEN_IMPORTS)
                or root in CALC_NETWORK_MODULES
                or root in CALC_LUA_IMPORTS
            )
            if blocked:
                offenders.append((_relative(path), name))
    assert offenders == []


def test_calc_does_not_touch_lua_bridge():
    offenders = []
    for path in _py_files(CORE / "calc"):
        relative = _relative(path)
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.Name) and node.id in CALC_LUA_NAMES:
                offenders.append((relative, node.id))
            elif isinstance(node, ast.Attribute) and node.attr in CALC_LUA_NAMES:
                offenders.append((relative, node.attr))
            elif (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and any(token in node.value for token in CALC_LUA_NAMES)
            ):
                offenders.append((relative, node.value))
    assert offenders == []


def test_calc_does_not_read_config_or_write_files():
    offenders = []
    for path in _py_files(CORE / "calc"):
        relative = _relative(path)
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and "config.json" in node.value:
                offenders.append((relative, "config.json"))
            elif isinstance(node, ast.Attribute) and node.attr in {
                "config_path",
                "write_text",
                "write_bytes",
                "data_write",
            }:
                offenders.append((relative, node.attr))
            elif isinstance(node, ast.Call) and _call_name(node) == "open" and _write_mode(node):
                offenders.append((relative, "open-write"))
            elif isinstance(node, ast.Call) and _call_name(node) == "data_write":
                offenders.append((relative, "data_write"))
    assert offenders == []


def test_store_applied_keeps_only_storage_operations():
    path = CORE / "store" / "applied.py"
    functions = _top_level_functions(path)
    assert {name for name in functions if not name.startswith("_")} == {"load", "save", "add", "remove"}
    assert functions.isdisjoint({"effective_xml", "stats_from_pob", "key_for"})
    forbidden_imports = ("corepy.calc", "corepy.engine", "corepy.parser")
    assert not any(
        _is_module_or_child(name, bad)
        for name in _imported_names(path)
        for bad in forbidden_imports
    )


def test_calc_applied_keeps_xml_part_without_store_or_engine():
    path = CORE / "calc" / "applied.py"
    assert {"effective_xml", "stats_from_pob", "key_for"} <= _top_level_functions(path)
    forbidden_imports = ("corepy.store", "corepy.engine")
    assert not any(
        _is_module_or_child(name, bad) or _is_module_or_child(name, BRIDGE)
        for name in _imported_names(path)
        for bad in forbidden_imports
    )


def test_app_session_uses_calc_applied_for_xml_part():
    path = CORE / "app" / "session.py"
    assert "corepy.calc.applied" in _imported_names(path)
    source = path.read_text(encoding="utf-8")
    assert "effective_xml(" in source
    assert "stats_from_pob(" in source
    main_source = (CORE / "main.py").read_text(encoding="utf-8")
    assert "effective_xml(" not in main_source
    assert "stats_from_pob(" not in main_source
    assert "appliedmod.effective_xml" not in main_source
    assert "appliedmod.stats_from_pob" not in main_source
    assert "appliedmod.key_for" not in main_source


def test_app_package_does_not_import_fastapi():
    offenders = [
        (_relative(path), name)
        for path in _py_files(CORE / "app")
        for name in _imported_names(path)
        if name == "fastapi" or name.startswith("fastapi.")
    ]
    assert offenders == []


def test_fetch_mods_imports_calc_parser():
    names = _imported_names(TOOLS / "fetch_mods.py")
    assert "corepy.calc.parser" in names
    assert not any(name == "corepy.parser" or name.startswith("corepy.parser.") for name in names)


def test_market_has_no_removed_league_or_rate_functions():
    functions = set()
    for path in _py_files(CORE / "market"):
        for node in ast.walk(_tree(path)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.add(node.name)
    assert functions.isdisjoint({"current_league", "manual_rate"})


def test_trade_link_functions_require_league():
    from corepy.market import trade

    for name in ("search_url", "url_for_query", "price_for_query", "attach_plan_links"):
        parameters = inspect.signature(getattr(trade, name)).parameters
        assert "league" in parameters, f"{name} должен принимать лигу"
        assert parameters["league"].default is inspect.Parameter.empty, f"{name}: лига обязательна"


def test_trade_url_template_only_in_market_trade():
    users = {
        _relative(path)
        for path in _py_files(CORE)
        if "trade2/search" in path.read_text(encoding="utf-8")
    }
    assert users == {"corepy/market/trade.py"}


def test_trade_url_generators_defined_only_in_market_trade():
    definitions = set()
    for path in _py_files(CORE):
        for node in ast.walk(_tree(path)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in {
                "encode_query",
                "url_for_query",
            }:
                definitions.add(_relative(path))
    assert definitions == {"corepy/market/trade.py"}


def test_trade_query_encoding_only_in_market_trade():
    encoding_calls = {"zlib.compressobj", "base64.urlsafe_b64encode"}
    users = set()
    for path in _py_files(CORE):
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.Call) and _dotted(node.func) in encoding_calls:
                users.add(_relative(path))
    assert users == {"corepy/market/trade.py"}


def test_rates_status_does_not_call_network(monkeypatch):
    from corepy.market import rates

    def fail(*_args, **_kwargs):
        raise AssertionError("status не должен запрашивать курс из сети")

    monkeypatch.setattr(rates, "fetch_rate", fail)
    cached = rates.status()
    assert set(cached) == {"rate", "source"}
    assert cached["rate"] >= 0
    assert rates.status(manual_rate=250.0) == {"rate": 250.0, "source": "manual"}


def test_ui_web_has_no_es_modules():
    ui = ROOT / "ui-web"
    index = (ui / "index.html").read_text(encoding="utf-8")
    assert 'type="module"' not in index
    assert re.findall(r'<script[^>]*src="([^"]+)"', index) == ["/app.js"]
    assert sorted(path.name for path in ui.rglob("*.js")) == ["app.js"]
    assert list(ui.rglob("*.mjs")) == []
    app_js = (ui / "app.js").read_text(encoding="utf-8")
    assert not re.search(r"^\s*(import|export)\s", app_js, re.MULTILINE)


def test_app_imports_only_stdlib_and_allowed_layers():
    offenders = [
        (_relative(path), name)
        for path in _py_files(CORE / "app")
        for name in _import_targets(path)
        if not _import_is_allowed(name, APP_ALLOWED_IMPORTS)
    ]
    assert offenders == []


def test_app_does_not_import_main_or_web():
    forbidden = ("corepy.main", "corepy.web")
    offenders = [
        (_relative(path), name)
        for path in _py_files(CORE / "app")
        for name in _import_targets(path)
        if any(_is_module_or_child(name, bad) for bad in forbidden)
    ]
    assert offenders == []


def test_main_imports_only_allowed_modules():
    offenders = [
        name
        for name in _import_targets(CORE / "main.py")
        if not _import_is_allowed(name, MAIN_ALLOWED_IMPORTS)
    ]
    assert offenders == []


def test_main_does_not_import_lower_layers():
    offenders = [
        name
        for name in _import_targets(CORE / "main.py")
        if any(_is_module_or_child(name, bad) for bad in MAIN_FORBIDDEN_IMPORTS)
    ]
    assert offenders == []


def test_main_imports_app_and_storage_modules():
    targets = _import_targets(CORE / "main.py")
    assert any(_is_module_or_child(name, "corepy.app") for name in targets)
    assert "corepy.store.paths" in targets
    assert "corepy.store.applog" in targets


def test_main_has_no_transitional_wrappers_and_builds_context():
    path = CORE / "main.py"
    source = path.read_text(encoding="utf-8")
    found = set()
    for node in ast.walk(_tree(path)):
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in MAIN_REMOVED_WRAPPERS
        ):
            found.add(node.name)
        elif isinstance(node, ast.Name) and node.id in MAIN_REMOVED_WRAPPERS:
            found.add(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in MAIN_REMOVED_WRAPPERS:
            found.add(node.attr)
    assert found == set()
    assert "create_context" in source
    assert "ctx = create_context()" in source
    assert "_heavy_cache" not in source


def test_store_history_keeps_only_storage_operations():
    path = CORE / "store" / "history.py"
    functions = _top_level_functions(path)
    assert {name for name in functions if not name.startswith("_")} == {
        "read_history",
        "save_history",
        "add_entry",
    }
    assert "_history_path" in functions
    assert functions.isdisjoint(HISTORY_REMOVED_FUNCTIONS)


def test_store_history_imports_only_paths():
    path = CORE / "store" / "history.py"
    targets = _import_targets(path)
    offenders = [
        name for name in targets if not _import_is_allowed(name, HISTORY_ALLOWED_IMPORTS)
    ]
    assert offenders == []


def test_overlay_module_lives_only_in_app():
    assert not (CORE / "overlay.py").exists()
    assert (CORE / "app" / "overlay.py").is_file()


@pytest.mark.parametrize("name", ["overlay_app.py", "hotkey_app.py"])
def test_desktop_launchers_import_overlay_from_app(name):
    names = _imported_names(CORE / name)
    assert "corepy.app.overlay" in names
    assert "corepy.overlay" not in names


@pytest.mark.parametrize("layer", LOWER_LAYERS)
def test_lower_layers_do_not_import_app_or_web(layer):
    offenders = [
        (_relative(path), name)
        for path in _py_files(CORE / layer)
        for name in _import_targets(path)
        if any(_is_module_or_child(name, bad) for bad in ("corepy.app", "corepy.web"))
    ]
    assert offenders == []
