import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadPlan(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const plan = await import("../ui-web/js/plan.js");
  const { state } = await import("../ui-web/js/state.js");
  return { page, plan, state };
}

describe("plan.js", () => {
  it("given строк плана нет в состоянии then renderPlan рисует пустой список", async () => {
    // when
    const { page, plan, state } = await loadPlan();
    state.planRows = undefined;
    plan.renderPlan();

    // then
    expect(page.byId("plan").innerHTML).toBe("");
  });

  it("given setupPlan then «Узнать цены» запрашивает цены и перерисовывает план", async () => {
    // when
    const { page, plan, state } = await loadPlan({
      handlers: {
        "POST /api/prices": {
          ok: true,
          prices: { "weapon_1|Цель": { amount: "1 Divine", currency: "divine" } },
        },
      },
    });
    state.planRows = [{ slot: "weapon_1", target: "Цель", effect: "+1%", why: "w", cat: "c", stats: [{ text: "x" }] }];
    plan.setupPlan();
    await page.click("btnPlanPrices");

    // then
    expect(page.byId("planStatus").textContent).toBe("готово");
    expect(state.planPrices).toEqual({
      "weapon_1|Цель": { amount: "1 Divine", currency: "divine" },
    });
    expect(page.byId("plan").textContent).toContain("1 Divine");
  });
});
