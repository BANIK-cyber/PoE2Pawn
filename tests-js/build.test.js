import { describe, expect, it } from "vitest";
import { createApp, flushPromises } from "./helpers/harness.js";

const BUILD = {
  ok: true,
  class: "Ведьма",
  ascendancy: "Инферналист",
  level: 90,
  slots: [
    { slot: "weapon_1", rarity: "Unique" },
    { slot: "ring_1", rarity: "Normal" },
  ],
};

const ADVICE = {
  problems: [
    { severity: "high", title: "Мало жизни", detail: "подними жизнь" },
    { severity: "mid", title: "Холод", detail: "холод 74%" },
  ],
  rows: [
    {
      slot: "weapon_1",
      display: "Оружие",
      name: "Меч <1>",
      base: "База",
      issues: ["в порядке", "мало", "", null],
    },
    { slot: "ring_1", name: "пусто", issues: [] },
  ],
  life: 1234.6,
  es: 300.2,
  pool: 1534.8,
  ehp: 5000.4,
  fire: 75,
  cold: 74.9,
  light: 80,
  chaos: 10,
};

const EMPTY_ADVICE = {
  problems: [],
  rows: [],
  life: 0,
  es: 0,
  pool: 0,
  ehp: 0,
  fire: 0,
  cold: 0,
  light: 0,
  chaos: 0,
};

function statCards(app) {
  return [...app.byId("buildStats").querySelectorAll(".card")].map((card) => ({
    key: card.querySelector(".k").textContent,
    value: card.querySelector(".v").textContent,
    style: card.querySelector(".v").getAttribute("style"),
  }));
}

describe("загрузка билда", () => {
  it("given заполненные build и advice then шапка, карточки, проблемы, снаряжение и статус отрисованы", async () => {
    // when
    const app = await createApp({
      handlers: { "GET /api/build": BUILD, "GET /api/advice": ADVICE },
    });

    // then
    expect(app.requests.slice(0, 2).map((r) => r.url)).toEqual(["/api/build", "/api/advice"]);
    expect(app.byId("buildLine").textContent).toBe("Ведьма · Инферналист · 90 ур.");

    const cards = statCards(app);
    expect(cards).toHaveLength(9);
    expect(cards.find((c) => c.key === "ЖИЗНЬ").value).toBe("1235");
    expect(cards.find((c) => c.key === "ЭНЕРГОЩИТ").value).toBe("300");
    expect(cards.find((c) => c.key === "ПУЛ").value).toBe("1535");
    expect(cards.find((c) => c.key === "EHP").value).toBe("5000");
    expect(cards.find((c) => c.key === "ОГОНЬ").value).toBe("75%");
    expect(cards.find((c) => c.key === "ОГОНЬ").style).toBe("color:var(--green)");
    expect(cards.find((c) => c.key === "ХОЛОД").value).toBe("75%");
    expect(cards.find((c) => c.key === "ХОЛОД").style).toBe("color:var(--red)");
    expect(cards.find((c) => c.key === "МОЛНИЯ").style).toBe("color:var(--green)");
    expect(cards.find((c) => c.key === "ХАОС").style).toBeNull();
    expect(cards.find((c) => c.key === "ПРОБЛЕМ").value).toBe("2");
    expect(cards.find((c) => c.key === "ПРОБЛЕМ").style).toBe("color:var(--red)");

    const problems = [...app.byId("problems").querySelectorAll(".row-item")];
    expect(problems).toHaveLength(2);
    expect(problems[0].classList.contains("high")).toBe(true);
    expect(problems[0].querySelector(".t").textContent).toBe("Мало жизни");
    expect(problems[0].querySelector(".val").textContent).toBe("важно");
    expect(problems[0].querySelector(".d").textContent).toBe("подними жизнь");
    expect(problems[1].classList.contains("mid")).toBe(true);
    expect(problems[1].querySelector(".val").textContent).toBe("средне");

    const gear = [...app.byId("gear").querySelectorAll(".gear-row")];
    expect(gear).toHaveLength(2);
    expect(gear[0].querySelector(".slot").textContent).toBe("Оружие");
    expect(gear[0].querySelector(".it").textContent).toBe("Меч <1>");
    expect(gear[0].querySelector(".it").className).toContain("rarity-unique");
    expect(gear[0].querySelector(".base").textContent).toBe("База");
    expect(gear[0].querySelector(".tags").textContent).toBe("мало");
    expect(gear[1].classList.contains("empty")).toBe(true);
    expect(gear[1].querySelector(".slot").textContent).toBe("ring_1");
    expect(gear[1].querySelector(".it").textContent).toBe("пусто");
    expect(gear[1].querySelector(".tags")).toBeNull();

    expect(app.byId("statusLeft").textContent).toBe("Ведьма · Инферналист · 90 ур.");
    expect(app.byId("statusRight").textContent).toBe("жизнь 1235 · ES 300 · проблем 2");
  });

  it("given пустые advice и слоты then показывает «Проблем не видно» и «нет данных»", async () => {
    // when
    const app = await createApp({
      handlers: {
        "GET /api/build": { ok: true, class: "Ведьма", ascendancy: "Инферналист", level: 1 },
        "GET /api/advice": EMPTY_ADVICE,
      },
    });

    // then
    expect(app.byId("problems").textContent.trim()).toBe("Проблем не видно");
    expect(app.byId("gear").textContent.trim()).toBe("нет данных");
    expect(statCards(app).find((c) => c.key === "ПРОБЛЕМ").style).toBe("color:var(--green)");
    expect(app.byId("statusRight").textContent).toBe("жизнь 0 · ES 0 · проблем 0");
  });

  it("given build не загружен then пишет об ошибке и показывает первый запуск", async () => {
    // when
    const app = await createApp({
      handlers: { "GET /api/build": { ok: false }, "GET /api/advice": EMPTY_ADVICE },
    });

    // then
    expect(app.byId("buildLine").textContent).toBe("Билд не загружен");
    expect(app.byId("buildStats").innerHTML).toBe("");
    expect(app.byId("gear").innerHTML).toBe("");
    expect(app.byId("dlgWelcome").open).toBe(true);
    expect(app.requests.filter((r) => r.url === "/api/build")).toHaveLength(2);
  });

  it("given API недоступен при открытии then показывает текст ошибки вместо падения", async () => {
    // when
    const app = await createApp({
      handlers: {
        "GET /api/build": () => {
          throw new Error("сеть лежит");
        },
      },
    });

    // then
    expect(app.byId("buildLine").textContent).toBe("API не отвечает: сеть лежит");
    expect(app.byId("dlgWelcome").open).toBe(false);
  });
});

describe("Build Doctor", () => {
  const DOCTOR = {
    ok: true,
    score: 80,
    color: "green",
    summary: "всё в порядке",
    problems: [],
    actions: [],
    notes: [],
  };

  it("given построение страницы then сначала показывает быструю сводку, потом результат", async () => {
    let resolveDoctor;
    const app = await createApp({
      handlers: {
        "GET /api/doctor": () => new Promise((resolve) => {
          resolveDoctor = resolve;
        }),
      },
    });

    // then: ответ ещё не пришёл — виден статус
    expect(app.byId("doctorBody").textContent).toContain("читаю сводку…");
    expect(app.requests.filter((r) => r.url === "/api/doctor")).toHaveLength(1);

    // when
    resolveDoctor(DOCTOR);
    await flushPromises();

    // then
    expect(app.byId("doctorBody").textContent).toContain("80");
    expect(app.byId("doctorBody").textContent).toContain("всё в порядке");
  });

  it("given кнопка «Пересчитать» then показывает тяжёлый статус и запрашивает /api/doctor?deep=1", async () => {
    let resolveDoctor;
    const app = await createApp({
      handlers: {
        "GET /api/doctor": DOCTOR,
        "GET /api/doctor?deep=1": () => new Promise((resolve) => {
          resolveDoctor = resolve;
        }),
      },
    });

    // when
    await app.click("btnDoctor");

    // then
    expect(app.byId("doctorBody").textContent).toContain("считаю через PoB и трейд… до минуты");
    expect(app.requests.filter((r) => r.url === "/api/doctor?deep=1")).toHaveLength(1);

    resolveDoctor({ ...DOCTOR, score: 95, color: "amber" });
    await flushPromises();
    expect(app.byId("doctorBody").querySelector(".num").textContent).toBe("95");
    expect(app.byId("doctorBody").querySelector(".num").getAttribute("style")).toBe("color:var(--amber)");
  });

  it("given ошибка doctor then показывает её текст", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/doctor": DOCTOR,
        "GET /api/doctor?deep=1": { ok: false, error: "нет <PoB>" },
      },
    });

    // when
    await app.click("btnDoctor");

    // then
    expect(app.byId("doctorBody").textContent.trim()).toBe("нет <PoB>");
  });

  it("given ошибка doctor без текста then пишет «не получилось»", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/doctor": DOCTOR,
        "GET /api/doctor?deep=1": { ok: false },
      },
    });

    // when
    await app.click("btnDoctor");

    // then
    expect(app.byId("doctorBody").textContent.trim()).toBe("не получилось");
  });

  it("given полный ответ doctor then рисует оценку, проблемы, действия со ссылками и кнопками, заметки", async () => {
    const doctor = {
      ok: true,
      score: 72,
      color: "amber",
      summary: "Резюме <b>",
      problems: [
        { sev: "high", title: "P1", fix: "F1" },
        { sev: "mid", title: "P2" },
        { sev: "low", title: "P3", fix: "F3" },
        { sev: "high", title: "P4" },
        { sev: "high", title: "P5" },
      ],
      actions: [
        {
          kind: "support",
          title: "Support",
          detail: "A → B",
          gain: "+5%",
          extra: { label: "A → B" },
          trade_url: "https://trade/?a=1&b=2",
        },
        { kind: "support", title: "S2", detail: "без стрелки", extra: {} },
        { kind: "item", title: "Item", detail: "d", extra: { slot: "Ring 1", mod: "+life" } },
        { kind: "item", title: "Item2", detail: "d", extra: { slot: "Ring 1" } },
        { kind: "other", title: "Other", detail: "d" },
      ],
      notes: ["n1", "n2"],
    };
    const app = await createApp({ handlers: { "GET /api/doctor": doctor } });

    // then
    const body = app.byId("doctorBody");
    expect(body.querySelector(".num").textContent).toBe("72");
    expect(body.querySelector(".num").getAttribute("style")).toBe("color:var(--amber)");
    expect(body.querySelector(".muted").textContent).toBe("Резюме <b>");

    const problems = [...body.querySelectorAll(".doc-prob")];
    expect(problems).toHaveLength(4);
    expect(problems[0].textContent).toContain("P1");
    expect(problems[0].textContent).toContain("— F1");
    expect(problems[0].getAttribute("style")).toContain("border-left:3px solid var(--red)");
    expect(problems[1].getAttribute("style")).toContain("var(--amber)");
    expect(problems[2].getAttribute("style")).toContain("var(--line)");
    expect(problems[2].textContent).toContain("— F3");

    const actions = [...body.querySelectorAll(".doc-act")];
    expect(actions).toHaveLength(5);
    const link = actions[0].querySelector("a");
    expect(link.textContent).toBe("[Найти на Trade]");
    expect(link.getAttribute("href")).toBe("https://trade/?a=1&b=2");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(actions[0].querySelector("button").dataset.wi).toBe("doc");
    expect(actions[0].querySelector("button").dataset.kind).toBe("support");
    expect(actions[0].querySelector("button").dataset.label).toBe("A → B");
    expect(actions[1].querySelector("a")).toBeNull();
    expect(actions[1].querySelector("button")).toBeNull();
    expect(actions[2].querySelector("button").dataset.kind).toBe("mod");
    expect(actions[2].querySelector("button").dataset.slot).toBe("Ring 1");
    expect(actions[2].querySelector("button").dataset.label).toBe("+life");
    expect(actions[3].querySelector("button")).toBeNull();
    expect(actions[4].querySelector("button")).toBeNull();
    expect(body.querySelector(".doc-note").textContent).toBe("n1 · n2");
  });

  it.each([
    ["green", "var(--green)"],
    ["amber", "var(--amber)"],
    ["red", "var(--red)"],
    ["unknown", "var(--red)"],
  ])("given цвет оценки %s then цвет текста %s", async (color, expected) => {
    const app = await createApp({
      handlers: { "GET /api/doctor": { ...DOCTOR, color } },
    });

    // then
    expect(app.byId("doctorBody").querySelector(".num").getAttribute("style"))
      .toBe(`color:${expected}`);
  });

  it("given пустые проблемы, действия и заметки then пишет заглушки", async () => {
    const app = await createApp({
      handlers: {
        "GET /api/doctor": { ...DOCTOR, problems: [], actions: [], notes: [] },
        "GET /api/doctor?deep=1": { ...DOCTOR, problems: [], actions: [], notes: [] },
      },
    });

    // then
    expect(app.byId("doctorBody").textContent).toContain("главных проблем не видно");
    expect(app.byId("doctorBody").textContent).toContain("крупных улучшений не нашлось");
    expect(app.byId("doctorBody").querySelector(".doc-note")).toBeNull();
  });

  it("given кнопка «Примерить» в doctor then отправляет support-изменение в what-if", async () => {
    const doctor = {
      ...DOCTOR,
      actions: [
        { kind: "support", title: "S", detail: "A → B", extra: { label: "A → B" } },
        { kind: "item", title: "I", detail: "d", extra: { slot: "амулет", mod: "+40% к урону" } },
      ],
    };
    const app = await createApp({
      handlers: {
        "GET /api/doctor": doctor,
        "POST /api/whatif": {
          ok: true,
          before: { dps: 1, ehp: 2, life: 3, es: 4, fire: 75, cold: 75, light: 75, chaos: 0 },
          after: { dps: 2, ehp: 3, life: 4, es: 5, fire: 75, cold: 75, light: 75, chaos: 0 },
          delta_pct: { dps: 1, ehp: 1, life: 1, es: 1, fire: 0, cold: 0, light: 0, chaos: 0 },
          warnings: [],
          errors: [],
        },
      },
    });
    const buttons = app.byId("doctorBody").querySelectorAll('button[data-wi="doc"]');

    // when: поддержка
    await app.click(buttons[0]);

    // then
    expect(app.requests.find((r) => r.url === "/api/whatif").body).toEqual({
      changes: [{ kind: "support", old_gem: "A", new_gem: "B" }],
    });
    expect(app.byId("doctorWhatif").textContent).toContain("Было → Стало");

    // when: мод предмета (слот из русского названия переводится)
    await app.click(buttons[1]);

    // then
    const whatifRequests = app.requests.filter((r) => r.url === "/api/whatif");
    expect(whatifRequests[1].body).toEqual({
      changes: [{ kind: "mod", slot: "Amulet", label: "+40% к урону" }],
    });
  });

  it("given кнопка what-if с непонятным изменением then пишет «не понял изменение»", async () => {
    const app = await createApp();
    const button = app.document.createElement("button");
    button.dataset.wi = "doc";
    button.dataset.kind = "support";
    button.dataset.label = "без стрелки";
    app.byId("doctorBody").appendChild(button);

    // when
    await app.click(button);

    // then
    expect(app.byId("doctorWhatif").textContent.trim()).toBe("не понял изменение");
    expect(app.requests.filter((r) => r.url === "/api/whatif")).toHaveLength(0);

    // when: клик по контейнеру, а не по кнопке
    await app.click(app.byId("doctorBody"));

    // then
    expect(app.requests.filter((r) => r.url === "/api/whatif")).toHaveLength(0);
  });
});
