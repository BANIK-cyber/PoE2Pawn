"""Сквозной сценарий этапа 3: миграция ``pobDir`` и курс Divine на одном приложении.

Пользовательский config со старым ``pobDir`` читается настройками как
``pobPath``, курс отдаётся без сети, а сохранение настроек без ``pobPath``
переносит ключ в пользовательский файл и не трогает упакованный config.
"""
import json

import pytest
from fastapi.testclient import TestClient

from corepy.main import app
from corepy.market import rates as market_rates
from corepy.store import config as configmod
from corepy.store import paths

BUNDLED_CONFIG = {"buildPath": "bundle.xml"}
OLD_POB_DIR = r"C:\PoB\old-pob"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def stage3_dirs(tmp_path, monkeypatch):
    bundle = tmp_path / "bundle"
    writable = tmp_path / "writable"
    bundle.mkdir()
    writable.mkdir()
    bundle_text = json.dumps(BUNDLED_CONFIG, ensure_ascii=False, indent=2)
    (bundle / "config.json").write_text(bundle_text, encoding="utf-8")
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))
    monkeypatch.setattr(paths, "WRITABLE", str(writable))
    return bundle, writable, bundle_text


def _write_user_config(writable, cfg):
    (writable / "config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _forbid_rate_network(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("GET /api/rates не должен ходить в сеть")

    monkeypatch.setattr(market_rates, "fetch_rate", forbidden)
    monkeypatch.setattr(market_rates, "get_rate", forbidden)
    monkeypatch.setattr(market_rates.requests, "get", forbidden)
    monkeypatch.setattr(market_rates.requests, "post", forbidden)


@pytest.mark.parametrize(
    ("user_config", "expected_status"),
    [
        pytest.param(
            {"pobDir": OLD_POB_DIR, "divineRate": 12.5},
            {"ok": True, "rate": 12.5, "source": "manual", "updatedAt": None},
            id="manual-rate",
        ),
        pytest.param(
            {"pobDir": OLD_POB_DIR},
            {"ok": True, "rate": 0.0, "source": "unavailable", "updatedAt": None},
            id="missing-rate",
        ),
        pytest.param(
            {"pobDir": OLD_POB_DIR, "divineRate": "не число"},
            {"ok": True, "rate": 0.0, "source": "unavailable", "updatedAt": None},
            id="invalid-rate",
        ),
    ],
)
def test_stage3_pob_dir_migration_and_rates_on_one_app(
    client, monkeypatch, stage3_dirs, user_config, expected_status
):
    """Старый pobDir → pobPath, ручной курс без сети, сохранение league не стирает путь."""
    bundle, writable, bundle_text = stage3_dirs
    _write_user_config(writable, user_config)
    _forbid_rate_network(monkeypatch)

    settings = client.get("/api/settings")

    assert settings.status_code == 200
    assert settings.json()["pobPath"] == OLD_POB_DIR

    rates = client.get("/api/rates")

    assert rates.status_code == 200
    assert rates.json() == expected_status

    saved = client.post("/api/settings", json={"league": "Новая лига"})

    assert saved.status_code == 200
    assert saved.json() == {
        "ok": True,
        "pobPath": OLD_POB_DIR,
        "league": "Новая лига",
        "restart": False,
        "effectivePob": None,
    }
    expected_user = {
        "pobPath": OLD_POB_DIR,
        "league": "Новая лига",
        **{key: value for key, value in user_config.items() if key != "pobDir"},
    }
    saved_user = json.loads((writable / "config.json").read_text(encoding="utf-8"))
    assert saved_user == expected_user
    assert "pobDir" not in saved_user
    assert (bundle / "config.json").read_text(encoding="utf-8") == bundle_text
    assert client.get("/api/settings").json()["pobPath"] == OLD_POB_DIR
    assert client.get("/api/rates").json() == expected_status
    assert not (writable / "data" / "divine-rate.json").exists()


@pytest.mark.parametrize(
    "pob_path",
    [None, ""],
    ids=["null", "empty"],
)
def test_stage3_explicit_clear_removes_user_pob_dir_on_one_app(
    client, monkeypatch, stage3_dirs, pob_path
):
    """Явный null или пустой pobPath очищает и перенесённый ранее pobDir."""
    bundle, writable, bundle_text = stage3_dirs
    _write_user_config(writable, {"pobDir": OLD_POB_DIR, "divineRate": 12.5})
    _forbid_rate_network(monkeypatch)

    response = client.post("/api/settings", json={"pobPath": pob_path})

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "pobPath": None,
        "league": configmod.DEFAULTS["league"],
        "restart": False,
        "effectivePob": None,
    }
    saved = json.loads((writable / "config.json").read_text(encoding="utf-8"))
    assert saved == {"divineRate": 12.5}
    assert "pobDir" not in saved
    assert (bundle / "config.json").read_text(encoding="utf-8") == bundle_text
    assert client.get("/api/settings").json()["pobPath"] is None
