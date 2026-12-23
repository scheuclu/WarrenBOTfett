import assert from "node:assert/strict";
import { test } from "node:test";
import { monthTicks, pathOf, spread, toPoints, viewOf, xOf, yOf, zoom } from "./chart.ts";

const history = { dates: ["2026-06-01", "2026-09-01", "2026-12-01"], closes: [100, 120, 110] };

test("the broker's newer price is added, an older one is not", () => {
  assert.equal(toPoints(history, { date: "2026-12-02", close: 111 }).length, 4);
  assert.equal(toPoints(history, { date: "2026-12-01", close: 111 }).length, 3);
  assert.deepEqual(toPoints(undefined, { date: "2026-12-01", close: 1 }), []);
});

test("the view covers the prices and the levels, and leaves room ahead", () => {
  const points = toPoints(history);
  const view = viewOf(points, 12, [80, 150], 0);
  assert.equal(view.from, points[0].t);
  assert.ok(view.low < 80 && view.high > 150);
  assert.equal(xOf(view, view.from), 0);
  assert.ok(xOf(view, points[2].t) < 100);
  assert.ok(yOf(view, 150) < yOf(view, 80), "higher prices sit higher");
});

test("a short view still draws the line in from the edge", () => {
  const points = toPoints(history);
  assert.equal(pathOf(viewOf(points, 1, [], 0), points).split("L").length, 2);
});

test("zooming a drawn point lands where the new view would draw it", () => {
  const points = toPoints(history);
  const year = viewOf(points, 12, [150], 0);
  const quarter = viewOf(points, 3, [], 0);
  const by = zoom(year, quarter);
  const { t, close } = points[1];
  assert.ok(Math.abs(xOf(year, t) * by.scaleX + by.x - xOf(quarter, t)) < 1e-9);
  assert.ok(Math.abs(yOf(year, close) * by.scaleY + by.y - yOf(quarter, close)) < 1e-9);
});

test("labels move apart and stay inside", () => {
  assert.deepEqual(spread([50, 51, 10], 8), [50, 58, 10]);
  assert.deepEqual(spread([98, 99], 8), [92, 100]);
});

test("month ticks thin out", () => {
  const view = viewOf(toPoints(history), 12, [], 0);
  assert.ok(monthTicks(view, 3).length <= 3);
});
