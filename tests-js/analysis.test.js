import { describe, expect, it } from "vitest";
import { createApp, flushPromises } from "./helpers/harness.js";

const ANALYSIS = {
  ok: true,
  survival: [
    { t: "Жизнь", v: "100", d: "мало", sev: "high" },
    { t: "ES", v: "200", sev: "mid" },
    { t: "Уклонение", v: "300", sev: "ok" },
    { t: "Блок", v: "400" },
  ],
  damage: [{ t: "DPS", v: "1000", d: "низко", sev: "high" }],
};

describe("РАЗБОР", () => {
  it("given клик по вкладке analysis then показывает статус, потом рисует урон и защиту", async () => {
    let resolveAnalyze;
    const app = await createApp({
      handlers: {
        "GET /api/analyze": () => new Promise((resolve) => {
          resolveAnalyze = resolve;
        }),
      },
    });

    // when
    await app.click(app.document.querySelector('nav button[data-tab="analysis"]'));

    // then: пока PoB считает
    expect(app.byId("survival").textContent).toContain("Считаю через PoB…");
    expect(app.requests.filter((r) => r.url === "/api/analyze")).toHaveLength(1);

    // when
    resolveAnalyze(ANALYSIS);
    await flushPromises();

    // then
    const survival = [...app.byId("survival").querySelectorAll(".row-item")];
    expect(survival).toHaveLength(4);
    expect(survival[0].classList.contains("high")).toBe(true);
    expect(survival[0].querySelector(".val").getAttribute("style")).toBe("color:var(--red)");
    expect(survival[0].querySelector(".d").textContent).toBe("мало");
    expect(survival[1].querySelector(".val").getAttribute("style")).toBe("color:var(--amber)");
    expect(survival[1].querySelector(".d")).toBeNull();
    expect(survival[2].querySelector(".val").getAttribute("style")).toBe("color:var(--green)");
    expect(survival[3].querySelector(".val").getAttribute("style")).toBe("color:var(--green)");

    const damage = [...app.byId("damage").querySelectorAll(".row-item")];
    expect(damage).toHaveLength(1);
    expect(damage[0].querySelector(".t").textContent).toBe("DPS");
    expect(damage[0].querySelector(".d").textContent).toBe("низко");
  });

  it("given PoB недоступен then пишет «PoB недоступен»", async () => {
    const app = await createApp({
      handlers: { "GET /api/analyze": { ok: false } },
    });

    // when
    await app.click(app.document.querySelector('nav button[data-tab="analysis"]'));

    // then
    expect(app.byId("survival").textContent.trim()).toBe("PoB недоступен");
    expect(app.byId("damage").innerHTML).toBe("");
  });
});

describe("кнопка «Подобрать улучшения»", () => {
  it("given полный ответ /api/moves then рисует урон и защиту с закупками", async () => {
    let resolveMoves;
    const app = await createApp({
      handlers: {
        "GET /api/moves": () => new Promise((resolve) => {
          resolveMoves = resolve;
        }),
      },
    });
    app.byId("moves").innerHTML = "старое";

    // when
    await app.click("btnMoves");

    // then: пока считает
    expect(app.byId("movesStatus").textContent).toBe("считаю варианты через PoB…");
    expect(app.byId("moves").innerHTML).toBe("");
    expect(app.requests.filter((r) => r.url === "/api/moves")).toHaveLength(1);

    // when
    resolveMoves({
      ok: true,
      damage: [
        { text: "Урон <A>", dps: 12.3 },
        { text: "B", dps: 4 },
      ],
      defense: [
        { text: "Щит", effect: "+10% EHP", why: "надёжно" },
        { text: "Броня", effect: "+5% EHP" },
      ],
    });
    await flushPromises();

    // then
    expect(app.byId("movesStatus").textContent).toBe("");
    expect(app.byId("moves").textContent).toContain("УРОН");
    expect(app.byId("moves").textContent).toContain("ЗАЩИТА И ЗАКУПКИ");
    const damageRows = [...app.byId("moves").querySelectorAll(".row-item.ok")];
    expect(damageRows).toHaveLength(2);
    expect(damageRows[0].querySelector(".t").textContent).toBe("1. Урон <A>");
    expect(damageRows[0].querySelector(".val").textContent).toBe("+12.3% урона");
    expect(damageRows[1].querySelector(".t").textContent).toBe("2. B");
    const defenseRows = [...app.byId("moves").querySelectorAll(".row-item.mid")];
    expect(defenseRows).toHaveLength(2);
    expect(defenseRows[0].querySelector(".t").textContent).toBe("Щит");
    expect(defenseRows[0].querySelector(".val").textContent).toBe("+10% EHP");
    expect(defenseRows[0].querySelector(".d").textContent).toBe("надёжно");
    expect(defenseRows[1].querySelector(".d").textContent).toBe("");
    expect(app.byId("moves").textContent).not.toContain("ПОТОМ");
  });

  it("given только урон then нет заголовка защиты", async () => {
    const app = await createApp({
      handlers: { "GET /api/moves": { ok: true, damage: [{ text: "A", dps: 1 }] } },
    });

    // when
    await app.click("btnMoves");

    // then
    expect(app.byId("moves").textContent).toContain("УРОН");
    expect(app.byId("moves").textContent).not.toContain("ЗАЩИТА И ЗАКУПКИ");
  });

  it("given только защита then нет заголовка урона", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/moves": { ok: true, defense: [{ text: "A", effect: "B", why: "C" }] },
      },
    });

    // when
    await app.click("btnMoves");

    // then
    expect(app.byId("moves").textContent).toContain("ЗАЩИТА И ЗАКУПКИ");
    expect(app.byId("moves").textContent).not.toContain("УРОН");
  });

  it("given улучшений нет then пишет, что билд ровный", async () => {
    const app = await createApp({
      handlers: { "GET /api/moves": { ok: true, damage: [], defense: [] } },
    });

    // when
    await app.click("btnMoves");

    // then
    expect(app.byId("moves").textContent.trim()).toBe("улучшений не нашлось — билд ровный");
    expect(app.byId("movesStatus").textContent).toBe("");
  });

  it("given ошибка /api/moves с текстом then показывает его в статусе", async () => {
    const app = await createApp({
      handlers: { "GET /api/moves": { ok: false, error: "нет PoB" } },
    });

    // when
    await app.click("btnMoves");

    // then
    expect(app.byId("movesStatus").textContent).toBe("нет PoB");
  });

  it("given ошибка /api/moves без текста then пишет «не получилось»", async () => {
    const app = await createApp({
      handlers: { "GET /api/moves": { ok: false } },
    });

    // when
    await app.click("btnMoves");

    // then
    expect(app.byId("movesStatus").textContent).toBe("не получилось");
  });
});
