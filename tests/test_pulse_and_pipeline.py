"""End-to-end tests for PulseDispatcher self-triggering and Pydantic AI v2 run_cycle."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import SecretStr
from pydantic_ai.models.test import TestModel

from warrenbot.agents.pipeline import AgentCycleDecision, run_cycle
from warrenbot.benchmark.sp500 import BenchmarkMarketQuotes
from warrenbot.config import AppConfig, SecretsConfig
from warrenbot.db.repository import StateRepository
from warrenbot.scheduler.pulse import DispatchPayload, PulseDispatcher


def test_pulse_dispatcher_conditional_alert_wakeup_and_budget_guard(tmp_path: Path) -> None:
    cfg = AppConfig(home_dir=tmp_path)
    cfg.scheduler.max_llm_runs_per_day = 2
    repo = StateRepository(cfg.db_path)

    dispatched: list[DispatchPayload] = []

    def _fake_dispatch(_cfg: AppConfig, payload: DispatchPayload) -> tuple[bool, str]:
        dispatched.append(payload)
        return True, "Mock GitHub workflow_dispatch OK"

    def _fake_quotes(_symbols: list[str]) -> dict[str, dict[str, float]]:
        return {"NVDA": {"price": 114.5, "intraday_pct_change": -4.2}}

    # Arm a conditional dip alert: NVDA PRICE <= 118.0
    alert_id = repo.create_conditional_alert(
        yf_symbol="NVDA",
        metric="PRICE",
        operator="<=",
        threshold=118.0,
        objective="Evaluate NVDA pullback against approved thesis",
        expires_at_utc="2026-12-30T20:00:00Z",
    )

    pulse = PulseDispatcher(
        cfg, repo, dispatch_fn=_fake_dispatch, quote_fetcher=_fake_quotes
    )
    wed_16_utc = datetime(2026, 12, 16, 16, 5, tzinfo=UTC)
    res = pulse.tick(now_utc=wed_16_utc)

    assert alert_id in res.triggered_alerts
    assert res.dispatched is not None
    assert res.dispatched.run_mode == "TACTICAL_CHECK"
    assert "NVDA" in res.dispatched.custom_objective
    assert len(dispatched) == 1

    # Now simulate daily LLM cost ceiling exceeded -> next pending wakeup must be deferred!
    wid2 = repo.schedule_wakeup(
        wake_at_utc="2026-12-16T16:30:00Z",
        run_mode="TACTICAL_CHECK",
        objective="Follow-up check",
    )
    r_id = repo.start_agent_run(
        "r1", "MARKET_SESSION", started_at="2026-12-16T16:10:00+00:00"
    )
    repo.finish_agent_run(r_id, "COMPLETED", cost_usd=cfg.scheduler.max_daily_llm_cost_usd + 1.0)

    res_blocked = pulse.tick(now_utc=datetime(2026, 12, 16, 16, 45, tzinfo=UTC))
    assert res_blocked.dispatched is None
    assert any("cost ceiling reached" in n for n in res_blocked.notes)
    assert repo.get_wakeup(wid2).status == "PENDING"  # type: ignore[union-attr]


def test_published_schedule_is_what_the_scheduler_starts(tmp_path: Path) -> None:
    """The website tells visitors when the next session is, from `regular_sessions()`."""
    cfg = AppConfig(home_dir=tmp_path)
    started: list[tuple[str, str, int, str]] = []
    now = datetime(2026, 12, 14, tzinfo=UTC)  # a Monday

    def _fake_dispatch(_cfg: AppConfig, payload: DispatchPayload) -> tuple[bool, str]:
        if payload.run_mode != "SNAPSHOT_ONLY":
            started.append(
                (payload.trigger_source, payload.run_mode, now.weekday(), now.strftime("%H:%M"))
            )
        return True, "OK"

    pulse = PulseDispatcher(cfg, StateRepository(cfg.db_path), dispatch_fn=_fake_dispatch)
    for _ in range(7 * 24 * 12):
        pulse.tick(now_utc=now)
        now += timedelta(minutes=5)

    published = [
        (s["trigger_source"], s["run_mode"], weekday, s["time_utc"])
        for s in cfg.scheduler.regular_sessions()
        for weekday in s["weekdays"]
    ]
    assert sorted(started) == sorted(published)


@pytest.mark.asyncio
async def test_end_to_end_run_cycle_with_test_model_and_dashboard_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    cfg = AppConfig(
        home_dir=tmp_path / "wb_home",
        secrets=SecretsConfig(
            trading212_api_key=SecretStr("secret_t212_key_DO_NOT_LEAK"),
            trading212_api_secret=SecretStr("secret_t212_pass_DO_NOT_LEAK"),
        ),
    )
    cfg.risk.dry_run = True

    with respx.mock(base_url="https://demo.trading212.com/api/v0", assert_all_called=False) as router:
        router.get("/equity/metadata/instruments").mock(
            return_value=httpx.Response(
                200,
                json=[
                    {
                        "ticker": "MSFT_US_EQ",
                        "type": "STOCK",
                        "isin": "US5949181045",
                        "currencyCode": "USD",
                        "name": "Microsoft Corp.",
                        "shortName": "MSFT",
                        "minTradeQuantity": 0.001,
                    }
                ],
            )
        )
        router.get("/equity/metadata/exchanges").mock(return_value=httpx.Response(200, json=[]))
        router.get("/history/transactions").mock(
            return_value=httpx.Response(200, json={"items": [], "nextPagePath": None})
        )
        router.get("/history/dividends").mock(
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

        fixed_decision = AgentCycleDecision(
            executive_summary="Maintained disciplined posture; initialized research backlog and benchmarking.",
            market_and_benchmark_commentary="Portfolio inaugurated at 100.00 TWR parity with S&P 500 Total Return.",
            position_reviews=[],
            trade_intents=[],
            next_focus_summary="Screen high-FCF compounders in weekend DEEP_RESEARCH session.",
        )
        test_model = TestModel(
            call_tools=[],
            custom_output_args=fixed_decision.model_dump(mode="json"),
        )
        quotes = BenchmarkMarketQuotes(sp500_tr_usd=10800.0, eur_usd_rate=1.08)

        async with httpx.AsyncClient(base_url="https://demo.trading212.com/api/v0") as mock_http:
            report = await run_cycle(
                cfg,
                run_mode="MARKET_SESSION",
                trigger_source="pytest",
                model_override=test_model,
                http_client=mock_http,
                quotes_override=quotes,
            )

    assert report.status == "COMPLETED"
    assert report.analytics.bot_unit_nav == pytest.approx(100.0)
    assert report.analytics.sp500_unit_nav == pytest.approx(100.0)

    # Verify sanitized dashboard JSON was exported and contains ZERO secret substrings
    dash_file = tmp_path / cfg.reporting.dashboard_data_relpath
    assert dash_file.exists()
    raw_dash = dash_file.read_text(encoding="utf-8")
    assert "DO_NOT_LEAK" not in raw_dash
    parsed = json.loads(raw_dash)
    assert parsed["analytics"]["bot_unit_nav"] == 100.0
    assert len(parsed["recent_runs"]) == 1
    assert parsed["regular_sessions"] == cfg.scheduler.regular_sessions()
    assert len(parsed["episodic_memories"]) == 1


@pytest.mark.asyncio
async def test_red_team_resilience_fails_closed_on_503_spike(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import warrenbot.agents.pipeline as pipeline_mod
    from warrenbot.config import LLMConfig

    assert "google:gemini-4-hydrogen" in LLMConfig().primary_fallbacks

    calls = 0

    async def fake_fail(**kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise RuntimeError("503 UNAVAILABLE: experiencing high demand")

    async def fast_sleep(_sec: float) -> None:
        return None

    monkeypatch.setattr(pipeline_mod, "run_red_team_review", fake_fail)
    monkeypatch.setattr(pipeline_mod.asyncio, "sleep", fast_sleep)

    review, in_t, out_t, cost = await pipeline_mod._run_red_team_with_resilience(
        model="dummy",
        symbol="MSFT",
        proposed_weight_pct=8.0,
        bull_case="Enterprise cloud compounding",
        fair_value_estimate=490.0,
        fundamentals_summary="{}",
        technicals_summary="{}",
    )
    assert calls == 2
    assert review.verdict == "REJECT"
    assert review.recommended_max_weight_pct == 0.0
    assert in_t == 0 and out_t == 0 and cost == 0.0


def test_stale_config_toml_migration_and_zero_token_failure_budget(tmp_path: Path) -> None:
    from warrenbot.config import load_config

    wb_home = tmp_path / "wb_home"
    wb_home.mkdir()
    (wb_home / "config.toml").write_text(
        '[strategy]\nreserve_mode = "sp500_etf_parking"\nparking_etf_t212_ticker = "5SPYl_EQ"\n\n'
        '[llm]\nprimary_fallbacks = ["google:gemini-4-neon", "google:gemini-4-helium"]\n'
        'fast_fallbacks = ["google:gemini-3.8-flash"]\n',
        encoding="utf-8",
    )
    cfg = load_config(home_dir=wb_home, workspace_dir=tmp_path)
    assert cfg.strategy.reserve_mode == "money_market"
    assert cfg.strategy.reserve_ticker == "DBXTd_EQ"
    assert cfg.llm.primary_fallbacks == [
        "google:gemini-4-neon",
        "google:gemini-4-hydrogen",
        "google:gemini-4-helium",
    ]
    assert cfg.llm.fast_fallbacks[0] == "google:gemini-4-hydrogen"

    repo = StateRepository(cfg.db_path)
    rid = repo.start_agent_run("r_fail", "MARKET_SESSION", started_at="2026-12-22T15:00:00+00:00")
    repo.finish_agent_run(rid, "FAILED", input_tokens=0, cost_usd=0.0, error_message="429 spend cap")
    usage = repo.get_today_llm_usage(utc_date_prefix="2026-12-22")
    assert usage["llm_runs"] == 0
