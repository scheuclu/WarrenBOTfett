"""Order execution engine with sell-before-buy cash sequencing, S&P 500 parking trim, and idempotency."""

from __future__ import annotations

import asyncio
import hashlib

from pydantic import BaseModel, Field

from warrenbot.benchmark.sp500 import BenchmarkMarketQuotes
from warrenbot.broker.client import Trading212APIError, Trading212Client
from warrenbot.broker.models import Order, UnifiedAccountSnapshot
from warrenbot.broker.universe import UniverseManager
from warrenbot.config import AppConfig
from warrenbot.db.repository import StateRepository
from warrenbot.execution.risk_gate import ApprovedOrderPlan, RiskGatekeeper, _floor_to_step


class ExecutedOrderResult(BaseModel):
    plan: ApprovedOrderPlan
    client_order_uid: str
    status: str
    t212_order_id: int | None = None
    error: str | None = None


class ExecutionReport(BaseModel):
    results: list[ExecutedOrderResult] = Field(default_factory=list)
    skipped_reasons: list[str] = Field(default_factory=list)


class OrderExecutor:
    """Submits approved order plans to Trading 212 with idempotency and cash reconciliation."""

    def __init__(
        self,
        config: AppConfig,
        repo: StateRepository,
        universe: UniverseManager,
        gatekeeper: RiskGatekeeper,
    ) -> None:
        self.config = config
        self.repo = repo
        self.universe = universe
        self.gatekeeper = gatekeeper

    @staticmethod
    def build_order_uid(run_uid: str, plan: ApprovedOrderPlan) -> str:
        raw = f"{run_uid}:{plan.t212_ticker}:{plan.side}:{plan.order_type}:{plan.quantity:.6f}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:28]

    async def _submit_single(
        self,
        client: Trading212Client,
        plan: ApprovedOrderPlan,
        *,
        run_id: int | None,
        run_uid: str,
    ) -> ExecutedOrderResult:
        uid = self.build_order_uid(run_uid, plan)
        if self.repo.has_order_uid(uid):
            return ExecutedOrderResult(
                plan=plan,
                client_order_uid=uid,
                status="SKIPPED_DUPLICATE_IDEMPOTENCY",
            )

        if self.config.risk.dry_run:
            self.repo.record_order(
                client_order_uid=uid,
                run_id=run_id,
                thesis_id=plan.thesis_id,
                t212_order_id=None,
                t212_ticker=plan.t212_ticker,
                side=plan.side,
                order_type=plan.order_type,
                requested_notional_ccy=plan.estimated_notional_ccy,
                quantity=plan.quantity,
                limit_price=plan.limit_price,
                stop_price=None,
                status="DRY_RUN",
                reasoning=plan.reasoning,
                raw_response={"dry_run": True, "notes": plan.notes},
            )
            return ExecutedOrderResult(plan=plan, client_order_uid=uid, status="DRY_RUN")

        try:
            if plan.order_type == "LIMIT" and plan.limit_price is not None:
                order: Order = await client.place_limit_order(
                    plan.t212_ticker,
                    side=plan.side,
                    quantity=plan.quantity,
                    limit_price=plan.limit_price,
                    time_validity=plan.time_validity,
                )
            else:
                order = await client.place_market_order(
                    plan.t212_ticker,
                    side=plan.side,
                    quantity=plan.quantity,
                )

            self.repo.record_order(
                client_order_uid=uid,
                run_id=run_id,
                thesis_id=plan.thesis_id,
                t212_order_id=order.id,
                t212_ticker=plan.t212_ticker,
                side=plan.side,
                order_type=plan.order_type,
                requested_notional_ccy=plan.estimated_notional_ccy,
                quantity=plan.quantity,
                limit_price=plan.limit_price,
                stop_price=None,
                status=order.status or "SUBMITTED",
                filled_quantity=order.filledQuantity,
                fill_price=None,
                reasoning=plan.reasoning,
                raw_response=order.model_dump(mode="json"),
            )
            return ExecutedOrderResult(
                plan=plan,
                client_order_uid=uid,
                status=order.status or "SUBMITTED",
                t212_order_id=order.id,
            )
        except Trading212APIError as exc:
            self.repo.record_order(
                client_order_uid=uid,
                run_id=run_id,
                thesis_id=plan.thesis_id,
                t212_order_id=None,
                t212_ticker=plan.t212_ticker,
                side=plan.side,
                order_type=plan.order_type,
                requested_notional_ccy=plan.estimated_notional_ccy,
                quantity=plan.quantity,
                limit_price=plan.limit_price,
                stop_price=None,
                status="FAILED",
                reasoning=plan.reasoning,
                raw_response={"error": str(exc)},
            )
            return ExecutedOrderResult(
                plan=plan, client_order_uid=uid, status="FAILED", error=str(exc)
            )

    async def execute_batch(
        self,
        client: Trading212Client,
        approved_plans: list[ApprovedOrderPlan],
        *,
        account: UnifiedAccountSnapshot,
        quotes: BenchmarkMarketQuotes,
        run_id: int | None,
        run_uid: str,
    ) -> ExecutionReport:
        """Execute SELL plans first, auto-trim S&P 500 parking ETF if needed, then execute BUYs."""
        report = ExecutionReport()
        if not approved_plans:
            return report

        sells = [p for p in approved_plans if p.side == "SELL"]
        buys = [p for p in approved_plans if p.side == "BUY"]

        # 1. Execute all explicit SELL orders first
        for plan in sells:
            res = await self._submit_single(client, plan, run_id=run_id, run_uid=run_uid)
            report.results.append(res)

        if sells and buys and not self.config.risk.dry_run:
            await asyncio.sleep(2.2)
            cash_obj = await client.get_account_cash()
            available_cash = float(cash_obj.free or 0.0)
        else:
            sell_proceeds = sum(
                r.plan.estimated_notional_ccy
                for r in report.results
                if r.status not in {"FAILED"}
            )
            available_cash = account.free_cash + (
                sell_proceeds if self.config.risk.dry_run else 0.0
            )

        # 2. If reserve_mode == 'sp500_etf_parking' and active stock BUYs exceed available_cash,
        #    automatically trim the S&P 500 parking ETF (if held and its exchange is open).
        total_buy_need = sum(p.estimated_notional_ccy for p in buys) * 1.005  # 0.5% FX/slippage buffer
        min_buffer_ccy = account.total_equity * (self.config.strategy.min_cash_buffer_pct / 100.0)
        parking_tkr = self.config.strategy.parking_etf_t212_ticker
        if (
            self.config.strategy.reserve_mode == "sp500_etf_parking"
            and total_buy_need + min_buffer_ccy > available_cash
        ):
            shortfall = (total_buy_need + min_buffer_ccy) - available_cash
            parking_pos = next(
                (p for p in account.positions if p.ticker.upper() == parking_tkr.upper()),
                None,
            )
            is_open, _ = self.universe.is_regular_market_open(parking_tkr)
            if parking_pos and parking_pos.quantity > 0 and is_open:
                inst = self.universe.resolve(parking_tkr)
                inst_ccy = inst.currency_code if inst else account.currency
                px_ccy = self.gatekeeper._inst_price_to_account_ccy(
                    parking_pos.currentPrice, inst_ccy, account.currency, quotes
                )
                if px_ccy > 0:
                    min_qty = inst.min_trade_quantity if inst else 0.001
                    trim_qty = min(
                        parking_pos.quantity,
                        _floor_to_step((shortfall * 1.01) / px_ccy, min_qty),
                    )
                    if trim_qty >= min_qty:
                        trim_plan = ApprovedOrderPlan(
                            t212_ticker=parking_pos.ticker,
                            yf_symbol=inst.yf_symbol if inst else "SPY",
                            sector="Index ETF",
                            side="SELL",
                            order_type="MARKET",
                            quantity=trim_qty,
                            estimated_notional_ccy=round(trim_qty * px_ccy, 2),
                            reference_price_inst_ccy=parking_pos.currentPrice,
                            instrument_ccy=inst_ccy,
                            reasoning="Auto-trim S&P 500 reserve parking ETF to fund high-conviction stock buy.",
                        )
                        trim_res = await self._submit_single(
                            client, trim_plan, run_id=run_id, run_uid=run_uid
                        )
                        report.results.append(trim_res)
                        if not self.config.risk.dry_run and trim_res.status != "FAILED":
                            await asyncio.sleep(2.2)
                            cash_obj = await client.get_account_cash()
                            available_cash = float(cash_obj.free or 0.0)
                        elif self.config.risk.dry_run:
                            available_cash += trim_plan.estimated_notional_ccy

        # 3. Execute BUY orders within available free cash (leaving a 0.5% market-order FX/price buffer)
        for plan in buys:
            spendable = max(0.0, available_cash * 0.995)
            if plan.estimated_notional_ccy > spendable:
                if spendable < self.config.risk.min_trade_notional_eur:
                    report.skipped_reasons.append(
                        f"Skipped BUY {plan.t212_ticker}: insufficient free cash ({available_cash:.2f} {account.currency})"
                    )
                    continue
                # Scale quantity down proportionally to fit available spendable cash
                inst = self.universe.resolve(plan.t212_ticker)
                min_qty = inst.min_trade_quantity if inst else 0.001
                scale = spendable / max(plan.estimated_notional_ccy, 1e-6)
                scaled_qty = _floor_to_step(plan.quantity * scale, min_qty)
                if scaled_qty < min_qty:
                    report.skipped_reasons.append(
                        f"Skipped BUY {plan.t212_ticker}: scaled quantity {scaled_qty} < minTradeQuantity"
                    )
                    continue
                plan = plan.model_copy(
                    update={
                        "quantity": scaled_qty,
                        "estimated_notional_ccy": round(spendable, 2),
                        "notes": [*plan.notes, "Scaled down to fit available free cash"],
                    }
                )

            res = await self._submit_single(client, plan, run_id=run_id, run_uid=run_uid)
            report.results.append(res)
            if res.status != "FAILED":
                available_cash = max(0.0, available_cash - plan.estimated_notional_ccy)

        return report
