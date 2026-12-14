import { api } from "./api.js";
import { el, esc } from "./ui.js";
import { state } from "./state.js";
import { reloadPage } from "./browser.js";

// Строка авто-курса в настройках. Ручной курс приоритетнее, поэтому его источник
// (manual) и время обновления приходят с сервера вместе со значением.
async function showRatesHint() {
  const r = await api("/api/rates");
  el("setRatesHint").textContent = r.ok && r.rate > 0
    ? `Авто-курс: ${r.rate} (источник: ${r.source}, обновлён: ${r.updatedAt || "—"})`
    : "Авто-курс: нет данных (источник: unavailable)";
}

export async function openSettings() {
  const r = await api("/api/settings");
  el("setPobPath").value = r.pobPath || r.effectivePob || "";
  el("setLeague").value = r.league || "";
  el("setDivineRate").value = r.divineRate || "";
  el("setPobHint").textContent = r.pobAvailable
    ? `PoB работает: ${r.effectivePob}`
    : `PoB не найден${r.pobError ? ": " + r.pobError : ""} — укажи папку вручную`;
  el("setStatus").textContent = "";
  el("dlgSettings").showModal();
  await showRatesHint();
}

export async function maybeWelcome() {
  const b = await api("/api/build");
  if (b.ok) return;
  el("dlgWelcome").showModal();
}

export function setupDialogs() {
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
    state.analysisLoaded = false;
    state.planLoaded = false;
    state.devLoaded = false;
    reloadPage();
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
        if (r2.ok) reloadPage();
      });
    });
  });

  el("btnReload").addEventListener("click", async () => {
    const r = await api("/api/reload", { method: "POST" });
    if (r.ok) { el("buildLine").textContent = r.title; reloadPage(); }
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

  // ---- настройки ----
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
    await showRatesHint();
  });

  // ---- первый запуск ----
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
    reloadPage();
  });
}
