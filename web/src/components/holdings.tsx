import Link from "next/link";
import { shortName, slug } from "@/lib/bot";
import { money, pct, quantity, signedMoney, signedPct } from "@/lib/format";
import type { Dashboard } from "@/lib/schema";
import s from "./holdings.module.css";
import { Seal } from "./seal";
import { Spark } from "./spark";

export function Holdings({ data }: { data: Dashboard }) {
  const { latest_positions: positions, theses, price_history } = data;
  const { free_cash: cash, total_nav: total, account_ccy: currency } = data.analytics;
  const charted = positions.some((position) => price_history[position.yf_symbol]);
  const invested = total - cash;
  const share = (value: number) => (total > 0 ? (value / total) * 100 : 0);
  return (
    <div className={`panel ${s.board}`}>
      <p className={`quiet ${s.total}`}>
        {money(total, currency)} in the account, {money(cash, currency)} of it in cash.
      </p>
      <div
        className={s.bar}
        role="img"
        aria-label={`${pct(share(invested))} invested, ${pct(share(cash))} cash`}
      >
        {positions.map((position) => (
          <span key={position.ticker} className={s.held} style={{ flexGrow: position.market_value_ccy }} />
        ))}
        <span className={s.cash} style={{ flexGrow: Math.max(cash, 0) }} />
      </div>

      <table className={s.table}>
        <thead>
          <tr>
            <th scope="col">Company</th>
            {charted ? (
              <th scope="col" className={s.spark}>
                Last 6 months
              </th>
            ) : null}
            <th scope="col">Paid</th>
            <th scope="col">Now</th>
            <th scope="col">Gain</th>
            <th scope="col">Value</th>
            <th scope="col">Share</th>
          </tr>
        </thead>
        <tbody>
          {positions.map((position) => {
            const thesis = theses.find((candidate) => candidate.t212_ticker === position.ticker);
            const name = (
              <>
                <span className={s.seal}>
                  <Seal symbol={position.yf_symbol} conviction={thesis?.conviction ?? 5} tone="bot" />
                </span>
                <span>
                  <span className={s.name}>{shortName(position.name)}</span>
                  <span className={`quiet ${s.shares}`}>{quantity(position.quantity)} shares</span>
                </span>
              </>
            );
            return (
              <tr key={position.ticker} data-seal-host>
                <th scope="row">
                  {thesis ? (
                    <Link href={`/theses/${slug(thesis.yf_symbol)}`} prefetch className={s.company}>
                      {name}
                    </Link>
                  ) : (
                    <span className={s.company}>{name}</span>
                  )}
                </th>
                {charted ? (
                  <td className={s.spark}>
                    {price_history[position.yf_symbol] ? <Spark history={price_history[position.yf_symbol]} /> : null}
                  </td>
                ) : null}
                <td data-label="Paid">{money(position.averagePrice, position.currency)}</td>
                <td data-label="Now">{money(position.currentPrice, position.currency)}</td>
                <td data-label="Gain">
                  <span>
                    {signedMoney(position.ppl, currency)} <span className="quiet">{signedPct(position.pnl_pct)}</span>
                  </span>
                </td>
                <td data-label="Value">{money(position.market_value_ccy, currency)}</td>
                <td data-label="Share">{pct(position.weight_pct)}</td>
              </tr>
            );
          })}
          <tr>
            <th scope="row">
              <span className={s.company}>
                <span className={s.coin} aria-hidden="true">
                  {money(0, currency, 0).replace(/[\d\s]/g, "")}
                </span>
                <span className={s.name}>Cash</span>
              </span>
            </th>
            <td className={s.none} colSpan={charted ? 4 : 3} />
            <td data-label="Value">{money(cash, currency)}</td>
            <td data-label="Share">{pct(share(cash))}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
