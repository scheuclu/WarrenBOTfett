import { card, cardSize } from "@/lib/card";
import { getDashboard } from "@/lib/data";
import { day, signedPct } from "@/lib/format";
import { toRace } from "@/lib/race";
import { standing } from "@/lib/standing";

export const alt = "WarrenBOTfett's return compared with the S&P 500";
export const size = cardSize;
export const contentType = "image/png";

export default async function Image() {
  const { analytics, equity_curve } = await getDashboard();
  // Same series as the page: the summary figures are rounded twice and can differ in the last digit.
  const latest = toRace(equity_curve).at(-1);
  const now = standing(latest?.gap ?? 0);
  return card({
    title:
      now.kind === "level"
        ? ["Level", "with the", "S&P 500"]
        : [`${now.points} points`, now.kind === "ahead" ? "ahead of the" : "behind the", "S&P 500"],
    note: `An AI picking stocks on its own since ${day(analytics.inception_date)}.`,
    picture: {
      kind: "portrait",
      scores: latest && { index: signedPct(latest.index), bot: signedPct(latest.bot) },
    },
  });
}
