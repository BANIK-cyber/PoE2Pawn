import { api } from "./api.js";
import { el } from "./ui.js";

export async function refreshOverlayButtons() {
  const r = await api("/api/overlay/settings");
  if (!r.ok) return;
  el("btnOverlay").textContent = r.overlayEnabled ? "оверлей: вкл" : "оверлей: выкл";
  el("btnLock").textContent = r.overlayLocked ? "закреплён" : "перетаскивается";
}

export function setupOverlay() {
  el("btnOverlay").addEventListener("click", async () => {
    const cur = (await api("/api/overlay/settings")).overlayEnabled;
    await api("/api/overlay/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: !cur })
    });
    refreshOverlayButtons();
  });

  el("btnLock").addEventListener("click", async () => {
    const cur = (await api("/api/overlay/settings")).overlayLocked;
    await api("/api/overlay/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ locked: !cur })
    });
    refreshOverlayButtons();
  });
}
