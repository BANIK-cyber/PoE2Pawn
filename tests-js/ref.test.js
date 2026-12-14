import { describe, expect, it } from "vitest";
import { createApp, flushPromises } from "./helpers/harness.js";

const COMPARE_RESPONSE = {
  ok: true,
  my: { dps: 18736, ehp: 5212, life: 1407, es: 1453, fire: 71, cold: 62, light: 37, chaos: 45 },
  reference: { dps: 42046, ehp: 5800, life: 1600, es: 1700, fire: 75, cold: 75, light: 75, chaos: 45 },
  delta_pct: { dps: 24.4, ehp: 11.3, life: 13.7, es: 17.0, fire: 5.6, cold: 21.0, light: 102.7, chaos: 0 },
  top_priority: { key: "weapon_1", label: "Weapon 1", dps_delta_pct: 32.4 },
  isolated_breakdown: [
    { key: "weapon_1", label: "Weapon 1", available: true, dps: { delta_pct: 32.4 }, ehp: { delta_pct: 1.7 } },
    { key: "supports", label: "Support Gems", available: true, dps: { delta_pct: 18.1 }, ehp: { delta_pct: 0.4 } },
    { key: "tree", label: "Passive Tree", available: true, dps: { delta_pct: 11.5 }, ehp: { delta_pct: 3.8 } },
    { key: "ring_1", label: "Ring 1", available: true, dps: { delta_pct: 9.2 }, ehp: { delta_pct: 2.1 } },
    { key: "amulet", label: "Amulet", available: true, dps: { delta_pct: -4.2 }, ehp: { delta_pct: 0.0 } },
  ],
  skipped: [{ key: "weapon_2", label: "Weapon 2", reason: "В эталонном билде слот отсутствует" }],
};

describe("кнопка «Сравнить» с эталоном", () => {
  it("given пустой код then пишет «вставь код эталона» и не шлёт запрос", async () => {
    const app = await createApp();
    app.byId("refText").value = "   ";

    // when
    await app.click("btnRef");

    // then
    expect(app.byId("refStatus").textContent).toBe("вставь код эталона");
    expect(app.requests.filter((r) => r.method === "POST")).toHaveLength(0);
  });

  it("given код эталона then шлёт POST /api/compare и рисует сравнение", async () => {
    let resolveCompare;
    const app = await createApp({
      handlers: {
        "POST /api/compare": () => new Promise((resolve) => {
          resolveCompare = resolve;
        }),
      },
    });
    app.byId("refText").value = "  eJabc  ";
    app.byId("refResult").innerHTML = "старое";
    app.byId("refBreakdown").innerHTML = "старое";

    // when
    await app.click("btnRef");

    // then
    expect(app.byId("refStatus").textContent).toBe("считаю эталон через PoB…");
    expect(app.byId("refResult").innerHTML).toBe("");
    expect(app.byId("refBreakdown").innerHTML).toBe("");
    const request = app.requests.find((r) => r.url === "/api/compare");
    expect(request.method).toBe("POST");
    expect(request.opts.headers).toEqual({ "Content-Type": "application/json" });
    expect(request.body).toEqual({ ref_code: "eJabc" });
    expect(app.requests.filter((r) => r.url === "/api/ref")).toHaveLength(0);

    resolveCompare(COMPARE_RESPONSE);
    await flushPromises();

    // then
    expect(app.byId("refStatus").textContent).toBe("сравнение готово");
    const result = app.byId("refResult");
    expect(result.querySelector(".cmp-headline").textContent).toBe("Эталон сильнее на +24.4% DPS");
    const headers = [...result.querySelectorAll("th")].map((x) => x.textContent);
    expect(headers).toEqual(["ПОКАЗАТЕЛЬ", "МОЙ", "ЭТАЛОН", "Δ"]);
    const rows = [...result.querySelectorAll("tr")].slice(1);
    expect(rows).toHaveLength(8);
    const fmt = (v) => Number(v || 0).toLocaleString("ru-RU", { maximumFractionDigits: 1 });
    expect(rows[0].querySelectorAll("td")[0].textContent).toBe("Урон (DPS)");
    expect(rows[0].querySelectorAll("td")[1].textContent).toBe(fmt(18736));
    expect(rows[0].querySelectorAll("td")[2].textContent).toBe(fmt(42046));
    expect(rows[0].querySelectorAll("td")[3].textContent).toBe("+24.4%");
    expect(rows[0].querySelectorAll("td")[3].classList.contains("plus")).toBe(true);
    expect(rows[7].querySelectorAll("td")[3].textContent).toBe("0.0%");
    expect(rows[7].querySelectorAll("td")[3].className).toBe("num ");

    const breakdown = app.byId("refBreakdown");
    expect(breakdown.querySelector(".cmp-top").textContent)
      .toBe("Главный отрыв: Weapon 1 · +32.4% DPS");
    expect(breakdown.querySelector("h2").textContent).toBe("ПОЧЕМУ ЭТОТ БИЛД СИЛЬНЕЕ");
    expect(breakdown.textContent).toContain("маржинальный вклад");
    expect(breakdown.textContent).toContain("не дают прироста (не преимущество эталона):");

    const bars = [...breakdown.querySelectorAll(".cmp-row")];
    expect(bars).toHaveLength(5);
    expect(bars[0].querySelector(".cmp-name").textContent).toBe("Weapon 1");
    expect(bars[0].querySelector(".cmp-fill").getAttribute("style")).toBe("width:100%");
    expect(bars[0].querySelector(".cmp-val").textContent).toBe("+32.4% DPS");
    expect(bars[0].querySelector(".cmp-val").classList.contains("plus")).toBe(true);
    expect(bars[0].querySelector(".cmp-ehp").textContent).toBe("+1.7% EHP");
    expect(bars[1].querySelector(".cmp-fill").getAttribute("style")).toBe("width:56%");
    expect(bars[2].querySelector(".cmp-fill").getAttribute("style")).toBe("width:35%");
    expect(bars[3].querySelector(".cmp-fill").getAttribute("style")).toBe("width:28%");
    expect(bars[4].querySelector(".cmp-val").textContent).toBe("-4.2% DPS");
    expect(bars[4].querySelector(".cmp-val").classList.contains("minus")).toBe(true);
    expect(bars[4].querySelector(".cmp-fill").getAttribute("style")).toBe("width:13%");
    expect(bars[4].querySelector(".cmp-ehp").textContent).toBe("0.0% EHP");

    expect(breakdown.querySelector(".cmp-skip").textContent)
      .toBe("Weapon 2 — В эталонном билде слот отсутствует");
  });

  it("given ошибка /api/compare with текстом then показывает его", async () => {
    const app = await createApp({
      handlers: { "POST /api/compare": { ok: false, error: "плохой код" } },
    });
    app.byId("refText").value = "eJ";

    // when
    await app.click("btnRef");

    // then
    expect(app.byId("refStatus").textContent).toBe("плохой код");
  });

  it("given ошибка /api/compare без текста then пишет «не получилось»", async () => {
    const app = await createApp({
      handlers: { "POST /api/compare": { ok: false } },
    });
    app.byId("refText").value = "eJ";

    // when
    await app.click("btnRef");

    // then
    expect(app.byId("refStatus").textContent).toBe("не получилось");
  });
});

describe("таблица сравнения с эталоном", () => {
  async function compareWith(payload) {
    const app = await createApp({
      handlers: { "POST /api/compare": payload },
    });
    app.byId("refText").value = "eJ";
    await app.click("btnRef");
    return app;
  }

  it("given DPS не передан then пишет «DPS не определено» и прочерки в строках", async () => {
    const app = await compareWith({
      ok: true,
      my: {},
      reference: {},
      delta_pct: {},
      isolated_breakdown: [],
      skipped: [],
    });

    // then
    expect(app.byId("refResult").querySelector(".cmp-headline").textContent)
      .toBe("DPS не определено");
    const rows = [...app.byId("refResult").querySelectorAll("tr")].slice(1);
    expect(rows).toHaveLength(8);
    rows.forEach((row) => {
      const delta = row.querySelectorAll("td")[3];
      expect(delta.textContent).toBe("—");
      expect(delta.className).toBe("num ");
    });
    expect(app.byId("refBreakdown").textContent).toContain("факторов с приростом нет");
    expect(app.byId("refBreakdown").querySelector(".cmp-top").textContent)
      .toBe("Главного отрыва нет: ни один фактор эталона не даёт прироста");
    expect(app.byId("refBreakdown").querySelector(".cmp-skip")).toBeNull();
    expect(app.byId("refBreakdown").textContent).not.toContain("не дают прироста");
  });

  it("given отрицательный DPS then «Эталон слабее на …% DPS» и красная строка", async () => {
    const app = await compareWith({
      ok: true,
      my: { dps: 100 },
      reference: { dps: 90 },
      delta_pct: { dps: -5.4 },
      isolated_breakdown: [],
      skipped: [],
    });

    // then
    expect(app.byId("refResult").querySelector(".cmp-headline").textContent)
      .toBe("Эталон слабее на 5.4% DPS");
    const delta = app.byId("refResult").querySelectorAll("tr")[1].querySelectorAll("td")[3];
    expect(delta.textContent).toBe("-5.4%");
    expect(delta.classList.contains("minus")).toBe(true);
  });

  it("given нулевой DPS then «Эталон слабее на 0.0% DPS»", async () => {
    const app = await compareWith({
      ok: true,
      my: { dps: 100 },
      reference: { dps: 100 },
      delta_pct: { dps: 0 },
      isolated_breakdown: [],
      skipped: [],
    });

    // then
    expect(app.byId("refResult").querySelector(".cmp-headline").textContent)
      .toBe("Эталон слабее на 0.0% DPS");
  });

  it("given факторы без DPS и только отрицательные then рисует их в блоке «не дают прироста»", async () => {
    const app = await compareWith({
      ok: true,
      delta_pct: { dps: null },
      isolated_breakdown: [
        { label: "A", dps: { delta_pct: -1.5 }, ehp: { delta_pct: 0 } },
        { label: "B" },
      ],
      skipped: [{ label: "S" }, { label: "T", reason: "причина <1>" }],
    });

    // then
    const breakdown = app.byId("refBreakdown");
    expect(breakdown.textContent).toContain("факторов с приростом нет");
    const bars = [...breakdown.querySelectorAll(".cmp-row")];
    expect(bars).toHaveLength(2);
    expect(bars[0].querySelector(".cmp-name").textContent).toBe("A");
    expect(bars[0].querySelector(".cmp-fill").getAttribute("style")).toBe("width:150%");
    expect(bars[0].querySelector(".cmp-val").textContent).toBe("-1.5% DPS");
    expect(bars[0].querySelector(".cmp-val").classList.contains("minus")).toBe(true);
    expect(bars[0].querySelector(".cmp-ehp").textContent).toBe("0.0% EHP");
    expect(bars[1].querySelector(".cmp-fill").getAttribute("style")).toBe("width:2%");
    expect(bars[1].querySelector(".cmp-val").textContent).toBe("0.0% DPS");
    expect(bars[1].querySelector(".cmp-val").classList.contains("plus")).toBe(true);
    const skips = [...breakdown.querySelectorAll(".cmp-skip")].map((x) => x.textContent);
    expect(skips).toEqual([
      "S — не используется в эталоне",
      "T — причина <1>",
    ]);
  });
});
