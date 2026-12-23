/** Finds the structure in the bot's free-text notes: its conditions, dates, ratios and rulings. */
import { calm, humanize } from "./text.ts";

const upperFirst = (text: string) => text.replace(/^\p{Ll}(?!\p{Lu})/u, (letter) => letter.toUpperCase());

const CONDITION =
  /\b(below|above|under|exceeds?|negative|cuts?|erodes?|commits?|drops?|falls?|compress(es)?|breaks?|accelerates?)\b|>/i;

/** "Invalidate if A, B, or if C." -> ["A", "B", "C"]. A comma only splits when both sides are conditions. */
export function tripwires(rules: string): string[] {
  const sentences = rules.replace(/^(exit\/invalidate|invalidate|exit)\s+if\s+/i, "").split(/;\s+/);
  const conditions = sentences.flatMap((sentence) => {
    const parts: string[] = [];
    for (const piece of sentence.split(/,\s+(?!\d)/)) {
      const last = parts.at(-1);
      if (last !== undefined && !(CONDITION.test(piece) && CONDITION.test(last))) parts[parts.length - 1] = `${last}, ${piece}`;
      else parts.push(piece);
    }
    return parts;
  });
  return conditions.map((part) => upperFirst(humanize(part.replace(/^(or|and)\s+/i, "").replace(/^if\s+/i, "").replace(/\.$/, ""))));
}

/** The share price at which the rules say to get out. `near` rules out figures that are not share prices. */
export function exitPrice(rules: string, near: number): number | null {
  for (const match of rules.matchAll(
    /\b(?:clos\w*|price|shares|stock|trad\w*)\b[^,;$]*?\bbelow\s+(?:[^$,;]{0,12}\()?\$(\d[\d,]*(?:\.\d+)?)(?![\d.]*\s?[BM])/gi,
  )) {
    const price = Number(match[1].replaceAll(",", ""));
    if (price > near * 0.5 && price < near * 1.2) return price;
  }
  return null;
}

export type Vital = { label: string; value: string };

const VITALS: [label: string, ...patterns: RegExp[]][] = [
  ["Forward P/E", /(\d[\d.]*x)\s+(?:forward|fwd)\s+P\/E/i],
  ["EV / EBITDA", /(\d[\d.]*x)\s+EV\/EBITDA/i],
  [
    "Revenue growth",
    /([+\-~]?\d[\d.]*%)\s+(?:YoY\s+|projected\s+)*revenue growth/i,
    /revenue growth\s+(?:is\s+|of\s+|turning negative\s+)?\(?([+-]\d[\d.]*%)/i,
  ],
  ["Operating margin", /(\d[\d.]*%)\s+op(?:erating)?\s+margins?/i],
  ["Free cash flow yield", /(~?\d[\d.]*%)\s+(?:FY\d+\s+|TTM\s+)*FCF yield/i],
  ["Return on equity", /(\d[\d.]*%)\s+ROE\b/],
  ["Dividend yield", /(\d[\d.]*%)\s+dividend yield/i],
];

/** Ratios the bot quotes, in a fixed order. Earlier texts win. */
export function vitals(...texts: string[]): Vital[] {
  return VITALS.flatMap(([label, ...patterns]) => {
    for (const text of texts) {
      for (const pattern of patterns) {
        const value = pattern.exec(text)?.[1];
        if (value) return [{ label, value: value.replace("-", "\u2212") }];
      }
    }
    return [];
  });
}

export type Upcoming = { date: string | null; title: string; detail: string };

/** "Q2 earnings (2027-01-27 after close): cloud growth" -> 27 Jan, "Q2 earnings", "Cloud growth". */
export function upcoming(catalyst: string): Upcoming {
  const date = /\b\d{4}-\d{2}-\d{2}\b/.exec(catalyst)?.[0] ?? null;
  const undated = catalyst
    .replace(/\s*\(\d{4}-\d{2}-\d{2}[^)]*\)/, "")
    .replace(/\s+on\s+\d{4}-\d{2}-\d{2}/, "");
  const [, title, detail] = /^([^:(]+?)\s*(?::\s*|\((?=[^)]*\)$))(.*?)\)?$/.exec(undated) ?? [null, undated, ""];
  // An unbalanced bracket means the split fell inside one.
  const whole = (detail.match(/\(/g)?.length ?? 0) !== (detail.match(/\)/g)?.length ?? 0);
  return whole
    ? { date, title: humanize(undated), detail: "" }
    : { date, title: humanize(title), detail: upperFirst(humanize(detail)) };
}

export type Ruling = { title: string; text: string };

/** The second-opinion agent opens with its decision. Pull that out as the title. */
export function ruling(raw: string): Ruling {
  const [title, rest] = /^APPROVED/i.test(raw)
    ? ["Approved", raw.replace(/^APPROVED\s*/i, "")]
    : /^CAUTION_REDUCE_SIZE/.test(raw)
      ? ["Keep it small", raw.replace(/^CAUTION_REDUCE_SIZE\s*/, "")]
      : /^WATCHING/i.test(raw)
        ? ["Not yet", raw.replace(/^WATCHING(\s+only)?\s*/i, "")]
        : /^(REJECT|PASS)/i.test(raw)
          ? ["Turned down", raw]
          : ["Second opinion", raw];
  const text = rest
    .replace(/^[-\u2013\u2014:]\s*/, "")
    .replace(/^\(([^()]*)\)$/, "$1")
    .replace(/^\(([^()]*)\):\s*/, "$1. ");
  // Brackets are often in ordinary case inside a shouted sentence, so judge them apart.
  const calmed = text.split(/(\([^()]*\))/).map(calm).join("");
  return { title, text: upperFirst(humanize(calmed)) };
}

/** Where a sector note sits from -2 (underweight) to 2 (overweight), or null if it does not say. */
export function lean(note: string): number | null {
  const strength = /\b(strong|max)/i.test(note) ? 2 : 1;
  if (/underweight|avoid all/i.test(note)) return -strength;
  if (/overweight/i.test(note)) return strength;
  return /neutral/i.test(note) ? 0 : null;
}

export type Gauge = { label: string; value: string; note?: string };

const GAUGES: [label: string, pattern: RegExp][] = [
  ["S&P 500 (SPY)", /\bSPY\s+(\$[\d.,]*\d)(?:\s+\(([^)]+)\))?/],
  ["Volatility (VIX)", /\bVIX\s+(\d[\d.]*\d)/],
  ["US 10-year yield", /\b10Y(?:\s+Treasury)?(?:\s+yield)?\s+(\d[\d.]*%)/],
  ["US 3-month yield", /\b3M\s+(\d[\d.]*%)/],
  ["Euro in dollars", /\bEUR\/USD\s+(\d\.\d+)/],
];

export function gauges(view: string): Gauge[] {
  return GAUGES.flatMap(([label, pattern]) => {
    const match = pattern.exec(view);
    return match ? [{ label, value: match[1], note: match[2]?.replace("-", "\u2212") }] : [];
  });
}

export type Step = { text: string; done: boolean };

/** Checklist lines may carry a "[DONE]" or "[TODO]" mark. Without one they follow the whole task. */
export function checklist(lines: string[], finished: boolean): Step[] {
  return lines.map((line) => {
    const [, mark, text] = /^\[(\w+)\]\s*([^]*)$/.exec(line) ?? [null, null, line];
    return { text: upperFirst(text), done: finished || mark?.toUpperCase() === "DONE" };
  });
}
