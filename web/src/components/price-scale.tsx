import { upside } from "@/lib/bot";
import { money } from "@/lib/format";
import type { Thesis } from "@/lib/schema";
import s from "./price-scale.module.css";

/** One line of prices: what the bot would pay, what it thinks is fair, and where the stock is if it owns it. */
export function PriceScale({ thesis, now }: { thesis: Thesis; now?: number }) {
  const entry = thesis.entry_price_target;
  const fair = thesis.fair_value_estimate;
  const room = upside(thesis);
  if (!entry || !fair || room === null) return null;

  const low = Math.min(entry, fair, now ?? entry);
  const high = Math.max(entry, fair, now ?? entry);
  const pad = (high - low) * 0.12 || high * 0.05;
  const at = (price: number) => ((price - low + pad) / (high - low + 2 * pad)) * 100;
  const price = (value: number) => money(value, thesis.currency);

  return (
    <div className={s.scale}>
      <div className={s.track}>
        <span className={s.room} style={{ left: `${at(Math.min(entry, fair))}%`, right: `${100 - at(Math.max(entry, fair))}%` }} />
        {now === undefined ? null : (
          <span className={s.now} data-edge={at(now) < 15 ? "start" : at(now) > 85 ? "end" : undefined} style={{ left: `${at(now)}%` }}>
            <span>Now {price(now)}</span>
          </span>
        )}
      </div>
      <dl>
        <div style={{ left: `${at(entry)}%` }}>
          <dt>Worth buying at</dt>
          <dd>{price(entry)}</dd>
        </div>
        <div className={s.end} style={{ right: `${100 - at(fair)}%` }}>
          <dt>Fair value</dt>
          <dd>
            {price(fair)} <span className="quiet">{room >= 0 ? `${Math.round(room)}% higher` : `${Math.round(-room)}% lower`}</span>
          </dd>
        </div>
      </dl>
    </div>
  );
}
