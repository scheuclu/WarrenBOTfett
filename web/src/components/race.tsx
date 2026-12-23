"use client";

import { useMemo, useRef, useState } from "react";
import { day, dayShort, signedPct } from "@/lib/format";
import { nearest, type RacePoint, raceGeometry, VIEW } from "@/lib/race";
import { standing, standingText } from "@/lib/standing";
import { Digits } from "./digits";
import { Portrait } from "./portrait";
import s from "./race.module.css";

const left = (x: number) => `${(x / VIEW.width) * 100}%`;
const top = (y: number) => `${(y / VIEW.height) * 100}%`;

/**
 * The headline and the chart are one instrument: scrub the lines and the
 * sentence above rewrites itself for that day.
 */
export function Race({ points, children }: { points: RacePoint[]; children: React.ReactNode }) {
  const latest = points.length - 1;
  const [picked, setPicked] = useState<number | null>(null);
  const plot = useRef<HTMLDivElement>(null);
  const geometry = useMemo(() => raceGeometry(points), [points]);

  const active = picked ?? latest;
  const point = points[active];

  const pick = (clientX: number) => {
    const box = plot.current?.getBoundingClientRect();
    if (!box) return;
    const index = nearest(geometry.x, ((clientX - box.left) / box.width) * VIEW.width);
    setPicked(index === latest ? null : index);
  };

  return (
    <section className={s.race}>
      <div className="wrap">
        <div className={s.top}>
          <div>
            <Headline gap={point.gap} />
            <div className={s.intro}>{children}</div>
          </div>
          <figure className={s.key}>
            <Portrait gap={point.gap} level={standing(point.gap).kind === "level"} />
            <dl className={s.readout}>
              <div className={s.index}>
                <dt>S&amp;P 500</dt>
                <dd>{signedPct(point.index)}</dd>
              </div>
              <div className={s.bot}>
                <dt>WarrenBOTfett</dt>
                <dd>{signedPct(point.bot)}</dd>
              </div>
            </dl>
          </figure>
        </div>
      </div>

      <div className={s.stage}>
        <div className="wrap">
          <div className={s.field}>
            {geometry.ticks.map((tick) => (
              <span key={tick.value} className={s.tick} style={{ top: top(tick.y) }}>
                {signedPct(tick.value, tick.value % 1 === 0 ? 0 : 1)}
              </span>
            ))}
            <div
              ref={plot}
              className={s.plot}
              onPointerMove={(event) => pick(event.clientX)}
              onPointerDown={(event) => pick(event.clientX)}
              onPointerLeave={() => setPicked(null)}
            >
              <svg
                className={s.lines}
                viewBox={`0 0 ${VIEW.width} ${VIEW.height}`}
                preserveAspectRatio="none"
                aria-hidden="true"
              >
                <path d={geometry.aheadPath} className={s.ahead} />
                <path d={geometry.behindPath} className={s.behind} />
                <path d={geometry.indexPath} className={s.indexLine} />
                <path d={geometry.botPath} className={s.botLine} />
              </svg>

              <div className={s.cursor} data-on={picked !== null} style={{ left: left(geometry.x[active]) }}>
                <span className={s.when} data-edge={active === 0 ? "start" : active === latest ? "end" : undefined}>
                  {dayShort(point.date)}
                </span>
                <i className={s.indexDot} style={{ top: top(geometry.indexY[active]) }} />
                <i className={s.botDot} style={{ top: top(geometry.botY[active]) }} />
              </div>

              <input
                type="range"
                className={s.scrubber}
                min={0}
                max={latest}
                value={active}
                onChange={(event) => {
                  const index = Number(event.target.value);
                  setPicked(index === latest ? null : index);
                }}
                onBlur={() => setPicked(null)}
                aria-label="Day"
                aria-valuetext={`${day(point.date)}: ${standingText(point.gap)}`}
              />
            </div>
          </div>
          <div className={s.dates} aria-hidden="true">
            <span>{day(points[0].date)}</span>
            <span>{day(points[latest].date)}</span>
          </div>
          <Table points={points} />
        </div>
      </div>
    </section>
  );
}

const RELATION = { level: "with the", ahead: "ahead of the", behind: "behind the" };

function Headline({ gap }: { gap: number }) {
  const now = standing(gap);
  return (
    <h1 className={s.headline}>
      <span className={s.line}>
        {now.kind === "level" ? (
          <span key="level" className={s.words}>
            Level
          </span>
        ) : (
          <>
            <Digits value={now.points} /> <span className={s.words}>points</span>
          </>
        )}
      </span>{" "}
      <span key={now.kind} className={`${s.line} ${s.words}`}>
        {RELATION[now.kind]}
      </span>{" "}
      <span className={s.line}>S&amp;P 500</span>
    </h1>
  );
}

function Table({ points }: { points: RacePoint[] }) {
  return (
    <details className={s.table}>
      <summary>Show the daily numbers</summary>
      <div className={s.scroll}>
        <table>
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col">WarrenBOTfett</th>
              <th scope="col">S&amp;P 500</th>
              <th scope="col">Gap</th>
            </tr>
          </thead>
          <tbody>
            {points.toReversed().map((point) => (
              <tr key={point.date}>
                <th scope="row">{day(point.date)}</th>
                <td>{signedPct(point.bot)}</td>
                <td>{signedPct(point.index)}</td>
                <td>{signedPct(point.gap)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
