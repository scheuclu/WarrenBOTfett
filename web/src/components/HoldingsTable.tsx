"use client";

import { ArrowUpDown, ChevronDown, ChevronUp, Layers, Receipt } from "lucide-react";
import { useMemo, useState } from "react";

import { formatCurrency, formatNumber, formatSignedPct, formatUtcShort } from "@/lib/format";
import type { HoldingPosition, OrderRecord, PerformanceAnalytics } from "@/lib/types";

type SortField = "weight_pct" | "market_value_ccy" | "ppl" | "pnl_pct" | "short_name";

interface Props {
  positions: HoldingPosition[];
  orders: OrderRecord[];
  analytics: PerformanceAnalytics;
  onSelectSymbol?: (symbol: string) => void;
}

export function HoldingsTable({ positions, orders, analytics, onSelectSymbol }: Props) {
  const [sortBy, setSortBy] = useState<SortField>("weight_pct");
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");
  const [expandedOrder, setExpandedOrder] = useState<number | null>(null);

  const ccy = analytics.account_ccy || "EUR";
  const investedPct = Math.max(0, 100 - analytics.cash_weight_pct);

  const sortedPositions = useMemo(() => {
    return [...positions].sort((a, b) => {
      const mul = sortDir === "desc" ? -1 : 1;
      if (sortBy === "short_name") return mul * a.short_name.localeCompare(b.short_name);
      return mul * ((a[sortBy] ?? 0) - (b[sortBy] ?? 0));
    });
  }, [positions, sortBy, sortDir]);

  function toggleSort(field: SortField) {
    if (sortBy === field) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortBy(field);
      setSortDir("desc");
    }
  }

  return (
    <div className="space-y-6">
      {/* Capital Allocation Ribbon */}
      <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Layers className="h-4 w-4 text-[var(--text-muted)]" />
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Capital Allocation
            </h2>
          </div>
          <div className="flex items-center gap-4 font-mono text-xs tabular-nums text-[var(--text-secondary)]">
            <span>
              Invested{" "}
              <strong className="text-[var(--text-primary)]">{investedPct.toFixed(1)}%</strong>
            </span>
            <span>
              Free Cash{" "}
              <strong className="text-[var(--text-primary)]">
                {analytics.cash_weight_pct.toFixed(1)}%
              </strong>
            </span>
          </div>
        </div>

        <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-[var(--bg-subtle)]">
          <div
            className="h-full bg-emerald-600 transition-all duration-500 dark:bg-emerald-400"
            style={{ width: `${Math.min(100, Math.max(0, investedPct))}%` }}
            title={`Active Equities: ${investedPct.toFixed(2)}%`}
          />
          <div
            className="h-full bg-stone-300 dark:bg-zinc-700"
            style={{ width: `${Math.min(100, Math.max(0, analytics.cash_weight_pct))}%` }}
            title={`Free Cash: ${analytics.cash_weight_pct.toFixed(2)}%`}
          />
        </div>

        <div className="mt-3 flex flex-wrap gap-5 text-xs text-[var(--text-muted)]">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-emerald-600 dark:bg-emerald-400" />
            Active Positions ({positions.length}) —{" "}
            <span className="font-mono tabular-nums text-[var(--text-secondary)]">
              {formatCurrency(analytics.total_nav - analytics.free_cash, ccy)}
            </span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-stone-300 dark:bg-zinc-700" />
            Cash Reserve —{" "}
            <span className="font-mono tabular-nums text-[var(--text-secondary)]">
              {formatCurrency(analytics.free_cash, ccy)}
            </span>
          </span>
        </div>
      </div>

      {/* Holdings Table */}
      <div className="overflow-hidden rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
        <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">Open Positions</h2>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Live reconciled Trading 212 Demo holdings. Click any ticker to inspect its living
              thesis.
            </p>
          </div>
          <span className="rounded-md border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-xs tabular-nums text-[var(--text-secondary)]">
            {positions.length} {positions.length === 1 ? "position" : "positions"}
          </span>
        </div>

        {sortedPositions.length === 0 ? (
          <div className="px-6 py-12 text-center">
            <p className="text-sm font-medium text-[var(--text-secondary)]">
              100% Cash — No open equity positions
            </p>
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              Capital is held in {ccy} awaiting high-conviction entries that clear Red-Team review.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)]/60 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  <th className="px-5 py-3">
                    <button
                      type="button"
                      onClick={() => toggleSort("short_name")}
                      className="inline-flex items-center gap-1 uppercase tracking-wider hover:text-[var(--text-primary)]"
                    >
                      Instrument <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-4 py-3 text-right">Shares</th>
                  <th className="px-4 py-3 text-right">Avg / Last</th>
                  <th className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => toggleSort("market_value_ccy")}
                      className="inline-flex items-center gap-1 uppercase tracking-wider hover:text-[var(--text-primary)]"
                    >
                      Value ({ccy}) <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => toggleSort("weight_pct")}
                      className="inline-flex items-center gap-1 uppercase tracking-wider hover:text-[var(--text-primary)]"
                    >
                      Weight <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-5 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => toggleSort("pnl_pct")}
                      className="inline-flex items-center gap-1 uppercase tracking-wider hover:text-[var(--text-primary)]"
                    >
                      Unrealized P&amp;L <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-hairline)]">
                {sortedPositions.map((pos) => {
                  const positive = pos.ppl >= 0;
                  return (
                    <tr
                      key={pos.ticker}
                      onClick={() => onSelectSymbol?.(pos.yf_symbol)}
                      className="group cursor-pointer transition-colors hover:bg-[var(--bg-subtle)]/70"
                    >
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)] font-mono text-xs font-semibold text-[var(--text-primary)] group-hover:border-[var(--border-strong)]">
                            {pos.short_name.slice(0, 4)}
                          </div>
                          <div>
                            <div className="font-semibold text-[var(--text-primary)]">
                              {pos.name}
                            </div>
                            <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
                              <span className="font-mono">{pos.ticker}</span>
                              <span>·</span>
                              <span>{pos.category}</span>
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-xs tabular-nums text-[var(--text-secondary)]">
                        {formatNumber(pos.quantity, 3)}
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-xs tabular-nums">
                        <div className="text-[var(--text-primary)]">
                          {formatCurrency(pos.currentPrice, pos.currency)}
                        </div>
                        <div className="text-[11px] text-[var(--text-muted)]">
                          avg {formatCurrency(pos.averagePrice, pos.currency)}
                        </div>
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-xs font-medium tabular-nums text-[var(--text-primary)]">
                        {formatCurrency(pos.market_value_ccy, ccy)}
                      </td>
                      <td className="px-4 py-3.5 text-right font-mono text-xs tabular-nums text-[var(--text-secondary)]">
                        {pos.weight_pct.toFixed(2)}%
                      </td>
                      <td className="px-5 py-3.5 text-right font-mono text-xs tabular-nums">
                        <div
                          className={`font-semibold ${
                            positive
                              ? "text-emerald-600 dark:text-emerald-400"
                              : "text-red-600 dark:text-red-400"
                          }`}
                        >
                          {positive ? "+" : ""}
                          {formatCurrency(pos.ppl, ccy)}
                        </div>
                        <div
                          className={`text-[11px] ${
                            positive
                              ? "text-emerald-600/80 dark:text-emerald-400/80"
                              : "text-red-600/80 dark:text-red-400/80"
                          }`}
                        >
                          {formatSignedPct(pos.pnl_pct)}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Recent Orders Ledger */}
      <div className="overflow-hidden rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
        <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-5 py-4">
          <div className="flex items-center gap-2">
            <Receipt className="h-4 w-4 text-[var(--text-muted)]" />
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Order Execution Ledger
            </h2>
          </div>
          <span className="font-mono text-xs text-[var(--text-muted)]">
            {orders.length} {orders.length === 1 ? "order" : "orders"}
          </span>
        </div>

        {orders.length === 0 ? (
          <div className="px-5 py-8 text-center text-xs text-[var(--text-muted)]">
            No orders executed since inception.
          </div>
        ) : (
          <div className="divide-y divide-[var(--border-hairline)]">
            {orders.map((ord) => {
              const isOpen = expandedOrder === ord.id;
              const isBuy = ord.side === "BUY";
              return (
                <div key={ord.id} className="px-5 py-3.5">
                  <button
                    type="button"
                    onClick={() => setExpandedOrder(isOpen ? null : ord.id)}
                    className="flex w-full items-center justify-between gap-3 text-left"
                  >
                    <div className="flex flex-wrap items-center gap-2.5">
                      <span
                        className={`rounded px-2 py-0.5 font-mono text-[11px] font-semibold ${
                          isBuy
                            ? "bg-emerald-500/12 text-emerald-700 dark:text-emerald-300"
                            : "bg-red-500/12 text-red-700 dark:text-red-300"
                        }`}
                      >
                        {ord.side}
                      </span>
                      <span className="font-mono text-sm font-semibold text-[var(--text-primary)]">
                        {ord.t212_ticker}
                      </span>
                      <span className="font-mono text-xs tabular-nums text-[var(--text-secondary)]">
                        {formatNumber(ord.quantity, 3)} sh ·{" "}
                        {formatCurrency(ord.requested_notional_ccy, ccy)}
                      </span>
                      <span className="rounded border border-[var(--border-hairline)] px-1.5 py-0.5 font-mono text-[10px] uppercase text-[var(--text-muted)]">
                        {ord.order_type} · {ord.status}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
                      <span className="hidden font-mono sm:inline">
                        {formatUtcShort(ord.created_at)}
                      </span>
                      {isOpen ? (
                        <ChevronUp className="h-4 w-4" />
                      ) : (
                        <ChevronDown className="h-4 w-4" />
                      )}
                    </div>
                  </button>
                  {isOpen && ord.reasoning && (
                    <p className="mt-3 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/70 p-3 text-xs leading-relaxed text-[var(--text-secondary)]">
                      {ord.reasoning}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
