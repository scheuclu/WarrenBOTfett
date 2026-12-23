"use client";

import Link from "next/link";
import { startTransition, useState, ViewTransition } from "react";
import { isOut, isOwned, slug, statusLabel } from "@/lib/bot";
import { Seal } from "./seal";
import { Status } from "./status";
import s from "./thesis-gallery.module.css";

type Item = {
  symbol: string;
  name: string;
  status: string;
  conviction: number;
  /** Where the price is, in the bot's terms. */
  line: string;
  /** Rendered on the server, so the prices themselves never reach the browser. */
  chart: React.ReactNode;
};

export function ThesisGallery({ items }: { items: Item[] }) {
  const [filter, setFilter] = useState<string | null>(null);
  const statuses = [...new Set(items.map((item) => item.status))];
  const shown = filter ? items.filter((item) => item.status === filter) : items;

  const choose = (status: string | null) => startTransition(() => setFilter(status));

  return (
    <>
      <div className={s.filters} role="group" aria-label="Filter by status">
        <button type="button" aria-pressed={filter === null} onClick={() => choose(null)}>
          All <span>{items.length}</span>
        </button>
        {statuses.map((status) => (
          <button key={status} type="button" aria-pressed={filter === status} onClick={() => choose(status)}>
            {statusLabel(status)} <span>{items.filter((item) => item.status === status).length}</span>
          </button>
        ))}
      </div>
      <ul className={s.grid}>
        {shown.map((item) => (
          <ViewTransition key={item.symbol} enter="tile" exit="tile" update="tile" default="none">
            <li data-seal-host>
              <Link href={`/theses/${slug(item.symbol)}`} prefetch className={`panel ${s.tile}`}>
                <span className={s.top}>
                  <ViewTransition name={`seal-${slug(item.symbol).replace(/\W/g, "-")}`} share="morph" default="none">
                    <span className={s.seal}>
                      <Seal
                        symbol={item.symbol}
                        conviction={item.conviction}
                        tone={isOwned(item) ? "bot" : isOut(item) ? "faint" : "ink"}
                      />
                    </span>
                  </ViewTransition>
                  <span className={s.status}>
                    <Status status={item.status} />
                  </span>
                </span>
                <span className={s.name}>{item.name}</span>
                <span className={s.line}>{item.line}</span>
                <span className={s.chart}>{item.chart}</span>
              </Link>
            </li>
          </ViewTransition>
        ))}
      </ul>
    </>
  );
}
