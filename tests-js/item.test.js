import { describe, expect, it } from "vitest";
import { createApp, flushPromises } from "./helpers/harness.js";

const ITEM_OK = {
  ok: true,
  item: { name: "Меч <1>", base: "База", slot: "Оружие" },
  result: { verdict: "yes", reasons: ["Причина 1", "Причина <2>", "третья"] },
  pob: {
    base: { dps: 100.4, dot: 20.2, ehp: 500.4 },
    new: { dps: 120.6, dot: 10.1, ehp: 450.2 },
    dpsPct: 10.5,
    ehpPct: -1.2,
  },
};

const OVERLAY_OK = { ok: true };

async function itemApp(response, extraHandlers = {}, options = {}) {
  return createApp({
    ...options,
    handlers: {
      "POST /api/item": response,
      "POST /api/overlay": OVERLAY_OK,
      ...extraHandlers,
    },
  });
}

describe("ПРЕДМЕТ", () => {
  it("given пустое поле then пишет «вставь текст предмета» и не шлёт запрос", async () => {
    const app = await itemApp(ITEM_OK);
    app.byId("itemText").value = "   ";

    // when
    await app.click("btnCheck");

    // then
    expect(app.byId("itemStatus").textContent).toBe("вставь текст предмета");
    expect(app.requests.filter((r) => r.method === "POST")).toHaveLength(0);
  });

  it("given предмет then шлёт POST, рисует вердикт, причины, PoB и отправляет оверлей", async () => {
    let resolveItem;
    const app = await itemApp(() => new Promise((resolve) => {
      resolveItem = resolve;
    }));
    app.byId("itemText").value = "  Меч  ";

    // when
    await app.click("btnCheck");

    // then
    expect(app.byId("itemStatus").textContent).toBe("считаю…");
    const request = app.requests.find((r) => r.url === "/api/item");
    expect(request.method).toBe("POST");
    expect(request.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(request.body).toEqual({ text: "Меч" });

    resolveItem(ITEM_OK);
    await flushPromises();

    // then
    expect(app.byId("itemStatus").textContent).toBe("");
    const result = app.byId("itemResult");
    const verdict = result.querySelector(".verdict");
    expect(verdict.classList.contains("yes")).toBe(true);
    expect(verdict.textContent).toBe("НУЖЕН");
    expect(result.querySelector(".muted").textContent).toBe("Меч <1> · База · слот: Оружие");
    expect([...result.querySelectorAll("ul.muted li")].map((x) => x.textContent))
      .toEqual(["Причина 1", "Причина <2>", "третья"]);
    expect(result.querySelector("h2").textContent).toBe("ТОЧНЫЙ РАСЧЁТ PoB");
    const rows = [...result.querySelectorAll(".row-item")];
    expect(rows).toHaveLength(2);
    expect(rows[0].querySelector(".t").textContent).toBe("Урон");
    expect(rows[0].querySelector(".val").textContent).toBe("121 → 131");
    expect(rows[0].querySelector(".d").textContent).toBe("+10.5%");
    expect(rows[1].querySelector(".t").textContent).toBe("EHP");
    expect(rows[1].querySelector(".val").textContent).toBe("500 → 450");
    expect(rows[1].querySelector(".d").textContent).toBe("-1.2%");
    expect(app.byId("btnApply")).not.toBeNull();
    expect(app.byId("applyStatus").textContent).toBe("");

    const overlay = app.requests.find((r) => r.url === "/api/overlay");
    expect(overlay.method).toBe("POST");
    expect(overlay.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(overlay.body).toEqual({
      verdict: "yes",
      label: "НУЖЕН",
      name: "Меч <1>",
      reasons: ["Причина 1", "Причина <2>"],
      seconds: 9,
    });
  });

  it.each([
    ["yes", "НУЖЕН"],
    ["no", "НЕ НУЖЕН"],
    ["maybe", "СОМНИТЕЛЬНО"],
    [undefined, "СОМНИТЕЛЬНО"],
  ])("given verdict %s then вердикт %s", async (verdict, label) => {
    const response = {
      ok: true,
      item: { name: "I", base: "B", slot: "S" },
      result: verdict === undefined ? undefined : { verdict, reasons: [] },
    };
    const app = await itemApp(response);

    // when
    app.byId("itemText").value = "I";
    await app.click("btnCheck");

    // then
    const element = app.byId("itemResult").querySelector(".verdict");
    expect(element.textContent).toBe(label);
    expect(element.classList.contains(verdict || "maybe")).toBe(true);
    expect(app.byId("itemResult").textContent).not.toContain("ТОЧНЫЙ РАСЧЁТ PoB");
    expect(app.requests.find((r) => r.url === "/api/overlay").body)
      .toMatchObject({ verdict: verdict || "maybe", label });
  });

  it("given отрицательный и нулевой прирост PoB then без лишнего плюса", async () => {
    const app = await itemApp({
      ...ITEM_OK,
      result: { verdict: "no", reasons: [] },
      pob: {
        base: { dps: 10, dot: 0, ehp: 100 },
        new: { dps: 9, dot: 0, ehp: 100 },
        dpsPct: -10,
        ehpPct: 0,
      },
    });

    // when
    app.byId("itemText").value = "I";
    await app.click("btnCheck");

    // then
    const rows = [...app.byId("itemResult").querySelectorAll(".row-item")];
    expect(rows[0].querySelector(".d").textContent).toBe("-10.0%");
    expect(rows[1].querySelector(".d").textContent).toBe("+0.0%");
  });

  it("given ошибка /api/item with текстом then показывает его и очищает результат", async () => {
    const app = await itemApp({ ok: false, error: "не понял предмет" });
    app.byId("itemText").value = "I";
    app.byId("itemResult").innerHTML = "старое";

    // when
    await app.click("btnCheck");

    // then
    expect(app.byId("itemStatus").textContent).toBe("не понял предмет");
    expect(app.byId("itemResult").innerHTML).toBe("");
    expect(app.requests.filter((r) => r.url === "/api/overlay")).toHaveLength(0);
  });

  it("given ошибка /api/item без текста then пишет «не получилось»", async () => {
    const app = await itemApp({ ok: false });

    // when
    app.byId("itemText").value = "I";
    await app.click("btnCheck");

    // then
    expect(app.byId("itemStatus").textContent).toBe("не получилось");
  });

  it("given кнопка «Прочитать буфер» и доступ есть then вставляет предмет и сразу проверяет", async () => {
    const app = await itemApp(ITEM_OK, {}, {
      clipboard: { readText: () => Promise.resolve("Текст предмета") },
    });

    // when
    await app.click("btnPaste");

    // then
    expect(app.byId("itemText").value).toBe("Текст предмета");
    const request = app.requests.find((r) => r.url === "/api/item");
    expect(request.body).toEqual({ text: "Текст предмета" });
    expect(app.byId("itemResult").querySelector(".verdict")).not.toBeNull();
  });

  it("given кнопка «Прочитать буфер» и отказано then пишет вставить вручную", async () => {
    const app = await itemApp(ITEM_OK);
    app.byId("itemText").value = "было";

    // when
    await app.click("btnPaste");

    // then
    expect(app.byId("itemStatus").textContent)
      .toBe("браузер не дал доступ к буферу — вставь вручную (Ctrl+V)");
    expect(app.byId("itemText").value).toBe("было");
    expect(app.requests.filter((r) => r.url === "/api/item")).toHaveLength(0);
  });

  it("given оверлей не отправился then результат проверки не ломается", async () => {
    const app = await itemApp(ITEM_OK, {
      "POST /api/overlay": () => {
        throw new Error("оверлей недоступен");
      },
    });

    // when
    app.byId("itemText").value = "I";
    await app.click("btnCheck");

    // then
    expect(app.byId("itemStatus").textContent).toBe("");
    expect(app.byId("itemResult").querySelector(".verdict").textContent).toBe("НУЖЕН");
    expect(app.requests.filter((r) => r.url === "/api/overlay")).toHaveLength(1);
  });
});

describe("виртуальная примерка предмета", () => {
  async function checkedApp(extraHandlers = {}) {
    const app = await itemApp(ITEM_OK, extraHandlers);
    app.byId("itemText").value = "  Меч  ";
    await app.click("btnCheck");
    return app;
  }

  it("given «Надеть виртуально» then шлёт текст, показывает слот и сбрасывает флаги загрузки", async () => {
    let appliedCalls = 0;
    const app = await checkedApp({
      "POST /api/apply": { ok: true, slot: "Оружие" },
      "GET /api/applied": () => {
        appliedCalls += 1;
        return appliedCalls === 1
          ? { ok: true, count: 0 }
          : { ok: true, count: 1, items: [{ slot: "Оружие", name: "Меч" }] };
      },
    });
    app.window.__analysisLoaded = true;
    app.window.__planLoaded = true;
    app.window.__devLoaded = true;

    // when
    await app.click("btnApply");

    // then
    const request = app.requests.find((r) => r.url === "/api/apply");
    expect(request.method).toBe("POST");
    expect(request.body).toEqual({ text: "Меч" });
    expect(app.byId("applyStatus").textContent).toBe("надет: Оружие");
    expect(app.window.__analysisLoaded).toBe(false);
    expect(app.window.__planLoaded).toBe(false);
    expect(app.window.__devLoaded).toBe(false);
    expect(appliedCalls).toBe(2);
    expect(app.byId("appliedBadge").classList.contains("hidden")).toBe(false);
  });

  it("given ошибка примерки with текстом then показывает его и не обновляет applied", async () => {
    const app = await checkedApp({
      "POST /api/apply": { ok: false, error: "не вышло надеть" },
    });
    app.window.__analysisLoaded = true;
    const appliedBefore = app.requests.filter((r) => r.url === "/api/applied").length;

    // when
    await app.click("btnApply");

    // then
    expect(app.byId("applyStatus").textContent).toBe("не вышло надеть");
    expect(app.window.__analysisLoaded).toBe(true);
    expect(app.requests.filter((r) => r.url === "/api/applied")).toHaveLength(appliedBefore);
  });

  it("given ошибка примерки без текста then пишет «не вышло»", async () => {
    const app = await checkedApp({ "POST /api/apply": { ok: false } });

    // when
    await app.click("btnApply");

    // then
    expect(app.byId("applyStatus").textContent).toBe("не вышло");
  });
});

describe("бейдж виртуально надетого", () => {
  it("given count > 0 then показывает бейдж с подсказкой по слотам", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/applied": {
          ok: true,
          count: 2,
          items: [
            { slot: "Ring 1", name: "A" },
            { slot: "Amulet", name: "B" },
          ],
        },
      },
    });

    // then
    const badge = app.byId("appliedBadge");
    expect(badge.classList.contains("hidden")).toBe(false);
    expect(badge.textContent).toBe("виртуально надето: 2 ✕");
    expect(badge.title).toBe("Ring 1: A\nAmulet: B");
  });

  it("given count = 0 или ошибка then бейдж скрыт", async () => {
    let app = await createApp();
    expect(app.byId("appliedBadge").classList.contains("hidden")).toBe(true);

    app = await createApp({
      handlers: { "GET /api/applied": { ok: false, count: 2 } },
    });
    expect(app.byId("appliedBadge").classList.contains("hidden")).toBe(true);
  });

  it("given клик по бейджу then снимает виртуальные предметы, сбрасывает флаги и перезагружает страницу", async () => {
    let appliedCalls = 0;
    const app = await createApp({
      handlers: {
        "GET /api/applied": () => {
          appliedCalls += 1;
          return appliedCalls === 1
            ? { ok: true, count: 1, items: [{ slot: "Ring 1", name: "A" }] }
            : { ok: true, count: 0 };
        },
        "POST /api/unapply": { ok: true },
      },
    });
    app.window.__analysisLoaded = true;
    app.window.__planLoaded = true;
    app.window.__devLoaded = true;

    // when
    await app.click("appliedBadge");

    // then
    const request = app.requests.find((r) => r.url === "/api/unapply");
    expect(request.method).toBe("POST");
    expect(request.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(request.body).toEqual({});
    expect(app.window.__analysisLoaded).toBe(false);
    expect(app.window.__planLoaded).toBe(false);
    expect(app.window.__devLoaded).toBe(false);
    expect(app.location.reload).toHaveBeenCalledTimes(1);
    expect(appliedCalls).toBe(2);
    expect(app.byId("appliedBadge").classList.contains("hidden")).toBe(true);
  });
});
