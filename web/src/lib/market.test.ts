import assert from "node:assert/strict";
import { test } from "node:test";
import { partOfDay, tradingHours } from "./market.ts";

test("New York opens at 14:30 UTC in winter and 13:30 in summer, and not at weekends", () => {
  assert.deepEqual(tradingHours("2026-12-22"), [14.5 / 24, 21 / 24]);
  assert.deepEqual(tradingHours("2026-07-14"), [13.5 / 24, 20 / 24]);
  assert.equal(tradingHours("2026-12-20"), null);
});

test("noon is halfway through the day", () => {
  assert.equal(partOfDay("2026-12-22T12:00:00.000000+00:00"), 0.5);
});
