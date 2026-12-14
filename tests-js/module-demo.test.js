import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadDemo(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const demo = await import("../ui-web/js/demo.js");
  return { page, demo };
}

describe("demo.js", () => {
  it("given ?demo=compare then сразу заполняет поля и через 600 мс нажимает «Сравнить»", async () => {
    // when
    const { page, demo } = await loadDemo({
      search: "?demo=compare",
      handlers: {
        "POST /api/compare-items": {
          ok: true,
          verdict: "a",
          a: { name: "A", base: "BaseA", slot: "Ring", rarity: "", mods: [] },
          b: { name: "B", base: "BaseB", slot: "Ring", rarity: "", mods: [] },
          diff: [],
          pob: null,
          advice: [],
        },
      },
    });
    const compare = await import("../ui-web/js/compare.js");
    compare.setupCompare();
    demo.setupDemos();

    // then: поля заполнены, запроса ещё нет
    expect(page.byId("cmpA").value).toContain("Ember Coil");
    expect(page.byId("cmpB").value).toContain("Gifts from Above");
    await page.advance(599);
    expect(page.requests.filter((request) => request.url === "/api/compare-items")).toHaveLength(0);
    await page.advance(1);
    await page.advance(0);
    expect(page.requests.filter((request) => request.url === "/api/compare-items")).toHaveLength(1);
  });

  it("given ?demo=cards then через 700 мс рисует карточки без запросов", async () => {
    // when
    const { page, demo } = await loadDemo({ search: "?demo=cards" });
    demo.setupDemos();
    await page.advance(699);
    expect(page.byId("economy").querySelectorAll(".adv-card")).toHaveLength(0);
    await page.advance(1);
    await page.advance(0);

    // then
    expect(page.byId("economy").querySelectorAll(".adv-card")).toHaveLength(3);
    expect(page.requests).toHaveLength(0);
  });
});
