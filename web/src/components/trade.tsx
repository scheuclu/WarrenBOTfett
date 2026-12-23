import Link from "next/link";
import { companyName, hasFailed, slug, tradeVerb } from "@/lib/bot";
import { dayTime, money, quantity } from "@/lib/format";
import type { Dashboard, Order } from "@/lib/schema";
import { humanize } from "@/lib/text";
import { Glyph } from "./glyph";
import { Marked } from "./marked";
import s from "./trade.module.css";

/** An order slip: what changed hands, for how much, and the reason it gave. */
export function Trade({ order, data }: { order: Order; data: Dashboard }) {
  const name = companyName(order.t212_ticker, data);
  const thesis = data.theses.find((candidate) => candidate.t212_ticker === order.t212_ticker);
  const buying = order.side === "BUY";
  const failed = hasFailed(order);
  return (
    <article className={`panel ${s.slip}`}>
      <Glyph kind={failed ? "failed" : buying ? "buy" : "sell"} />
      <div>
        <h3>
          {tradeVerb(order)} {thesis ? <Link href={`/theses/${slug(thesis.yf_symbol)}`}>{name}</Link> : name}
        </h3>
        <p className={s.when}>
          {dayTime(order.created_at)}
          {failed ? `. The order failed, so nothing was ${buying ? "bought" : "sold"}.` : null}
        </p>
      </div>
      <dl className={s.sum}>
        <div>
          <dt>Shares</dt>
          <dd>{quantity(order.quantity)}</dd>
        </div>
        <div>
          <dt>Total</dt>
          <dd>{money(order.requested_notional_ccy, data.analytics.account_ccy)}</dd>
        </div>
      </dl>
      <p className={s.why}>
        <Marked>{humanize(order.reasoning)}</Marked>
      </p>
    </article>
  );
}
