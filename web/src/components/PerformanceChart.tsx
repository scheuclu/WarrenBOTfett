"use client";

import { motion } from "framer-motion";
import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatCurrency, formatNumber, formatSignedPct } from "@/lib/format";
import type { EquityCurvePoint } from "@/lib/types";

type ChartMode = "indexed" | "alpha" | "nav";

interface Props {
  curve: EquityCurvePoint[];
  currency: string;
}

const MODES: { id: ChartMode; label: string }[] = [
  { id: "indexed", label: "Indexed (100)" },
  { id: "alpha", label: "Alpha Spread" },
  { id: "nav", label: "Total NAV" },
];

export function PerformanceChart({ curve, currency }: Props) {
  const [mode, setMode] = useState<ChartMode>("indexed");

  const data = useMemo(
    () =>
      curve.map((pt) => ({
        ...pt,
        shortDate: new Date(`${pt.date}T00:00:00Z`).toLocaleDateString("en-US", {
          month: "short",
          day: "numeric",
          timeZone: "UTC",
        }),
      })),
    [curve]
  );

  const yDomain = useMemo<[number, number]>(() => {
    if (data.length === 0) return [98, 102];
    if (mode === "indexed") {
      const vals = data.flatMap((d) => [d.bot_unit_nav, d.sp500_unit_nav]);
      const min = Math.min(...vals, 100);
      const max = Math.max(...vals, 100);
      const pad = Math.max((max - min) * 0.35, 0.4);
      return [Number((min - pad).toFixed(2)), Number((max + pad).toFixed(2))];
    }
    if (mode === "alpha") {
      const vals = data.map((d) => d.alpha_pct);
      const min = Math.min(...vals, 0);
      const max = Math.max(...vals, 0);
      const pad = Math.max((max - min) * 0.35, 0.25);
      return [Number((min - pad).toFixed(2)), Number((max + pad).toFixed(2))];
    }
    const vals = data.map((d) => d.total_nav);
    const min = Math.min(...vals);
    const max = Math.max(...vals);
    const pad = Math.max((max - min) * 0.35, max * 0.005 || 100);
    return [Math.floor(min - pad), Math.ceil(max + pad)];
  }, [data, mode]);

  return (
    <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 sm:p-6">
      <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-[var(--text-primary)]">
            {mode === "indexed"
              ? "Time-Weighted Return vs. S&P 500 Total Return"
              : mode === "alpha"
                ? "Cumulative Net Alpha Spread (%)"
                : `Total Account Equity (${currency})`}
          </h2>
          <p className="mt-0.5 text-xs text-[var(--text-muted)]">
            {mode === "indexed"
              ? "Deposit-invariant Unit NAV rebased to 100.00 at inception, net of FX friction."
              : mode === "alpha"
                ? "WarrenBOTfett cumulative return minus S&P 500 Total Return (^SP500TR)."
                : "Daily reconciled Trading 212 account equity plus free cash."}
          </p>
        </div>

        <div
          className="inline-flex self-start rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-0.5"
          role="tablist"
          aria-label="Chart metric view"
        >
          {MODES.map((m) => {
            const active = mode === m.id;
            return (
              <button
                key={m.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setMode(m.id)}
                className={`relative rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                  active
                    ? "text-[var(--text-primary)]"
                    : "text-[var(--text-muted)] hover:text-[var(--text-secondary)]"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="chart-mode-pill"
                    transition={{ type: "spring", stiffness: 420, damping: 34 }}
                    className="absolute inset-0 rounded-md bg-[var(--bg-surface)] shadow-xs ring-1 ring-[var(--border-hairline)]"
                  />
                )}
                <span className="relative z-10">{m.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Legend */}
      <div className="mb-3 flex flex-wrap items-center gap-4 text-xs text-[var(--text-secondary)]">
        {mode === "indexed" && (
          <>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-emerald-600 dark:bg-emerald-400" />
              WarrenBOTfett
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-0.5 w-3 border-t-2 border-dashed border-slate-400 dark:border-slate-500" />
              S&amp;P 500 Total Return
            </span>
          </>
        )}
        {mode === "alpha" && (
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-emerald-600 dark:bg-emerald-400" />
            Net Alpha vs. ^SP500TR
          </span>
        )}
        {mode === "nav" && (
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-blue-600 dark:bg-blue-400" />
            Total NAV ({currency})
          </span>
        )}
      </div>

      <div className="bg-editorial-grid h-[270px] w-full rounded-lg border border-[var(--border-hairline)]/60 bg-[var(--bg-canvas)]/40 p-2 sm:h-[310px]">
        {data.length === 0 ? (
          <div className="flex h-full items-center justify-center text-xs text-[var(--text-muted)]">
            No daily NAV snapshots recorded yet.
          </div>
        ) : mode === "indexed" ? (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 14, right: 16, left: -8, bottom: 4 }}>
              <CartesianGrid
                strokeDasharray="2 4"
                vertical={false}
                stroke="var(--border-hairline)"
              />
              <XAxis
                dataKey="shortDate"
                tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                axisLine={false}
                tickLine={false}
                dy={6}
              />
              <YAxis
                domain={yDomain}
                tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                axisLine={false}
                tickLine={false}
                tickFormatter={(v: number) => v.toFixed(1)}
                width={52}
              />
              <ReferenceLine
                y={100}
                stroke="var(--border-strong)"
                strokeDasharray="3 3"
              />
              <Tooltip
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const pt = payload[0].payload as EquityCurvePoint & { shortDate: string };
                  return (
                    <div className="rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-xs shadow-lg">
                      <div className="mb-1.5 font-mono text-[11px] font-medium text-[var(--text-muted)]">
                        {pt.date}
                      </div>
                      <div className="space-y-1 font-mono tabular-nums">
                        <div className="flex items-center justify-between gap-5">
                          <span className="text-[var(--text-secondary)]">WarrenBOTfett</span>
                          <span className="font-semibold text-emerald-600 dark:text-emerald-400">
                            {formatNumber(pt.bot_unit_nav, 2)}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-5">
                          <span className="text-[var(--text-secondary)]">S&amp;P 500 TR</span>
                          <span className="font-medium text-[var(--text-primary)]">
                            {formatNumber(pt.sp500_unit_nav, 2)}
                          </span>
                        </div>
                        <div className="mt-1 flex items-center justify-between gap-5 border-t border-[var(--border-hairline)] pt-1">
                          <span className="text-[var(--text-secondary)]">Net Alpha</span>
                          <span
                            className={`font-semibold ${
                              pt.alpha_pct >= 0
                                ? "text-emerald-600 dark:text-emerald-400"
                                : "text-red-600 dark:text-red-400"
                            }`}
                          >
                            {formatSignedPct(pt.alpha_pct)}
                          </span>
                        </div>
                      </div>
                    </div>
                  );
                }}
              />
              <Line
                type="monotone"
                dataKey="sp500_unit_nav"
                stroke="#64748b"
                strokeWidth={1.75}
                strokeDasharray="4 4"
                dot={{ r: 3, fill: "#64748b", strokeWidth: 0 }}
                activeDot={{ r: 5, strokeWidth: 2, stroke: "var(--bg-surface)" }}
                animationDuration={650}
              />
              <Line
                type="monotone"
                dataKey="bot_unit_nav"
                stroke="var(--accent-emerald)"
                strokeWidth={2.5}
                dot={{ r: 3.5, fill: "var(--accent-emerald)", strokeWidth: 0 }}
                activeDot={{ r: 5.5, strokeWidth: 2, stroke: "var(--bg-surface)" }}
                animationDuration={750}
              />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 14, right: 16, left: -4, bottom: 4 }}>
              <defs>
                <linearGradient id="wbAreaFill" x1="0" y1="0" x2="0" y2="1">
                  <stop
                    offset="0%"
                    stopColor={mode === "alpha" ? "var(--accent-emerald)" : "var(--accent-benchmark)"}
                    stopOpacity={0.22}
                  />
                  <stop
                    offset="100%"
                    stopColor={mode === "alpha" ? "var(--accent-emerald)" : "var(--accent-benchmark)"}
                    stopOpacity={0.01}
                  />
                </linearGradient>
              </defs>
              <CartesianGrid
                strokeDasharray="2 4"
                vertical={false}
                stroke="var(--border-hairline)"
              />
              <XAxis
                dataKey="shortDate"
                tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                axisLine={false}
                tickLine={false}
                dy={6}
              />
              <YAxis
                domain={yDomain}
                tick={{ fontSize: 11, fill: "var(--text-muted)" }}
                axisLine={false}
                tickLine={false}
                tickFormatter={(v: number) =>
                  mode === "alpha" ? `${v > 0 ? "+" : ""}${v.toFixed(2)}%` : `${Math.round(v / 1000)}k`
                }
                width={58}
              />
              {mode === "alpha" && (
                <ReferenceLine y={0} stroke="var(--border-strong)" strokeDasharray="3 3" />
              )}
              <Tooltip
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const pt = payload[0].payload as EquityCurvePoint;
                  return (
                    <div className="rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-xs shadow-lg">
                      <div className="mb-1.5 font-mono text-[11px] font-medium text-[var(--text-muted)]">
                        {pt.date}
                      </div>
                      <div className="space-y-1 font-mono tabular-nums">
                        <div className="flex items-center justify-between gap-5">
                          <span className="text-[var(--text-secondary)]">Total NAV</span>
                          <span className="font-semibold text-[var(--text-primary)]">
                            {formatCurrency(pt.total_nav, currency)}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-5">
                          <span className="text-[var(--text-secondary)]">Free Cash</span>
                          <span className="text-[var(--text-secondary)]">
                            {formatCurrency(pt.free_cash, currency)}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-5">
                          <span className="text-[var(--text-secondary)]">Net Alpha</span>
                          <span
                            className={`font-semibold ${
                              pt.alpha_pct >= 0
                                ? "text-emerald-600 dark:text-emerald-400"
                                : "text-red-600 dark:text-red-400"
                            }`}
                          >
                            {formatSignedPct(pt.alpha_pct)}
                          </span>
                        </div>
                      </div>
                    </div>
                  );
                }}
              />
              <Area
                type="monotone"
                dataKey={mode === "alpha" ? "alpha_pct" : "total_nav"}
                stroke={mode === "alpha" ? "var(--accent-emerald)" : "var(--accent-benchmark)"}
                strokeWidth={2.25}
                fill="url(#wbAreaFill)"
                dot={{
                  r: 3.5,
                  fill: mode === "alpha" ? "var(--accent-emerald)" : "var(--accent-benchmark)",
                  strokeWidth: 0,
                }}
                activeDot={{ r: 5.5, strokeWidth: 2, stroke: "var(--bg-surface)" }}
                animationDuration={700}
              />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}
