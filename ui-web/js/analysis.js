import { api } from "./api.js";
import { el, esc, rowItem } from "./ui.js";

export async function loadAnalysis() {
  el("survival").innerHTML = `<div class="muted">Считаю через PoB…</div>`;
  const r = await api("/api/analyze");
  if (!r.ok) { el("survival").innerHTML = `<div class="muted">PoB недоступен</div>`; return; }
  el("survival").innerHTML = r.survival.map(x => rowItem({ t: x.t, v: x.v, d: x.d, sev: x.sev })).join("");
  el("damage").innerHTML = r.damage.map(x => rowItem({ t: x.t, v: x.v, d: x.d, sev: x.sev })).join("");
}

export function setupAnalysis() {
  el("btnMoves").addEventListener("click", async () => {
    el("movesStatus").textContent = "считаю варианты через PoB…";
    el("moves").innerHTML = "";
    const r = await api("/api/moves");
    if (!r.ok) { el("movesStatus").textContent = r.error || "не получилось"; return; }
    el("movesStatus").textContent = "";

    const damage = (r.damage || []).map((m, i) => `<div class="row-item ok">
      <div class="head"><span class="t">${i + 1}. ${esc(m.text)}</span>
        <span class="val" style="color:var(--green)">+${m.dps}% урона</span></div>
    </div>`).join("");

    const defense = (r.defense || []).map((m, i) => `<div class="row-item mid">
      <div class="head"><span class="t">${esc(m.text)}</span>
        <span class="val" style="color:var(--amber)">${esc(m.effect)}</span></div>
      <div class="d">${esc(m.why || "")}</div>
    </div>`).join("");

    if (!damage && !defense) {
      el("moves").innerHTML = `<div class="muted">улучшений не нашлось — билд ровный</div>`;
      return;
    }

    el("moves").innerHTML = `
      ${damage ? `<h3 class="mini">УРОН</h3>${damage}` : ""}
      ${defense ? `<h3 class="mini">ЗАЩИТА И ЗАКУПКИ</h3>${defense}` : ""}`;
  });
}
