import Link from "next/link";
import { companyName, slug, wasPlaced } from "@/lib/bot";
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
  const verb = wasPlaced(order) ? (buying ? "Bought" : "Sold") : buying ? "Tried to buy" : "Tried to sell";
  return (
    <article className={`panel ${s.slip}`}>
      <Glyph kind={buying ? "buy" : "sell"} />
      <div>
        <h3>
          {verb} {thesis ? <Link href={`/theses/${slug(thesis.yf_symbol)}`}>{name}</Link> : name}
        </h3>
        <p className={s.when}>{dayTime(order.created_at)}</p>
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
