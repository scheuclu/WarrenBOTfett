import { notFound } from "next/navigation";
import { findThesis, isOwned, statusLabel } from "@/lib/bot";
import { card, cardSize, lines } from "@/lib/card";
import { getDashboardWith } from "@/lib/data";
import { money } from "@/lib/format";

export const alt = "The company's seal and where WarrenBOTfett stands on it";
export const size = cardSize;
export const contentType = "image/png";

export default async function Image({ params }: { params: Promise<{ symbol: string }> }) {
  const { symbol } = await params;
  const data = await getDashboardWith(({ theses }) => findThesis(theses, symbol) !== undefined);
  const thesis = findThesis(data.theses, symbol);
  if (!thesis) notFound();

  const price = (value: number | null) => (value ? money(value, thesis.currency, 0) : null);
  const [entry, fair] = [price(thesis.entry_price_target), price(thesis.fair_value_estimate)];
  return card({
    title: lines(thesis.company_name.replace(/\s*\(.*\)$/, "")),
    note: `${statusLabel(thesis.status)}.${entry && fair ? ` Buy at ${entry}, fair value ${fair}.` : ""}`,
    picture: { kind: "seal", symbol: thesis.yf_symbol, conviction: thesis.conviction, owned: isOwned(thesis) },
  });
}
