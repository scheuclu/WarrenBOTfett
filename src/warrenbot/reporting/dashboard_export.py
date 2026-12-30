"""Exports sanitized, secret-free JSON telemetry for the static GitHub Pages dashboard."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from warrenbot.benchmark.sp500 import compute_performance_analytics
from warrenbot.config import AppConfig
from warrenbot.db.memory import MemoryStore
from warrenbot.db.repository import StateRepository
from warrenbot.db.schema import connect_db
from warrenbot.reporting.price_history import refresh_price_history


def _classify_holding_category(ticker: str, name: str, inst_type: str, sector: str) -> str:
    upper_name = name.upper()
    upper_tkr = ticker.upper()
    if any(k in upper_name for k in ("3X", "5X", "2X", "LEVERAGE", "DAILY LEVERAGED")) or any(
        upper_tkr.startswith(p) for p in ("3DEL", "3EUL", "3GLE", "QQQ3", "US5L")
    ):
        return "Leveraged ETP"
    if "OVERNIGHT" in upper_name:
        return "Cash-Like Fund"
    if "GOLD" in upper_name or "4GLD" in upper_tkr:
        return "Gold & Commodities"
    if "S&P 500" in upper_name or upper_tkr in {"SXR8D_EQ", "VUAAM_EQ", "VUAGL_EQ", "5SPYL_EQ"}:
        return "S&P 500 Core ETF"
    if inst_type.upper() == "ETF":
        return "Regional & Index ETF"
    if sector and sector != "Unknown":
        return sector
    return "Active Equity"


def _inst_to_account_fx(inst_ccy: str, account_ccy: str, eur_usd: float) -> float:
    ic = inst_ccy.upper()
    ac = account_ccy.upper()
    if ic == ac:
        return 1.0
    eur_usd_safe = max(eur_usd, 1e-6)
    gbp_usd = 1.27
    if ic == "GBX":
        usd_per_unit = (1.0 / 100.0) * gbp_usd
    elif ic == "GBP":
        usd_per_unit = gbp_usd
    elif ic == "USD":
        usd_per_unit = 1.0
    elif ic == "EUR":
        usd_per_unit = eur_usd_safe
    else:
        usd_per_unit = 1.0

    if ac == "USD":
        return usd_per_unit
    if ac == "EUR":
        return usd_per_unit / eur_usd_safe
    if ac == "GBP":
        return usd_per_unit / gbp_usd
    return 1.0


def _enrich_positions(
    repo: StateRepository,
    raw_positions: list[dict[str, Any]],
    account_ccy: str,
    total_nav: float,
    eur_usd_rate: float,
) -> list[dict[str, Any]]:
    if not raw_positions:
        return []

    conn = connect_db(repo.db_path, load_vec=False)
    try:
        rows = conn.execute(
            "SELECT t212_ticker, yf_symbol, name, short_name, instrument_type, currency_code, sector "
            "FROM instruments_cache"
        ).fetchall()
        meta_by_tkr = {r["t212_ticker"].upper(): dict(r) for r in rows}
    finally:
        conn.close()

    enriched: list[dict[str, Any]] = []
    for p in raw_positions:
        tkr = str(p.get("ticker") or "")
        qty = float(p.get("quantity") or 0.0)
        avg_px = float(p.get("averagePrice") or 0.0)
        cur_px = float(p.get("currentPrice") or 0.0)
        ppl_ccy = float(p.get("ppl") or 0.0)

        meta = meta_by_tkr.get(tkr.upper(), {})
        inst_ccy = str(meta.get("currency_code") or account_ccy)
        name = str(meta.get("name") or tkr)
        short_name = str(meta.get("short_name") or tkr.split("_")[0])
        inst_type = str(meta.get("instrument_type") or "STOCK")
        sector = str(meta.get("sector") or "Unknown")
        yf_symbol = str(meta.get("yf_symbol") or short_name)

        fx = _inst_to_account_fx(inst_ccy, account_ccy, eur_usd_rate)
        mv_ccy = round(qty * cur_px * fx, 2)
        cost_ccy = round(max(0.0, mv_ccy - ppl_ccy), 2)
        pnl_pct = round((ppl_ccy / cost_ccy * 100.0), 2) if cost_ccy > 0 else 0.0
        weight_pct = round((mv_ccy / total_nav * 100.0), 2) if total_nav > 0 else 0.0
        category = _classify_holding_category(tkr, name, inst_type, sector)

        enriched.append(
            {
                "ticker": tkr,
                "short_name": short_name,
                "yf_symbol": yf_symbol,
                "name": name,
                "instrument_type": inst_type,
                "currency": inst_ccy,
                "category": category,
                "quantity": qty,
                "averagePrice": avg_px,
                "currentPrice": cur_px,
                "market_value_ccy": mv_ccy,
                "cost_basis_ccy": cost_ccy,
                "ppl": round(ppl_ccy, 2),
                "pnl_pct": pnl_pct,
                "weight_pct": weight_pct,
            }
        )

    enriched.sort(key=lambda item: item["market_value_ccy"], reverse=True)
    return enriched


def export_dashboard_bundle(
    config: AppConfig,
    repo: StateRepository,
    memory: MemoryStore,
    output_path: Path | None = None,
) -> Path:
    """Build and write `dashboard/data/dashboard.json` containing zero secrets."""
    target = output_path or (Path.cwd() / config.reporting.dashboard_data_relpath)
    target.parent.mkdir(parents=True, exist_ok=True)

    snapshots = repo.list_nav_snapshots(limit=1500)
    analytics = compute_performance_analytics(snapshots)
    plan = repo.get_active_strategic_plan()
    theses = repo.list_theses()
    tasks = repo.list_research_tasks(limit=25)
    wakeups = repo.list_wakeups(statuses=["PENDING", "DISPATCHED"], limit=15)
    alerts = repo.list_conditional_alerts(statuses=["ARMED"])
    # The website gives every run its own URL, so keep enough history for shared links to survive.
    runs = repo.list_recent_runs(limit=500)
    orders = repo.list_recent_orders(limit=500)
    memories = memory.list_recent(limit=25)

    latest_snap = snapshots[-1] if snapshots else None
    enriched_positions = (
        _enrich_positions(
            repo,
            latest_snap.positions,
            account_ccy=latest_snap.account_ccy,
            total_nav=latest_snap.total_nav,
            eur_usd_rate=latest_snap.eur_usd_rate,
        )
        if latest_snap
        else []
    )
    total_unrealized_pnl = round(sum(p["ppl"] for p in enriched_positions), 2)
    invested_market_value = round(sum(p["market_value_ccy"] for p in enriched_positions), 2)

    sanitized_runs: list[dict[str, Any]] = []
    for r in runs:
        sanitized_runs.append(
            {
                "id": r["id"],
                "run_uid": r["run_uid"],
                "run_mode": r["run_mode"],
                "trigger_source": r["trigger_source"],
                "status": r["status"],
                "model_used": r["model_used"],
                "input_tokens": r["input_tokens"],
                "output_tokens": r["output_tokens"],
                "cost_usd": r["cost_usd"],
                "summary_markdown": r["summary_markdown"],
                "started_at": r["started_at"],
                "finished_at": r["finished_at"],
            }
        )

    sanitized_orders: list[dict[str, Any]] = []
    for o in orders:
        sanitized_orders.append(
            {
                "id": o["id"],
                "t212_ticker": o["t212_ticker"],
                "side": o["side"],
                "order_type": o["order_type"],
                "requested_notional_ccy": o["requested_notional_ccy"],
                "quantity": o["quantity"],
                "limit_price": o["limit_price"],
                "status": o["status"],
                "reasoning": o["reasoning"],
                "created_at": o["created_at"],
            }
        )

    payload: dict[str, Any] = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "version": "2.0.0",
        "broker_environment": config.broker.environment,
        "reserve_mode": config.strategy.reserve_mode,
        "primary_model": config.llm.primary_model,
        "portfolio_totals": {
            "invested_market_value_ccy": invested_market_value,
            "total_unrealized_pnl_ccy": total_unrealized_pnl,
            "position_count": len(enriched_positions),
        },
        "analytics": analytics.model_dump(mode="json"),
        "equity_curve": [
            {
                "date": s.snapshot_date,
                "bot_unit_nav": round(s.bot_unit_nav, 4),
                "sp500_unit_nav": round(s.sp500_unit_nav, 4),
                "alpha_pct": round(s.cumulative_alpha_pct, 3),
                "total_nav": round(s.total_nav, 2),
                "free_cash": round(s.free_cash, 2),
            }
            for s in snapshots
        ],
        "latest_positions": enriched_positions,
        "price_history": refresh_price_history(
            [t.yf_symbol for t in theses] + [p["yf_symbol"] for p in enriched_positions],
            previous_export=target,
        ),
        "strategic_plan": plan.model_dump(mode="json") if plan else None,
        "theses": [t.model_dump(mode="json") for t in theses],
        "research_tasks": [t.model_dump(mode="json") for t in tasks],
        "upcoming_wakeups": [w.model_dump(mode="json") for w in wakeups],
        "regular_sessions": config.scheduler.regular_sessions(),
        "armed_alerts": [a.model_dump(mode="json") for a in alerts],
        "recent_runs": sanitized_runs,
        "recent_orders": sanitized_orders,
        "episodic_memories": [m.model_dump(mode="json") for m in memories],
    }

    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target
