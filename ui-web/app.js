const api = (path, opts) => fetch(path, opts).then(r => r.json());

const el = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function card(k, v, color) {
  return `<div class="card"><div class="k">${esc(k)}</div><div class="v"${color ? ` style="color:${color}"` : ""}>${esc(v)}</div></div>`;
}

function rowItem({ t, v, d, sev }) {
  const col = sev === "high" ? "var(--red)" : sev === "mid" ? "var(--amber)" : sev === "ok" ? "var(--green)" : "var(--green)";
  return `<div class="row-item ${sev || ""}">
    <div class="head"><span class="t">${esc(t)}</span><span class="val" style="color:${col}">${esc(v)}</span></div>
    ${d ? `<div class="d">${esc(d)}</div>` : ""}
  </div>`;
}

async function loadBuild() {
  const [b, a] = await Promise.all([api("/api/build"), api("/api/advice")]);
  if (!b.ok) { el("buildLine").textContent = "Билд не загружен"; return; }
  el("buildLine").textContent = `${b.class} · ${b.ascendancy} · ${b.level} ур.`;

  const main = a.problems && a.problems.length ? a.problems : [];
  const high = main.filter(p => p.severity === "high").length;

  el("buildStats").innerHTML = [
    card("ЖИЗНЬ", Math.round(a.life)),
    card("ЭНЕРГОЩИТ", Math.round(a.es)),
    card("ПУЛ", Math.round(a.pool)),
    card("EHP", Math.round(a.ehp)),
    card("ОГОНЬ", Math.round(a.fire) + "%", a.fire >= 75 ? "var(--green)" : "var(--red)"),
    card("ХОЛОД", Math.round(a.cold) + "%", a.cold >= 75 ? "var(--green)" : "var(--red)"),
    card("МОЛНИЯ", Math.round(a.light) + "%", a.light >= 75 ? "var(--green)" : "var(--red)"),
    card("ХАОС", Math.round(a.chaos) + "%"),
    card("ПРОБЛЕМ", main.length, high ? "var(--red)" : "var(--green)")
  ].join("");

  el("problems").innerHTML = main.map(p => rowItem({
    t: p.title, v: p.severity === "high" ? "важно" : "средне",
    d: p.detail, sev: p.severity
  })).join("") || `<div class="muted">Проблем не видно</div>`;
}

async function loadAnalysis() {
  el("survival").innerHTML = `<div class="muted">Считаю через PoB…</div>`;
  const r = await api("/api/analyze");
  if (!r.ok) { el("survival").innerHTML = `<div class="muted">PoB недоступен</div>`; return; }
  el("survival").innerHTML = r.survival.map(x => rowItem({ t: x.t, v: x.v, d: x.d, sev: x.sev })).join("");
  el("damage").innerHTML = r.damage.map(x => rowItem({ t: x.t, v: x.v, d: x.d, sev: x.sev })).join("");
}

async function loadPlan() {
  const r = await api("/api/plan");
  if (!r.ok) { el("plan").innerHTML = `<div class="muted">Нет данных</div>`; return; }
  el("plan").innerHTML = r.plan.map((p, i) => `<div class="row-item">
    <div class="head"><span class="t">${i + 1}. ${esc(p.slot)}</span><span class="val">${esc(p.effect)}</span></div>
    <div class="d">${esc(p.target)}</div>
    <div class="d">${esc(p.why)}</div>
  </div>`).join("");
}

async function checkItem() {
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
    ${pobHtml}`;
}

el("tabs").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-tab]");
  if (!btn) return;
  const tab = btn.dataset.tab;
  document.querySelectorAll("nav button").forEach(b => b.classList.toggle("active", b === btn));
  document.querySelectorAll(".tab").forEach(s => s.classList.toggle("active", s.id === `tab-${tab}`));
  location.hash = tab;
  if (tab === "analysis" && !window.__analysisLoaded) { window.__analysisLoaded = true; loadAnalysis(); }
  if (tab === "plan" && !window.__planLoaded) { window.__planLoaded = true; loadPlan(); }
});

function activateTab(tab) {
  const btn = document.querySelector(`nav button[data-tab="${tab}"]`);
  if (!btn) return;
  btn.click();
}

window.addEventListener("hashchange", () => activateTab(location.hash.slice(1)));

el("btnCheck").addEventListener("click", checkItem);

el("btnPaste").addEventListener("click", async () => {
  try {
    const text = await navigator.clipboard.readText();
    el("itemText").value = text;
    el("itemStatus").textContent = "вставлено из буфера";
    checkItem();
  } catch {
    el("itemStatus").textContent = "браузер не дал доступ к буферу — вставь вручную (Ctrl+V)";
  }
});

loadBuild().then(() => {
  const tab = location.hash.slice(1);
  if (tab && tab !== "build") activateTab(tab);
}).catch(err => { el("buildLine").textContent = "API не отвечает: " + err.message; });
