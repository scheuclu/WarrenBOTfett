/** The prices that matter to the bot for one company, and how far away they are. */
import { type CompanyFile, isOut, isOwned } from "./bot.ts";
import { exitPrice } from "./notes.ts";
import type { Dashboard, Thesis } from "./schema.ts";

export type Quote = { price: number; date: string };

/** The broker's price if the bot owns it, otherwise the last close. */
export function quoteOf(thesis: Thesis, data: Dashboard): Quote | null {
  const position = data.latest_positions.find((candidate) => candidate.ticker === thesis.t212_ticker);
  if (position) return { price: position.currentPrice, date: data.analytics.latest_date };
  const history = data.price_history[thesis.yf_symbol];
  const price = history?.closes.at(-1);
  return price === undefined ? null : { price, date: history.dates[history.dates.length - 1] };
}

export type Level = {
  kind: "fair" | "buy" | "paid" | "exit" | "alarm";
  name: string;
  price: number;
  /** The bot will be woken when the price gets here. */
  alarm: boolean;
};

export function levelsOf(thesis: Thesis, file: Pick<CompanyFile, "position" | "alerts">, now: number): Level[] {
  const levels: Level[] = [];
  const add = (kind: Level["kind"], name: string, price: number | null | undefined) => {
    if (price) levels.push({ kind, name, price, alarm: false });
  };
  add("fair", "Fair value", thesis.fair_value_estimate);
  if (file.position && isOwned(thesis)) add("paid", "Paid", file.position.averagePrice);
  else if (!isOut(thesis)) add("buy", "Would pay", thesis.entry_price_target);
  if (!isOut(thesis)) add("exit", "Gives up below", exitPrice(thesis.invalidation_rules, now));

  for (const alert of file.alerts) {
    if (alert.metric !== "PRICE") continue;
    const same = levels.find((level) => Math.abs(level.price / alert.threshold - 1) < 0.0025);
    if (same) same.alarm = true;
    else levels.push({ kind: "alarm", name: "Alarm", price: alert.threshold, alarm: true });
  }
  return levels.toSorted((a, b) => b.price - a.price);
}

/** How far `price` is from `level`, in % of the level. */
export const gapTo = (price: number, level: number) => (price / level - 1) * 100;

const PHRASES: Partial<Record<Level["kind"], string>> = {
  buy: "what it would pay",
  paid: "what it paid",
  fair: "fair value",
};

/** The part of `whereItStands` that matters most: its own price if there is one, else fair value. */
export const firstStanding = (price: number, levels: Level[]) => whereItStands(price, levels).split(", ")[0];

/** "7% above what it would pay, 16% below fair value" */
export function whereItStands(price: number, levels: Level[]): string {
  return (["buy", "paid", "fair"] as const)
    .flatMap((kind) => {
      const level = levels.find((candidate) => candidate.kind === kind);
      if (!level) return [];
      const gap = Math.round(gapTo(price, level.price));
      return gap === 0 ? [`level with ${PHRASES[kind]}`] : [`${Math.abs(gap)}% ${gap > 0 ? "above" : "below"} ${PHRASES[kind]}`];
    })
    .join(", ")
    .replace(/^\p{L}/u, (letter) => letter.toUpperCase());
}
