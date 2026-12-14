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
    "corepy.web",
    "corepy.store.applog",
)
MAIN_FORBIDDEN_IMPORTS = (
    "corepy.calc",
    "corepy.engine",
    "corepy.market",
    "corepy.store.paths",
    "corepy.store.config",
    "corepy.store.datasets",
    "corepy.store.history",
    "corepy.store.applied",
    "corepy.desktop",
    BRIDGE,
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
WEB_PACKAGE_FILES = (
    "__init__.py",
    "schemas.py",
    "routes_system.py",
    "routes_overlay.py",
    "routes_build.py",
    "routes_items.py",
    "routes_compare.py",
    "routes_growth.py",
    "routes_static.py",
)
WEB_API_ROUTE_MODULES = (
    "routes_system",
    "routes_overlay",
    "routes_build",
    "routes_items",
    "routes_growth",
    "routes_compare",
)
WEB_ROUTE_MODULES = (*WEB_API_ROUTE_MODULES, "routes_static")
WEB_ALLOWED_IMPORTS = (
    "fastapi",
    "pydantic",
    "corepy.web",
    "corepy.app",
)
WEB_STATIC_STORE_IMPORT = "corepy.store.paths"
WEB_FORBIDDEN_IMPORTS = (
    "corepy.calc",
    "corepy.engine",
    "corepy.market",
    "corepy.main",
    "corepy.desktop",
    BRIDGE,
    "subprocess",
    "requests",
)
EXPECTED_REQUEST_MODELS = frozenset({
    "ItemRequest",
    "RefRequest",
    "PriceRow",
    "PricesRequest",
    "OverlayRequest",
    "ImportRequest",
    "SwitchRequest",
    "CompareItemsRequest",
    "OverlaySettings",
    "ApplyRequest",
    "UnapplyRequest",
    "SettingsRequest",
    "WhatIfRequest",
    "CompareRequest",
})
HISTORY_ALLOWED_IMPORTS = ("corepy.store.paths",)
HISTORY_REMOVED_FUNCTIONS = frozenset({
    "import_build",
    "switch_build",
    "set_current_build",
    "build_title",
})
LOWER_LAYERS = ("calc", "engine", "market", "store")
DESKTOP = CORE / "desktop"
DESKTOP_MODULES = (
    "__init__.py",
    "launcher.py",
    "native_window.py",
    "overlay_app.py",
    "hotkey_app.py",
    "overlay.py",
)
DESKTOP_WRAPPERS = ("launcher.py", "overlay_app.py", "hotkey_app.py")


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


def _module_scope_imported_names(path):
    """Абсолютные имена импортов на уровне модуля.

    Импорты внутри функций и классов не учитываются: ленивые импорты
    ``corepy.app``/``corepy.main`` в desktop-модулях разрешены.
    """
    package = list(path.relative_to(ROOT).with_suffix("").parts[:-1])
    names = []

    def visit(node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                up = node.level - 1
                base_parts = list(package[:-up] if up else package)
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
        for child in ast.iter_child_nodes(node):
            visit(child)

    for node in _tree(path).body:
        visit(node)
    return names


def _top_level_functions(path):
    return {
        node.name
        for node in _tree(path).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _top_level_function(path, name):
    for node in _tree(path).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    return None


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


def _is_main_guard(test):
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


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
    assert set(cached) == {"rate", "source", "updatedAt"}
    assert cached["rate"] >= 0
    assert rates.status(manual_rate=250.0) == {"rate": 250.0, "source": "manual", "updatedAt": None}


UI_WEB = ROOT / "ui-web"
UI_MODULE_NAMES = (
    "api",
    "ui",
    "state",
    "browser",
    "tabs",
    "build",
    "analysis",
    "dev",
    "plan",
    "prices",
    "ref",
    "compare",
    "item",
    "dialogs",
    "overlay",
    "demo",
)
UI_STATE_FIELDS = (
    "planRows",
    "planPrices",
    "devRows",
    "devPrices",
    "analysisLoaded",
    "planLoaded",
    "devLoaded",
    "wiCart",
)


def _ui_sources():
    return {
        path.relative_to(ROOT).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(UI_WEB.rglob("*.js"))
    }


def test_ui_web_index_loads_module_entry_without_inline_scripts():
    index = (UI_WEB / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", index, re.IGNORECASE | re.DOTALL)
    assert len(scripts) == 1
    attributes, body = scripts[0]
    assert body.strip() == ""
    assert re.search(r'\bsrc="/app\.js"', attributes)
    assert re.search(r'\btype="module"', attributes)
    assert len(re.findall(r"<script\b", index, re.IGNORECASE)) == 1
    assert '<script src="/app.js"></script>' not in index


def test_ui_web_has_entry_and_exactly_sixteen_modules():
    files = sorted(path.relative_to(ROOT).as_posix() for path in UI_WEB.rglob("*.js"))
    expected = {"ui-web/app.js"} | {f"ui-web/js/{name}.js" for name in UI_MODULE_NAMES}
    assert set(files) == expected
    assert len(files) == 17
    assert list(UI_WEB.rglob("*.mjs")) == []
    for relative, source in _ui_sources().items():
        assert "require(" not in source, relative


def test_ui_web_app_imports_modules_and_each_module_exports():
    sources = _ui_sources()
    app_source = sources["ui-web/app.js"]
    assert re.search(
        r"""import\b[^;]*?from\s+["']\./js/[^"']+\.js["']""",
        app_source,
        re.DOTALL,
    )
    for name in UI_MODULE_NAMES:
        source = sources.get(f"ui-web/js/{name}.js")
        assert source is not None, name
        assert re.search(r"\bexport\b", source), name


def test_ui_web_has_no_legacy_window_globals():
    for path in sorted(path for path in UI_WEB.rglob("*") if path.is_file()):
        assert "window.__" not in path.read_text(encoding="utf-8"), _relative(path)


def test_ui_web_browser_effects_only_in_browser_module():
    sources = _ui_sources()
    browser = sources.get("ui-web/js/browser.js", "")
    patterns = (r"\blocation\.", r"\bnavigator\.clipboard\b", r"\bsetTimeout\b")
    offenders = [
        (relative, pattern)
        for relative, source in sources.items()
        if relative != "ui-web/js/browser.js"
        for pattern in patterns
        if re.search(pattern, source)
    ]
    assert offenders == []
    assert re.search(r"\blocation\.reload\b", browser)
    assert re.search(r"\bnavigator\.clipboard\.readText\b", browser)
    assert re.search(r"\bsetTimeout\b", browser)


def test_ui_web_api_module_is_http_client_only():
    source = _ui_sources()["ui-web/js/api.js"]
    for token in ("document", "innerHTML", "card(", "rowItem(", "render", "esc("):
        assert token not in source, token
    assert "fetch(" in source


def test_ui_web_global_click_and_change_listeners_only_in_dev():
    listener = re.compile(r"""document\.addEventListener\(\s*["']([^"']+)["']""")
    found = {}
    for relative, source in _ui_sources().items():
        events = listener.findall(source)
        if events:
            found[relative] = events
    assert set(found) == {"ui-web/js/dev.js"}
    assert set(found["ui-web/js/dev.js"]) == {"click", "change"}


def test_ui_web_demo_modes_and_state_fields():
    sources = _ui_sources()
    demo = sources["ui-web/js/demo.js"]
    for mode in ("demo=compare", "demo=steps", "demo=cards", "demo=moves", "demo=cmpbuilds"):
        assert mode in demo, mode
    state_source = sources["ui-web/js/state.js"]
    match = re.search(r"export\s+const\s+state\s*=\s*\{", state_source)
    assert match is not None
    start = state_source.index("{", match.start())
    depth = 0
    body = ""
    for index in range(start, len(state_source)):
        char = state_source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                body = state_source[start:index + 1]
                break
    assert body, "объект state не найден"
    for field in UI_STATE_FIELDS:
        assert re.search(rf"\b{field}\b\s*:", body), field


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
    assert "corepy.store.applog" in targets
    assert any(_is_module_or_child(name, "corepy.web") for name in targets)
    assert "corepy.store.paths" not in targets


def test_main_has_no_transitional_wrappers():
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
    assert "_heavy_cache" not in source


def test_main_is_thin_assembly_point_without_routes_or_models():
    path = CORE / "main.py"
    source = path.read_text(encoding="utf-8")
    tree = _tree(path)
    route_methods = {
        "get",
        "post",
        "put",
        "delete",
        "patch",
        "options",
        "head",
        "api_route",
        "websocket",
    }
    route_decorators = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            if isinstance(target, ast.Attribute) and target.attr in route_methods:
                route_decorators.append((node.name, target.attr))
    assert route_decorators == []
    assert [node.name for node in ast.walk(tree) if isinstance(node, ast.ClassDef)] == []
    call_names = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Attribute):
            call_names.add(node.func.attr)
        elif isinstance(node.func, ast.Name):
            call_names.add(node.func.id)
    assert call_names.isdisjoint({
        "add_api_route",
        "available",
        "prepare",
        "ensure_ready",
        "on_event",
    })
    used_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            used_names.add(node.id)
        elif isinstance(node, ast.Attribute):
            used_names.add(node.attr)
        elif isinstance(node, ast.ImportFrom):
            used_names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            used_names.update(alias.name.split(".")[-1] for alias in node.names)
    assert used_names.isdisjoint({"BaseModel", "APIRouter"})
    assert "on_event" not in used_names
    assert "create_app" in source
    assert "app = create_app()" in source
    assert "lifespan" in source
    assert "log_startup" in source
    assert "@app.exception_handler" in source
    assert "include_router" in source
    assert "app.state.ctx" in source
    assert len(source.splitlines()) <= 60


def test_main_exposes_ctx_seam_and_optional_ctx_parameter():
    from corepy import main as mainmod

    parameters = inspect.signature(mainmod.create_app).parameters
    assert list(parameters) == ["ctx"]
    assert parameters["ctx"].default is None
    assert mainmod.ctx is mainmod.app.state.ctx


def test_main_calls_create_context_only_inside_create_app():
    tree = _tree(CORE / "main.py")
    create_app = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "create_app"
    )
    all_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and _call_name(node) == "create_context"
    ]
    inside_calls = [
        node
        for node in ast.walk(create_app)
        if isinstance(node, ast.Call) and _call_name(node) == "create_context"
    ]
    assert len(all_calls) == 1
    assert inside_calls == all_calls


def test_main_lifespan_logs_startup_inside_create_app():
    tree = _tree(CORE / "main.py")
    create_app = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "create_app"
    )
    lifespans = [
        node
        for node in create_app.body
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "lifespan"
    ]
    assert len(lifespans) == 1
    calls = {
        _call_name(node)
        for node in ast.walk(lifespans[0])
        if isinstance(node, ast.Call)
    }
    assert "log_startup" in calls


@pytest.mark.parametrize("name", WEB_PACKAGE_FILES)
def test_web_package_file_exists(name):
    assert (CORE / "web" / name).is_file()


def test_web_imports_only_allowed_modules():
    offenders = []
    for path in _py_files(CORE / "web"):
        for name in _import_targets(path):
            if _import_is_allowed(name, WEB_ALLOWED_IMPORTS):
                continue
            if path == CORE / "web" / "routes_static.py" and (
                name == WEB_STATIC_STORE_IMPORT
                or name.startswith(f"{WEB_STATIC_STORE_IMPORT}.")
            ):
                continue
            offenders.append((_relative(path), name))
    assert offenders == []


def test_web_does_not_import_main():
    offenders = [
        (_relative(path), name)
        for path in _py_files(CORE / "web")
        for name in _import_targets(path)
        if _is_module_or_child(name, "corepy.main")
    ]
    assert offenders == []


@pytest.mark.parametrize("name", WEB_ROUTE_MODULES)
def test_web_route_module_defines_build_router(name):
    path = CORE / "web" / f"{name}.py"
    function = _top_level_function(path, "build_router")
    assert function is not None
    parameters = [arg.arg for arg in function.args.args]
    if name == "routes_static":
        assert "ctx" not in parameters
    else:
        assert "ctx" in parameters


def test_web_does_not_import_lower_layers_or_process_modules():
    static_path = CORE / "web" / "routes_static.py"
    offenders = []
    for path in _py_files(CORE / "web"):
        for name in _import_targets(path):
            forbidden = any(_is_module_or_child(name, bad) for bad in WEB_FORBIDDEN_IMPORTS)
            store_outside_static = _is_module_or_child(name, "corepy.store") and not (
                path == static_path and _is_module_or_child(name, WEB_STATIC_STORE_IMPORT)
            )
            if forbidden or store_outside_static:
                offenders.append((_relative(path), name))
    assert offenders == []


def test_route_handlers_are_defined_only_in_web_route_modules():
    route_methods = {
        "get",
        "post",
        "put",
        "delete",
        "patch",
        "options",
        "head",
        "api_route",
        "websocket",
    }
    handlers = {}
    for path in _py_files(CORE):
        for node in ast.walk(_tree(path)):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                target = decorator.func if isinstance(decorator, ast.Call) else decorator
                if isinstance(target, ast.Attribute) and target.attr in route_methods:
                    handlers.setdefault(_relative(path), []).append(node.name)
    api_files = {f"corepy/web/{name}.py" for name in WEB_API_ROUTE_MODULES}
    static_files = {f"corepy/web/{name}.py" for name in WEB_ROUTE_MODULES if name not in WEB_API_ROUTE_MODULES}
    assert set(handlers) == api_files | static_files
    assert sum(len(handlers[file]) for file in api_files) == 36
    assert sum(len(handlers[file]) for file in static_files) == 5


def test_js_route_is_defined_only_in_web_static_module():
    users = {
        _relative(path)
        for path in _py_files(CORE)
        for node in ast.walk(_tree(path))
        if isinstance(node, ast.Constant) and node.value == "/js/{name}.js"
    }
    assert users == {"corepy/web/routes_static.py"}


def test_rates_route_is_defined_only_in_web_growth_module():
    users = {
        _relative(path)
        for path in _py_files(CORE)
        for node in ast.walk(_tree(path))
        if isinstance(node, ast.Constant) and node.value == "/api/rates"
    }
    assert users == {"corepy/web/routes_growth.py"}


def test_web_models_are_only_fourteen_request_schemas():
    definitions = {}
    for path in _py_files(CORE / "web"):
        for node in ast.walk(_tree(path)):
            if not isinstance(node, ast.ClassDef):
                continue
            bases = [ast.unparse(base) for base in node.bases]
            if any(base == "BaseModel" or base.endswith(".BaseModel") for base in bases):
                definitions.setdefault(_relative(path), set()).add(node.name)
    assert definitions == {"corepy/web/schemas.py": set(EXPECTED_REQUEST_MODELS)}


def test_web_has_no_response_models():
    offenders = []
    for path in _py_files(CORE / "web"):
        for node in ast.walk(_tree(path)):
            is_response_model = (
                isinstance(node, ast.Call)
                and any(keyword.arg == "response_model" for keyword in node.keywords)
            ) or (
                isinstance(node, ast.Attribute) and node.attr == "response_model"
            )
            if is_response_model:
                offenders.append(_relative(path))
    assert offenders == []


def test_web_has_no_overlay_launch_command():
    offenders = []
    for path in _py_files(CORE / "web"):
        for node in ast.walk(_tree(path)):
            if isinstance(node, ast.Name) and node.id in {"Popen", "overlay_app"}:
                offenders.append((_relative(path), node.id))
            elif isinstance(node, ast.Attribute) and (
                node.attr in {"Popen", "creationflags", "overlay_app"}
                or _dotted(node) == "sys.executable"
            ):
                offenders.append((_relative(path), node.attr))
            elif (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and ("--overlay" in node.value or "overlay_app" in node.value)
            ):
                offenders.append((_relative(path), node.value))
    assert offenders == []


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


@pytest.mark.parametrize("name", DESKTOP_MODULES)
def test_desktop_package_contains_required_modules(name):
    assert (DESKTOP / name).is_file()


def test_desktop_wrappers_exist_and_native_window_removed():
    for name in DESKTOP_WRAPPERS:
        assert (CORE / name).is_file()
    assert not (CORE / "native_window.py").exists()


@pytest.mark.parametrize("name", DESKTOP_WRAPPERS)
def test_desktop_wrapper_exports_main_and_stays_thin(name):
    path = CORE / name
    module = Path(name).stem
    tree = _tree(path)
    imported = _imported_names(path)
    allowed_stdlib = ("multiprocessing", "sys")
    offenders = []
    for target in imported:
        if target == f"corepy.desktop.{module}" or target.startswith(
            f"corepy.desktop.{module}."
        ):
            continue
        if target.split(".")[0] in allowed_stdlib:
            continue
        offenders.append(target)
    assert offenders == []
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.level == 0
        and node.module == f"corepy.desktop.{module}"
        and any(alias.name == "main" for alias in node.names)
        for node in ast.walk(tree)
    )
    assert not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        for node in ast.walk(tree)
    )
    unexpected = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            continue
        if isinstance(node, ast.If) and _is_main_guard(node.test):
            continue
        unexpected.append(type(node).__name__)
    assert unexpected == []


def test_desktop_package_exports_overlay_command():
    from corepy.desktop import overlay as overlay_module
    from corepy.desktop import overlay_command

    assert overlay_command is overlay_module.overlay_command


def test_desktop_does_not_import_lower_layers_or_define_second_hotkey():
    forbidden = ("corepy.calc", "corepy.engine", "corepy.market", BRIDGE)
    offenders = [
        (_relative(path), name)
        for path in _py_files(DESKTOP)
        for name in _import_targets(path)
        if any(_is_module_or_child(name, bad) for bad in forbidden)
    ]
    assert offenders == []
    hotkey_files = set()
    for path in _py_files(CORE):
        for node in ast.walk(_tree(path)):
            hotkey_symbol = (
                (isinstance(node, ast.Attribute) and node.attr == "RegisterHotKey")
                or (isinstance(node, ast.Name) and node.id == "RegisterHotKey")
            )
            if hotkey_symbol:
                hotkey_files.add(_relative(path))
    assert hotkey_files == {"corepy/desktop/hotkey_app.py"}


def test_desktop_modules_have_no_forbidden_top_level_imports():
    paths = _py_files(DESKTOP)
    assert paths
    forbidden = ("corepy.app", "corepy.main", "fastapi", "corepy.web")
    offenders = [
        (_relative(path), name)
        for path in paths
        for name in _module_scope_imported_names(path)
        if any(_is_module_or_child(name, bad) for bad in forbidden)
    ]
    assert offenders == []


def test_overlay_command_is_the_only_overlay_process_builder():
    overlay_path = DESKTOP / "overlay.py"
    assert "overlay_command" in _top_level_functions(overlay_path)
    overlay_literals = set(_literal_strings(_tree(overlay_path)))
    assert "--overlay" in overlay_literals
    assert "corepy.overlay_app" in overlay_literals

    for path in (CORE / "app" / "overlay.py", DESKTOP / "hotkey_app.py"):
        literals = set(_literal_strings(_tree(path)))
        assert "--overlay" not in literals, _relative(path)
        assert "corepy.overlay_app" not in literals, _relative(path)
        imported = _imported_names(path)
        assert any(
            name == "corepy.desktop.overlay" or name.endswith(".overlay_command")
            for name in imported
        ), _relative(path)
        assert any(
            isinstance(node, ast.Call) and _call_name(node) == "overlay_command"
            for node in ast.walk(_tree(path))
        ), _relative(path)


@pytest.mark.parametrize("name", ["overlay_app.py", "hotkey_app.py"])
def test_desktop_launchers_import_overlay_from_app(name):
    names = _imported_names(DESKTOP / name)
    assert "corepy.app.overlay" in names
    assert "corepy.overlay" not in names


def test_launcher_and_build_script_keep_corepy_main_app_entry():
    launcher_source = (DESKTOP / "launcher.py").read_text(encoding="utf-8")
    assert "from corepy.main import app" in launcher_source
    build_script = (TOOLS / "build-exe.cmd").read_text(encoding="utf-8")
    assert "--collect-submodules corepy" in build_script
    assert "corepy\\launcher.py" in build_script


@pytest.mark.parametrize("layer", LOWER_LAYERS)
def test_lower_layers_do_not_import_app_or_web(layer):
    offenders = [
        (_relative(path), name)
        for path in _py_files(CORE / layer)
        for name in _import_targets(path)
        if any(_is_module_or_child(name, bad) for bad in ("corepy.app", "corepy.web"))
    ]
    assert offenders == []
