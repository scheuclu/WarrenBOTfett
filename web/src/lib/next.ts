import { DAY_MS } from "./chart.ts";
import type { Dashboard, RegularSession, Run, Wakeup } from "./schema";

export type Planned = Pick<Wakeup, "wake_at_utc" | "objective">;

/** The bot's scheduler can start a regular session this late. After that it skips the day. */
const LATEST_START_MS = 25 * 60_000;

const TASKS: Record<string, string> = {
  MARKET_SESSION: "The regular session: go through the portfolio, the companies it follows and the news, then decide whether to trade.",
  DEEP_RESEARCH: "The weekly research session: look at the wider economy, screen the S&P 500 for new ideas and work through its research list.",
};

function nextRegular(session: RegularSession, runs: Run[], now: number): Planned | undefined {
  for (let ahead = 0; ahead <= 7; ahead++) {
    const date = new Date(now + ahead * DAY_MS).toISOString().slice(0, 10);
    const at = `${date}T${session.time_utc}:00Z`;
    const weekday = (new Date(at).getUTCDay() + 6) % 7;
    if (!session.weekdays.includes(weekday) || now > Date.parse(at) + LATEST_START_MS) continue;
    if (runs.some((run) => run.trigger_source === session.trigger_source && run.started_at.startsWith(date))) continue;
    return { wake_at_utc: at, objective: TASKS[session.run_mode] ?? "A regular session." };
  }
}

/** Whichever comes first: an alarm the bot has set itself, or a session it runs every week. */
export function nextSession(
  data: Pick<Dashboard, "upcoming_wakeups" | "regular_sessions" | "recent_runs">,
  now: number,
): Planned | undefined {
  const alarms: Planned[] = data.upcoming_wakeups.filter((wakeup) => wakeup.status === "PENDING");
  const regular = data.regular_sessions.flatMap((session) => nextRegular(session, data.recent_runs, now) ?? []);
  return [...alarms, ...regular].toSorted((a, b) => Date.parse(a.wake_at_utc) - Date.parse(b.wake_at_utc))[0];
}
