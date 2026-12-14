"""Сценарии билдов: показ, импорт, история, переключение и перезагрузка."""
import hashlib
import os

from ..calc import build as calc_build
from ..calc import importcodes as calc_importcodes
from ..store import config as store_config
from ..store import history as store_history
from ..store import paths as store_paths


def set_current_build(path, *, config=store_config) -> None:
    """Сохраняет путь текущего билда через store.config."""
    config.save({"buildPath": path})


def build_title(xml_path, *, buildmod=calc_build):
    """Загружает билд и собирает подпись «класс · восхождение · уровень»."""
    b = buildmod.load_build(xml_path)
    return b, f"{b['class']} · {b['ascendancy']} · {b['level']} ур."


def save_reference(xml_text, *, paths=store_paths) -> str:
    """Сохраняет эталонную копию XML в data/builds и возвращает путь к ней."""
    digest = hashlib.sha1(xml_text.encode("utf-8")).hexdigest()[:12]
    builds_dir = paths.builds_dir()
    os.makedirs(builds_dir, exist_ok=True)
    out_path = os.path.join(builds_dir, f"ref-{digest}.xml")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(xml_text)
    return out_path


class BuildsService:
    """Сценарии билда: что показать, что импортировать и что сделать текущим."""

    def __init__(
        self,
        *,
        session,
        config=store_config,
        history=store_history,
        buildmod=calc_build,
        importcodes=calc_importcodes,
        paths=store_paths,
    ):
        self._session = session
        self._config = config
        self._history = history
        self._buildmod = buildmod
        self._importcodes = importcodes
        self._paths = paths

    def build(self) -> dict:
        b, _xml, _calc = self._session.load_effective()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        slots = [
            {"slot": k, "name": v["name"], "base": v["base"], "rarity": v["rarity"]}
            for k, v in b["slots"].items()
        ]
        return {
            "ok": True,
            "class": b["class"],
            "ascendancy": b["ascendancy"],
            "level": b["level"],
            "mainSkill": b["mainSkill"],
            "mainGemLevel": b["mainGemLevel"],
            "supports": b["supportCount"],
            "hasTrigger": b["hasTrigger"],
            "triggerSources": b["triggerSources"],
            "stats": b["stats"],
            "slots": slots,
        }

    def import_build(self, code=None, path=None) -> dict:
        """Принимает PoB-код или путь к XML, сохраняет копию и делает её текущей."""
        xml_text = None
        if path and os.path.exists(path):
            with open(path, encoding="utf-8-sig") as f:
                xml_text = f.read()
        elif code:
            xml_text = self._importcodes.decode_pob_code(code)

        if not xml_text or "<PathOfBuilding" not in xml_text:
            return {"ok": False, "error": "не разобрал код или путь"}

        digest = hashlib.sha1(xml_text.encode("utf-8")).hexdigest()[:12]
        out_path = os.path.join(self._paths.builds_dir(), f"build-{digest}.xml")
        if not os.path.exists(out_path) or os.path.getsize(out_path) != len(xml_text.encode("utf-8")):
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(xml_text)

        try:
            b, title = build_title(out_path, buildmod=self._buildmod)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"PoB не разобрал XML: {e}"}

        set_current_build(out_path, config=self._config)
        entry = self._history.add_entry(title, out_path, "import")
        self._session.invalidate()
        return {"ok": True, "path": out_path, "title": title, "entry": entry,
                "build": {"class": b["class"], "ascendancy": b["ascendancy"], "level": b["level"]}}

    def history(self) -> dict:
        return {"ok": True, "items": self._history.read_history()}

    def switch(self, path) -> dict:
        if not path or not os.path.exists(path):
            return {"ok": False, "error": "файл не найден"}
        try:
            _, title = build_title(path, buildmod=self._buildmod)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"PoB не разобрал XML: {e}"}
        set_current_build(path, config=self._config)
        self._history.add_entry(title, path, "switch")
        self._session.invalidate()
        return {"ok": True, "title": title, "path": path}

    def reload(self) -> dict:
        """Перечитывает текущий билд с диска и сбрасывает кэши."""
        self._session.invalidate()
        self._session.reset_parser_cache()
        b = self._session.load_build()
        if not b:
            return {"ok": False, "error": "билд не загружен"}
        return {"ok": True, "title": f"{b['class']} · {b['ascendancy']} · {b['level']} ур."}
