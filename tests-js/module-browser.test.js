import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadBrowser(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const browser = await import("../ui-web/js/browser.js");
  return { page, browser };
}

describe("browser.js", () => {
  it("given страница then getSearch/getHash читают адрес, setHash его меняет", async () => {
    // when
    const { page, browser } = await loadBrowser({ search: "?demo=steps", hash: "#plan" });

    // then
    expect(browser.getSearch()).toBe("?demo=steps");
    expect(browser.getHash()).toBe("#plan");

    // when
    browser.setHash("item");

    // then
    expect(page.location.hash).toBe("#item");
    expect(browser.getHash()).toBe("#item");
  });

  it("given reloadPage then перезагружает страницу", async () => {
    // when
    const { page, browser } = await loadBrowser();
    browser.reloadPage();

    // then
    expect(page.location.reload).toHaveBeenCalledTimes(1);
  });

  it("given буфер отдал текст then readClipboardText возвращает его", async () => {
    // when
    const { browser } = await loadBrowser({
      clipboard: { readText: () => Promise.resolve("текст из буфера") },
    });

    // then
    await expect(browser.readClipboardText()).resolves.toBe("текст из буфера");
  });

  it("given доступ к буферу запрещён then readClipboardText отклоняется", async () => {
    // when
    const { browser } = await loadBrowser();

    // then
    await expect(browser.readClipboardText()).rejects.toThrow("буфер недоступен");
  });

  it("given later then вызывает функцию только после указанной задержки", async () => {
    // when
    const { browser } = await loadBrowser();
    const fn = vi.fn();
    browser.later(fn, 500);

    // then
    expect(fn).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(499);
    expect(fn).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(fn).toHaveBeenCalledTimes(1);
  });
});
