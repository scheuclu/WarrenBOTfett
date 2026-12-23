import { z } from "zod";

/**
 * Shape of `dashboard/data/dashboard.json`, written by
 * `src/warrenbot/reporting/dashboard_export.py`. Enum-like fields stay plain
 * strings so a new status in the bot never takes the site down.
 */
const nullableNumber = z.number().nullable().default(null);

const analytics = z.object({
  inception_date: z.string(),
  latest_date: z.string(),
  days_tracked: z.number(),
  account_ccy: z.string(),
  total_nav: z.number(),
  free_cash: z.number(),
  cash_weight_pct: z.number(),
  bot_cumulative_return_pct: z.number(),
  sp500_cumulative_return_pct: z.number(),
  cumulative_alpha_pct: z.number(),
  bot_sharpe: nullableNumber,
  beta_vs_sp500: nullableNumber,
  bot_max_drawdown_pct: nullableNumber,
  sp500_max_drawdown_pct: nullableNumber,
});

const equityPoint = z.object({
  date: z.string(),
  bot_unit_nav: z.number(),
  sp500_unit_nav: z.number(),
  alpha_pct: z.number(),
  total_nav: z.number(),
});

const position = z.object({
  ticker: z.string(),
  short_name: z.string(),
  yf_symbol: z.string(),
  name: z.string(),
  currency: z.string(),
  category: z.string(),
  quantity: z.number(),
  averagePrice: z.number(),
  currentPrice: z.number(),
  market_value_ccy: z.number(),
  ppl: z.number(),
  pnl_pct: z.number(),
  weight_pct: z.number(),
});

const strategicPlan = z.object({
  period_label: z.string(),
  macro_regime_view: z.string(),
  target_cash_buffer_pct: z.number(),
  sector_tilts: z.record(z.string(), z.string()),
  active_rules_summary: z.string(),
  updated_at: z.string(),
});

const thesis = z.object({
  id: z.number(),
  t212_ticker: z.string(),
  yf_symbol: z.string(),
  company_name: z.string(),
  sector: z.string(),
  status: z.string(),
  conviction: z.number(),
  target_weight_pct: z.number(),
  entry_price_target: nullableNumber,
  fair_value_estimate: nullableNumber,
  currency: z.string(),
  time_horizon_months: z.number().nullable().default(null),
  bull_case: z.string(),
  bear_case: z.string(),
  catalysts: z.array(z.string()),
  invalidation_rules: z.string(),
  red_team_verdict: z.string().nullable().default(""),
  updated_at: z.string(),
});

const researchTask = z.object({
  id: z.number(),
  title: z.string(),
  status: z.string(),
  priority: z.number(),
  related_tickers: z.array(z.string()),
  checklist: z.array(z.string()),
  findings_markdown: z.string(),
  updated_at: z.string(),
});

const wakeup = z.object({
  id: z.number(),
  created_by_run_id: nullableNumber,
  wake_at_utc: z.string(),
  run_mode: z.string(),
  objective: z.string(),
  context_tickers: z.array(z.string()),
  status: z.string(),
});

/** A session the bot's scheduler starts every week, on top of the alarms the bot sets itself. */
const regularSession = z.object({
  trigger_source: z.string(),
  run_mode: z.string(),
  /** 0 is Monday. */
  weekdays: z.array(z.number()),
  time_utc: z.string(),
});

const alert = z.object({
  id: z.number(),
  created_by_run_id: nullableNumber,
  yf_symbol: z.string(),
  metric: z.string(),
  operator: z.string(),
  threshold: z.number(),
  objective: z.string(),
  expires_at_utc: z.string().nullable().default(null),
});

const run = z.object({
  id: z.number(),
  run_mode: z.string(),
  trigger_source: z.string(),
  status: z.string(),
  model_used: z.string().nullable().default(""),
  input_tokens: z.number(),
  output_tokens: z.number(),
  cost_usd: z.number(),
  summary_markdown: z.string().nullable().default(""),
  started_at: z.string(),
  finished_at: z.string().nullable(),
});

const order = z.object({
  id: z.number(),
  t212_ticker: z.string(),
  side: z.string(),
  order_type: z.string(),
  requested_notional_ccy: z.number(),
  quantity: z.number(),
  limit_price: nullableNumber,
  status: z.string(),
  reasoning: z.string(),
  created_at: z.string(),
});

const memory = z.object({
  id: z.number(),
  run_id: nullableNumber,
  memory_type: z.string(),
  related_tickers: z.string().nullable().default(""),
  title: z.string(),
  summary: z.string(),
  created_at: z.string(),
});

/** Daily closes, oldest first. `dates[i]` belongs to `closes[i]`. */
const priceSeries = z.object({ dates: z.array(z.string()), closes: z.array(z.number()) });

export const dashboardSchema = z.object({
  generated_at_utc: z.string(),
  broker_environment: z.string(),
  primary_model: z.string(),
  analytics,
  equity_curve: z.array(equityPoint).min(1),
  latest_positions: z.array(position),
  /** Missing in files exported before the bot started recording prices. */
  price_history: z.record(z.string(), priceSeries).default({}),
  strategic_plan: strategicPlan.nullable(),
  theses: z.array(thesis),
  research_tasks: z.array(researchTask),
  upcoming_wakeups: z.array(wakeup),
  /** Missing in files exported before the bot started publishing its schedule. */
  regular_sessions: z.array(regularSession).default([]),
  armed_alerts: z.array(alert),
  recent_runs: z.array(run),
  recent_orders: z.array(order),
  episodic_memories: z.array(memory),
});

export type Dashboard = z.infer<typeof dashboardSchema>;
export type Position = z.infer<typeof position>;
export type PriceSeries = z.infer<typeof priceSeries>;
export type Thesis = z.infer<typeof thesis>;
export type Run = z.infer<typeof run>;
export type Order = z.infer<typeof order>;
export type Wakeup = z.infer<typeof wakeup>;
export type RegularSession = z.infer<typeof regularSession>;
export type Alert = z.infer<typeof alert>;
export type EquityPoint = z.infer<typeof equityPoint>;
