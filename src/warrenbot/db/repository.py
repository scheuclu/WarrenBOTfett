"""Typed repository over WarrenBOTfett's SQLite database."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from warrenbot.db.schema import connect_db, init_db


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class StrategicPlanRecord(BaseModel):
    id: int | None = None
    period_label: str
    macro_regime_view: str
    target_cash_buffer_pct: float = 2.0
    sector_tilts: dict[str, str] = Field(default_factory=dict)
    active_rules_summary: str = ""
    is_active: bool = True
    created_at: str = ""
    updated_at: str = ""


class ThesisRecord(BaseModel):
    id: int | None = None
    t212_ticker: str
    yf_symbol: str
    company_name: str = ""
    sector: str = "Unknown"
    status: str = "WATCHING"
    conviction: int = Field(default=3, ge=1, le=5)
    target_weight_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    entry_price_target: float | None = None
    fair_value_estimate: float | None = None
    currency: str = "USD"
    time_horizon_months: int = 12
    bull_case: str
    bear_case: str
    catalysts: list[str] = Field(default_factory=list)
    invalidation_rules: str
    red_team_verdict: str = ""
    next_review_at: str | None = None
    created_at: str = ""
    updated_at: str = ""


class ResearchTaskRecord(BaseModel):
    id: int | None = None
    title: str
    category: str = "DEEP_DIVE"
    status: str = "PENDING"
    priority: int = Field(default=3, ge=1, le=5)
    related_tickers: list[str] = Field(default_factory=list)
    checklist: list[str] = Field(default_factory=list)
    findings_markdown: str = ""
    due_at: str | None = None
    created_at: str = ""
    updated_at: str = ""


class ScheduledWakeupRecord(BaseModel):
    id: int
    created_by_run_id: int | None = None
    wake_at_utc: str
    run_mode: str
    priority: int
    objective: str
    context_tickers: list[str] = Field(default_factory=list)
    status: str
    dispatched_at: str | None = None
    created_at: str


class ConditionalAlertRecord(BaseModel):
    id: int
    created_by_run_id: int | None = None
    yf_symbol: str
    metric: str
    operator: str
    threshold: float
    run_mode: str
    objective: str
    status: str
    expires_at_utc: str
    last_checked_value: float | None = None
    last_checked_at: str | None = None
    triggered_at: str | None = None
    created_at: str


class NavSnapshotRecord(BaseModel):
    id: int | None = None
    snapshot_date: str
    captured_at: str
    account_ccy: str = "EUR"
    free_cash: float
    invested_cost: float
    positions_market_value: float
    total_nav: float
    net_external_flow_today: float = 0.0
    bot_unit_nav: float
    sp500_tr_price_ccy: float
    sp500_shadow_units: float
    sp500_shadow_value: float
    sp500_unit_nav: float
    cumulative_alpha_pct: float
    eur_usd_rate: float = 1.0
    positions: list[dict[str, Any]] = Field(default_factory=list)


class StateRepository:
    """Transactional data access for strategy, theses, tasks, financial ledger, and wakeups."""

    def __init__(self, db_path: Path, embedding_dim: int = 256) -> None:
        self.db_path = db_path
        self.embedding_dim = embedding_dim
        self.vec_enabled = init_db(db_path, embedding_dim=embedding_dim)

    def _conn(self) -> sqlite3.Connection:
        return connect_db(self.db_path, load_vec=self.vec_enabled)

    # --- Layer 1: Strategic Plan ---

    def get_active_strategic_plan(self) -> StrategicPlanRecord | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM strategic_plans WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
            ).fetchone()
        if not row:
            return None
        return StrategicPlanRecord(
            id=row["id"],
            period_label=row["period_label"],
            macro_regime_view=row["macro_regime_view"],
            target_cash_buffer_pct=row["target_cash_buffer_pct"],
            sector_tilts=json.loads(row["sector_tilts_json"] or "{}"),
            active_rules_summary=row["active_rules_summary"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def upsert_strategic_plan(self, plan: StrategicPlanRecord) -> int:
        now = utc_now_iso()
        with self._conn() as conn:
            conn.execute("UPDATE strategic_plans SET is_active = 0 WHERE is_active = 1")
            cur = conn.execute(
                """
                INSERT INTO strategic_plans(
                    period_label, macro_regime_view, target_cash_buffer_pct,
                    sector_tilts_json, active_rules_summary, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    plan.period_label,
                    plan.macro_regime_view,
                    plan.target_cash_buffer_pct,
                    json.dumps(plan.sector_tilts),
                    plan.active_rules_summary,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid or 0)

    # --- Layer 2A: Living Investment Theses ---

    def _row_to_thesis(self, row: sqlite3.Row) -> ThesisRecord:
        return ThesisRecord(
            id=row["id"],
            t212_ticker=row["t212_ticker"],
            yf_symbol=row["yf_symbol"],
            company_name=row["company_name"],
            sector=row["sector"],
            status=row["status"],
            conviction=row["conviction"],
            target_weight_pct=row["target_weight_pct"],
            entry_price_target=row["entry_price_target"],
            fair_value_estimate=row["fair_value_estimate"],
            currency=row["currency"],
            time_horizon_months=row["time_horizon_months"],
            bull_case=row["bull_case"],
            bear_case=row["bear_case"],
            catalysts=json.loads(row["catalysts_json"] or "[]"),
            invalidation_rules=row["invalidation_rules"],
            red_team_verdict=row["red_team_verdict"],
            next_review_at=row["next_review_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def get_thesis(self, ticker_or_symbol: str) -> ThesisRecord | None:
        key = ticker_or_symbol.strip().upper()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM investment_theses WHERE UPPER(t212_ticker) = ? OR UPPER(yf_symbol) = ? LIMIT 1",
                (key, key),
            ).fetchone()
        return self._row_to_thesis(row) if row else None

    def list_theses(self, statuses: list[str] | None = None) -> list[ThesisRecord]:
        with self._conn() as conn:
            if statuses:
                placeholders = ",".join("?" for _ in statuses)
                rows = conn.execute(
                    f"SELECT * FROM investment_theses WHERE status IN ({placeholders}) "
                    "ORDER BY target_weight_pct DESC, conviction DESC, updated_at DESC",
                    tuple(statuses),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM investment_theses ORDER BY target_weight_pct DESC, conviction DESC"
                ).fetchall()
        return [self._row_to_thesis(r) for r in rows]

    def upsert_thesis(
        self,
        thesis: ThesisRecord,
        run_id: int | None = None,
        change_summary: str = "Thesis created/updated",
    ) -> int:
        now = utc_now_iso()
        with self._conn() as conn:
            existing = conn.execute(
                "SELECT id FROM investment_theses WHERE t212_ticker = ?",
                (thesis.t212_ticker,),
            ).fetchone()
            if existing:
                thesis_id = int(existing["id"])
                conn.execute(
                    """
                    UPDATE investment_theses SET
                        yf_symbol = ?, company_name = ?, sector = ?, status = ?,
                        conviction = ?, target_weight_pct = ?, entry_price_target = ?,
                        fair_value_estimate = ?, currency = ?, time_horizon_months = ?,
                        bull_case = ?, bear_case = ?, catalysts_json = ?,
                        invalidation_rules = ?, red_team_verdict = ?, next_review_at = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        thesis.yf_symbol,
                        thesis.company_name,
                        thesis.sector,
                        thesis.status,
                        thesis.conviction,
                        thesis.target_weight_pct,
                        thesis.entry_price_target,
                        thesis.fair_value_estimate,
                        thesis.currency,
                        thesis.time_horizon_months,
                        thesis.bull_case,
                        thesis.bear_case,
                        json.dumps(thesis.catalysts),
                        thesis.invalidation_rules,
                        thesis.red_team_verdict,
                        thesis.next_review_at,
                        now,
                        thesis_id,
                    ),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO investment_theses(
                        t212_ticker, yf_symbol, company_name, sector, status,
                        conviction, target_weight_pct, entry_price_target, fair_value_estimate,
                        currency, time_horizon_months, bull_case, bear_case, catalysts_json,
                        invalidation_rules, red_team_verdict, next_review_at, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        thesis.t212_ticker,
                        thesis.yf_symbol,
                        thesis.company_name,
                        thesis.sector,
                        thesis.status,
                        thesis.conviction,
                        thesis.target_weight_pct,
                        thesis.entry_price_target,
                        thesis.fair_value_estimate,
                        thesis.currency,
                        thesis.time_horizon_months,
                        thesis.bull_case,
                        thesis.bear_case,
                        json.dumps(thesis.catalysts),
                        thesis.invalidation_rules,
                        thesis.red_team_verdict,
                        thesis.next_review_at,
                        now,
                        now,
                    ),
                )
                thesis_id = int(cur.lastrowid or 0)

            conn.execute(
                """
                INSERT INTO thesis_revisions(thesis_id, run_id, change_summary, snapshot_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (thesis_id, run_id, change_summary, thesis.model_dump_json(), now),
            )
            return thesis_id

    # --- Layer 2B: Long-Term Research Tasks & Plans ---

    def _row_to_task(self, row: sqlite3.Row) -> ResearchTaskRecord:
        return ResearchTaskRecord(
            id=row["id"],
            title=row["title"],
            category=row["category"],
            status=row["status"],
            priority=row["priority"],
            related_tickers=json.loads(row["related_tickers_json"] or "[]"),
            checklist=json.loads(row["checklist_json"] or "[]"),
            findings_markdown=row["findings_markdown"],
            due_at=row["due_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_research_tasks(
        self, statuses: list[str] | None = None, limit: int = 20
    ) -> list[ResearchTaskRecord]:
        with self._conn() as conn:
            if statuses:
                placeholders = ",".join("?" for _ in statuses)
                rows = conn.execute(
                    f"SELECT * FROM research_tasks WHERE status IN ({placeholders}) "
                    "ORDER BY priority DESC, id ASC LIMIT ?",
                    (*statuses, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM research_tasks ORDER BY priority DESC, id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row_to_task(r) for r in rows]

    def create_research_task(self, task: ResearchTaskRecord) -> int:
        now = utc_now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO research_tasks(
                    title, category, status, priority, related_tickers_json,
                    checklist_json, findings_markdown, due_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task.title,
                    task.category,
                    task.status,
                    task.priority,
                    json.dumps(task.related_tickers),
                    json.dumps(task.checklist),
                    task.findings_markdown,
                    task.due_at,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid or 0)

    def update_research_task(
        self,
        task_id: int,
        status: str | None = None,
        findings_append: str | None = None,
        checklist: list[str] | None = None,
    ) -> bool:
        now = utc_now_iso()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM research_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if not row:
                return False
            new_status = status or row["status"]
            existing_findings = row["findings_markdown"] or ""
            new_findings = (
                f"{existing_findings}\n\n{findings_append}".strip()
                if findings_append
                else existing_findings
            )
            new_checklist = (
                json.dumps(checklist) if checklist is not None else row["checklist_json"]
            )
            conn.execute(
                """
                UPDATE research_tasks
                SET status = ?, findings_markdown = ?, checklist_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_status, new_findings, new_checklist, now, task_id),
            )
            return True

    # --- Layer 3 Helpers: Seen News Articles ---

    def filter_unseen_articles(
        self, yf_symbol: str, articles: list[dict[str, str]]
    ) -> list[dict[str, str]]:
        """Return only articles whose URL has not been processed yet, and mark them seen."""
        now = utc_now_iso()
        fresh: list[dict[str, str]] = []
        with self._conn() as conn:
            for item in articles:
                url = (item.get("url") or "").strip()
                title = (item.get("title") or "").strip()
                if not url and not title:
                    continue
                digest = hashlib.sha256((url or title).encode("utf-8")).hexdigest()[:32]
                exists = conn.execute(
                    "SELECT 1 FROM seen_articles WHERE url_hash = ?", (digest,)
                ).fetchone()
                if exists:
                    continue
                conn.execute(
                    """
                    INSERT INTO seen_articles(url_hash, yf_symbol, title, url, published_at, first_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        digest,
                        yf_symbol.upper(),
                        title[:400],
                        url,
                        item.get("published_at"),
                        now,
                    ),
                )
                fresh.append(item)
        return fresh

    # --- Layer 4: Agent Runs, Orders, Cash Flows & NAV Snapshots ---

    def start_agent_run(
        self,
        run_uid: str,
        run_mode: str,
        trigger_source: str = "manual",
        wakeup_id: int | None = None,
        model_used: str = "",
        started_at: str | None = None,
    ) -> int:
        now = started_at or utc_now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO agent_runs(
                    run_uid, run_mode, trigger_source, wakeup_id, status, model_used, started_at
                ) VALUES (?, ?, ?, ?, 'RUNNING', ?, ?)
                """,
                (run_uid, run_mode, trigger_source, wakeup_id, model_used, now),
            )
            return int(cur.lastrowid or 0)

    def finish_agent_run(
        self,
        run_id: int,
        status: str,
        summary_markdown: str = "",
        decisions: dict[str, Any] | None = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        error_message: str | None = None,
    ) -> None:
        now = utc_now_iso()
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE agent_runs SET
                    status = ?, summary_markdown = ?, decisions_json = ?,
                    input_tokens = ?, output_tokens = ?, cost_usd = ?,
                    error_message = ?, finished_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    summary_markdown,
                    json.dumps(decisions or {}),
                    input_tokens,
                    output_tokens,
                    cost_usd,
                    error_message,
                    now,
                    run_id,
                ),
            )

    def list_recent_runs(self, limit: int = 25) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_runs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def get_today_llm_usage(self, utc_date_prefix: str | None = None) -> dict[str, float]:
        prefix = utc_date_prefix or datetime.now(UTC).strftime("%Y-%m-%d")
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS llm_runs,
                    COALESCE(SUM(cost_usd), 0.0) AS total_cost_usd,
                    MAX(started_at) AS last_started_at
                FROM agent_runs
                WHERE started_at LIKE ?
                  AND run_mode != 'SNAPSHOT_ONLY'
                  AND (status != 'FAILED' OR input_tokens > 0 OR cost_usd > 0)
                """,
                (f"{prefix}%",),
            ).fetchone()
        return {
            "llm_runs": int(row["llm_runs"] or 0),
            "total_cost_usd": float(row["total_cost_usd"] or 0.0),
            "last_started_at": row["last_started_at"] or "",
        }

    def record_order(
        self,
        *,
        client_order_uid: str,
        run_id: int | None,
        thesis_id: int | None,
        t212_order_id: int | None,
        t212_ticker: str,
        side: str,
        order_type: str,
        requested_notional_ccy: float,
        quantity: float,
        limit_price: float | None,
        stop_price: float | None,
        status: str,
        filled_quantity: float | None = None,
        fill_price: float | None = None,
        reasoning: str = "",
        raw_response: dict[str, Any] | None = None,
    ) -> int:
        now = utc_now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO orders_ledger(
                    client_order_uid, run_id, thesis_id, t212_order_id, t212_ticker,
                    side, order_type, requested_notional_ccy, quantity, limit_price, stop_price,
                    status, filled_quantity, fill_price, reasoning, raw_response_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(client_order_uid) DO UPDATE SET
                    t212_order_id = COALESCE(excluded.t212_order_id, orders_ledger.t212_order_id),
                    status = excluded.status,
                    filled_quantity = COALESCE(excluded.filled_quantity, orders_ledger.filled_quantity),
                    fill_price = COALESCE(excluded.fill_price, orders_ledger.fill_price),
                    raw_response_json = excluded.raw_response_json,
                    updated_at = excluded.updated_at
                """,
                (
                    client_order_uid,
                    run_id,
                    thesis_id,
                    t212_order_id,
                    t212_ticker,
                    side,
                    order_type,
                    requested_notional_ccy,
                    quantity,
                    limit_price,
                    stop_price,
                    status,
                    filled_quantity,
                    fill_price,
                    reasoning,
                    json.dumps(raw_response or {}),
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid or 0)

    def has_order_uid(self, client_order_uid: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM orders_ledger WHERE client_order_uid = ?", (client_order_uid,)
            ).fetchone()
        return row is not None

    def get_today_executed_notional(
        self, utc_date_prefix: str | None = None, *, exclude_tickers: Sequence[str] = ()
    ) -> float:
        prefix = utc_date_prefix or datetime.now(UTC).strftime("%Y-%m-%d")
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(ABS(requested_notional_ccy)), 0.0) AS total
                FROM orders_ledger
                WHERE created_at LIKE ? AND status NOT IN ('REJECTED', 'FAILED', 'DRY_RUN_BLOCKED')
                  AND UPPER(t212_ticker) NOT IN (SELECT UPPER(value) FROM json_each(?))
                """,
                (f"{prefix}%", json.dumps(list(exclude_tickers))),
            ).fetchone()
        return float(row["total"] or 0.0)

    def list_recent_orders(self, limit: int = 40) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM orders_ledger ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def record_cash_flow(
        self, reference: str, flow_type: str, amount_account_ccy: float, occurred_at: str
    ) -> bool:
        """Insert cash flow if reference has not been recorded yet. Returns True if newly added."""
        now = utc_now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO cash_flows(reference, flow_type, amount_account_ccy, occurred_at, recorded_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (reference, flow_type, amount_account_ccy, occurred_at, now),
            )
            return cur.rowcount > 0

    def record_dividend(
        self,
        reference: str,
        t212_ticker: str,
        amount_account_ccy: float,
        paid_on: str,
        quantity: float | None = None,
        raw: dict[str, Any] | None = None,
    ) -> bool:
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO dividends_ledger(
                    reference, t212_ticker, amount_account_ccy, paid_on, quantity, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    reference,
                    t212_ticker,
                    amount_account_ccy,
                    paid_on,
                    quantity,
                    json.dumps(raw or {}),
                ),
            )
            return cur.rowcount > 0

    def get_cash_flows_for_date(self, date_str: str) -> float:
        """Return net external cash flow (DEPOSIT positive, WITHDRAW negative) on YYYY-MM-DD after INITIAL_SEED."""
        with self._conn() as conn:
            seed = conn.execute(
                "SELECT occurred_at FROM cash_flows WHERE flow_type = 'INITIAL_SEED' ORDER BY occurred_at DESC LIMIT 1"
            ).fetchone()
            seed_ts = seed["occurred_at"] if seed else ""
            rows = conn.execute(
                "SELECT flow_type, amount_account_ccy, occurred_at FROM cash_flows WHERE occurred_at LIKE ?",
                (f"{date_str}%",),
            ).fetchall()
        net = 0.0
        for r in rows:
            if seed_ts and r["occurred_at"] <= seed_ts:
                continue
            if r["flow_type"] == "DEPOSIT":
                net += abs(float(r["amount_account_ccy"]))
            elif r["flow_type"] == "WITHDRAW":
                net -= abs(float(r["amount_account_ccy"]))
        return net

    def upsert_nav_snapshot(self, snap: NavSnapshotRecord) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO daily_nav_snapshots(
                    snapshot_date, captured_at, account_ccy, free_cash, invested_cost,
                    positions_market_value, total_nav, net_external_flow_today,
                    bot_unit_nav, sp500_tr_price_ccy, sp500_shadow_units,
                    sp500_shadow_value, sp500_unit_nav, cumulative_alpha_pct,
                    eur_usd_rate, positions_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(snapshot_date) DO UPDATE SET
                    captured_at = excluded.captured_at,
                    free_cash = excluded.free_cash,
                    invested_cost = excluded.invested_cost,
                    positions_market_value = excluded.positions_market_value,
                    total_nav = excluded.total_nav,
                    net_external_flow_today = excluded.net_external_flow_today,
                    bot_unit_nav = excluded.bot_unit_nav,
                    sp500_tr_price_ccy = excluded.sp500_tr_price_ccy,
                    sp500_shadow_units = excluded.sp500_shadow_units,
                    sp500_shadow_value = excluded.sp500_shadow_value,
                    sp500_unit_nav = excluded.sp500_unit_nav,
                    cumulative_alpha_pct = excluded.cumulative_alpha_pct,
                    eur_usd_rate = excluded.eur_usd_rate,
                    positions_json = excluded.positions_json
                """,
                (
                    snap.snapshot_date,
                    snap.captured_at,
                    snap.account_ccy,
                    snap.free_cash,
                    snap.invested_cost,
                    snap.positions_market_value,
                    snap.total_nav,
                    snap.net_external_flow_today,
                    snap.bot_unit_nav,
                    snap.sp500_tr_price_ccy,
                    snap.sp500_shadow_units,
                    snap.sp500_shadow_value,
                    snap.sp500_unit_nav,
                    snap.cumulative_alpha_pct,
                    snap.eur_usd_rate,
                    json.dumps(snap.positions),
                ),
            )
            return int(cur.lastrowid or 0)

    def list_nav_snapshots(self, limit: int = 1000) -> list[NavSnapshotRecord]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM daily_nav_snapshots ORDER BY snapshot_date ASC LIMIT ?",
                (limit,),
            ).fetchall()
        out: list[NavSnapshotRecord] = []
        for r in rows:
            out.append(
                NavSnapshotRecord(
                    id=r["id"],
                    snapshot_date=r["snapshot_date"],
                    captured_at=r["captured_at"],
                    account_ccy=r["account_ccy"],
                    free_cash=r["free_cash"],
                    invested_cost=r["invested_cost"],
                    positions_market_value=r["positions_market_value"],
                    total_nav=r["total_nav"],
                    net_external_flow_today=r["net_external_flow_today"],
                    bot_unit_nav=r["bot_unit_nav"],
                    sp500_tr_price_ccy=r["sp500_tr_price_ccy"],
                    sp500_shadow_units=r["sp500_shadow_units"],
                    sp500_shadow_value=r["sp500_shadow_value"],
                    sp500_unit_nav=r["sp500_unit_nav"],
                    cumulative_alpha_pct=r["cumulative_alpha_pct"],
                    eur_usd_rate=r["eur_usd_rate"],
                    positions=json.loads(r["positions_json"] or "[]"),
                )
            )
        return out

    # --- Layer 5: Self-Triggering Wakeups & Conditional Price Alerts ---

    def schedule_wakeup(
        self,
        *,
        wake_at_utc: str,
        run_mode: str,
        objective: str,
        priority: int = 3,
        context_tickers: list[str] | None = None,
        created_by_run_id: int | None = None,
    ) -> int:
        now = utc_now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO scheduled_wakeups(
                    created_by_run_id, wake_at_utc, run_mode, priority,
                    objective, context_tickers_json, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    created_by_run_id,
                    wake_at_utc,
                    run_mode,
                    priority,
                    objective,
                    json.dumps(context_tickers or []),
                    now,
                ),
            )
            return int(cur.lastrowid or 0)

    def get_wakeup(self, wakeup_id: int) -> ScheduledWakeupRecord | None:
        with self._conn() as conn:
            r = conn.execute(
                "SELECT * FROM scheduled_wakeups WHERE id = ?", (wakeup_id,)
            ).fetchone()
        if not r:
            return None
        return ScheduledWakeupRecord(
            id=r["id"],
            created_by_run_id=r["created_by_run_id"],
            wake_at_utc=r["wake_at_utc"],
            run_mode=r["run_mode"],
            priority=r["priority"],
            objective=r["objective"],
            context_tickers=json.loads(r["context_tickers_json"] or "[]"),
            status=r["status"],
            dispatched_at=r["dispatched_at"],
            created_at=r["created_at"],
        )

    def list_wakeups(
        self, statuses: list[str] | None = None, limit: int = 20
    ) -> list[ScheduledWakeupRecord]:
        with self._conn() as conn:
            if statuses:
                placeholders = ",".join("?" for _ in statuses)
                rows = conn.execute(
                    f"SELECT * FROM scheduled_wakeups WHERE status IN ({placeholders}) "
                    "ORDER BY wake_at_utc ASC LIMIT ?",
                    (*statuses, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM scheduled_wakeups ORDER BY wake_at_utc DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [
            ScheduledWakeupRecord(
                id=r["id"],
                created_by_run_id=r["created_by_run_id"],
                wake_at_utc=r["wake_at_utc"],
                run_mode=r["run_mode"],
                priority=r["priority"],
                objective=r["objective"],
                context_tickers=json.loads(r["context_tickers_json"] or "[]"),
                status=r["status"],
                dispatched_at=r["dispatched_at"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def update_wakeup_status(self, wakeup_id: int, status: str) -> bool:
        now = utc_now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                """
                UPDATE scheduled_wakeups
                SET status = ?, dispatched_at = CASE WHEN ? = 'DISPATCHED' THEN ? ELSE dispatched_at END
                WHERE id = ?
                """,
                (status, status, now, wakeup_id),
            )
            return cur.rowcount > 0

    def create_conditional_alert(
        self,
        *,
        yf_symbol: str,
        metric: str,
        operator: str,
        threshold: float,
        objective: str,
        expires_at_utc: str,
        run_mode: str = "TACTICAL_CHECK",
        created_by_run_id: int | None = None,
    ) -> int:
        now = utc_now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO conditional_alerts(
                    created_by_run_id, yf_symbol, metric, operator, threshold,
                    run_mode, objective, status, expires_at_utc, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ARMED', ?, ?)
                """,
                (
                    created_by_run_id,
                    yf_symbol.upper().strip(),
                    metric,
                    operator,
                    threshold,
                    run_mode,
                    objective,
                    expires_at_utc,
                    now,
                ),
            )
            return int(cur.lastrowid or 0)

    def list_conditional_alerts(
        self, statuses: list[str] | None = None
    ) -> list[ConditionalAlertRecord]:
        with self._conn() as conn:
            if statuses:
                placeholders = ",".join("?" for _ in statuses)
                rows = conn.execute(
                    f"SELECT * FROM conditional_alerts WHERE status IN ({placeholders}) ORDER BY id ASC",
                    tuple(statuses),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM conditional_alerts ORDER BY id DESC LIMIT 30"
                ).fetchall()
        return [
            ConditionalAlertRecord(
                id=r["id"],
                created_by_run_id=r["created_by_run_id"],
                yf_symbol=r["yf_symbol"],
                metric=r["metric"],
                operator=r["operator"],
                threshold=r["threshold"],
                run_mode=r["run_mode"],
                objective=r["objective"],
                status=r["status"],
                expires_at_utc=r["expires_at_utc"],
                last_checked_value=r["last_checked_value"],
                last_checked_at=r["last_checked_at"],
                triggered_at=r["triggered_at"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def update_alert_check(
        self, alert_id: int, value: float, status: str | None = None
    ) -> None:
        now = utc_now_iso()
        with self._conn() as conn:
            if status:
                conn.execute(
                    """
                    UPDATE conditional_alerts
                    SET last_checked_value = ?, last_checked_at = ?, status = ?,
                        triggered_at = CASE WHEN ? = 'TRIGGERED' THEN ? ELSE triggered_at END
                    WHERE id = ?
                    """,
                    (value, now, status, status, now, alert_id),
                )
            else:
                conn.execute(
                    "UPDATE conditional_alerts SET last_checked_value = ?, last_checked_at = ? WHERE id = ?",
                    (value, now, alert_id),
                )
