import { el } from "./js/ui.js";
import { getHash } from "./js/browser.js";
import { activateTab, setupTabs } from "./js/tabs.js";
import { loadBuild, loadDoctor, setupBuild } from "./js/build.js";
import { setupAnalysis } from "./js/analysis.js";
import { setupDev } from "./js/dev.js";
import { setupPlan } from "./js/plan.js";
import { setupRef } from "./js/ref.js";
import { setupCompare } from "./js/compare.js";
import { refreshApplied, setupItem } from "./js/item.js";
import { maybeWelcome, setupDialogs } from "./js/dialogs.js";
import { refreshOverlayButtons, setupOverlay } from "./js/overlay.js";
import { setupDemos } from "./js/demo.js";

setupTabs();
setupBuild();
setupAnalysis();
setupDev();
setupPlan();
setupRef();
setupCompare();
setupItem();
setupDialogs();
setupOverlay();

loadBuild().then(() => {
  refreshApplied();
  refreshOverlayButtons();
  maybeWelcome();
  loadDoctor(false);
  const tab = getHash().slice(1);
  if (tab && tab !== "build") activateTab(tab);
}).catch(err => { el("buildLine").textContent = "API не отвечает: " + err.message; });

setupDemos();
