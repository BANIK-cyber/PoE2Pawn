import { api } from "./api.js";
import { el, esc, priceBadge } from "./ui.js";
import { state } from "./state.js";
import { loadPrices } from "./prices.js";

export async function loadPlan() {
  const r = await api("/api/plan");
  if (!r.ok) { el("plan").innerHTML = `<div class="muted">Нет данных</div>`; return; }
  state.planRows = r.plan;
  renderPlan();
}

export function renderPlan() {
  const rows = state.planRows || [];
  const prices = state.planPrices || {};
  el("plan").innerHTML = rows.map((p, i) => {
    const key = `${p.slot}|${p.target}`;
    const price = prices[key] ? priceBadge(prices[key]) : "";
    const trade = p.trade_url
      ? `<a class="trade-link" href="${esc(p.trade_url)}" target="_blank" rel="noopener">Найти на Trade</a>`
      : `<span class="adv-off">[ Trade недоступен ]</span>`;
    return `<div class="row-item">
      <div class="head"><span class="t">${i + 1}. ${esc(p.slot)}</span>
        <span class="val">${esc(p.effect)} ${price}</span></div>
      <div class="d">${esc(p.target)}</div>
      <div class="d">${esc(p.why)} ${trade}</div>
    </div>`;
  }).join("");
}

export function setupPlan() {
  el("btnPlanPrices").addEventListener("click", async () => {
    if (await loadPrices("plan")) renderPlan();
  });
}
