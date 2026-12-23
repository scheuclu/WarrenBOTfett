import { day, dayTime } from "./format.ts";

/** Turn the bot's internal tokens into words, leaving its reasoning untouched. */
export function humanize(text: string): string {
  return text
    .replace(/\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?Z/g, (iso) => dayTime(iso))
    .replace(/\b\d{4}-\d{2}-\d{2}\b/g, (iso) => day(iso))
    .replace(/<= ?/g, "\u2264")
    .replace(/>= ?/g, "\u2265")
    .replace(/(^|[\s(])-(?=\$?\d)/g, "$1\u2212")
    .replace(/\b([A-Z0-9]+)[a-z]?(?:_[A-Z]{2})?_EQ\b/g, "$1")
    .replace(/\b[A-Z0-9]+(?:_[A-Z0-9]+)+\b/g, (token) =>
      token.toLowerCase().replaceAll("_", " ").replace("200dma", "200-day average"),
    )
    .replace(/^\p{Ll}(?!\p{Lu})/u, (letter) => letter.toUpperCase());
}

/** Inline code in the bot's notes is just numbers and tickers; an empty-list literal is noise. */
export function tidyMarkdown(markdown: string): string {
  return humanize(markdown.replace(/ ?\(`\w+ = \[\]`\)/g, ""));
}

export function plainText(markdown: string): string {
  return tidyMarkdown(markdown)
    .replace(/[*`]+/g, "")
    .replace(/^#+\s*/gm, "")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/\s+/g, " ")
    .trim();
}

export function firstSentences(markdown: string, count: number): string {
  const segmenter = new Intl.Segmenter("en", { granularity: "sentence" });
  const sentences: string[] = [];
  for (const { segment } of segmenter.segment(plainText(markdown))) {
    const previous = sentences.at(-1);
    // The segmenter treats the dots in "vs." and "SXR8.DE" as full stops.
    if (previous && /\b(vs|approx|est|incl)\.\s*$|\S$/.test(previous)) sentences[sentences.length - 1] += segment;
    else sentences.push(segment);
  }
  return sentences.slice(0, count).join("").trim();
}

/** Whole sentences until there is enough to be worth reading. */
export function opening(markdown: string, enough = 110): string {
  const text = plainText(markdown);
  for (let count = 1; ; count++) {
    const start = firstSentences(markdown, count);
    if (start.length >= enough || start.length >= text.length) return start;
  }
}

/** A single unbroken block of text, cut between sentences into paragraphs of a readable size. */
export function paragraphs(markdown: string, enough = 260): string[] {
  const text = plainText(markdown);
  const result: string[] = [];
  for (let rest = text; rest; rest = rest.slice(result[result.length - 1].length).trim()) result.push(opening(rest, enough));
  const last = result.at(-1);
  // A stray last sentence belongs with what came before it.
  if (result.length > 1 && last && last.length < enough / 2) result.splice(-2, 2, `${result[result.length - 2]} ${last}`);
  return result;
}

/** "1) Buy low; 2) Sell high." becomes two items. */
export function numberedItems(text: string): string[] {
  const items = text
    .split(/(?:^|[;.]\s+)\d+\)\s+/)
    .map((item) => item.trim().replace(/;$/, ""))
    .filter(Boolean);
  return items.length > 1 ? items : [text];
}

const KEEP_UPPER = new Set([
  "NAV", "FCF", "SBC", "AI", "US", "EU", "EPS", "ETF", "CAPEX", "EBITDA", "GPU", "ASIC", "ASICS", "MLR", "YOY",
]);

/** The second-opinion agent sometimes shouts. Lower the volume, keep the words. */
export function calm(text: string): string {
  const words = text.match(/\p{L}{2,}/gu) ?? [];
  const shouted = words.filter((word) => word === word.toUpperCase()).length;
  if (words.length === 0 || shouted / words.length < 0.6) return text;
  const lowered = text.replace(/\p{L}{2,}/gu, (word) =>
    KEEP_UPPER.has(word) || word !== word.toUpperCase() ? word : word.toLowerCase(),
  );
  return lowered.replace(/\p{L}/u, (letter) => letter.toUpperCase());
}
