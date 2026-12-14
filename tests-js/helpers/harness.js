import fs from "node:fs";
import path from "node:path";
import { JSDOM } from "jsdom";
import { vi } from "vitest";

// Тесты читают настоящие файлы UI, а не их копии: так разделение app.js
// на модули сразу проверяется этими характеристическими тестами.
// npm.cmd test запускается из корня репозитория (см. package.json).
const ROOT = process.cwd();
const INDEX_HTML = fs.readFileSync(path.join(ROOT, "ui-web", "index.html"), "utf8");

// Ответы, которые нужны для штатной загрузки страницы. Всё остальное — явно
// в конкретном тесте; неожиданный fetch считается ошибкой теста.
const STARTUP_RESPONSES = {
  "GET /api/build": {
    ok: true,
    class: "Ведьма",
    ascendancy: "Инферналист",
    level: 90,
    slots: [],
  },
  "GET /api/advice": {
    problems: [],
    rows: [],
    life: 100,
    es: 50,
    pool: 150,
    ehp: 300,
    fire: 75,
    cold: 75,
    light: 75,
    chaos: 10,
  },
  "GET /api/applied": { ok: true, count: 0 },
  "GET /api/overlay/settings": { ok: true, overlayEnabled: true, overlayLocked: true },
  "GET /api/doctor": {
    ok: true,
    score: 80,
    color: "green",
    summary: "всё в порядке",
    problems: [],
    actions: [],
    notes: [],
  },
};

const apps = [];

/** Ждём, пока разрешатся промисы, не двигая таймеры. */
export async function flushPromises() {
  await vi.advanceTimersByTimeAsync(0);
}

/** Даёт jsdom показать открытие/закрытие `<dialog>`: своих этих методов у него нет. */
function installDialogPolyfill(window) {
  const proto = window.HTMLDialogElement && window.HTMLDialogElement.prototype;
  if (!proto) return;
  if (!proto.showModal) {
    proto.showModal = function showModal() {
      this.setAttribute("open", "");
    };
  }
  if (!proto.close) {
    proto.close = function close() {
      this.removeAttribute("open");
    };
  }
}

/**
 * Поднимает страницу из ui-web/index.html (или переданный html) в jsdom.
 *
 * location/navigator/fetch/alert подменены целиком: тесты не должны открывать
 * реальные окна, читать буфер обмена, перезагружать страницу или ходить в сеть.
 * Таймеры — фейковые, их включает setup.js. app.js здесь не исполняется:
 * модульные тесты сами импортируют нужный ui-web/js/*.js.
 */
export function createPage({
  search = "",
  hash = "",
  handlers = {},
  clipboard = null,
  html = INDEX_HTML,
} = {}) {
  const responses = { ...STARTUP_RESPONSES, ...handlers };
  const requests = [];
  const unexpected = [];

  function toResponse(data) {
    if (data && typeof data.json === "function") return data;
    return { json: async () => data };
  }

  function fetchMock(url, opts = {}) {
    const method = String(opts.method || "GET").toUpperCase();
    const key = `${method} ${url}`;
    const body = opts.body === undefined ? undefined : JSON.parse(opts.body);
    const request = { url: String(url), method, opts, body };
    requests.push(request);
    const handler = responses[key];
    if (handler === undefined) {
      unexpected.push(request);
      return Promise.reject(new Error(`Неожиданный fetch: ${key}`));
    }
    try {
      return Promise.resolve(typeof handler === "function" ? handler(request) : handler)
        .then(toResponse);
    } catch (error) {
      return Promise.reject(error);
    }
  }

  const dom = new JSDOM(html, { url: "http://localhost/" });
  installDialogPolyfill(dom.window);

  let currentHash = hash && !hash.startsWith("#") ? `#${hash}` : hash;
  const location = {
    search,
    get hash() {
      return currentHash;
    },
    set hash(value) {
      const text = String(value);
      currentHash = text.startsWith("#") ? text : `#${text}`;
    },
    reload: vi.fn(),
  };
  const readText = typeof clipboard === "function"
    ? clipboard
    : (clipboard && clipboard.readText) || (() => Promise.reject(new Error("буфер недоступен")));
  const navigator = {
    clipboard: { readText: vi.fn(readText) },
  };
  const alert = vi.fn();
  const fetch = vi.fn(fetchMock);

  vi.stubGlobal("window", dom.window);
  vi.stubGlobal("document", dom.window.document);
  vi.stubGlobal("location", location);
  vi.stubGlobal("navigator", navigator);
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal("alert", alert);

  const page = {
    dom,
    window: dom.window,
    document: dom.window.document,
    location,
    navigator,
    alert,
    fetch,
    requests,
    unexpected,
  };
  apps.push(page);

  // Удобные короткие обращения к DOM/событиям страницы.
  page.byId = (id) => page.document.getElementById(id);
  page.click = async (target) => {
    const element = typeof target === "string" ? page.byId(target) : target;
    if (!element) throw new Error(`Нет элемента для клика: ${target}`);
    element.click();
    await flushPromises();
  };
  page.advance = async (milliseconds) => {
    await vi.advanceTimersByTimeAsync(milliseconds);
  };
  page.dispatch = async (element, type) => {
    element.dispatchEvent(new page.window.Event(type, { bubbles: true }));
    await flushPromises();
  };
  return page;
}

/**
 * Поднимает страницу из ui-web/index.html в jsdom и выполняет настоящий app.js.
 *
 * После импорта модулей берёт тот же экземпляр состояния из js/state.js и
 * кладёт его в app.state — тесты работают с состоянием, а не с window.__*.
 */
export async function createApp(options = {}) {
  const app = createPage(options);

  // Каждый тест выполняет app.js заново, как новая загрузка страницы.
  vi.resetModules();
  await import("../../ui-web/app.js");
  const { state } = await import("../../ui-web/js/state.js");
  app.state = state;

  await flushPromises();
  return app;
}

/** Проверяет, что приложение не сделало незапланированных fetch. */
export function assertNoUnexpectedFetches() {
  const unexpected = apps.flatMap((app) => app.unexpected);
  if (unexpected.length) {
    const list = unexpected.map((r) => `${r.method} ${r.url}`).join(", ");
    throw new Error(`Неожиданный fetch (тест обязан его замокать): ${list}`);
  }
}

/** Закрывает jsdom-окна после теста. */
export function cleanupApps() {
  for (const app of apps) {
    app.dom.window.close();
  }
  apps.length = 0;
}
