import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadRef(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const ref = await import("../ui-web/js/ref.js");
  return { page, ref };
}

describe("ref.js", () => {
  it("given пустой ответ сравнения then рисует «DPS не определено» и отсутствие факторов", async () => {
    // when
    const { page, ref } = await loadRef();
    ref.renderCompareBuilds({});

    // then
    expect(page.byId("refResult").querySelector(".cmp-headline").textContent)
      .toBe("DPS не определено");
    expect(page.byId("refResult").querySelectorAll("tr")).toHaveLength(9);
    expect(page.byId("refBreakdown").textContent).toContain("факторов с приростом нет");
    expect(page.byId("refBreakdown").querySelector(".cmp-top").textContent)
      .toBe("Главного отрыва нет: ни один фактор эталона не даёт прироста");
    expect(page.byId("refBreakdown").querySelector(".cmp-skip")).toBeNull();
    expect(page.byId("refBreakdown").textContent).not.toContain("не дают прироста");
  });

  it("given setupRef then «Сравнить» шлёт код эталона в /api/compare", async () => {
    // when
    const { page, ref } = await loadRef({
      handlers: {
        "POST /api/compare": {
          ok: true,
          my: {},
          reference: {},
          delta_pct: {},
          isolated_breakdown: [],
          skipped: [],
        },
      },
    });
    page.byId("refText").value = " eJabc ";
    ref.setupRef();
    await page.click("btnRef");

    // then
    expect(page.byId("refStatus").textContent).toBe("сравнение готово");
    const request = page.requests.find((item) => item.url === "/api/compare");
    expect(request.body).toEqual({ ref_code: "eJabc" });
  });
});
