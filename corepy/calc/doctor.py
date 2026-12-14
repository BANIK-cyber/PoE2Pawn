"""Build Doctor — сводка здоровья билда.

Не пересчитывает математику: собирает уже готовые результаты advice.py,
dev.py, calc_tree() и советника по ценам в один компактный отчёт.
"""

# --- формула оценки ---------------------------------------------------------
# Старт 100 и прозрачные штрафы. Никаких скрытых коэффициентов.
PENALTY = {
    "high": 10.0,
    "mid": 4.0,
    "low": 1.0,
}
RES_GAP_PER_POINT = 0.4      # за каждый процент недобора капа стихий
RES_PENALTY_CAP = 30.0
EHP_TIERS = ((2000, 15.0), (3000, 10.0), (4000, 5.0))


def _res_gap(advice, key):
    try:
        val = float(advice.get(key) or 0)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, 75.0 - val)


def score_build(advice, calc=None):
    """Оценка 0..100: здоровье билда и причины штрафов."""
    penalties = []
    score = 100.0

    for p in (advice.get("problems") or []):
        sev = (p.get("sev") or "mid").lower()
        pts = PENALTY.get(sev, PENALTY["mid"])
        score -= pts
        penalties.append({"reason": p.get("title") or sev,
                          "points": round(-pts, 1), "kind": sev})

    total_gap = sum(_res_gap(advice, k) for k in ("fire", "cold", "light"))
    if total_gap > 0:
        pts = min(RES_PENALTY_CAP, total_gap * RES_GAP_PER_POINT)
        score -= pts
        penalties.append({"reason": "недокап стихийных резистов",
                          "points": round(-pts, 1), "kind": "resists"})

    ehp = None
    if calc and calc.get("ehp") is not None:
        try:
            ehp = float(calc.get("ehp"))
        except (TypeError, ValueError):
            ehp = None
    if ehp is None:
        try:
            ehp = float(advice.get("ehp") or 0)
        except (TypeError, ValueError):
            ehp = 0.0
    if ehp > 0:
        for limit, pts in EHP_TIERS:
            if ehp < limit:
                score -= pts
                penalties.append({"reason": f"низкий EHP ({int(ehp)})",
                                  "points": round(-pts, 1), "kind": "ehp"})
                break

    score = max(0.0, min(100.0, score))
    return {
        "score": round(score),
        "penalties": sorted(penalties, key=lambda p: p["points"]),
        "color": "green" if score >= 80 else ("amber" if score >= 55 else "red"),
    }


# --- действия ---------------------------------------------------------------

def _fmt_action(kind, title, detail, gain, source, trade_url=None, extra=None):
    return {
        "kind": kind,
        "title": title,
        "detail": detail,
        "gain": gain,
        "source": source,
        "trade_url": trade_url,
        "extra": extra or {},
    }


def item_action(advisor_data):
    """Лучший предмет из советника по ценам (если цены доступны)."""
    if not advisor_data:
        return None
    advice = advisor_data.get("advice") or []
    if not advice:
        first = advisor_data.get("best_item")
        advice = [first] if first else []
    if not advice:
        return None
    best = advice[0]
    gain = best.get("dps_gain") or 0
    price = best.get("price") or "цена неизвестна"
    detail = f"{best.get('slot')}: {best.get('mod')} · {price}"
    if best.get("dps_per_divine") is not None:
        detail += f" · {best['dps_per_divine']} %/Divine"
    return _fmt_action(
        "item", "Замена предмета", detail, f"+{round(gain, 2)}% урона",
        "advisor", best.get("trade_url") or best.get("url"), best)


def support_action(dev_rows):
    """Лучшая замена камня поддержки из dev.py."""
    if not dev_rows:
        return None
    best = None
    for row in dev_rows:
        if row.get("kind") != "support":
            continue
        if row.get("dps") is None or row["dps"] <= 0.5:
            continue
        if best is None or row["dps"] > best["dps"]:
            best = row
    if not best:
        return None
    return _fmt_action(
        "support", "Замена камня поддержки", best.get("label") or "",
        f"+{round(best['dps'], 2)}% урона", "dev", None, best)


def tree_action(tree_nodes):
    """Лучшая нода дерева пассивок из calc_tree()."""
    if not tree_nodes:
        return None
    best = None
    for node in tree_nodes:
        if (node.get("dps") or 0) <= 0.05 and (node.get("ehp") or 0) <= 0.05:
            continue
        if best is None or node.get("dps", 0) > best.get("dps", 0):
            best = node
    if not best:
        return None
    gain_parts = []
    if (best.get("dps") or 0) > 0:
        gain_parts.append(f"+{round(best['dps'], 2)}% урона")
    if (best.get("ehp") or 0) > 0.3:
        gain_parts.append(f"+{round(best['ehp'], 2)}% живучести")
    return _fmt_action(
        "tree", "Узел на дереве", best.get("name") or "",
        " · ".join(gain_parts) or "небольшой прирост", "tree", None, best)


def collect_actions(dev_rows=None, tree_nodes=None, advisor_data=None):
    actions = []
    for fn, args in (
        (item_action, (advisor_data,)),
        (support_action, (dev_rows,)),
        (tree_action, (tree_nodes,)),
    ):
        try:
            action = fn(*args)
        except Exception:  # noqa: BLE001
            action = None
        if action:
            actions.append(action)
    # главное действие — то, что даёт больше всего урона
    actions.sort(key=lambda a: -_action_dps(a))
    return actions


def _action_dps(action):
    extra = action.get("extra") or {}
    for key in ("dps_gain", "dps"):
        try:
            value = float(extra.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if value:
            return value
    return 0.0


def summarize(score_info, actions, problems):  # noqa: ARG001  (сигнатура прежняя)
    """Короткий вердикт: с чего начать и почему."""
    lines = []
    if problems:
        top = problems[0]
        lines.append(f"Главное: {top.get('title')}.")
    if actions:
        first = actions[0]
        lines.append(f"Начни с: {first['title'].lower()} — {first['detail']} ({first['gain']}).")
    elif problems:
        lines.append("Список улучшений пуст: данные развития, дерева или цен ещё не посчитаны — нажми «Пересчитать».")
    else:
        lines.append("Крупных улучшений не нашлось — билд ровный.")
    if not lines:
        lines.append("Билд в порядке.")
    return " ".join(lines)


def build_report(advice, dev_rows=None, tree_nodes=None, advisor_data=None, calc=None):
    """Полный отчёт. Любой блок может отсутствовать — отчёт не падает."""
    advice = advice or {}
    score_info = score_build(advice, calc)
    problems = list(advice.get("problems") or [])
    actions = collect_actions(dev_rows, tree_nodes, advisor_data)
    notes = []
    if not dev_rows:
        notes.append("измерения развития недоступны")
    if not tree_nodes:
        notes.append("дерево ещё не посчитано — открой вкладку «Развитие»")
    if not advisor_data:
        notes.append("цены трейда недоступны")
    return {
        "score": score_info["score"],
        "color": score_info["color"],
        "penalties": score_info["penalties"],
        "problems": problems[:4],
        "actions": actions[:3],
        "summary": summarize(score_info, actions, problems),
        "notes": notes,
        "stats": {
            "life": advice.get("life"),
            "es": advice.get("es"),
            "ehp": advice.get("ehp"),
            "fire": advice.get("fire"),
            "cold": advice.get("cold"),
            "light": advice.get("light"),
            "chaos": advice.get("chaos"),
        },
    }
