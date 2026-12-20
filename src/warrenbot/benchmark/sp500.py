"""S&P 500 Total Return shadow benchmark, cash-flow invariant TWR NAV, and risk metrics."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

import numpy as np
import yfinance as yf
from pydantic import BaseModel

from warrenbot.broker.client import Trading212Client
from warrenbot.broker.models import UnifiedAccountSnapshot
from warrenbot.config import AppConfig
from warrenbot.db.repository import NavSnapshotRecord, StateRepository


class BenchmarkMarketQuotes(BaseModel):
    sp500_tr_usd: float
    eur_usd_rate: float = 1.08
    gbp_usd_rate: float = 1.27
    source_ticker: str = "^SP500TR"

    def convert_usd_to_account_ccy(self, usd_amount: float, account_ccy: str) -> float:
        ccy = account_ccy.upper()
        if ccy == "USD":
            return usd_amount
        if ccy == "EUR":
            return usd_amount / max(self.eur_usd_rate, 1e-6)
        if ccy in {"GBP", "GBX"}:
            val_gbp = usd_amount / max(self.gbp_usd_rate, 1e-6)
            return val_gbp * 100.0 if ccy == "GBX" else val_gbp
        return usd_amount / max(self.eur_usd_rate, 1e-6)

    def convert_account_ccy_to_usd(self, ccy_amount: float, account_ccy: str) -> float:
        ccy = account_ccy.upper()
        if ccy == "USD":
            return ccy_amount
        if ccy == "EUR":
            return ccy_amount * self.eur_usd_rate
        if ccy == "GBP":
            return ccy_amount * self.gbp_usd_rate
        return ccy_amount * self.eur_usd_rate


class PerformanceAnalytics(BaseModel):
    inception_date: str = ""
    latest_date: str = ""
    days_tracked: int = 0
    account_ccy: str = "EUR"
    total_nav: float = 0.0
    free_cash: float = 0.0
    cash_weight_pct: float = 0.0
    bot_unit_nav: float = 100.0
    sp500_unit_nav: float = 100.0
    bot_cumulative_return_pct: float = 0.0
    sp500_cumulative_return_pct: float = 0.0
    cumulative_alpha_pct: float = 0.0
    rolling_30d_alpha_pct: float | None = None
    rolling_90d_alpha_pct: float | None = None
    bot_sharpe: float | None = None
    sp500_sharpe: float | None = None
    bot_sortino: float | None = None
    beta_vs_sp500: float | None = None
    information_ratio: float | None = None
    bot_max_drawdown_pct: float = 0.0
    sp500_max_drawdown_pct: float = 0.0
    avg_cash_weight_pct: float = 0.0
    today_bot_return_pct: float = 0.0


def _latest_close_yf(symbol: str) -> float | None:
    try:
        tkr = yf.Ticker(symbol)
        hist = tkr.history(period="5d", auto_adjust=True)
        if hist is not None and not hist.empty and "Close" in hist:
            val = float(hist["Close"].dropna().iloc[-1])
            if val > 0 and math.isfinite(val):
                return val
        fast = getattr(tkr, "fast_info", None)
        if fast and getattr(fast, "last_price", None):
            val = float(fast.last_price)
            if val > 0 and math.isfinite(val):
                return val
    except Exception:
        return None
    return None


def fetch_benchmark_quotes(config: AppConfig) -> BenchmarkMarketQuotes:
    """Fetch S&P 500 Total Return (`^SP500TR`, fallback `SPY`) and FX rates."""
    tr_sym = config.strategy.benchmark_yf_total_return_ticker
    sp_usd = _latest_close_yf(tr_sym)
    used_sym = tr_sym
    if sp_usd is None:
        used_sym = config.strategy.benchmark_yf_etf_ticker
        sp_usd = _latest_close_yf(used_sym)
    if sp_usd is None:
        raise RuntimeError(
            f"Unable to fetch S&P 500 benchmark price for {tr_sym} or {used_sym}"
        )

    eur_usd = _latest_close_yf("EURUSD=X") or 1.08
    gbp_usd = _latest_close_yf("GBPUSD=X") or 1.27
    return BenchmarkMarketQuotes(
        sp500_tr_usd=sp_usd,
        eur_usd_rate=eur_usd,
        gbp_usd_rate=gbp_usd,
        source_ticker=used_sym,
    )


def _max_drawdown_pct(nav_series: np.ndarray) -> float:
    if len(nav_series) < 2:
        return 0.0
    peaks = np.maximum.accumulate(nav_series)
    drawdowns = (nav_series - peaks) / np.maximum(peaks, 1e-9)
    return round(float(np.min(drawdowns) * 100.0), 3)


def compute_performance_analytics(
    snapshots: list[NavSnapshotRecord], risk_free_annual: float = 0.035
) -> PerformanceAnalytics:
    """Compute rigorous TWR return, Alpha, Sharpe, Sortino, Beta, Information Ratio, and Drawdown."""
    if not snapshots:
        return PerformanceAnalytics()

    latest = snapshots[-1]
    first = snapshots[0]
    bot_navs = np.asarray([s.bot_unit_nav for s in snapshots], dtype=np.float64)
    sp_navs = np.asarray([s.sp500_unit_nav for s in snapshots], dtype=np.float64)
    cash_weights = np.asarray(
        [(s.free_cash / s.total_nav * 100.0) if s.total_nav > 0 else 0.0 for s in snapshots],
        dtype=np.float64,
    )

    bot_cum = (latest.bot_unit_nav / max(first.bot_unit_nav, 1e-9) - 1.0) * 100.0
    sp_cum = (latest.sp500_unit_nav / max(first.sp500_unit_nav, 1e-9) - 1.0) * 100.0
    alpha_cum = bot_cum - sp_cum

    today_ret = 0.0
    if len(bot_navs) >= 2 and bot_navs[-2] > 0:
        today_ret = float((bot_navs[-1] / bot_navs[-2] - 1.0) * 100.0)

    def _window_alpha(window: int) -> float | None:
        if len(snapshots) <= window:
            return None
        b_ret = (bot_navs[-1] / max(bot_navs[-1 - window], 1e-9) - 1.0) * 100.0
        s_ret = (sp_navs[-1] / max(sp_navs[-1 - window], 1e-9) - 1.0) * 100.0
        return round(float(b_ret - s_ret), 3)

    bot_sharpe: float | None = None
    sp_sharpe: float | None = None
    bot_sortino: float | None = None
    beta: float | None = None
    info_ratio: float | None = None

    if len(bot_navs) >= 5:
        bot_rets = np.diff(bot_navs) / np.maximum(bot_navs[:-1], 1e-9)
        sp_rets = np.diff(sp_navs) / np.maximum(sp_navs[:-1], 1e-9)
        rf_daily = risk_free_annual / 252.0

        bot_std = float(np.std(bot_rets, ddof=1))
        if bot_std > 1e-9:
            bot_sharpe = round(float((np.mean(bot_rets) - rf_daily) / bot_std * math.sqrt(252.0)), 3)

        sp_std = float(np.std(sp_rets, ddof=1))
        if sp_std > 1e-9:
            sp_sharpe = round(float((np.mean(sp_rets) - rf_daily) / sp_std * math.sqrt(252.0)), 3)

        downside = bot_rets[bot_rets < rf_daily] - rf_daily
        if len(downside) >= 2:
            down_std = float(np.sqrt(np.mean(downside**2)))
            if down_std > 1e-9:
                bot_sortino = round(
                    float((np.mean(bot_rets) - rf_daily) / down_std * math.sqrt(252.0)), 3
                )

        sp_var = float(np.var(sp_rets, ddof=1))
        if sp_var > 1e-12:
            cov = float(np.cov(bot_rets, sp_rets, ddof=1)[0, 1])
            beta = round(cov / sp_var, 3)

        active_rets = bot_rets - sp_rets
        tracking_err = float(np.std(active_rets, ddof=1))
        if tracking_err > 1e-9:
            info_ratio = round(
                float(np.mean(active_rets) / tracking_err * math.sqrt(252.0)), 3
            )

    cash_wt = (latest.free_cash / latest.total_nav * 100.0) if latest.total_nav > 0 else 0.0
    return PerformanceAnalytics(
        inception_date=first.snapshot_date,
        latest_date=latest.snapshot_date,
        days_tracked=len(snapshots),
        account_ccy=latest.account_ccy,
        total_nav=round(latest.total_nav, 2),
        free_cash=round(latest.free_cash, 2),
        cash_weight_pct=round(cash_wt, 2),
        bot_unit_nav=round(latest.bot_unit_nav, 4),
        sp500_unit_nav=round(latest.sp500_unit_nav, 4),
        bot_cumulative_return_pct=round(bot_cum, 3),
        sp500_cumulative_return_pct=round(sp_cum, 3),
        cumulative_alpha_pct=round(alpha_cum, 3),
        rolling_30d_alpha_pct=_window_alpha(21),
        rolling_90d_alpha_pct=_window_alpha(63),
        bot_sharpe=bot_sharpe,
        sp500_sharpe=sp_sharpe,
        bot_sortino=bot_sortino,
        beta_vs_sp500=beta,
        information_ratio=info_ratio,
        bot_max_drawdown_pct=_max_drawdown_pct(bot_navs),
        sp500_max_drawdown_pct=_max_drawdown_pct(sp_navs),
        avg_cash_weight_pct=round(float(np.mean(cash_weights)), 2),
        today_bot_return_pct=round(today_ret, 3),
    )


class ShadowSP500Engine:
    """Maintains cash-flow-matched Shadow S&P 500 Total Return portfolio and TWR snapshots."""

    def __init__(self, repo: StateRepository, config: AppConfig) -> None:
        self.repo = repo
        self.config = config

    async def sync_broker_cash_flows_and_dividends(self, client: Trading212Client) -> None:
        """Ingest external DEPOSIT/WITHDRAW transactions and dividend payouts from Trading 212."""
        try:
            txns = await client.get_transactions(limit=50, max_pages=2)
            for tx in txns:
                tx_type = (tx.type or "").upper()
                if tx_type in {"DEPOSIT", "WITHDRAW"}:
                    self.repo.record_cash_flow(
                        reference=tx.reference,
                        flow_type=tx_type,
                        amount_account_ccy=abs(float(tx.amount)),
                        occurred_at=tx.dateTime.astimezone(UTC).isoformat(),
                    )
        except Exception:
            pass

        try:
            divs = await client.get_dividends(limit=50, max_pages=2)
            for d in divs:
                self.repo.record_dividend(
                    reference=d.reference,
                    t212_ticker=d.ticker,
                    amount_account_ccy=float(d.amount),
                    paid_on=d.paidOn.astimezone(UTC).isoformat(),
                    quantity=d.quantity,
                    raw=d.model_dump(mode="json"),
                )
        except Exception:
            pass

    def record_snapshot(
        self,
        account: UnifiedAccountSnapshot,
        quotes: BenchmarkMarketQuotes,
        snapshot_date: str | None = None,
    ) -> NavSnapshotRecord:
        """Compute and persist today's unitized Bot NAV & Shadow S&P 500 NAV."""
        now_utc = datetime.now(UTC)
        date_str = snapshot_date or now_utc.strftime("%Y-%m-%d")
        ccy = account.currency or self.config.broker.account_currency
        sp500_price_ccy = quotes.convert_usd_to_account_ccy(quotes.sp500_tr_usd, ccy)
        if sp500_price_ccy <= 0:
            raise ValueError(f"Invalid S&P 500 price in {ccy}: {sp500_price_ccy}")

        all_snaps = self.repo.list_nav_snapshots(limit=5000)
        prior_snaps = [s for s in all_snaps if s.snapshot_date < date_str]
        net_flow_today = self.repo.get_cash_flows_for_date(date_str)

        pos_dump: list[dict[str, Any]] = [
            {
                "ticker": p.ticker,
                "quantity": p.quantity,
                "averagePrice": p.averagePrice,
                "currentPrice": p.currentPrice,
                "ppl": p.ppl,
            }
            for p in account.positions
        ]

        if not prior_snaps:
            # Day-0 Inception anchor (or re-snapshot on inception day)
            same_day = next((s for s in all_snaps if s.snapshot_date == date_str), None)
            if same_day is None:
                seed_ts = (
                    now_utc.isoformat()
                    if date_str == now_utc.strftime("%Y-%m-%d")
                    else f"{date_str}T00:00:00+00:00"
                )
                self.repo.record_cash_flow(
                    reference=f"INITIAL_SEED_{date_str}",
                    flow_type="INITIAL_SEED",
                    amount_account_ccy=account.total_equity,
                    occurred_at=seed_ts,
                )
                bot_unit_nav = 100.0
                sp500_unit_nav = 100.0
                shadow_units = (
                    account.total_equity / sp500_price_ccy if account.total_equity > 0 else 0.0
                )
                shadow_val = account.total_equity
            else:
                # Re-evaluating later on Day 0: preserve initial Day-0 baseline
                init_sp_price = same_day.sp500_tr_price_ccy / max(same_day.sp500_unit_nav / 100.0, 1e-9)
                init_nav = same_day.total_nav / max(same_day.bot_unit_nav / 100.0, 1e-9)
                bot_unit_nav = (
                    100.0 * ((account.total_equity - net_flow_today) / init_nav)
                    if init_nav > 0
                    else 100.0
                )
                sp500_unit_nav = 100.0 * (sp500_price_ccy / init_sp_price)
                shadow_units = same_day.sp500_shadow_units
                shadow_val = shadow_units * sp500_price_ccy
        else:
            prev = prior_snaps[-1]
            if prev.total_nav > 0:
                daily_bot_factor = (account.total_equity - net_flow_today) / prev.total_nav
                daily_bot_factor = max(0.0, daily_bot_factor)
            else:
                daily_bot_factor = 1.0
            bot_unit_nav = prev.bot_unit_nav * daily_bot_factor

            daily_sp_factor = sp500_price_ccy / max(prev.sp500_tr_price_ccy, 1e-9)
            sp500_unit_nav = prev.sp500_unit_nav * daily_sp_factor

            flow_units = net_flow_today / sp500_price_ccy
            shadow_units = max(0.0, prev.sp500_shadow_units + flow_units)
            shadow_val = shadow_units * sp500_price_ccy

        alpha_pct = (bot_unit_nav - sp500_unit_nav)
        record = NavSnapshotRecord(
            snapshot_date=date_str,
            captured_at=now_utc.isoformat(),
            account_ccy=ccy,
            free_cash=round(account.free_cash, 4),
            invested_cost=round(account.invested_cost, 4),
            positions_market_value=round(account.positions_market_value, 4),
            total_nav=round(account.total_equity, 4),
            net_external_flow_today=round(net_flow_today, 4),
            bot_unit_nav=round(bot_unit_nav, 6),
            sp500_tr_price_ccy=round(sp500_price_ccy, 6),
            sp500_shadow_units=round(shadow_units, 8),
            sp500_shadow_value=round(shadow_val, 4),
            sp500_unit_nav=round(sp500_unit_nav, 6),
            cumulative_alpha_pct=round(alpha_pct, 4),
            eur_usd_rate=round(quotes.eur_usd_rate, 6),
            positions=pos_dump,
        )
        self.repo.upsert_nav_snapshot(record)
        return record
