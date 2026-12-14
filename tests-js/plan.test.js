import { describe, expect, it } from "vitest";
import { createApp, flushPromises } from "./helpers/harness.js";

const PLAN_ROWS = [
  {
    slot: "weapon_1",
    target: "Цель",
    effect: "+10%",
    why: "Потому",
    trade_url: "https://trade/?a=1&b=2",
  },
  {
    slot: "ring_1",
    target: "Цель2",
    effect: "+5%",
    why: "Потому2",
  },
];

describe("ПЛАН ЗАКУПКИ", () => {
  it("given клик по вкладке plan then рисует строки плана со ссылкой на Trade и заглушкой", async () => {
    let resolvePlan;
    const app = await createApp({
      handlers: {
        "GET /api/plan": () => new Promise((resolve) => {
          resolvePlan = resolve;
        }),
      },
    });

    // when
    await app.click(app.document.querySelector('nav button[data-tab="plan"]'));
    expect(app.requests.filter((r) => r.url === "/api/plan")).toHaveLength(1);

    resolvePlan({ ok: true, plan: PLAN_ROWS });
    await flushPromises();

    // then
    expect(app.window.__planRows).toEqual(PLAN_ROWS);
    const rows = [...app.byId("plan").querySelectorAll(".row-item")];
    expect(rows).toHaveLength(2);
    expect(rows[0].querySelector(".t").textContent).toBe("1. weapon_1");
    expect(rows[0].querySelector(".val").textContent).toContain("+10%");
    expect(rows[0].querySelectorAll(".d")[0].textContent).toBe("Цель");
    const link = rows[0].querySelector("a.trade-link");
    expect(link.textContent).toBe("Найти на Trade");
    expect(link.getAttribute("href")).toBe("https://trade/?a=1&b=2");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toBe("noopener");

    expect(rows[1].querySelector(".t").textContent).toBe("2. ring_1");
    expect(rows[1].querySelector(".adv-off").textContent).toBe("[ Trade недоступен ]");
    expect(rows[1].querySelector("a")).toBeNull();
  });

  it("given пустой план then список пуст", async () => {
    const app = await createApp({
      handlers: { "GET /api/plan": { ok: true, plan: [] } },
    });

    // when
    await app.click(app.document.querySelector('nav button[data-tab="plan"]'));

    // then
    expect(app.window.__planRows).toEqual([]);
    expect(app.byId("plan").innerHTML).toBe("");
  });

  it("given /api/plan вернул ошибку then пишет «Нет данных»", async () => {
    const app = await createApp({
      handlers: { "GET /api/plan": { ok: false } },
    });
    app.byId("plan").innerHTML = "старое";

    // when
    await app.click(app.document.querySelector('nav button[data-tab="plan"]'));

    // then
    expect(app.byId("plan").textContent.trim()).toBe("Нет данных");
  });

  it("given цены уже есть в window.__planPrices then рисует бейдж с валютой и без неё", async () => {
    const app = await createApp({
      handlers: { "GET /api/plan": { ok: true, plan: PLAN_ROWS } },
    });
    app.window.__planPrices = {
      "weapon_1|Цель": { amount: "1 Divine", currency: "Divine" },
      "ring_1|Цель2": { text: "2 chaos" },
    };

    // when
    await app.click(app.document.querySelector('nav button[data-tab="plan"]'));

    // then
    const badges = [...app.byId("plan").querySelectorAll(".price")];
    expect(badges).toHaveLength(2);
    const img = badges[0].querySelector("img");
    expect(img.getAttribute("src")).toBe("/assets/currency/divine.png");
    expect(img.getAttribute("alt")).toBe("divine");
    expect(img.getAttribute("onerror")).toBe("this.style.display='none'");
    expect(badges[0].textContent).toBe("1 Divine");
    expect(badges[1].querySelector("img")).toBeNull();
    expect(badges[1].textContent).toBe("2 chaos");
  });
});

describe("кнопка «Узнать цены» в плане", () => {
  it("given нет строк с ценой then не шлёт запрос и не меняет статус", async () => {
    const app = await createApp();
    app.window.__planRows = [
      { slot: "a", target: "b", cat: null, stats: [{ text: "x" }] },
      { slot: "a", target: "b", cat: "c", stats: [] },
      { slot: "a", target: "b", cat: "c" },
    ];

    // when
    await app.click("btnPlanPrices");

    // then
    expect(app.byId("planStatus").textContent).toBe("");
    expect(app.requests.filter((r) => r.url === "/api/prices")).toHaveLength(0);
  });

  it("given строки с катом и статами then шлёт POST и после ответа рисует цены", async () => {
    let resolvePrices;
    const app = await createApp({
      handlers: {
        "POST /api/prices": () => new Promise((resolve) => {
          resolvePrices = resolve;
        }),
      },
    });
    app.window.__planRows = [
      {
        slot: "weapon_1",
        target: "Цель",
        effect: "+10%",
        why: "Потому",
        cat: "damage",
        stats: [{ text: "+life", min: 1 }],
      },
      { slot: "x", target: "y", cat: null, stats: [{ text: "x" }] },
      { slot: "x", target: "y", cat: "c", stats: [] },
    ];

    // when
    await app.click("btnPlanPrices");

    // then: пока трейд отвечает
    expect(app.byId("planStatus").textContent).toBe("считаю цены (трейд, до минуты)…");
    const request = app.requests.find((r) => r.url === "/api/prices");
    expect(request.method).toBe("POST");
    expect(request.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(request.body).toEqual({
      rows: [
        { key: "weapon_1|Цель", cat: "damage", stats: [{ text: "+life", min: 1 }] },
      ],
    });

    resolvePrices({
      ok: true,
      prices: { "weapon_1|Цель": { amount: "1 Divine", currency: "divine" } },
    });
    await flushPromises();

    // then
    expect(app.byId("planStatus").textContent).toBe("готово");
    expect(app.window.__planPrices).toEqual({
      "weapon_1|Цель": { amount: "1 Divine", currency: "divine" },
    });
    expect(app.byId("plan").textContent).toContain("1 Divine");
  });

  it("given /api/prices вернул ошибку then пишет «не получилось»", async () => {
    const app = await createApp({
      handlers: { "POST /api/prices": { ok: false } },
    });
    app.window.__planRows = [
      { slot: "a", target: "b", effect: "+1%", why: "w", cat: "c", stats: [{ text: "x" }] },
    ];

    // when
    await app.click("btnPlanPrices");

    // then
    expect(app.byId("planStatus").textContent).toBe("не получилось");
    expect(app.window.__planPrices).toBeUndefined();
    expect(app.byId("plan").innerHTML).toBe("");
  });
});
