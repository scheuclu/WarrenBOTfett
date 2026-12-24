import assert from "node:assert/strict";
import { test } from "node:test";
import { companyName, diary, runTitle, shortName, slug } from "./bot.ts";
import type { Order, Run } from "./schema.ts";

const run = (id: number, started_at: string, status: string, run_mode = "MARKET_SESSION") =>
  ({ id, started_at, status, run_mode }) as Run;

test("days are newest first, with each kind of run kept apart", () => {
  const days = diary([
    run(1, "2027-01-04T09:00:00Z", "COMPLETED"),
    run(2, "2027-01-05T09:00:00Z", "FAILED"),
    run(3, "2027-01-05T10:00:00Z", "FAILED"),
    run(4, "2027-01-05T11:00:00Z", "COMPLETED", "SNAPSHOT_ONLY"),
    run(5, "2027-01-05T12:00:00Z", "RUNNING"),
  ]);
  assert.deepEqual(days.map((day) => day.date), ["2027-01-05", "2027-01-04"]);
  assert.deepEqual(days[0].failures.map((failed) => failed.id), [3, 2]);
  assert.deepEqual(days[0].checks.map((check) => check.id), [4]);
  assert.deepEqual(days[0].sessions, [], "a session that has not finished has no page to open");
  assert.deepEqual(days[1].sessions.map((session) => session.id), [1]);
});

test("fund names lose the legal tail", () => {
  assert.equal(shortName("iShares Core S&P 500 UCITS ETF USD (Acc)"), "iShares Core S&P 500");
  assert.equal(shortName("Vanguard S&P 500 (Acc)"), "Vanguard S&P 500");
  assert.equal(shortName("Alphabet (Class A)"), "Alphabet (Class A)");
});

test("a ticker nobody has named yet loses its exchange letter", () => {
  assert.equal(companyName("VUAAm_EQ", { theses: [], latest_positions: [] }), "VUAA");
});

test("a fund keeps its name after the bot has sold it", () => {
  assert.equal(companyName("SXR8d_EQ", { theses: [], latest_positions: [] }), "iShares Core S&P 500");
});

test("a session whose order failed does not claim it held still", () => {
  const session = { ...run(19, "2026-12-23T14:45:55Z", "COMPLETED"), finished_at: "2026-12-23T14:47:47Z" };
  const order = (status: string, side = "BUY") =>
    ({ t212_ticker: "SXR8d_EQ", side, status, created_at: "2026-12-23T14:47:46Z" }) as Order;
  const title = (...orders: Order[]) => runTitle(session, orders, { theses: [], latest_positions: [] });
  assert.equal(title(order("FAILED")), "Tried to buy iShares Core S&P 500, but the order failed");
  assert.equal(title(order("REJECTED", "SELL")), "Tried to sell iShares Core S&P 500, but the order failed");
  assert.equal(title(order("FAILED"), order("FAILED")), "Tried 2 trades, but the orders failed");
  assert.equal(title(order("NEW"), order("FAILED", "SELL")), "Bought iShares Core S&P 500");
  assert.equal(title(order("DRY_RUN")), "Held still, made no trades");
  assert.equal(title(), "Held still, made no trades");
});

test("slugs are lowercase", () => {
  assert.equal(slug("BRK-B"), "brk-b");
});
