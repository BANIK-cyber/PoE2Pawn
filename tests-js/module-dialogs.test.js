import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadDialogs(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const dialogs = await import("../ui-web/js/dialogs.js");
  return { page, dialogs };
}

describe("dialogs.js: история билдов", () => {
  it("given запись без source и added then рисует пустые подписи", async () => {
    // when
    const { page, dialogs } = await loadDialogs({
      handlers: { "GET /api/history": { items: [{ path: "/p1", title: "T" }] } },
    });
    dialogs.setupDialogs();
    await page.click("btnHistory");

    // then
    const row = page.byId("historyList").querySelector(".row-item");
    expect(row.dataset.path).toBe("/p1");
    expect(row.querySelector(".t").textContent).toBe("1. T");
    expect(row.querySelector(".val").textContent).toBe("");
    expect(row.querySelector(".d").textContent).toBe("");
  });

  it("given ответ без items then пишет «пусто»", async () => {
    // when
    const { page, dialogs } = await loadDialogs({
      handlers: { "GET /api/history": {} },
    });
    dialogs.setupDialogs();
    await page.click("btnHistory");

    // then
    expect(page.byId("historyList").textContent.trim()).toBe("пусто");
  });
});
