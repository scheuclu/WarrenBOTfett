"""Tests for Trading212Client v0 API, order quantity signing, and UniverseManager."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import SecretStr

from warrenbot.broker.client import Trading212Client
from warrenbot.broker.universe import UniverseManager, t212_to_yfinance_symbol
from warrenbot.config import AppConfig, SecretsConfig
from warrenbot.db.repository import StateRepository


def test_t212_to_yfinance_symbol_translations() -> None:
    assert t212_to_yfinance_symbol("AAPL_US_EQ") == "AAPL"
    assert t212_to_yfinance_symbol("BRK_B_US_EQ") == "BRK-B"
    assert t212_to_yfinance_symbol("FB_US_EQ") == "META"
    assert t212_to_yfinance_symbol("SXR8d_EQ") == "SXR8.DE"
    assert t212_to_yfinance_symbol("5SPYl_EQ") == "5SPY.L"
    assert t212_to_yfinance_symbol("SAPd_EQ", "SAP") == "SAP.DE"


@pytest.mark.asyncio
async def test_trading212_client_snapshot_and_signed_orders(tmp_path: Path) -> None:
    cfg = AppConfig(
        home_dir=tmp_path,
        secrets=SecretsConfig(
            trading212_api_key=SecretStr("demo_key"),
            trading212_api_secret=SecretStr("demo_secret"),
        ),
    )

    with respx.mock(base_url="https://demo.trading212.com/api/v0") as router:
        router.get("/equity/account/summary").mock(
            return_value=httpx.Response(404, json={"error": "not enabled"})
        )
        router.get("/equity/account/cash").mock(
            return_value=httpx.Response(
                200,
                json={
                    "free": 2500.0,
                    "blocked": 0.0,
                    "invested": 7000.0,
                    "pieCash": 0.0,
                    "ppl": 500.0,
                    "result": 120.0,
                    "total": 10000.0,
                },
            )
        )
        router.get("/equity/account/info").mock(
            return_value=httpx.Response(200, json={"id": 99, "currencyCode": "EUR"})
        )
        router.get("/equity/portfolio").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "ticker": "AAPL_US_EQ",
                        "quantity": 10.0,
                        "averagePrice": 190.0,
                        "currentPrice": 215.0,
                        "ppl": 230.0,
                    }
                ],
            )
        )
        router.get("/equity/orders").mock(return_value=httpx.Response(200, json=[]))

        captured_bodies: list[dict] = []

        def _order_handler(request: httpx.Request) -> httpx.Response:
            import json

            body = json.loads(request.content.decode("utf-8"))
            captured_bodies.append(body)
            return httpx.Response(
                200,
                json={
                    "id": len(captured_bodies),
                    "ticker": body["ticker"],
                    "quantity": body["quantity"],
                    "status": "NEW",
                    "type": "MARKET",
                },
            )

        router.post("/equity/orders/market").mock(side_effect=_order_handler)

        async with Trading212Client(cfg, enable_pacing=False) as client:
            snap = await client.get_unified_snapshot()
            assert snap.currency == "EUR"
            assert snap.total_equity == 10000.0
            assert snap.free_cash == 2500.0
            assert len(snap.positions) == 1

            buy_ord = await client.place_market_order("MSFT_US_EQ", side="BUY", quantity=2.5)
            sell_ord = await client.place_market_order("AAPL_US_EQ", side="SELL", quantity=3.25)

            assert buy_ord.id == 1
            assert sell_ord.id == 2
            assert captured_bodies[0] == {"ticker": "MSFT_US_EQ", "quantity": 2.5}
            # Critical Trading 212 rule: SELL orders MUST carry negative quantity
            assert captured_bodies[1] == {"ticker": "AAPL_US_EQ", "quantity": -3.25}


def test_universe_resolution_and_market_hours(tmp_path: Path) -> None:
    repo = StateRepository(tmp_path / "u.db")
    uni = UniverseManager(repo)

    msft = uni.resolve("msft")
    assert msft is not None
    assert msft.t212_ticker == "MSFT_US_EQ"
    assert msft.sector == "Information Technology"

    brk = uni.resolve("BRK-B")
    assert brk is not None
    assert brk.t212_ticker == "BRK_B_US_EQ"

    # Wednesday 15:30 UTC (10:30 EST / 11:30 EDT) -> NYSE open
    open_wed = datetime(2026, 12, 16, 15, 30, tzinfo=UTC)
    is_open, _ = uni.is_regular_market_open("MSFT_US_EQ", at_utc=open_wed)
    assert is_open is True

    # Sunday 15:30 UTC -> NYSE closed
    closed_sun = datetime(2026, 12, 20, 15, 30, tzinfo=UTC)
    is_open_sun, _ = uni.is_regular_market_open("MSFT_US_EQ", at_utc=closed_sun)
    assert is_open_sun is False
