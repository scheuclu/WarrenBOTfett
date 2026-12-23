"use client";

import { useId, useMemo, useRef, useState } from "react";
import { DAY_MS, monthTicks, pathOf, type PricePoint, spread, toPoints, viewOf, xOf, yOf, zoom } from "@/lib/chart";
import { day, dayShort, money, month } from "@/lib/format";
import { type Level, whereItStands } from "@/lib/levels";
import { nearest, niceTicks } from "@/lib/race";
import type { PriceSeries } from "@/lib/schema";
import { Digits } from "./digits";
import s from "./price-chart.module.css";

const RANGES = [
  { months: 3, label: "3 months" },
  { months: 6, label: "6 months" },
  { months: 12, label: "1 year" },
];

type Props = {
  history: PriceSeries;
  latest: { date: string; close: number };
  currency: string;
  levels: Level[];
  trades: { date: string; label: string }[];
  events: { date: string; label: string }[];
};

const percent = (value: number) => `${value.toFixed(3)}%`;

/** A company's share price in ink, with the bot's own view of it laid over the top in teal. */
export function PriceChart({ history, latest, currency, levels, trades, events }: Props) {
  const [range, setRange] = useState(2);
  const [picked, setPicked] = useState<number | null>(null);
  const clip = useId();
  const plot = useRef<HTMLDivElement>(null);

  const points = useMemo(() => toPoints(history, latest), [history, latest]);
  const views = useMemo(() => {
    const last = points[points.length - 1].t;
    const waits = events.map((event) => Date.parse(event.date) - last + 6 * DAY_MS);
    return RANGES.map(({ months }) => {
      // Room for what is coming, unless it is so far off that it would squeeze the past.
      const ahead = Math.max(0, ...waits.filter((wait) => wait <= months * 15 * DAY_MS));
      return viewOf(
        points,
        months,
        levels.map((level) => level.price),
        ahead,
      );
    });
  }, [points, levels, events]);
  const drawn = views[views.length - 1];
  const path = useMemo(() => pathOf(drawn, points), [drawn, points]);

  const view = views[range];
  const by = zoom(drawn, view);
  const last = points.length - 1;
  const first = points.findIndex((point) => point.t >= view.from);
  const active = points[picked ?? last];
  const x = (t: number) => xOf(view, t);
  const y = (price: number) => yOf(view, price);

  const pick = (clientX: number) => {
    const box = plot.current?.getBoundingClientRect();
    if (!box) return;
    const t = view.from + ((clientX - box.left) / box.width) * (view.to - view.from);
    const index = first + nearest(points.slice(first).map((point) => point.t), t);
    setPicked(index === last ? null : index);
  };

  const buy = levels.find((level) => level.kind === "buy");
  const labels = spread(levels.map((level) => y(level.price)), 8, 98);
  const today = x(points[last].t);

  return (
    <div className={s.chart} data-scrubbing={picked !== null}>
      <div className={s.head}>
        <div>
          <p className={s.price}>
            <Digits value={money(active.close, currency)} />
            <span className="quiet">on {day(active.date)}</span>
          </p>
          <p className={s.relation}>{whereItStands(active.close, levels)}</p>
        </div>
        <div className={s.ranges} role="group" aria-label="Time range" style={{ "--i": range } as React.CSSProperties}>
          {RANGES.map(({ label }, i) => (
            <button
              key={label}
              type="button"
              aria-pressed={i === range}
              onClick={() => {
                setRange(i);
                setPicked(null);
              }}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className={s.frame}>
        <div
          ref={plot}
          className={s.plot}
          onPointerMove={(event) => pick(event.clientX)}
          onPointerDown={(event) => pick(event.clientX)}
          onPointerLeave={() => setPicked(null)}
        >
          {niceTicks(view.low, view.high, 4).map((tick) => (
            <i key={tick} className={s.rule} style={{ top: percent(y(tick)) }} />
          ))}
          <div className={s.ahead} style={{ left: percent(today) }} />
          {buy ? <div className={s.zone} style={{ top: percent(y(buy.price)) }} /> : null}
          {levels.map((level) => (
            <i key={level.name + level.price} className={s.level} data-kind={level.kind} style={{ top: percent(y(level.price)) }} />
          ))}

          <div className={s.lines}>
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              {buy ? (
                <clipPath id={clip}>
                  <rect x="-10" y={yOf(drawn, buy.price)} width="120" height="400" />
                </clipPath>
              ) : null}
              <g style={{ transform: `matrix(${by.scaleX}, 0, 0, ${by.scaleY}, ${by.x}, ${by.y})` }}>
                <path d={path} className={s.line} />
                {buy ? <path d={path} className={s.reach} clipPath={`url(#${clip})`} /> : null}
              </g>
            </svg>
          </div>
          {niceTicks(view.low, view.high, 4).map((tick) => (
            <span key={tick} className={s.tick} style={{ top: percent(y(tick)) }}>
              {money(tick, currency, tick % 1 === 0 ? 0 : 2)}
            </span>
          ))}

          {events
            .map((event) => ({ ...event, x: x(Date.parse(event.date)) }))
            .filter((event) => event.x > today && event.x < 99)
            .map((event) => (
              <div
                key={event.date + event.label}
                className={s.event}
                data-side={event.x - today > 100 - event.x ? "left" : "right"}
                style={{ left: percent(event.x) }}
              >
                <span>
                  <b>{dayShort(event.date)}</b> {event.label}
                </span>
              </div>
            ))}

          {trades.map((trade) => {
            const at = closeOn(points, trade.date);
            return at && x(at.t) >= 0 ? (
              <div
                key={trade.date}
                className={s.trade}
                data-side={x(at.t) > 50 ? "left" : "right"}
                style={{ left: percent(x(at.t)), top: percent(y(at.close)) }}
              >
                <span>{trade.label}</span>
              </div>
            ) : null;
          })}

          <div className={s.cursor} style={{ left: percent(x(active.t)) }} />
          <i className={s.dot} style={{ left: percent(x(active.t)), top: percent(y(active.close)) }} />

          <input
            type="range"
            className={s.scrubber}
            min={first}
            max={last}
            value={picked ?? last}
            onChange={(event) => {
              const index = Number(event.target.value);
              setPicked(index === last ? null : index);
            }}
            onBlur={() => setPicked(null)}
            aria-label="Day"
            aria-valuetext={`${day(active.date)}: ${money(active.close, currency)}. ${whereItStands(active.close, levels)}`}
          />
        </div>

        <div className={s.gutter}>
          <svg viewBox="0 0 10 100" preserveAspectRatio="none" aria-hidden="true">
            {levels.map((level, i) => (
              <path key={level.name + level.price} d={`M0 ${y(level.price)}L10 ${labels[i]}`} />
            ))}
          </svg>
          <dl>
            {levels.map((level, i) => (
              <div key={level.name + level.price} data-kind={level.kind} style={{ top: percent(labels[i]) }}>
                <dt>{level.name}</dt>
                <dd>{money(level.price, currency)}</dd>
              </div>
            ))}
          </dl>
        </div>

        <div className={s.months} aria-hidden="true">
          {monthTicks(view).map((t) => (
            <span key={t} style={{ left: percent(x(t)) }}>
              {month(t)}
            </span>
          ))}
        </div>
      </div>
      <ul className={s.names} aria-hidden="true">
        {levels.map((level) => (
          <li key={level.name + level.price}>
            <i className={s.level} data-kind={level.kind} />
            {level.name}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The last close on or before a day. */
function closeOn(points: PricePoint[], date: string): PricePoint | undefined {
  return points.findLast((point) => point.date <= date.slice(0, 10));
}
