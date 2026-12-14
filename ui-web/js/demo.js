import { el } from "./ui.js";
import { getSearch, later } from "./browser.js";
import { advisorCards } from "./dev.js";
import { renderCompareBuilds } from "./ref.js";

export function setupDemos() {
  // демонстрация сравнения: /?demo=compare
  if (getSearch().includes("demo=compare")) {
    el("cmpA").value = `Rarity: RARE
Ember Coil
Prismatic Ring
--------
+45 to maximum Life
+35% to Fire Resistance
+30% to Lightning Resistance`;
    el("cmpB").value = `Rarity: RARE
Gifts from Above
Prismatic Ring
--------
+20 to maximum Life
+40% to Cold Resistance
+50 to maximum Mana`;
    later(() => el("btnCompare").click(), 600);
  }

  if (getSearch().includes("demo=steps")) { later(() => el("btnSteps").click(), 800); }

  if (getSearch().includes("demo=cards")) {
    later(() => {
      el("economy").innerHTML = advisorCards([
        { place: 1, slot: "кольцо 1", mod: "+25% к скорости каста", dps_gain: 20.83,
          ehp_gain: 0, price: "0.8 divine", price_divine: 0.8, dps_per_divine: 26.04,
          trade_url: "https://www.pathofexile.com/trade2/search/poe2/x" },
        { place: 2, slot: "амулет", mod: "+40% к урону молнии", dps_gain: 7.17,
          ehp_gain: 1.2, price: null, price_divine: null, dps_per_divine: null,
          trade_url: null },
      ], [{ kind: "support", label: "Spell Cascade → Concentrated Area", dps: 85.72 }]);
    }, 700);
  }

  if (getSearch().includes("demo=moves")) {
    later(() => el("btnMoves").click(), 800);
  }

  if (getSearch().includes("demo=cmpbuilds")) {
    renderCompareBuilds({
      my: {dps: 18736, ehp: 5212, life: 1407, es: 1453, fire: 71, cold: 62, light: 37, chaos: 45},
      reference: {dps: 42046, ehp: 5800, life: 1600, es: 1700, fire: 75, cold: 75, light: 75, chaos: 45},
      delta_pct: {dps: 24.4, ehp: 11.3, life: 13.7, es: 17.0, fire: 5.6, cold: 21.0, light: 102.7, chaos: 0},
      top_priority: {key: "weapon_1", label: "Weapon 1", dps_delta_pct: 32.4},
      isolated_breakdown: [
        {key: "weapon_1", label: "Weapon 1", available: true, dps: {delta_pct: 32.4}, ehp: {delta_pct: 1.7}},
        {key: "supports", label: "Support Gems", available: true, dps: {delta_pct: 18.1}, ehp: {delta_pct: 0.4}},
        {key: "tree", label: "Passive Tree", available: true, dps: {delta_pct: 11.5}, ehp: {delta_pct: 3.8}},
        {key: "ring_1", label: "Ring 1", available: true, dps: {delta_pct: 9.2}, ehp: {delta_pct: 2.1}},
        {key: "amulet", label: "Amulet", available: true, dps: {delta_pct: -4.2}, ehp: {delta_pct: 0.0}}
      ],
      skipped: [{key: "weapon_2", label: "Weapon 2", reason: "В эталонном билде слот отсутствует"}]
    });
  }
}
