export interface PortfolioTotals {
  invested_market_value_ccy: number;
  total_unrealized_pnl_ccy: number;
  position_count: number;
}

export interface PerformanceAnalytics {
  inception_date: string | null;
  latest_date: string | null;
  days_tracked: number;
  account_ccy: string;
  total_nav: number;
  free_cash: number;
  cash_weight_pct: number;
  bot_unit_nav: number;
  sp500_unit_nav: number;
  bot_cumulative_return_pct: number;
  sp500_cumulative_return_pct: number;
  cumulative_alpha_pct: number;
  rolling_30d_alpha_pct: number | null;
  rolling_90d_alpha_pct: number | null;
  bot_sharpe: number | null;
  sp500_sharpe: number | null;
  bot_sortino: number | null;
  beta_vs_sp500: number | null;
  information_ratio: number | null;
  bot_max_drawdown_pct: number;
  sp500_max_drawdown_pct: number;
  avg_cash_weight_pct: number;
  today_bot_return_pct: number;
}

export interface EquityCurvePoint {
  date: string;
  bot_unit_nav: number;
  sp500_unit_nav: number;
  alpha_pct: number;
  total_nav: number;
  free_cash: number;
}

export interface HoldingPosition {
  ticker: string;
  short_name: string;
  yf_symbol: string;
  name: string;
  instrument_type: string;
  currency: string;
  category: string;
  quantity: number;
  averagePrice: number;
  currentPrice: number;
  market_value_ccy: number;
  cost_basis_ccy: number;
  ppl: number;
  pnl_pct: number;
  weight_pct: number;
}

export interface StrategicPlan {
  id: number;
  period_label: string;
  macro_regime_view: string;
  target_cash_buffer_pct: number;
  sector_tilts: Record<string, string>;
  active_rules_summary: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface InvestmentThesis {
  id: number;
  t212_ticker: string;
  yf_symbol: string;
  company_name: string;
  sector: string;
  status: "WATCHING" | "APPROVED" | "HOLDING" | "TRIMMING" | "EXITED" | "INVALIDATED" | string;
  conviction: number;
  target_weight_pct: number;
  entry_price_target: number | null;
  fair_value_estimate: number | null;
  currency: string;
  time_horizon_months: number;
  bull_case: string;
  bear_case: string;
  catalysts: string[];
  invalidation_rules: string;
  red_team_verdict: string;
  next_review_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResearchTask {
  id: number;
  title: string;
  category: string;
  status: string;
  priority: number;
  related_tickers: string[];
  checklist: string[];
  findings_markdown: string;
  due_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ScheduledWakeup {
  id: number;
  created_by_run_id: number | null;
  wake_at_utc: string;
  run_mode: string;
  priority: number;
  objective: string;
  context_tickers: string[];
  status: string;
  dispatched_at: string | null;
  created_at: string;
}

export interface ConditionalAlert {
  id: number;
  created_by_run_id: number | null;
  yf_symbol: string;
  metric: string;
  operator: string;
  threshold: number;
  run_mode: string;
  objective: string;
  status: string;
  expires_at_utc: string;
  last_checked_value: number | null;
  last_checked_at: string | null;
  triggered_at: string | null;
  created_at: string;
}

export interface AgentRunRecord {
  id: number;
  run_uid: string;
  run_mode: string;
  trigger_source: string;
  status: string;
  model_used: string;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  summary_markdown: string;
  started_at: string;
  finished_at: string | null;
}

export interface OrderRecord {
  id: number;
  t212_ticker: string;
  side: "BUY" | "SELL" | string;
  order_type: string;
  requested_notional_ccy: number;
  quantity: number;
  limit_price: number | null;
  status: string;
  reasoning: string;
  created_at: string;
}

export interface EpisodicMemory {
  id: number;
  run_id: number | null;
  memory_type: string;
  related_tickers: string[] | string;
  title: string;
  summary: string;
  importance_score: number;
  created_at: string;
  score: number;
}

export interface DashboardBundle {
  generated_at_utc: string;
  version: string;
  broker_environment: string;
  reserve_mode: string;
  primary_model: string;
  portfolio_totals: PortfolioTotals;
  analytics: PerformanceAnalytics;
  equity_curve: EquityCurvePoint[];
  latest_positions: HoldingPosition[];
  strategic_plan: StrategicPlan | null;
  theses: InvestmentThesis[];
  research_tasks: ResearchTask[];
  upcoming_wakeups: ScheduledWakeup[];
  armed_alerts: ConditionalAlert[];
  recent_runs: AgentRunRecord[];
  recent_orders: OrderRecord[];
  episodic_memories: EpisodicMemory[];
}
