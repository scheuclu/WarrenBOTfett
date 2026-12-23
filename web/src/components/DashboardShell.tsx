"use client";

import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import {
  ArrowUpRight,
  CalendarClock,
  Cpu,
  Moon,
  RefreshCw,
  ShieldCheck,
  Sun,
} from "lucide-react";
import Image from "next/image";
import { useCallback, useEffect, useMemo, useState } from "react";

import {
  formatCurrency,
  formatModelDisplay,
  formatNumber,
  formatSignedPct,
  formatUtcShort,
} from "@/lib/format";
import type { DashboardBundle, InvestmentThesis } from "@/lib/types";

import { HoldingsTable } from "./HoldingsTable";
import { MandateView, OpsAndJournalView } from "./MandateAndOps";
import { PerformanceChart } from "./PerformanceChart";
import { RichInlineText } from "./RichInlineText";
import { ThesisLab } from "./ThesisLab";

type TabId = "overview" | "portfolio" | "theses" | "mandate" | "ops";

const TABS: { id: TabId; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "portfolio", label: "Portfolio" },
  { id: "theses", label: "Thesis Lab" },
  { id: "mandate", label: "Mandate" },
  { id: "ops", label: "Journal & Ops" },
];

interface Props {
  initialData: DashboardBundle;
}

export function DashboardShell({ initialData }: Props) {
  const [bundle, setBundle] = useState<DashboardBundle>(initialData);
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [selectedThesis, setSelectedThesis] = useState<InvestmentThesis | null>(null);
  const [isDark, setIsDark] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    setIsDark(document.documentElement.classList.contains("dark"));
  }, []);

  const toggleTheme = useCallback(() => {
    const next = !isDark;
    setIsDark(next);
    document.documentElement.classList.toggle("dark", next);
    try {
      localStorage.setItem("wb-theme", next ? "dark" : "light");
    } catch {
      // Ignore storage errors
    }
  }, [isDark]);

  const handleRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      const res = await fetch("/api/dashboard", { cache: "no-store" });
      if (res.ok) {
        const fresh = (await res.json()) as DashboardBundle;
        setBundle(fresh);
      }
    } finally {
      setTimeout(() => setRefreshing(false), 350);
    }
  }, []);

  const openThesisForSymbol = useCallback(
    (symbol: string) => {
      const target = symbol.toUpperCase();
      const match = bundle.theses.find(
        (t) =>
          t.yf_symbol.toUpperCase() === target ||
          t.t212_ticker.toUpperCase() === target
      );
      if (match) {
        setActiveTab("theses");
        setSelectedThesis(match);
      }
    },
    [bundle.theses]
  );

  const analytics = bundle.analytics;
  const ccy = analytics.account_ccy || "EUR";
  const alphaFlat = Math.abs(analytics.cumulative_alpha_pct) < 0.005;
  const alphaPositive = analytics.cumulative_alpha_pct > 0;

  const latestCompletedRun = useMemo(
    () =>
      bundle.recent_runs.find(
        (r) => r.status === "COMPLETED" && r.run_mode !== "SNAPSHOT_ONLY"
      ) ??
      bundle.recent_runs.find((r) => r.status === "COMPLETED") ??
      bundle.recent_runs[0],
    [bundle.recent_runs]
  );

  const nextWakeup = bundle.upcoming_wakeups[0] ?? null;

  return (
    <MotionConfig reducedMotion="user">
      <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
        {/* Sticky Swiss Institutional Header */}
        <header className="sticky top-0 z-30 border-b border-[var(--border-hairline)] bg-[var(--bg-canvas)]/88 backdrop-blur-md">
          <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
            {/* Brand */}
            <button
              type="button"
              onClick={() => setActiveTab("overview")}
              className="flex items-center gap-3 text-left"
            >
              <div className="relative flex h-9 w-9 items-center justify-center overflow-hidden rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-1 shadow-2xs">
                <Image
                  src="/logo.png"
                  alt="WarrenBOTfett"
                  width={28}
                  height={28}
                  className="h-7 w-7 object-contain"
                  priority
                />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-serif text-xl leading-none tracking-tight text-[var(--text-primary)]">
                    WarrenBOTfett
                  </span>
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/25 bg-emerald-500/10 px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
                    <span className="relative flex h-1.5 w-1.5">
                      <span className="live-dot-ring absolute inline-flex h-full w-full rounded-full bg-emerald-500" />
                      <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-500" />
                    </span>
                    {bundle.broker_environment}
                  </span>
                </div>
                <p className="mt-0.5 hidden text-[11px] text-[var(--text-muted)] sm:block">
                  Autonomous Equity Investor · Benchmarked vs. S&amp;P 500 TR
                </p>
              </div>
            </button>

            {/* Desktop Gliding Tab Nav */}
            <nav
              aria-label="Primary sections"
              className="hidden items-center rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-0.5 md:flex"
            >
              {TABS.map((tab) => {
                const active = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveTab(tab.id)}
                    className={`relative rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                      active
                        ? "text-[var(--text-primary)]"
                        : "text-[var(--text-muted)] hover:text-[var(--text-secondary)]"
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="active-nav-pill"
                        transition={{ type: "spring", stiffness: 420, damping: 34 }}
                        className="absolute inset-0 rounded-md bg-[var(--bg-surface)] shadow-2xs ring-1 ring-[var(--border-hairline)]"
                      />
                    )}
                    <span className="relative z-10">{tab.label}</span>
                  </button>
                );
              })}
            </nav>

            {/* Utility Controls */}
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleRefresh}
                aria-label="Refresh telemetry"
                title={`Synced ${formatUtcShort(bundle.generated_at_utc)}`}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
                <span className="hidden lg:inline">Refresh</span>
              </button>
              <button
                type="button"
                onClick={toggleTheme}
                aria-label="Toggle color theme"
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)]"
              >
                {isDark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              </button>
            </div>
          </div>

          {/* Mobile Horizontal Tab Strip */}
          <div className="flex gap-1 overflow-x-auto border-t border-[var(--border-hairline)] px-4 py-2 md:hidden">
            {TABS.map((tab) => {
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`shrink-0 rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                    active
                      ? "bg-[var(--text-primary)] text-[var(--bg-surface)]"
                      : "text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </header>

        {/* Main Content Container */}
        <main className="mx-auto max-w-6xl px-4 py-7 sm:px-6 sm:py-9">
          {/* Top Editorial Scoreboard Strip */}
          <section className="mb-7">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--text-muted)]">
              <div className="flex flex-wrap items-center gap-3">
                <span className="inline-flex items-center gap-1.5 font-mono">
                  <Cpu className="h-3.5 w-3.5" />
                  {formatModelDisplay(bundle.primary_model)}
                </span>
                <span>·</span>
                <span className="font-mono">
                  Inception {analytics.inception_date ?? "—"} ({analytics.days_tracked}d tracked)
                </span>
              </div>
              <span className="font-mono text-[11px]">
                Last reconciled {formatUtcShort(bundle.generated_at_utc)}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
              {/* KPI 1: Cumulative Alpha (Primary Scoreboard) */}
              <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 sm:p-5">
                <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  Net Alpha vs. S&amp;P 500
                </div>
                <div
                  className={`mt-2 font-mono text-2xl font-bold tracking-tight tabular-nums sm:text-3xl ${
                    alphaFlat
                      ? "text-[var(--text-primary)]"
                      : alphaPositive
                        ? "text-emerald-600 dark:text-emerald-400"
                        : "text-red-600 dark:text-red-400"
                  }`}
                >
                  {formatSignedPct(analytics.cumulative_alpha_pct)}
                </div>
                <div className="mt-1.5 font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                  Bot {formatSignedPct(analytics.bot_cumulative_return_pct)} vs. SPX{" "}
                  {formatSignedPct(analytics.sp500_cumulative_return_pct)}
                </div>
              </div>

              {/* KPI 2: Total NAV */}
              <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 sm:p-5">
                <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  Total Account NAV
                </div>
                <div className="mt-2 font-mono text-2xl font-bold tracking-tight tabular-nums text-[var(--text-primary)] sm:text-3xl">
                  {formatCurrency(analytics.total_nav, ccy)}
                </div>
                <div className="mt-1.5 font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                  Free Cash {formatCurrency(analytics.free_cash, ccy)} (
                  {analytics.cash_weight_pct.toFixed(1)}%)
                </div>
              </div>

              {/* KPI 3: Indexed Unit NAV */}
              <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 sm:p-5">
                <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  Unit NAV (Base 100)
                </div>
                <div className="mt-2 font-mono text-2xl font-bold tracking-tight tabular-nums text-[var(--text-primary)] sm:text-3xl">
                  {formatNumber(analytics.bot_unit_nav, 2)}
                </div>
                <div className="mt-1.5 font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                  S&amp;P 500 TR Index: {formatNumber(analytics.sp500_unit_nav, 2)}
                </div>
              </div>

              {/* KPI 4: Drawdown / Risk */}
              <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 sm:p-5">
                <div className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  Max Drawdown
                </div>
                <div className="mt-2 font-mono text-2xl font-bold tracking-tight tabular-nums text-[var(--text-primary)] sm:text-3xl">
                  {formatSignedPct(analytics.bot_max_drawdown_pct)}
                </div>
                <div className="mt-1.5 font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                  S&amp;P 500 Max DD: {formatSignedPct(analytics.sp500_max_drawdown_pct)}
                </div>
              </div>
            </div>
          </section>

          {/* Animated Tab Views */}
          <AnimatePresence mode="wait">
            <motion.div
              key={activeTab}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
            >
              {activeTab === "overview" && (
                <div className="space-y-6">
                  <PerformanceChart curve={bundle.equity_curve} currency={ccy} />

                  {/* Two-Column Executive Briefing + Next Wakeup & Top Theses */}
                  <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
                    {/* Latest AI Cycle Summary */}
                    <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 lg:col-span-2">
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <ShieldCheck className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                            Latest Portfolio Manager Briefing
                          </h2>
                        </div>
                        {latestCompletedRun && (
                          <span className="font-mono text-[11px] text-[var(--text-muted)]">
                            Run #{latestCompletedRun.id} ·{" "}
                            {formatUtcShort(latestCompletedRun.started_at)}
                          </span>
                        )}
                      </div>
                      <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                        {latestCompletedRun?.summary_markdown ? (
                          <RichInlineText text={latestCompletedRun.summary_markdown} />
                        ) : (
                          "Awaiting first completed investment cycle."
                        )}
                      </p>

                      {bundle.latest_positions.length > 0 && (
                        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-[var(--border-hairline)] pt-4">
                          <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                            Active Holdings:
                          </span>
                          {bundle.latest_positions.map((pos) => (
                            <button
                              key={pos.ticker}
                              type="button"
                              onClick={() => openThesisForSymbol(pos.yf_symbol)}
                              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2.5 py-1 font-mono text-xs transition-colors hover:border-[var(--border-strong)]"
                            >
                              <span className="font-semibold text-[var(--text-primary)]">
                                {pos.short_name}
                              </span>
                              <span className="text-[var(--text-muted)]">
                                {pos.weight_pct.toFixed(1)}%
                              </span>
                              <span
                                className={
                                  pos.pnl_pct >= 0
                                    ? "text-emerald-600 dark:text-emerald-400"
                                    : "text-red-600 dark:text-red-400"
                                }
                              >
                                {formatSignedPct(pos.pnl_pct)}
                              </span>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* Next Scheduled Action + Quick Links */}
                    <div className="flex flex-col justify-between rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
                      <div>
                        <div className="mb-3 flex items-center gap-2">
                          <CalendarClock className="h-4 w-4 text-[var(--text-muted)]" />
                          <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                            Next Autonomous Trigger
                          </h2>
                        </div>
                        {nextWakeup ? (
                          <div className="space-y-2">
                            <div className="flex items-center justify-between">
                              <span className="rounded bg-[var(--text-primary)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--bg-surface)]">
                                {nextWakeup.run_mode}
                              </span>
                              <span className="font-mono text-xs font-medium text-emerald-700 dark:text-emerald-400">
                                {formatUtcShort(nextWakeup.wake_at_utc)}
                              </span>
                            </div>
                            <p className="line-clamp-4 text-xs leading-relaxed text-[var(--text-secondary)]">
                              {nextWakeup.objective}
                            </p>
                          </div>
                        ) : (
                          <p className="text-xs text-[var(--text-muted)]">
                            Monitoring {bundle.armed_alerts.length} zero-token price alerts on 60s
                            Mac Mini pulse.
                          </p>
                        )}
                      </div>

                      <div className="mt-4 flex items-center justify-between border-t border-[var(--border-hairline)] pt-3 text-xs">
                        <span className="font-mono text-[var(--text-muted)]">
                          {bundle.theses.length} theses · {bundle.armed_alerts.length} alerts
                        </span>
                        <button
                          type="button"
                          onClick={() => setActiveTab("ops")}
                          className="inline-flex items-center gap-1 font-medium text-[var(--text-primary)] hover:underline"
                        >
                          View Ops <ArrowUpRight className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {activeTab === "portfolio" && (
                <HoldingsTable
                  positions={bundle.latest_positions}
                  orders={bundle.recent_orders}
                  analytics={analytics}
                  onSelectSymbol={openThesisForSymbol}
                />
              )}

              {activeTab === "theses" && (
                <ThesisLab
                  theses={bundle.theses}
                  selectedThesis={selectedThesis}
                  onSelectThesis={setSelectedThesis}
                />
              )}

              {activeTab === "mandate" && (
                <MandateView plan={bundle.strategic_plan} tasks={bundle.research_tasks} />
              )}

              {activeTab === "ops" && (
                <OpsAndJournalView
                  wakeups={bundle.upcoming_wakeups}
                  alerts={bundle.armed_alerts}
                  runs={bundle.recent_runs}
                  memories={bundle.episodic_memories}
                />
              )}
            </motion.div>
          </AnimatePresence>
        </main>

        {/* Minimal Footer */}
        <footer className="mt-12 border-t border-[var(--border-hairline)] py-6">
          <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 text-xs text-[var(--text-muted)] sm:flex-row sm:px-6">
            <div>
              <span className="font-serif text-sm text-[var(--text-primary)]">WarrenBOTfett</span>{" "}
              <span className="font-mono">v{bundle.version}</span> · Paper Trading Telemetry (Not
              Financial Advice)
            </div>
            <div className="flex items-center gap-4 font-mono text-[11px]">
              <a
                href="https://github.com/scheuclu/WarrenBOTfett"
                target="_blank"
                rel="noreferrer"
                className="hover:text-[var(--text-primary)]"
              >
                GitHub Repo
              </a>
              <span>·</span>
              <span>ISR 60s · SOPS + Git LFS</span>
            </div>
          </div>
        </footer>
      </div>
    </MotionConfig>
  );
}
