import { el } from "./ui.js";
import { state } from "./state.js";
import { getHash, setHash } from "./browser.js";
import { loadAnalysis } from "./analysis.js";
import { loadPlan } from "./plan.js";
import { loadDev } from "./dev.js";

export function activateTab(tab) {
  const btn = document.querySelector(`nav button[data-tab="${tab}"]`);
  if (!btn) return;
  btn.click();
}

export function setupTabs() {
  el("tabs").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-tab]");
    if (!btn) return;
    const tab = btn.dataset.tab;
    document.querySelectorAll("nav button").forEach(b => b.classList.toggle("active", b === btn));
    document.querySelectorAll(".tab").forEach(s => s.classList.toggle("active", s.id === `tab-${tab}`));
    setHash(tab);
    if (tab === "analysis" && !state.analysisLoaded) { state.analysisLoaded = true; loadAnalysis(); }
    if (tab === "plan" && !state.planLoaded) { state.planLoaded = true; loadPlan(); }
    if (tab === "dev" && !state.devLoaded) { state.devLoaded = true; loadDev(); }
  });

  window.addEventListener("hashchange", () => activateTab(getHash().slice(1)));
}
