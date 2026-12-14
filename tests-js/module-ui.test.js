import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadUi(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const ui = await import("../ui-web/js/ui.js");
  return { page, ui };
}

function parse(html) {
  const box = document.createElement("div");
  box.innerHTML = html;
  return box;
}

describe("ui.js: el и esc", () => {
  it("given html с id then el находит элемент, отсутствующий id даёт null", async () => {
    // when
    const { page, ui } = await loadUi({
      html: '<!DOCTYPE html><html><body><div id="only">x</div></body></html>',
    });

    // then
    expect(ui.el("only")).toBe(page.byId("only"));
    expect(ui.el("missing")).toBeNull();
  });

  it("given строка со спецсимволами, null, undefined и число then esc экранирует и приводит к строке", async () => {
    // when
    const { ui } = await loadUi();

    // then
    expect(ui.esc('a & b < c > d " e')).toBe("a &amp; b &lt; c &gt; d &quot; e");
    expect(ui.esc(null)).toBe("");
    expect(ui.esc(undefined)).toBe("");
    expect(ui.esc(0)).toBe("0");
    expect(ui.esc(42)).toBe("42");
  });
});

describe("ui.js: card", () => {
  it("given цвет then карточка рисует стиль и экранирует ключ и значение", async () => {
    // when
    const { ui } = await loadUi();
    const box = parse(ui.card("K <", "V &", "var(--green)"));

    // then
    expect(box.querySelector(".card .k").textContent).toBe("K <");
    expect(box.querySelector(".card .v").textContent).toBe("V &");
    expect(box.querySelector(".card .v").getAttribute("style")).toBe("color:var(--green)");
  });

  it("given без цвета then у значения нет inline-стиля", async () => {
    // when
    const { ui } = await loadUi();
    const box = parse(ui.card("K", "V"));

    // then
    expect(box.querySelector(".card .v").getAttribute("style")).toBeNull();
  });
});

describe("ui.js: rowItem", () => {
  it.each([
    ["high", "var(--red)"],
    ["mid", "var(--amber)"],
    ["ok", "var(--green)"],
    [undefined, "var(--green)"],
    ["other", "var(--green)"],
  ])("given sev %s then цвет значения %s", async (sev, color) => {
    // when
    const { ui } = await loadUi();
    const box = parse(ui.rowItem({ t: "T", v: "V", d: "D", sev }));

    // then
    expect(box.querySelector(".row-item .val").getAttribute("style")).toBe(`color:${color}`);
    expect(box.querySelector(".row-item .d").textContent).toBe("D");
    if (sev === undefined) {
      expect(box.querySelector(".row-item").className.trim()).toBe("row-item");
    } else {
      expect(box.querySelector(".row-item").classList.contains(sev)).toBe(true);
    }
  });

  it("given без описания then нет строки .d, а текст экранирован", async () => {
    // when
    const { ui } = await loadUi();
    const box = parse(ui.rowItem({ t: "<T>", v: "&V" }));

    // then
    expect(box.querySelector(".row-item .d")).toBeNull();
    expect(box.querySelector(".row-item .t").textContent).toBe("<T>");
    expect(box.querySelector(".row-item .val").textContent).toBe("&V");
  });
});

describe("ui.js: priceBadge", () => {
  it("given валюта и amount then рисует картинку валюты и сумму", async () => {
    // when
    const { ui } = await loadUi();
    const box = parse(ui.priceBadge({ amount: "2 Divine", currency: "Divine" }));

    // then
    const img = box.querySelector(".price img");
    expect(img.getAttribute("src")).toBe("/assets/currency/divine.png");
    expect(img.getAttribute("alt")).toBe("divine");
    expect(img.getAttribute("onerror")).toBe("this.style.display='none'");
    expect(box.querySelector(".price").textContent).toBe("2 Divine");
  });

  it("given без валюты и только text then рисует текст без картинки", async () => {
    // when
    const { ui } = await loadUi();
    const box = parse(ui.priceBadge({ text: "2 chaos" }));

    // then
    expect(box.querySelector(".price img")).toBeNull();
    expect(box.querySelector(".price").textContent).toBe("2 chaos");
  });

  it("given без валюты, amount и text then сумма пустая", async () => {
    // when
    const { ui } = await loadUi();
    const box = parse(ui.priceBadge({ currency: "chaos" }));

    // then
    expect(box.querySelector(".price img")).not.toBeNull();
    expect(box.querySelector(".price").textContent).toBe("");
  });
});

describe("ui.js: fmtPct", () => {
  it.each([
    [1.24, "+1.2%"],
    [-0.5, "-0.5%"],
    [0, "0.0%"],
  ])("given %s then формат %s", async (value, expected) => {
    // when
    const { ui } = await loadUi();

    // then
    expect(ui.fmtPct(value)).toBe(expected);
  });
});
