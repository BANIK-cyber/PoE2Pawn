import { api } from "./api.js";
import { el, esc, fmtPct } from "./ui.js";
import { readClipboardText } from "./browser.js";

async function readClipboardTo(id) {
  try {
    const text = await readClipboardText();
    if (text) el(id).value = text;
  } catch {
    el("cmpStatus").textContent = "браузер не дал доступ к буферу — вставь вручную";
  }
}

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

export function renderCompare(r) {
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

export function setupCompare() {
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
}
