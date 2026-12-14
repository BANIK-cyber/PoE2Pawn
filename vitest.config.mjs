import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "jsdom",
    include: ["tests-js/**/*.test.js"],
    setupFiles: ["tests-js/setup.js"],
    coverage: {
      provider: "v8",
      reporter: ["text", "json-summary", "json"],
      include: ["ui-web/app.js", "ui-web/js/*.js"],
    },
  },
});
