import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadApi(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const apiModule = await import("../ui-web/js/api.js");
  return { page, api: apiModule.api };
}

describe("api.js", () => {
  it("given opts then api передаёт путь и opts в fetch и возвращает разобранный json", async () => {
    // when
    const { page, api } = await loadApi({
      handlers: { "POST /api/check": { ok: true, value: 7 } },
    });
    const opts = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ a: 1 }),
    };
    const result = await api("/api/check", opts);

    // then
    expect(page.fetch).toHaveBeenCalledWith("/api/check", opts);
    expect(page.requests[0].method).toBe("POST");
    expect(page.requests[0].body).toEqual({ a: 1 });
    expect(result).toEqual({ ok: true, value: 7 });
  });

  it("given без opts then api читает json обычного GET", async () => {
    // when
    const { page, api } = await loadApi({
      handlers: { "GET /api/check": { ok: true } },
    });
    const result = await api("/api/check");

    // then
    expect(page.requests[0].method).toBe("GET");
    expect(result).toEqual({ ok: true });
  });

  it("given fetch упал then api возвращает отклонённый промис", async () => {
    // when
    const { api } = await loadApi({
      handlers: {
        "GET /api/fail": () => {
          throw new Error("сеть лежит");
        },
      },
    });

    // then
    await expect(api("/api/fail")).rejects.toThrow("сеть лежит");
  });
});
