"""Mac Mini 60-second pulse daemon: dispatches self-wakeups, baseline sessions, and price alerts."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
from pydantic import BaseModel, Field

from warrenbot.config import AppConfig
from warrenbot.db.repository import StateRepository
from warrenbot.db.schema import RunLock, RunLockError, backup_database
from warrenbot.intelligence.market_data import batch_latest_quotes


class DispatchPayload(BaseModel):
    run_mode: str
    trigger_source: str
    wakeup_id: int | None = None
    custom_objective: str = ""


class PulseDecision(BaseModel):
    checked_at_utc: str
    lock_busy: bool = False
    expired_alerts: int = 0
    triggered_alerts: list[int] = Field(default_factory=list)
    dispatched: DispatchPayload | None = None
    notes: list[str] = Field(default_factory=list)


def dispatch_github_workflow(config: AppConfig, payload: DispatchPayload) -> tuple[bool, str]:
    """Trigger `.github/workflows/warrenbot.yml` via GitHub REST API or `gh workflow run`."""
    sched = config.scheduler
    inputs: dict[str, str] = {
        "run_mode": payload.run_mode,
        "trigger_source": payload.trigger_source,
    }
    if payload.wakeup_id is not None:
        inputs["wakeup_id"] = str(payload.wakeup_id)
    if payload.custom_objective:
        inputs["custom_objective"] = payload.custom_objective[:240]

    if config.secrets.github_pat:
        pat = config.secrets.github_pat.get_secret_value()
        url = (
            f"https://api.github.com/repos/{sched.github_repo}/actions/workflows/"
            f"{sched.workflow_file}/dispatches"
        )
        resp = httpx.post(
            url,
            headers={
                "Authorization": f"Bearer {pat}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            json={"ref": sched.git_branch, "inputs": inputs},
            timeout=15.0,
        )
        if resp.status_code in {200, 201, 204}:
            return True, f"Dispatched via GitHub REST API ({resp.status_code})"
        return False, f"GitHub REST API error {resp.status_code}: {resp.text[:250]}"

    gh_bin = shutil.which("gh")
    if gh_bin:
        cmd = [
            gh_bin,
            "workflow",
            "run",
            sched.workflow_file,
            "-R",
            sched.github_repo,
            "--ref",
            sched.git_branch,
        ]
        for k, v in inputs.items():
            cmd.extend(["-f", f"{k}={v}"])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if proc.returncode == 0:
            return True, "Dispatched via `gh workflow run`"
        return False, f"`gh workflow run` failed: {proc.stderr.strip()[:250]}"

    return (
        False,
        "Neither WARRENBOT_GH_PAT nor authenticated `gh` CLI found on host to trigger workflow_dispatch.",
    )


class PulseDispatcher:
    """Zero-LLM-token scheduler evaluating wakeups, conditional price alerts, and daily budgets."""

    def __init__(
        self,
        config: AppConfig,
        repo: StateRepository,
        *,
        dispatch_fn: Callable[[AppConfig, DispatchPayload], tuple[bool, str]] | None = None,
        quote_fetcher: Callable[[list[str]], dict[str, dict[str, float]]] | None = None,
    ) -> None:
        self.config = config
        self.repo = repo
        self.dispatch_fn = dispatch_fn or dispatch_github_workflow
        self.quote_fetcher = quote_fetcher or batch_latest_quotes

    def _is_run_currently_active(self) -> bool:
        lock = RunLock(self.config.lock_path)
        try:
            lock.acquire()
        except RunLockError:
            return True
        else:
            lock.release()
            return False

    def _within_llm_budget(self, now_utc: datetime) -> tuple[bool, str]:
        sched = self.config.scheduler
        usage = self.repo.get_today_llm_usage(utc_date_prefix=now_utc.strftime("%Y-%m-%d"))
        if usage["llm_runs"] >= sched.max_llm_runs_per_day:
            return (
                False,
                f"Daily LLM run cap reached ({int(usage['llm_runs'])}/{sched.max_llm_runs_per_day})",
            )
        if usage["total_cost_usd"] >= sched.max_daily_llm_cost_usd:
            return (
                False,
                f"Daily LLM cost ceiling reached (${usage['total_cost_usd']:.2f}/${sched.max_daily_llm_cost_usd:.2f})",
            )
        last_ts = str(usage.get("last_started_at") or "")
        if last_ts:
            try:
                last_dt = datetime.fromisoformat(last_ts.replace("Z", "+00:00"))
                if last_dt.tzinfo is None:
                    last_dt = last_dt.replace(tzinfo=UTC)
                elapsed = now_utc - last_dt.astimezone(UTC)
                if elapsed < timedelta(minutes=sched.min_cooldown_minutes):
                    rem = int(
                        (timedelta(minutes=sched.min_cooldown_minutes) - elapsed).total_seconds()
                        // 60
                    )
                    return False, f"Cooldown active ({rem}m remaining)"
            except ValueError:
                pass
        return True, "OK"

    def _already_ran_baseline_today(
        self, now_utc: datetime, trigger_tag: str
    ) -> bool:
        date_prefix = now_utc.strftime("%Y-%m-%d")
        for r in self.repo.list_recent_runs(limit=30):
            if str(r.get("started_at", "")).startswith(date_prefix) and r.get(
                "trigger_source"
            ) == trigger_tag:
                return True
        # Also prevent re-dispatching within 15 minutes if GitHub runner hasn't started the job yet
        marker_dir = self.config.home_dir / "pulse_markers"
        marker_file = marker_dir / f"{date_prefix}_{trigger_tag}.stamp"
        return marker_file.exists()

    def _mark_baseline_dispatched(self, now_utc: datetime, trigger_tag: str) -> None:
        marker_dir = self.config.home_dir / "pulse_markers"
        marker_dir.mkdir(parents=True, exist_ok=True)
        marker_file = marker_dir / f"{now_utc.strftime('%Y-%m-%d')}_{trigger_tag}.stamp"
        marker_file.write_text(now_utc.isoformat(), encoding="utf-8")

    @staticmethod
    def _reached_hhmm(now_utc: datetime, hhmm: str, window_minutes: int = 25) -> bool:
        parts = hhmm.split(":")
        target = now_utc.replace(
            hour=int(parts[0]), minute=int(parts[1]), second=0, microsecond=0
        )
        return timedelta(0) <= (now_utc - target) <= timedelta(minutes=window_minutes)

    def _evaluate_conditional_alerts(self, now_utc: datetime, decision: PulseDecision) -> None:
        armed = self.repo.list_conditional_alerts(statuses=["ARMED"])
        if not armed:
            return
        now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        live_alerts = []
        for a in armed:
            if a.expires_at_utc <= now_iso:
                self.repo.update_alert_check(a.id, a.last_checked_value or 0.0, status="EXPIRED")
                decision.expired_alerts += 1
            else:
                live_alerts.append(a)

        if not live_alerts:
            return

        symbols = [a.yf_symbol for a in live_alerts]
        quotes = self.quote_fetcher(symbols)
        for a in live_alerts:
            q = quotes.get(a.yf_symbol.upper())
            if not q:
                continue
            val = (
                q["price"]
                if a.metric == "PRICE"
                else q.get("intraday_pct_change", 0.0)
            )
            fired = (val <= a.threshold) if a.operator == "<=" else (val >= a.threshold)
            if fired:
                self.repo.update_alert_check(a.id, val, status="TRIGGERED")
                decision.triggered_alerts.append(a.id)
                self.repo.schedule_wakeup(
                    wake_at_utc=now_iso,
                    run_mode=a.run_mode,
                    priority=5,
                    objective=(
                        f"Conditional alert #{a.id} triggered: {a.yf_symbol} {a.metric}={val:.3f} "
                        f"{a.operator} {a.threshold} — {a.objective}"
                    ),
                    context_tickers=[a.yf_symbol],
                )
            else:
                self.repo.update_alert_check(a.id, val, status=None)

    def tick(self, now_utc: datetime | None = None) -> PulseDecision:
        """Execute a single 60-second scheduler evaluation tick."""
        now = (now_utc or datetime.now(UTC)).astimezone(UTC)
        now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        decision = PulseDecision(checked_at_utc=now_iso)

        if self._is_run_currently_active():
            decision.lock_busy = True
            decision.notes.append("Active run lock held — deferring dispatch.")
            return decision

        # 1. Check conditional price/volatility alerts (weekdays during extended global trading 07:30-21:30 UTC)
        if now.weekday() < 5 and 7 <= now.hour <= 21:
            self._evaluate_conditional_alerts(now, decision)

        # 2. Check due self-scheduled wakeups (including newly promoted conditional alerts)
        pending = self.repo.list_wakeups(statuses=["PENDING"], limit=15)
        due = [w for w in pending if w.wake_at_utc <= now_iso]
        due.sort(key=lambda w: (-w.priority, w.wake_at_utc))

        if due:
            top = due[0]
            if top.run_mode != "SNAPSHOT_ONLY":
                ok_budget, reason = self._within_llm_budget(now)
                if not ok_budget:
                    decision.notes.append(f"Wakeup #{top.id} deferred: {reason}")
                    return decision

            payload = DispatchPayload(
                run_mode=top.run_mode,
                trigger_source=f"self_wakeup_{top.id}",
                wakeup_id=top.id,
                custom_objective=top.objective,
            )
            ok, msg = self.dispatch_fn(self.config, payload)
            decision.notes.append(msg)
            if ok:
                self.repo.update_wakeup_status(top.id, "DISPATCHED")
                decision.dispatched = payload
            return decision

        # 3. Check standard baseline schedules (Market Session, Post-Close Snapshot + DB Backup, Sunday Deep Research)
        sched = self.config.scheduler
        if now.weekday() < 5:
            if self._reached_hhmm(now, sched.daily_snapshot_utc) and not self._already_ran_baseline_today(
                now, "baseline_snapshot"
            ):
                if self.config.db_path.exists():
                    bkp = backup_database(self.config.db_path, self.config.backups_dir)
                    decision.notes.append(f"Created daily SQLite backup: {bkp.name}")
                payload = DispatchPayload(
                    run_mode="SNAPSHOT_ONLY",
                    trigger_source="baseline_snapshot",
                    custom_objective="Post-close S&P 500 Total Return NAV reconciliation",
                )
                ok, msg = self.dispatch_fn(self.config, payload)
                decision.notes.append(msg)
                if ok:
                    self._mark_baseline_dispatched(now, "baseline_snapshot")
                    decision.dispatched = payload
                return decision

            if self._reached_hhmm(
                now, sched.daily_market_session_utc
            ) and not self._already_ran_baseline_today(now, "baseline_market_session"):
                ok_budget, reason = self._within_llm_budget(now)
                if not ok_budget:
                    decision.notes.append(f"Baseline market session skipped: {reason}")
                    return decision
                payload = DispatchPayload(
                    run_mode="MARKET_SESSION",
                    trigger_source="baseline_market_session",
                    custom_objective="Daily US cash-session portfolio & catalyst review",
                )
                ok, msg = self.dispatch_fn(self.config, payload)
                decision.notes.append(msg)
                if ok:
                    self._mark_baseline_dispatched(now, "baseline_market_session")
                    decision.dispatched = payload
                return decision

        if now.weekday() == sched.weekly_deep_research_weekday and self._reached_hhmm(
            now, sched.weekly_deep_research_utc
        ):
            if not self._already_ran_baseline_today(now, "baseline_weekly_research"):
                ok_budget, reason = self._within_llm_budget(now)
                if not ok_budget:
                    decision.notes.append(f"Weekly deep research skipped: {reason}")
                    return decision
                payload = DispatchPayload(
                    run_mode="DEEP_RESEARCH",
                    trigger_source="baseline_weekly_research",
                    custom_objective="Weekly macro review, S&P 500 screening, and long-term backlog execution",
                )
                ok, msg = self.dispatch_fn(self.config, payload)
                decision.notes.append(msg)
                if ok:
                    self._mark_baseline_dispatched(now, "baseline_weekly_research")
                    decision.dispatched = payload
                return decision

        return decision
