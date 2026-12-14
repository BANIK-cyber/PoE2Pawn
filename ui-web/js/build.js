import { api } from "./api.js";
import { el, esc, card, rowItem } from "./ui.js";
import { changesFromButton, runWhatif } from "./dev.js";

export async function loadBuild() {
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

export function renderGear(build, advice) {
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

export function updateStatus(a) {
  const left = el("statusLeft"), right = el("statusRight");
  if (left) left.textContent = el("buildLine").textContent;
  if (right) {
    const probs = (a.problems || []).length;
    right.textContent = `жизнь ${Math.round(a.life)} · ES ${Math.round(a.es)} · проблем ${probs}`;
  }
}

// ---- Build Doctor ----
export async function loadDoctor(deep) {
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

export function renderDoctor(r) {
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

export function setupBuild() {
  el("btnDoctor").addEventListener("click", () => loadDoctor(true));

  el("doctorBody").addEventListener("click", (e) => {
    const btn = e.target.closest('button[data-wi="doc"]');
    if (!btn) return;
    const changes = changesFromButton(btn);
    if (!changes.length) { el("doctorWhatif").innerHTML = `<div class="muted">не понял изменение</div>`; return; }
    runWhatif(changes, "doctorWhatif");
  });
}
