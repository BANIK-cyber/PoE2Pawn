import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadDev(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const dev = await import("../ui-web/js/dev.js");
  const { state } = await import("../ui-web/js/state.js");
  return { page, dev, state };
}

describe("dev.js: renderDev", () => {
  it("given нет строк развития then пишет «нет вариантов»", async () => {
    // when
    const { page, dev, state } = await loadDev();
    state.devRows = undefined;
    dev.renderDev();

    // then
    expect(page.byId("dev").textContent.trim()).toBe("нет вариантов");
  });

  it("given мод без label и best_slot then кнопка примерки получает пустые data-атрибуты", async () => {
    // when
    const { page, dev, state } = await loadDev();
    state.devRows = [{ kind: "mod", dps: 0 }];
    dev.renderDev();

    // then
    const button = page.byId("dev").querySelector('button[data-wi="dev"]');
    expect(button.dataset.kind).toBe("mod");
    expect(button.dataset.slot).toBe("");
    expect(button.dataset.label).toBe("");
  });
});

describe("dev.js: changesFromButton", () => {
  it("given support без метки then возвращает пустой список изменений", async () => {
    // when
    const { page, dev } = await loadDev();
    const button = page.document.createElement("button");
    button.dataset.kind = "support";

    // then
    expect(dev.changesFromButton(button)).toEqual([]);
  });
});

describe("dev.js: renderWhatif", () => {
  const BASE = { dps: 1, ehp: 1, life: 1, es: 1, fire: 75, cold: 75, light: 75, chaos: 0 };

  it("given ответ без warnings и errors then рисует зелёный бейдж без предупреждений", async () => {
    // when
    const { page, dev } = await loadDev();
    const box = page.document.createElement("div");
    dev.renderWhatif({
      before: BASE,
      after: { ...BASE, dps: 2 },
      delta_pct: { dps: 10, ehp: 0, life: 0, es: 0, fire: 0, cold: 0, light: 0, chaos: 0 },
    }, box);

    // then
    expect(box.querySelector(".wi-badge").classList.contains("good")).toBe(true);
    expect(box.querySelector(".wi-badge").textContent).toBe("✅ Выгодно · Безопасно");
    expect(box.querySelectorAll(".wi-warn")).toHaveLength(0);
  });

  it("given delta_pct без dps then бейдж считается нейтральным, а таблица падает на строке DPS", async () => {
    // when
    const { page, dev } = await loadDev();
    const box = page.document.createElement("div");

    // then: ветка защитного ?? 0 живёт только на неполном ответе
    expect(() => dev.renderWhatif({
      before: BASE,
      after: BASE,
      delta_pct: { ehp: 0, life: 0, es: 0, fire: 0, cold: 0, light: 0, chaos: 0 },
      warnings: [],
      errors: [],
    }, box)).toThrow();
  });
});

describe("dev.js: setupDev", () => {
  it("given /api/steps без steps и extras then рисует базу и заглушку без «ПОТОМ»", async () => {
    // when
    const { page, dev } = await loadDev({
      handlers: { "GET /api/steps": { ok: true, base: { dps: 0, ehp: 0 } } },
    });
    dev.setupDev();
    await page.click("btnSteps");

    // then
    expect(page.byId("steps").textContent).toContain("пошаговых улучшений поддержек нет");
    expect(page.byId("steps").textContent).not.toContain("ПОТОМ");
  });

  it("given /api/economy без items then пишет «нечего оценивать»", async () => {
    // when
    const { page, dev } = await loadDev({
      handlers: { "GET /api/economy": { ok: true } },
    });
    dev.setupDev();
    await page.click("btnEconomy");

    // then
    expect(page.byId("economy").textContent.trim()).toBe("нечего оценивать");
  });

  it("given /api/advisor без advice then пишет, что в бюджете ничего нет", async () => {
    // when
    const { page, dev } = await loadDev({
      handlers: { "GET /api/advisor?budget=2": { ok: true, summary: null, note: "" } },
    });
    dev.setupDev();
    await page.click("btnAdvisor");

    // then
    expect(page.byId("economy").textContent.trim()).toBe("в бюджете ничего нет");
    expect(page.byId("summaryCards").querySelectorAll(".sum-card.empty")).toHaveLength(4);
  });

  it("given «Примерить выбранные» с чужим индексом чекбокса then ничего не отправляет", async () => {
    // when
    const { page, dev, state } = await loadDev();
    state.wiCart = {};
    dev.setupDev();
    const checkbox = page.document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.dataset.wiIdx = "99";
    checkbox.checked = true;
    page.document.body.appendChild(checkbox);
    const button = page.document.createElement("button");
    button.id = "wiCartApply";
    page.document.body.appendChild(button);
    await page.click(button);

    // then
    expect(page.requests.filter((request) => request.url === "/api/whatif")).toHaveLength(0);
  });
});

describe("dev.js: advisorCards и renderSummary", () => {
  it("given предмет без dps_gain и ehp_gain then карточка с нулевым DPS и приглушённым классом", async () => {
    // when
    const { page, dev } = await loadDev();
    const html = dev.advisorCards([{ place: 1, slot: "s", mod: "m" }], []);
    const box = page.document.createElement("div");
    box.innerHTML = html;

    // then
    const card = box.querySelector(".adv-card");
    expect(card).not.toBeNull();
    expect(card.querySelector(".adv-effects .muted").textContent).toBe("+0.00% DPS");
    expect(card.querySelector(".adv-effects").textContent).not.toContain("EHP");
    expect(card.querySelector(".adv-econ").textContent)
      .toBe("Цена недоступна · эффективность недоступна");
  });

  it("given support без метки then название без замены, а без devRows карточек нет", async () => {
    // when
    const { page, dev } = await loadDev();
    const withRow = dev.advisorCards([], [{ kind: "support", dps: 1 }]);
    const box = page.document.createElement("div");
    box.innerHTML = withRow;

    // then
    const card = box.querySelector(".adv-card");
    expect(card.querySelector(".adv-title").textContent).toBe("Support Gem: ");
    expect(card.querySelector(".adv-sub")).toBeNull();
    expect(dev.advisorCards([], undefined)).toBe("");
  });

  it("given нет summary then четыре пустые карточки", async () => {
    // when
    const { page, dev } = await loadDev();
    dev.renderSummary(null);

    // then
    expect(page.byId("summaryCards").querySelectorAll(".sum-card.empty")).toHaveLength(4);
  });
});
