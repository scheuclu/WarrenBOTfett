import { DAY_MS } from "./chart.ts";

const NEW_YORK = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", timeZoneName: "longOffset" });

/** Where a moment falls in its UTC day, from 0 to 1. */
export const partOfDay = (iso: string) => (Date.parse(iso) % DAY_MS) / DAY_MS;

/** Regular New York trading hours as parts of a UTC day. Null at weekends; holidays are not known here. */
export function tradingHours(date: string): [open: number, close: number] | null {
  const noon = new Date(`${date}T12:00:00Z`);
  if (noon.getUTCDay() % 6 === 0) return null;
  const zone = NEW_YORK.formatToParts(noon).find((part) => part.type === "timeZoneName")?.value ?? "";
  const behind = Number(/-(\d+)/.exec(zone)?.[1] ?? 5);
  return [(9.5 + behind) / 24, (16 + behind) / 24];
}
