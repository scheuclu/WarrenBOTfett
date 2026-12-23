"use client";

import {
  Activity,
  Bell,
  BookOpen,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CircleDashed,
  Compass,
  Cpu,
  XCircle,
} from "lucide-react";
import { useEffect, useState } from "react";

import {
  formatCurrency,
  formatDateShort,
  formatModelDisplay,
  formatNumber,
  formatRelativeCountdown,
  formatUtcShort,
} from "@/lib/format";
import type {
  AgentRunRecord,
  ConditionalAlert,
  EpisodicMemory,
  ResearchTask,
  ScheduledWakeup,
  StrategicPlan,
} from "@/lib/types";

import { RichInlineText } from "./RichInlineText";

interface MandateProps {
  plan: StrategicPlan | null;
  tasks: ResearchTask[];
}

export function MandateView({ plan, tasks }: MandateProps) {
  return (
    <div className="space-y-6">
      {plan && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 lg:col-span-2">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Compass className="h-4 w-4 text-[var(--text-muted)]" />
                <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                  Strategic Mandate · {plan.period_label}
                </h2>
              </div>
              <span className="font-mono text-xs text-[var(--text-muted)]">
                Target Cash Buffer: {plan.target_cash_buffer_pct.toFixed(1)}%
              </span>
            </div>

            <div className="space-y-4">
              <div>
                <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  Macro Regime Assessment
                </div>
                <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                  {plan.macro_regime_view}
                </p>
              </div>
              <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/60 p-4">
                <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-primary)]">
                  Active Operating Rules
                </div>
                <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                  {plan.active_rules_summary}
                </p>
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
            <h3 className="mb-3 text-sm font-semibold text-[var(--text-primary)]">
              Sector Tilts vs. S&amp;P 500
            </h3>
            <div className="divide-y divide-[var(--border-hairline)]">
              {Object.entries(plan.sector_tilts || {}).map(([sector, tilt]) => {
                const lower = tilt.toLowerCase();
                const tone = lower.includes("overweight")
                  ? "text-emerald-700 bg-emerald-500/10 dark:text-emerald-300"
                  : lower.includes("underweight")
                    ? "text-red-700 bg-red-500/10 dark:text-red-300"
                    : "text-[var(--text-secondary)] bg-[var(--bg-subtle)]";
                return (
                  <div key={sector} className="flex items-center justify-between gap-2 py-2.5">
                    <span className="text-xs font-medium text-[var(--text-primary)]">{sector}</span>
                    <span className={`rounded px-2 py-0.5 font-mono text-[11px] ${tone}`}>
                      {tilt}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Multi-Day Research Backlog */}
      <div className="overflow-hidden rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
        <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Multi-Day Research Backlog
            </h2>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Persistent institutional research projects carried across weekly deep dives and market
              sessions.
            </p>
          </div>
          <span className="font-mono text-xs text-[var(--text-muted)]">{tasks.length} tasks</span>
        </div>

        <div className="divide-y divide-[var(--border-hairline)]">
          {tasks.map((task) => {
            const done = task.status === "DONE";
            return (
              <div key={task.id} className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex items-start gap-2.5">
                    {done ? (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                    ) : (
                      <CircleDashed className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
                    )}
                    <div>
                      <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                        {task.title}
                      </h3>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-[var(--text-muted)]">
                        <span className="rounded border border-[var(--border-hairline)] px-1.5 py-0.5 font-mono uppercase">
                          {task.category}
                        </span>
                        <span className="font-mono">P{task.priority}</span>
                        <span>·</span>
                        <span className="font-mono">{task.status}</span>
                        {task.related_tickers.length > 0 && (
                          <>
                            <span>·</span>
                            <span className="font-mono text-[var(--text-secondary)]">
                              {task.related_tickers.join(", ")}
                            </span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                  <span className="font-mono text-[11px] text-[var(--text-muted)]">
                    {formatDateShort(task.updated_at)}
                  </span>
                </div>

                {task.checklist?.length > 0 && (
                  <ul className="mt-3 ml-6.5 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                    {task.checklist.map((item, idx) => (
                      <li
                        key={idx}
                        className="flex items-start gap-2 text-xs text-[var(--text-secondary)]"
                      >
                        <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--text-muted)]" />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                )}

                {task.findings_markdown && (
                  <div className="mt-3 ml-6.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/60 p-3 text-xs leading-relaxed text-[var(--text-secondary)]">
                    {task.findings_markdown}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

interface OpsProps {
  wakeups: ScheduledWakeup[];
  alerts: ConditionalAlert[];
  runs: AgentRunRecord[];
  memories: EpisodicMemory[];
}

function parseTickers(raw: string[] | string | null | undefined): string[] {
  if (!raw) return [];
  if (Array.isArray(raw)) return raw.filter(Boolean);
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export function OpsAndJournalView({ wakeups, alerts, runs, memories }: OpsProps) {
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [expandedRun, setExpandedRun] = useState<number | null>(
    runs.find((r) => r.status === "COMPLETED" && r.run_mode !== "SNAPSHOT_ONLY")?.id ??
      runs.find((r) => r.status === "COMPLETED")?.id ??
      null
  );

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 60_000);
    return () => window.clearInterval(id);
  }, []);

  return (
    <div className="space-y-6">
      {/* Top Row: Self-Scheduled Wakeups + Armed Zero-Token Alerts */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Wakeups */}
        <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <CalendarClock className="h-4 w-4 text-[var(--text-muted)]" />
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Self-Scheduled Wakeups
              </h2>
            </div>
            <span className="font-mono text-xs text-[var(--text-muted)]">
              {wakeups.length} queued
            </span>
          </div>

          {wakeups.length === 0 ? (
            <p className="py-6 text-center text-xs text-[var(--text-muted)]">
              No pending self-scheduled wakeups.
            </p>
          ) : (
            <div className="space-y-3">
              {wakeups.map((wk) => (
                <div
                  key={wk.id}
                  className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-[var(--text-primary)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--bg-surface)]">
                        {wk.run_mode}
                      </span>
                      <span className="font-mono text-xs font-medium text-[var(--text-primary)]">
                        {formatUtcShort(wk.wake_at_utc)}
                      </span>
                    </div>
                    <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                      {formatRelativeCountdown(wk.wake_at_utc, nowMs)}
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                    {wk.objective}
                  </p>
                  {wk.context_tickers.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {wk.context_tickers.map((sym) => (
                        <span
                          key={sym}
                          className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-secondary)]"
                        >
                          {sym}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Armed Zero-Token Price Alerts */}
        <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Bell className="h-4 w-4 text-[var(--text-muted)]" />
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Zero-Token Price Watchers
              </h2>
            </div>
            <span className="font-mono text-xs text-[var(--text-muted)]">
              {alerts.length} armed · 60s Mac Mini pulse
            </span>
          </div>

          {alerts.length === 0 ? (
            <p className="py-6 text-center text-xs text-[var(--text-muted)]">
              No price alerts armed.
            </p>
          ) : (
            <div className="divide-y divide-[var(--border-hairline)]">
              {alerts.map((al) => (
                <div key={al.id} className="py-2.5 first:pt-0 last:pb-0">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-[var(--text-primary)]">
                        {al.yf_symbol}
                      </span>
                      <span className="rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-1.5 py-0.5 font-mono text-[11px] tabular-nums text-[var(--text-primary)]">
                        {al.metric} {al.operator} {formatNumber(al.threshold, 2)}
                      </span>
                    </div>
                    <span className="font-mono text-[10px] text-[var(--text-muted)]">
                      exp {formatDateShort(al.expires_at_utc)}
                    </span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs text-[var(--text-muted)]">
                    {al.objective}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Agent Run History */}
      <div className="overflow-hidden rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
        <div className="flex items-center justify-between border-b border-[var(--border-hairline)] px-5 py-4">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-[var(--text-muted)]" />
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Autonomous Cycle Journal
            </h2>
          </div>
          <span className="font-mono text-xs text-[var(--text-muted)]">
            Last {runs.length} runs
          </span>
        </div>

        <div className="divide-y divide-[var(--border-hairline)]">
          {runs.map((run) => {
            const isOpen = expandedRun === run.id;
            const ok = run.status === "COMPLETED";
            return (
              <div key={run.id} className="px-5 py-3.5">
                <button
                  type="button"
                  onClick={() => setExpandedRun(isOpen ? null : run.id)}
                  className="flex w-full items-center justify-between gap-3 text-left"
                >
                  <div className="flex flex-wrap items-center gap-2.5">
                    {ok ? (
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                    ) : (
                      <XCircle className="h-4 w-4 shrink-0 text-red-500" />
                    )}
                    <span className="font-mono text-xs font-semibold text-[var(--text-primary)]">
                      #{run.id}
                    </span>
                    <span className="rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-1.5 py-0.5 font-mono text-[10px] font-medium text-[var(--text-secondary)]">
                      {run.run_mode}
                    </span>
                    <span className="text-xs text-[var(--text-muted)]">{run.trigger_source}</span>
                    {run.model_used && run.model_used !== "none" && (
                      <span className="hidden items-center gap-1 font-mono text-[11px] text-[var(--text-muted)] sm:inline-flex">
                        <Cpu className="h-3 w-3" />
                        {formatModelDisplay(run.model_used)}
                      </span>
                    )}
                  </div>

                  <div className="flex items-center gap-3 font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                    {run.cost_usd > 0 && (
                      <span className="hidden sm:inline">
                        {formatCurrency(run.cost_usd, "USD", 2)}
                      </span>
                    )}
                    <span>{formatUtcShort(run.started_at)}</span>
                    {isOpen ? (
                      <ChevronUp className="h-4 w-4" />
                    ) : (
                      <ChevronDown className="h-4 w-4" />
                    )}
                  </div>
                </button>

                {isOpen && (
                  <div className="mt-3 ml-6.5 space-y-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/60 p-3.5 text-xs">
                    <p className="leading-relaxed text-[var(--text-secondary)]">
                      {run.summary_markdown ? (
                        <RichInlineText text={run.summary_markdown} />
                      ) : (
                        "No narrative summary recorded for this cycle."
                      )}
                    </p>
                    {(run.input_tokens > 0 || run.output_tokens > 0) && (
                      <div className="flex flex-wrap gap-4 border-t border-[var(--border-hairline)] pt-2 font-mono text-[11px] tabular-nums text-[var(--text-muted)]">
                        <span>In: {run.input_tokens.toLocaleString()} tok</span>
                        <span>Out: {run.output_tokens.toLocaleString()} tok</span>
                        <span>Est. Cost: {formatCurrency(run.cost_usd, "USD", 4)}</span>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Institutional Episodic Memory */}
      <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-[var(--text-muted)]" />
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Episodic Institutional Memory
            </h2>
          </div>
          <span className="font-mono text-xs text-[var(--text-muted)]">
            Hybrid FTS5 + Gemini Embedding 2
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {memories.map((mem) => (
            <div
              key={mem.id}
              className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/40 p-4"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px] font-medium uppercase text-[var(--text-secondary)]">
                  {mem.memory_type}
                </span>
                <span className="font-mono text-[10px] text-[var(--text-muted)]">
                  {formatDateShort(mem.created_at)}
                </span>
              </div>
              <h3 className="mt-2 text-xs font-semibold text-[var(--text-primary)]">{mem.title}</h3>
              <p className="mt-1 line-clamp-4 text-xs leading-relaxed text-[var(--text-secondary)]">
                <RichInlineText text={mem.summary} />
              </p>
              {parseTickers(mem.related_tickers).length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {parseTickers(mem.related_tickers).map((t) => (
                    <span
                      key={t}
                      className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-secondary)]"
                    >
                      {t}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
