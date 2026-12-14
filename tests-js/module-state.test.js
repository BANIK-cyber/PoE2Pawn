import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadState() {
  createPage();
  vi.resetModules();
  const stateModule = await import("../ui-web/js/state.js");
  return stateModule;
}

describe("state.js", () => {
  it("given начальное состояние then все поля имеют прежние значения", async () => {
    // when
    const { state } = await loadState();

    // then
    expect(state).toEqual({
      planRows: undefined,
      planPrices: undefined,
      devRows: undefined,
      devPrices: undefined,
      analysisLoaded: false,
      planLoaded: false,
      devLoaded: false,
      wiCart: {},
    });
    expect(Object.keys(state).sort()).toEqual([
      "analysisLoaded", "devLoaded", "devPrices", "devRows",
      "planLoaded", "planPrices", "planRows", "wiCart",
    ]);
  });

  it("given изменение состояния then повторный импорт отдаёт тот же объект", async () => {
    // when
    const { state } = await loadState();
    state.planRows = [{ slot: "s" }];
    state.analysisLoaded = true;
    const again = await import("../ui-web/js/state.js");

    // then
    expect(again.state).toBe(state);
    expect(again.state.planRows).toEqual([{ slot: "s" }]);
    expect(again.state.analysisLoaded).toBe(true);
  });
});
