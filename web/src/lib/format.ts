const LOCALE = "en-GB";
const MINUS = "\u2212";

export function money(value: number, currency: string, digits = 2): string {
  return new Intl.NumberFormat(LOCALE, {
    style: "currency",
    currency,
    currencyDisplay: "narrowSymbol",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
    .format(value)
    .replace("-", MINUS);
}

export function signedMoney(value: number, currency: string): string {
  return `${sign(value, 2)}${money(Math.abs(value), currency)}`;
}

/** `+1.20%`, `−0.05%`, and a bare `0.00%` when it rounds to nothing. */
export function signedPct(value: number, digits = 2): string {
  return `${sign(value, digits)}${Math.abs(value).toFixed(digits)}%`;
}

export function pct(value: number, digits = 1): string {
  return `${value.toFixed(digits)}%`;
}

function sign(value: number, digits: number): string {
  if (Number(Math.abs(value).toFixed(digits)) === 0) return "";
  return value > 0 ? "+" : MINUS;
}

export function quantity(value: number): string {
  return new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 3 }).format(value);
}

export function compact(value: number): string {
  return new Intl.NumberFormat(LOCALE, { notation: "compact", maximumFractionDigits: 1 })
    .format(value)
    .replace("K", "k");
}

function dateFormat(options: Intl.DateTimeFormatOptions) {
  return new Intl.DateTimeFormat(LOCALE, { timeZone: "UTC", ...options });
}

const DAY = dateFormat({ day: "numeric", month: "short", year: "numeric" });
const DAY_SHORT = dateFormat({ day: "numeric", month: "short" });
const MONTH = dateFormat({ month: "short" });
const MONTH_LONG = dateFormat({ month: "long" });
const WEEKDAY = dateFormat({ weekday: "long" });
const TIME = dateFormat({ hour: "2-digit", minute: "2-digit" });

export const day = (iso: string) => DAY.format(new Date(iso));
export const dayShort = (iso: string) => DAY_SHORT.format(new Date(iso));
export const monthOf = (iso: string) => MONTH.format(new Date(iso));
export const monthLong = (iso: string) => MONTH_LONG.format(new Date(iso));
export const weekday = (iso: string) => WEEKDAY.format(new Date(iso));
export const dayNumber = (iso: string) => new Date(iso).getUTCDate();
export const month = (at: number) => MONTH.format(new Date(at));
export const time = (iso: string) => TIME.format(new Date(iso));
export const dayTime = (iso: string) => `${dayShort(iso)}, ${time(iso)} UTC`;

export function duration(from: string, to: string | null): string | null {
  if (!to) return null;
  const seconds = Math.round((Date.parse(to) - Date.parse(from)) / 1000);
  if (!Number.isFinite(seconds) || seconds < 0) return null;
  if (seconds < 60) return `${seconds} seconds`;
  const minutes = Math.round(seconds / 60);
  return minutes === 1 ? "1 minute" : `${minutes} minutes`;
}

const WORDS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve"];

/** "Nine companies", "14 companies". For starting a sentence. */
export function countOf(count: number, one: string, many = `${one}s`): string {
  return `${WORDS[count] ?? count} ${count === 1 ? one : many}`;
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`;
}
