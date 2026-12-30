"""Orders stay within what the broker accepts, and a run says which trades did not happen."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import SecretStr
from pydantic_ai.models.test import TestModel

from warrenbot.agents.pipeline import AgentCycleDecision, run_cycle
from warrenbot.benchmark.sp500 import BenchmarkMarketQuotes
from warrenbot.broker.client import Trading212APIError, Trading212Client
from warrenbot.broker.models import Position, UnifiedAccountSnapshot
from warrenbot.broker.universe import UniverseManager
from warrenbot.config import AppConfig, SecretsConfig
from warrenbot.db.repository import StateRepository
from warrenbot.execution.executor import ExecutionReport, OrderExecutor, describe_differences
from warrenbot.execution.risk_gate import (
    ApprovedOrderPlan,
    RiskEvaluationBatch,
    RiskGatekeeper,
    TradeIntent,
)

API = "https://demo.trading212.com/api/v0"
QUOTES = BenchmarkMarketQuotes(sp500_tr_usd=10800.0, eur_usd_rate=1.08)
NO_FUNDS = {
    "type": "/api-errors/insufficient-free-for-stocks-buy",
    "title": "Error while placing the order",
    "status": 400,
    "detail": "Insufficient funds",
    "traceId": "abc",
}


def _config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        home_dir=tmp_path / "home",
        secrets=SecretsConfig(
            trading212_api_key=SecretStr("k"), trading212_api_secret=SecretStr("s")
        ),
    )


def _buy(ticker: str, symbol: str, price: float, notional: float) -> ApprovedOrderPlan:
    return ApprovedOrderPlan(
        t212_ticker=ticker,
        yf_symbol=symbol,
        sector="Index ETF",
        side="BUY",
        order_type="MARKET",
        quantity=round(notional / price, 3),
        estimated_notional_ccy=notional,
        reference_price_inst_ccy=price,
        instrument_ccy="EUR",
        reasoning="Test order",
    )


async def _execute(
    cfg: AppConfig,
    plan: ApprovedOrderPlan,
    account: UnifiedAccountSnapshot,
    monkeypatch: pytest.MonkeyPatch,
    cash_after_sale: float = 0.0,
) -> tuple[ExecutionReport, list[dict[str, float]]]:
    async def no_wait(_: float) -> None:
        return None

    monkeypatch.setattr("warrenbot.execution.executor.asyncio.sleep", no_wait)
    monkeypatch.setattr(UniverseManager, "is_regular_market_open", lambda *_, **__: (True, "open"))
    repo = StateRepository(cfg.db_path)
    universe = UniverseManager(repo)
    executor = OrderExecutor(cfg, repo, universe, RiskGatekeeper(cfg, repo, universe))
    with respx.mock(base_url=API, assert_all_called=False) as router:
        market = router.post("/equity/orders/market").mock(
            return_value=httpx.Response(200, json={"id": 1, "ticker": "X", "status": "NEW"})
        )
        router.get("/equity/account/cash").mock(
            return_value=httpx.Response(200, json={"free": cash_after_sale})
        )
        async with (
            httpx.AsyncClient(base_url=API) as http,
            Trading212Client(cfg, http_client=http, enable_pacing=False) as client,
        ):
            report = await executor.execute_batch(
                client, [plan], account=account, quotes=QUOTES, run_id=None, run_uid="run"
            )
        return report, [json.loads(call.request.content) for call in market.calls]


@pytest.mark.asyncio
async def test_a_buy_is_cut_to_the_share_of_cash_the_broker_accepts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The order of 23 Dec 2026: 97.4% of free cash, which Trading 212 refused."""
    account = UnifiedAccountSnapshot(
        currency="EUR", free_cash=28949.17, positions_market_value=1041.87, total_equity=29991.04
    )
    plan = _buy("SXR8d_EQ", "SXR8.DE", 740.64, 28190.98)
    report, sent = await _execute(_config(tmp_path), plan, account, monkeypatch)
    assert len(sent) == 1
    cost = sent[0]["quantity"] * 740.64
    assert 0.94 * 28949.17 < cost < 0.95 * 28949.17
    assert describe_differences(RiskEvaluationBatch(), report) == (
        "The order to buy SXR8.DE was changed before it was sent "
        "(Scaled down to 27364.20 EUR to fit available free cash)."
    )


@pytest.mark.asyncio
async def test_a_buy_that_fits_is_sent_as_it_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    account = UnifiedAccountSnapshot(
        currency="EUR", free_cash=28949.17, positions_market_value=1041.87, total_equity=29991.04
    )
    plan = _buy("SXR8d_EQ", "SXR8.DE", 740.64, 1000.0)
    report, sent = await _execute(_config(tmp_path), plan, account, monkeypatch)
    assert [order["quantity"] for order in sent] == [plan.quantity]
    assert describe_differences(RiskEvaluationBatch(), report) == ""


def _mostly_parked(free_cash: float) -> UnifiedAccountSnapshot:
    return UnifiedAccountSnapshot(
        currency="EUR",
        free_cash=free_cash,
        positions_market_value=28000.0,
        total_equity=28000.0 + free_cash,
        positions=[
            Position(ticker="DBXTd_EQ", quantity=40.0, averagePrice=700.0, currentPrice=700.0, ppl=0.0)
        ],
    )


@pytest.mark.asyncio
async def test_selling_the_fund_raises_enough_cash_for_the_whole_stock_buy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _config(tmp_path)
    # A small cash buffer, so the broker's limit is what decides.
    cfg.strategy.min_cash_buffer_pct = 0.0
    account = _mostly_parked(500.0)
    plan = _buy("SAPd_EQ", "SAP.DE", 200.0, 3000.0)

    _, sent = await _execute(cfg, plan, account, monkeypatch, cash_after_sale=500.0 + 3.9 * 700.0)
    sale, purchase = sent
    raised = 500.0 - sale["quantity"] * 700.0
    assert sale["quantity"] < 0
    assert raised * 0.95 * 0.995 >= 3000.0
    assert purchase["quantity"] == plan.quantity


@pytest.mark.asyncio
async def test_topping_up_the_fund_never_sells_it_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _buy("DBXTd_EQ", "XEON.DE", 700.0, 1600.0)
    _, sent = await _execute(_config(tmp_path), plan, _mostly_parked(1650.0), monkeypatch)
    assert len(sent) == 1
    assert sent[0]["quantity"] > 0


@pytest.mark.parametrize(
    ("body", "reason"),
    [(json.dumps(NO_FUNDS), "Insufficient funds"), ("<html>", "HTTP 400"), ("[]", "HTTP 400"), ("", "HTTP 400")],
)
def test_a_failure_gives_the_brokers_reason(body: str, reason: str) -> None:
    assert Trading212APIError(400, "Bad Request", body).reason == reason


@pytest.mark.asyncio
async def test_a_run_reports_the_order_that_failed_and_the_trade_that_was_blocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(UniverseManager, "is_regular_market_open", lambda *_, **__: (True, "open"))
    cfg = _config(tmp_path)
    claim = "Moved the reserve into the overnight-rate fund. No other trades today."
    decision = AgentCycleDecision(
        executive_summary=claim,
        market_and_benchmark_commentary="Level with the index.",
        trade_intents=[
            TradeIntent(
                ticker="DBXTd_EQ",
                action="SET_TARGET_WEIGHT",
                target_weight_pct=94.0,
                limit_price=151.2,
                reasoning="Let the money earn the overnight rate while waiting for better prices.",
            ),
            TradeIntent(
                ticker="MSFT_US_EQ",
                action="SET_TARGET_WEIGHT",
                target_weight_pct=2.0,
                limit_price=432.0,
                reasoning="No thesis has been approved for this company, so it must be blocked.",
            ),
        ],
        next_focus_summary="Wait.",
    )
    with respx.mock(base_url=API, assert_all_called=False) as router:
        instrument = {"type": "STOCK", "isin": "US5949181045", "minTradeQuantity": 0.001}
        router.get("/equity/metadata/instruments").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {**instrument, "ticker": "MSFT_US_EQ", "currencyCode": "USD", "name": "Microsoft", "shortName": "MSFT"},
                    {
                        "ticker": "DBXTd_EQ",
                        "type": "ETF",
                        "isin": "LU0290358497",
                        "currencyCode": "EUR",
                        "name": "Xtrackers II EUR Overnight Rate Swap (Acc)",
                        "shortName": "XEON",
                        "minTradeQuantity": 0.001,
                    },
                ],
            )
        )
        router.get("/equity/metadata/exchanges").mock(return_value=httpx.Response(200, json=[]))
        for history in ("transactions", "dividends"):
            router.get(f"/history/{history}").mock(
                return_value=httpx.Response(200, json={"items": [], "nextPagePath": None})
            )
        router.get("/equity/account/summary").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": 42,
                    "currency": "EUR",
                    "totalValue": 10000.0,
                    "cash": {"availableToTrade": 10000.0, "reservedForOrders": 0.0, "inPies": 0.0},
                    "investments": {"totalCost": 0.0, "currentValue": 0.0, "unrealizedProfitLoss": 0.0},
                },
            )
        )
        router.get("/equity/portfolio").mock(return_value=httpx.Response(200, json=[]))
        router.get("/equity/orders").mock(return_value=httpx.Response(200, json=[]))
        router.post("/equity/orders/market").mock(return_value=httpx.Response(400, json=NO_FUNDS))
        async with httpx.AsyncClient(base_url=API) as http:
            report = await run_cycle(
                cfg,
                run_mode="MARKET_SESSION",
                trigger_source="pytest",
                model_override=TestModel(
                    call_tools=[], custom_output_args=decision.model_dump(mode="json")
                ),
                http_client=http,
                quotes_override=QUOTES,
            )

    assert report.status == "COMPLETED"
    dashboard = json.loads((tmp_path / cfg.reporting.dashboard_data_relpath).read_text())
    summary = dashboard["recent_runs"][0]["summary_markdown"]
    memory = dashboard["episodic_memories"][0]["summary"]
    for text in (summary, memory):
        assert text.startswith("The order to buy ")
        assert "XEON.DE failed (Insufficient funds)." in text
        assert "The risk rules blocked SET_TARGET_WEIGHT on MSFT_US_EQ (No APPROVED/HOLDING thesis" in text
        assert claim in text
