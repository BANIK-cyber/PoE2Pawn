import { describe, expect, it } from "vitest";
import { createApp } from "./helpers/harness.js";

const COMPARE_ITEM_RESPONSE = {
  ok: true,
  verdict: "a",
  a: { name: "A", base: "BaseA", slot: "Ring", rarity: "", mods: [] },
  b: { name: "B", base: "BaseB", slot: "Ring", rarity: "", mods: [] },
  diff: [],
  pob: null,
  advice: [],
};

describe("демо-режимы", () => {
  it("given ?demo=compare then сразу заполняет поля, а через 600 мс нажимает «Сравнить»", async () => {
    const app = await createApp({
      search: "?demo=compare",
      handlers: { "POST /api/compare-items": COMPARE_ITEM_RESPONSE },
    });

    // then: поля уже заполнены, запроса ещё нет
    expect(app.byId("cmpA").value).toContain("Ember Coil");
    expect(app.byId("cmpB").value).toContain("Gifts from Above");
    expect(app.requests.filter((r) => r.url === "/api/compare-items")).toHaveLength(0);

    // when
    await app.advance(599);

    // then: таймер ещё не сработал
    expect(app.requests.filter((r) => r.url === "/api/compare-items")).toHaveLength(0);

    // when
    await app.advance(1);
    await app.advance(0);

    // then
    expect(app.requests.filter((r) => r.url === "/api/compare-items")).toHaveLength(1);
    expect(app.byId("cmpResult").textContent).toContain("Выгоднее A");
  });

  it("given ?demo=steps then через 800 мс запрашивает шаги и рисует их", async () => {
    const app = await createApp({
      search: "?demo=steps",
      handlers: {
        "GET /api/steps": { ok: true, base: { dps: 0, ehp: 0 }, steps: [], extras: [] },
      },
    });

    // when
    await app.advance(799);
    expect(app.requests.filter((r) => r.url === "/api/steps")).toHaveLength(0);
    await app.advance(1);
    await app.advance(0);

    // then
    expect(app.requests.filter((r) => r.url === "/api/steps")).toHaveLength(1);
    expect(app.byId("steps").textContent).toContain("пошаговых улучшений поддержек нет");
  });

  it("given ?demo=moves then через 800 мс запрашивает улучшения и рисует их", async () => {
    const app = await createApp({
      search: "?demo=moves",
      handlers: { "GET /api/moves": { ok: true, damage: [], defense: [] } },
    });

    // when
    await app.advance(799);
    expect(app.requests.filter((r) => r.url === "/api/moves")).toHaveLength(0);
    await app.advance(1);
    await app.advance(0);

    // then
    expect(app.requests.filter((r) => r.url === "/api/moves")).toHaveLength(1);
    expect(app.byId("moves").textContent.trim()).toBe("улучшений не нашлось — билд ровный");
  });

  it("given ?demo=cards then через 700 мс рисует карточки советника без запросов", async () => {
    const app = await createApp({ search: "?demo=cards" });
    const requestsBefore = app.requests.length;

    // when
    await app.advance(699);
    expect(app.byId("economy").querySelectorAll(".adv-card")).toHaveLength(0);
    await app.advance(1);
    await app.advance(0);

    // then
    const cards = [...app.byId("economy").querySelectorAll(".adv-card")];
    expect(cards).toHaveLength(3);
    expect(cards[0].querySelector(".adv-title").textContent)
      .toBe("Support Gem: Concentrated Area");
    expect(cards[1].querySelector(".adv-title").textContent)
      .toBe("кольцо 1: +25% к скорости каста");
    expect(cards[2].querySelector(".adv-title").textContent)
      .toBe("амулет: +40% к урону молнии");
    expect(app.byId("wiCartApply").disabled).toBe(true);
    expect(app.byId("wiCartApply").textContent).toBe("Примерить выбранные (0)");
    expect(app.requests).toHaveLength(requestsBefore);
  });

  it("given ?demo=cmpbuilds then сразу рисует сравнение с эталоном без запросов", async () => {
    // when
    const app = await createApp({ search: "?demo=cmpbuilds" });

    // then
    expect(app.byId("refResult").querySelector(".cmp-headline").textContent)
      .toBe("Эталон сильнее на +24.4% DPS");
    expect(app.byId("refBreakdown").querySelector(".cmp-top").textContent)
      .toBe("Главный отрыв: Weapon 1 · +32.4% DPS");
    expect(app.byId("refBreakdown").querySelectorAll(".cmp-row")).toHaveLength(5);
    expect(app.byId("refBreakdown").querySelector(".cmp-skip").textContent)
      .toBe("Weapon 2 — В эталонном билде слот отсутствует");
    expect(app.requests.filter((r) => r.url === "/api/compare")).toHaveLength(0);
  });
});
