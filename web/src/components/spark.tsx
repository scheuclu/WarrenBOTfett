import { useId } from "react";
import { pathOf, toPoints, viewOf, yOf } from "@/lib/chart";
import type { PriceSeries } from "@/lib/schema";
import s from "./spark.module.css";

type Props = { history: PriceSeries; months?: number; /** The price the bot is waiting for. */ target?: number | null };

/** The last months of a share price, with everything cheap enough for the bot in teal. */
export function Spark({ history, months = 6, target }: Props) {
  const clip = useId();
  const points = toPoints(history);
  const view = { ...viewOf(points, months, target ? [target] : [], 0), to: points[points.length - 1].t };
  const path = pathOf(view, points);
  const reach = target ? yOf(view, target) : 100;
  return (
    <span className={s.spark} aria-hidden="true">
      <svg viewBox="0 0 100 100" preserveAspectRatio="none">
        <path d={path} className={s.line} />
        {target ? (
          <>
            <clipPath id={clip}>
              <rect x="0" y={reach} width="100" height="100" />
            </clipPath>
            <rect x="0" y={reach} width="100" height={100 - reach} className={s.zone} />
            <path d={`M0 ${reach}H100`} className={s.target} />
            <path d={path} className={s.reach} clipPath={`url(#${clip})`} />
          </>
        ) : null}
      </svg>
    </span>
  );
}
