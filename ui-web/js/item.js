import { api } from "./api.js";
import { el, esc, rowItem } from "./ui.js";
import { state } from "./state.js";
import { readClipboardText, reloadPage } from "./browser.js";

export async function checkItem() {
  const text = el("itemText").value.trim();
  if (!text) { el("itemStatus").textContent = "вставь текст предмета"; return; }
  el("itemStatus").textContent = "считаю…";
  const r = await api("/api/item", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text })
  });
  if (!r.ok) { el("itemStatus").textContent = r.error || "не получилось"; el("itemResult").innerHTML = ""; return; }
  el("itemStatus").textContent = "";

  const it = r.item, res = r.result, pob = r.pob;
  const verdict = res?.verdict ?? "maybe";
  const label = verdict === "yes" ? "НУЖЕН" : verdict === "no" ? "НЕ НУЖЕН" : "СОМНИТЕЛЬНО";
  const reasons = (res?.reasons ?? []).map(x => `<li>${esc(x)}</li>`).join("");

  let pobHtml = "";
  if (pob) {
    pobHtml = `<h2>ТОЧНЫЙ РАСЧЁТ PoB</h2><div class="list">
      ${rowItem({ t: "Урон", v: `${Math.round(pob.base.dps + pob.base.dot)} → ${Math.round(pob.new.dps + pob.new.dot)}`, d: `${pob.dpsPct >= 0 ? "+" : ""}${pob.dpsPct.toFixed(1)}%` })}
      ${rowItem({ t: "EHP", v: `${Math.round(pob.base.ehp)} → ${Math.round(pob.new.ehp)}`, d: `${pob.ehpPct >= 0 ? "+" : ""}${pob.ehpPct.toFixed(1)}%` })}
    </div>`;
  }

  el("itemResult").innerHTML = `
    <div class="verdict ${verdict}">${label}</div>
    <div class="muted">${esc(it.name)} · ${esc(it.base)} · слот: ${esc(it.slot)}</div>
    <ul class="muted">${reasons}</ul>
    ${pobHtml}
    <div class="row"><button id="btnApply" class="primary small">Надеть виртуально</button>
      <span id="applyStatus" class="muted"></span></div>`;

  el("btnApply").addEventListener("click", async () => {
    const ar = await api("/api/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text })
    });
    if (!ar.ok) { el("applyStatus").textContent = ar.error || "не вышло"; return; }
    el("applyStatus").textContent = `надет: ${ar.slot}`;
    await refreshApplied();
    state.analysisLoaded = false;
    state.planLoaded = false;
    state.devLoaded = false;
  });

  // оверлей поверх игры
  api("/api/overlay", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      verdict, label,
      name: it.name,
      reasons: (res?.reasons ?? []).slice(0, 2),
      seconds: 9
    })
  }).catch(() => { });
}

export async function refreshApplied() {
  const r = await api("/api/applied");
  const badge = el("appliedBadge");
  if (!r.ok || !r.count) {
    badge.classList.add("hidden");
    return;
  }
  badge.classList.remove("hidden");
  badge.textContent = `виртуально надето: ${r.count} ✕`;
  badge.title = (r.items || []).map(x => `${x.slot}: ${x.name}`).join("\n");
  badge.onclick = async () => {
    await api("/api/unapply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({})
    });
    await refreshApplied();
    state.analysisLoaded = false;
    state.planLoaded = false;
    state.devLoaded = false;
    reloadPage();
  };
}

export function setupItem() {
  el("btnCheck").addEventListener("click", checkItem);

  el("btnPaste").addEventListener("click", async () => {
    try {
      const text = await readClipboardText();
      el("itemText").value = text;
      el("itemStatus").textContent = "вставлено из буфера";
      checkItem();
    } catch {
      el("itemStatus").textContent = "браузер не дал доступ к буферу — вставь вручную (Ctrl+V)";
    }
  });
}
