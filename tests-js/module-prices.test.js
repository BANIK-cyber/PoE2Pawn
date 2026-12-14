import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadPricesModule(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const { state } = await import("../ui-web/js/state.js");
  const { loadPrices } = await import("../ui-web/js/prices.js");
  return { page, state, loadPrices };
}

describe("prices.js: нет данных для цен", () => {
  it("given строк плана и развития нет then возвращает false и не шлёт запрос", async () => {
    // when
    const { page, state, loadPrices } = await loadPricesModule();
    state.planRows = undefined;
    state.devRows = undefined;

    // then
    await expect(loadPrices("plan")).resolves.toBe(false);
    await expect(loadPrices("dev")).resolves.toBe(false);
    expect(page.requests).toHaveLength(0);
    expect(page.byId("planStatus").textContent).toBe("");
    expect(page.byId("devStatus").textContent).toBe("");
  });

  it("given строки без cat или stats then возвращает false и не меняет статус", async () => {
    // when
    const { page, state, loadPrices } = await loadPricesModule();
    state.planRows = [
      { slot: "a", target: "b", cat: null, stats: [{ text: "x" }] },
      { slot: "a", target: "b", cat: "c", stats: [] },
      { slot: "a", target: "b", cat: "c" },
    ];
    state.devRows = [
      { label: "A", stat: "", cat: "c" },
      { label: "B", stat: "x", cat: "" },
    ];
    page.byId("planStatus").textContent = "старое";
    page.byId("devStatus").textContent = "старое";

    // then
    await expect(loadPrices("plan")).resolves.toBe(false);
    await expect(loadPrices("dev")).resolves.toBe(false);
    expect(page.requests).toHaveLength(0);
    expect(page.byId("planStatus").textContent).toBe("старое");
    expect(page.byId("devStatus").textContent).toBe("старое");
  });
});

describe("prices.js: план", () => {
  it("given валидные строки then шлёт POST, возвращает true, пишет цены и не рендерит план", async () => {
    // when
    const { page, state, loadPrices } = await loadPricesModule({
      handlers: {
        "POST /api/prices": {
          ok: true,
          prices: { "weapon_1|Цель": { amount: "1 Divine", currency: "divine" } },
        },
      },
    });
    state.planRows = [
      {
        slot: "weapon_1", target: "Цель", effect: "+10%", why: "Потому",
        cat: "damage", stats: [{ text: "+life", min: 1 }],
      },
      { slot: "x", target: "y", cat: null, stats: [{ text: "x" }] },
    ];
    page.byId("plan").innerHTML = "старое";
    const result = await loadPrices("plan");

    // then
    expect(result).toBe(true);
    const request = page.requests.find((item) => item.url === "/api/prices");
    expect(request.method).toBe("POST");
    expect(request.body).toEqual({
      rows: [{ key: "weapon_1|Цель", cat: "damage", stats: [{ text: "+life", min: 1 }] }],
    });
    expect(page.byId("planStatus").textContent).toBe("готово");
    expect(state.planPrices).toEqual({
      "weapon_1|Цель": { amount: "1 Divine", currency: "divine" },
    });
    expect(page.byId("plan").innerHTML).toBe("старое");
  });

  it("given /api/prices не ok then возвращает false и не записывает цены", async () => {
    // when
    const { page, state, loadPrices } = await loadPricesModule({
      handlers: { "POST /api/prices": { ok: false } },
    });
    state.planRows = [
      { slot: "a", target: "b", effect: "+1%", why: "w", cat: "c", stats: [{ text: "x" }] },
    ];
    page.byId("plan").innerHTML = "старое";
    const result = await loadPrices("plan");

    // then
    expect(result).toBe(false);
    expect(page.byId("planStatus").textContent).toBe("не получилось");
    expect(state.planPrices).toBeUndefined();
    expect(page.byId("plan").innerHTML).toBe("старое");
  });
});

describe("prices.js: развитие", () => {
  it("given валидные строки then шлёт POST, возвращает true, пишет цены и не рендерит развитие", async () => {
    // when
    const { page, state, loadPrices } = await loadPricesModule({
      handlers: {
        "POST /api/prices": {
          ok: true,
          prices: { "dev|L1": { amount: "1 chaos", currency: "chaos" } },
        },
      },
    });
    state.devRows = [
      { label: "L1", stat: "+life", cat: "life", min: 1, kind: "mod", dps: 2 },
      { label: "B", stat: "", cat: "life", min: 2 },
      { label: "C", stat: "+x", cat: "", min: 3 },
    ];
    page.byId("dev").innerHTML = "старое";
    const result = await loadPrices("dev");

    // then
    expect(result).toBe(true);
    const request = page.requests.find((item) => item.url === "/api/prices");
    expect(request.body).toEqual({
      rows: [{ key: "dev|L1", cat: "life", stats: [{ text: "+life", min: 1 }] }],
    });
    expect(page.byId("devStatus").textContent).toBe("готово");
    expect(state.devPrices).toEqual({
      "dev|L1": { amount: "1 chaos", currency: "chaos" },
    });
    expect(page.byId("dev").innerHTML).toBe("старое");
  });

  it("given /api/prices не ok then возвращает false и не записывает цены", async () => {
    // when
    const { page, state, loadPrices } = await loadPricesModule({
      handlers: { "POST /api/prices": { ok: false } },
    });
    state.devRows = [
      { label: "L1", stat: "+life", cat: "life", min: 1 },
    ];
    page.byId("dev").innerHTML = "старое";
    const result = await loadPrices("dev");

    // then
    expect(result).toBe(false);
    expect(page.byId("devStatus").textContent).toBe("не получилось");
    expect(state.devPrices).toBeUndefined();
    expect(page.byId("dev").innerHTML).toBe("старое");
  });
});

describe("prices.js: ошибка сети", () => {
  it("given fetch отклонён then возвращает false и не падает", async () => {
    // when
    const { page, state, loadPrices } = await loadPricesModule({
      handlers: {
        "POST /api/prices": () => {
          throw new Error("сеть недоступна");
        },
      },
    });
    state.planRows = [{ slot: "a", target: "b", cat: "c", stats: [{ text: "x" }] }];

    // then
    await expect(loadPrices("plan")).resolves.toBe(false);
    expect(page.byId("planStatus").textContent).toContain("считаю цены");
  });
});
