import { api } from "./api.js";
import { el } from "./ui.js";
import { state } from "./state.js";

export async function loadPrices(kind) {
  let payload = [];
  if (kind === "plan") {
    payload = (state.planRows || [])
      .filter(r => r.cat && r.stats && r.stats.length)
      .map(r => ({ key: `${r.slot}|${r.target}`, cat: r.cat, stats: r.stats }));
  } else {
    payload = (state.devRows || [])
      .filter(r => r.stat && r.cat)
      .map(r => ({ key: `dev|${r.label}`, cat: r.cat, stats: [{ text: r.stat, min: r.min }] }));
  }
  if (!payload.length) return false;
  const status = kind === "plan" ? el("planStatus") : el("devStatus");
  status.textContent = "считаю цены (трейд, до минуты)…";
  let r;
  try {
    r = await api("/api/prices", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rows: payload })
    });
  } catch {
    return false;
  }
  status.textContent = r.ok ? "готово" : "не получилось";
  if (!r.ok) return false;
  if (kind === "plan") state.planPrices = r.prices;
  else state.devPrices = r.prices;
  return true;
}
