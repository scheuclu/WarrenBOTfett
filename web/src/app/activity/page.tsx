import type { Metadata } from "next";
import { Countdown } from "@/components/countdown";
import { Figures } from "@/components/figures";
import { NextSession } from "@/components/next-session";
import { Page } from "@/components/page";
import { Reveal } from "@/components/reveal";
import { SessionCard } from "@/components/session-card";
import { type DiaryDay, diary, isSession, wasPlaced } from "@/lib/bot";
import { getDashboard, getNextSession } from "@/lib/data";
import { dayNumber, money, monthLong, plural, time, weekday } from "@/lib/format";
import { hangsLeft, lanes } from "@/lib/lanes";
import { partOfDay, tradingHours } from "@/lib/market";
import type { Planned } from "@/lib/next";
import type { Dashboard } from "@/lib/schema";
import inner from "../inner.module.css";
import s from "./activity.module.css";

export const metadata: Metadata = {
  title: "Activity",
  description: "Every session WarrenBOTfett has run: what it looked at, what it decided, and what that cost.",
};

const HOURS = [0, 6, 12, 18, 24];
const at = (iso: string) => `${(partOfDay(iso) * 100).toFixed(2)}%`;

export default async function Activity() {
  const data = await getDashboard();
  const sessions = data.recent_runs.filter(isSession);
  const next = await getNextSession();
  const priciest = Math.max(...sessions.map((run) => run.cost_usd), 0.01);

  const days = diary(data.recent_runs);
  const nextDate = next?.wake_at_utc.slice(0, 10);
  if (nextDate && !days.some((day) => day.date === nextDate)) {
    days.unshift({ date: nextDate, sessions: [], checks: [], failures: [] });
  }

  return (
    <Page>
      <div className={`wrap ${inner.head}`}>
        <h1>What it has been doing</h1>
        <p className={inner.lede}>
          The bot looks at its portfolio every weekday and does deeper research once a week. When it wants to check something in between, it sets its own alarm. Each time it either trades or holds still.
        </p>
      </div>

      <div className={`wrap ${s.totals}`}>
        <div className="panel">
          <Figures
            items={[
              ...(next ? [{ label: "Wakes up again in", value: <Countdown at={next.wake_at_utc} /> }] : []),
              { label: "Sessions", value: sessions.length },
              { label: "Trades", value: data.recent_orders.filter(wasPlaced).length },
              { label: "AI fees", value: money(sessions.reduce((sum, run) => sum + run.cost_usd, 0), "USD") },
              { label: "Failed starts", value: data.recent_runs.filter((run) => run.status === "FAILED").length },
            ]}
          />
        </div>
      </div>

      <div className={`wrap ${s.diary}`}>
        <div className={s.axis}>
          <ul className={s.key}>
            <li>
              <i className={s.session} /> Session, larger if it cost more
            </li>
            <li>
              <i className={s.check} /> Price check
            </li>
            <li>
              <i className={s.failure} /> Failed
            </li>
            <li>
              <i className={s.market} /> New York is trading
            </li>
          </ul>
          <div className={s.hours} aria-hidden="true">
            {HOURS.map((hour) => (
              <span key={hour} style={{ left: `${(hour / 24) * 100}%` }}>
                {String(hour).padStart(2, "0")}
                {hour === 24 ? " UTC" : ""}
              </span>
            ))}
          </div>
        </div>
        <ol>
          {days.map((day) => (
            <Day
              key={day.date}
              day={day}
              data={data}
              next={day.date === nextDate ? next : undefined}
              priciest={priciest}
            />
          ))}
        </ol>
      </div>
    </Page>
  );
}

function Day({ day, data, next, priciest }: { day: DiaryDay; data: Dashboard; next?: Planned; priciest: number }) {
  const market = tradingHours(day.date);
  const failed = day.failures.length;
  // The planned session comes last, after those that have happened.
  const starts = [...day.sessions.map((run) => run.started_at), ...(next ? [next.wake_at_utc] : [])];
  const rows = lanes(starts.map(partOfDay));
  return (
    <li className={s.day}>
      <h2 className={s.date}>
        <span>{dayNumber(day.date)}</span>
        <span>
          {weekday(day.date)}
          <span className="quiet">{monthLong(day.date)}</span>
        </span>
      </h2>
      <Reveal className={s.track} style={{ "--rows": Math.max(1, ...rows.map((row) => row + 1)) } as React.CSSProperties}>
        {market ? (
          <i className={s.market} style={{ left: `${market[0] * 100}%`, right: `${100 - market[1] * 100}%` }} />
        ) : null}
        {day.checks.map((run) => (
          <i key={run.id} className={s.check} style={{ left: at(run.started_at) }} title={`Price check, ${time(run.started_at)}`} />
        ))}
        {day.failures.map((run) => (
          <i key={run.id} className={s.failure} style={{ left: at(run.started_at) }} title={`Failed, ${time(run.started_at)}`} />
        ))}
        {day.sessions.map((run, i) => (
          <a key={run.id} href={`#session-${run.id}`} {...mark(run.started_at, rows[i], 14 + 14 * Math.sqrt(run.cost_usd / priciest))}>
            <span>{time(run.started_at)}</span>
          </a>
        ))}
        {next ? (
          <span data-next="true" {...mark(next.wake_at_utc, rows[rows.length - 1], 22)}>
            <span>{time(next.wake_at_utc)}</span>
          </span>
        ) : null}
      </Reveal>

      <div className={s.entries}>
        {next ? (
          <NextSession session={next} title={`Next session at ${time(next.wake_at_utc)}`} />
        ) : null}
        {day.sessions.map((run) => (
          <SessionCard key={run.id} run={run} data={data} />
        ))}
        {failed > 0 ? (
          <p className={s.note}>
            {failed === 1
              ? `A session failed to start at ${time(day.failures[0].started_at)}.`
              : `${failed} sessions failed between ${time(day.failures[failed - 1].started_at)} and ${time(day.failures[0].started_at)}.`}
          </p>
        ) : null}
        {day.sessions.length + failed === 0 && !next ? (
          <p className={s.note}>It slept, apart from {plural(day.checks.length, "price check")}.</p>
        ) : null}
      </div>
    </li>
  );
}

/** Where and how large a session's dot is. */
function mark(iso: string, row: number, size: number) {
  return {
    className: s.mark,
    "data-side": hangsLeft(partOfDay(iso)) ? "left" : undefined,
    style: { left: at(iso), "--row": row, "--size": `${size.toFixed(1)}px` } as React.CSSProperties,
  };
}
