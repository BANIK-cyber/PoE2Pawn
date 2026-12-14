import { api } from "./api.js";
import { el, esc } from "./ui.js";

export async function loadReference() {
  const code = el("refText").value.trim();
  if (!code) { el("refStatus").textContent = "вставь код эталона"; return; }
  el("refStatus").textContent = "считаю эталон через PoB…";
  el("refResult").innerHTML = "";
  el("refBreakdown").innerHTML = "";
  const r = await api("/api/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ref_code: code })
  });
  if (!r.ok) { el("refStatus").textContent = r.error || "не получилось"; return; }
  el("refStatus").textContent = "сравнение готово";
  renderCompareBuilds(r);
}

export function renderCompareBuilds(r) {
  const my = r.my || {}, ref = r.reference || {}, pct = r.delta_pct || {};
  const fmt = (v) => Number(v || 0).toLocaleString("ru-RU", { maximumFractionDigits: 1 });
  const headline = pct.dps == null ? "DPS не определено"
    : (pct.dps > 0 ? `Эталон сильнее на +${pct.dps.toFixed(1)}% DPS` : `Эталон слабее на ${Math.abs(pct.dps).toFixed(1)}% DPS`);

  const baseRows = [
    ["Урон (DPS)", "dps"], ["EHP", "ehp"], ["Жизнь", "life"], ["Энергощит", "es"],
    ["Огонь", "fire"], ["Холод", "cold"], ["Молния", "light"], ["Хаос", "chaos"]
  ].map(([name, key]) => {
    const p = pct[key];
    const cls = p == null ? "" : (p > 0 ? "plus" : (p < 0 ? "minus" : ""));
    return `<tr><td>${name}</td><td class="num">${fmt(my[key])}</td>
      <td class="num">${fmt(ref[key])}</td>
      <td class="num ${cls}">${p == null ? "—" : `${p > 0 ? "+" : ""}${p.toFixed(1)}%`}</td></tr>`;
  }).join("");

  const items = r.isolated_breakdown || [];
  const pos = items.filter(x => (x.dps?.delta_pct ?? 0) > 0);
  const neg = items.filter(x => (x.dps?.delta_pct ?? 0) <= 0);
  const maxPos = Math.max(1, ...pos.map(x => x.dps.delta_pct));

  const bar = (x) => {
    const p = x.dps?.delta_pct ?? 0;
    const e = x.ehp?.delta_pct ?? 0;
    const width = Math.max(2, Math.round(Math.abs(p) / maxPos * 100));
    return `<div class="cmp-row">
      <div class="cmp-name">${esc(x.label)}</div>
      <div class="cmp-bar"><div class="cmp-fill" style="width:${width}%"></div></div>
      <div class="cmp-val ${p >= 0 ? "plus" : "minus"}">${p > 0 ? "+" : ""}${p.toFixed(1)}% DPS</div>
      <div class="cmp-ehp">${e > 0 ? "+" : ""}${e.toFixed(1)}% EHP</div>
    </div>`;
  };

  const skipped = (r.skipped || []).map(s =>
    `<div class="cmp-skip">${esc(s.label)} — ${esc(s.reason || "не используется в эталоне")}</div>`).join("");

  const top = r.top_priority
    ? `<div class="cmp-top">Главный отрыв: <b>${esc(r.top_priority.label)}</b> · +${Number(r.top_priority.dps_delta_pct).toFixed(1)}% DPS</div>`
    : `<div class="cmp-top">Главного отрыва нет: ни один фактор эталона не даёт прироста</div>`;

  el("refResult").innerHTML = `
    <div class="cmp-headline">${esc(headline)}</div>
    <table class="diff-table">
      <tr><th>ПОКАЗАТЕЛЬ</th><th class="num">МОЙ</th><th class="num">ЭТАЛОН</th><th class="num">Δ</th></tr>
      ${baseRows}
    </table>`;
  el("refBreakdown").innerHTML = `
    ${top}
    <h2>ПОЧЕМУ ЭТОТ БИЛД СИЛЬНЕЕ</h2>
    <div class="muted" style="font-size:12px;margin-bottom:6px">
      маржинальный вклад: каждый фактор подставляется в исходный мой билд по отдельности.
      Проценты не складываются в 100%.</div>
    ${pos.map(bar).join("") || `<div class="muted">факторов с приростом нет</div>`}
    ${neg.length ? `<div class="muted" style="margin-top:8px;font-size:12px">не дают прироста (не преимущество эталона):</div>${neg.map(bar).join("")}` : ""}
    ${skipped ? `<div style="margin-top:8px">${skipped}</div>` : ""}`;
}

export function setupRef() {
  el("btnRef").addEventListener("click", loadReference);
}
