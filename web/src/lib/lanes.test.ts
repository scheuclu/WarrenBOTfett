import assert from "node:assert/strict";
import { test } from "node:test";
import { lanes } from "./lanes.ts";

const at = (time: string) => {
  const [hours, minutes] = time.split(":").map(Number);
  return (hours + minutes / 60) / 24;
};
const rows = (...times: string[]) => lanes(times.map(at));

test("sessions that are hours apart share a row", () => {
  assert.deepEqual(rows("09:00", "15:00", "21:00"), [0, 0, 0]);
});

test("sessions that are minutes apart get a row each, earliest on top", () => {
  assert.deepEqual(rows("16:06", "15:35", "15:01", "14:45"), [3, 2, 1, 0]);
});

test("a row is used again once there is room", () => {
  assert.deepEqual(rows("09:00", "09:30", "15:00"), [0, 1, 0]);
});

test("a late label hangs left, so it needs room before its dot", () => {
  assert.deepEqual(rows("16:00", "22:00"), [0, 0]);
  assert.deepEqual(rows("18:00", "22:00"), [0, 1]);
  assert.deepEqual(rows("16:00", "20:00"), [0, 0]);
});

test("a day without sessions has no rows", () => {
  assert.deepEqual(rows(), []);
});
