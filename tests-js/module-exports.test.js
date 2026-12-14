import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

// Контракт экспортов ui-web/js/*.js из брифа П28Т. Каждый загрузчик записан
// статически: Vite видит строку импорта, а модуль исполняется уже после
// подстановки window/document/location/navigator/fetch в createPage().
const MODULES = {
  api: {
    load: () => import("../ui-web/js/api.js"),
    exports: ["api"],
  },
  ui: {
    load: () => import("../ui-web/js/ui.js"),
    exports: ["el", "esc", "card", "rowItem", "priceBadge", "fmtPct"],
  },
  state: {
    load: () => import("../ui-web/js/state.js"),
    exports: ["state"],
  },
  browser: {
    load: () => import("../ui-web/js/browser.js"),
    exports: ["reloadPage", "readClipboardText", "setHash", "getHash", "getSearch", "later"],
  },
  tabs: {
    load: () => import("../ui-web/js/tabs.js"),
    exports: ["activateTab", "setupTabs"],
  },
  build: {
    load: () => import("../ui-web/js/build.js"),
    exports: ["loadBuild", "renderGear", "loadDoctor", "renderDoctor", "updateStatus", "setupBuild"],
  },
  analysis: {
    load: () => import("../ui-web/js/analysis.js"),
    exports: ["loadAnalysis", "setupAnalysis"],
  },
  dev: {
    load: () => import("../ui-web/js/dev.js"),
    exports: [
      "loadDev", "renderDev", "loadTree", "runWhatif", "renderWhatif",
      "changesFromButton", "advisorCards", "renderSummary", "setupDev",
    ],
  },
  plan: {
    load: () => import("../ui-web/js/plan.js"),
    exports: ["loadPlan", "renderPlan", "setupPlan"],
  },
  prices: {
    load: () => import("../ui-web/js/prices.js"),
    exports: ["loadPrices"],
  },
  ref: {
    load: () => import("../ui-web/js/ref.js"),
    exports: ["renderCompareBuilds", "loadReference", "setupRef"],
  },
  compare: {
    load: () => import("../ui-web/js/compare.js"),
    exports: ["renderCompare", "setupCompare"],
  },
  item: {
    load: () => import("../ui-web/js/item.js"),
    exports: ["checkItem", "refreshApplied", "setupItem"],
  },
  dialogs: {
    load: () => import("../ui-web/js/dialogs.js"),
    exports: ["openSettings", "maybeWelcome", "setupDialogs"],
  },
  overlay: {
    load: () => import("../ui-web/js/overlay.js"),
    exports: ["refreshOverlayButtons", "setupOverlay"],
  },
  demo: {
    load: () => import("../ui-web/js/demo.js"),
    exports: ["setupDemos"],
  },
};

describe("модули ui-web/js", () => {
  it.each(Object.keys(MODULES))("given модуль %s then экспорты совпадают с контрактом", async (name) => {
    createPage();
    vi.resetModules();

    // when
    const module = await MODULES[name].load();

    // then
    expect(Object.keys(module).sort()).toEqual([...MODULES[name].exports].sort());
  });
});
