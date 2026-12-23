"use client";

import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, ShieldAlert, Sparkles, Target, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { formatCurrency, formatDateShort } from "@/lib/format";
import type { InvestmentThesis } from "@/lib/types";

interface Props {
  theses: InvestmentThesis[];
  selectedThesis: InvestmentThesis | null;
  onSelectThesis: (thesis: InvestmentThesis | null) => void;
}

const STATUS_BADGE: Record<string, string> = {
  HOLDING:
    "bg-emerald-500/12 text-emerald-700 border-emerald-500/25 dark:text-emerald-300 dark:border-emerald-400/25",
  APPROVED:
    "bg-blue-500/12 text-blue-700 border-blue-500/25 dark:text-blue-300 dark:border-blue-400/25",
  WATCHING:
    "bg-amber-500/12 text-amber-800 border-amber-500/25 dark:text-amber-300 dark:border-amber-400/25",
  TRIMMING:
    "bg-orange-500/12 text-orange-700 border-orange-500/25 dark:text-orange-300",
  EXITED:
    "bg-stone-500/10 text-stone-600 border-stone-500/20 dark:text-zinc-400",
  INVALIDATED:
    "bg-red-500/12 text-red-700 border-red-500/25 dark:text-red-300",
};

const FILTERS = ["ALL", "HOLDING", "APPROVED", "WATCHING", "EXITED"] as const;

export function ThesisLab({ theses, selectedThesis, onSelectThesis }: Props) {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("ALL");

  const filtered = useMemo(() => {
    const base =
      filter === "ALL"
        ? theses
        : theses.filter((t) => t.status.toUpperCase() === filter);
    return [...base].sort((a, b) => {
      const rank = (s: string) =>
        ({ HOLDING: 0, APPROVED: 1, WATCHING: 2, TRIMMING: 3, EXITED: 4, INVALIDATED: 5 })[s] ?? 6;
      return rank(a.status) - rank(b.status) || b.conviction - a.conviction;
    });
  }, [theses, filter]);

  useEffect(() => {
    if (!selectedThesis) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onSelectThesis(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selectedThesis, onSelectThesis]);

  return (
    <div className="space-y-5">
      {/* Header + Filter Pills */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
            Living Investment Theses &amp; Red-Team Lab
          </h2>
          <p className="mt-0.5 text-xs text-[var(--text-muted)]">
            Every single-stock buy requires an approved thesis with falsifiable invalidation rules
            and Devil&apos;s Advocate review.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {FILTERS.map((f) => {
            const count =
              f === "ALL"
                ? theses.length
                : theses.filter((t) => t.status.toUpperCase() === f).length;
            const active = filter === f;
            return (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors ${
                  active
                    ? "border-[var(--text-primary)] bg-[var(--text-primary)] text-[var(--bg-surface)]"
                    : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)]"
                }`}
              >
                {f === "ALL" ? "All" : f.charAt(0) + f.slice(1).toLowerCase()}
                <span className="ml-1.5 font-mono text-[10px] opacity-70">{count}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Thesis Cards Grid */}
      <motion.div layout className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        <AnimatePresence mode="popLayout">
          {filtered.map((t) => (
            <motion.button
              key={t.id}
              layout
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.98 }}
              transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
              type="button"
              onClick={() => onSelectThesis(t)}
              className="group flex flex-col justify-between rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 text-left transition-all hover:-translate-y-0.5 hover:border-[var(--border-strong)] hover:shadow-sm"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-base font-bold tracking-tight text-[var(--text-primary)]">
                        {t.yf_symbol}
                      </span>
                      <span
                        className={`rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase ${
                          STATUS_BADGE[t.status] || STATUS_BADGE.WATCHING
                        }`}
                      >
                        {t.status}
                      </span>
                    </div>
                    <div className="mt-0.5 text-xs font-medium text-[var(--text-secondary)]">
                      {t.company_name}
                    </div>
                    <div className="text-[11px] text-[var(--text-muted)]">{t.sector}</div>
                  </div>

                  {/* Conviction Pips */}
                  <div className="text-right">
                    <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                      Conviction
                    </div>
                    <div className="mt-1 flex items-center justify-end gap-0.5">
                      {[1, 2, 3, 4, 5].map((lvl) => (
                        <span
                          key={lvl}
                          className={`h-1.5 w-2.5 rounded-full ${
                            lvl <= t.conviction
                              ? "bg-[var(--text-primary)]"
                              : "bg-[var(--border-hairline)]"
                          }`}
                        />
                      ))}
                    </div>
                  </div>
                </div>

                <p className="mt-3.5 line-clamp-3 text-xs leading-relaxed text-[var(--text-secondary)]">
                  {t.bull_case}
                </p>
              </div>

              <div className="mt-4 border-t border-[var(--border-hairline)] pt-3">
                <div className="grid grid-cols-3 gap-2 font-mono text-[11px] tabular-nums">
                  <div>
                    <div className="text-[10px] text-[var(--text-muted)]">Target Wt</div>
                    <div className="font-semibold text-[var(--text-primary)]">
                      {t.target_weight_pct.toFixed(1)}%
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[var(--text-muted)]">Fair Value</div>
                    <div className="font-semibold text-[var(--text-primary)]">
                      {t.fair_value_estimate
                        ? formatCurrency(t.fair_value_estimate, t.currency, 0)
                        : "—"}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[var(--text-muted)]">Entry</div>
                    <div className="font-semibold text-emerald-600 dark:text-emerald-400">
                      {t.entry_price_target
                        ? formatCurrency(t.entry_price_target, t.currency, 0)
                        : "—"}
                    </div>
                  </div>
                </div>

                {t.red_team_verdict && (
                  <div className="mt-2.5 flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
                    <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-600 dark:text-amber-400" />
                    <span className="truncate">{t.red_team_verdict}</span>
                  </div>
                )}
              </div>
            </motion.button>
          ))}
        </AnimatePresence>
      </motion.div>

      {/* Slide-Over Thesis Inspector Sheet */}
      <AnimatePresence>
        {selectedThesis && (
          <div className="fixed inset-0 z-50 flex justify-end">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              onClick={() => onSelectThesis(null)}
              className="fixed inset-0 bg-black/35 backdrop-blur-[2px]"
              aria-hidden="true"
            />
            <motion.aside
              role="dialog"
              aria-modal="true"
              aria-labelledby="thesis-drawer-title"
              initial={{ x: "100%" }}
              animate={{ x: 0 }}
              exit={{ x: "100%" }}
              transition={{ type: "spring", stiffness: 360, damping: 36 }}
              className="relative z-10 flex h-full w-full max-w-xl flex-col border-l border-[var(--border-hairline)] bg-[var(--bg-surface)] shadow-2xl"
            >
              <div className="flex items-start justify-between border-b border-[var(--border-hairline)] px-6 py-5">
                <div>
                  <div className="flex items-center gap-2.5">
                    <h3
                      id="thesis-drawer-title"
                      className="font-mono text-xl font-bold text-[var(--text-primary)]"
                    >
                      {selectedThesis.yf_symbol}
                    </h3>
                    <span
                      className={`rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold uppercase ${
                        STATUS_BADGE[selectedThesis.status] || STATUS_BADGE.WATCHING
                      }`}
                    >
                      {selectedThesis.status}
                    </span>
                  </div>
                  <p className="mt-1 text-sm font-medium text-[var(--text-secondary)]">
                    {selectedThesis.company_name} · {selectedThesis.sector}
                  </p>
                  <p className="mt-0.5 font-mono text-[11px] text-[var(--text-muted)]">
                    {selectedThesis.t212_ticker} · Horizon {selectedThesis.time_horizon_months}m ·
                    Updated {formatDateShort(selectedThesis.updated_at)}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onSelectThesis(null)}
                  aria-label="Close thesis inspector"
                  className="rounded-lg border border-[var(--border-hairline)] p-1.5 text-[var(--text-muted)] transition-colors hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
                {/* Key Valuation Strip */}
                <div className="grid grid-cols-3 gap-3 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/70 p-3.5 font-mono tabular-nums">
                  <div>
                    <div className="text-[10px] uppercase text-[var(--text-muted)]">
                      Target Weight
                    </div>
                    <div className="mt-0.5 text-sm font-semibold text-[var(--text-primary)]">
                      {selectedThesis.target_weight_pct.toFixed(1)}%
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase text-[var(--text-muted)]">Fair Value</div>
                    <div className="mt-0.5 text-sm font-semibold text-[var(--text-primary)]">
                      {selectedThesis.fair_value_estimate
                        ? formatCurrency(selectedThesis.fair_value_estimate, selectedThesis.currency)
                        : "—"}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase text-[var(--text-muted)]">
                      Entry Target
                    </div>
                    <div className="mt-0.5 text-sm font-semibold text-emerald-600 dark:text-emerald-400">
                      {selectedThesis.entry_price_target
                        ? formatCurrency(selectedThesis.entry_price_target, selectedThesis.currency)
                        : "—"}
                    </div>
                  </div>
                </div>

                {/* Red Team Verdict */}
                {selectedThesis.red_team_verdict && (
                  <div className="rounded-xl border border-amber-500/30 bg-amber-500/8 p-4">
                    <div className="mb-1.5 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-800 dark:text-amber-300">
                      <ShieldAlert className="h-4 w-4" />
                      Devil&apos;s Advocate Red-Team Verdict
                    </div>
                    <p className="text-xs leading-relaxed text-[var(--text-primary)]">
                      {selectedThesis.red_team_verdict}
                    </p>
                  </div>
                )}

                {/* Bull Case */}
                <div>
                  <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Bull Thesis
                  </div>
                  <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                    {selectedThesis.bull_case}
                  </p>
                </div>

                {/* Bear Case */}
                <div>
                  <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-red-700 dark:text-red-400">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Bear Risks
                  </div>
                  <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                    {selectedThesis.bear_case}
                  </p>
                </div>

                {/* Invalidation Rules */}
                <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 p-4">
                  <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-primary)]">
                    <Target className="h-3.5 w-3.5" />
                    Falsifiable Invalidation Rules
                  </div>
                  <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                    {selectedThesis.invalidation_rules}
                  </p>
                </div>

                {/* Catalysts */}
                {selectedThesis.catalysts?.length > 0 && (
                  <div>
                    <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      <Sparkles className="h-3.5 w-3.5" />
                      Key Catalysts
                    </div>
                    <ul className="space-y-1.5">
                      {selectedThesis.catalysts.map((cat, idx) => (
                        <li
                          key={idx}
                          className="flex items-start gap-2 text-xs leading-relaxed text-[var(--text-secondary)]"
                        >
                          <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--text-muted)]" />
                          <span>{cat}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </motion.aside>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
