import { describe, expect, it } from "vitest";
import { createApp } from "./helpers/harness.js";

const lazyHandlers = {
  "GET /api/analyze": { ok: true, survival: [], damage: [] },
  "GET /api/plan": { ok: true, plan: [] },
  "GET /api/dev": { ok: true, rows: [] },
};

const TABS = ["build", "analysis", "dev", "plan", "ref", "compare", "item"];

describe("вкладки", () => {
  it.each(TABS)("given клик по вкладке %s then активны её кнопка и панель, hash обновлён", async (tab) => {
    const app = await createApp({ handlers: lazyHandlers });

    // when
    await app.click(app.document.querySelector(`nav button[data-tab="${tab}"]`));

    // then
    const buttons = [...app.document.querySelectorAll("nav button[data-tab]")];
    expect(buttons.filter((b) => b.classList.contains("active")).map((b) => b.dataset.tab))
      .toEqual([tab]);
    const panels = [...app.document.querySelectorAll(".tab")];
    expect(panels.filter((p) => p.classList.contains("active")).map((p) => p.id))
      .toEqual([`tab-${tab}`]);
    expect(app.location.hash).toBe(`#${tab}`);
  });

  it("given пустая вкладка analysis then загрузка идёт один раз, повторный клик не шлёт запрос", async () => {
    const app = await createApp({ handlers: lazyHandlers });

    // when
    await app.click(app.document.querySelector('nav button[data-tab="analysis"]'));
    await app.click(app.document.querySelector('nav button[data-tab="build"]'));
    await app.click(app.document.querySelector('nav button[data-tab="analysis"]'));

    // then
    expect(app.window.__analysisLoaded).toBe(true);
    expect(app.requests.filter((r) => r.url === "/api/analyze")).toHaveLength(1);
  });

  it("given пустая вкладка plan then загрузка идёт один раз", async () => {
    const app = await createApp({ handlers: lazyHandlers });

    // when
    await app.click(app.document.querySelector('nav button[data-tab="plan"]'));
    await app.click(app.document.querySelector('nav button[data-tab="plan"]'));

    // then
    expect(app.window.__planLoaded).toBe(true);
    expect(app.requests.filter((r) => r.url === "/api/plan")).toHaveLength(1);
  });

  it("given пустая вкладка dev then загрузка идёт один раз", async () => {
    const app = await createApp({ handlers: lazyHandlers });

    // when
    await app.click(app.document.querySelector('nav button[data-tab="dev"]'));
    await app.click(app.document.querySelector('nav button[data-tab="dev"]'));

    // then
    expect(app.window.__devLoaded).toBe(true);
    expect(app.requests.filter((r) => r.url === "/api/dev")).toHaveLength(1);
  });

  it("given hash в адресе then при открытии включается эта вкладка", async () => {
    // when
    const app = await createApp({ hash: "#item" });

    // then
    expect(app.document.querySelector('nav button[data-tab="item"]').classList.contains("active")).toBe(true);
    expect(app.byId("tab-item").classList.contains("active")).toBe(true);
  });

  it("given hashchange then активируется вкладка из нового hash", async () => {
    const app = await createApp();

    // when
    app.location.hash = "#compare";
    app.window.dispatchEvent(new app.window.Event("hashchange"));

    // then
    expect(app.document.querySelector('nav button[data-tab="compare"]').classList.contains("active")).toBe(true);
    expect(app.byId("tab-compare").classList.contains("active")).toBe(true);
  });

  it("given неизвестный hash then активная вкладка не меняется", async () => {
    const app = await createApp();

    // when
    app.location.hash = "#unknown";
    app.window.dispatchEvent(new app.window.Event("hashchange"));

    // then
    expect(app.document.querySelector('nav button[data-tab="build"]').classList.contains("active")).toBe(true);
    expect(app.byId("tab-build").classList.contains("active")).toBe(true);
    expect(app.location.hash).toBe("#unknown");
  });

  it("given клик мимо кнопки вкладки then ничего не происходит", async () => {
    const app = await createApp();
    const before = app.document.querySelector("nav button.active").dataset.tab;

    // when
    app.byId("tabs").dispatchEvent(new app.window.MouseEvent("click", { bubbles: true }));

    // then
    expect(app.document.querySelector("nav button.active").dataset.tab).toBe(before);
    expect(app.location.hash).toBe("");
  });
});
