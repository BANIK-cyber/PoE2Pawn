import { describe, expect, it, vi } from "vitest";
import { createPage } from "./helpers/harness.js";

async function loadBuild(options = {}) {
  const page = createPage(options);
  vi.resetModules();
  const build = await import("../ui-web/js/build.js");
  return { page, build };
}

describe("build.js: renderGear", () => {
  it("given нет rows в advice then пишет «нет данных»", async () => {
    // when
    const { page, build } = await loadBuild();
    build.renderGear({}, {});

    // then
    expect(page.byId("gear").textContent.trim()).toBe("нет данных");
  });

  it("given слоты и поля не заданы then рисует строки с заглушками и без классов редкости", async () => {
    // when
    const { page, build } = await loadBuild();
    build.renderGear({}, {
      rows: [
        { slot: "s1" },
        { slot: "s2", display: "D", name: "X" },
        { slot: "s3", name: "пусто", issues: ["в порядке", "мало"] },
      ],
    });

    // then
    const rows = [...page.byId("gear").querySelectorAll(".gear-row")];
    expect(rows).toHaveLength(3);
    expect(rows[0].classList.contains("empty")).toBe(true);
    expect(rows[0].querySelector(".slot").textContent).toBe("s1");
    expect(rows[0].querySelector(".it").textContent).toBe("—");
    expect(rows[0].querySelector(".tags")).toBeNull();
    expect(rows[0].querySelector(".it").className).not.toContain("rarity-");

    expect(rows[1].classList.contains("empty")).toBe(false);
    expect(rows[1].querySelector(".slot").textContent).toBe("D");
    expect(rows[1].querySelector(".it").textContent).toBe("X");
    expect(rows[1].querySelector(".base").textContent).toBe("");
    expect(rows[1].querySelector(".it").className).not.toContain("rarity-");

    expect(rows[2].classList.contains("empty")).toBe(true);
    expect(rows[2].querySelector(".tags").textContent).toBe("мало");
  });
});

describe("build.js: updateStatus", () => {
  it("given нет элементов статуса then updateStatus не падает", async () => {
    // when
    const { page, build } = await loadBuild({
      html: '<!DOCTYPE html><html><body><div id="buildLine">X</div></body></html>',
    });
    expect(() => build.updateStatus({ problems: [], life: 1, es: 2 })).not.toThrow();

    // then
    expect(page.byId("buildLine").textContent).toBe("X");
  });

  it("given нет problems в advice then пишет ноль проблем", async () => {
    // when
    const { page, build } = await loadBuild();
    build.updateStatus({ life: 10.4, es: 20.6 });

    // then
    expect(page.byId("statusLeft").textContent).toBe("Билд загружается…");
    expect(page.byId("statusRight").textContent).toBe("жизнь 10 · ES 21 · проблем 0");
  });
});

describe("build.js: renderDoctor", () => {
  it("given пустой ответ без проблем, действий, заметок и резюме then рисует заглушки", async () => {
    // when
    const { page, build } = await loadBuild();
    build.renderDoctor({ score: 0, color: "red" });

    // then
    const body = page.byId("doctorBody");
    expect(body.querySelector(".num").textContent).toBe("0");
    expect(body.querySelector(".num").getAttribute("style")).toBe("color:var(--red)");
    expect(body.textContent).toContain("главных проблем не видно");
    expect(body.textContent).toContain("крупных улучшений не нашлось");
    expect(body.querySelector(".doc-note")).toBeNull();
  });

  it("given проблема без названия и support без метки и detail then не рисует кнопку примерки", async () => {
    // when
    const { page, build } = await loadBuild();
    build.renderDoctor({
      score: 1,
      color: "amber",
      summary: "S",
      problems: [{ sev: "low" }],
      actions: [{ kind: "support", title: "T" }],
      notes: ["n"],
    });

    // then
    const body = page.byId("doctorBody");
    expect(body.querySelectorAll(".doc-prob")).toHaveLength(1);
    expect(body.querySelector(".doc-prob").textContent.trim()).toBe("");
    expect(body.querySelector(".doc-act button")).toBeNull();
    expect(body.querySelector(".doc-note").textContent).toBe("n");
  });
});
