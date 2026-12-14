export const el = (id) => document.getElementById(id);
export const esc = (s) => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

export function card(k, v, color) {
  return `<div class="card"><div class="k">${esc(k)}</div><div class="v"${color ? ` style="color:${color}"` : ""}>${esc(v)}</div></div>`;
}

export function rowItem({ t, v, d, sev }) {
  const col = sev === "high" ? "var(--red)" : sev === "mid" ? "var(--amber)" : sev === "ok" ? "var(--green)" : "var(--green)";
  return `<div class="row-item ${sev || ""}">
    <div class="head"><span class="t">${esc(t)}</span><span class="val" style="color:${col}">${esc(v)}</span></div>
    ${d ? `<div class="d">${esc(d)}</div>` : ""}
  </div>`;
}

export function priceBadge(p) {
  const cur = (p.currency || "").toLowerCase();
  const img = cur ? `<img src="/assets/currency/${cur}.png" alt="${esc(cur)}" onerror="this.style.display='none'">` : "";
  return `<span class="price">${img}${esc(p.amount || p.text || "")}</span>`;
}

export function fmtPct(v) {
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(1)}%`;
}
