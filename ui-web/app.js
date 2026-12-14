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

  renderGear(b, a);
  updateStatus(a);
}

const RARITY_RU = { Normal: "обычный", Magic: "магия", Rare: "редкий", Unique: "уникальный" };

function renderGear(build, advice) {
  const bySlot = {};
  for (const s of (build.slots || [])) bySlot[s.slot] = s;
  const rows = (advice.rows || []);
  if (!rows.length) { el("gear").innerHTML = `<div class="muted">нет данных</div>`; return; }
  el("gear").innerHTML = rows.map(r => {
    const s = bySlot[r.slot] || {};
    const rarity = (s.rarity || "").toLowerCase();
    const cls = rarity ? `rarity-${rarity}` : "";
    const empty = !r.name || r.name === "пусто";
    const issues = (r.issues || []).filter(x => x && x !== "в порядке");
    return `<div class="gear-row ${empty ? "empty" : ""}">
      <span class="slot">${esc(r.display || r.slot)}</span>
      <span><span class="it ${cls}">${esc(r.name || "—")}</span>
        <span class="base">${esc(r.base || "")}</span>
        ${issues.length ? `<div class="tags">${issues.map(esc).join(" · ")}</div>` : ""}</span>
    </div>`;
  }).join("");
}

function updateStatus(a) {
  const left = el("statusLeft"), right = el("statusRight");
  if (left) left.textContent = el("buildLine").textContent;
  if (right) {
    const probs = (a.problems || []).length;
    right.textContent = `жизнь ${Math.round(a.life)} · ES ${Math.round(a.es)} · проблем ${probs}`;
  }
}

// ---- Build Doctor ----
async function loadDoctor(deep) {
  el("doctorBody").innerHTML = `<div class="muted">${deep
    ? "считаю через PoB и трейд… до минуты"
    : "читаю сводку…"}</div>`;
  const r = await api(`/api/doctor${deep ? "?deep=1" : ""}`);
  if (!r.ok) {
    el("doctorBody").innerHTML = `<div class="muted">${esc(r.error || "не получилось")}</div>`;
    return;
  }
  renderDoctor(r);
}

function renderDoctor(r) {
  const color = r.color === "green" ? "var(--green)" : r.color === "amber" ? "var(--amber)" : "var(--red)";
  const problems = (r.problems || []).slice(0, 4).map(p =>
    `<div class="doc-prob" style="border-left:3px solid ${p.sev === "high" ? "var(--red)" : p.sev === "mid" ? "var(--amber)" : "var(--line)"};padding-left:9px">
      ${esc(p.title || "")}${p.fix ? ` <span class="muted">— ${esc(p.fix)}</span>` : ""}</div>`).join("")
    || `<div class="muted">главных проблем не видно</div>`;

  const actions = (r.actions || []).map(a => {
    const link = a.trade_url
      ? ` <a href="${esc(a.trade_url)}" target="_blank" style="color:var(--gold)">[Найти на Trade]</a>`
      : "";
    const ex = a.extra || {};
    let wiBtn = "";
    if (a.kind === "support") {
      const label = ex.label || a.detail || "";
      if (label.includes(" → ")) {
        wiBtn = `<button class="ghost small" data-wi="doc" data-kind="support" data-label="${esc(label)}">Примерить</button>`;
      }
    } else if (a.kind === "item" && ex.slot && ex.mod) {
      wiBtn = `<button class="ghost small" data-wi="doc" data-kind="mod" data-slot="${esc(ex.slot)}" data-label="${esc(ex.mod)}">Примерить</button>`;
    }
    return `<div class="doc-act">
      <div class="t">${esc(a.title)}: ${esc(a.detail)}${link}</div>
      <div class="g">${esc(a.gain || "")} ${wiBtn}</div>
    </div>`;
  }).join("") || `<div class="muted">крупных улучшений не нашлось</div>`;

  const notes = (r.notes || []).length
    ? `<div class="doc-note">${r.notes.map(esc).join(" · ")}</div>` : "";

  el("doctorBody").innerHTML = `
    <div class="doc-score"><span class="num" style="color:${color}">${r.score}</span>
      <span class="lbl">/ 100</span></div>
    <div class="muted" style="font-size:13px">${esc(r.summary || "")}</div>
    <div class="doc-block"><h4>Главные проблемы</h4>${problems}</div>
    <div class="doc-block"><h4>Что сделать первым</h4>${actions}</div>
    ${notes}`;
}

el("btnDoctor").addEventListener("click", () => loadDoctor(true));

el("doctorBody").addEventListener("click", (e) => {
  const btn = e.target.closest('button[data-wi="doc"]');
  if (!btn) return;
  const changes = changesFromButton(btn);
  if (!changes.length) { el("doctorWhatif").innerHTML = `<div class="muted">не понял изменение</div>`; return; }
  runWhatif(changes, "doctorWhatif");
});

async function loadAnalysis() {
  el("survival").innerHTML = `<div class="muted">Считаю через PoB…</div>`;
  const r = await api("/api/analyze");
  if (!r.ok) { el("survival").innerHTML = `<div class="muted">PoB недоступен</div>`; return; }
  el("survival").innerHTML = r.survival.map(x => rowItem({ t: x.t, v: x.v, d: x.d, sev: x.sev })).join("");
  el("damage").innerHTML = r.damage.map(x => rowItem({ t: x.t, v: x.v, d: x.d, sev: x.sev })).join("");
}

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

async function loadPlan() {
  const r = await api("/api/plan");
  if (!r.ok) { el("plan").innerHTML = `<div class="muted">Нет данных</div>`; return; }
  window.__planRows = r.plan;
  renderPlan();
}

function priceBadge(p) {
  const cur = (p.currency || "").toLowerCase();
  const img = cur ? `<img src="/assets/currency/${cur}.png" alt="${esc(cur)}" onerror="this.style.display='none'">` : "";
  return `<span class="price">${img}${esc(p.amount || p.text || "")}</span>`;
}

function renderPlan() {
  const rows = window.__planRows || [];
  const prices = window.__planPrices || {};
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

async function loadPrices(kind) {
  let payload = [];
  if (kind === "plan") {
    payload = (window.__planRows || [])
      .filter(r => r.cat && r.stats && r.stats.length)
      .map(r => ({ key: `${r.slot}|${r.target}`, cat: r.cat, stats: r.stats }));
  } else {
    payload = (window.__devRows || [])
      .filter(r => r.stat && r.cat)
      .map(r => ({ key: `dev|${r.label}`, cat: r.cat, stats: [{ text: r.stat, min: r.min }] }));
  }
  if (!payload.length) return;
  const status = kind === "plan" ? el("planStatus") : el("devStatus");
  status.textContent = "считаю цены (трейд, до минуты)…";
  const r = await api("/api/prices", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rows: payload })
  });
  status.textContent = r.ok ? "готово" : "не получилось";
  if (!r.ok) return;
  if (kind === "plan") { window.__planPrices = r.prices; renderPlan(); }
  else { window.__devPrices = r.prices; renderDev(); }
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
    window.__analysisLoaded = false;
    window.__planLoaded = false;
    window.__devLoaded = false;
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

el("tabs").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-tab]");
  if (!btn) return;
  const tab = btn.dataset.tab;
  document.querySelectorAll("nav button").forEach(b => b.classList.toggle("active", b === btn));
  document.querySelectorAll(".tab").forEach(s => s.classList.toggle("active", s.id === `tab-${tab}`));
  location.hash = tab;
  if (tab === "analysis" && !window.__analysisLoaded) { window.__analysisLoaded = true; loadAnalysis(); }
  if (tab === "plan" && !window.__planLoaded) { window.__planLoaded = true; loadPlan(); }
  if (tab === "dev" && !window.__devLoaded) { window.__devLoaded = true; loadDev(); }
});

function activateTab(tab) {
  const btn = document.querySelector(`nav button[data-tab="${tab}"]`);
  if (!btn) return;
  btn.click();
}

window.addEventListener("hashchange", () => activateTab(location.hash.slice(1)));

el("btnCheck").addEventListener("click", checkItem);

async function refreshApplied() {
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
    window.__analysisLoaded = false;
    window.__planLoaded = false;
    window.__devLoaded = false;
    location.reload();
  };
}

async function loadDev() {
  el("dev").innerHTML = `<div class="muted">Считаю варианты через PoB… это до 15 секунд</div>`;
  const r = await api("/api/dev");
  if (!r.ok) { el("dev").innerHTML = `<div class="muted">PoB недоступен</div>`; return; }
  window.__devRows = r.rows;
  renderDev();
}

function renderDev() {
  const all = window.__devRows || [];
  // как в настольном окне: 2 поддержки + 4 остальных, чтобы список не забивался одним типом
  const sup = all.filter(r => r.kind === "support").slice(0, 2);
  const oth = all.filter(r => r.kind !== "support").slice(0, 4);
  const rows = [...sup, ...oth].sort((a, b) => b.dps - a.dps);
  const prices = window.__devPrices || {};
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

function changesFromButton(node) {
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

async function runWhatif(changes, containerId) {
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

function renderWhatif(r, box) {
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

el("dev").addEventListener("click", (e) => {
  const btn = e.target.closest('button[data-wi="dev"]');
  if (!btn) return;
  const changes = changesFromButton(btn);
  if (!changes.length) { el("devWhatif").innerHTML = `<div class="muted">не понял изменение</div>`; return; }
  runWhatif(changes, "devWhatif");
});

async function loadTree() {
  el("devStatus").textContent = "перебираю узлы (до 10 секунд)…";
  const r = await api("/api/tree");
  if (!r.ok) { el("devStatus").textContent = "не получилось"; return; }
  el("devStatus").textContent = `узлов: ${r.nodes.length}`;
  el("tree").innerHTML = r.nodes.slice(0, 8).map(x => `<div class="row-item ok">
    <div class="head"><span class="t">${esc(x.name)}</span>
      <span class="val">+${x.dps.toFixed(1)}% урона${x.ehp > 0.3 ? ` · +${x.ehp.toFixed(1)}% живучести` : ""}</span></div>
  </div>`).join("");
}

el("btnPlanPrices").addEventListener("click", () => loadPrices("plan"));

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
  const cards = advisorCards(r.advice || [], window.__devRows || []);
  el("economy").innerHTML = cards || `<div class="muted">${esc(r.note || "в бюджете ничего нет")}</div>`;
  if (r.note) {
    el("economy").innerHTML += `<div class="muted" style="font-size:12px;margin-top:6px">${esc(r.note)}</div>`;
  }
});

const SLOT_EN = { "кольцо 1": "Ring 1", "кольцо 2": "Ring 2", "амулет": "Amulet" };
let __wiCart = {};

function advisorCards(items, devRows) {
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
      dps: r.dps ?? 0, ehp: 0,
      price: "Бесплатно", per: "—",
      tradeUrl: null,
      changes: [{ kind: "support", old_gem: oldName, new_gem: newName }],
    });
  });
  cards.sort((a, b) => b.dps - a.dps);
  __wiCart = {};
  const html = cards.map((c, i) => {
    __wiCart[i] = c.changes;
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

document.addEventListener("change", (e) => {
  if (e.target && e.target.matches && e.target.matches('input[data-wi-idx]')) __refreshCartBtn();
});

document.addEventListener("click", async (e) => {
  const one = e.target.closest && e.target.closest("[data-wi-one]");
  if (one) {
    const changes = __wiCart[one.dataset.wiOne] || [];
    if (changes.length) await runWhatif(changes, "devWhatif");
    return;
  }
  const cart = e.target.closest && e.target.closest("#wiCartApply");
  if (cart) {
    const picked = [...document.querySelectorAll("input[data-wi-idx]:checked")]
      .flatMap(cb => __wiCart[cb.dataset.wiIdx] || []);
    if (picked.length) await runWhatif(picked, "devWhatif");
  }
});

function renderSummary(summary) {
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
el("btnDevPrices").addEventListener("click", () => loadPrices("dev"));
el("btnTree").addEventListener("click", loadTree);

el("btnRef").addEventListener("click", async () => {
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
});

function renderCompareBuilds(r) {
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
  const maxPos = Math.max(1, ...pos.map(x => x.dps?.delta_pct || 0));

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
  refreshApplied();
  refreshOverlayButtons();
  maybeWelcome();
  loadDoctor(false);
  const tab = location.hash.slice(1);
  if (tab && tab !== "build") activateTab(tab);
}).catch(err => { el("buildLine").textContent = "API не отвечает: " + err.message; });

// ---- импорт билда и история ----
el("btnImport").addEventListener("click", () => {
  el("importStatus").textContent = "";
  el("dlgImport").showModal();
});

el("btnImportCancel").addEventListener("click", () => el("dlgImport").close());

el("btnImportOk").addEventListener("click", async () => {
  const raw = el("importText").value.trim();
  if (!raw) { el("importStatus").textContent = "пусто"; return; }
  el("importStatus").textContent = "разбираю…";
  const payload = raw.startsWith("http") || /\.xml$/i.test(raw) ? { path: raw } : { code: raw };
  const r = await api("/api/import", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!r.ok) { el("importStatus").textContent = r.error || "не получилось"; return; }
  el("importStatus").textContent = "загружено: " + r.title;
  el("dlgImport").close();
  window.__analysisLoaded = false;
  window.__planLoaded = false;
  window.__devLoaded = false;
  location.reload();
});

el("btnHistoryClose").addEventListener("click", () => el("dlgHistory").close());

el("btnHistory").addEventListener("click", async () => {
  el("historyList").innerHTML = `<div class="muted">читаю…</div>`;
  el("dlgHistory").showModal();
  const r = await api("/api/history");
  const items = (r.items || []).slice(0, 12);
  if (!items.length) { el("historyList").innerHTML = `<div class="muted">пусто</div>`; return; }
  el("historyList").innerHTML = items.map((it, i) => `
    <div class="row-item" data-path="${esc(it.path)}" style="cursor:pointer">
      <div class="head"><span class="t">${i + 1}. ${esc(it.title)}</span>
        <span class="val muted" style="font-size:12px">${esc(it.source || "")}</span></div>
      <div class="d">${esc(it.added || "")}</div>
    </div>`).join("");
  el("historyList").querySelectorAll(".row-item").forEach(node => {
    node.addEventListener("click", async () => {
      const r2 = await api("/api/switch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: node.dataset.path })
      });
      if (r2.ok) location.reload();
    });
  });
});

el("btnReload").addEventListener("click", async () => {
  const r = await api("/api/reload", { method: "POST" });
  if (r.ok) { el("buildLine").textContent = r.title; location.reload(); }
});

async function refreshOverlayButtons() {
  const r = await api("/api/overlay/settings");
  if (!r.ok) return;
  el("btnOverlay").textContent = r.overlayEnabled ? "оверлей: вкл" : "оверлей: выкл";
  el("btnLock").textContent = r.overlayLocked ? "закреплён" : "перетаскивается";
}

el("btnOverlay").addEventListener("click", async () => {
  const cur = (await api("/api/overlay/settings")).overlayEnabled;
  await api("/api/overlay/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled: !cur })
  });
  refreshOverlayButtons();
});

el("btnLock").addEventListener("click", async () => {
  const cur = (await api("/api/overlay/settings")).overlayLocked;
  await api("/api/overlay/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ locked: !cur })
  });
  refreshOverlayButtons();
});

el("btnBases").addEventListener("click", async () => {
  el("btnBases").textContent = "собираю…";
  const r = await api("/api/rebuild", { method: "POST" });
  el("btnBases").textContent = "базы";
  alert(r.ok ? `баз: ${r.bases}, камней: ${r.gems}` : (r.error || "не вышло"));
});

el("btnLogClose").addEventListener("click", () => el("dlgLog").close());

el("btnLog").addEventListener("click", async () => {
  el("logText").textContent = "читаю…";
  el("dlgLog").showModal();
  const r = await api("/api/log");
  el("logText").textContent = r.text || "пусто";
});

// ---- сравнение двух предметов ----
async function readClipboardTo(id) {
  try {
    const text = await navigator.clipboard.readText();
    if (text) el(id).value = text;
  } catch {
    el("cmpStatus").textContent = "браузер не дал доступ к буферу — вставь вручную";
  }
}

el("btnComparePaste").addEventListener("click", () => readClipboardTo("cmpB"));

el("btnCompare").addEventListener("click", async () => {
  const a = el("cmpA").value.trim();
  const b = el("cmpB").value.trim();
  if (!a || !b) { el("cmpStatus").textContent = "нужны два предмета"; return; }
  el("cmpStatus").textContent = "считаю через PoB…";
  el("cmpResult").innerHTML = "";
  const r = await api("/api/compare-items", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ a, b })
  });
  if (!r.ok) { el("cmpStatus").textContent = r.error || "не получилось"; return; }
  el("cmpStatus").textContent = "";
  renderCompare(r);
});

function cmpCard(who, item, win) {
  const rarity = (item.rarity || "").toLowerCase();
  const mods = (item.mods || []).slice(0, 7).map(m => `<div>${esc(m)}</div>`).join("");
  return `<div class="cmp-card ${win ? "win" : ""}">
    <div class="who">${who}${win ? " · ВЫГОДНЕЕ" : ""}</div>
    <div class="nm rarity-${rarity}">${esc(item.name)}</div>
    <div class="bs">${esc(item.base)} · ${esc(item.slot)}</div>
    <div class="mods">${mods}</div>
  </div>`;
}

function renderCompare(r) {
  const winA = r.verdict === "a";
  const winB = r.verdict === "b";
  const rows = (r.diff || []).map(d => {
    const cls = d.delta > 0 ? "plus" : "minus";
    const sign = d.delta > 0 ? "+" : "";
    return `<tr><td>${esc(d.label)}</td>
      <td class="num">${d.a}</td>
      <td class="num">${d.b}</td>
      <td class="num ${cls}">${sign}${d.delta}</td></tr>`;
  }).join("");

  let pobHtml = "";
  if (r.pob) {
    const d = r.pob.dps, e = r.pob.ehp;
    pobHtml = `<h2>ЧТО СКАЖЕТ ДВИЖОК PoB</h2>
      <table class="diff-table">
        <tr><th>ПОКАЗАТЕЛЬ</th><th class="num">ПЕРВЫЙ</th><th class="num">ВТОРОЙ</th><th class="num">РАЗНИЦА</th></tr>
        <tr><td>Урон</td><td class="num">${fmtPct(d.aPct)}</td><td class="num">${fmtPct(d.bPct)}</td>
            <td class="num ${d.bPct > d.aPct ? "plus" : "minus"}">${fmtPct(d.bPct - d.aPct)}</td></tr>
        <tr><td>Живучесть (EHP)</td><td class="num">${fmtPct(e.aPct)}</td><td class="num">${fmtPct(e.bPct)}</td>
            <td class="num ${e.bPct > e.aPct ? "plus" : "minus"}">${fmtPct(e.bPct - e.aPct)}</td></tr>
      </table>
      <div class="muted" style="margin-top:6px;font-size:12px">проценты — прирост к текущему билду, слот ${esc(r.pob.slot)}</div>`;
  }

  const verdictText = r.verdict === "a" ? `Выгоднее <b>${esc(r.a.name)}</b>`
    : r.verdict === "b" ? `Выгоднее <b>${esc(r.b.name)}</b>`
      : "Предметы <b>почти равны</b>";

  el("cmpResult").innerHTML = `
    <div class="verdict-line">${verdictText}</div>
    <div class="cmp-cards">
      ${cmpCard("ПЕРВЫЙ", r.a, winA)}
      ${cmpCard("ВТОРОЙ", r.b, winB)}
    </div>
    <h2>РАЗНИЦА ПО ЦИФРАМ</h2>
    <table class="diff-table">
      <tr><th>СВОЙСТВО</th><th class="num">ПЕРВЫЙ</th><th class="num">ВТОРОЙ</th><th class="num">Δ</th></tr>
      ${rows || `<tr><td colspan="4" class="muted">одинаковые свойства</td></tr>`}
    </table>
    ${pobHtml}
    <h2>СОВЕТ</h2>
    <div class="advice">${(r.advice || []).map(a => `<div>${esc(a)}</div>`).join("")}</div>`;
}

function fmtPct(v) {
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(1)}%`;
}

// демонстрация сравнения: /?demo=compare
if (location.search.includes("demo=compare")) {
  el("cmpA").value = `Rarity: RARE
Ember Coil
Prismatic Ring
--------
+45 to maximum Life
+35% to Fire Resistance
+30% to Lightning Resistance`;
  el("cmpB").value = `Rarity: RARE
Gifts from Above
Prismatic Ring
--------
+20 to maximum Life
+40% to Cold Resistance
+50 to maximum Mana`;
  setTimeout(() => el("btnCompare").click(), 600);
}

if (location.search.includes("demo=steps")) { setTimeout(() => el("btnSteps").click(), 800); }

if (location.search.includes("demo=cards")) {
  setTimeout(() => {
    el("economy").innerHTML = advisorCards([
      { place: 1, slot: "кольцо 1", mod: "+25% к скорости каста", dps_gain: 20.83,
        ehp_gain: 0, price: "0.8 divine", price_divine: 0.8, dps_per_divine: 26.04,
        trade_url: "https://www.pathofexile.com/trade2/search/poe2/x" },
      { place: 2, slot: "амулет", mod: "+40% к урону молнии", dps_gain: 7.17,
        ehp_gain: 1.2, price: null, price_divine: null, dps_per_divine: null,
        trade_url: null },
    ], [{ kind: "support", label: "Spell Cascade → Concentrated Area", dps: 85.72 }]);
  }, 700);
}

if (location.search.includes("demo=moves")) {
  setTimeout(() => el("btnMoves").click(), 800);
}

// ---- настройки ----
async function openSettings() {
  const r = await api("/api/settings");
  el("setPobPath").value = r.pobPath || r.effectivePob || "";
  el("setLeague").value = r.league || "";
  el("setDivineRate").value = r.divineRate || "";
  el("setPobHint").textContent = r.pobAvailable
    ? `PoB работает: ${r.effectivePob}`
    : `PoB не найден${r.pobError ? ": " + r.pobError : ""} — укажи папку вручную`;
  el("setStatus").textContent = "";
  el("dlgSettings").showModal();
}

el("btnSettings").addEventListener("click", openSettings);
el("btnSettingsClose").addEventListener("click", () => el("dlgSettings").close());
el("btnSettingsSave").addEventListener("click", async () => {
  const r = await api("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      pobPath: el("setPobPath").value.trim() || "",
      league: el("setLeague").value.trim() || "",
      divineRate: parseFloat(el("setDivineRate").value) || 0
    })
  });
  if (!r.ok) { el("setStatus").textContent = "не сохранилось"; return; }
  el("setStatus").textContent = r.restart ? "сохранено, нужен перезапуск" : "сохранено";
});

// ---- первый запуск ----
async function maybeWelcome() {
  const b = await api("/api/build");
  if (b.ok) return;
  el("dlgWelcome").showModal();
}

el("btnWelcomeSkip").addEventListener("click", () => el("dlgWelcome").close());
el("btnWelcomeOk").addEventListener("click", async () => {
  const code = el("welcomeCode").value.trim();
  if (!code) { el("welcomeStatus").textContent = "вставь код"; return; }
  el("welcomeStatus").textContent = "загружаю…";
  const r = await api("/api/import", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code })
  });
  if (!r.ok) { el("welcomeStatus").textContent = r.error || "не получилось"; return; }
  location.reload();
});
if (location.search.includes("demo=cmpbuilds")) {
  renderCompareBuilds({
    my: {dps: 18736, ehp: 5212, life: 1407, es: 1453, fire: 71, cold: 62, light: 37, chaos: 45},
    reference: {dps: 42046, ehp: 5800, life: 1600, es: 1700, fire: 75, cold: 75, light: 75, chaos: 45},
    delta_pct: {dps: 24.4, ehp: 11.3, life: 13.7, es: 17.0, fire: 5.6, cold: 21.0, light: 102.7, chaos: 0},
    top_priority: {key: "weapon_1", label: "Weapon 1", dps_delta_pct: 32.4},
    isolated_breakdown: [
      {key: "weapon_1", label: "Weapon 1", available: true, dps: {delta_pct: 32.4}, ehp: {delta_pct: 1.7}},
      {key: "supports", label: "Support Gems", available: true, dps: {delta_pct: 18.1}, ehp: {delta_pct: 0.4}},
      {key: "tree", label: "Passive Tree", available: true, dps: {delta_pct: 11.5}, ehp: {delta_pct: 3.8}},
      {key: "ring_1", label: "Ring 1", available: true, dps: {delta_pct: 9.2}, ehp: {delta_pct: 2.1}},
      {key: "amulet", label: "Amulet", available: true, dps: {delta_pct: -4.2}, ehp: {delta_pct: 0.0}}
    ],
    skipped: [{key: "weapon_2", label: "Weapon 2", reason: "В эталонном билде слот отсутствует"}]
  });
}
