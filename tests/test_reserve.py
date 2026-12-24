"""Money that is not in a company waits in a cash-like fund, and the move out of the S&P 500 fund goes through."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from warrenbot.agents.pipeline import AgentCycleDecision, format_reserve_rule, run_cycle
from warrenbot.benchmark.sp500 import BenchmarkMarketQuotes
from warrenbot.broker.models import Position, UnifiedAccountSnapshot
from warrenbot.broker.universe import UniverseManager
from warrenbot.config import AppConfig, SecretsConfig, StrategyConfig
from warrenbot.db.repository import StateRepository, ThesisRecord
from warrenbot.execution.risk_gate import RiskGatekeeper, TradeIntent

API = "https://demo.trading212.com/api/v0"
QUOTES = BenchmarkMarketQuotes(sp500_tr_usd=10800.0, eur_usd_rate=1.08)
PRICES = {"SXR8.DE": 740.0, "XEON.DE": 151.2, "GOOGL": 280.0}
SP500_FUND = Position(ticker="SXR8d_EQ", quantity=37.66, averagePrice=742.0, currentPrice=740.0, ppl=0.0)


def _config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        home_dir=tmp_path / "home",
        secrets=SecretsConfig(
            trading212_api_key=SecretStr("k"), trading212_api_secret=SecretStr("s")
        ),
    )


def _account(*positions: Position) -> UnifiedAccountSnapshot:
    return UnifiedAccountSnapshot(
        currency="EUR",
        free_cash=2100.0,
        positions_market_value=27868.4,
        total_equity=29968.4,
        positions=list(positions),
    )


def _universe(cfg: AppConfig) -> UniverseManager:
    universe = UniverseManager(StateRepository(cfg.db_path))
    universe.ensure_seed_universe()
    return universe


def _weight(ticker: str, pct: float) -> TradeIntent:
    return TradeIntent(
        ticker=ticker,
        action="SET_TARGET_WEIGHT",
        target_weight_pct=pct,
        reasoning="A test order that is long enough to pass.",
    )


SELL_SP500_FUND = TradeIntent(
    ticker="SXR8d_EQ",
    action="EXIT_POSITION",
    reasoning="Move the reserve to where the Reserve Rule puts it.",
)


@pytest.mark.parametrize(
    ("saved", "mode", "ticker"),
    [
        ("sp500_etf_parking", "money_market", "DBXTd_EQ"),
        ("pure_cash", "cash", None),
        ("sp500", "sp500", "SXR8d_EQ"),
    ],
)
def test_settings_saved_under_the_old_names_still_load(saved: str, mode: str, ticker: str | None) -> None:
    strategy = StrategyConfig.model_validate({"reserve_mode": saved})
    assert (strategy.reserve_mode, strategy.reserve_ticker) == (mode, ticker)


def test_the_rule_asks_for_the_move_only_while_the_exchange_is_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _config(tmp_path)
    universe = _universe(cfg)

    monkeypatch.setattr(UniverseManager, "is_regular_market_open", lambda *_, **__: (True, "open"))
    assert "so move it now" in format_reserve_rule(cfg.strategy, _account(SP500_FUND), universe)
    assert "You still hold" not in format_reserve_rule(cfg.strategy, _account(), universe)

    monkeypatch.setattr(UniverseManager, "is_regular_market_open", lambda *_, **__: (False, "closed"))
    closed = format_reserve_rule(cfg.strategy, _account(SP500_FUND), universe)
    assert "so leave it for now" in closed
    assert "so move it now" not in closed


def test_moving_the_reserve_leaves_room_to_buy_a_company_the_same_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(UniverseManager, "is_regular_market_open", lambda *_, **__: (True, "open"))
    cfg = _config(tmp_path)
    universe = _universe(cfg)
    repo = universe.repo
    repo.upsert_thesis(
        ThesisRecord(
            t212_ticker="GOOGL_US_EQ",
            yf_symbol="GOOGL",
            company_name="Alphabet",
            sector="Communication Services",
            status="APPROVED",
            conviction=4,
            target_weight_pct=3.0,
            bull_case="Search and cloud keep growing.",
            bear_case="Regulators break it up.",
            invalidation_rules="Cloud growth falls below ten percent for two quarters.",
        )
    )
    gate = RiskGatekeeper(cfg, repo, universe)
    intents = [_weight("DBXTd_EQ", 92.0), _weight("GOOGL_US_EQ", 3.0), SELL_SP500_FUND]
    batch = gate.evaluate_intents(
        intents, account=_account(SP500_FUND), quotes=QUOTES, price_lookup=PRICES
    )
    assert batch.rejected == []
    # The company comes before the reserve, which takes what is left.
    assert [(p.side, p.t212_ticker) for p in batch.approved] == [
        ("SELL", "SXR8d_EQ"),
        ("BUY", "GOOGL_US_EQ"),
        ("BUY", "DBXTd_EQ"),
    ]

    # And in a later session that day, when the move is already in the order book.
    for ticker, side in (("SXR8d_EQ", "SELL"), ("DBXTd_EQ", "BUY")):
        repo.record_order(
            client_order_uid=ticker,
            run_id=None,
            thesis_id=None,
            t212_order_id=None,
            t212_ticker=ticker,
            side=side,
            order_type="MARKET",
            requested_notional_ccy=27868.4,
            quantity=1.0,
            limit_price=None,
            stop_price=None,
            status="NEW",
            reasoning="Moved the reserve.",
            raw_response={},
        )
    later = gate.evaluate_intents(
        [_weight("GOOGL_US_EQ", 3.0)], account=_account(), quotes=QUOTES, price_lookup=PRICES
    )
    assert [p.t212_ticker for p in later.approved] == ["GOOGL_US_EQ"]
    assert later.approved[0].notes == []


def test_the_sp500_fund_is_no_longer_a_place_to_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(UniverseManager, "is_regular_market_open", lambda *_, **__: (True, "open"))
    cfg = _config(tmp_path)
    universe = _universe(cfg)
    batch = RiskGatekeeper(cfg, universe.repo, universe).evaluate_intents(
        [_weight("SXR8d_EQ", 94.0)], account=_account(), quotes=QUOTES, price_lookup=PRICES
    )
    assert batch.approved == []
    assert "No APPROVED/HOLDING thesis" in batch.rejected[0].reason


@pytest.mark.asyncio
async def test_a_session_moves_the_reserve_out_of_the_sp500_fund(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def no_wait(_: float) -> None:
        return None

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("warrenbot.execution.executor.asyncio.sleep", no_wait)
    monkeypatch.setattr(UniverseManager, "is_regular_market_open", lambda *_, **__: (True, "open"))
    monkeypatch.setattr(
        "warrenbot.agents.pipeline.fetch_technical_regime",
        lambda symbol: type("Quote", (), {"last_price": PRICES[symbol]}),
    )
    cfg = _config(tmp_path)
    decision = AgentCycleDecision(
        executive_summary="Moved the reserve into the overnight-rate fund.",
        market_and_benchmark_commentary="Level with the index.",
        trade_intents=[_weight("DBXTd_EQ", 95.0), SELL_SP500_FUND],
        next_focus_summary="Wait for better prices.",
    )
    prompts: list[str] = []

    def decide(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        prompts.append(str(messages))
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, decision.model_dump(mode="json"))]
        )

    funds: list[dict[str, Any]] = [
        {"ticker": "SXR8d_EQ", "isin": "IE00B5BMR087", "name": "iShares Core S&P 500 (Acc)", "shortName": "SXR8"},
        {
            "ticker": "DBXTd_EQ",
            "isin": "LU0290358497",
            "name": "Xtrackers II EUR Overnight Rate Swap (Acc)",
            "shortName": "XEON",
        },
    ]
    empty = httpx.Response(200, json=[])
    with respx.mock(base_url=API, assert_all_called=False) as router:
        router.get("/equity/metadata/instruments").mock(
            return_value=httpx.Response(
                200,
                json=[{**f, "type": "ETF", "currencyCode": "EUR", "minTradeQuantity": 0.001} for f in funds],
            )
        )
        router.get("/equity/metadata/exchanges").mock(return_value=empty)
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
                    "totalValue": 29968.4,
                    "cash": {"availableToTrade": 2100.0, "reservedForOrders": 0.0, "inPies": 0.0},
                    "investments": {"totalCost": 27943.72, "currentValue": 27868.4, "unrealizedProfitLoss": -75.32},
                },
            )
        )
        router.get("/equity/portfolio").mock(
            return_value=httpx.Response(200, json=[SP500_FUND.model_dump(mode="json")])
        )
        router.get("/equity/orders").mock(return_value=empty)
        router.get("/equity/account/cash").mock(
            return_value=httpx.Response(200, json={"free": 29968.4})
        )
        orders = router.post("/equity/orders/market").mock(
            return_value=httpx.Response(200, json={"id": 1, "ticker": "X", "status": "NEW"})
        )
        async with httpx.AsyncClient(base_url=API) as http:
            report = await run_cycle(
                cfg,
                run_mode="MARKET_SESSION",
                trigger_source="pytest",
                model_override=FunctionModel(decide),
                http_client=http,
                quotes_override=QUOTES,
            )
        sale, purchase = (json.loads(call.request.content) for call in orders.calls)

    assert report.status == "COMPLETED"
    assert "waits in `DBXTd_EQ` (`XEON.DE`)" in prompts[0]
    assert "You still hold `SXR8d_EQ` (`SXR8.DE`)" in prompts[0]
    assert (sale["ticker"], sale["quantity"]) == ("SXR8d_EQ", -37.66)
    assert purchase["ticker"] == "DBXTd_EQ"
    assert 0.94 * 29968.4 < purchase["quantity"] * 151.2 < 0.95 * 29968.4
