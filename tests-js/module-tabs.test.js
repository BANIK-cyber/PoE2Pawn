import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

const LAZY_HANDLERS = {
  "GET /api/analyze": { ok: true, survival: [], damage: [] },
  "GET /api/plan": { ok: true, plan: [] },
  "GET /api/dev": { ok: true, rows: [] },
};

async function loadTabs(options = {}) {
  const page = createPage({ handlers: LAZY_HANDLERS, ...options });
  vi.resetModules();
  const tabs = await import("../ui-web/js/tabs.js");
  const { state } = await import("../ui-web/js/state.js");
  return { page, tabs, state };
}

describe("tabs.js", () => {
  it("given известная вкладка then activateTab нажимает её кнопку, неизвестная ничего не делает", async () => {
    // when
    const { page, tabs } = await loadTabs();
    const planButton = page.document.querySelector('nav button[data-tab="plan"]');
    const onClick = vi.fn();
    planButton.addEventListener("click", onClick);
    tabs.activateTab("plan");
    tabs.activateTab("unknown");

    // then
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("given клик по вкладке then подсвечивает кнопку и панель, меняет hash", async () => {
    // when
    const { page, tabs } = await loadTabs();
    tabs.setupTabs();
    await page.click(page.document.querySelector('nav button[data-tab="build"]'));

    // then
    expect(page.document.querySelector('nav button[data-tab="build"]').classList.contains("active"))
      .toBe(true);
    expect(page.byId("tab-build").classList.contains("active")).toBe(true);
    expect(page.location.hash).toBe("#build");
    expect(page.requests).toHaveLength(0);
  });

  it.each([
    ["analysis", "/api/analyze", "analysisLoaded"],
    ["plan", "/api/plan", "planLoaded"],
    ["dev", "/api/dev", "devLoaded"],
  ])("given ленивая вкладка %s then загружает её один раз и ставит флаг", async (tab, url, flag) => {
    // when
    const { page, tabs, state } = await loadTabs();
    tabs.setupTabs();
    const button = page.document.querySelector(`nav button[data-tab="${tab}"]`);
    await page.click(button);
    await page.click(button);

    // then
    expect(state[flag]).toBe(true);
    expect(page.requests.filter((request) => request.url === url)).toHaveLength(1);
  });

  it("given hashchange then включает вкладку из нового hash, неизвестный hash ничего не меняет", async () => {
    // when
    const { page, tabs } = await loadTabs();
    tabs.setupTabs();
    page.location.hash = "#compare";
    page.window.dispatchEvent(new page.window.Event("hashchange"));

    // then
    expect(page.document.querySelector('nav button[data-tab="compare"]').classList.contains("active"))
      .toBe(true);

    // when
    page.location.hash = "#unknown";
    page.window.dispatchEvent(new page.window.Event("hashchange"));

    // then
    expect(page.document.querySelector('nav button.active').dataset.tab).toBe("compare");
  });

  it("given клик мимо кнопки вкладки then hash и активная вкладка не меняются", async () => {
    // when
    const { page, tabs } = await loadTabs();
    tabs.setupTabs();
    await page.click(page.byId("tabs"));

    // then
    expect(page.document.querySelector('nav button.active').dataset.tab).toBe("build");
    expect(page.location.hash).toBe("");
  });
});
