import type { EquityPoint } from "./schema";

export type RacePoint = { date: string; bot: number; index: number; gap: number };

export const VIEW = { width: 1000, height: 400 } as const;

/** Both series as % return since the first day, on one axis. */
export function toRace(curve: EquityPoint[]): RacePoint[] {
  return curve.map((point) => ({
    date: point.date,
    bot: point.bot_unit_nav - 100,
    index: point.sp500_unit_nav - 100,
    gap: point.alpha_pct,
  }));
}

export function niceTicks(min: number, max: number, target = 4): number[] {
  const rough = (max - min) / target;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((m) => m * power).find((candidate) => candidate >= rough) ?? 10 * power;
  const ticks: number[] = [];
  for (let n = Math.ceil(min / step); n * step <= max; n++) ticks.push(Number((n * step).toFixed(6)));
  return ticks;
}

const round = (value: number) => Math.round(value * 10) / 10;

export type RaceGeometry = {
  x: number[];
  botY: number[];
  indexY: number[];
  botPath: string;
  indexPath: string;
  aheadPath: string;
  behindPath: string;
  ticks: { value: number; y: number }[];
};

export function raceGeometry(points: RacePoint[]): RaceGeometry {
  const values = points.flatMap((point) => [point.bot, point.index, 0]);
  const low = Math.min(...values);
  const high = Math.max(...values);
  const pad = Math.max((high - low) * 0.14, 0.05);
  const [min, max] = [low - pad, high + pad];

  const times = points.map((point) => Date.parse(point.date));
  const span = times[times.length - 1] - times[0];
  const x = times.map((t) => (span === 0 ? VIEW.width : ((t - times[0]) / span) * VIEW.width));
  const y = (value: number) => ((max - value) / (max - min)) * VIEW.height;
  const botY = points.map((point) => y(point.bot));
  const indexY = points.map((point) => y(point.index));

  const line = (ys: number[]) => `M${ys.map((yy, i) => `${round(x[i])} ${round(yy)}`).join("L")}`;

  let aheadPath = "";
  let behindPath = "";
  const fill = (corners: [number, number][], ahead: boolean) => {
    const d = `M${corners.map(([cx, cy]) => `${round(cx)} ${round(cy)}`).join("L")}Z`;
    if (ahead) aheadPath += d;
    else behindPath += d;
  };
  for (let i = 1; i < points.length; i++) {
    const a = i - 1;
    const before = points[a].bot - points[a].index;
    const after = points[i].bot - points[i].index;
    if (before * after < 0) {
      const t = before / (before - after);
      const cross: [number, number] = [x[a] + (x[i] - x[a]) * t, botY[a] + (botY[i] - botY[a]) * t];
      fill([[x[a], botY[a]], cross, [x[a], indexY[a]]], before > 0);
      fill([cross, [x[i], botY[i]], [x[i], indexY[i]]], after > 0);
    } else if (before !== 0 || after !== 0) {
      fill([[x[a], botY[a]], [x[i], botY[i]], [x[i], indexY[i]], [x[a], indexY[a]]], before + after > 0);
    }
  }

  return {
    x,
    botY,
    indexY,
    botPath: line(botY),
    indexPath: line(indexY),
    aheadPath,
    behindPath,
    ticks: niceTicks(min, max).map((value) => ({ value, y: y(value) })),
  };
}

export function nearest(xs: number[], target: number): number {
  let best = 0;
  for (let i = 1; i < xs.length; i++) {
    if (Math.abs(xs[i] - target) < Math.abs(xs[best] - target)) best = i;
  }
  return best;
}
