import { notFound } from "next/navigation";
import { findSession, modeLabel, runTitle } from "@/lib/bot";
import { card, cardSize, lines } from "@/lib/card";
import { getDashboardWith } from "@/lib/data";
import { day, money } from "@/lib/format";

export const alt = "What WarrenBOTfett decided in this session";
export const size = cardSize;
export const contentType = "image/png";

export default async function Image({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const data = await getDashboardWith(({ recent_runs }) => findSession(recent_runs, id) !== undefined);
  const run = findSession(data.recent_runs, id);
  if (!run) notFound();
  return card({
    title: lines(runTitle(run, data.recent_orders, data)),
    note: `${modeLabel(run.run_mode)} on ${day(run.started_at)}. It cost ${money(run.cost_usd, "USD")}.`,
    picture: { kind: "portrait" },
  });
}
