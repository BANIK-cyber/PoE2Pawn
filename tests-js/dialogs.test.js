import { describe, expect, it } from "vitest";
import { createApp, flushPromises } from "./helpers/harness.js";

describe("диалог «Загрузить билд»", () => {
  it("given кнопка «＋ билд» then очищает статус и открывает диалог, «Отмена» закрывает", async () => {
    const app = await createApp();
    app.byId("importStatus").textContent = "старое";

    // when
    await app.click("btnImport");

    // then
    expect(app.byId("importStatus").textContent).toBe("");
    expect(app.byId("dlgImport").open).toBe(true);

    // when
    await app.click("btnImportCancel");

    // then
    expect(app.byId("dlgImport").open).toBe(false);
  });

  it("given пустой текст then пишет «пусто» и не шлёт запрос", async () => {
    const app = await createApp();
    await app.click("btnImport");
    app.byId("importText").value = "   ";

    // when
    await app.click("btnImportOk");

    // then
    expect(app.byId("importStatus").textContent).toBe("пусто");
    expect(app.requests.filter((r) => r.url === "/api/import")).toHaveLength(0);
  });

  it.each([
    ["https://pastebin.com/x", { path: "https://pastebin.com/x" }],
    ["C:\\builds\\Build.XML", { path: "C:\\builds\\Build.XML" }],
    ["eJabc", { code: "eJabc" }],
  ])("given ввод %s then шлёт подходящее тело, закрывает диалог и перезагружает страницу", async (raw, expectedBody) => {
    const app = await createApp({
      handlers: { "POST /api/import": { ok: true, title: "Мой билд" } },
    });
    await app.click("btnImport");
    app.byId("importText").value = `  ${raw}  `;
    app.state.analysisLoaded = true;
    app.state.planLoaded = true;
    app.state.devLoaded = true;

    // when
    await app.click("btnImportOk");

    // then
    const request = app.requests.find((r) => r.url === "/api/import");
    expect(request.method).toBe("POST");
    expect(request.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(request.body).toEqual(expectedBody);
    expect(app.byId("importStatus").textContent).toBe("загружено: Мой билд");
    expect(app.byId("dlgImport").open).toBe(false);
    expect(app.state.analysisLoaded).toBe(false);
    expect(app.state.planLoaded).toBe(false);
    expect(app.state.devLoaded).toBe(false);
    expect(app.location.reload).toHaveBeenCalledTimes(1);
  });

  it("given импорт идёт then показывает «разбираю…»", async () => {
    let resolveImport;
    const app = await createApp({
      handlers: {
        "POST /api/import": () => new Promise((resolve) => {
          resolveImport = resolve;
        }),
      },
    });
    await app.click("btnImport");
    app.byId("importText").value = "eJ";

    // when
    await app.click("btnImportOk");

    // then
    expect(app.byId("importStatus").textContent).toBe("разбираю…");
    resolveImport({ ok: true, title: "Т" });
    await flushPromises();
    expect(app.location.reload).toHaveBeenCalledTimes(1);
  });

  it("given ошибка импорта then показывает текст или заглушку и не перезагружает", async () => {
    let app = await createApp({
      handlers: { "POST /api/import": { ok: false, error: "плохой код" } },
    });
    await app.click("btnImport");
    app.byId("importText").value = "eJ";
    await app.click("btnImportOk");
    expect(app.byId("importStatus").textContent).toBe("плохой код");
    expect(app.byId("dlgImport").open).toBe(true);
    expect(app.location.reload).not.toHaveBeenCalled();

    app = await createApp({
      handlers: { "POST /api/import": { ok: false } },
    });
    await app.click("btnImport");
    app.byId("importText").value = "eJ";
    await app.click("btnImportOk");
    expect(app.byId("importStatus").textContent).toBe("не получилось");
  });
});

describe("диалог «История билдов»", () => {
  const ITEMS = Array.from({ length: 13 }, (_, i) => ({
    path: `/p${i + 1}`,
    title: `Билд ${i + 1}`,
    source: `источник ${i + 1}`,
    added: `добавлен ${i + 1}`,
  }));

  it("given история открыта then показывает «читаю…», потом первые 12 записей", async () => {
    let resolveHistory;
    const app = await createApp({
      handlers: {
        "GET /api/history": () => new Promise((resolve) => {
          resolveHistory = resolve;
        }),
      },
    });

    // when
    await app.click("btnHistory");

    // then
    expect(app.byId("historyList").textContent).toBe("читаю…");
    expect(app.byId("dlgHistory").open).toBe(true);

    resolveHistory({ items: ITEMS });
    await flushPromises();

    // then
    const rows = [...app.byId("historyList").querySelectorAll(".row-item")];
    expect(rows).toHaveLength(12);
    expect(rows[0].dataset.path).toBe("/p1");
    expect(rows[0].querySelector(".t").textContent).toBe("1. Билд 1");
    expect(rows[0].querySelector(".val").textContent).toBe("источник 1");
    expect(rows[0].querySelector(".d").textContent).toBe("добавлен 1");
    expect(rows[11].dataset.path).toBe("/p12");

    // when
    await app.click("btnHistoryClose");

    // then
    expect(app.byId("dlgHistory").open).toBe(false);
  });

  it("given пустая история then пишет «пусто»", async () => {
    const app = await createApp({
      handlers: { "GET /api/history": { items: [] } },
    });

    // when
    await app.click("btnHistory");

    // then
    expect(app.byId("historyList").textContent.trim()).toBe("пусто");
  });

  it("given клик по записи then шлёт switch с путём и перезагружает страницу", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/history": { items: ITEMS.slice(0, 2) },
        "POST /api/switch": { ok: true },
      },
    });
    await app.click("btnHistory");

    // when
    await app.click(app.byId("historyList").querySelectorAll(".row-item")[1]);

    // then
    const request = app.requests.find((r) => r.url === "/api/switch");
    expect(request.method).toBe("POST");
    expect(request.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(request.body).toEqual({ path: "/p2" });
    expect(app.location.reload).toHaveBeenCalledTimes(1);
  });

  it("given switch не удался then не перезагружает страницу", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/history": { items: ITEMS.slice(0, 1) },
        "POST /api/switch": { ok: false },
      },
    });
    await app.click("btnHistory");

    // when
    await app.click(app.byId("historyList").querySelector(".row-item"));

    // then
    expect(app.location.reload).not.toHaveBeenCalled();
  });
});

describe("диалог «Журнал»", () => {
  it("given кнопка «лог» then «читаю…», открывает диалог и печатает текст", async () => {
    let resolveLog;
    const app = await createApp({
      handlers: {
        "GET /api/log": () => new Promise((resolve) => {
          resolveLog = resolve;
        }),
      },
    });

    // when
    await app.click("btnLog");

    // then
    expect(app.byId("logText").textContent).toBe("читаю…");
    expect(app.byId("dlgLog").open).toBe(true);

    resolveLog({ text: "строка <лога>" });
    await flushPromises();
    expect(app.byId("logText").textContent).toBe("строка <лога>");

    // when
    await app.click("btnLogClose");

    // then
    expect(app.byId("dlgLog").open).toBe(false);
  });

  it("given пустой лог then пишет «пусто»", async () => {
    const app = await createApp({
      handlers: { "GET /api/log": {} },
    });

    // when
    await app.click("btnLog");

    // then
    expect(app.byId("logText").textContent).toBe("пусто");
  });
});

describe("шапка: обновить, базы, оверлей", () => {
  it("given «обновить» удалось then пишет новый заголовок и перезагружает", async () => {
    const app = await createApp({
      handlers: { "POST /api/reload": { ok: true, title: "Новый билд" } },
    });

    // when
    await app.click("btnReload");

    // then
    expect(app.byId("buildLine").textContent).toBe("Новый билд");
    expect(app.location.reload).toHaveBeenCalledTimes(1);
  });

  it("given «обновить» не удалось then ничего не делает", async () => {
    const app = await createApp({
      handlers: { "POST /api/reload": { ok: false } },
    });

    // when
    await app.click("btnReload");

    // then
    expect(app.byId("buildLine").textContent).toBe("Ведьма · Инферналист · 90 ур.");
    expect(app.location.reload).not.toHaveBeenCalled();
  });

  it("given «базы» then показывает «собираю…», потом alert с числом баз и камней", async () => {
    let resolveRebuild;
    const app = await createApp({
      handlers: {
        "POST /api/rebuild": () => new Promise((resolve) => {
          resolveRebuild = resolve;
        }),
      },
    });

    // when
    await app.click("btnBases");

    // then
    expect(app.byId("btnBases").textContent).toBe("собираю…");
    resolveRebuild({ ok: true, bases: 10, gems: 20 });
    await flushPromises();

    // then
    expect(app.byId("btnBases").textContent).toBe("базы");
    expect(app.alert).toHaveBeenCalledWith("баз: 10, камней: 20");
  });

  it("given «базы» с ошибкой then alert с текстом или «не вышло»", async () => {
    let app = await createApp({
      handlers: { "POST /api/rebuild": { ok: false, error: "нет данных" } },
    });

    // when
    await app.click("btnBases");

    // then
    expect(app.alert).toHaveBeenCalledWith("нет данных");

    app = await createApp({
      handlers: { "POST /api/rebuild": { ok: false } },
    });

    // when
    await app.click("btnBases");

    // then
    expect(app.alert).toHaveBeenCalledWith("не вышло");
  });

  it("given настройки оверлея выключены then кнопки показывают выключенное состояние", async () => {
    // when
    const app = await createApp({
      handlers: {
        "GET /api/overlay/settings": { ok: true, overlayEnabled: false, overlayLocked: false },
      },
    });

    // then
    expect(app.byId("btnOverlay").textContent).toBe("оверлей: выкл");
    expect(app.byId("btnLock").textContent).toBe("перетаскивается");
  });

  it("given настройки оверлея недоступны then кнопки остаются с исходными текстами", async () => {
    // when
    const app = await createApp({
      handlers: {
        "GET /api/overlay/settings": { ok: false },
      },
    });

    // then
    expect(app.byId("btnOverlay").textContent).toBe("оверлей: вкл");
    expect(app.byId("btnLock").textContent).toBe("закреплён");
  });

  it("given клик по оверлею then инвертирует enabled и обновляет кнопку", async () => {
    let getCalls = 0;
    const app = await createApp({
      handlers: {
        "GET /api/overlay/settings": () => {
          getCalls += 1;
          return { ok: true, overlayEnabled: getCalls !== 2, overlayLocked: true };
        },
        "POST /api/overlay/settings": { ok: true },
      },
    });

    // when
    await app.click("btnOverlay");

    // then
    const request = app.requests.find((r) => r.url === "/api/overlay/settings" && r.method === "POST");
    expect(request.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(request.body).toEqual({ enabled: true });
    expect(getCalls).toBe(3);
    expect(app.byId("btnOverlay").textContent).toBe("оверлей: вкл");
  });

  it("given клик по замку then инвертирует locked и обновляет кнопку", async () => {
    let getCalls = 0;
    const app = await createApp({
      handlers: {
        "GET /api/overlay/settings": () => {
          getCalls += 1;
          return { ok: true, overlayEnabled: true, overlayLocked: getCalls === 2 ? false : true };
        },
        "POST /api/overlay/settings": { ok: true },
      },
    });

    // when
    await app.click("btnLock");

    // then
    const request = app.requests.find((r) => r.url === "/api/overlay/settings" && r.method === "POST");
    expect(request.body).toEqual({ locked: true });
    expect(getCalls).toBe(3);
    expect(app.byId("btnLock").textContent).toBe("закреплён");
  });
});

describe("диалог «Настройки»", () => {
  it("given настройки получены then заполняет поля, подсказку и открывает диалог", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/settings": {
          pobPath: "C:/PoB",
          league: "Standard",
          divineRate: 200,
          pobAvailable: true,
          effectivePob: "C:/Eff",
        },
        "GET /api/rates": { ok: true, rate: 200, source: "manual", updatedAt: null },
      },
    });
    app.byId("setStatus").textContent = "старое";

    // when
    await app.click("btnSettings");

    // then
    expect(app.byId("setPobPath").value).toBe("C:/PoB");
    expect(app.byId("setLeague").value).toBe("Standard");
    expect(app.byId("setDivineRate").value).toBe("200");
    expect(app.byId("setPobHint").textContent).toBe("PoB работает: C:/Eff");
    expect(app.byId("setRatesHint").textContent)
      .toBe("Авто-курс: 200 (источник: manual, обновлён: —)");
    expect(app.byId("setStatus").textContent).toBe("");
    expect(app.byId("dlgSettings").open).toBe(true);
    expect(app.requests.filter((r) => r.url === "/api/rates")).toHaveLength(1);

    // when
    await app.click("btnSettingsClose");

    // then
    expect(app.byId("dlgSettings").open).toBe(false);
  });

  it("given pobPath пуст then берёт effectivePob, нулевой курс показывает пустым", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/settings": {
          pobPath: "",
          league: "",
          divineRate: 0,
          pobAvailable: true,
          effectivePob: "C:/Eff",
        },
        "GET /api/rates": { ok: true, rate: 0, source: "unavailable", updatedAt: null },
      },
    });

    // when
    await app.click("btnSettings");

    // then
    expect(app.byId("setPobPath").value).toBe("C:/Eff");
    expect(app.byId("setLeague").value).toBe("");
    expect(app.byId("setDivineRate").value).toBe("");
    expect(app.byId("setRatesHint").textContent)
      .toBe("Авто-курс: нет данных (источник: unavailable)");
    expect(app.requests.filter((r) => r.url === "/api/rates")).toHaveLength(1);
  });

  it("given PoB не найден then подсказка с ошибкой и без неё", async () => {
    let app = await createApp({
      handlers: {
        "GET /api/settings": {
          pobAvailable: false,
          pobError: "нет папки",
          effectivePob: "C:/Eff",
        },
        "GET /api/rates": {
          ok: true,
          rate: 150,
          source: "trade-exchange",
          updatedAt: "2026-12-14T12:00:00",
        },
      },
    });

    // when
    await app.click("btnSettings");

    // then
    expect(app.byId("setPobHint").textContent)
      .toBe("PoB не найден: нет папки — укажи папку вручную");
    expect(app.byId("setRatesHint").textContent)
      .toBe("Авто-курс: 150 (источник: trade-exchange, обновлён: 2026-12-14T12:00:00)");
    expect(app.requests.filter((r) => r.url === "/api/rates")).toHaveLength(1);

    app = await createApp({
      handlers: {
        "GET /api/settings": { pobAvailable: false },
        "GET /api/rates": { ok: true, rate: 0, source: "unavailable", updatedAt: null },
      },
    });

    // when
    await app.click("btnSettings");

    // then
    expect(app.byId("setPobHint").textContent)
      .toBe("PoB не найден — укажи папку вручную");
    expect(app.byId("setRatesHint").textContent)
      .toBe("Авто-курс: нет данных (источник: unavailable)");
    expect(app.requests.filter((r) => r.url === "/api/rates")).toHaveLength(1);
  });

  it("given сохранение настроек then шлёт обрезанные поля и числовой курс", async () => {
    const app = await createApp({
      handlers: {
        "POST /api/settings": { ok: true, restart: false },
        "GET /api/rates": { ok: true, rate: 215.5, source: "manual", updatedAt: null },
      },
    });
    app.byId("setPobPath").value = "  C:/PoB  ";
    app.byId("setLeague").value = "  Standard  ";
    app.byId("setDivineRate").value = "215.5";

    // when
    await app.click("btnSettingsSave");

    // then
    const request = app.requests.find((r) => r.url === "/api/settings" && r.method === "POST");
    expect(request.method).toBe("POST");
    expect(request.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(request.body).toEqual({
      pobPath: "C:/PoB",
      league: "Standard",
      divineRate: 215.5,
    });
    expect(app.byId("setStatus").textContent).toBe("сохранено");
    expect(app.byId("setRatesHint").textContent)
      .toBe("Авто-курс: 215.5 (источник: manual, обновлён: —)");
    expect(app.requests.filter((r) => r.url === "/api/rates")).toHaveLength(1);
  });

  it("given пустые поля и нечисловой курс then шлёт пустые строки и 0", async () => {
    const app = await createApp({
      handlers: {
        "POST /api/settings": { ok: true, restart: true },
        "GET /api/rates": { ok: true, rate: 215.5, source: "manual", updatedAt: null },
      },
    });
    app.byId("setPobPath").value = "   ";
    app.byId("setLeague").value = "   ";
    app.byId("setDivineRate").value = "не число";

    // when
    await app.click("btnSettingsSave");

    // then
    expect(app.requests.find((r) => r.url === "/api/settings" && r.method === "POST").body)
      .toEqual({ pobPath: "", league: "", divineRate: 0 });
    expect(app.byId("setStatus").textContent).toBe("сохранено, нужен перезапуск");
    expect(app.byId("setRatesHint").textContent)
      .toBe("Авто-курс: 215.5 (источник: manual, обновлён: —)");
    expect(app.requests.filter((r) => r.url === "/api/rates")).toHaveLength(1);
  });

  it("given сохранение не удалось then пишет «не сохранилось»", async () => {
    const app = await createApp({
      handlers: { "POST /api/settings": { ok: false } },
    });

    // when
    await app.click("btnSettingsSave");

    // then
    expect(app.byId("setStatus").textContent).toBe("не сохранилось");
    expect(app.requests.filter((r) => r.url === "/api/rates")).toHaveLength(0);
  });

  it.each([
    [
      "свежий кэш трейда",
      { ok: true, rate: 150, source: "trade-exchange", updatedAt: "2026-12-14T12:00:00" },
      "Авто-курс: 150 (источник: trade-exchange, обновлён: 2026-12-14T12:00:00)",
    ],
    [
      "источник poe2scout",
      { ok: true, rate: 123.5, source: "poe2scout", updatedAt: "2026-12-14T12:00:00+03:00" },
      "Авто-курс: 123.5 (источник: poe2scout, обновлён: 2026-12-14T12:00:00+03:00)",
    ],
    [
      "пустой updatedAt",
      { ok: true, rate: 150, source: "trade-exchange", updatedAt: "" },
      "Авто-курс: 150 (источник: trade-exchange, обновлён: —)",
    ],
    [
      "updatedAt отсутствует",
      { ok: true, rate: 150, source: "trade-exchange" },
      "Авто-курс: 150 (источник: trade-exchange, обновлён: —)",
    ],
    [
      "нулевой курс",
      { ok: true, rate: 0, source: "unavailable", updatedAt: null },
      "Авто-курс: нет данных (источник: unavailable)",
    ],
    [
      "отрицательный курс",
      { ok: true, rate: -1, source: "manual", updatedAt: null },
      "Авто-курс: нет данных (источник: unavailable)",
    ],
    [
      "ответ ok ложь",
      { ok: false, rate: 10, source: "manual", updatedAt: null },
      "Авто-курс: нет данных (источник: unavailable)",
    ],
  ])("given открытие настроек с курсом: %s then показывает строку по ответу", async (_name, rates, expected) => {
    const app = await createApp({
      handlers: {
        "GET /api/settings": {
          pobPath: "C:/PoB",
          league: "Standard",
          divineRate: 0,
          pobAvailable: true,
          effectivePob: "C:/Eff",
        },
        "GET /api/rates": rates,
      },
    });

    // when
    await app.click("btnSettings");

    // then
    expect(app.byId("setRatesHint").textContent).toBe(expected);
    expect(app.requests.filter((r) => r.url === "/api/rates")).toHaveLength(1);
  });

  it("given настройки открыты then успешное сохранение запрашивает курс заново и обновляет строку", async () => {
    let rates = {
      ok: true,
      rate: 150,
      source: "trade-exchange",
      updatedAt: "2026-12-14T12:00:00",
    };
    const app = await createApp({
      handlers: {
        "GET /api/settings": {
          pobPath: "C:/PoB",
          league: "Standard",
          divineRate: 0,
          pobAvailable: true,
          effectivePob: "C:/Eff",
        },
        "GET /api/rates": () => rates,
        "POST /api/settings": { ok: true, restart: false },
      },
    });
    await app.click("btnSettings");
    expect(app.byId("setRatesHint").textContent)
      .toBe("Авто-курс: 150 (источник: trade-exchange, обновлён: 2026-12-14T12:00:00)");
    rates = { ok: true, rate: 215.5, source: "manual", updatedAt: null };

    // when
    await app.click("btnSettingsSave");

    // then
    expect(app.byId("setRatesHint").textContent)
      .toBe("Авто-курс: 215.5 (источник: manual, обновлён: —)");
    expect(app.byId("setStatus").textContent).toBe("сохранено");
    expect(app.requests.filter((r) => r.url === "/api/rates")).toHaveLength(2);
  });

  it("given ручной курс задан then авто-курс не перезаписывает поле ручного курса", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/settings": {
          pobPath: "C:/PoB",
          league: "Standard",
          divineRate: 200,
          pobAvailable: true,
          effectivePob: "C:/Eff",
        },
        "GET /api/rates": {
          ok: true,
          rate: 150,
          source: "trade-exchange",
          updatedAt: "2026-12-14T12:00:00",
        },
      },
    });

    // when
    await app.click("btnSettings");

    // then
    expect(app.byId("setDivineRate").value).toBe("200");
    expect(app.byId("setRatesHint").textContent)
      .toBe("Авто-курс: 150 (источник: trade-exchange, обновлён: 2026-12-14T12:00:00)");
  });
});

describe("диалог «Первый запуск»", () => {
  it("given билда нет then открывает первый запуск, «Позже» закрывает", async () => {
    // when
    const app = await createApp({
      handlers: { "GET /api/build": { ok: false } },
    });

    // then
    expect(app.byId("dlgWelcome").open).toBe(true);

    // when
    await app.click("btnWelcomeSkip");

    // then
    expect(app.byId("dlgWelcome").open).toBe(false);
    expect(app.requests.filter((r) => r.method === "POST")).toHaveLength(0);
  });

  it("given билд есть then первый запуск не показывается", async () => {
    // when
    const app = await createApp();

    // then
    expect(app.byId("dlgWelcome").open).toBe(false);
  });

  it("given пустой код в первом запуске then пишет «вставь код»", async () => {
    const app = await createApp({
      handlers: { "GET /api/build": { ok: false } },
    });
    app.byId("welcomeCode").value = "   ";

    // when
    await app.click("btnWelcomeOk");

    // then
    expect(app.byId("welcomeStatus").textContent).toBe("вставь код");
    expect(app.requests.filter((r) => r.url === "/api/import")).toHaveLength(0);
  });

  it("given код в первом запуске then показывает «загружаю…» и перезагружает после успеха", async () => {
    let resolveImport;
    const app = await createApp({
      handlers: {
        "GET /api/build": { ok: false },
        "POST /api/import": () => new Promise((resolve) => {
          resolveImport = resolve;
        }),
      },
    });
    app.byId("welcomeCode").value = "  eJcode  ";

    // when
    await app.click("btnWelcomeOk");

    // then
    expect(app.byId("welcomeStatus").textContent).toBe("загружаю…");
    const request = app.requests.find((r) => r.url === "/api/import");
    expect(request.method).toBe("POST");
    expect(request.body).toEqual({ code: "eJcode" });

    resolveImport({ ok: true });
    await flushPromises();
    expect(app.location.reload).toHaveBeenCalledTimes(1);
  });

  it("given ошибка импорта в первом запуске then показывает текст или заглушку", async () => {
    let app = await createApp({
      handlers: {
        "GET /api/build": { ok: false },
        "POST /api/import": { ok: false, error: "плохой код" },
      },
    });
    app.byId("welcomeCode").value = "eJ";

    // when
    await app.click("btnWelcomeOk");

    // then
    expect(app.byId("welcomeStatus").textContent).toBe("плохой код");
    expect(app.location.reload).not.toHaveBeenCalled();

    app = await createApp({
      handlers: {
        "GET /api/build": { ok: false },
        "POST /api/import": { ok: false },
      },
    });
    app.byId("welcomeCode").value = "eJ";

    // when
    await app.click("btnWelcomeOk");

    // then
    expect(app.byId("welcomeStatus").textContent).toBe("не получилось");
  });
});
