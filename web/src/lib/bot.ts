import { money, quantity } from "./format.ts";
import type { Alert, Dashboard, Order, Position, Run, Thesis, Wakeup } from "./schema";

export const slug = (symbol: string) => symbol.toLowerCase();

export const STATUS: Record<string, string> = {
  HOLDING: "Holding",
  TRIMMING: "Trimming",
  APPROVED: "Cleared to buy",
  WATCHING: "Watching",
  EXITED: "Sold",
  INVALIDATED: "Ruled out",
};
const STATUS_ORDER = Object.keys(STATUS);

export const statusLabel = (status: string) => STATUS[status] ?? status.toLowerCase();

export function sortTheses(theses: Thesis[]): Thesis[] {
  const rank = (thesis: Thesis) => {
    const index = STATUS_ORDER.indexOf(thesis.status);
    return index === -1 ? STATUS_ORDER.length : index;
  };
  return theses.toSorted((a, b) => rank(a) - rank(b) || b.conviction - a.conviction || a.id - b.id);
}

type HasStatus = Pick<Thesis, "status">;
export const isOwned = (thesis: HasStatus) => thesis.status === "HOLDING" || thesis.status === "TRIMMING";
export const isOut = (thesis: HasStatus) => thesis.status === "INVALIDATED" || thesis.status === "EXITED";

/** How far fair value sits above the price the bot is willing to pay, in %. */
export function upside(thesis: Thesis): number | null {
  if (!thesis.entry_price_target || !thesis.fair_value_estimate) return null;
  return (thesis.fair_value_estimate / thesis.entry_price_target - 1) * 100;
}

const MODES: Record<string, string> = {
  MARKET_SESSION: "Market session",
  TACTICAL_CHECK: "Tactical check",
  DEEP_RESEARCH: "Deep research",
  SNAPSHOT_ONLY: "Valuation",
};
export const modeLabel = (mode: string) => MODES[mode] ?? mode.toLowerCase().replaceAll("_", " ");

export const isSnapshot = (run: Run) => run.run_mode === "SNAPSHOT_ONLY";
/** A run where the model actually sat down and thought. */
export const isSession = (run: Run) => run.status === "COMPLETED" && !isSnapshot(run);

const NOT_PLACED = new Set(["FAILED", "REJECTED", "CANCELLED", "DRY_RUN", "SKIPPED_DUPLICATE_IDEMPOTENCY"]);
export const wasPlaced = (order: Order) => !NOT_PLACED.has(order.status);
export const hasFailed = (order: Order) => order.status === "FAILED" || order.status === "REJECTED";

/** "Bought", or "Tried to buy" if it never went through. */
export function tradeVerb(order: Order): string {
  if (wasPlaced(order)) return order.side === "BUY" ? "Bought" : "Sold";
  return order.side === "BUY" ? "Tried to buy" : "Tried to sell";
}

/** The export has no run id on orders, so match on the run's time window. */
export function ordersInRun(run: Run, orders: Order[]): Order[] {
  const start = Date.parse(run.started_at);
  const end = run.finished_at ? Date.parse(run.finished_at) : Number.POSITIVE_INFINITY;
  return orders.filter((order) => {
    const at = Date.parse(order.created_at);
    return at >= start && at <= end;
  });
}

export function runForOrder(order: Order, runs: Run[]): Run | undefined {
  return runs.find((run) => !isSnapshot(run) && ordersInRun(run, [order]).length === 1);
}

export function findThesis(theses: Thesis[], param: string): Thesis | undefined {
  const wanted = decodeURIComponent(param).toLowerCase();
  return theses.find((thesis) => slug(thesis.yf_symbol) === wanted);
}

export function findSession(runs: Run[], param: string): Run | undefined {
  return runs.find((run) => isSession(run) && String(run.id) === param);
}

/** "iShares Core S&P 500 UCITS ETF USD (Acc)" -> "iShares Core S&P 500". */
export function shortName(name: string): string {
  return name.replace(/\s+(UCITS\b.*|ETF\b.*|\((Acc|Dist)\).*)$/i, "");
}

/** The data only names what the bot holds or has written about, and a fund it has sold is neither. */
const FUND_NAMES: Record<string, string> = {
  SXR8d_EQ: "iShares Core S&P 500",
  DBXTd_EQ: "Xtrackers EUR Overnight",
};

export function isCashLike(position: Pick<Position, "category">): boolean {
  return position.category === "Cash-Like Fund";
}

export function companyName(ticker: string, data: Pick<Dashboard, "theses" | "latest_positions">): string {
  const name =
    FUND_NAMES[ticker] ??
    data.theses.find((thesis) => thesis.t212_ticker === ticker)?.company_name ??
    data.latest_positions.find((position) => position.ticker === ticker)?.name;
  // Trading 212 marks the exchange with a trailing lowercase letter, as in "SXR8d_EQ".
  return name ? shortName(name) : ticker.split("_")[0].replace(/[a-z]$/, "");
}

export function runTitle(run: Run, orders: Order[], data: Pick<Dashboard, "theses" | "latest_positions">): string {
  if (run.status === "FAILED") return `${modeLabel(run.run_mode)} failed`;
  if (run.status === "RUNNING") return `${modeLabel(run.run_mode)} in progress`;
  if (isSnapshot(run)) return "Valuation";
  const own = ordersInRun(run, orders);
  const placed = own.filter(wasPlaced);
  if (placed.length > 0) {
    const verbs = placed.map(
      (order, i) =>
        `${i === 0 ? (order.side === "BUY" ? "Bought" : "Sold") : order.side === "BUY" ? "bought" : "sold"} ${companyName(order.t212_ticker, data)}`,
    );
    if (verbs.length === 1) return verbs[0];
    if (verbs.length > 3) return `Placed ${verbs.length} trades`;
    return `${verbs.slice(0, -1).join(", ")} and ${verbs[verbs.length - 1]}`;
  }
  const failed = own.filter(hasFailed);
  if (failed.length === 1) return `${tradeVerb(failed[0])} ${companyName(failed[0].t212_ticker, data)}, but the order failed`;
  if (failed.length > 1) return `Tried ${failed.length} trades, but the orders failed`;
  if (run.run_mode === "DEEP_RESEARCH") return "Went deep on research";
  if (run.run_mode === "TACTICAL_CHECK") return "Checked in, made no trades";
  return "Held still, made no trades";
}

export type DiaryDay = {
  date: string;
  sessions: Run[];
  /** Price checks: the bot only recorded what the portfolio is worth. */
  checks: Run[];
  failures: Run[];
};

/** Runs by UTC day, newest first throughout. */
export function diary(runs: Run[]): DiaryDay[] {
  const days = new Map<string, DiaryDay>();
  for (const run of runs.toSorted((a, b) => b.id - a.id)) {
    const date = run.started_at.slice(0, 10);
    const entry = days.get(date) ?? { date, sessions: [], checks: [], failures: [] };
    days.set(date, entry);
    if (run.status === "FAILED") entry.failures.push(run);
    else if (isSnapshot(run)) entry.checks.push(run);
    else if (isSession(run)) entry.sessions.push(run);
  }
  return [...days.values()];
}

function mentions(text: string, symbol: string): boolean {
  return new RegExp(`(^|[^A-Za-z0-9])${symbol.replace(/[^A-Za-z0-9]/g, "\\$&")}([^A-Za-z0-9]|$)`).test(text);
}

/** The studied companies a session wrote about. */
export function companiesIn(run: Run, theses: Thesis[]): Thesis[] {
  return theses.filter((thesis) => mentions(run.summary_markdown ?? "", thesis.yf_symbol));
}

export type CompanyFile = {
  position?: Position;
  orders: Order[];
  alerts: Alert[];
  wakeups: Wakeup[];
  sessions: Run[];
};

export function companyFile(thesis: Thesis, data: Dashboard): CompanyFile {
  const symbol = thesis.yf_symbol;
  return {
    position: data.latest_positions.find((position) => position.ticker === thesis.t212_ticker),
    orders: data.recent_orders.filter((order) => order.t212_ticker === thesis.t212_ticker),
    alerts: data.armed_alerts.filter((alert) => alert.yf_symbol === symbol),
    wakeups: data.upcoming_wakeups.filter((wakeup) => mentions(wakeup.objective, symbol)),
    sessions: data.recent_runs.filter((run) => isSession(run) && mentions(run.summary_markdown ?? "", symbol)),
  };
}

export type Chapter = { key: string; at: string; title: string; text: string; run?: Run; order?: Order };

/** What has happened with a company, newest first. A trade stands in for the session that made it. */
export function chapters(file: CompanyFile, data: Dashboard): Chapter[] {
  const trades = file.orders.map((order): Chapter => ({
    key: `o${order.id}`,
    at: order.created_at,
    title: `${tradeVerb(order)} ${quantity(order.quantity)} shares for ${money(order.requested_notional_ccy, data.analytics.account_ccy)}`,
    text: order.reasoning,
    run: runForOrder(order, data.recent_runs),
    order,
  }));
  const traded = new Set(trades.map((trade) => trade.run?.id));
  const sessions = file.sessions
    .filter((run) => !traded.has(run.id))
    .map((run): Chapter => ({
      key: `r${run.id}`,
      at: run.started_at,
      title: runTitle(run, data.recent_orders, data),
      text: run.summary_markdown ?? "",
      run,
    }));
  return [...trades, ...sessions].toSorted((a, b) => Date.parse(b.at) - Date.parse(a.at));
}
