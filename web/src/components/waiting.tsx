import Link from "next/link";
import { companyFile, slug } from "@/lib/bot";
import { money } from "@/lib/format";
import { gapTo, quoteOf } from "@/lib/levels";
import type { Dashboard, Thesis } from "@/lib/schema";
import { Seal } from "./seal";
import { Spark } from "./spark";
import { Status } from "./status";
import s from "./waiting.module.css";

/** Candidates in order of how far the price still has to fall. */
export function Waiting({ theses, data }: { theses: Thesis[]; data: Dashboard }) {
  const rows = theses
    .flatMap((thesis) => {
      const target = thesis.entry_price_target;
      const now = quoteOf(thesis, data)?.price;
      return target ? [{ thesis, target, now, gap: now === undefined ? null : gapTo(now, target) }] : [];
    })
    .toSorted((a, b) => (a.gap ?? Infinity) - (b.gap ?? Infinity));

  // Exports from before the bot recorded prices only know what it would pay.
  const priced = rows.some((row) => row.now !== undefined);

  return (
    <>
      <p className={`quiet ${s.note}`}>
        It names its price in advance, then waits for the market to come down to it.{priced ? " Closest first." : null}
      </p>
      <div className={`panel ${s.board}`} data-priced={priced}>
        <div className={`${s.row} ${s.head}`} aria-hidden="true">
          <span className={s.name}>Company</span>
          <span className={s.spark}>Last 6 months</span>
          <span className={s.now}>Now</span>
          <span className={s.target}>Would pay</span>
          <span className={s.gap}>Too dear by</span>
        </div>
        <ul>
          {rows.map(({ thesis, target, now, gap }) => {
            const history = data.price_history[thesis.yf_symbol];
            const alarm = companyFile(thesis, data).alerts.length > 0;
            return (
              <li key={thesis.id} data-seal-host>
                <Link href={`/theses/${slug(thesis.yf_symbol)}`} prefetch className={s.row}>
                  <span className={s.seal}>
                    <Seal symbol={thesis.yf_symbol} conviction={thesis.conviction} />
                  </span>
                  <span className={s.name}>
                    <b>{thesis.company_name}</b>
                    <span className={s.status}>
                      <Status status={thesis.status} />
                      {alarm ? <span className={s.alarm}>, alarm set</span> : null}
                    </span>
                  </span>
                  <span className={s.spark}>{history ? <Spark history={history} target={target} /> : null}</span>
                  <span className={s.now} data-label="Now">
                    {now === undefined ? "\u2013" : money(now, thesis.currency)}
                  </span>
                  <span className={s.target} data-label="Would pay">
                    {money(target, thesis.currency)}
                  </span>
                  <span className={s.gap} data-label="Too dear">
                    {gap === null ? "\u2013" : gap <= 0 ? "In reach" : `${Math.round(gap)}%`}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      </div>
    </>
  );
}
