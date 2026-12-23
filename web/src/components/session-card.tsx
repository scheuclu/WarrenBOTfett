import Link from "next/link";
import { companiesIn, modeLabel, runTitle } from "@/lib/bot";
import { dayShort, duration, money, time } from "@/lib/format";
import type { Dashboard, Run } from "@/lib/schema";
import { opening } from "@/lib/text";
import { Glyph, kindOf } from "./glyph";
import s from "./session-card.module.css";

/** One session at a glance. The whole card opens it. */
export function SessionCard({ run, data, dated = false }: { run: Run; data: Dashboard; dated?: boolean }) {
  const companies = companiesIn(run, data.theses);
  const took = duration(run.started_at, run.finished_at);
  return (
    <article id={`session-${run.id}`} className={`panel ${s.card}`}>
      <Glyph kind={kindOf(run, data.recent_orders)} />
      <div>
        <h3>
          <Link href={`/runs/${run.id}`} prefetch>
            {runTitle(run, data.recent_orders, data)}
          </Link>
        </h3>
        <p className={s.facts}>
          <span>
            {dated ? `${dayShort(run.started_at)}, ` : ""}
            {time(run.started_at)}
          </span>
          <span>{modeLabel(run.run_mode)}</span>
          {took ? <span>{took}</span> : null}
          <span>{money(run.cost_usd, "USD")}</span>
        </p>
        <p className={s.excerpt}>{opening(run.summary_markdown ?? "", 60)}</p>
        {companies.length > 0 ? (
          <p className={s.companies}>
            {companies.map((thesis) => (
              <span key={thesis.id}>{thesis.yf_symbol}</span>
            ))}
          </p>
        ) : null}
      </div>
    </article>
  );
}
