"""Unit-тесты чистого разбора баз PoB (corepy.calc.baserebuild.parse_bases).

Настоящий Path of Building не нужен: временные файлы Data/Bases/*.lua
создаются в tmp_path, движок PoB и сеть не используются.
"""
from pathlib import Path

import pytest

from corepy.calc import baserebuild
from corepy.store import paths

FULL_RING = """itemBases["Metadata/Items/Rings/Ring1"] = {
    name = "Iron Ring",
    armour = { Armour = 10, Evasion = 20, EnergyShield = 30 },
    req = { level = 12 },
}
"""
FULL_RING_RESULT = {
    "Iron Ring": {
        "slot": "Ring",
        "armour": 10,
        "evasion": 20,
        "es": 30,
        "reqLevel": 12,
    }
}


def _write_lua(pob_dir, filename, text, encoding="utf-8"):
    """Кладёт .lua-файл в pob_dir/Data/Bases, создавая папки по пути."""
    bases_dir = pob_dir / "Data" / "Bases"
    bases_dir.mkdir(parents=True, exist_ok=True)
    (bases_dir / filename).write_text(text, encoding=encoding)


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        pytest.param({}, {}, id="минимальный-пустая-папка"),
        pytest.param(
            {"ring.lua": FULL_RING},
            FULL_RING_RESULT,
            id="максимальный-все-поля",
        ),
        pytest.param(
            {
                "body.lua": (
                    'itemBases["Body1"] = {\n'
                    '    name = "Plate Vest",\n'
                    "    armour = { Armour = 50 },\n"
                    "}\n"
                )
            },
            {
                "Plate Vest": {
                    "slot": "Body Armour",
                    "armour": 50,
                    "evasion": 0,
                    "es": 0,
                    "reqLevel": 0,
                }
            },
            id="слот-тела-и-без-части-полей-и-требований",
        ),
        pytest.param(
            {
                "ring.lua": (
                    'itemBases["ring-empty"] = {\n'
                    '    name = "Simple Ring",\n'
                    "    armour = {},\n"
                    "    req = {},\n"
                    "}\n"
                )
            },
            {
                "Simple Ring": {
                    "slot": "Ring",
                    "armour": 0,
                    "evasion": 0,
                    "es": 0,
                    "reqLevel": 0,
                }
            },
            id="пустые-блоки-armour-и-req",
        ),
        pytest.param(
            {
                "ring.lua": (
                    'itemBases["ring-no-armour"] = {\n'
                    '    name = "Bare Ring",\n'
                    "    req = { level = 3 },\n"
                    "}\n"
                )
            },
            {
                "Bare Ring": {
                    "slot": "Ring",
                    "armour": 0,
                    "evasion": 0,
                    "es": 0,
                    "reqLevel": 3,
                }
            },
            id="без-блока-armour",
        ),
        pytest.param(
            {"ring.lua": 'return { name = "Not a base" }\n'},
            {},
            id="без-блока-itemBases",
        ),
        pytest.param(
            {
                "ring.lua": (
                    'itemBases["no-name"] = { armour = { Armour = 5 } }\n'
                    'itemBases["empty-name"] = { name = "", armour = { Armour = 7 } }\n'
                    'itemBases["good"] = { name = "Good Ring", armour = { Armour = 9 } }\n'
                )
            },
            {
                "Good Ring": {
                    "slot": "Ring",
                    "armour": 9,
                    "evasion": 0,
                    "es": 0,
                    "reqLevel": 0,
                }
            },
            id="без-имени-и-с-пустым-именем",
        ),
        pytest.param(
            {
                "ring.lua": FULL_RING,
                "notes.txt": FULL_RING,
                "noext": FULL_RING,
                "unknown.lua": FULL_RING,
            },
            FULL_RING_RESULT,
            id="игнор-не-lua-и-неизвестного-слота",
        ),
        pytest.param(
            {
                "ring.lua": (
                    'itemBases["weak"] = {\n'
                    '    name = "Twin Ring",\n'
                    "    armour = { Armour = 10 },\n"
                    "    req = { level = 1 },\n"
                    "}\n"
                    'itemBases["strong"] = {\n'
                    '    name = "Twin Ring",\n'
                    "    armour = { Evasion = 11 },\n"
                    "    req = { level = 2 },\n"
                    "}\n"
                )
            },
            {
                "Twin Ring": {
                    "slot": "Ring",
                    "armour": 0,
                    "evasion": 11,
                    "es": 0,
                    "reqLevel": 2,
                }
            },
            id="дубль-поздняя-база-с-большей-суммой",
        ),
        pytest.param(
            {
                "ring.lua": (
                    'itemBases["strong"] = {\n'
                    '    name = "Twin Ring",\n'
                    "    armour = { Armour = 10, Evasion = 1 },\n"
                    "    req = { level = 4 },\n"
                    "}\n"
                    'itemBases["weak"] = {\n'
                    '    name = "Twin Ring",\n'
                    "    armour = { EnergyShield = 5 },\n"
                    "    req = { level = 9 },\n"
                    "}\n"
                )
            },
            {
                "Twin Ring": {
                    "slot": "Ring",
                    "armour": 10,
                    "evasion": 1,
                    "es": 0,
                    "reqLevel": 4,
                }
            },
            id="дубль-ранняя-база-с-большей-суммой",
        ),
        pytest.param(
            {
                "ring.lua": (
                    'itemBases["first"] = {\n'
                    '    name = "Twin Ring",\n'
                    "    armour = { Armour = 10, Evasion = 1 },\n"
                    "    req = { level = 4 },\n"
                    "}\n"
                    'itemBases["second"] = {\n'
                    '    name = "Twin Ring",\n'
                    "    armour = { EnergyShield = 11 },\n"
                    "    req = { level = 9 },\n"
                    "}\n"
                )
            },
            {
                "Twin Ring": {
                    "slot": "Ring",
                    "armour": 10,
                    "evasion": 1,
                    "es": 0,
                    "reqLevel": 4,
                }
            },
            id="дубль-равная-сумма-оставляет-первую",
        ),
        pytest.param(
            {
                "ring.lua": (
                    'itemBases["a"] = { name = "Ring A", armour = { Armour = 1 } }\n'
                    'itemBases["b"] = { name = "Ring B", armour = { EnergyShield = 2 } }\n'
                )
            },
            {
                "Ring A": {
                    "slot": "Ring",
                    "armour": 1,
                    "evasion": 0,
                    "es": 0,
                    "reqLevel": 0,
                },
                "Ring B": {
                    "slot": "Ring",
                    "armour": 0,
                    "evasion": 0,
                    "es": 2,
                    "reqLevel": 0,
                },
            },
            id="несколько-баз-в-одном-файле",
        ),
    ],
)
def test_parse_bases_returns_plain_dict(tmp_path, files, expected):
    pob_dir = tmp_path / "pob"
    for filename, text in files.items():
        _write_lua(pob_dir, filename, text)
    (pob_dir / "Data" / "Bases").mkdir(parents=True, exist_ok=True)

    result = baserebuild.parse_bases(str(pob_dir))

    assert result == expected


def test_parse_bases_reads_utf8_sig_file(tmp_path):
    pob_dir = tmp_path / "pob"
    _write_lua(pob_dir, "ring.lua", FULL_RING, encoding="utf-8-sig")

    result = baserebuild.parse_bases(str(pob_dir))

    assert result == FULL_RING_RESULT


def test_parse_bases_raises_when_bases_folder_missing(tmp_path):
    with pytest.raises(FileNotFoundError, match="нет папки баз PoB"):
        baserebuild.parse_bases(str(tmp_path))


def test_parse_bases_does_not_write_or_touch_user_data(tmp_path, monkeypatch):
    pob_dir = tmp_path / "pob"
    _write_lua(pob_dir, "ring.lua", FULL_RING)
    writable = tmp_path / "writable"
    bundle = tmp_path / "bundle"
    writable.mkdir()
    bundle.mkdir()
    monkeypatch.setattr(paths, "WRITABLE", str(writable))
    monkeypatch.setattr(paths, "BUNDLE", str(bundle))

    def fail_write(*_args, **_kwargs):
        raise AssertionError("parse_bases не должен писать в data/")

    monkeypatch.setattr(paths, "data_write", fail_write)
    before = sorted(item.relative_to(pob_dir).as_posix() for item in pob_dir.rglob("*"))

    result = baserebuild.parse_bases(str(pob_dir))

    after = sorted(item.relative_to(pob_dir).as_posix() for item in pob_dir.rglob("*"))
    assert result == FULL_RING_RESULT
    assert after == before
    assert list(writable.rglob("*")) == []
    assert list(bundle.rglob("*")) == []


def test_baserebuild_has_no_subprocess_hardcoded_pob_or_gen_gems():
    source = Path(baserebuild.__file__).read_text(encoding="utf-8")
    for token in ("subprocess", "POB_DIR", "gen-gems"):
        assert token not in source
