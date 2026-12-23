import assert from "node:assert/strict";
import { test } from "node:test";
import { nextSession } from "./next.ts";
import type { Run, Wakeup } from "./schema";

const regular_sessions = [
  { trigger_source: "baseline_market_session", run_mode: "MARKET_SESSION", weekdays: [0, 1, 2, 3, 4], time_utc: "15:00" },
  { trigger_source: "baseline_weekly_research", run_mode: "DEEP_RESEARCH", weekdays: [6], time_utc: "16:00" },
];
const alarm = (wake_at_utc: string, status = "PENDING") => ({ wake_at_utc, status, objective: "An alarm" }) as Wakeup;
const ran = (started_at: string, trigger_source = "baseline_market_session") => ({ started_at, trigger_source }) as Run;
const next = (now: string, upcoming_wakeups: Wakeup[] = [], recent_runs: Run[] = []) =>
  nextSession({ upcoming_wakeups, recent_runs, regular_sessions }, Date.parse(now))?.wake_at_utc;

// 23 December 2026 is a Wednesday.
test("a regular session comes before an alarm that is weeks away", () => {
  const alarms = [alarm("2027-01-13T14:45:00Z")];
  assert.equal(next("2026-12-23T17:00:00Z", alarms, [ran("2026-12-23T15:01:26+00:00")]), "2026-12-24T15:00:00Z");
});

test("an alarm that rings first comes first", () => {
  const alarms = [alarm("2026-12-24T09:30:00Z", "DISPATCHED"), alarm("2026-12-24T14:45:00Z")];
  assert.equal(next("2026-12-24T08:00:00Z", alarms), "2026-12-24T14:45:00Z");
});

test("the weekend has no session until Sunday's research", () => {
  assert.equal(next("2026-12-25T18:00:00Z"), "2026-12-27T16:00:00Z");
  assert.equal(next("2026-12-27T18:00:00Z"), "2026-12-28T15:00:00Z");
});

test("a session that is due stays next until it has run or is too late to start", () => {
  assert.equal(next("2026-12-23T15:10:00Z"), "2026-12-23T15:00:00Z");
  assert.equal(next("2026-12-23T15:10:00Z", [], [ran("2026-12-23T15:01:26+00:00")]), "2026-12-24T15:00:00Z");
  assert.equal(next("2026-12-23T15:26:00Z"), "2026-12-24T15:00:00Z");
});

test("a session the bot ran for another reason does not replace the regular one", () => {
  assert.equal(next("2026-12-23T14:50:00Z", [], [ran("2026-12-23T14:45:40+00:00", "self_wakeup_5")]), "2026-12-23T15:00:00Z");
});

test("without a published schedule, only alarms count", () => {
  const data = { upcoming_wakeups: [alarm("2027-01-13T14:45:00Z")], recent_runs: [], regular_sessions: [] };
  assert.equal(nextSession(data, Date.parse("2026-12-23T17:00:00Z"))?.wake_at_utc, "2027-01-13T14:45:00Z");
  assert.equal(nextSession({ ...data, upcoming_wakeups: [] }, 0), undefined);
});
