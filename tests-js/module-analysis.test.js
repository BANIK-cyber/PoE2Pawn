import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadAnalysis(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const analysis = await import("../ui-web/js/analysis.js");
  return { page, analysis };
}

describe("analysis.js", () => {
  it("given пустые списки анализа then рисует пустые контейнеры", async () => {
    // when
    const { page, analysis } = await loadAnalysis({
      handlers: { "GET /api/analyze": { ok: true, survival: [], damage: [] } },
    });
    await analysis.loadAnalysis();

    // then
    expect(page.byId("survival").innerHTML).toBe("");
    expect(page.byId("damage").innerHTML).toBe("");
  });

  it("given setupAnalysis then клик по «Подобрать улучшения» запрашивает /api/moves", async () => {
    // when
    const { page, analysis } = await loadAnalysis({
      handlers: { "GET /api/moves": { ok: true, damage: [], defense: [] } },
    });
    analysis.setupAnalysis();
    await page.click("btnMoves");

    // then
    expect(page.byId("moves").textContent.trim()).toBe("улучшений не нашлось — билд ровный");
    expect(page.requests.filter((request) => request.url === "/api/moves")).toHaveLength(1);
  });
});
