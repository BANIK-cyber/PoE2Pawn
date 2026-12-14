import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadItem(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const item = await import("../ui-web/js/item.js");
  return { page, item };
}

describe("item.js: refreshApplied", () => {
  it("given count > 0 без items then показывает бейдж с пустой подсказкой", async () => {
    // when
    const { page, item } = await loadItem({
      handlers: { "GET /api/applied": { ok: true, count: 2 } },
    });
    await item.refreshApplied();

    // then
    const badge = page.byId("appliedBadge");
    expect(badge.classList.contains("hidden")).toBe(false);
    expect(badge.textContent).toBe("виртуально надето: 2 ✕");
    expect(badge.title).toBe("");
  });

  it("given setupItem then «Проверить» без текста не шлёт запрос", async () => {
    // when
    const { page, item } = await loadItem({
      handlers: { "POST /api/item": { ok: true } },
    });
    item.setupItem();
    page.byId("itemText").value = "   ";
    await page.click("btnCheck");

    // then
    expect(page.byId("itemStatus").textContent).toBe("вставь текст предмета");
    expect(page.requests).toHaveLength(0);
  });
});
