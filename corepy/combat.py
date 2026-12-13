"""Порт Combat.ps1: «почему умираю» и «почему нет урона»."""
import re

from .psfmt import ps_int, ps_num


def _row(t, v, d, sev="mid"):
    return {"t": t, "v": v, "d": d, "sev": sev}


def _delta(before, after, fmt0="{0}"):
    b = float(before)
    if after is None or float(after) <= 0:
        return fmt0.format(ps_num(b))
    a = float(after)
    pct = ((a - b) / b * 100) if b > 0 else 0
    sign = "+" if pct >= 0 else "-"
    return "{0} → {1} ({2}{3}%)".format(fmt0.format(ps_num(b)), fmt0.format(ps_num(a)), sign, ps_int(abs(pct)))


def _fmt_k(v):
    v = float(v)
    if v >= 1000:
        return ps_num(v / 1000) + "k"
    return ps_num(v)


def build_analysis(build, pob, after=None, cfg=None):
    survival = []
    damage = []

    if pob:
        hits = [
            ("физика", float(pob.get("hitPhys", 0)), float(after["hitPhys"]) if after else None),
            ("огонь", float(pob.get("hitFire", 0)), float(after["hitFire"]) if after else None),
            ("холод", float(pob.get("hitCold", 0)), float(after["hitCold"]) if after else None),
            ("молния", float(pob.get("hitLight", 0)), float(after["hitLight"]) if after else None),
            ("хаос", float(pob.get("hitChaos", 0)), float(after["hitChaos"]) if after else None),
        ]
        worst = min(hits, key=lambda h: h[1])
        if worst[1] > 0:
            if worst[2] and worst[2] > 0:
                val = _delta(worst[1], worst[2])
            else:
                val = ps_num(worst[1])
            sev = "high" if worst[1] < 2000 else ("mid" if worst[1] < 3500 else "ok")
            survival.append(_row("Самый слабый удар", f"{val} · {worst[0]}",
                                 "Удар такого типа убивает быстрее всего. Это реальная планка, а не EHP.", sev))

        parts = []
        mult_before = 0.0
        mult_after = 0.0
        for name, b, a in (
            ("огонь", float(pob.get("fire", 0)), float(after["fire"]) if after else None),
            ("холод", float(pob.get("cold", 0)), float(after["cold"]) if after else None),
            ("молния", float(pob.get("light", 0)), float(after["light"]) if after else None),
        ):
            if b < 75:
                mult_before = max(mult_before, (100 - b) / 25.0)
                if a and a > 0:
                    mult_after = max(mult_after, (100 - a) / 25.0)
                    parts.append(f"{name} {ps_int(b)}→{ps_int(a)}%")
                else:
                    parts.append(f"{name} {ps_int(b)}%")

        if parts:
            if mult_after > 0:
                detail = (f"Сейчас урон ×{ps_num(mult_before, 1)}, после предмета ×{ps_num(mult_after, 1)}. "
                          "Закрывается кольцами, амулетом, поясом.")
            else:
                detail = ("Во столько раз больше урона ты получаешь. "
                          "Закрывается кольцами, амулетом, поясом.")
            survival.append(_row("Резисты ниже капа", " · ".join(parts), detail, "high"))
        else:
            survival.append(_row("Резисты", "кап взят", "Все стихии на 75% — урон режется как надо.", "ok"))

        block = float(pob.get("block", 0))
        supp = float(pob.get("suppress", 0))
        if block == 0 and supp == 0:
            survival.append(_row("Нет блока и подавления", "0% / 0%",
                                 "Каждый удар проходит целиком. Уклонение и щит тут не заменяют блок.", "mid"))
        else:
            if after:
                bv = _delta(block, float(after["block"]), "{0}%")
            else:
                bv = f"{ps_num(block)}%"
            survival.append(_row("Блок и подавление", f"{bv} / {ps_num(supp)}%",
                                 "Часть ударов гасится до расчёта урона.", "ok"))

        regen = float(pob.get("lifeRegen", 0)) + float(pob.get("esRegen", 0))
        regen_a = (float(after["lifeRegen"]) + float(after["esRegen"])) if after else None
        leech = float(pob.get("leech", 0))
        if regen < 1 and leech < 1:
            survival.append(_row("Нет восстановления", "реген 0 / лич 0",
                                 "После удара жизнь и щит не возвращаются. Любая затяжная драка — смерть.", "high"))
        else:
            if after:
                rv = _delta(regen, regen_a, "{0}/с")
            else:
                rv = f"{ps_num(regen, 1)}/с"
            if leech > 0:
                rv += f" · лич {ps_num(leech)}"
            survival.append(_row("Восстановление", rv,
                                 "Реген и/или лич работают — можно отходить и восстанавливаться.", "ok"))

        mana_per_sec = float(pob.get("manaPerSec", 0))
        mana_regen = float(pob.get("manaRegen", 0))
        if mana_per_sec > 0 and mana_regen > 0 and mana_per_sec > mana_regen:
            survival.append(_row("Мана не успевает",
                                 f"расход {ps_num(mana_per_sec)}/с · реген {ps_num(mana_regen)}/с",
                                 "Скилл съедает ману быстрее, чем она возвращается — бой обрывается.", "high"))
        elif mana_per_sec > 0:
            survival.append(_row("Мана в норме",
                                 f"расход {ps_num(mana_per_sec)}/с · реген {ps_num(mana_regen)}/с",
                                 "Ресурса хватает на постоянный каст.", "ok"))

        pool = float(pob.get("life", 0)) + float(pob.get("es", 0))
        pool_a = (float(after["life"]) + float(after["es"])) if after else None
        sev = "high" if pool < 2500 else ("mid" if pool < 4000 else "ok")
        survival.append(_row("Пул жизни и ES", _delta(pool, pool_a),
                             "Столько урона ты впитываешь до смерти. Растёт от жизни, ES и процентов на дереве.", sev))

    gem = 0
    if pob and float(pob.get("gemLevel", 0)) > 0:
        gem = ps_int(pob["gemLevel"])
    elif build.get("mainGemLevel"):
        gem = int(build["mainGemLevel"])
    sup = int(build.get("supportCount") or 0)
    skill = build.get("mainSkill") or "не выбран"

    if gem > 0:
        sev = "ok"
        note = "Уровень с учётом бонусов с экипировки. База — до 20."
        if gem < 15:
            sev = "high"
            note = "Это мало: уровень гема — главный множитель урона."
        elif gem < 20:
            sev = "mid"
            note = "Ниже базового максимума (20) — есть куда расти."
        if build.get("hasTrigger"):
            note = "Триггерный скилл: PoB считает один каст, а не поток срабатываний."
        damage.append(_row("Основной скилл", f"{skill} · {gem} ур.", note, sev))
    else:
        damage.append(_row("Основной скилл", skill,
                           "В билде не выбрана группа скиллов — PoB считает не то.", "high"))

    if sup < 3:
        damage.append(_row("Поддержки", str(sup),
                           "Мало поддержек в группе: каждая добавляет множитель. Обычно их 4–5.", "high"))
    elif sup < 4:
        damage.append(_row("Поддержки", str(sup),
                           "Это минимум. Четвёртая и пятая поддержки обычно дают больше, чем любой мод на шмоте.", "mid"))
    else:
        damage.append(_row("Поддержки", str(sup), "Группа укомплектована.", "ok"))

    dot_share = 0.0
    if pob:
        full = float(pob.get("full", 0))
        dps = float(pob.get("dps", 0)) + float(pob.get("dot", 0))
        shown = full if full > 0 else dps
        dot_share = (float(pob.get("dot", 0)) / dps * 100) if dps > 0 else 0
        kind = ("только урон по времени" if dot_share >= 95
                else "только удар" if dot_share <= 5 else "удар + урон по времени")
        label = "Full DPS" if full > 0 else "DPS"
        if build.get("hasTrigger"):
            label = "за каст"
        if build.get("hasTrigger"):
            note = "Столько PoB даёт за одно срабатывание основного скилла."
        elif full > 0:
            note = "Суммарный урон всех скиллов с «Include in Full DPS»."
        else:
            note = "Считает движок PoB для основного скилла."
        damage.append(_row("Урон", f"{ps_num(shown)} {label} · {kind}", note, "ok"))

        if full <= 0 and int(build.get("skillGroupCount") or 0) >= 3 and not build.get("hasTrigger"):
            damage.append(_row("Full DPS выключен", f"групп: {build['skillGroupCount']}",
                               "У тебя несколько групп скиллов, но ни одна не отмечена Include in Full DPS — суммарный урон не считается.", "mid"))

        groups = pob.get("groups")
        if groups and len(groups) >= 2:
            top = sorted(groups, key=lambda g: -float(g[1]))[:2]
            parts = []
            for g in top:
                v = float(g[1])
                parts.append(f"{g[0]} " + (ps_num(v / 1000, 1) + "k" if v >= 1000 else ps_num(v)))
            txt = " · ".join(parts)
            if len(txt) > 46:
                txt = txt[:45] + "…"
            damage.append(_row("Урон по группам", txt,
                               "PoB посчитал каждую группу скиллов отдельно. Смотри, что реально бьёт.", "ok"))

            base_sum = 0.0
            trig_hit = 0.0
            trig_cd = 0.0
            best_match = None
            for g in groups:
                label = str(g[0])
                gdps = float(g[1])
                ghit = float(g[2])
                gcd = float(g[4]) if len(g) >= 5 else 0.0
                if skill and skill in label:
                    if best_match is None or gdps > float(best_match[1]):
                        best_match = g
                else:
                    base_sum += gdps
            if best_match:
                trig_hit = float(best_match[2])
                if len(best_match) >= 5:
                    trig_cd = float(best_match[4])

            if build.get("hasTrigger") and trig_hit > 0:
                t_min, t_max = 1.0, 3.0
                if cfg:
                    if cfg.get("triggerMin") is not None:
                        t_min = float(cfg["triggerMin"])
                    if cfg.get("triggerMax") is not None:
                        t_max = float(cfg["triggerMax"])
                if trig_cd > 0:
                    cd_cap = 1.0 / trig_cd
                    if t_max > cd_cap:
                        t_max = cd_cap
                    if t_min > t_max:
                        t_min = t_max
                if t_max < t_min:
                    t_max = t_min
                lo = base_sum + trig_hit * t_min
                hi = base_sum + trig_hit * t_max
                src = ", ".join(build.get("triggerSources") or []) or "триггер"
                damage.append(_row(
                    "Урон (оценка)", f"≈ {_fmt_k(lo)}–{_fmt_k(hi)}",
                    f"Сумма групп {_fmt_k(base_sum)} + {_fmt_k(trig_hit)} за срабатывание, "
                    f"{ps_num(t_min, 1)}–{ps_num(t_max, 1)} раза в секунду (от: {src}). Оценка, не расчёт PoB.",
                    "ok"))
            else:
                damage.append(_row("Урон (сумма групп)", f"≈ {_fmt_k(base_sum)}",
                                   "Все группы скиллов вместе, как если бы работали одновременно.", "ok"))

        cfg_true = sum(1 for v in (build.get("config") or {}).values() if str(v).lower() == "true")
        if cfg_true == 0:
            damage.append(_row("Конфиг PoB", "0 условий",
                               "PoB считает только включённое. Заряды и состояния врага не отмечены — DPS может быть занижен.", "mid"))
        else:
            damage.append(_row("Конфиг PoB", f"{cfg_true} вкл.",
                               "Столько условий включено в расчёте. Если в игре есть ещё — отметь в PoB.", "ok"))

        crit = float((build.get("stats") or {}).get("CritChance", 0))
        if dot_share >= 80 and crit > 20:
            damage.append(_row("Крит при DoT", f"{ps_num(crit)}%",
                               "Урон по времени не критует: эти вложения в крит не работают.", "mid"))

        total_nodes = float(pob.get("totalNodes", 0) or 0)
        crit_nodes = float(pob.get("critNodes", 0) or 0)
        dot_nodes = float(pob.get("dotNodes", 0) or 0)
        if total_nodes > 0 and crit_nodes > 0:
            share = crit_nodes / total_nodes * 100
            sev = "ok"
            note = "Узлы крита на дереве. Для билда на удары это нормальные вложения."
            if dot_share >= 80 and share >= 12:
                sev = "high"
                note = (f"Это {ps_int(crit_nodes)} узлов из {ps_int(total_nodes)}. "
                        "При DoT они не работают — очки можно переложить в DoT-множитель.")
            elif dot_share >= 80:
                sev = "mid"
                note = "Немного, но для DoT-билда эти узлы всё равно бесполезны."
            val = f"{ps_int(crit_nodes)} крит"
            if dot_nodes > 0:
                val += f" · {ps_int(dot_nodes)} DoT"
            val += f" из {ps_int(total_nodes)}"
            damage.append(_row("Дерево: крит и DoT", val, note, sev))
        elif total_nodes > 0 and dot_nodes > 0:
            dot_note = "Работают на твой урон по времени." if dot_share >= 80 else "Для билда на удары почти не работают."
            dot_sev = "ok" if dot_share >= 80 else "mid"
            damage.append(_row("Узлы DoT и хаоса", f"{ps_int(dot_nodes)} из {ps_int(total_nodes)}", dot_note, dot_sev))

    if build.get("slots") and "Body Armour" not in build["slots"]:
        survival.append(_row("Пустой слот тела", "—",
                             "Самый дешёвый прирост живучести: доспех с жизнью или ES.", "mid"))

    return {"survival": survival, "damage": damage}
