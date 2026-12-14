import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadOverlay(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const overlay = await import("../ui-web/js/overlay.js");
  return { page, overlay };
}

describe("overlay.js", () => {
  it("given настройки выключены then refreshOverlayButtons показывает выключенное состояние", async () => {
    // when
    const { page, overlay } = await loadOverlay({
      handlers: {
        "GET /api/overlay/settings": { ok: true, overlayEnabled: false, overlayLocked: false },
      },
    });
    await overlay.refreshOverlayButtons();

    // then
    expect(page.byId("btnOverlay").textContent).toBe("оверлей: выкл");
    expect(page.byId("btnLock").textContent).toBe("перетаскивается");
  });

  it("given setupOverlay и клик по замку then шлёт инвертированное locked", async () => {
    // when
    const { page, overlay } = await loadOverlay({
      handlers: {
        "GET /api/overlay/settings": { ok: true, overlayEnabled: true, overlayLocked: true },
        "POST /api/overlay/settings": { ok: true },
      },
    });
    overlay.setupOverlay();
    await page.click("btnLock");

    // then
    const request = page.requests.find(
      (item) => item.url === "/api/overlay/settings" && item.method === "POST",
    );
    expect(request.body).toEqual({ locked: false });
  });
});
