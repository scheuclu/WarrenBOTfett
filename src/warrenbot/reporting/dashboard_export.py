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
    runs = repo.list_recent_runs(limit=20)
    orders = repo.list_recent_orders(limit=30)
    memories = memory.list_recent(limit=25)

    latest_positions = snapshots[-1].positions if snapshots else []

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
        "latest_positions": latest_positions,
        "strategic_plan": plan.model_dump(mode="json") if plan else None,
        "theses": [t.model_dump(mode="json") for t in theses],
        "research_tasks": [t.model_dump(mode="json") for t in tasks],
        "upcoming_wakeups": [w.model_dump(mode="json") for w in wakeups],
        "armed_alerts": [a.model_dump(mode="json") for a in alerts],
        "recent_runs": sanitized_runs,
        "recent_orders": sanitized_orders,
        "episodic_memories": [m.model_dump(mode="json") for m in memories],
    }

    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target
