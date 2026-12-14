import { api } from "./api.js";
import { el, esc, priceBadge } from "./ui.js";
import { state } from "./state.js";
import { loadPrices } from "./prices.js";

export async function loadDev() {
  el("dev").innerHTML = `<div class="muted">Считаю варианты через PoB… это до 15 секунд</div>`;
  const r = await api("/api/dev");
  if (!r.ok) { el("dev").innerHTML = `<div class="muted">PoB недоступен</div>`; return; }
  state.devRows = r.rows;
  renderDev();
}

export function renderDev() {
  const all = state.devRows || [];
  // как в настольном окне: 2 поддержки + 4 остальных, чтобы список не забивался одним типом
  const sup = all.filter(r => r.kind === "support").slice(0, 2);
  const oth = all.filter(r => r.kind !== "support").slice(0, 4);
  const rows = [...sup, ...oth].sort((a, b) => b.dps - a.dps);
  const prices = state.devPrices || {};
  el("dev").innerHTML = rows.map((x, i) => {
    const key = `dev|${x.label}`;
    const price = prices[key] ? priceBadge(prices[key]) : "";
    const sev = x.dps >= 5 ? "ok" : x.dps > 0 ? "mid" : "high";
    const sign = x.dps >= 0 ? "+" : "";
    const tryBtn = x.kind === "mod" || x.kind === "support"
      ? `<button class="ghost small" data-wi="dev" data-kind="${x.kind}"
           data-slot="${esc(x.best_slot || "")}" data-label="${esc(x.label || "")}">Примерить</button>`
      : "";
    return `<div class="row-item ${sev}">
      <div class="head"><span class="t">${i + 1}. ${esc(x.label)}</span>
        <span class="val" style="color:${x.dps >= 5 ? "var(--green)" : x.dps > 0 ? "var(--amber)" : "var(--red)"}">${sign}${x.dps.toFixed(1)}% урона ${price} ${tryBtn}</span></div>
    </div>`;
  }).join("") || `<div class="muted">нет вариантов</div>`;
}

// ---- What-if: примерка изменений ----
const SLOT_RU_EN = { "кольцо 1": "Ring 1", "кольцо 2": "Ring 2", "амулет": "Amulet" };

function stripSlotLabel(label) {
  return String(label || "").split(" · ").pop();
}

export function changesFromButton(node) {
  const kind = node.dataset.kind;
  if (kind === "support") {
    const label = node.dataset.label || "";
    const parts = label.split(" → ");
    if (parts.length === 2) {
      return [{ kind: "support", old_gem: parts[0].trim(), new_gem: parts[1].trim() }];
    }
    return [];
  }
  if (kind === "mod") {
    const slotRu = node.dataset.slot || "";
    const slot = SLOT_RU_EN[slotRu] || slotRu;
    return [{ kind: "mod", slot, label: stripSlotLabel(node.dataset.label) }];
  }
  return [];
}

export async function runWhatif(changes, containerId) {
  const box = el(containerId);
  box.innerHTML = `<div class="muted">считаю «было → стало» через PoB…</div>`;
  const r = await api("/api/whatif", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ changes })
  });
  if (!r.ok) { box.innerHTML = `<div class="muted">${esc(r.error || "не получилось")}</div>`; return; }
  renderWhatif(r, box);
}

export function renderWhatif(r, box) {
  const fmt = (v) => Number(v || 0).toLocaleString("ru-RU", { maximumFractionDigits: 1 });
  const row = (name, key) => {
    const b = r.before[key], a = r.after[key];
    const pct = r.delta_pct[key];
    let color = "var(--muted)";
    if (pct > 0.05) color = "var(--green)";
    if (pct < -0.05) color = "var(--red)";
    if ((key === "fire" || key === "cold" || key === "light") && a < 75) color = "var(--red)";
    const sign = pct > 0 ? "+" : "";
    return `<tr>
      <td>${name}</td><td class="num">${fmt(b)}</td><td class="num">${fmt(a)}</td>
      <td class="num" style="color:${color}">${sign}${pct.toFixed(1)}%</td></tr>`;
  };
  const warns = (r.warnings || []).map(w =>
    `<div class="wi-warn">⚠ ${esc(w.message)}</div>`).join("");
  const errs = (r.errors || []).map(e =>
    `<div class="wi-warn">${esc(e.error || JSON.stringify(e))}</div>`).join("");
  let badge;
  if ((r.warnings || []).length) {
    badge = `<div class="wi-badge bad">⚠ Риск: ${esc(r.warnings[0].message)}</div>`;
  } else if ((r.delta_pct?.dps ?? 0) > 0.05) {
    badge = `<div class="wi-badge good">✅ Выгодно · Безопасно</div>`;
  } else {
    badge = `<div class="wi-badge neutral">Без изменений</div>`;
  }
  box.innerHTML = `
    <div class="wi-title">Было → Стало</div>
    ${badge}
    <table class="diff-table">
      <tr><th>ПОКАЗАТЕЛЬ</th><th class="num">БЫЛО</th><th class="num">СТАЛО</th><th class="num">Δ</th></tr>
      ${row("Урон (DPS)", "dps")}
      ${row("EHP", "ehp")}
      ${row("Жизнь", "life")}
      ${row("Энергощит", "es")}
      ${row("Огонь", "fire")}
      ${row("Холод", "cold")}
      ${row("Молния", "light")}
      ${row("Хаос", "chaos")}
    </table>
    ${warns}${errs}`;
}

export async function loadTree() {
  el("devStatus").textContent = "перебираю узлы (до 10 секунд)…";
  const r = await api("/api/tree");
  if (!r.ok) { el("devStatus").textContent = "не получилось"; return; }
  el("devStatus").textContent = `узлов: ${r.nodes.length}`;
  el("tree").innerHTML = r.nodes.slice(0, 8).map(x => `<div class="row-item ok">
    <div class="head"><span class="t">${esc(x.name)}</span>
      <span class="val">+${x.dps.toFixed(1)}% урона${x.ehp > 0.3 ? ` · +${x.ehp.toFixed(1)}% живучести` : ""}</span></div>
  </div>`).join("");
}

const SLOT_EN = { "кольцо 1": "Ring 1", "кольцо 2": "Ring 2", "амулет": "Amulet" };

export function advisorCards(items, devRows) {
  const cards = [];
  items.forEach(a => {
    cards.push({
      kind: "item", title: `${a.slot}: ${a.mod}`,
      sub: `место ${a.place}`,
      dps: a.dps_gain ?? 0, ehp: a.ehp_gain ?? 0,
      price: a.price_divine != null ? `~${Number(a.price_divine).toFixed(2)} Divine`
        : (a.price || "Цена недоступна"),
      per: a.dps_per_divine != null ? `${a.dps_per_divine}% DPS / Divine`
        : (a.per_currency != null ? `${a.per_currency}% DPS / ед.` : "эффективность недоступна"),
      tradeUrl: a.trade_url || null,
      changes: [{ kind: "mod", slot: SLOT_EN[a.slot] || a.slot, label: a.mod }],
    });
  });
  (devRows || []).filter(r => r.kind === "support" && r.dps > 0.5).slice(0, 3).forEach(r => {
    const parts = (r.label || "").split(" → ");
    const newName = parts.length > 1 ? parts[1].trim() : (r.label || "");
    const oldName = parts.length > 1 ? parts[0].trim() : null;
    cards.push({
      kind: "support", title: `Support Gem: ${newName}`,
      sub: oldName ? `заменить ${oldName}` : "",
      dps: r.dps, ehp: 0,
      price: "Бесплатно", per: "—",
      tradeUrl: null,
      changes: [{ kind: "support", old_gem: oldName, new_gem: newName }],
    });
  });
  cards.sort((a, b) => b.dps - a.dps);
  state.wiCart = {};
  const html = cards.map((c, i) => {
    state.wiCart[i] = c.changes;
    const sev = c.kind === "item" && c.tradeUrl ? "ok" : (c.kind === "support" ? "mid" : "high");
    const trade = c.tradeUrl
      ? `<a class="ghost small" href="${esc(c.tradeUrl)}" target="_blank" rel="noopener">Найти на Trade</a>`
      : `<span class="adv-off">[ Trade недоступен ]</span>`;
    return `<div class="adv-card ${sev}">
      <label class="adv-check"><input type="checkbox" data-wi-idx="${i}"></label>
      <div class="adv-body">
        <div class="adv-title">${esc(c.title)}</div>
        ${c.sub ? `<div class="adv-sub">${esc(c.sub)}</div>` : ""}
        <div class="adv-effects">
          <span class="${c.dps > 0 ? "plus" : "muted"}">+${Number(c.dps).toFixed(2)}% DPS</span>
          ${c.ehp ? `<span class="${c.ehp > 0 ? "plus" : "minus"}">${c.ehp > 0 ? "+" : ""}${Number(c.ehp).toFixed(2)}% EHP</span>` : ""}
        </div>
        <div class="adv-econ">${esc(c.price)} · ${esc(c.per)}</div>
        <div class="adv-actions">
          ${trade}
          <button class="ghost small" data-wi-one="${i}">Примерить</button>
        </div>
      </div>
    </div>`;
  }).join("");
  const bar = cards.length ? `<div class="adv-cart">
      <button class="primary small" id="wiCartApply" disabled>Примерить выбранные (0)</button>
    </div>` : "";
  return html + bar;
}

function __refreshCartBtn() {
  const btn = document.getElementById("wiCartApply");
  if (!btn) return;
  const n = document.querySelectorAll('input[data-wi-idx]:checked').length;
  btn.disabled = n === 0;
  btn.textContent = `Примерить выбранные (${n})`;
}

export function renderSummary(summary) {
  const cards = [
    ["🏆 ЛУЧШИЙ УРОН", "dps", v => `+${Number(v).toFixed(2)}%`],
    ["💰 ЛУЧШАЯ ЦЕНА", "value", v => `${Number(v).toFixed(1)} %/Div`],
    ["🛡 ЗАЩИТА", "defense", v => `+${Number(v).toFixed(2)}% EHP`],
    ["⚖ БАЛАНС", "balanced", v => `${Number(v).toFixed(2)}`]
  ];
  el("summaryCards").innerHTML = cards.map(([title, key, fmt]) => {
    const item = summary && summary[key];
    if (!item || !item.available || item.value == null) {
      return `<div class="sum-card empty"><div class="k">${title}</div><div class="v">Нет данных</div></div>`;
    }
    return `<div class="sum-card"><div class="k">${title}</div>
      <div class="v" style="color:var(--gold)">${fmt(item.value)}</div>
      <div class="s">${esc(item.slot || "")}</div></div>`;
  }).join("");
}

export function setupDev() {
  el("btnSteps").addEventListener("click", async () => {
    el("steps").innerHTML = `<div class="muted">считаю шаги через PoB… до 20 секунд</div>`;
    const r = await api("/api/steps");
    if (!r.ok) { el("steps").innerHTML = `<div class="muted">${esc(r.error || "не получилось")}</div>`; return; }

    const steps = (r.steps || []).map(s => `<div class="step">
      <div class="step-n">${s.n}</div>
      <div class="step-body">
        <div class="step-text">${esc(s.text)}</div>
        <div class="step-eff">+${s.stepPct.toFixed(1)}% урона · итого +${s.totalPct.toFixed(1)}%</div>
      </div>
    </div>`).join("");

    const extras = (r.extras || []).map((e, i) => `<div class="row-item ok">
      <div class="head"><span class="t">${i + 1}. ${esc(e.text)}</span>
        <span class="val" style="color:var(--green)">+${e.dps}% урона</span></div>
    </div>`).join("");

    el("steps").innerHTML = `
      <div class="step-base">сейчас: ${r.base.dps.toLocaleString("ru-RU")} DPS · EHP ${r.base.ehp.toLocaleString("ru-RU")}</div>
      ${steps || `<div class="muted">пошаговых улучшений поддержек нет</div>`}
      ${extras ? `<h3 class="mini">ПОТОМ</h3>${extras}` : ""}`;
  });

  el("btnEconomy").addEventListener("click", async () => {
    el("economy").innerHTML = `<div class="muted">считаю варианты и запрашиваю цены… до минуты</div>`;
    const r = await api("/api/economy");
    if (!r.ok) {
      el("economy").innerHTML = `<div class="muted">${esc(r.error || "не получилось")}</div>`;
      return;
    }
    const items = r.items || [];
    if (!items.length) {
      el("economy").innerHTML = `<div class="muted">${esc(r.note || "нечего оценивать")}</div>`;
      return;
    }
    el("economy").innerHTML = items.map(it => {
      const crown = it.best ? "🏆 " : "";
      const per = it.per_currency != null ? `${it.per_currency} %/ед` : "—";
      const price = it.price || it.note || "нет цены";
      return `<div class="row-item ${it.best ? "ok" : ""}">
        <div class="head">
          <span class="t">${crown}${esc(it.slot)} · ${esc(it.mod)}</span>
          <span class="val" style="color:var(--green)">+${it.dps.toFixed(1)}% урона</span>
        </div>
        <div class="d">цена (минимум на трейде): ${esc(price)} · эффективность: ${esc(per)}</div>
      </div>`;
    }).join("") + `<div class="muted" style="font-size:12px;margin-top:6px">
        эффективность = прирост урона в процентах за единицу валюты.
        Считается по минимальным предложениям, поэтому это нижняя граница цены,
        а не полная стоимость хорошего предмета.</div>`;
  });

  el("btnAdvisor").addEventListener("click", async () => {
    const budget = parseFloat(el("budget").value) || 0;
    el("economy").innerHTML = `<div class="muted">считаю лучшие апгрейды под бюджет… до минуты</div>`;
    el("summaryCards").innerHTML = "";
    const r = await api(`/api/advisor?budget=${encodeURIComponent(budget)}`);
    if (!r.ok) {
      el("economy").innerHTML = `<div class="muted">${esc(r.error || "не получилось")}</div>`;
      return;
    }
    renderSummary(r.summary);
    const cards = advisorCards(r.advice || [], state.devRows || []);
    el("economy").innerHTML = cards || `<div class="muted">${esc(r.note || "в бюджете ничего нет")}</div>`;
    if (r.note) {
      el("economy").innerHTML += `<div class="muted" style="font-size:12px;margin-top:6px">${esc(r.note)}</div>`;
    }
  });

  el("btnDevPrices").addEventListener("click", async () => {
    if (await loadPrices("dev")) renderDev();
  });
  el("btnTree").addEventListener("click", loadTree);

  el("dev").addEventListener("click", (e) => {
    const btn = e.target.closest('button[data-wi="dev"]');
    if (!btn) return;
    const changes = changesFromButton(btn);
    if (!changes.length) { el("devWhatif").innerHTML = `<div class="muted">не понял изменение</div>`; return; }
    runWhatif(changes, "devWhatif");
  });

  document.addEventListener("change", (e) => {
    if (e.target && e.target.matches && e.target.matches('input[data-wi-idx]')) __refreshCartBtn();
  });

  document.addEventListener("click", async (e) => {
    const one = e.target.closest && e.target.closest("[data-wi-one]");
    if (one) {
      const changes = state.wiCart[one.dataset.wiOne] || [];
      if (changes.length) await runWhatif(changes, "devWhatif");
      return;
    }
    const cart = e.target.closest && e.target.closest("#wiCartApply");
    if (cart) {
      const picked = [...document.querySelectorAll("input[data-wi-idx]:checked")]
        .flatMap(cb => state.wiCart[cb.dataset.wiIdx] || []);
      if (picked.length) await runWhatif(picked, "devWhatif");
    }
  });
}
