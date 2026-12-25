import assert from "node:assert/strict";
import { test } from "node:test";
import { investedSentence, standing, standingText } from "./standing.ts";

test("a gap too small to matter is level, in either direction", () => {
  assert.deepEqual(standing(-0.002), { kind: "level" });
  assert.deepEqual(standing(0.049), { kind: "level" });
  assert.equal(standingText(0), "Level with the S&P 500");
});

test("a real gap says who leads and by how much", () => {
  assert.equal(standingText(0.06), "0.06 points ahead of the S&P 500");
  assert.equal(standingText(-7.866), "7.87 points behind the S&P 500");
});

test("money in cash or a cash-like fund is waiting, not invested", () => {
  assert.equal(investedSentence(96.5), "Almost all of it is waiting to be invested");
  assert.equal(investedSentence(42.4), "42% of it is waiting to be invested");
  assert.equal(investedSentence(3.2), "Nearly all of it is invested");
});
