import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ViewTransition } from "react";
import { Conviction } from "@/components/conviction";
import { Dated } from "@/components/dated";
import { Figures } from "@/components/figures";
import { Marked } from "@/components/marked";
import { Page } from "@/components/page";
import { PriceChart } from "@/components/price-chart";
import { PriceScale } from "@/components/price-scale";
import { Rules } from "@/components/rules";
import { Seal } from "@/components/seal";
import { Status } from "@/components/status";
import { chapters, companyFile, findThesis, isOut, isOwned, slug, statusLabel } from "@/lib/bot";
import { getDashboard, getDashboardWith } from "@/lib/data";
import { dayTime, money, quantity } from "@/lib/format";
import { gapTo, levelsOf, quoteOf } from "@/lib/levels";
import { ruling, tripwires, upcoming, vitals } from "@/lib/notes";
import type { Position, Thesis } from "@/lib/schema";
import { humanize, opening } from "@/lib/text";
import inner from "../../inner.module.css";
import s from "./thesis.module.css";

/** The whole page depends on the URL. Links to it prefetch in full, so there is no shell worth sharing. */
export const instant = false;

type Props = { params: Promise<{ symbol: string }> };

async function load(params: Props["params"]) {
  const { symbol } = await params;
  const data = await getDashboardWith(({ theses }) => findThesis(theses, symbol) !== undefined);
  return { data, thesis: findThesis(data.theses, symbol) };
}

export async function generateStaticParams() {
  const { theses } = await getDashboard();
  return theses.map((thesis) => ({ symbol: slug(thesis.yf_symbol) }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { thesis } = await load(params);
  if (!thesis) return { title: "Not found" };
  return { title: thesis.company_name, description: `${statusLabel(thesis.status)}. ${thesis.bull_case}`.slice(0, 180) };
}

function summary(thesis: Thesis, position: Position | undefined, currency: string): string {
  if (position && isOwned(thesis)) {
    const moved = position.pnl_pct < 0 ? "down" : "up";
    return `It holds ${quantity(position.quantity)} shares worth ${money(position.market_value_ccy, currency)}, ${moved} ${Math.abs(position.pnl_pct).toFixed(2)}% on what it paid.`;
  }
  if (thesis.status === "INVALIDATED") return "It looked closely and ruled this one out.";
  if (thesis.status === "EXITED") return "It owned this one and has sold.";
  const price = thesis.entry_price_target ? money(thesis.entry_price_target, thesis.currency) : null;
  if (thesis.status === "APPROVED" && price) {
    return `Cleared to buy below ${price}, for up to ${thesis.target_weight_pct}% of the portfolio.`;
  }
  return price ? `It likes the company but not the price. It would look again below ${price}.` : "It is keeping an eye on this one.";
}

function distance(price: number, exit: number): string {
  const gap = gapTo(price, exit);
  return gap >= 0
    ? `The price is ${gap.toFixed(1)}% above that now.`
    : `The price is already ${(-gap).toFixed(1)}% below that.`;
}

export default async function ThesisPage({ params }: Props) {
  const { data, thesis } = await load(params);
  if (!thesis) notFound();

  const file = companyFile(thesis, data);
  const quote = quoteOf(thesis, data);
  const history = data.price_history[thesis.yf_symbol];
  const levels = quote ? levelsOf(thesis, file, quote.price) : [];
  const exit = levels.find((level) => level.kind === "exit");
  const tone = isOwned(thesis) ? "bot" : isOut(thesis) ? "faint" : "ink";
  const opinion = thesis.red_team_verdict ? ruling(thesis.red_team_verdict) : null;
  const story = chapters(file, data);

  const events = thesis.catalysts.map(upcoming);
  const agenda = [
    ...events.map((event) => ({ ...event, at: event.date })),
    ...file.wakeups.map((wakeup) => ({
      at: wakeup.wake_at_utc,
      title: "Wakes up to check on it",
      detail: humanize(wakeup.objective),
    })),
  ].toSorted((a, b) => (a.at ? Date.parse(a.at) : Infinity) - (b.at ? Date.parse(b.at) : Infinity));

  return (
    <Page>
      <div className={`wrap ${s.hero}`} data-seal-host>
        <Link href="/theses" className={`quiet ${s.back}`}>
          All theses
        </Link>
        <ViewTransition name={`seal-${slug(thesis.yf_symbol).replace(/\W/g, "-")}`} share="morph" default="none">
          <div className={s.seal}>
            <Seal symbol={thesis.yf_symbol} conviction={thesis.conviction} tone={tone} />
          </div>
        </ViewTransition>
        <div>
          <h1>{thesis.company_name}</h1>
          <p className={s.facts}>
            <Status status={thesis.status} />
            <span className="quiet">{thesis.yf_symbol}</span>
            <span className="quiet">{thesis.sector}</span>
          </p>
        </div>
        <p className={s.summary}>{summary(thesis, file.position, data.analytics.account_ccy)}</p>
      </div>

      <div className={`wrap ${s.board}`}>
        <div className="panel">
          {history && quote ? (
            <PriceChart
              history={history}
              latest={{ date: quote.date, close: quote.price }}
              currency={thesis.currency}
              levels={levels}
              trades={file.orders.map((order) => ({
                date: order.created_at,
                label: order.side === "BUY" ? "Bought" : "Sold",
              }))}
              events={events.flatMap((event) =>
                event.date ? [{ date: event.date, label: /earnings|guidance|results/i.test(event.title) ? "Earnings" : "" }] : [],
              )}
            />
          ) : (
            <PriceScale thesis={thesis} now={quote?.price} />
          )}
          <div className={s.strip}>
            <Figures
              items={[
                { label: "Conviction", value: <Conviction value={thesis.conviction} /> },
                {
                  label: isOwned(thesis) ? "Position size" : "Would put in",
                  value: thesis.target_weight_pct > 0 ? `${thesis.target_weight_pct}%` : "Nothing",
                },
                ...(thesis.time_horizon_months
                  ? [{ label: "Looking ahead", value: `${thesis.time_horizon_months} months` }]
                  : []),
                ...vitals(thesis.bull_case, thesis.bear_case).slice(0, 4),
              ]}
            />
          </div>
        </div>
      </div>

      <section className={`wrap ${inner.section}`}>
        <h2>The argument</h2>
        <div className={`panel ${s.argument}`}>
          <div className={s.side} data-side="for">
            <h3>For</h3>
            <p>
              <Marked>{humanize(thesis.bull_case)}</Marked>
            </p>
          </div>
          <div className={s.side} data-side="against">
            <h3>Against</h3>
            <p>
              <Marked>{humanize(thesis.bear_case)}</Marked>
            </p>
          </div>
          {opinion ? (
            <div className={s.ruling}>
              <p className={s.decision}>{opinion.title}</p>
              <div>
                <p>
                  <Marked>{opinion.text}</Marked>
                </p>
                <p className={s.source}>A second AI reads every thesis and argues against it.</p>
              </div>
            </div>
          ) : null}
        </div>
      </section>

      <div className={`wrap ${inner.section} ${s.pair}`}>
        <section>
          <h2>{isOut(thesis) ? "What settled it" : "What would change its mind"}</h2>
          <Rules
            items={tripwires(thesis.invalidation_rules).map((text) => ({
              text,
              aside: exit && quote && text.includes(`$${exit.price}`) ? distance(quote.price, exit.price) : undefined,
            }))}
          />
        </section>
        {agenda.length > 0 ? (
          <section>
            <h2>What it is waiting for</h2>
            <ul className={s.agenda}>
              {agenda.map((item) => (
                <Dated key={item.title + item.at} date={item.at}>
                  <h3>{item.title}</h3>
                  {item.detail ? <p>{item.detail}</p> : null}
                </Dated>
              ))}
            </ul>
          </section>
        ) : null}
      </div>

      {story.length > 0 ? (
        <section className={`wrap ${inner.section}`}>
          <h2>The story so far</h2>
          <ol className={s.story}>
            {story.map((chapter) => (
              <li key={chapter.key} data-trade={chapter.order !== undefined}>
                <p className={s.when}>{dayTime(chapter.at)}</p>
                <div>
                  <h3>{chapter.run ? <Link href={`/runs/${chapter.run.id}`}>{chapter.title}</Link> : chapter.title}</h3>
                  <p>{chapter.order ? humanize(chapter.text) : opening(chapter.text)}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      ) : null}
    </Page>
  );
}
