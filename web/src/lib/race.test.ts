import assert from "node:assert/strict";
import { test } from "node:test";
import { nearest, niceTicks, type RacePoint, raceGeometry, VIEW } from "./race.ts";

const point = (date: string, bot: number, index: number): RacePoint => ({ date, bot, index, gap: bot - index });
const shapes = (path: string) => path.split("Z").filter(Boolean).length;

test("the area splits where the lines cross", () => {
  const { aheadPath, behindPath } = raceGeometry([point("2027-01-01", 0, 1), point("2027-01-02", 1, 0)]);
  assert.equal(shapes(behindPath), 1);
  assert.equal(shapes(aheadPath), 1);
  assert.ok(behindPath.includes(`${VIEW.width / 2} `), "they cross halfway");
});

test("x follows the calendar, so a missing day leaves a gap", () => {
  const { x } = raceGeometry([point("2027-01-01", 0, 0), point("2027-01-02", 1, 0), point("2027-01-05", 1, 0)]);
  assert.deepEqual(x, [0, VIEW.width / 4, VIEW.width]);
});

test("a single day still draws", () => {
  const geometry = raceGeometry([point("2027-01-01", 0, 0)]);
  assert.ok([...geometry.x, ...geometry.botY, ...geometry.indexY].every(Number.isFinite));
  assert.ok(geometry.ticks.some((tick) => tick.value === 0));
});

test("ticks are round numbers inside the range", () => {
  assert.deepEqual(niceTicks(-3, 41), [0, 20, 40]);
  assert.deepEqual(niceTicks(-0.17, 0.44), [0, 0.2, 0.4]);
});

test("nearest finds the closest day", () => {
  assert.equal(nearest([0, 250, 1000], 600), 1);
  assert.equal(nearest([0, 250, 1000], 700), 2);
});
