import { describe, expect, it } from "vitest";
import { createApp, flushPromises } from "./helpers/harness.js";

const COMPARE_ITEMS = {
  ok: true,
  verdict: "a",
  a: {
    name: "A",
    base: "BaseA",
    slot: "Ring",
    rarity: "Rare",
    mods: ["+1", "+2", "+3", "+4", "+5", "+6", "+7", "+8"],
  },
  b: { name: "B", base: "BaseB", slot: "Ring", rarity: "Unique", mods: [] },
  diff: [
    { label: "Life", a: 10, b: 20, delta: 10 },
    { label: "Res", a: 10, b: 5, delta: -5 },
    { label: "Same", a: 1, b: 1, delta: 0 },
  ],
  pob: {
    slot: "Ring 1",
    dps: { aPct: 1.2, bPct: 3.4 },
    ehp: { aPct: -0.5, bPct: 0 },
  },
  advice: ["совет <1>", "второй"],
};

async function compareWith(payload) {
  const app = await createApp({
    handlers: { "POST /api/compare-items": payload },
  });
  app.byId("cmpA").value = "A";
  app.byId("cmpB").value = "B";
  await app.click("btnCompare");
  return app;
}

describe("буфер обмена во втором предмете", () => {
  it("given буфер отдал текст then вставляет его во второй предмет", async () => {
    const app = await createApp({
      clipboard: { readText: () => Promise.resolve("предмет из игры") },
    });

    // when
    await app.click("btnComparePaste");

    // then
    expect(app.byId("cmpB").value).toBe("предмет из игры");
    expect(app.byId("cmpStatus").textContent).toBe("");
  });

  it("given пустой буфер then не меняет поле", async () => {
    const app = await createApp({
      clipboard: { readText: () => Promise.resolve("") },
    });
    app.byId("cmpB").value = "было";

    // when
    await app.click("btnComparePaste");

    // then
    expect(app.byId("cmpB").value).toBe("было");
  });

  it("given доступ к буферу запрещён then пишет «вставь вручную»", async () => {
    const app = await createApp();

    // when
    await app.click("btnComparePaste");

    // then
    expect(app.byId("cmpStatus").textContent).toBe("браузер не дал доступ к буферу — вставь вручную");
  });
});

describe("сравнение двух предметов", () => {
  it("given пустой предмет then пишет «нужны два предмета»", async () => {
    const app = await createApp();
    app.byId("cmpA").value = "A";
    app.byId("cmpB").value = "   ";

    // when
    await app.click("btnCompare");

    // then
    expect(app.byId("cmpStatus").textContent).toBe("нужны два предмета");
    expect(app.requests.filter((r) => r.url === "/api/compare-items")).toHaveLength(0);
  });

  it("given два предмета then шлёт POST, показывает статус и рисует сравнение", async () => {
    let resolveCompare;
    const app = await createApp({
      handlers: {
        "POST /api/compare-items": () => new Promise((resolve) => {
          resolveCompare = resolve;
        }),
      },
    });
    app.byId("cmpA").value = "  A  ";
    app.byId("cmpB").value = "  B  ";
    app.byId("cmpResult").innerHTML = "старое";

    // when
    await app.click("btnCompare");

    // then
    expect(app.byId("cmpStatus").textContent).toBe("считаю через PoB…");
    expect(app.byId("cmpResult").innerHTML).toBe("");
    const request = app.requests.find((r) => r.url === "/api/compare-items");
    expect(request.method).toBe("POST");
    expect(request.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(request.body).toEqual({ a: "A", b: "B" });

    resolveCompare(COMPARE_ITEMS);
    await flushPromises();

    // then
    expect(app.byId("cmpStatus").textContent).toBe("");
    const result = app.byId("cmpResult");
    expect(result.querySelector(".verdict-line").textContent).toBe("Выгоднее A");
    expect(result.querySelector(".verdict-line b").textContent).toBe("A");

    const cards = [...result.querySelectorAll(".cmp-card")];
    expect(cards).toHaveLength(2);
    expect(cards[0].classList.contains("win")).toBe(true);
    expect(cards[0].querySelector(".who").textContent).toBe("ПЕРВЫЙ · ВЫГОДНЕЕ");
    expect(cards[0].querySelector(".nm").textContent).toBe("A");
    expect(cards[0].querySelector(".nm").classList.contains("rarity-rare")).toBe(true);
    expect(cards[0].querySelector(".bs").textContent).toBe("BaseA · Ring");
    expect(cards[0].querySelectorAll(".mods div")).toHaveLength(7);
    expect(cards[1].classList.contains("win")).toBe(false);
    expect(cards[1].querySelector(".who").textContent).toBe("ВТОРОЙ");
    expect(cards[1].querySelector(".nm").classList.contains("rarity-unique")).toBe(true);
    expect(cards[1].querySelector(".mods").children).toHaveLength(0);

    const tables = [...result.querySelectorAll("table")];
    expect(tables).toHaveLength(2);
    const headers = [...tables[0].querySelectorAll("th")].map((x) => x.textContent);
    expect(headers).toEqual(["СВОЙСТВО", "ПЕРВЫЙ", "ВТОРОЙ", "Δ"]);
    const rows = [...tables[0].querySelectorAll("tr")].slice(1);
    expect(rows).toHaveLength(3);
    expect(rows[0].querySelectorAll("td")[0].textContent).toBe("Life");
    expect(rows[0].querySelectorAll("td")[1].textContent).toBe("10");
    expect(rows[0].querySelectorAll("td")[3].textContent).toBe("+10");
    expect(rows[0].querySelectorAll("td")[3].classList.contains("plus")).toBe(true);
    expect(rows[1].querySelectorAll("td")[3].textContent).toBe("-5");
    expect(rows[1].querySelectorAll("td")[3].classList.contains("minus")).toBe(true);
    expect(rows[2].querySelectorAll("td")[3].textContent).toBe("0");
    expect(rows[2].querySelectorAll("td")[3].classList.contains("minus")).toBe(true);

    expect(result.textContent).toContain("ЧТО СКАЖЕТ ДВИЖОК PoB");
    const pob = tables[1];
    expect([...pob.querySelectorAll("th")].map((x) => x.textContent))
      .toEqual(["ПОКАЗАТЕЛЬ", "ПЕРВЫЙ", "ВТОРОЙ", "РАЗНИЦА"]);
    const pobRows = [...pob.querySelectorAll("tr")].slice(1);
    expect(pobRows).toHaveLength(2);
    expect([...pobRows[0].querySelectorAll("td")].map((x) => x.textContent))
      .toEqual(["Урон", "+1.2%", "+3.4%", "+2.2%"]);
    expect(pobRows[0].querySelectorAll("td")[3].classList.contains("plus")).toBe(true);
    expect([...pobRows[1].querySelectorAll("td")].map((x) => x.textContent))
      .toEqual(["Живучесть (EHP)", "-0.5%", "0.0%", "+0.5%"]);
    expect(result.textContent).toContain("слот Ring 1");

    const advice = [...result.querySelectorAll(".advice div")].map((x) => x.textContent);
    expect(advice).toEqual(["совет <1>", "второй"]);
  });

  it("given verdict b then выгоднее второй предмет", async () => {
    const app = await compareWith({
      ...COMPARE_ITEMS,
      verdict: "b",
      a: { ...COMPARE_ITEMS.a, mods: [] },
      b: { ...COMPARE_ITEMS.b, mods: [] },
      diff: [],
      pob: null,
      advice: [],
    });

    // then
    const result = app.byId("cmpResult");
    expect(result.querySelector(".verdict-line").textContent).toBe("Выгоднее B");
    const cards = [...result.querySelectorAll(".cmp-card")];
    expect(cards[0].classList.contains("win")).toBe(false);
    expect(cards[1].classList.contains("win")).toBe(true);
    expect(cards[1].querySelector(".who").textContent).toBe("ВТОРОЙ · ВЫГОДНЕЕ");
    expect(result.textContent).toContain("одинаковые свойства");
    expect(result.textContent).not.toContain("ЧТО СКАЖЕТ ДВИЖОК PoB");
    expect(result.querySelector(".advice").children).toHaveLength(0);
  });

  it("given нет вердикта then предметы почти равны, обе карточки без win", async () => {
    const app = await compareWith({
      ...COMPARE_ITEMS,
      verdict: null,
      diff: [],
      pob: null,
      advice: [],
    });

    // then
    const result = app.byId("cmpResult");
    expect(result.querySelector(".verdict-line").textContent).toBe("Предметы почти равны");
    expect(result.querySelectorAll(".cmp-card.win")).toHaveLength(0);
    expect(result.querySelectorAll(".cmp-card .who")[0].textContent).toBe("ПЕРВЫЙ");
  });

  it("given ошибка /api/compare-items with текстом then показывает его", async () => {
    const app = await createApp({
      handlers: { "POST /api/compare-items": { ok: false, error: "нет PoB" } },
    });
    app.byId("cmpA").value = "A";
    app.byId("cmpB").value = "B";

    // when
    await app.click("btnCompare");

    // then
    expect(app.byId("cmpStatus").textContent).toBe("нет PoB");
  });

  it("given ошибка /api/compare-items без текста then пишет «не получилось»", async () => {
    const app = await createApp({
      handlers: { "POST /api/compare-items": { ok: false } },
    });
    app.byId("cmpA").value = "A";
    app.byId("cmpB").value = "B";

    // when
    await app.click("btnCompare");

    // then
    expect(app.byId("cmpStatus").textContent).toBe("не получилось");
  });
});
