import { describe, expect, it } from "vitest";
import { createApp, flushPromises } from "./helpers/harness.js";

const WHATIF_OK = {
  ok: true,
  before: { dps: 1, ehp: 2, life: 3, es: 4, fire: 75, cold: 75, light: 75, chaos: 0 },
  after: { dps: 2, ehp: 3, life: 4, es: 5, fire: 75, cold: 75, light: 75, chaos: 0 },
  delta_pct: { dps: 1, ehp: 1, life: 1, es: 1, fire: 0, cold: 0, light: 0, chaos: 0 },
  warnings: [],
  errors: [],
};

async function openDev(rows, extraHandlers = {}) {
  const app = await createApp({
    handlers: { "GET /api/dev": { ok: true, rows }, ...extraHandlers },
  });
  await app.click(app.document.querySelector('nav button[data-tab="dev"]'));
  return app;
}

describe("РАЗВИТИЕ", () => {
  it("given клик по вкладке dev then показывает статус, потом результаты", async () => {
    let resolveDev;
    const app = await createApp({
      handlers: {
        "GET /api/dev": () => new Promise((resolve) => {
          resolveDev = resolve;
        }),
      },
    });

    // when
    await app.click(app.document.querySelector('nav button[data-tab="dev"]'));

    // then: пока PoB считает
    expect(app.byId("dev").textContent).toContain("Считаю варианты через PoB… это до 15 секунд");
    resolveDev({ ok: true, rows: [] });
    await flushPromises();
    expect(app.byId("dev").textContent.trim()).toBe("нет вариантов");
  });

  it("given PoB недоступен then пишет «PoB недоступен»", async () => {
    // when
    const app = await openDev([], { "GET /api/dev": { ok: false } });

    // then
    expect(app.byId("dev").textContent.trim()).toBe("PoB недоступен");
  });

  it("given много вариантов then берёт 2 поддержки и 4 остальных, сортирует по DPS и красит пороги", async () => {
    const rows = [
      { kind: "support", label: "S1", dps: 1 },
      { kind: "support", label: "S2", dps: 10 },
      { kind: "support", label: "S3", dps: 100 },
      { kind: "other", label: "O1", dps: 3 },
      { kind: "mod", label: "M1", dps: 6, best_slot: "Ring 1" },
      { kind: "mod", label: "M2", dps: 5 },
      { kind: "mod", label: "M4", dps: 0 },
      { kind: "mod", label: "M5", dps: 50 },
    ];
    const app = await createApp({
      handlers: { "GET /api/dev": { ok: true, rows } },
    });
    app.window.__devPrices = {
      "dev|S2": { amount: "2 Divine", currency: "divine" },
    };

    // when
    await app.click(app.document.querySelector('nav button[data-tab="dev"]'));

    // then: выбраны первые 2 поддержки и первые 4 остальных, но S3/M5 отброшены
    const rendered = [...app.byId("dev").querySelectorAll(".row-item")];
    expect(rendered).toHaveLength(6);
    expect(rendered.map((r) => r.querySelector(".t").textContent)).toEqual([
      "1. S2", "2. M1", "3. M2", "4. O1", "5. S1", "6. M4",
    ]);
    expect(rendered[0].classList.contains("ok")).toBe(true);
    expect(rendered[0].querySelector(".val").getAttribute("style")).toBe("color:var(--green)");
    expect(rendered[0].querySelector(".val").textContent).toContain("+10.0% урона");
    expect(rendered[0].querySelector(".price").textContent).toBe("2 Divine");
    expect(rendered[3].classList.contains("mid")).toBe(true);
    expect(rendered[3].querySelector(".t").textContent).toBe("4. O1");
    expect(rendered[3].querySelector(".val").getAttribute("style")).toBe("color:var(--amber)");
    expect(rendered[3].querySelector("button")).toBeNull();
    expect(rendered[5].classList.contains("high")).toBe(true);
    expect(rendered[5].querySelector(".val").getAttribute("style")).toBe("color:var(--red)");
    expect(rendered[5].querySelector(".val").textContent).toContain("+0.0% урона");

    const buttons = [...app.byId("dev").querySelectorAll('button[data-wi="dev"]')];
    expect(buttons).toHaveLength(5);
    expect(buttons[0].dataset.kind).toBe("support");
    expect(buttons[0].dataset.label).toBe("S2");
    expect(buttons[0].dataset.slot).toBe("");
    expect(buttons[1].dataset.kind).toBe("mod");
    expect(buttons[1].dataset.slot).toBe("Ring 1");
    expect(buttons[1].dataset.label).toBe("M1");
  });

  it("given отрицательный DPS then без плюса и красная строка", async () => {
    const app = await openDev([{ kind: "mod", label: "Neg", dps: -1.5 }]);

    // then
    const row = app.byId("dev").querySelector(".row-item");
    expect(row.classList.contains("high")).toBe(true);
    expect(row.querySelector(".val").textContent).toContain("-1.5% урона");
    expect(row.querySelector(".val").textContent).not.toContain("+-1.5");
  });

  it("given нет строк для цен then не шлёт запрос и не меняет статус", async () => {
    const app = await createApp();
    app.window.__devRows = [{ label: "A", stat: "", cat: "c" }, { label: "B", stat: "x", cat: "" }];

    // when
    await app.click("btnDevPrices");

    // then
    expect(app.byId("devStatus").textContent).toBe("");
    expect(app.requests.filter((r) => r.url === "/api/prices")).toHaveLength(0);
  });

  it("given строки для цен then шлёт POST, показывает статус и после ответа цены", async () => {
    let resolvePrices;
    const app = await createApp({
      handlers: {
        "POST /api/prices": () => new Promise((resolve) => {
          resolvePrices = resolve;
        }),
      },
    });
    app.window.__devRows = [
      { label: "L1", stat: "+life", cat: "life", min: 1, kind: "mod", dps: 2, best_slot: "Ring 1" },
      { label: "B", stat: "", cat: "life", min: 2, kind: "other", dps: 3 },
      { label: "C", stat: "+x", cat: "", min: 3, kind: "other", dps: 1 },
      { label: "D", stat: "+y", cat: "y", min: 4, kind: "support", dps: 10 },
    ];

    // when
    await app.click("btnDevPrices");

    // then
    expect(app.byId("devStatus").textContent).toBe("считаю цены (трейд, до минуты)…");
    const request = app.requests.find((r) => r.url === "/api/prices");
    expect(request.method).toBe("POST");
    expect(request.body).toEqual({
      rows: [
        { key: "dev|L1", cat: "life", stats: [{ text: "+life", min: 1 }] },
        { key: "dev|D", cat: "y", stats: [{ text: "+y", min: 4 }] },
      ],
    });

    resolvePrices({ ok: true, prices: { "dev|L1": { amount: "1 chaos", currency: "chaos" } } });
    await flushPromises();

    // then
    expect(app.byId("devStatus").textContent).toBe("готово");
    expect(app.window.__devPrices).toEqual({
      "dev|L1": { amount: "1 chaos", currency: "chaos" },
    });
    expect(app.byId("dev").textContent).toContain("1 chaos");
  });

  it("given ошибка /api/prices в развитии then пишет «не получилось»", async () => {
    const app = await createApp({
      handlers: { "POST /api/prices": { ok: false } },
    });
    app.window.__devRows = [
      { label: "L1", stat: "+life", cat: "life", min: 1, kind: "mod", dps: 2 },
    ];

    // when
    await app.click("btnDevPrices");

    // then
    expect(app.byId("devStatus").textContent).toBe("не получилось");
    expect(app.window.__devPrices).toBeUndefined();
    expect(app.byId("dev").innerHTML).toBe("");
  });

  it("given кнопка «Примерить» в списке развития then шлёт support-изменение в what-if", async () => {
    const app = await openDev(
      [{ kind: "support", label: "A → B", dps: 10 }],
      { "POST /api/whatif": WHATIF_OK },
    );
    const button = app.byId("dev").querySelector('button[data-wi="dev"]');

    // when
    await app.click(button);

    // then
    expect(app.requests.find((r) => r.url === "/api/whatif").body).toEqual({
      changes: [{ kind: "support", old_gem: "A", new_gem: "B" }],
    });
    expect(app.byId("devWhatif").textContent).toContain("Было → Стало");
  });

  it("given непонятная кнопка в развитии или клик мимо неё then пишет «не понял изменение»", async () => {
    const app = await openDev(
      [{ kind: "support", label: "без стрелки", dps: 10 }],
      { "POST /api/whatif": WHATIF_OK },
    );

    // when
    await app.click(app.byId("dev").querySelector('button[data-wi="dev"]'));

    // then
    expect(app.byId("devWhatif").textContent.trim()).toBe("не понял изменение");

    // when: клик по контейнеру, а не по кнопке
    await app.click(app.byId("dev"));

    // then
    expect(app.requests.filter((r) => r.url === "/api/whatif")).toHaveLength(0);
  });
});

describe("ДЕРЕВО", () => {
  it("given кнопка «Узлы дерева» then статус, потом первые 8 узлов с процентом живучести", async () => {
    let resolveTree;
    const nodes = Array.from({ length: 9 }, (_, i) => ({
      name: `N${i + 1}`,
      dps: 2.34,
      ehp: i === 0 ? 0.56 : i === 1 ? 0.3 : 0,
    }));
    const app = await createApp({
      handlers: {
        "GET /api/tree": () => new Promise((resolve) => {
          resolveTree = resolve;
        }),
      },
    });

    // when
    await app.click("btnTree");

    // then
    expect(app.byId("devStatus").textContent).toBe("перебираю узлы (до 10 секунд)…");
    resolveTree({ ok: true, nodes });
    await flushPromises();

    // then
    expect(app.byId("devStatus").textContent).toBe("узлов: 9");
    const rows = [...app.byId("tree").querySelectorAll(".row-item")];
    expect(rows).toHaveLength(8);
    expect(rows[0].querySelector(".t").textContent).toBe("N1");
    expect(rows[0].querySelector(".val").textContent).toBe("+2.3% урона · +0.6% живучести");
    expect(rows[1].querySelector(".val").textContent).toBe("+2.3% урона");
    expect(rows[2].querySelector(".val").textContent).toBe("+2.3% урона");
  });

  it("given ошибка /api/tree then пишет «не получилось»", async () => {
    const app = await createApp({
      handlers: { "GET /api/tree": { ok: false } },
    });

    // when
    await app.click("btnTree");

    // then
    expect(app.byId("devStatus").textContent).toBe("не получилось");
  });
});

describe("шаги", () => {
  it("given кнопка «Пошаговый план» then статус, шаги, база и «ПОТОМ»", async () => {
    let resolveSteps;
    const app = await createApp({
      handlers: {
        "GET /api/steps": () => new Promise((resolve) => {
          resolveSteps = resolve;
        }),
      },
    });

    // when
    await app.click("btnSteps");

    // then
    expect(app.byId("steps").textContent).toContain("считаю шаги через PoB… до 20 секунд");
    resolveSteps({
      ok: true,
      base: { dps: 12345.67, ehp: 5432.1 },
      steps: [
        { n: 1, text: "Шаг <1>", stepPct: 5.26, totalPct: 10.56 },
        { n: 2, text: "Шаг 2", stepPct: 0, totalPct: 5 },
      ],
      extras: [{ text: "Потом", dps: 2 }],
    });
    await flushPromises();

    // then
    expect(app.byId("steps").querySelector(".step-base").textContent)
      .toBe(`сейчас: ${(12345.67).toLocaleString("ru-RU")} DPS · EHP ${(5432.1).toLocaleString("ru-RU")}`);
    const steps = [...app.byId("steps").querySelectorAll(".step")];
    expect(steps).toHaveLength(2);
    expect(steps[0].querySelector(".step-n").textContent).toBe("1");
    expect(steps[0].querySelector(".step-text").textContent).toBe("Шаг <1>");
    expect(steps[0].querySelector(".step-eff").textContent).toBe("+5.3% урона · итого +10.6%");
    expect(steps[1].querySelector(".step-eff").textContent).toBe("+0.0% урона · итого +5.0%");
    expect(app.byId("steps").textContent).toContain("ПОТОМ");
    expect(app.byId("steps").querySelector(".row-item.ok").textContent).toContain("+2% урона");
  });

  it("given нет шагов then пишет заглушку", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/steps": { ok: true, base: { dps: 0, ehp: 0 }, steps: [], extras: [] },
      },
    });

    // when
    await app.click("btnSteps");

    // then
    expect(app.byId("steps").textContent).toContain("пошаговых улучшений поддержек нет");
    expect(app.byId("steps").textContent).not.toContain("ПОТОМ");
  });

  it("given ошибка /api/steps then показывает текст ошибки", async () => {
    const app = await createApp({
      handlers: { "GET /api/steps": { ok: false, error: "нет PoB" } },
    });

    // when
    await app.click("btnSteps");

    // then
    expect(app.byId("steps").textContent.trim()).toBe("нет PoB");
  });

  it("given ошибка /api/steps без текста then пишет «не получилось»", async () => {
    const app = await createApp({
      handlers: { "GET /api/steps": { ok: false } },
    });

    // when
    await app.click("btnSteps");

    // then
    expect(app.byId("steps").textContent.trim()).toBe("не получилось");
  });
});

describe("экономика апгрейдов", () => {
  it("given кнопка «Экономика апгрейдов» then статус, строки с короной и эффективностью", async () => {
    let resolveEconomy;
    const app = await createApp({
      handlers: {
        "GET /api/economy": () => new Promise((resolve) => {
          resolveEconomy = resolve;
        }),
      },
    });

    // when
    await app.click("btnEconomy");

    // then
    expect(app.byId("economy").textContent).toContain("считаю варианты и запрашиваю цены… до минуты");
    resolveEconomy({
      ok: true,
      items: [
        { slot: "кольцо 1", mod: "+life", dps: 12.34, best: true, per_currency: 5.5, price: "1 divine" },
        { slot: "амулет", mod: "+es", dps: 0.5, best: false, per_currency: null, note: "нет цен" },
        { slot: "пояс", mod: "+res", dps: 0, per_currency: 0, price: null, note: null },
      ],
    });
    await flushPromises();

    // then
    const rows = [...app.byId("economy").querySelectorAll(".row-item")];
    expect(rows).toHaveLength(3);
    expect(rows[0].classList.contains("ok")).toBe(true);
    expect(rows[0].querySelector(".t").textContent).toBe("🏆 кольцо 1 · +life");
    expect(rows[0].querySelector(".val").textContent).toBe("+12.3% урона");
    expect(rows[0].querySelector(".d").textContent)
      .toBe("цена (минимум на трейде): 1 divine · эффективность: 5.5 %/ед");
    expect(rows[1].classList.contains("ok")).toBe(false);
    expect(rows[1].querySelector(".d").textContent)
      .toBe("цена (минимум на трейде): нет цен · эффективность: —");
    expect(rows[2].querySelector(".d").textContent)
      .toBe("цена (минимум на трейде): нет цены · эффективность: 0 %/ед");
    expect(app.byId("economy").textContent).toContain("эффективность = прирост урона");
  });

  it("given пустой список экономики then показывает note или заглушку", async () => {
    let app = await createApp({
      handlers: { "GET /api/economy": { ok: true, items: [], note: "нечего" } },
    });

    // when
    await app.click("btnEconomy");

    // then
    expect(app.byId("economy").textContent.trim()).toBe("нечего");

    app = await createApp({
      handlers: { "GET /api/economy": { ok: true, items: [] } },
    });

    // when
    await app.click("btnEconomy");

    // then
    expect(app.byId("economy").textContent.trim()).toBe("нечего оценивать");
  });

  it("given ошибка /api/economy then показывает текст или заглушку", async () => {
    let app = await createApp({
      handlers: { "GET /api/economy": { ok: false, error: "нет PoB" } },
    });

    // when
    await app.click("btnEconomy");

    // then
    expect(app.byId("economy").textContent.trim()).toBe("нет PoB");

    app = await createApp({
      handlers: { "GET /api/economy": { ok: false } },
    });

    // when
    await app.click("btnEconomy");

    // then
    expect(app.byId("economy").textContent.trim()).toBe("не получилось");
  });
});

describe("советник по бюджету", () => {
  it("given кнопка советника then статус, очищенные карточки и запрос с бюджетом", async () => {
    let resolveAdvisor;
    const app = await createApp({
      handlers: {
        "GET /api/advisor?budget=3.5": () => new Promise((resolve) => {
          resolveAdvisor = resolve;
        }),
      },
    });
    app.byId("budget").value = "3.5";
    app.byId("summaryCards").innerHTML = "старое";

    // when
    await app.click("btnAdvisor");

    // then
    expect(app.byId("economy").textContent).toContain("считаю лучшие апгрейды под бюджет… до минуты");
    expect(app.byId("summaryCards").innerHTML).toBe("");
    expect(app.requests.filter((r) => r.url === "/api/advisor?budget=3.5")).toHaveLength(1);

    resolveAdvisor({
      ok: true,
      summary: null,
      advice: [],
      note: "",
    });
    await flushPromises();
    expect(app.byId("economy").textContent.trim()).toBe("в бюджете ничего нет");
    expect(app.byId("summaryCards").querySelectorAll(".sum-card.empty")).toHaveLength(4);
  });

  it("given нечисловой бюджет then шлёт budget=0", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/advisor?budget=0": { ok: true, summary: null, advice: [], note: "" },
      },
    });
    app.byId("budget").value = "abc";

    // when
    await app.click("btnAdvisor");

    // then
    expect(app.requests.filter((r) => r.url === "/api/advisor?budget=0")).toHaveLength(1);
    expect(app.byId("economy").textContent.trim()).toBe("в бюджете ничего нет");
  });

  it("given summary then рисует карточки с форматами и «Нет данных»", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/advisor?budget=2": {
          ok: true,
          summary: {
            dps: { available: true, value: 20.83, slot: "кольцо 1" },
            value: { available: false, value: 5, slot: "x" },
            defense: { available: true, value: 1.2, slot: "" },
            balanced: { available: true, value: null },
          },
          advice: [],
          note: "",
        },
      },
    });

    // when
    await app.click("btnAdvisor");

    // then
    const cards = [...app.byId("summaryCards").querySelectorAll(".sum-card")];
    expect(cards).toHaveLength(4);
    expect(cards[0].querySelector(".k").textContent).toBe("🏆 ЛУЧШИЙ УРОН");
    expect(cards[0].querySelector(".v").textContent).toBe("+20.83%");
    expect(cards[0].querySelector(".s").textContent).toBe("кольцо 1");
    expect(cards[1].classList.contains("empty")).toBe(true);
    expect(cards[1].querySelector(".v").textContent).toBe("Нет данных");
    expect(cards[2].querySelector(".v").textContent).toBe("+1.20% EHP");
    expect(cards[3].classList.contains("empty")).toBe(true);
  });

  it("given все показатели summary доступны then рисует их форматы", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/advisor?budget=2": {
          ok: true,
          summary: {
            dps: { available: true, value: 20.83, slot: "кольцо 1" },
            value: { available: true, value: 12.34, slot: "амулет" },
            defense: { available: true, value: 1.2, slot: "пояс" },
            balanced: { available: true, value: 2.345, slot: "перчатки" },
          },
          advice: [],
          note: "",
        },
      },
    });

    // when
    await app.click("btnAdvisor");

    // then
    const cards = [...app.byId("summaryCards").querySelectorAll(".sum-card")];
    expect(cards.map((c) => c.querySelector(".v").textContent)).toEqual([
      "+20.83%",
      "12.3 %/Div",
      "+1.20% EHP",
      "2.35",
    ]);
    expect(cards.map((c) => c.querySelector(".s").textContent)).toEqual([
      "кольцо 1", "амулет", "пояс", "перчатки",
    ]);
  });

  it("given ошибка советника then показывает текст ошибки", async () => {
    const app = await createApp({
      handlers: { "GET /api/advisor?budget=2": { ok: false, error: "нет PoB" } },
    });

    // when
    await app.click("btnAdvisor");

    // then
    expect(app.byId("economy").textContent.trim()).toBe("нет PoB");
  });

  it("given ошибка советника без текста then пишет «не получилось»", async () => {
    const app = await createApp({
      handlers: { "GET /api/advisor?budget=2": { ok: false } },
    });

    // when
    await app.click("btnAdvisor");

    // then
    expect(app.byId("economy").textContent.trim()).toBe("не получилось");
  });

  it("given нет карточек и есть note then note выводится дважды", async () => {
    // Текущее поведение (похоже на ошибку): при пустом списке карточек
    // note попадает и в заглушку, и в отдельный абзац под ней.
    const app = await createApp({
      handlers: {
        "GET /api/advisor?budget=2": {
          ok: true,
          summary: null,
          advice: [],
          note: "нет вариантов",
        },
      },
    });

    // when
    await app.click("btnAdvisor");

    // then
    expect(app.byId("economy").textContent).toBe("нет вариантовнет вариантов");
  });
});

describe("карточки Upgrade Advisor", () => {
  const ADVISOR_RESPONSE = {
    ok: true,
    summary: null,
    note: "Учитывай бюджет",
    advice: [
      {
        place: 1,
        slot: "кольцо 1",
        mod: "+25% каст",
        dps_gain: 20.83,
        ehp_gain: 0,
        price: "0.8 divine",
        price_divine: 0.8,
        dps_per_divine: 26.04,
        trade_url: "https://trade/x",
      },
      {
        place: 2,
        slot: "амулет",
        mod: "+40% молния",
        dps_gain: 7.17,
        ehp_gain: 1.2,
        price: null,
        price_divine: null,
        dps_per_divine: null,
        per_currency: 3.5,
        trade_url: null,
      },
      {
        place: 3,
        slot: "пояс",
        mod: "+res",
        dps_gain: 5,
        ehp_gain: -2.5,
        price: null,
        price_divine: null,
        dps_per_divine: null,
        trade_url: null,
      },
    ],
  };

  async function openCards(extraHandlers = {}) {
    const app = await createApp({
      handlers: {
        "GET /api/advisor?budget=2": ADVISOR_RESPONSE,
        ...extraHandlers,
      },
    });
    app.window.__devRows = [
      { kind: "support", label: "Spell Cascade → Concentrated Area", dps: 85.72 },
      { kind: "support", label: "NoArrow", dps: 2 },
      { kind: "support", label: "C → D", dps: 0.5 },
      { kind: "support", label: "E → F", dps: 1.2 },
      { kind: "support", label: "G → H", dps: 9 },
      { kind: "mod", label: "M", dps: 50 },
    ];
    await app.click("btnAdvisor");
    return app;
  }

  it("given advice и devRows then сортирует карточки, рисует цены, ссылки, эффекты и корзину", async () => {
    // when
    const app = await openCards();

    // then
    const cards = [...app.byId("economy").querySelectorAll(".adv-card")];
    expect(cards).toHaveLength(6);
    const titles = cards.map((c) => c.querySelector(".adv-title").textContent);
    expect(titles).toEqual([
      "Support Gem: Concentrated Area",
      "кольцо 1: +25% каст",
      "амулет: +40% молния",
      "пояс: +res",
      "Support Gem: NoArrow",
      "Support Gem: F",
    ]);

    expect(cards[0].classList.contains("mid")).toBe(true);
    expect(cards[0].querySelector(".adv-sub").textContent).toBe("заменить Spell Cascade");
    expect(cards[0].querySelector(".adv-effects").textContent).toContain("+85.72% DPS");
    expect(cards[0].querySelector(".adv-econ").textContent).toBe("Бесплатно · —");
    expect(cards[0].querySelector(".adv-off").textContent).toBe("[ Trade недоступен ]");
    expect(cards[0].querySelector(".adv-check input").dataset.wiIdx).toBe("0");
    expect(cards[0].querySelector("button[data-wi-one]").dataset.wiOne).toBe("0");

    expect(cards[1].classList.contains("ok")).toBe(true);
    expect(cards[1].querySelector(".adv-title").textContent).toBe("кольцо 1: +25% каст");
    expect(cards[1].querySelector(".adv-sub").textContent).toBe("место 1");
    expect(cards[1].querySelector(".adv-effects .plus").textContent).toBe("+20.83% DPS");
    expect(cards[1].querySelector(".adv-econ").textContent).toBe("~0.80 Divine · 26.04% DPS / Divine");
    expect(cards[1].querySelector("a").getAttribute("href")).toBe("https://trade/x");
    expect(cards[1].querySelector("a").textContent).toBe("Найти на Trade");

    expect(cards[2].classList.contains("high")).toBe(true);
    expect(cards[2].querySelector(".adv-econ").textContent).toBe("Цена недоступна · 3.5% DPS / ед.");
    expect(cards[2].querySelector(".adv-effects").textContent).toContain("+1.20% EHP");
    expect(cards[2].querySelectorAll(".adv-effects .plus")[1].textContent).toBe("+1.20% EHP");

    expect(cards[3].querySelector(".adv-econ").textContent).toBe("Цена недоступна · эффективность недоступна");
    const minus = cards[3].querySelector(".minus");
    expect(minus.textContent).toBe("-2.50% EHP");

    expect(cards[4].querySelector(".adv-sub")).toBeNull();
    expect(cards[4].querySelector(".adv-title").textContent).toBe("Support Gem: NoArrow");

    const cart = app.byId("wiCartApply");
    expect(cart.disabled).toBe(true);
    expect(cart.textContent).toBe("Примерить выбранные (0)");
    expect(app.byId("economy").textContent).toContain("Учитывай бюджет");
  });

  it("given чекбоксы then счётчик корзины меняется и кнопка то активна, то нет", async () => {
    const app = await openCards();
    const cart = app.byId("wiCartApply");
    const boxes = [...app.byId("economy").querySelectorAll("input[data-wi-idx]")];

    // when
    boxes[0].checked = true;
    await app.dispatch(boxes[0], "change");

    // then
    expect(cart.disabled).toBe(false);
    expect(cart.textContent).toBe("Примерить выбранные (1)");

    // when
    boxes[1].checked = true;
    await app.dispatch(boxes[1], "change");
    expect(cart.textContent).toBe("Примерить выбранные (2)");

    // when
    boxes[0].checked = false;
    boxes[1].checked = false;
    await app.dispatch(boxes[0], "change");

    // then
    expect(cart.disabled).toBe(true);
    expect(cart.textContent).toBe("Примерить выбранные (0)");
    expect(app.requests.filter((r) => r.url === "/api/whatif")).toHaveLength(0);
  });

  it("given «Примерить» на карточке предмета then шлёт изменение мода", async () => {
    const app = await openCards({ "POST /api/whatif": WHATIF_OK });

    // when
    await app.click(app.byId("economy").querySelectorAll("button[data-wi-one]")[1]);

    // then
    expect(app.requests.find((r) => r.url === "/api/whatif").body).toEqual({
      changes: [{ kind: "mod", slot: "Ring 1", label: "+25% каст" }],
    });
    expect(app.byId("devWhatif").textContent).toContain("Было → Стало");
  });

  it("given выбраны две карточки then «Примерить выбранные» шлёт оба изменения", async () => {
    const app = await openCards({ "POST /api/whatif": WHATIF_OK });
    const boxes = [...app.byId("economy").querySelectorAll("input[data-wi-idx]")];
    boxes[0].checked = true;
    boxes[1].checked = true;
    await app.dispatch(boxes[0], "change");

    // when
    await app.click("wiCartApply");

    // then
    expect(app.requests.find((r) => r.url === "/api/whatif").body).toEqual({
      changes: [
        { kind: "support", old_gem: "Spell Cascade", new_gem: "Concentrated Area" },
        { kind: "mod", slot: "Ring 1", label: "+25% каст" },
      ],
    });
  });

  it("given нет карточек then нет корзины, а клик по пустому индексу ничего не шлёт", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/advisor?budget=2": { ok: true, summary: null, advice: [], note: "" },
      },
    });

    // when
    await app.click("btnAdvisor");

    // then
    expect(app.byId("wiCartApply")).toBeNull();
    expect(app.byId("economy").textContent.trim()).toBe("в бюджете ничего нет");

    // when: чекбокс без корзины и обычное событие change не ломают страницу
    const checkbox = app.document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.dataset.wiIdx = "0";
    app.document.body.appendChild(checkbox);
    await app.dispatch(checkbox, "change");
    await app.dispatch(app.document.body, "change");

    // when: клик мимо существующей карточки
    const button = app.document.createElement("button");
    button.dataset.wiOne = "99";
    app.document.body.appendChild(button);
    await app.click(button);

    // then
    expect(app.requests.filter((r) => r.url === "/api/whatif")).toHaveLength(0);
  });
});
