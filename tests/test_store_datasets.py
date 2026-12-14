"""Тесты store/datasets.py: запись bases.json и gems.json только в WRITABLE."""
import json

import pytest

from corepy.store import datasets, paths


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


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_write_bases_creates_user_file_and_returns_count(roots):
    bundle, writable = roots
    bases = {"Witch": {"name": "Witch", "slots": ["Ring 1"]}}

    assert datasets.write_bases(bases) == 1

    target = writable / "data" / "bases.json"
    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["count"] == 1
    assert saved["bases"] == bases
    assert "generatedAt" in saved
    assert len(saved["generatedAt"]) == 19
    assert not (bundle / "data" / "bases.json").exists()


def test_write_bases_preserves_unknown_top_level_keys(roots):
    _bundle, writable = roots
    target = writable / "data" / "bases.json"
    _write_json(target, {"keep": {"a": 1}, "count": 99, "bases": {"old": {}}})

    assert datasets.write_bases({"new": {"x": 1}}) == 1

    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["keep"] == {"a": 1}
    assert saved["bases"] == {"new": {"x": 1}}
    assert saved["count"] == 1


def test_write_bases_falls_back_to_bundled_and_ignores_broken(roots):
    bundle, writable = roots
    _write_json(bundle / "data" / "bases.json", {"fromBundle": True})
    assert datasets.write_bases({"A": {}}) == 1
    saved = json.loads((writable / "data" / "bases.json").read_text(encoding="utf-8"))
    assert saved["fromBundle"] is True

    target = writable / "data" / "bases.json"
    target.write_text("{битый json", encoding="utf-8")
    assert datasets.write_bases({"B": {}}) == 1
    saved = json.loads(target.read_text(encoding="utf-8"))
    assert "fromBundle" not in saved
    assert saved["bases"] == {"B": {}}

    target.write_text(json.dumps(["не", "словарь"]), encoding="utf-8")
    assert datasets.write_bases({"C": {}}) == 1
    assert json.loads(target.read_text(encoding="utf-8"))["bases"] == {"C": {}}


def test_write_gems_writes_pretty_json_and_returns_count(roots):
    _bundle, writable = roots
    rows = {"Spell Cascade": {"name": "Spell Cascade", "supports": ["Concentrated Area"]}}

    assert datasets.write_gems(rows) == 1

    target = writable / "data" / "gems.json"
    text = target.read_text(encoding="utf-8")
    assert json.loads(text) == rows
    assert "\n " in text  # indent=1, а не компактная запись


def test_class_methods_write_and_return_counts(roots):
    _bundle, writable = roots
    store = datasets.Datasets()

    assert store.write_bases({"A": {}}) == 1
    assert store.write_gems({"G": {}}) == 1
    assert (writable / "data" / "bases.json").exists()
    assert (writable / "data" / "gems.json").exists()


def test_read_envelope_handles_missing_and_non_dict(tmp_path):
    assert datasets._read_envelope("") == {}
    assert datasets._read_envelope(str(tmp_path / "нет.json")) == {}
    broken = tmp_path / "broken.json"
    broken.write_text("{битый", encoding="utf-8")
    assert datasets._read_envelope(str(broken)) == {}
    not_dict = tmp_path / "list.json"
    not_dict.write_text("[1, 2]", encoding="utf-8")
    assert datasets._read_envelope(str(not_dict)) == {}


def test_write_atomic_keeps_old_file_and_removes_temp_on_replace_error(monkeypatch, tmp_path):
    target = tmp_path / "data.json"
    target.write_text('{"old": true}', encoding="utf-8")

    def fail_replace(_src, _dst):
        raise OSError("сбой замены")

    monkeypatch.setattr(datasets.os, "replace", fail_replace)

    with pytest.raises(OSError, match="сбой замены"):
        datasets._write_atomic(str(target), {"new": True})

    assert target.read_text(encoding="utf-8") == '{"old": true}'
    assert [p.name for p in tmp_path.iterdir()] == ["data.json"]


def test_write_atomic_keeps_old_file_and_removes_temp_on_dump_error(monkeypatch, tmp_path):
    target = tmp_path / "data.json"
    target.write_text('{"old": true}', encoding="utf-8")

    def fail_dump(*_args, **_kwargs):
        raise OSError("сбой записи")

    monkeypatch.setattr(datasets.json, "dump", fail_dump)

    with pytest.raises(OSError, match="сбой записи"):
        datasets._write_atomic(str(target), {"new": True})

    assert target.read_text(encoding="utf-8") == '{"old": true}'
    assert [p.name for p in tmp_path.iterdir()] == ["data.json"]
