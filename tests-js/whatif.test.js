import { describe, expect, it } from "vitest";
import { createApp, flushPromises } from "./helpers/harness.js";

function whatifData(overrides = {}) {
  return {
    ok: true,
    before: { dps: 1000, ehp: 2000, life: 1500, es: 500, fire: 75, cold: 75, light: 75, chaos: 20 },
    after: { dps: 1100, ehp: 1990, life: 1500, es: 500, fire: 75, cold: 75, light: 75, chaos: 10 },
    delta_pct: { dps: 10.06, ehp: -0.5, life: 0, es: 0, fire: 0, cold: 0, light: 0, chaos: -10 },
    warnings: [],
    errors: [],
    ...overrides,
  };
}

function supportButton(app, label = "A → B") {
  const button = app.document.createElement("button");
  button.dataset.wi = "doc";
  button.dataset.kind = "support";
  button.dataset.label = label;
  app.byId("doctorBody").appendChild(button);
  return button;
}

async function makeWhatifApp(response) {
  return createApp({ handlers: { "POST /api/whatif": response } });
}

describe("кнопки «Примерить» и изменения", () => {
  it("given support-метка с одной стрелкой then шлёт old_gem/new_gem", async () => {
    const app = await makeWhatifApp(whatifData());
    const button = supportButton(app, " A → B ");

    // when
    await app.click(button);

    // then
    const request = app.requests.find((r) => r.url === "/api/whatif");
    expect(request.method).toBe("POST");
    expect(request.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(request.body).toEqual({
      changes: [{ kind: "support", old_gem: "A", new_gem: "B" }],
    });
  });

  it("given support-метка без стрелки или с двумя стрелками then пишет «не понял изменение»", async () => {
    const app = await makeWhatifApp(whatifData());

    // when: без стрелки
    await app.click(supportButton(app, "без стрелки"));
    expect(app.byId("doctorWhatif").textContent.trim()).toBe("не понял изменение");

    // when: две стрелки
    await app.click(supportButton(app, "A → B → C"));
    expect(app.byId("doctorWhatif").textContent.trim()).toBe("не понял изменение");

    // then
    expect(app.requests.filter((r) => r.url === "/api/whatif")).toHaveLength(0);
  });

  it.each([
    ["кольцо 1", "Ring 1"],
    ["кольцо 2", "Ring 2"],
    ["амулет", "Amulet"],
    ["перчатка", "перчатка"],
  ])("given слот %s then в what-if уходит %s", async (slotRu, slotEn) => {
    const app = await makeWhatifApp(whatifData());
    const button = app.document.createElement("button");
    button.dataset.wi = "doc";
    button.dataset.kind = "mod";
    button.dataset.slot = slotRu;
    button.dataset.label = "Мод · метка";
    app.byId("doctorBody").appendChild(button);

    // when
    await app.click(button);

    // then
    expect(app.requests.find((r) => r.url === "/api/whatif").body).toEqual({
      changes: [{ kind: "mod", slot: slotEn, label: "метка" }],
    });
  });

  it("given mod без слота и метки then шлёт пустые строки", async () => {
    const app = await makeWhatifApp(whatifData());
    const button = app.document.createElement("button");
    button.dataset.wi = "doc";
    button.dataset.kind = "mod";
    app.byId("doctorBody").appendChild(button);

    // when
    await app.click(button);

    // then
    expect(app.requests.find((r) => r.url === "/api/whatif").body).toEqual({
      changes: [{ kind: "mod", slot: "", label: "" }],
    });
  });

  it("given неизвестный kind then ничего не отправляет", async () => {
    const app = await makeWhatifApp(whatifData());
    const button = app.document.createElement("button");
    button.dataset.wi = "doc";
    button.dataset.kind = "unknown";
    app.byId("doctorBody").appendChild(button);

    // when
    await app.click(button);

    // then
    expect(app.byId("doctorWhatif").textContent.trim()).toBe("не понял изменение");
    expect(app.requests.filter((r) => r.url === "/api/whatif")).toHaveLength(0);
  });
});

describe("запрос и ошибки what-if", () => {
  it("given запрос ещё идёт then показывает статус расчёта", async () => {
    let resolveWhatif;
    const app = await makeWhatifApp(() => new Promise((resolve) => {
      resolveWhatif = resolve;
    }));

    // when
    await app.click(supportButton(app));

    // then
    expect(app.byId("doctorWhatif").textContent.trim()).toBe("считаю «было → стало» через PoB…");
    resolveWhatif(whatifData());
    await flushPromises();
    expect(app.byId("doctorWhatif").textContent).toContain("Было → Стало");
  });

  it("given ошибка what-if с текстом then показывает его", async () => {
    const app = await makeWhatifApp({ ok: false, error: "нет PoB" });

    // when
    await app.click(supportButton(app));

    // then
    expect(app.byId("doctorWhatif").textContent.trim()).toBe("нет PoB");
  });

  it("given ошибка what-if без текста then пишет «не получилось»", async () => {
    const app = await makeWhatifApp({ ok: false });

    // when
    await app.click(supportButton(app));

    // then
    expect(app.byId("doctorWhatif").textContent.trim()).toBe("не получилось");
  });
});

describe("таблица «Было → Стало»", () => {
  it("given безопасный выгодный расчёт then зелёный бейдж, 8 строк и форматы чисел", async () => {
    const data = whatifData();
    const app = await makeWhatifApp(data);

    // when
    await app.click(supportButton(app));

    // then
    const box = app.byId("doctorWhatif");
    expect(box.querySelector(".wi-title").textContent).toBe("Было → Стало");
    expect(box.querySelector(".wi-badge").textContent).toBe("✅ Выгодно · Безопасно");
    expect(box.querySelector(".wi-badge").classList.contains("good")).toBe(true);
    expect(box.querySelectorAll(".wi-warn")).toHaveLength(0);

    const headers = [...box.querySelectorAll("table th")].map((x) => x.textContent);
    expect(headers).toEqual(["ПОКАЗАТЕЛЬ", "БЫЛО", "СТАЛО", "Δ"]);
    const rows = [...box.querySelectorAll("table tr")].slice(1);
    expect(rows).toHaveLength(8);
    expect(rows.map((tr) => tr.querySelector("td").textContent)).toEqual([
      "Урон (DPS)", "EHP", "Жизнь", "Энергощит", "Огонь", "Холод", "Молния", "Хаос",
    ]);

    const fmt = (v) => Number(v || 0).toLocaleString("ru-RU", { maximumFractionDigits: 1 });
    const dstRow = rows[0].querySelectorAll("td");
    expect(dstRow[1].textContent).toBe(fmt(data.before.dps));
    expect(dstRow[2].textContent).toBe(fmt(data.after.dps));
    expect(dstRow[3].textContent).toBe("+10.1%");
    expect(dstRow[3].getAttribute("style")).toBe("color:var(--green)");
    expect(rows[1].querySelectorAll("td")[3].textContent).toBe("-0.5%");
    expect(rows[1].querySelectorAll("td")[3].getAttribute("style")).toBe("color:var(--red)");
    expect(rows[2].querySelectorAll("td")[3].textContent).toBe("0.0%");
    expect(rows[2].querySelectorAll("td")[3].getAttribute("style")).toBe("color:var(--muted)");
    expect(rows[7].querySelectorAll("td")[3].textContent).toBe("-10.0%");
    expect(rows[7].querySelectorAll("td")[3].getAttribute("style")).toBe("color:var(--red)");
  });

  it("given предупреждение then бейдж риска главнее выгоды, показывает предупреждения и ошибки", async () => {
    const data = whatifData({
      warnings: [{ message: "Опасно <1>" }, { message: "второе" }],
      errors: [{ error: "ошибка расчёта" }, { code: 1 }],
    });
    const app = await makeWhatifApp(data);

    // when
    await app.click(supportButton(app));

    // then
    const box = app.byId("doctorWhatif");
    const badge = box.querySelector(".wi-badge");
    expect(badge.classList.contains("bad")).toBe(true);
    expect(badge.textContent).toBe("⚠ Риск: Опасно <1>");
    const warns = [...box.querySelectorAll(".wi-warn")].map((x) => x.textContent);
    expect(warns).toEqual([
      "⚠ Опасно <1>",
      "⚠ второе",
      "ошибка расчёта",
      '{"code":1}',
    ]);
  });

  it("given нет прироста DPS then нейтральный бейдж", async () => {
    const data = whatifData({
      delta_pct: { dps: 0.05, ehp: 0, life: 0, es: 0, fire: 0, cold: 0, light: 0, chaos: 0 },
    });
    const app = await makeWhatifApp(data);

    // when
    await app.click(supportButton(app));

    // then
    const badge = app.byId("doctorWhatif").querySelector(".wi-badge");
    expect(badge.classList.contains("neutral")).toBe(true);
    expect(badge.textContent).toBe("Без изменений");
  });

  it("given резистентности ниже 75 then их строка красная даже при приросте", async () => {
    const data = whatifData({
      before: { dps: 1, ehp: 1, life: 1, es: 1, fire: 70, cold: 70, light: 70, chaos: 1 },
      after: { dps: 1, ehp: 1, life: 1, es: 1, fire: 74, cold: 74, light: 74, chaos: 1 },
      delta_pct: { dps: 0, ehp: 0, life: 0, es: 0, fire: 10, cold: 0, light: 5, chaos: 0 },
    });
    const app = await makeWhatifApp(data);

    // when
    await app.click(supportButton(app));

    // then
    const rows = [...app.byId("doctorWhatif").querySelectorAll("table tr")].slice(1);
    for (const index of [4, 5, 6]) {
      expect(rows[index].querySelectorAll("td")[3].getAttribute("style"))
        .toBe("color:var(--red)");
    }
    expect(rows[4].querySelectorAll("td")[3].textContent).toBe("+10.0%");
    expect(rows[5].querySelectorAll("td")[3].textContent).toBe("0.0%");
    expect(rows[6].querySelectorAll("td")[3].textContent).toBe("+5.0%");
  });

  it("given пустые значения before/after then печатает нули", async () => {
    const data = whatifData({
      before: {},
      after: { dps: null },
      delta_pct: { dps: 0, ehp: 0, life: 0, es: 0, fire: 0, cold: 0, light: 0, chaos: 0 },
    });
    const app = await makeWhatifApp(data);

    // when
    await app.click(supportButton(app));

    // then
    const rows = [...app.byId("doctorWhatif").querySelectorAll("table tr")].slice(1);
    expect(rows[0].querySelectorAll("td")[1].textContent).toBe("0");
    expect(rows[0].querySelectorAll("td")[2].textContent).toBe("0");
  });
});
