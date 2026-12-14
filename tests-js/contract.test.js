import fs from "node:fs";
import path from "node:path";
import { JSDOM } from "jsdom";
import { describe, expect, it } from "vitest";
import config from "../vitest.config.mjs";

const ROOT = process.cwd();
const html = fs.readFileSync(path.join(ROOT, "ui-web", "index.html"), "utf8");
const appJs = fs.readFileSync(path.join(ROOT, "ui-web", "app.js"), "utf8");
const document = new JSDOM(html).window.document;

const TAB_IDS = ["build", "analysis", "dev", "plan", "ref", "compare", "item"];
const TAB_NAMES = ["БИЛД", "РАЗБОР", "РАЗВИТИЕ", "ПЛАН ЗАКУПКИ", "ЭТАЛОН", "СРАВНЕНИЕ", "ПРЕДМЕТ"];
const MODULE_NAMES = [
  "api", "ui", "state", "browser", "tabs", "build", "analysis", "dev",
  "plan", "prices", "ref", "compare", "item", "dialogs", "overlay", "demo",
];
const modulePath = (name) => path.join(ROOT, "ui-web", "js", `${name}.js`);

// Все id, которые сейчас образуют контракт страницы (шапка, вкладки,
// секции, диалоги, кнопки). Новые id появляются вместе с изменением контракта.
const STATIC_IDS = [
  "buildLine", "appliedBadge",
  "btnSettings", "btnOverlay", "btnLock", "btnReload", "btnBases", "btnLog", "btnHistory", "btnImport",
  "tabs",
  "tab-build", "doctor", "btnDoctor", "doctorBody", "doctorWhatif", "buildStats", "problems", "gear",
  "tab-analysis", "survival", "damage", "btnMoves", "movesStatus", "moves",
  "tab-plan", "btnPlanPrices", "planStatus", "plan",
  "tab-dev", "btnSteps", "btnEconomy", "btnDevPrices", "btnTree", "devStatus",
  "steps", "budget", "btnAdvisor", "summaryCards", "economy", "dev", "devWhatif", "tree",
  "tab-item", "itemText", "btnPaste", "btnCheck", "itemStatus", "itemResult",
  "tab-ref", "refText", "btnRef", "refStatus", "refResult", "refBreakdown",
  "tab-compare", "cmpA", "cmpB", "btnCompare", "btnComparePaste", "cmpStatus", "cmpResult",
  "statusbar", "statusLeft", "statusRight",
  "dlgImport", "importText", "btnImportOk", "btnImportCancel", "importStatus",
  "dlgHistory", "historyList", "btnHistoryClose",
  "dlgLog", "logText", "btnLogClose",
  "dlgSettings", "setPobPath", "setPobHint", "setLeague", "setDivineRate", "setRatesHint",
  "btnSettingsSave", "btnSettingsClose", "setStatus",
  "dlgWelcome", "welcomeCode", "btnWelcomeOk", "btnWelcomeSkip", "welcomeStatus",
];

describe("контракт UI", () => {
  it("given index.html then ровно семь вкладок в заданном порядке с прежними названиями", () => {
    const buttons = [...document.querySelectorAll("nav#tabs button[data-tab]")];
    expect(buttons.map((b) => b.dataset.tab)).toEqual(TAB_IDS);
    expect(buttons.map((b) => b.textContent.trim())).toEqual(TAB_NAMES);
    const sections = [...document.querySelectorAll("main section.tab")]
      .map((s) => s.id.replace(/^tab-/, ""));
    expect([...sections].sort()).toEqual([...TAB_IDS].sort());
  });

  it("given index.html then все id контракта на месте", () => {
    const actual = [...document.querySelectorAll("[id]")].map((x) => x.id);
    for (const id of STATIC_IDS) {
      expect(actual, `нет id ${id}`).toContain(id);
    }
    expect([...actual].sort()).toEqual([...STATIC_IDS].sort());
  });

  it("given index.html then строка авто-курса одна и лежит внутри диалога настроек", () => {
    const dialog = document.getElementById("dlgSettings");
    const hint = document.getElementById("setRatesHint");
    expect(hint).not.toBeNull();
    expect(document.querySelectorAll("#setRatesHint")).toHaveLength(1);
    expect(dialog.contains(hint)).toBe(true);
  });

  it("given страница then подключает module-скрипт app.js/styles.css без inline-скриптов", () => {
    expect(html).toContain('<link rel="stylesheet" href="/styles.css">');
    const scripts = [...document.querySelectorAll("script")];
    expect(scripts).toHaveLength(1);
    expect(scripts[0].getAttribute("type")).toBe("module");
    expect(scripts[0].getAttribute("src")).toBe("/app.js");
    expect(scripts[0].textContent.trim()).toBe("");
    expect(html.match(/<script\b/g)).toHaveLength(1);
    expect(html).not.toContain('<script src="/app.js"></script>');
  });

  it("given ui-web/js then ровно 16 модулей, app.js их импортирует, require отсутствует", () => {
    const files = fs.readdirSync(path.join(ROOT, "ui-web", "js"))
      .filter((name) => name.endsWith(".js")).sort();
    expect(files).toEqual(MODULE_NAMES.map((name) => `${name}.js`).sort());
    for (const name of MODULE_NAMES) {
      const source = fs.readFileSync(modulePath(name), "utf8");
      expect(source, `нет export в ${name}`).toMatch(/\bexport\b/);
      expect(source, `require( в ${name}`).not.toContain("require(");
    }
    expect(appJs).toMatch(/import\b[^;]*from\s+["']\.\/js\/[^"']+\.js["']/s);
    expect(appJs).not.toContain("require(");
  });

  it("given tests-js then лежит вне ui-web и не упоминается в странице", () => {
    expect(fs.existsSync(path.join(ROOT, "ui-web", "tests-js"))).toBe(false);
    expect(html).not.toContain("tests-js");
  });
});

describe("JS-харнесс", () => {
  it("given package.json then есть devDependencies Vitest/jsdom/V8, scripts test и coverage", () => {
    const pkg = JSON.parse(fs.readFileSync(path.join(ROOT, "package.json"), "utf8"));
    expect(pkg.private).toBe(true);
    expect(pkg.dependencies).toBeUndefined();
    for (const name of ["vitest", "jsdom", "@vitest/coverage-v8"]) {
      expect(pkg.devDependencies[name], `нет devDependency ${name}`).toMatch(/^\^?\d+\.\d+\.\d+/);
    }
    expect(pkg.scripts.test).toBe("vitest run");
    expect(pkg.scripts.coverage).toBe("vitest run --coverage");
    expect(fs.existsSync(path.join(ROOT, "package-lock.json"))).toBe(true);
    const lock = JSON.parse(fs.readFileSync(path.join(ROOT, "package-lock.json"), "utf8"));
    expect(lock.packages[""].devDependencies).toMatchObject({
      vitest: pkg.devDependencies.vitest,
      jsdom: pkg.devDependencies.jsdom,
      "@vitest/coverage-v8": pkg.devDependencies["@vitest/coverage-v8"],
    });
  });

  it("given vitest.config then jsdom, tests-js, покрытие V8 и нет порога 100%", () => {
    expect(config.test.environment).toBe("jsdom");
    expect(config.test.include).toContain("tests-js/**/*.test.js");
    expect(config.test.setupFiles).toContain("tests-js/setup.js");
    expect(config.test.coverage.provider).toBe("v8");
    expect(config.test.coverage.include).toContain("ui-web/app.js");
    for (const name of MODULE_NAMES) {
      expect(
        config.test.coverage.include.some(
          (entry) => entry === `ui-web/js/${name}.js` || entry === "ui-web/js/*.js",
        ),
        `покрытие не включает ${name}`,
      ).toBe(true);
    }
    expect(config.test.coverage.reporter).toEqual(expect.arrayContaining(["text", "json-summary"]));
    expect(config.test.coverage.thresholds).toBeUndefined();
  });

  it("given .gitignore then node_modules и артефакты покрытия игнорируются", () => {
    const lines = fs.readFileSync(path.join(ROOT, ".gitignore"), "utf8")
      .split(/\r?\n/).map((line) => line.trim());
    for (const entry of ["node_modules/", "coverage/", "htmlcov/", ".coverage", ".coverage.*"]) {
      expect(lines, `нет строки ${entry}`).toContain(entry);
    }
  });
});
