"""Un-bypassable deterministic Python risk gatekeeper and notional-to-share sizer."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from warrenbot.benchmark.sp500 import BenchmarkMarketQuotes
from warrenbot.broker.models import Position, UnifiedAccountSnapshot
from warrenbot.broker.universe import InstrumentInfo, UniverseManager
from warrenbot.config import AppConfig
from warrenbot.db.repository import StateRepository


class TradeIntent(BaseModel):
    """High-level portfolio trade intention proposed by the LLM Portfolio Manager."""

    ticker: str = Field(
        description="Trading 212 ticker (e.g. 'MSFT_US_EQ') or Yahoo symbol (e.g. 'MSFT')."
    )
    action: Literal["SET_TARGET_WEIGHT", "EXIT_POSITION", "BUY_NOTIONAL", "SELL_NOTIONAL"] = (
        "SET_TARGET_WEIGHT"
    )
    target_weight_pct: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Desired portfolio weight % of Total NAV when action == 'SET_TARGET_WEIGHT'.",
    )
    notional_account_ccy: float | None = Field(
        default=None,
        ge=0.0,
        description="Order value in account base currency when action is BUY_NOTIONAL or SELL_NOTIONAL.",
    )
    order_type: Literal["MARKET", "LIMIT"] = "MARKET"
    limit_price: float | None = Field(
        default=None,
        gt=0.0,
        description="Limit price in instrument currency (required when order_type == 'LIMIT').",
    )
    time_validity: Literal["DAY", "GOOD_TILL_CANCEL"] = "DAY"
    reasoning: str = Field(min_length=20, max_length=1200)


class ApprovedOrderPlan(BaseModel):
    t212_ticker: str
    yf_symbol: str
    sector: str
    side: Literal["BUY", "SELL"]
    order_type: Literal["MARKET", "LIMIT"]
    quantity: float
    estimated_notional_ccy: float
    reference_price_inst_ccy: float
    instrument_ccy: str
    limit_price: float | None = None
    time_validity: Literal["DAY", "GOOD_TILL_CANCEL"] = "DAY"
    thesis_id: int | None = None
    reasoning: str
    notes: list[str] = Field(default_factory=list)


class RejectedIntent(BaseModel):
    intent: TradeIntent
    reason: str


class RiskEvaluationBatch(BaseModel):
    approved: list[ApprovedOrderPlan] = Field(default_factory=list)
    rejected: list[RejectedIntent] = Field(default_factory=list)


def _floor_to_step(value: float, min_qty: float) -> float:
    """Round share quantity down cleanly to Trading 212 fractional precision without exceeding budget."""
    decimals = 4
    if min_qty >= 1.0:
        decimals = 0
    elif min_qty >= 0.1:
        decimals = 1
    elif min_qty >= 0.01:
        decimals = 2
    elif min_qty >= 0.001:
        decimals = 3
    factor = 10**decimals
    floored = math.floor(value * factor + 1e-9) / factor
    return float(int(floored)) if decimals == 0 else round(floored, decimals)


class RiskGatekeeper:
    """Validates every proposed TradeIntent against hard risk, thesis, and market-hours rules."""

    def __init__(
        self,
        config: AppConfig,
        repo: StateRepository,
        universe: UniverseManager,
    ) -> None:
        self.config = config
        self.repo = repo
        self.universe = universe

    def _inst_price_to_account_ccy(
        self,
        price_inst_ccy: float,
        inst_ccy: str,
        account_ccy: str,
        quotes: BenchmarkMarketQuotes,
    ) -> float:
        ic = inst_ccy.upper()
        ac = account_ccy.upper()
        if ic == ac:
            return price_inst_ccy
        if ic == "GBX":
            price_gbp = price_inst_ccy / 100.0
            if ac == "GBP":
                return price_gbp
            usd_val = price_gbp * quotes.gbp_usd_rate
            return quotes.convert_usd_to_account_ccy(usd_val, ac)
        if ic == "USD":
            return quotes.convert_usd_to_account_ccy(price_inst_ccy, ac)
        if ic == "EUR":
            usd_val = price_inst_ccy * quotes.eur_usd_rate
            return quotes.convert_usd_to_account_ccy(usd_val, ac)
        if ic == "GBP":
            usd_val = price_inst_ccy * quotes.gbp_usd_rate
            return quotes.convert_usd_to_account_ccy(usd_val, ac)
        return price_inst_ccy

    def evaluate_intents(
        self,
        intents: list[TradeIntent],
        *,
        account: UnifiedAccountSnapshot,
        quotes: BenchmarkMarketQuotes,
        price_lookup: dict[str, float],
        today_bot_return_pct: float = 0.0,
        at_utc: datetime | None = None,
    ) -> RiskEvaluationBatch:
        """Validate, size, and order TradeIntents (SELLs first, BUYs second)."""
        batch = RiskEvaluationBatch()
        total_nav = account.total_equity
        if total_nav <= 0:
            for intent in intents:
                batch.rejected.append(
                    RejectedIntent(intent=intent, reason="Account total_equity is <= 0")
                )
            return batch

        risk = self.config.risk
        pos_by_tkr: dict[str, Position] = {p.ticker.upper(): p for p in account.positions}

        # Map current sector market values in account currency
        sector_values_ccy: dict[str, float] = {}
        pos_values_ccy: dict[str, float] = {}
        for p in account.positions:
            inst = self.universe.resolve(p.ticker)
            inst_ccy = inst.currency_code if inst else "USD"
            sector = inst.sector if inst else "Unknown"
            px_ccy = self._inst_price_to_account_ccy(
                p.currentPrice, inst_ccy, account.currency, quotes
            )
            mv_ccy = p.quantity * px_ccy
            pos_values_ccy[p.ticker.upper()] = mv_ccy
            sector_values_ccy[sector] = sector_values_ccy.get(sector, 0.0) + mv_ccy

        # Moving the reserve in or out of a fund is not trading, so it must not use up the day's turnover.
        strategy = self.config.strategy
        remaining_turnover_ccy = (
            total_nav * (risk.max_daily_turnover_pct / 100.0)
            - self.repo.get_today_executed_notional(exclude_tickers=strategy.reserve_funds)
        )
        circuit_breaker_tripped = today_bot_return_pct <= -abs(
            risk.max_daily_loss_circuit_breaker_pct
        )

        for intent in intents:
            inst: InstrumentInfo | None = self.universe.resolve(intent.ticker)
            if inst is None:
                batch.rejected.append(
                    RejectedIntent(
                        intent=intent,
                        reason=f"Instrument '{intent.ticker}' not found in Trading 212 universe cache",
                    )
                )
                continue

            tkr_key = inst.t212_ticker.upper()
            is_reserve = strategy.is_reserve(tkr_key)
            held_pos = pos_by_tkr.get(tkr_key)
            current_qty = float(held_pos.quantity) if held_pos else 0.0
            current_val_ccy = pos_values_ccy.get(tkr_key, 0.0)

            ref_px_inst = (
                intent.limit_price
                or (held_pos.currentPrice if held_pos and held_pos.currentPrice > 0 else None)
                or price_lookup.get(inst.yf_symbol.upper())
                or price_lookup.get(tkr_key)
            )
            if not ref_px_inst or ref_px_inst <= 0:
                batch.rejected.append(
                    RejectedIntent(
                        intent=intent,
                        reason=f"Missing valid reference market price for {inst.t212_ticker} ({inst.yf_symbol})",
                    )
                )
                continue

            px_account_ccy = self._inst_price_to_account_ccy(
                ref_px_inst, inst.currency_code, account.currency, quotes
            )
            if px_account_ccy <= 0:
                batch.rejected.append(
                    RejectedIntent(intent=intent, reason="Invalid FX-converted price <= 0")
                )
                continue

            notes: list[str] = []
            # Determine signed notional delta in account currency (+ = BUY, - = SELL)
            if intent.action == "EXIT_POSITION":
                if current_qty <= 0:
                    batch.rejected.append(
                        RejectedIntent(
                            intent=intent,
                            reason=f"Cannot EXIT_POSITION on {inst.t212_ticker}: no open position held",
                        )
                    )
                    continue
                side: Literal["BUY", "SELL"] = "SELL"
                qty = current_qty
                est_notional_ccy = current_qty * px_account_ccy
            else:
                if intent.action == "SET_TARGET_WEIGHT":
                    if intent.target_weight_pct is None:
                        batch.rejected.append(
                            RejectedIntent(
                                intent=intent,
                                reason="target_weight_pct is required for SET_TARGET_WEIGHT",
                            )
                        )
                        continue
                    eff_target_wt = intent.target_weight_pct
                    if not is_reserve and eff_target_wt > risk.max_single_position_pct:
                        notes.append(
                            f"Clamped target weight from {eff_target_wt:.1f}% to max {risk.max_single_position_pct:.1f}%"
                        )
                        eff_target_wt = risk.max_single_position_pct
                    desired_val_ccy = total_nav * (eff_target_wt / 100.0)
                    delta_ccy = desired_val_ccy - current_val_ccy

                    if eff_target_wt == 0.0 and current_qty > 0:
                        side = "SELL"
                        qty = current_qty
                        est_notional_ccy = current_qty * px_account_ccy
                    else:
                        weight_delta_pct = abs(delta_ccy) / total_nav * 100.0
                        if weight_delta_pct < risk.min_rebalance_delta_pct:
                            batch.rejected.append(
                                RejectedIntent(
                                    intent=intent,
                                    reason=(
                                        f"Rebalance delta {weight_delta_pct:.2f}% < min_rebalance_delta_pct "
                                        f"({risk.min_rebalance_delta_pct:.2f}%) — skipped to avoid FX/spread churn"
                                    ),
                                )
                            )
                            continue
                        side = "BUY" if delta_ccy > 0 else "SELL"
                        est_notional_ccy = abs(delta_ccy)
                        qty = _floor_to_step(est_notional_ccy / px_account_ccy, inst.min_trade_quantity)
                elif intent.action == "BUY_NOTIONAL":
                    if not intent.notional_account_ccy or intent.notional_account_ccy <= 0:
                        batch.rejected.append(
                            RejectedIntent(intent=intent, reason="notional_account_ccy required")
                        )
                        continue
                    side = "BUY"
                    est_notional_ccy = intent.notional_account_ccy
                    qty = _floor_to_step(est_notional_ccy / px_account_ccy, inst.min_trade_quantity)
                else:  # SELL_NOTIONAL
                    if not intent.notional_account_ccy or intent.notional_account_ccy <= 0:
                        batch.rejected.append(
                            RejectedIntent(intent=intent, reason="notional_account_ccy required")
                        )
                        continue
                    if current_qty <= 0:
                        batch.rejected.append(
                            RejectedIntent(
                                intent=intent,
                                reason=f"Cannot SELL {inst.t212_ticker}: position quantity is 0",
                            )
                        )
                        continue
                    side = "SELL"
                    est_notional_ccy = min(intent.notional_account_ccy, current_val_ccy)
                    qty = min(
                        current_qty,
                        _floor_to_step(est_notional_ccy / px_account_ccy, inst.min_trade_quantity),
                    )

            # Enforce order type validation
            if intent.order_type == "LIMIT" and (not intent.limit_price or intent.limit_price <= 0):
                batch.rejected.append(
                    RejectedIntent(
                        intent=intent,
                        reason="limit_price is required when order_type == 'LIMIT'",
                    )
                )
                continue

            # Market hours gate for MARKET orders
            if intent.order_type == "MARKET" and risk.require_exchange_open_for_market_orders:
                is_open, sched_msg = self.universe.is_regular_market_open(
                    inst.t212_ticker, at_utc=at_utc
                )
                if not is_open:
                    batch.rejected.append(
                        RejectedIntent(
                            intent=intent,
                            reason=f"Market order blocked while exchange closed ({sched_msg}). Use LIMIT order or schedule wakeup at market open.",
                        )
                    )
                    continue

            thesis = self.repo.get_thesis(inst.t212_ticker)
            thesis_id = thesis.id if thesis else None

            # BUY-specific guardrails
            if side == "BUY":
                if circuit_breaker_tripped:
                    batch.rejected.append(
                        RejectedIntent(
                            intent=intent,
                            reason=(
                                f"Daily loss circuit breaker active ({today_bot_return_pct:.2f}% <= "
                                f"-{risk.max_daily_loss_circuit_breaker_pct:.2f}%)"
                            ),
                        )
                    )
                    continue

                if risk.require_active_thesis_for_buys and not is_reserve:
                    if thesis is None or thesis.status not in {"APPROVED", "HOLDING"}:
                        batch.rejected.append(
                            RejectedIntent(
                                intent=intent,
                                reason=(
                                    f"No APPROVED/HOLDING thesis exists for {inst.t212_ticker}. "
                                    "Create/approve a thesis with invalidation rules before buying."
                                ),
                            )
                        )
                        continue
                    if len(thesis.invalidation_rules.strip()) < 15:
                        batch.rejected.append(
                            RejectedIntent(
                                intent=intent,
                                reason=f"Thesis for {inst.t212_ticker} lacks concrete invalidation_rules.",
                            )
                        )
                        continue

                # Max single-order cap (exempting the reserve fund)
                max_order_ccy = total_nav * (risk.max_single_order_pct / 100.0)
                if not is_reserve and est_notional_ccy > max_order_ccy:
                    notes.append(
                        f"Clamped single BUY order from {est_notional_ccy:.2f} to max_single_order ({max_order_ccy:.2f})"
                    )
                    est_notional_ccy = max_order_ccy
                    qty = _floor_to_step(est_notional_ccy / px_account_ccy, inst.min_trade_quantity)

                # Max position cap check
                if not is_reserve:
                    max_pos_ccy = total_nav * (risk.max_single_position_pct / 100.0)
                    headroom_pos = max(0.0, max_pos_ccy - current_val_ccy)
                    if est_notional_ccy > headroom_pos + 1e-6:
                        if headroom_pos < risk.min_trade_notional_eur:
                            batch.rejected.append(
                                RejectedIntent(
                                    intent=intent,
                                    reason=f"Position {inst.t212_ticker} already at max_single_position_pct ({risk.max_single_position_pct}%)",
                                )
                            )
                            continue
                        est_notional_ccy = headroom_pos
                        qty = _floor_to_step(
                            est_notional_ccy / px_account_ccy, inst.min_trade_quantity
                        )
                        notes.append("Clamped BUY to remaining position weight headroom")

                # Max sector cap check
                if not is_reserve and inst.sector not in {"Unknown", "Index ETF"}:
                    max_sec_ccy = total_nav * (risk.max_sector_weight_pct / 100.0)
                    cur_sec_ccy = sector_values_ccy.get(inst.sector, 0.0)
                    sec_headroom = max(0.0, max_sec_ccy - cur_sec_ccy)
                    if est_notional_ccy > sec_headroom + 1e-6:
                        if sec_headroom < risk.min_trade_notional_eur:
                            batch.rejected.append(
                                RejectedIntent(
                                    intent=intent,
                                    reason=f"Sector '{inst.sector}' cap ({risk.max_sector_weight_pct}%) reached",
                                )
                            )
                            continue
                        est_notional_ccy = sec_headroom
                        qty = _floor_to_step(
                            est_notional_ccy / px_account_ccy, inst.min_trade_quantity
                        )
                        notes.append(f"Clamped BUY to '{inst.sector}' sector cap")

                # Daily turnover check
                if not is_reserve and est_notional_ccy > remaining_turnover_ccy:
                    if remaining_turnover_ccy < risk.min_trade_notional_eur:
                        batch.rejected.append(
                            RejectedIntent(
                                intent=intent,
                                reason=f"Daily turnover cap ({risk.max_daily_turnover_pct}% NAV) reached",
                            )
                        )
                        continue
                    est_notional_ccy = remaining_turnover_ccy
                    qty = _floor_to_step(
                        est_notional_ccy / px_account_ccy, inst.min_trade_quantity
                    )
                    notes.append("Clamped BUY to remaining daily turnover budget")

            else:  # SELL
                if current_qty <= 0:
                    batch.rejected.append(
                        RejectedIntent(
                            intent=intent,
                            reason=f"Cannot SELL {inst.t212_ticker}: no shares currently owned",
                        )
                    )
                    continue
                qty = min(qty, current_qty)
                est_notional_ccy = qty * px_account_ccy

            # Min trade notional & min share step checks (full EXIT_POSITION bypasses min_notional)
            is_full_exit = side == "SELL" and abs(qty - current_qty) < 1e-6
            if not is_full_exit and est_notional_ccy < risk.min_trade_notional_eur:
                batch.rejected.append(
                    RejectedIntent(
                        intent=intent,
                        reason=f"Order value {est_notional_ccy:.2f} < min_trade_notional ({risk.min_trade_notional_eur:.2f})",
                    )
                )
                continue

            if qty < inst.min_trade_quantity:
                batch.rejected.append(
                    RejectedIntent(
                        intent=intent,
                        reason=f"Computed quantity {qty} < Trading 212 minTradeQuantity ({inst.min_trade_quantity})",
                    )
                )
                continue

            plan = ApprovedOrderPlan(
                t212_ticker=inst.t212_ticker,
                yf_symbol=inst.yf_symbol,
                sector=inst.sector,
                side=side,
                order_type=intent.order_type,
                quantity=qty,
                estimated_notional_ccy=round(qty * px_account_ccy, 2),
                reference_price_inst_ccy=round(ref_px_inst, 4),
                instrument_ccy=inst.currency_code,
                limit_price=intent.limit_price,
                time_validity=intent.time_validity,
                thesis_id=thesis_id,
                reasoning=intent.reasoning,
                notes=notes,
            )
            batch.approved.append(plan)

            # Update running trackers across batch
            signed_delta = plan.estimated_notional_ccy if side == "BUY" else -plan.estimated_notional_ccy
            pos_values_ccy[tkr_key] = max(0.0, current_val_ccy + signed_delta)
            sector_values_ccy[inst.sector] = max(
                0.0, sector_values_ccy.get(inst.sector, 0.0) + signed_delta
            )
            if not is_reserve and not strategy.is_former_reserve(tkr_key):
                remaining_turnover_ccy = max(0.0, remaining_turnover_ccy - plan.estimated_notional_ccy)

        # SELLs first so their proceeds settle, then companies, then the reserve with what is left
        batch.approved.sort(
            key=lambda p: (
                p.side != "SELL",
                p.side == "BUY" and strategy.is_reserve(p.t212_ticker),
                -p.estimated_notional_ccy,
            )
        )
        return batch
