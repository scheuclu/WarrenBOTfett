/** Geometry of the share price chart. Everything is in percent of the plot, so it renders on the server. */
export type PricePoint = { date: string; t: number; close: number };
export type View = { from: number; to: number; low: number; high: number };

export const DAY_MS = 86_400_000;

export function toPoints(history: { dates: string[]; closes: number[] } | undefined, latest?: { date: string; close: number }): PricePoint[] {
  const points = (history?.dates ?? []).map((date, i) => ({ date, t: Date.parse(date), close: history?.closes[i] ?? 0 }));
  const last = points.at(-1);
  if (last && latest && latest.date > last.date) points.push({ ...latest, t: Date.parse(latest.date) });
  return points;
}

/** The last `months` months, plus room on the right for what is still to come. */
export function viewOf(points: PricePoint[], months: number, levels: number[], ahead: number): View {
  const last = points[points.length - 1].t;
  const start = new Date(last);
  start.setUTCMonth(start.getUTCMonth() - months);
  const from = Math.max(start.getTime(), points[0].t);
  const values = [...points.filter((point) => point.t >= from).map((point) => point.close), ...levels];
  const low = Math.min(...values);
  const high = Math.max(...values);
  const pad = (high - low || high * 0.1) * 0.09;
  return { from, to: last + Math.max((last - from) * 0.16, ahead), low: low - pad, high: high + pad };
}

export const xOf = (view: View, t: number) => ((t - view.from) / (view.to - view.from)) * 100;
export const yOf = (view: View, price: number) => ((view.high - price) / (view.high - view.low)) * 100;

export function pathOf(view: View, points: PricePoint[]): string {
  // One point before the edge, so the line enters from outside the frame.
  const first = Math.max(0, points.findIndex((point) => point.t >= view.from) - 1);
  return `M${points
    .slice(first)
    .map((point) => `${xOf(view, point.t).toFixed(2)} ${yOf(view, point.close).toFixed(2)}`)
    .join("L")}`;
}

/** What moves a drawing made for one view into another, so the line is drawn once and then zoomed. */
export function zoom(drawn: View, shown: View) {
  const width = shown.to - shown.from;
  const height = shown.high - shown.low;
  return {
    scaleX: (drawn.to - drawn.from) / width,
    scaleY: (drawn.high - drawn.low) / height,
    x: ((drawn.from - shown.from) / width) * 100,
    y: ((shown.high - drawn.high) / height) * 100,
  };
}

/** Moves labels apart until none are closer than `gap`, disturbing them as little as it can. */
export function spread(positions: number[], gap: number, max = 100): number[] {
  const order = positions.map((y, i) => ({ y, i })).toSorted((a, b) => a.y - b.y);
  for (let k = 1; k < order.length; k++) order[k].y = Math.max(order[k].y, order[k - 1].y + gap);
  let limit = max;
  for (let k = order.length - 1; k >= 0; k--) {
    order[k].y = Math.min(order[k].y, limit);
    limit = order[k].y - gap;
  }
  const result: number[] = [];
  for (const { y, i } of order) result[i] = y;
  return result;
}

/** First days of months inside the view, thinned to at most `most`. */
export function monthTicks(view: View, most = 7): number[] {
  const ticks: number[] = [];
  const cursor = new Date(view.from);
  cursor.setUTCDate(1);
  cursor.setUTCHours(0, 0, 0, 0);
  for (cursor.setUTCMonth(cursor.getUTCMonth() + 1); cursor.getTime() < view.to; cursor.setUTCMonth(cursor.getUTCMonth() + 1)) {
    ticks.push(cursor.getTime());
  }
  const every = Math.ceil(ticks.length / most);
  return ticks.filter((_, i) => i % every === 0);
}
