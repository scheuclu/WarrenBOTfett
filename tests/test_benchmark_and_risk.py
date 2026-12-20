"""Tests for cash-flow invariant S&P 500 Total Return TWR math and deterministic RiskGatekeeper."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr

from warrenbot.benchmark.sp500 import (
    BenchmarkMarketQuotes,
    ShadowSP500Engine,
    compute_performance_analytics,
)
from warrenbot.broker.client import Trading212Client
from warrenbot.broker.models import Position, UnifiedAccountSnapshot
from warrenbot.broker.universe import UniverseManager
from warrenbot.config import AppConfig, SecretsConfig
from warrenbot.db.repository import StateRepository, ThesisRecord
from warrenbot.execution.executor import OrderExecutor
from warrenbot.execution.risk_gate import RiskGatekeeper, TradeIntent


def test_twr_unit_nav_is_deposit_and_fx_invariant(tmp_path: Path) -> None:
    cfg = AppConfig(home_dir=tmp_path)
    repo = StateRepository(cfg.db_path)
    engine = ShadowSP500Engine(repo, cfg)

    # Day 1: 10,000 EUR starting equity, S&P 500 TR = 10,800 USD, EUR/USD = 1.08 (so S&P = 10,000 EUR)
    acct_d1 = UnifiedAccountSnapshot(
        currency="EUR", free_cash=2000.0, positions_market_value=8000.0, total_equity=10000.0
    )
    q_d1 = BenchmarkMarketQuotes(sp500_tr_usd=10800.0, eur_usd_rate=1.08)
    s1 = engine.record_snapshot(acct_d1, q_d1, snapshot_date="2026-12-15")
    assert s1.bot_unit_nav == pytest.approx(100.0)
    assert s1.sp500_unit_nav == pytest.approx(100.0)

    # Day 2: User deposits +5,000 EUR externally! Meanwhile portfolio gains +2% (10,000 -> 10,200 + 5,000 = 15,200)
    # and S&P 500 gains +1% in EUR terms (10,800 -> 10,908 USD at same 1.08 EUR/USD).
    repo.record_cash_flow(
        reference="dep_1",
        flow_type="DEPOSIT",
        amount_account_ccy=5000.0,
        occurred_at="2026-12-16T10:00:00+00:00",
    )
    acct_d2 = UnifiedAccountSnapshot(
        currency="EUR", free_cash=5200.0, positions_market_value=10000.0, total_equity=15200.0
    )
    q_d2 = BenchmarkMarketQuotes(sp500_tr_usd=10908.0, eur_usd_rate=1.08)
    s2 = engine.record_snapshot(acct_d2, q_d2, snapshot_date="2026-12-16")

    # Deposit MUST NOT inflate TWR return: Bot should be +2.0% (102.0), S&P 500 +1.0% (101.0), Alpha +1.0%!
    assert s2.bot_unit_nav == pytest.approx(102.0, rel=1e-5)
    assert s2.sp500_unit_nav == pytest.approx(101.0, rel=1e-5)
    assert s2.cumulative_alpha_pct == pytest.approx(1.0, abs=1e-4)
    # Shadow S&P 500 portfolio value also scaled up with the 5,000 EUR deposit (10,100 + 5,000 = 15,100)
    assert s2.sp500_shadow_value == pytest.approx(15100.0, rel=1e-4)

    analytics = compute_performance_analytics(repo.list_nav_snapshots())
    assert analytics.bot_cumulative_return_pct == pytest.approx(2.0, abs=1e-2)
    assert analytics.sp500_cumulative_return_pct == pytest.approx(1.0, abs=1e-2)
    assert analytics.cumulative_alpha_pct == pytest.approx(1.0, abs=1e-2)


@pytest.mark.asyncio
async def test_risk_gatekeeper_and_dry_run_executor(tmp_path: Path) -> None:
    cfg = AppConfig(
        home_dir=tmp_path,
        secrets=SecretsConfig(
            trading212_api_key=SecretStr("k"),
            trading212_api_secret=SecretStr("s"),
        ),
    )
    cfg.risk.dry_run = True
    repo = StateRepository(cfg.db_path)
    uni = UniverseManager(repo)
    gate = RiskGatekeeper(cfg, repo, uni)
    executor = OrderExecutor(cfg, repo, uni, gate)

    # Approve thesis ONLY for MSFT (NOT for TSLA)
    repo.upsert_thesis(
        ThesisRecord(
            t212_ticker="MSFT_US_EQ",
            yf_symbol="MSFT",
            company_name="Microsoft",
            sector="Information Technology",
            status="APPROVED",
            conviction=5,
            target_weight_pct=12.0,
            bull_case="Enterprise cloud compounder",
            bear_case="Capex intensity",
            invalidation_rules="Azure growth <22% YoY for two consecutive quarters",
        )
    )

    account = UnifiedAccountSnapshot(
        currency="EUR",
        free_cash=4000.0,
        positions_market_value=6000.0,
        total_equity=10000.0,
        positions=[
            Position(
                ticker="AAPL_US_EQ",
                quantity=10.0,
                averagePrice=200.0,
                currentPrice=216.0,
                ppl=140.0,
            )
        ],
    )
    quotes = BenchmarkMarketQuotes(sp500_tr_usd=10800.0, eur_usd_rate=1.08)
    prices = {"MSFT": 432.0, "TSLA": 324.0, "AAPL": 216.0}
    open_time = datetime(2026, 12, 16, 16, 0, tzinfo=UTC)  # Wed 11:00 AM ET (NYSE open)

    intents = [
        # 1. Should REJECT: TSLA has no APPROVED thesis
        TradeIntent(
            ticker="TSLA",
            action="SET_TARGET_WEIGHT",
            target_weight_pct=5.0,
            reasoning="Speculative momentum trade without thesis record in database.",
        ),
        # 2. Should APPROVE & CLAMP: MSFT requested 22% > 15% position cap -> clamped to 10% max_single_order_pct!
        TradeIntent(
            ticker="MSFT",
            action="SET_TARGET_WEIGHT",
            target_weight_pct=22.0,
            reasoning="High-conviction entry into Microsoft following thesis approval.",
        ),
        # 3. Should APPROVE & SORT FIRST: Exit AAPL position
        TradeIntent(
            ticker="AAPL",
            action="EXIT_POSITION",
            reasoning="Valuation stretched above fair value target; rotating proceeds.",
        ),
    ]

    batch = gate.evaluate_intents(
        intents,
        account=account,
        quotes=quotes,
        price_lookup=prices,
        at_utc=open_time,
    )
    assert len(batch.rejected) == 1
    assert batch.rejected[0].intent.ticker == "TSLA"
    assert "No APPROVED/HOLDING thesis" in batch.rejected[0].reason

    assert len(batch.approved) == 2
    # SELL must be ordered before BUY
    assert batch.approved[0].side == "SELL"
    assert batch.approved[0].t212_ticker == "AAPL_US_EQ"
    assert batch.approved[0].quantity == 10.0

    assert batch.approved[1].side == "BUY"
    assert batch.approved[1].t212_ticker == "MSFT_US_EQ"
    # Clamped to max_single_order_pct = 10% of 10,000 EUR = 1,000 EUR (432 USD / 1.08 = 400 EUR/share -> 2.5 shares)
    assert batch.approved[1].estimated_notional_ccy == pytest.approx(1000.0)
    assert batch.approved[1].quantity == pytest.approx(2.5)

    # Also verify market order is BLOCKED on Sunday when NYSE is closed
    closed_sun = datetime(2026, 12, 20, 16, 0, tzinfo=UTC)
    closed_batch = gate.evaluate_intents(
        [intents[1]],
        account=account,
        quotes=quotes,
        price_lookup=prices,
        at_utc=closed_sun,
    )
    assert len(closed_batch.approved) == 0
    assert "Market order blocked while exchange closed" in closed_batch.rejected[0].reason

    # Verify dry-run execution & idempotency protection
    async with Trading212Client(cfg, enable_pacing=False) as client:
        rep1 = await executor.execute_batch(
            client,
            batch.approved,
            account=account,
            quotes=quotes,
            run_id=None,
            run_uid="run_test_1",
        )
        assert [r.status for r in rep1.results] == ["DRY_RUN", "DRY_RUN"]

        # Re-submitting exact same run_uid + plans is blocked by idempotency hash
        rep2 = await executor.execute_batch(
            client,
            batch.approved,
            account=account,
            quotes=quotes,
            run_id=None,
            run_uid="run_test_1",
        )
        assert [r.status for r in rep2.results] == [
            "SKIPPED_DUPLICATE_IDEMPOTENCY",
            "SKIPPED_DUPLICATE_IDEMPOTENCY",
        ]
