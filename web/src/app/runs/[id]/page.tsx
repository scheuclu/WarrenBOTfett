import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Dated } from "@/components/dated";
import { Episode } from "@/components/episode";
import { Figures } from "@/components/figures";
import { Glyph, kindOf } from "@/components/glyph";
import { Marked } from "@/components/marked";
import { Page } from "@/components/page";
import { Prose } from "@/components/prose";
import { Seal } from "@/components/seal";
import { Status } from "@/components/status";
import { Trade } from "@/components/trade";
import { companiesIn, findSession, hasFailed, isOut, isOwned, isSession, modeLabel, ordersInRun, runTitle, slug } from "@/lib/bot";
import { getDashboard, getDashboardWith, getVideos } from "@/lib/data";
import { compact, day, duration, money, time } from "@/lib/format";
import { quoteOf } from "@/lib/levels";
import type { Alert, Dashboard } from "@/lib/schema";
import { humanize, opening, paragraphs, plainText } from "@/lib/text";
import { videoAbout } from "@/lib/videos";
import inner from "../../inner.module.css";
import s from "./run.module.css";

/** The whole page depends on the URL. Links to it prefetch in full, so there is no shell worth sharing. */
export const instant = false;

type Props = { params: Promise<{ id: string }> };

async function load(params: Props["params"]) {
  const { id } = await params;
  const data = await getDashboardWith(({ recent_runs }) => findSession(recent_runs, id) !== undefined);
  const run = findSession(data.recent_runs, id);
  if (!run) return { data };
  const sessions = data.recent_runs.filter(isSession).toSorted((a, b) => a.id - b.id);
  const index = sessions.indexOf(run);
  return { data, run, earlier: sessions[index - 1], later: sessions[index + 1] };
}

export async function generateStaticParams() {
  const { recent_runs } = await getDashboard();
  const params = recent_runs.filter(isSession).map((run) => ({ id: String(run.id) }));
  // The build needs at least one page to check; an unknown id renders as not found.
  return params.length > 0 ? params : [{ id: "0" }];
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { data, run } = await load(params);
  if (!run) return { title: "Not found" };
  return {
    title: `${runTitle(run, data.recent_orders, data)}, ${day(run.started_at)}`,
    description: opening(run.summary_markdown ?? "").slice(0, 180),
  };
}

export default async function RunPage({ params }: Props) {
  const { data, run, earlier, later } = await load(params);
  if (!run) notFound();

  const orders = ordersInRun(run, data.recent_orders);
  const alerts = data.armed_alerts.filter((alert) => alert.created_by_run_id === run.id);
  const wakeups = data.upcoming_wakeups.filter((wakeup) => wakeup.created_by_run_id === run.id);
  const companies = companiesIn(run, data.theses);
  const video = videoAbout(run, await getVideos(), data.recent_runs);
  const took = duration(run.started_at, run.finished_at);
  const model = run.model_used?.split(":").pop();
  const summary = (run.summary_markdown ?? "").trim();
  // The bot used to sum up before its orders were sent, so some summaries claim trades that failed.
  const unaware = orders.some(hasFailed) && !/\bfailed\b/i.test(summary);
  // Most summaries are one long block. If the bot did lay it out, keep its layout.
  const [lead, ...rest] = summary.includes("\n") ? [] : [opening(summary), ...paragraphs(plainText(summary).slice(opening(summary).length))];

  return (
    <Page>
      <div className={`wrap ${s.hero}`}>
        <Link href="/activity" className={`quiet ${s.back}`}>
          All activity
        </Link>
        <Glyph kind={kindOf(run, data.recent_orders)} />
        <div>
          <h1>{runTitle(run, data.recent_orders, data)}</h1>
          <p className={`quiet ${s.when}`}>
            {modeLabel(run.run_mode)} on {day(run.started_at)} at {time(run.started_at)} UTC
          </p>
        </div>
      </div>

      <div className={`wrap ${s.board}`}>
        <div className="panel">
          <Figures
            items={[
              ...(model ? [{ label: "Model", value: model }] : []),
              ...(took ? [{ label: "Took", value: took }] : []),
              { label: "Read", value: <Tokens count={run.input_tokens} /> },
              { label: "Wrote", value: <Tokens count={run.output_tokens} /> },
              { label: "Cost", value: money(run.cost_usd, "USD") },
            ]}
          />
          <div className={s.report} data-aside={companies.length > 0}>
            <div className={s.words}>
              {unaware ? <p className={s.note}>The bot wrote this before it knew that its order had failed.</p> : null}
              {lead ? (
                <>
                  <p className={s.lead}>{lead}</p>
                  {rest.map((paragraph) => (
                    <p key={paragraph}>
                      <Marked>{paragraph}</Marked>
                    </p>
                  ))}
                </>
              ) : (
                <Prose>{summary || "It left no notes."}</Prose>
              )}
            </div>
            {companies.length > 0 ? (
              <aside>
                <h2>In this session</h2>
                <ul>
                  {companies.map((thesis) => (
                    <li key={thesis.id} data-seal-host>
                      <Link href={`/theses/${slug(thesis.yf_symbol)}`} prefetch>
                        <span className={s.seal}>
                          <Seal
                            symbol={thesis.yf_symbol}
                            conviction={thesis.conviction}
                            tone={isOwned(thesis) ? "bot" : isOut(thesis) ? "faint" : "ink"}
                          />
                        </span>
                        <span>
                          <b>{thesis.company_name}</b>
                          <span className={s.status}>
                            <Status status={thesis.status} />
                          </span>
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </aside>
            ) : null}
          </div>
        </div>
      </div>

      {video ? (
        <section className={`wrap ${inner.section}`}>
          <h2>The video about this day</h2>
          <Episode video={video} />
        </section>
      ) : null}

      {orders.length > 0 ? (
        <section className={`wrap ${inner.section}`}>
          <h2>{orders.length === 1 ? "The trade" : "The trades"}</h2>
          <div className={s.below}>
            {orders.map((order) => (
              <Trade key={order.id} order={order} data={data} />
            ))}
          </div>
        </section>
      ) : null}

      {wakeups.length + alerts.length > 0 ? (
        <section className={`wrap ${inner.section}`}>
          <h2>Alarms it set before going back to sleep</h2>
          <ul className={`${s.below} ${s.alarms}`}>
            {wakeups.map((wakeup) => (
              <Dated key={`w${wakeup.id}`} date={wakeup.wake_at_utc}>
                <h3>Wake up at {time(wakeup.wake_at_utc)} UTC</h3>
                <p>{humanize(wakeup.objective)}</p>
              </Dated>
            ))}
            {alerts.map((alert) => (
              <PriceAlarm key={`a${alert.id}`} alert={alert} data={data} />
            ))}
          </ul>
        </section>
      ) : null}

      {earlier || later ? (
        <nav className={`wrap ${inner.section} ${s.turn}`} aria-label="Sessions">
          {earlier ? (
            <Link href={`/runs/${earlier.id}`} rel="prev" className="panel">
              <span>Before this</span>
              {runTitle(earlier, data.recent_orders, data)}
            </Link>
          ) : (
            <span />
          )}
          {later ? (
            <Link href={`/runs/${later.id}`} rel="next" className={`panel ${s.later}`}>
              <span>After this</span>
              {runTitle(later, data.recent_orders, data)}
            </Link>
          ) : null}
        </nav>
      ) : null}
    </Page>
  );
}

function Tokens({ count }: { count: number }) {
  return (
    <>
      {compact(count)} <small>tokens</small>
    </>
  );
}

function PriceAlarm({ alert, data }: { alert: Alert; data: Dashboard }) {
  const thesis = data.theses.find((candidate) => candidate.yf_symbol === alert.yf_symbol);
  const quote = thesis ? quoteOf(thesis, data) : null;
  const side = alert.operator === "<=" ? "falls to" : "rises to";
  const currency = thesis?.currency ?? "USD";
  return (
    <li className={s.alarm}>
      <Glyph kind="alarm" />
      <div>
        <h3>
          If {thesis?.company_name ?? alert.yf_symbol}{" "}
          {alert.metric === "PRICE" ? `${side} ${money(alert.threshold, currency)}` : `moves ${alert.threshold}% in a day`}
        </h3>
        <p>
          {quote && alert.metric === "PRICE" ? `It is at ${money(quote.price, currency)} now. ` : ""}
          {humanize(alert.objective)}
        </p>
      </div>
    </li>
  );
}
