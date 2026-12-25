export type Standing =
  | { kind: "level" }
  | { kind: "ahead" | "behind"; points: string };

/** Under a twentieth of a point is noise, not a lead. */
const LEVEL_WITHIN = 0.05;

export function standing(gapPct: number): Standing {
  if (Math.abs(gapPct) < LEVEL_WITHIN) return { kind: "level" };
  return { kind: gapPct > 0 ? "ahead" : "behind", points: Math.abs(gapPct).toFixed(2) };
}

export function standingText(gapPct: number): string {
  const result = standing(gapPct);
  if (result.kind === "level") return "Level with the S&P 500";
  const relation = result.kind === "ahead" ? "ahead of" : "behind";
  return `${result.points} points ${relation} the S&P 500`;
}

/** `waitingPct` is the share in cash and in a fund that behaves like cash. */
export function investedSentence(waitingPct: number): string {
  if (waitingPct >= 90) return "Almost all of it is waiting to be invested";
  if (waitingPct >= 60) return "Most of it is waiting to be invested";
  if (waitingPct >= 15) return `${Math.round(waitingPct)}% of it is waiting to be invested`;
  return "Nearly all of it is invested";
}
