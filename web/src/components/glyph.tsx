import { hasFailed, ordersInRun, wasPlaced } from "@/lib/bot";
import type { Order, Run } from "@/lib/schema";
import s from "./glyph.module.css";

const SHAPES = {
  buy: "M12 6.5v11M6.5 12h11",
  sell: "M6.5 12h11",
  failed: "M8 8l8 8M16 8l-8 8",
  hold: "M9.25 7.5v9M14.75 7.5v9",
  research: "M10.75 15.5a4.75 4.75 0 1 0 0-9.5 4.75 4.75 0 0 0 0 9.5ZM14.25 14.25 18 18",
  check: "M7 12.4l3.4 3.4L17 9",
  wake: "M12 7.25V12l3.25 2",
  alarm: "M7.5 15.5h9l-1.25-1.9V11a3.25 3.25 0 0 0-6.5 0v2.6L7.5 15.5ZM11 18h2M12 7.75V6.5",
  lesson: "M8 6.5h8v11l-4-3-4 3v-11Z",
};
type Kind = keyof typeof SHAPES;

export function kindOf(run: Run, orders: Order[]): Kind {
  const own = ordersInRun(run, orders);
  const placed = own.filter(wasPlaced);
  if (placed.length > 0) return placed.some((order) => order.side === "BUY") ? "buy" : "sell";
  if (own.some(hasFailed)) return "failed";
  if (run.run_mode === "DEEP_RESEARCH") return "research";
  return run.run_mode === "TACTICAL_CHECK" ? "check" : "hold";
}

/** What something came down to, as a stamp. Filled teal means money moved. */
export function Glyph({ kind, small = false }: { kind: Kind; small?: boolean }) {
  return (
    <span className={s.glyph} data-kind={kind} data-small={small} aria-hidden="true">
      <svg viewBox="0 0 24 24">
        <path d={SHAPES[kind]} />
      </svg>
    </span>
  );
}
