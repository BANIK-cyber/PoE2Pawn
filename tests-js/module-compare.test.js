import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadCompare(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const compare = await import("../ui-web/js/compare.js");
  return { page, compare };
}

describe("compare.js: renderCompare", () => {
  it("given пустые предметы и нет diff, pob, advice then рисует равные предметы с заглушками", async () => {
    // when
    const { page, compare } = await loadCompare();
    compare.renderCompare({ a: {}, b: {} });

    // then
    const result = page.byId("cmpResult");
    expect(result.querySelector(".verdict-line").textContent).toBe("Предметы почти равны");
    expect(result.querySelectorAll(".cmp-card")).toHaveLength(2);
    expect(result.querySelectorAll(".mods div")).toHaveLength(0);
    expect(result.textContent).toContain("одинаковые свойства");
    expect(result.textContent).not.toContain("ЧТО СКАЖЕТ ДВИЖОК PoB");
    expect(result.querySelector(".advice").children).toHaveLength(0);
  });

  it("given PoB с падением показателей then разницы красные, а не зелёные", async () => {
    // when
    const { page, compare } = await loadCompare();
    compare.renderCompare({
      verdict: "a",
      a: { name: "A", base: "BaseA", slot: "Ring", rarity: "Rare", mods: [] },
      b: { name: "B", base: "BaseB", slot: "Ring", rarity: "Unique", mods: [] },
      diff: [],
      pob: {
        slot: "Ring 1",
        dps: { aPct: 5, bPct: 2 },
        ehp: { aPct: 3, bPct: 2 },
      },
      advice: [],
    });

    // then
    const tables = page.byId("cmpResult").querySelectorAll("table");
    const pobRows = [...tables[1].querySelectorAll("tr")].slice(1);
    expect(pobRows).toHaveLength(2);
    expect(pobRows[0].querySelectorAll("td")[3].textContent).toBe("-3.0%");
    expect(pobRows[0].querySelectorAll("td")[3].classList.contains("minus")).toBe(true);
    expect(pobRows[1].querySelectorAll("td")[3].textContent).toBe("-1.0%");
    expect(pobRows[1].querySelectorAll("td")[3].classList.contains("minus")).toBe(true);
  });
});
