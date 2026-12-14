import { afterEach, beforeEach, vi } from "vitest";
import { assertNoUnexpectedFetches, cleanupApps } from "./helpers/harness.js";

beforeEach(() => {
  // Ни одного реального таймера: демо-режимы и загрузчики идут на фейковых.
  vi.useFakeTimers();
});

afterEach(() => {
  try {
    assertNoUnexpectedFetches();
  } finally {
    cleanupApps();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  }
});
