"""End-to-end stateful Pydantic AI v2 investment cycle orchestrator."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.fallback import FallbackModel

from warrenbot.agents.red_team import RedTeamReview, run_red_team_review
from warrenbot.benchmark.sp500 import (
    BenchmarkMarketQuotes,
    PerformanceAnalytics,
    ShadowSP500Engine,
    compute_performance_analytics,
    fetch_benchmark_quotes,
)
from warrenbot.broker.client import Trading212Client
from warrenbot.broker.models import UnifiedAccountSnapshot
from warrenbot.broker.universe import UniverseManager
from warrenbot.config import AppConfig, StrategyConfig
from warrenbot.db.memory import MemoryStore, build_cognitive_briefing, make_gemini_embedder
from warrenbot.db.repository import (
    ResearchTaskRecord,
    StateRepository,
    StrategicPlanRecord,
    ThesisRecord,
)
from warrenbot.db.schema import RunLock, checkpoint_db
from warrenbot.execution.executor import ExecutionReport, OrderExecutor, describe_differences
from warrenbot.execution.risk_gate import (
    RiskEvaluationBatch,
    RiskGatekeeper,
    TradeIntent,
)
from warrenbot.intelligence.fundamentals import fetch_company_fundamentals
from warrenbot.intelligence.market_data import (
    fetch_macro_and_sector_snapshot,
    fetch_technical_regime,
)
from warrenbot.intelligence.news import fetch_incremental_news
from warrenbot.reporting.dashboard_export import export_dashboard_bundle
from warrenbot.reporting.notifications import send_run_notification

RunModeLiteral = Literal[
    "SNAPSHOT_ONLY",
    "TACTICAL_CHECK",
    "MARKET_SESSION",
    "DEEP_RESEARCH",
]


class PositionReviewNote(BaseModel):
    ticker: str
    stance: Literal["HOLD", "ADD", "TRIM", "EXIT", "WATCH"]
    commentary: str


class AgentCycleDecision(BaseModel):
    executive_summary: str = Field(
        description=(
            "Concise executive summary of portfolio posture, key findings, and the trades you propose. "
            "Orders are sent after you finish and can still fail, so write 'Plan to buy ...', never 'Bought ...'."
        )
    )
    market_and_benchmark_commentary: str = Field(
        description="Assessment of macro regime and current attribution/alpha vs. the S&P 500 Total Return benchmark."
    )
    position_reviews: list[PositionReviewNote] = Field(
        default_factory=list,
        description="Brief thesis-grounded status check for held positions or focus candidates.",
    )
    trade_intents: list[TradeIntent] = Field(
        default_factory=list,
        description="Zero or more portfolio trade intents. Leave empty when patient holding is optimal.",
    )
    next_focus_summary: str = Field(
        description="Long-term plan priorities and why any self-wakeups or conditional alerts were scheduled."
    )


class CycleRunReport(BaseModel):
    run_id: int
    run_uid: str
    run_mode: str
    status: str
    analytics: PerformanceAnalytics
    decision: AgentCycleDecision | None = None
    risk_batch: RiskEvaluationBatch | None = None
    execution: ExecutionReport | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


@dataclass
class AgentDeps:
    config: AppConfig
    repo: StateRepository
    memory: MemoryStore
    universe: UniverseManager
    account: UnifiedAccountSnapshot
    quotes: BenchmarkMarketQuotes
    run_id: int
    red_team_model: Any
    observed_prices: dict[str, float] = field(default_factory=dict)
    red_teamed_symbols: set[str] = field(default_factory=set)
    extra_in_tokens: int = 0
    extra_out_tokens: int = 0
    extra_cost_usd: float = 0.0


PORTFOLIO_MANAGER_INSTRUCTIONS = """
You are **WarrenBOTfett v2**, a stateful, long-horizon autonomous equity investor managing a real-world portfolio on Trading 212 with one overarching scoreboard: **outperforming the S&P 500 Total Return Index net of fees and FX friction over multi-quarter/multi-year horizons**.

### Core Operating Doctrines
1. **Patience & Low Turnover Beat Noise**: Over-trading bleeds bid-ask spread and 15 bps cross-currency FX fees on Trading 212. Doing nothing (`trade_intents = []`) on an ordinary day when your theses remain intact is a hallmark of discipline.
2. **No Single-Stock Buy Without a Living Thesis & Red-Team Survival**:
   - Before proposing any `BUY` / `SET_TARGET_WEIGHT` increase on an individual company stock, you MUST ensure an `APPROVED` or `HOLDING` thesis exists via `upsert_investment_thesis` with concrete fair value, bull/bear cases, and **falsifiable invalidation rules**.
   - For any new individual company position or target weight >= 3%, call `run_red_team_critique` first so the Devil's Advocate challenges your assumptions. (The reserve fund needs neither 10-K fundamentals nor `run_red_team_critique`.)
3. **Let Money Wait Where the Reserve Rule Puts It**: Your briefing has a Reserve Rule that says where money that is not in a company waits. When a BUY needs more cash, the executor sells part of the reserve fund for you. Only buy an individual company when its expected risk-adjusted return clearly exceeds the S&P 500, and NEVER buy leveraged ETPs like `5SPYl_EQ` / `3SPYl_EQ`.
4. **Cumulative Institutional Memory & Multi-Day Planning**:
   - Use `manage_research_task` to maintain a multi-day research backlog (sector screens, 10-K deep dives, post-mortems) and record concrete findings as you complete steps.
   - Use `record_episodic_memory` (`LESSON_LEARNED`, `EARNINGS_NOTE`, `COUNTERFACTUAL`, `POST_MORTEM`) whenever you learn something reusable for future runs.
5. **Proactive Self-Scheduling (Zero-Token Alerts > Blind Polling)**:
   - Prefer `arm_conditional_price_alert` (e.g., wake me up ONLY if `MSFT <= 395.0` entry target or `NVDA <= 112.0` thesis review) so the Mac Mini monitors prices at zero LLM cost.
   - Use `schedule_self_wakeup` for known calendar catalysts (e.g., 15 minutes after NYSE open the morning after a portfolio holding's earnings release, or to verify a limit order before market close).
6. **Market Hours Discipline**: Never submit a `MARKET` order for a US stock when NYSE/NASDAQ regular hours (09:30-16:00 ET) are closed; either place a `LIMIT` order with a disciplined price or schedule a wakeup during regular US market hours.
7. **Orders Come After You**: Your `trade_intents` are checked and sent only once you have finished, and Trading 212 rejects a single order worth more than about 95% of free cash, so larger BUYs are scaled down to fit. A memory that says an order failed or was blocked means that trade did not happen, whatever the rest of it says.
"""


async def _run_red_team_with_resilience(
    *,
    model: Any,
    symbol: str,
    proposed_weight_pct: float,
    bull_case: str,
    fair_value_estimate: float | None,
    fundamentals_summary: str,
    technicals_summary: str,
) -> tuple[RedTeamReview, int, int, float]:
    """Run Red-Team review with backoff retry and conservative fail-closed degradation on 503/429 spikes."""
    for attempt in range(2):
        try:
            return await run_red_team_review(
                model=model,
                symbol=symbol,
                proposed_weight_pct=proposed_weight_pct,
                bull_case=bull_case,
                fair_value_estimate=fair_value_estimate,
                fundamentals_summary=fundamentals_summary,
                technicals_summary=technicals_summary,
            )
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit, asyncio.CancelledError)):
                raise
            if attempt == 0:
                await asyncio.sleep(3.0)
                continue
            err_tag = str(exc).splitlines()[0][:180]
            return (
                RedTeamReview(
                    symbol=symbol,
                    verdict="REJECT",
                    fatal_flaws=[
                        f"Red-Team critic temporarily unavailable across fallback chain ({err_tag}); deferring un-reviewed BUY out of caution."
                    ],
                    valuation_critique="Deferred due to temporary upstream LLM unavailability.",
                    recommended_max_weight_pct=0.0,
                    suggested_invalidation_rule="Re-evaluate once Red-Team review completes in a subsequent session.",
                ),
                0,
                0,
                0.0,
            )
    raise RuntimeError("Unreachable")


async def _run_portfolio_agent_with_retry(
    agent: Agent[AgentDeps, AgentCycleDecision],
    *,
    user_prompt: str,
    deps: AgentDeps,
    model: Any,
) -> Any:
    """Execute the primary portfolio agent with backoff retry across transient upstream 503 spikes."""
    for attempt in range(2):
        try:
            return await agent.run(user_prompt, deps=deps, model=model)
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit, asyncio.CancelledError)) or attempt > 0:
                raise
            await asyncio.sleep(4.0)
    raise RuntimeError("Unreachable")


def build_portfolio_agent() -> Agent[AgentDeps, AgentCycleDecision]:
    agent = Agent(
        deps_type=AgentDeps,
        output_type=AgentCycleDecision,
        instructions=PORTFOLIO_MANAGER_INSTRUCTIONS,
        defer_model_check=True,
        name="warrenbot_portfolio_manager",
    )

    @agent.tool
    def screen_sp500_universe(
        ctx: RunContext[AgentDeps],
        query: str = "",
        sector: str = "",
        sp500_only: bool = True,
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        """Search tradeable S&P 500 stocks (or all Trading 212 instruments/ETFs if `sp500_only=False`) by name, symbol, or GICS sector."""
        items = ctx.deps.universe.search_universe(
            query=query, sector=sector, sp500_only=sp500_only, limit=min(limit, 50)
        )
        return [i.model_dump() for i in items]

    @agent.tool
    async def inspect_fundamentals_and_sec_filings(
        ctx: RunContext[AgentDeps], symbol: str
    ) -> dict[str, Any]:
        """Fetch valuation multiples, margins, FCF yield, earnings date, and multi-year SEC 10-K GAAP history."""
        inst = ctx.deps.universe.resolve(symbol)
        yf_sym = inst.yf_symbol if inst else symbol
        try:
            fund = await asyncio.to_thread(
                fetch_company_fundamentals,
                yf_sym,
                ctx.deps.config.cache_dir,
                ctx.deps.config.reporting.sec_user_agent,
            )
            if fund.current_price and fund.current_price > 0:
                ctx.deps.observed_prices[fund.symbol.upper()] = fund.current_price
            return fund.model_dump()
        except Exception as exc:
            return {"symbol": symbol, "resolved_yf_symbol": yf_sym, "error": str(exc)}

    @agent.tool
    async def inspect_price_and_technical_regime(
        ctx: RunContext[AgentDeps], symbol: str
    ) -> dict[str, Any]:
        """Fetch 1d/1m/3m/1y returns, relative strength vs SPY, 50/200-DMA distance, RSI-14, and 52w drawdown."""
        inst = ctx.deps.universe.resolve(symbol)
        yf_sym = inst.yf_symbol if inst else symbol
        try:
            tech = await asyncio.to_thread(fetch_technical_regime, yf_sym)
        except Exception as exc:
            return {
                "symbol": symbol,
                "resolved_yf_symbol": yf_sym,
                "error": f"{exc}. Verify the Trading 212 ticker via `screen_sp500_universe(query=..., sp500_only=False)` (e.g. `SXR8d_EQ` -> `SXR8.DE`).",
            }
        ctx.deps.observed_prices[tech.symbol.upper()] = tech.last_price
        is_open, sched_note = ctx.deps.universe.is_regular_market_open(
            inst.t212_ticker if inst else f"{yf_sym}_US_EQ"
        )
        payload = tech.model_dump()
        if inst is not None:
            payload["t212_ticker"] = inst.t212_ticker
            payload["instrument_currency"] = inst.currency_code
        payload["exchange_regular_session_open"] = is_open
        payload["exchange_schedule_note"] = sched_note
        return payload

    @agent.tool
    async def inspect_macro_and_sector_rotation(ctx: RunContext[AgentDeps]) -> dict[str, Any]:
        """Fetch VIX, US 10Y/3M Treasury curve, EUR/USD, SPY vs 200-DMA, and 11 GICS sector momentum rankings."""
        try:
            snap = await asyncio.to_thread(fetch_macro_and_sector_snapshot)
            return snap.model_dump()
        except Exception as exc:
            return {"error": str(exc)}

    @agent.tool
    async def fetch_company_news(ctx: RunContext[AgentDeps], symbol: str) -> dict[str, Any]:
        """Fetch fresh deduplicated news articles for a symbol (filtering out articles seen in prior runs)."""
        inst = ctx.deps.universe.resolve(symbol)
        yf_sym = inst.yf_symbol if inst else symbol
        fh_key = (
            ctx.deps.config.secrets.finnhub_api_key.get_secret_value()
            if ctx.deps.config.secrets.finnhub_api_key
            else None
        )
        try:
            digest = await asyncio.to_thread(
                fetch_incremental_news, ctx.deps.repo, yf_sym, fh_key
            )
            return digest.model_dump()
        except Exception as exc:
            return {"symbol": symbol, "resolved_yf_symbol": yf_sym, "error": str(exc)}

    @agent.tool
    def search_episodic_memory(
        ctx: RunContext[AgentDeps], query: str, tickers: list[str] | None = None
    ) -> list[dict[str, Any]]:
        """Hybrid FTS5 + semantic vector search over past decisions, earnings notes, and lessons learned."""
        records = ctx.deps.memory.search(query=query, tickers=tickers, limit=8)
        return [r.model_dump() for r in records]

    @agent.tool
    def record_episodic_memory(
        ctx: RunContext[AgentDeps],
        memory_type: Literal[
            "DECISION",
            "EARNINGS_NOTE",
            "POST_MORTEM",
            "COUNTERFACTUAL",
            "LESSON_LEARNED",
            "MACRO_OBSERVATION",
        ],
        title: str,
        summary: str,
        related_tickers: list[str] | None = None,
        importance_score: float = 0.7,
    ) -> dict[str, Any]:
        """Store a durable episodic memory, counterfactual pass, or post-mortem lesson in SQLite."""
        mem_id = ctx.deps.memory.add_memory(
            memory_type=memory_type,
            title=title,
            summary=summary,
            related_tickers=related_tickers,
            importance_score=importance_score,
            run_id=ctx.deps.run_id,
        )
        return {"memory_id": mem_id, "status": "stored"}

    @agent.tool
    async def run_red_team_critique(
        ctx: RunContext[AgentDeps],
        symbol: str,
        proposed_weight_pct: float,
        bull_case: str,
        fair_value_estimate: float | None = None,
    ) -> dict[str, Any]:
        """Invoke the independent Devil's Advocate critic to stress-test a proposed single-stock BUY candidate."""
        inst = ctx.deps.universe.resolve(symbol)
        yf_sym = inst.yf_symbol if inst else symbol.upper()
        if inst is not None and ctx.deps.config.strategy.is_reserve(inst.t212_ticker):
            ctx.deps.red_teamed_symbols.add(yf_sym.upper())
            return RedTeamReview(
                symbol=yf_sym,
                verdict="APPROVE",
                fatal_flaws=[],
                valuation_critique="The reserve fund is not a company, so it needs no valuation critique.",
                recommended_max_weight_pct=15.0,
                suggested_invalidation_rule="Rotate out as higher-conviction single-stock opportunities clear Red-Team hurdles.",
            ).model_dump()

        fund = await asyncio.to_thread(
            fetch_company_fundamentals,
            yf_sym,
            ctx.deps.config.cache_dir,
            ctx.deps.config.reporting.sec_user_agent,
        )
        if fund.current_price and fund.current_price > 0:
            ctx.deps.observed_prices[fund.symbol.upper()] = fund.current_price
        try:
            tech = await asyncio.to_thread(fetch_technical_regime, yf_sym)
            ctx.deps.observed_prices[tech.symbol.upper()] = tech.last_price
            tech_json = tech.model_dump_json()
        except Exception as exc:
            tech_json = f"Technicals unavailable: {exc}"

        review, in_t, out_t, cost = await _run_red_team_with_resilience(
            model=ctx.deps.red_team_model,
            symbol=yf_sym,
            proposed_weight_pct=proposed_weight_pct,
            bull_case=bull_case,
            fair_value_estimate=fair_value_estimate,
            fundamentals_summary=fund.model_dump_json(),
            technicals_summary=tech_json,
        )
        ctx.deps.extra_in_tokens += in_t
        ctx.deps.extra_out_tokens += out_t
        ctx.deps.extra_cost_usd += cost
        ctx.deps.red_teamed_symbols.add(yf_sym.upper())
        return review.model_dump()

    @agent.tool
    def upsert_investment_thesis(
        ctx: RunContext[AgentDeps],
        symbol: str,
        status: Literal["WATCHING", "APPROVED", "HOLDING", "TRIMMING", "EXITED", "INVALIDATED"],
        conviction: int,
        target_weight_pct: float,
        bull_case: str,
        bear_case: str,
        invalidation_rules: str,
        fair_value_estimate: float | None = None,
        entry_price_target: float | None = None,
        catalysts: list[str] | None = None,
        red_team_verdict: str = "",
        time_horizon_months: int = 12,
        change_summary: str = "Updated thesis",
    ) -> dict[str, Any]:
        """Create or update a living stock thesis in SQLite. Required (`APPROVED`/`HOLDING`) before any stock BUY."""
        inst = ctx.deps.universe.resolve(symbol)
        if inst is None:
            return {"error": f"Symbol '{symbol}' could not be mapped to a Trading 212 instrument."}
        rec = ThesisRecord(
            t212_ticker=inst.t212_ticker,
            yf_symbol=inst.yf_symbol,
            company_name=inst.name,
            sector=inst.sector,
            status=status,
            conviction=max(1, min(5, conviction)),
            target_weight_pct=max(0.0, min(15.0, target_weight_pct)),
            entry_price_target=entry_price_target,
            fair_value_estimate=fair_value_estimate,
            currency=inst.currency_code,
            time_horizon_months=time_horizon_months,
            bull_case=bull_case,
            bear_case=bear_case,
            catalysts=catalysts or [],
            invalidation_rules=invalidation_rules,
            red_team_verdict=red_team_verdict,
        )
        tid = ctx.deps.repo.upsert_thesis(
            rec, run_id=ctx.deps.run_id, change_summary=change_summary
        )
        return {"thesis_id": tid, "t212_ticker": inst.t212_ticker, "status": status}

    @agent.tool
    def manage_research_task(
        ctx: RunContext[AgentDeps],
        action: Literal["CREATE", "UPDATE", "COMPLETE", "CANCEL"],
        task_id: int | None = None,
        title: str = "",
        category: Literal[
            "SCREENING", "DEEP_DIVE", "PORTFOLIO_REVIEW", "POST_MORTEM", "MACRO"
        ] = "DEEP_DIVE",
        priority: int = 3,
        related_tickers: list[str] | None = None,
        checklist: list[str] | None = None,
        findings_note: str | None = None,
    ) -> dict[str, Any]:
        """Create or update multi-day research backlog tasks so long-term plans persist across runs."""
        if action == "CREATE":
            if not title.strip():
                return {"error": "title is required when action == 'CREATE'"}
            new_id = ctx.deps.repo.create_research_task(
                ResearchTaskRecord(
                    title=title.strip(),
                    category=category,
                    status="PENDING",
                    priority=max(1, min(5, priority)),
                    related_tickers=related_tickers or [],
                    checklist=checklist or [],
                    findings_markdown=findings_note or "",
                )
            )
            return {"task_id": new_id, "status": "PENDING"}

        if task_id is None:
            return {"error": "task_id is required for UPDATE/COMPLETE/CANCEL"}
        status_map = {
            "UPDATE": "IN_PROGRESS",
            "COMPLETE": "DONE",
            "CANCEL": "CANCELLED",
        }
        ok = ctx.deps.repo.update_research_task(
            task_id,
            status=status_map[action],
            findings_append=findings_note,
            checklist=checklist,
        )
        return {"task_id": task_id, "updated": ok, "status": status_map[action]}

    @agent.tool
    def update_strategic_plan(
        ctx: RunContext[AgentDeps],
        period_label: str,
        macro_regime_view: str,
        target_cash_buffer_pct: float,
        sector_tilts: dict[str, str],
        active_rules_summary: str,
    ) -> dict[str, Any]:
        """Update the multi-month portfolio strategic plan (macro regime, cash buffer, sector tilts)."""
        pid = ctx.deps.repo.upsert_strategic_plan(
            StrategicPlanRecord(
                period_label=period_label,
                macro_regime_view=macro_regime_view,
                target_cash_buffer_pct=max(0.0, min(50.0, target_cash_buffer_pct)),
                sector_tilts=sector_tilts,
                active_rules_summary=active_rules_summary,
            )
        )
        return {"plan_id": pid, "period_label": period_label}

    @agent.tool
    def schedule_self_wakeup(
        ctx: RunContext[AgentDeps],
        wake_at_utc: str,
        run_mode: Literal["TACTICAL_CHECK", "MARKET_SESSION", "DEEP_RESEARCH"],
        objective: str,
        priority: int = 3,
        context_tickers: list[str] | None = None,
    ) -> dict[str, Any]:
        """Schedule a future GitHub Actions run of yourself at an ISO-8601 UTC timestamp (e.g. '2026-12-21T14:45:00Z')."""
        try:
            dt = datetime.fromisoformat(wake_at_utc.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            dt_utc = dt.astimezone(UTC)
        except ValueError as exc:
            return {"error": f"Invalid ISO-8601 timestamp '{wake_at_utc}': {exc}"}

        min_future = datetime.now(UTC) + timedelta(
            minutes=ctx.deps.config.scheduler.min_cooldown_minutes
        )
        if dt_utc < min_future:
            dt_utc = min_future

        wid = ctx.deps.repo.schedule_wakeup(
            wake_at_utc=dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            run_mode=run_mode,
            objective=objective,
            priority=max(1, min(5, priority)),
            context_tickers=context_tickers or [],
            created_by_run_id=ctx.deps.run_id,
        )
        return {
            "wakeup_id": wid,
            "wake_at_utc": dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "run_mode": run_mode,
        }

    @agent.tool
    def arm_conditional_price_alert(
        ctx: RunContext[AgentDeps],
        symbol: str,
        metric: Literal["PRICE", "INTRADAY_PCT_CHANGE"],
        operator: Literal["<=", ">="],
        threshold: float,
        objective: str,
        expires_in_hours: int = 168,
    ) -> dict[str, Any]:
        """Arm a zero-LLM-token conditional watcher checked every 60s by the Mac Mini pulse daemon."""
        inst = ctx.deps.universe.resolve(symbol)
        yf_sym = inst.yf_symbol if inst else symbol.upper().strip()
        exp = datetime.now(UTC) + timedelta(hours=max(1, min(720, expires_in_hours)))
        aid = ctx.deps.repo.create_conditional_alert(
            yf_symbol=yf_sym,
            metric=metric,
            operator=operator,
            threshold=threshold,
            objective=objective,
            expires_at_utc=exp.strftime("%Y-%m-%dT%H:%M:%SZ"),
            created_by_run_id=ctx.deps.run_id,
        )
        return {"alert_id": aid, "yf_symbol": yf_sym, "expires_at_utc": exp.isoformat()}

    @agent.tool
    def cancel_scheduled_wakeup(ctx: RunContext[AgentDeps], wakeup_id: int) -> dict[str, Any]:
        """Cancel a pending scheduled wakeup by ID."""
        ok = ctx.deps.repo.update_wakeup_status(wakeup_id, "CANCELLED")
        return {"wakeup_id": wakeup_id, "cancelled": ok}

    return agent


def _format_portfolio_state(
    account: UnifiedAccountSnapshot,
    universe: UniverseManager,
    quotes: BenchmarkMarketQuotes,
    gatekeeper: RiskGatekeeper,
) -> tuple[str, dict[str, float], list[str]]:
    """Format current holdings & pending orders into Markdown and return price map + held symbols."""
    price_map: dict[str, float] = {}
    held_symbols: list[str] = []
    lines = [
        f"## Current Trading 212 Account State (`{account.currency}`)",
        f"- **Total Equity**: `{account.total_equity:.2f} {account.currency}` | "
        f"**Free Cash**: `{account.free_cash:.2f} {account.currency}` | "
        f"**Blocked in Orders**: `{account.blocked_cash:.2f} {account.currency}`",
    ]
    if not account.positions:
        lines.append("- **Open Positions**: *None (100% cash)*")
    else:
        lines.append("- **Open Positions**:")
        for p in account.positions:
            inst = universe.resolve(p.ticker)
            yf_sym = inst.yf_symbol if inst else p.ticker
            inst_ccy = inst.currency_code if inst else "USD"
            sector = inst.sector if inst else "Unknown"
            held_symbols.append(yf_sym)
            if p.currentPrice > 0:
                price_map[yf_sym.upper()] = p.currentPrice
                price_map[p.ticker.upper()] = p.currentPrice
            px_ccy = gatekeeper._inst_price_to_account_ccy(
                p.currentPrice, inst_ccy, account.currency, quotes
            )
            mv_ccy = p.quantity * px_ccy
            wt_pct = (mv_ccy / account.total_equity * 100.0) if account.total_equity > 0 else 0.0
            lines.append(
                f"  - `{p.ticker}` (`{yf_sym}`, {sector}): qty=`{p.quantity:.4f}`, "
                f"avgPx=`{p.averagePrice:.2f} {inst_ccy}`, curPx=`{p.currentPrice:.2f} {inst_ccy}`, "
                f"val=`{mv_ccy:.2f} {account.currency}` (**{wt_pct:.2f}% NAV**), "
                f"uPnL=`{p.ppl:+.2f} {account.currency}`"
            )

    if account.open_orders:
        lines.append("- **Pending Open Orders**:")
        for o in account.open_orders:
            lines.append(
                f"  - Order `{o.id}`: `{o.type}` `{o.ticker}` qty=`{o.quantity}` "
                f"limit=`{o.limitPrice}` status=`{o.status}`"
            )
    return "\n".join(lines), price_map, held_symbols


def format_reserve_rule(
    strategy: StrategyConfig, account: UnifiedAccountSnapshot, universe: UniverseManager
) -> str:
    """Say where money waits. It comes from the settings, so it outranks the plan and notes the agent wrote itself."""

    def label(t212_ticker: str) -> str:
        inst = universe.resolve(t212_ticker)
        return f"`{t212_ticker}` (`{inst.yf_symbol}`)" if inst else f"`{t212_ticker}`"

    reserve = strategy.reserve_ticker
    if strategy.reserve_mode == "money_market" and reserve:
        where = (
            f"Money that is not in a company waits in {label(reserve)}, a euro overnight-rate fund that behaves like "
            "cash: it earns about the euro overnight rate and its price barely moves. Do not put it in an index fund. "
            "Trailing the S&P 500 while you wait is expected, and never a reason to pay more for a company."
        )
    elif strategy.reserve_mode == "sp500" and reserve:
        where = f"Money that is not in a company waits in {label(reserve)}, a plain S&P 500 fund bought in euros."
    else:
        where = "Money that is not in a company stays in cash. Do not put it in a fund."
    lines = [
        "## Reserve Rule",
        f"- {where}",
        "- This is a setting, not your decision. It replaces whatever the Strategic Plan, your memories or your tasks "
        "say about reserves, cash drag or index funds. If the plan disagrees, correct it with `update_strategic_plan`.",
    ]
    for position in account.positions:
        if position.quantity <= 0 or not strategy.is_former_reserve(position.ticker):
            continue
        is_open, _ = universe.is_regular_market_open(position.ticker)
        steps = f"return `EXIT_POSITION` for `{position.ticker}`"
        if reserve:
            steps += f" and `SET_TARGET_WEIGHT` for `{reserve}`, sized to hold the whole reserve"
        steps += ", as `MARKET` orders"
        when = (
            f"Its exchange is open, so move it now: {steps}."
            if is_open
            else f"Its exchange is closed, so leave it for now. In the next session while it is open, {steps}."
        )
        lines.append(f"- You still hold {label(position.ticker)}, where the reserve used to wait. {when}")
    return "\n".join(lines)


async def run_cycle(
    config: AppConfig,
    *,
    run_mode: RunModeLiteral = "MARKET_SESSION",
    trigger_source: str = "manual",
    wakeup_id: int | None = None,
    alert_id: int | None = None,
    custom_objective: str = "",
    model_override: Any | None = None,
    red_team_model_override: Any | None = None,
    http_client: Any | None = None,
    quotes_override: BenchmarkMarketQuotes | None = None,
) -> CycleRunReport:
    """Execute one complete locked WarrenBOTfett cycle (reconcile -> benchmark -> reason -> gate -> execute -> export)."""
    config.ensure_directories()
    repo = StateRepository(config.db_path, embedding_dim=config.llm.embedding_dim)
    gemini_key = (
        config.secrets.gemini_api_key.get_secret_value()
        if config.secrets.gemini_api_key
        else None
    )
    memory = MemoryStore(
        repo,
        embed_fn=make_gemini_embedder(
            gemini_key, config.llm.embedding_model, config.llm.embedding_dim
        ),
    )
    universe = UniverseManager(repo)
    benchmark_engine = ShadowSP500Engine(repo, config)
    gatekeeper = RiskGatekeeper(config, repo, universe)
    executor = OrderExecutor(config, repo, universe, gatekeeper)

    run_uid = f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
    focus_tickers: list[str] = []
    objective = custom_objective
    if wakeup_id is not None:
        wk = repo.get_wakeup(wakeup_id)
        if wk:
            objective = objective or wk.objective
            focus_tickers = wk.context_tickers
    if alert_id is not None:
        for al in repo.list_conditional_alerts(statuses=["ARMED"]):
            if al.id == alert_id:
                objective = objective or f"Conditional alert #{al.id}: {al.objective}"
                focus_tickers = list(dict.fromkeys([*focus_tickers, al.yf_symbol]))
                repo.update_alert_check(al.id, al.threshold, status="TRIGGERED")
                break

    chosen_model_name = (
        "none"
        if run_mode == "SNAPSHOT_ONLY"
        else (
            config.llm.fast_model
            if run_mode == "TACTICAL_CHECK"
            else config.llm.primary_model
        )
    )

    with RunLock(config.lock_path):
        if wakeup_id is not None:
            repo.update_wakeup_status(wakeup_id, "DISPATCHED")
        run_id = repo.start_agent_run(
            run_uid=run_uid,
            run_mode=run_mode,
            trigger_source=trigger_source,
            wakeup_id=wakeup_id,
            model_used=str(model_override or chosen_model_name),
        )
        try:
            async with Trading212Client(
                config,
                http_client=http_client,
                enable_pacing=(http_client is None),
            ) as client:
                await universe.sync_from_broker(
                    client, ttl_hours=config.broker.instrument_cache_ttl_hours
                )
                await benchmark_engine.sync_broker_cash_flows_and_dividends(client)
                account = await client.get_unified_snapshot()
                quotes = quotes_override or await asyncio.to_thread(fetch_benchmark_quotes, config)
                benchmark_engine.record_snapshot(account, quotes)
                analytics = compute_performance_analytics(repo.list_nav_snapshots())

                if run_mode == "SNAPSHOT_ONLY":
                    summary_md = (
                        f"Snapshot completed: NAV={analytics.total_nav:.2f} {analytics.account_ccy}, "
                        f"Bot Unit NAV={analytics.bot_unit_nav:.2f} vs S&P 500={analytics.sp500_unit_nav:.2f} "
                        f"(Alpha={analytics.cumulative_alpha_pct:+.2f}%)."
                    )
                    repo.finish_agent_run(run_id, "COMPLETED", summary_markdown=summary_md)
                    if wakeup_id is not None:
                        repo.update_wakeup_status(wakeup_id, "COMPLETED")
                    if config.reporting.auto_export_dashboard:
                        export_dashboard_bundle(config, repo, memory)
                    return CycleRunReport(
                        run_id=run_id,
                        run_uid=run_uid,
                        run_mode=run_mode,
                        status="COMPLETED",
                        analytics=analytics,
                    )

                portfolio_md, price_map, held_symbols = _format_portfolio_state(
                    account, universe, quotes, gatekeeper
                )
                briefing_md = build_cognitive_briefing(
                    repo,
                    memory,
                    run_mode=run_mode,
                    trigger_objective=objective,
                    held_tickers=held_symbols,
                    focus_tickers=focus_tickers,
                    benchmark_summary=analytics.model_dump(),
                )

                if model_override is not None:
                    active_model: Any = model_override
                elif run_mode == "TACTICAL_CHECK":
                    dedup_fast = [
                        m for m in config.llm.fast_fallbacks if m != config.llm.fast_model
                    ]
                    active_model = (
                        FallbackModel(config.llm.fast_model, *dedup_fast)
                        if dedup_fast
                        else config.llm.fast_model
                    )
                else:
                    dedup_pri = [
                        m for m in config.llm.primary_fallbacks if m != config.llm.primary_model
                    ]
                    active_model = (
                        FallbackModel(config.llm.primary_model, *dedup_pri)
                        if dedup_pri
                        else config.llm.primary_model
                    )

                if red_team_model_override is not None or model_override is not None:
                    rt_model: Any = red_team_model_override or model_override
                else:
                    dedup_rt = [
                        m for m in config.llm.primary_fallbacks if m != config.llm.primary_model
                    ]
                    rt_model = (
                        FallbackModel(config.llm.primary_model, *dedup_rt)
                        if dedup_rt
                        else config.llm.primary_model
                    )
                deps = AgentDeps(
                    config=config,
                    repo=repo,
                    memory=memory,
                    universe=universe,
                    account=account,
                    quotes=quotes,
                    run_id=run_id,
                    red_team_model=rt_model,
                    observed_prices=dict(price_map),
                )

                mode_guidance = {
                    "MARKET_SESSION": (
                        "Conduct the primary market-session evaluation: review held positions against their theses, "
                        "check incremental news/catalysts, evaluate top watchlist opportunities, execute only high-conviction "
                        "trades that clear risk & red-team hurdles, and arm alerts/wakeups for upcoming events."
                    ),
                    "TACTICAL_CHECK": (
                        "Focused tactical wakeup: address the specific Trigger Objective efficiently, inspect the target "
                        "instrument(s) or pending orders, act only if thesis/price discipline warrants, and update alerts."
                    ),
                    "DEEP_RESEARCH": (
                        "Deep strategic & backlog session: inspect macro & sector rotation, work through the top pending "
                        "Research Backlog task(s), screen & deep-dive new S&P 500 compounders via SEC filings, refresh "
                        "living theses & the Strategic Plan, and arm conditional entry price alerts for the coming week."
                    ),
                }[run_mode]

                user_prompt = (
                    f"{briefing_md}\n\n{portfolio_md}\n\n"
                    f"{format_reserve_rule(config.strategy, account, universe)}\n\n"
                    f"## Cycle Instructions (`{run_mode}`)\n{mode_guidance}"
                )

                agent = build_portfolio_agent()
                res = await _run_portfolio_agent_with_retry(
                    agent, user_prompt=user_prompt, deps=deps, model=active_model
                )
                decision: AgentCycleDecision = res.output

                usage = res.usage
                in_tokens = int(usage.input_tokens or 0) + deps.extra_in_tokens
                out_tokens = int(usage.output_tokens or 0) + deps.extra_out_tokens
                is_fast = "flash" in str(active_model).lower()
                fallback_rate_cost = (
                    (int(usage.input_tokens or 0) * (0.15 if is_fast else 1.25))
                    + (int(usage.output_tokens or 0) * (0.60 if is_fast else 10.0))
                ) / 1_000_000.0
                base_cost = (
                    float(usage.cost) if usage.cost is not None else fallback_rate_cost
                )
                total_cost = round(base_cost + deps.extra_cost_usd, 6)

                # Fill any missing reference prices for proposed trade intents before risk gating
                for intent in decision.trade_intents:
                    inst = universe.resolve(intent.ticker)
                    if inst and inst.yf_symbol.upper() not in deps.observed_prices:
                        try:
                            tech = await asyncio.to_thread(fetch_technical_regime, inst.yf_symbol)
                            deps.observed_prices[inst.yf_symbol.upper()] = tech.last_price
                        except Exception:
                            pass

                # Enforce mandatory Red-Team review on large un-reviewed single-stock BUYs
                filtered_intents: list[TradeIntent] = []
                for intent in decision.trade_intents:
                    inst = universe.resolve(intent.ticker)
                    is_large_buy = (
                        config.llm.enable_red_team
                        and inst is not None
                        and not config.strategy.is_reserve(inst.t212_ticker)
                        and intent.action in {"SET_TARGET_WEIGHT", "BUY_NOTIONAL"}
                        and (intent.target_weight_pct or 0.0) >= config.llm.red_team_min_buy_weight_pct
                        and inst.yf_symbol.upper() not in deps.red_teamed_symbols
                    )
                    if is_large_buy and inst is not None:
                        thesis = repo.get_thesis(inst.t212_ticker)
                        if thesis and not thesis.red_team_verdict:
                            review, rt_in, rt_out, rt_c = await _run_red_team_with_resilience(
                                model=rt_model,
                                symbol=inst.yf_symbol,
                                proposed_weight_pct=intent.target_weight_pct or 5.0,
                                bull_case=thesis.bull_case,
                                fair_value_estimate=thesis.fair_value_estimate,
                                fundamentals_summary=f"Thesis fair value: {thesis.fair_value_estimate}",
                                technicals_summary=f"Observed price: {deps.observed_prices.get(inst.yf_symbol.upper())}",
                            )
                            in_tokens += rt_in
                            out_tokens += rt_out
                            total_cost = round(total_cost + rt_c, 6)
                            if review.verdict == "REJECT":
                                memory.add_memory(
                                    memory_type="COUNTERFACTUAL",
                                    title=f"Red-Team vetoed BUY on {inst.yf_symbol}",
                                    summary=f"Flaws: {'; '.join(review.fatal_flaws)}. {review.valuation_critique}",
                                    related_tickers=[inst.yf_symbol],
                                    importance_score=0.75,
                                    run_id=run_id,
                                )
                                continue
                            if (
                                review.verdict == "CAUTION_REDUCE_SIZE"
                                and intent.target_weight_pct
                                and review.recommended_max_weight_pct < intent.target_weight_pct
                            ):
                                intent = intent.model_copy(
                                    update={"target_weight_pct": review.recommended_max_weight_pct}
                                )
                    filtered_intents.append(intent)

                risk_batch = gatekeeper.evaluate_intents(
                    filtered_intents,
                    account=account,
                    quotes=quotes,
                    price_lookup=deps.observed_prices,
                    today_bot_return_pct=analytics.today_bot_return_pct,
                )
                exec_report = await executor.execute_batch(
                    client,
                    risk_batch.approved,
                    account=account,
                    quotes=quotes,
                    run_id=run_id,
                    run_uid=run_uid,
                )

                # The summary was written before the orders were sent. Put what turned out differently first,
                # because later briefings only quote the start of a memory.
                if differences := describe_differences(risk_batch, exec_report):
                    gap = "\n\n" if "\n" in decision.executive_summary else " "
                    decision = decision.model_copy(
                        update={"executive_summary": f"{differences}{gap}{decision.executive_summary}"}
                    )

                # Record automatic cycle decision memory
                traded_tickers = [r.plan.yf_symbol for r in exec_report.results]
                action_tag = (
                    ", ".join(
                        f"{r.plan.side} {r.plan.yf_symbol} ({r.status})"
                        for r in exec_report.results
                    )
                    or "No trades (patient hold)"
                )
                memory.add_memory(
                    memory_type="DECISION",
                    title=f"{run_mode} cycle: {action_tag[:80]}",
                    summary=f"{decision.executive_summary}\nNext focus: {decision.next_focus_summary}",
                    related_tickers=traded_tickers or held_symbols[:5],
                    importance_score=0.8 if exec_report.results else 0.45,
                    run_id=run_id,
                )

                repo.finish_agent_run(
                    run_id,
                    "COMPLETED",
                    summary_markdown=decision.executive_summary,
                    decisions={
                        "decision": decision.model_dump(mode="json"),
                        "approved_orders": [p.model_dump(mode="json") for p in risk_batch.approved],
                        "rejected_intents": [r.model_dump(mode="json") for r in risk_batch.rejected],
                        "execution": exec_report.model_dump(mode="json"),
                    },
                    input_tokens=in_tokens,
                    output_tokens=out_tokens,
                    cost_usd=total_cost,
                )
                if wakeup_id is not None:
                    repo.update_wakeup_status(wakeup_id, "COMPLETED")

                if config.reporting.auto_export_dashboard:
                    export_dashboard_bundle(config, repo, memory)

                await send_run_notification(
                    config=config,
                    run_mode=run_mode,
                    analytics=analytics,
                    decision=decision,
                    execution=exec_report,
                )

                return CycleRunReport(
                    run_id=run_id,
                    run_uid=run_uid,
                    run_mode=run_mode,
                    status="COMPLETED",
                    analytics=analytics,
                    decision=decision,
                    risk_batch=risk_batch,
                    execution=exec_report,
                    input_tokens=in_tokens,
                    output_tokens=out_tokens,
                    cost_usd=total_cost,
                )
        except Exception as exc:
            repo.finish_agent_run(run_id, "FAILED", error_message=str(exc)[:1000])
            raise
        finally:
            checkpoint_db(config.db_path)
