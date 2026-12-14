"""Сверка документации PoE2Pawn с фактическим кодом (этап 3.3).

Тесты читают только файлы репозитория — ``README.md``, ``docs/КАК_ЧИТАТЬ_КОД.md``
и ``docs/diagrams/PoE2Pawn.drawio``, — а реестр маршрутов берут из импортированного
приложения. Сеть, PoB и данные оператора не используются: конфиг и ``data/``
подменены общим герметичным харнессом ``tests/conftest.py``.
"""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from corepy.main import app

ROOT = Path(__file__).resolve().parents[1]

# Служебные маршруты FastAPI не входят в реестр проекта.
SERVICE_ROUTES = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}

# Модули, перенесённые в пакеты этапов 2.1–3.2: в документации их старых
# корневых путей быть не должно.
DELETED_ROOT_MODULES = (
    "corepy/parser.py",
    "corepy/build.py",
    "corepy/advice.py",
    "corepy/combat.py",
    "corepy/itemcompare.py",
    "corepy/importcodes.py",
    "corepy/psfmt.py",
    "corepy/dev.py",
    "corepy/doctor.py",
    "corepy/economy.py",
    "corepy/whatif.py",
    "corepy/compare.py",
    "corepy/trade.py",
    "corepy/rates.py",
    "corepy/baserebuild.py",
    "corepy/applied.py",
    "corepy/history.py",
    "corepy/settings.py",
    "corepy/paths.py",
    "corepy/applog.py",
    "corepy/overlay.py",
    "corepy/pob.py",
    "corepy/native_window.py",
)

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

README_REQUIRED_FACTS = (
    "pobPath",
    "pobDir",
    "config.json",
    "/api/rates",
    "#setRatesHint",
)

README_TEST_COMMANDS = (
    "pytest",
    "npm.cmd test",
    "npm.cmd run coverage",
    "ruff",
    "tests-js",
)

README_PACKAGE_PATHS = (
    "corepy/web/",
    "corepy/app/",
    "corepy/calc/",
    "corepy/engine/",
    "corepy/market/",
    "corepy/store/",
    "corepy/desktop/",
    "ui-web/js/",
)

DOCS_REQUIRED_FACTS = (
    "pobPath",
    "pobDir",
    "config.json",
    "/api/rates",
    "#setRatesHint",
    "npm.cmd test",
    "npm.cmd run coverage",
    "ruff_diff.py",
    "tests-js",
    "coverage",
    "tests/test_rates.py",
    "ui-web/js/dev.js",
)

NODE_PHRASE = "Node.js и Vitest/jsdom — только для тестов"

DRAWIO_REQUIRED_LABELS = (
    "corepy/web/",
    "corepy/app/",
    "corepy/calc/",
    "corepy/market/",
    "corepy/store/",
    "corepy/engine/",
    "corepy/desktop/",
    "/api/rates",
    "routes_growth.py",
    "corepy/market/rates.py",
    "corepy/store/config.py",
    "pobPath",
    "pobDir",
    "ui-web/app.js",
    "ui-web/js/",
    "tools/pob_calc.py",
    "config.json",
)

DRAWIO_OLD_HELPERS = (
    "_effective()",
    "_load_cfg()",
    "_cached()",
    "_heavy_cache",
)

ROUTE_TOKEN_RE = re.compile(r"/(?:api|js)/[A-Za-z0-9_./{}-]+")


def _iter_routes(routes):
    """Разворачивает вложенные роутеры, в том числе ``_IncludedRouter`` FastAPI."""
    for route in routes:
        nested = getattr(route, "routes", None)
        if nested is not None and not getattr(route, "methods", None):
            yield from _iter_routes(nested)
            continue
        original_router = getattr(route, "original_router", None)
        if original_router is not None:
            yield from _iter_routes(getattr(original_router, "routes", ()))
            continue
        effective_candidates = getattr(route, "effective_candidates", None)
        if callable(effective_candidates):
            for candidate in effective_candidates():
                yield candidate.original_route
            continue
        yield route


def _project_route_pairs():
    """Собирает пары «метод + путь» маршрутов проекта без служебных FastAPI."""
    routes = set()
    for route in _iter_routes(app.routes):
        path = getattr(route, "path", None)
        if path is None or path in SERVICE_ROUTES:
            continue
        for method in getattr(route, "methods", set()) or set():
            routes.add((method, path))
    return routes


ROUTE_PAIRS = _project_route_pairs()
ROUTE_PATHS = {path for _method, path in ROUTE_PAIRS}


def _read(relative):
    return (ROOT / relative).read_text(encoding="utf-8")


def _route_pattern(path):
    parts = re.split(r"(\{[^}]+\})", path)
    return "".join("[^/]+" if part.startswith("{") and part.endswith("}") else re.escape(part) for part in parts)


def _matches_registered_route(token):
    return any(re.fullmatch(_route_pattern(path), token) for path in ROUTE_PATHS)


def _unknown_route_tokens(text):
    """Токены ``/api/...`` и ``/js/...``, которых нет в реестре маршрутов."""
    unknown = set()
    for match in ROUTE_TOKEN_RE.finditer(text):
        token = match.group(0).rstrip(".")
        if token.endswith("..."):
            continue
        if not _matches_registered_route(token):
            unknown.add(token)
    return sorted(unknown)


def _ui_modules_span(text):
    """Минимальная длина фрагмента, где встречаются все 16 имён модулей вместе."""
    pattern = re.compile(r"\b(?:" + "|".join(re.escape(name) for name in UI_MODULE_NAMES) + r")\b")
    occurrences = [(match.start(), match.end(), match.group()) for match in pattern.finditer(text)]
    counts = {}
    covered = 0
    left = 0
    best = None
    for _start, end, word in occurrences:
        counts[word] = counts.get(word, 0) + 1
        if counts[word] == 1:
            covered += 1
        while covered == len(UI_MODULE_NAMES):
            span = end - occurrences[left][0]
            best = span if best is None else min(best, span)
            left_word = occurrences[left][2]
            counts[left_word] -= 1
            if counts[left_word] == 0:
                covered -= 1
            left += 1
    return best


def _drawio_root():
    return ET.parse(ROOT / "docs" / "diagrams" / "PoE2Pawn.drawio").getroot()


def _drawio_values():
    root = _drawio_root()
    return " ".join(cell.get("value", "") for cell in root.iter("mxCell"))


def test_readme_lists_every_registered_route_path():
    readme = _read("README.md")
    missing = sorted({path for _method, path in ROUTE_PAIRS if path not in readme})
    assert missing == []


def test_readme_has_no_unregistered_api_or_js_route_tokens():
    readme = _read("README.md")
    assert _unknown_route_tokens(readme) == []


def test_readme_reports_actual_route_counts():
    readme = _read("README.md")
    api_routes = [pair for pair in ROUTE_PAIRS if pair[1].startswith("/api/")]
    static_routes = [pair for pair in ROUTE_PAIRS if not pair[1].startswith("/api/")]
    assert len(api_routes) == 36
    assert len(static_routes) == 5
    assert f"{len(api_routes)} API" in readme
    assert f"{len(static_routes)} статич" in readme


def test_readme_has_no_obsolete_claims():
    lower = _read("README.md").lower()
    assert "18 проверок" not in lower
    assert "35 api" not in lower
    assert "alt+d" not in lower
    assert "живость и путь к билду" not in lower


def test_readme_has_no_deleted_root_module_paths():
    readme = _read("README.md")
    assert [path for path in DELETED_ROOT_MODULES if path in readme] == []


def test_readme_documents_config_and_rates_facts():
    readme = _read("README.md")
    missing = [fact for fact in README_REQUIRED_FACTS if fact not in readme]
    assert missing == []


def test_readme_documents_test_and_lint_commands():
    readme = _read("README.md")
    missing = [command for command in README_TEST_COMMANDS if command not in readme]
    assert missing == []


def test_readme_documents_package_layout():
    readme = _read("README.md")
    missing = [path for path in README_PACKAGE_PATHS if path not in readme]
    assert missing == []


def test_readme_lists_all_ui_modules_together():
    readme = _read("README.md")
    span = _ui_modules_span(readme)
    assert span is not None, "в README не перечислены все 16 модулей ui-web/js"
    assert span <= 1200, f"имена модулей разбросаны по README: ближайший список длиной {span} символов"


def test_readme_does_not_present_old_speed_numbers_as_current():
    lower = _read("README.md").lower()
    old_numbers = ("8,3 с", "8.3 с", "~15 с")
    if not any(number in lower for number in old_numbers):
        return
    markers = (
        "не перепровер",
        "до переписывания",
        "до этапа",
        "устар",
        "старый замер",
        "старые числа",
        "историческ",
    )
    assert any(marker in lower for marker in markers), "старые числа скорости не помечены как прежний замер"


def test_kak_chitat_docs_have_required_facts():
    docs = _read("docs/КАК_ЧИТАТЬ_КОД.md")
    missing = [fact for fact in DOCS_REQUIRED_FACTS if fact not in docs]
    assert missing == []


def test_kak_chitat_docs_state_node_is_only_for_tests():
    docs = _read("docs/КАК_ЧИТАТЬ_КОД.md")
    normalized = re.sub(r"\s+", " ", docs)
    assert NODE_PHRASE in normalized


def test_kak_chitat_docs_have_no_deleted_root_module_paths():
    docs = _read("docs/КАК_ЧИТАТЬ_КОД.md")
    assert [path for path in DELETED_ROOT_MODULES if path in docs] == []


def test_kak_chitat_docs_describe_config_layers_and_migration():
    docs = _read("docs/КАК_ЧИТАТЬ_КОД.md")
    assert re.search(r"миграц", docs, re.IGNORECASE)
    assert re.search(r"сло[йяиё]", docs, re.IGNORECASE)


def test_drawio_is_valid_xml_mxfile_with_enough_cells():
    root = _drawio_root()
    assert root.tag == "mxfile"
    assert len(root.findall(".//mxCell")) >= 116


def test_drawio_contains_current_architecture_labels():
    values = _drawio_values()
    missing = [label for label in DRAWIO_REQUIRED_LABELS if label not in values]
    assert missing == []


def test_drawio_has_no_deleted_root_module_paths():
    values = _drawio_values()
    assert [path for path in DELETED_ROOT_MODULES if path in values] == []


def test_drawio_has_no_old_main_helpers():
    values = _drawio_values()
    assert [helper for helper in DRAWIO_OLD_HELPERS if helper in values] == []
