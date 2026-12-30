"""Typer CLI entrypoints for WarrenBOTfett v2 (`warrenbot init|run|snapshot|pulse|status|backup`)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated

import logfire
import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from warrenbot.agents.pipeline import run_cycle
from warrenbot.benchmark.sp500 import compute_performance_analytics
from warrenbot.config import (
    find_sops_binary,
    load_config,
    resolve_age_key_env,
    resolve_sops_secrets_file,
)
from warrenbot.db.memory import MemoryStore, make_gemini_embedder
from warrenbot.db.repository import (
    ResearchTaskRecord,
    StateRepository,
    StrategicPlanRecord,
)
from warrenbot.db.schema import backup_database, checkpoint_db
from warrenbot.reporting.dashboard_export import export_dashboard_bundle
from warrenbot.scheduler.pulse import PulseDispatcher, sync_repo_for_pulse

app = typer.Typer(
    name="warrenbot",
    help="WarrenBOTfett v2 — Autonomous Stateful Trading 212 Investor vs. S&P 500.",
    no_args_is_help=True,
)
console = Console()


def _configure_observability(logfire_token: str | None) -> None:
    if logfire_token:
        logfire.configure(token=logfire_token, send_to_logfire=True)
        logfire.instrument_pydantic_ai()


@app.command("init")
def cmd_init(
    home: Annotated[Path | None, typer.Option("--home", help="Override ~/.warrenbotfett path")] = None,
    overwrite_config: Annotated[bool, typer.Option("--overwrite-config")] = False,
) -> None:
    """Initialize persistent ~/.warrenbotfett directories, config.toml, SQLite WAL DB, and starter tasks."""
    cfg = load_config(home_dir=home)
    cfg_path = cfg.write_default_toml(overwrite=overwrite_config)
    repo = StateRepository(cfg.db_path, embedding_dim=cfg.llm.embedding_dim)

    if repo.get_active_strategic_plan() is None:
        repo.upsert_strategic_plan(
            StrategicPlanRecord(
                period_label="Initial Launch Mandate",
                macro_regime_view="Neutral initialization — awaiting first DEEP_RESEARCH macro & sector scan.",
                target_cash_buffer_pct=cfg.strategy.min_cash_buffer_pct,
                sector_tilts={"Quality Compounders": "Overweight", "High-Leverage Cyclicals": "Underweight"},
                active_rules_summary=(
                    "Hold 6-15 high-conviction S&P 500 businesses with durable FCF margins and margin of safety; "
                    "park unallocated reserve in S&P 500 ETF to eliminate cash drag; enforce red-team review on buys >= 3%."
                ),
            )
        )

    if not repo.list_research_tasks():
        repo.create_research_task(
            ResearchTaskRecord(
                title="Establish Q1 Macro & Sector Rotation Baseline",
                category="MACRO",
                priority=5,
                checklist=[
                    "Inspect VIX, Treasury curve, and 11 GICS sector momentum rankings",
                    "Update Strategic Plan with current regime assessment",
                ],
            )
        )
        repo.create_research_task(
            ResearchTaskRecord(
                title="Screen High-ROIC S&P 500 Compounders Trading at Pullbacks",
                category="SCREENING",
                priority=4,
                checklist=[
                    "Screen Information Technology, Health Care, and Financials leaders",
                    "Inspect SEC 10-K FCF history & valuation multiples on top 5 candidates",
                    "Draft WATCHING/APPROVED theses and arm conditional entry price alerts",
                ],
            )
        )
    checkpoint_db(cfg.db_path)

    console.print(
        Panel.fit(
            f"[bold green]WarrenBOTfett v2 Initialized[/bold green]\n"
            f"• Home Directory: [cyan]{cfg.home_dir}[/cyan]\n"
            f"• Config File:    [cyan]{cfg_path}[/cyan]\n"
            f"• SQLite WAL DB:  [cyan]{cfg.db_path}[/cyan] (sqlite-vec={'active' if repo.vec_enabled else 'numpy-fallback'})",
            title="warrenbot init",
        )
    )


@app.command("run")
def cmd_run(
    mode: Annotated[
        str,
        typer.Option("--mode", "-m", help="MARKET_SESSION | TACTICAL_CHECK | DEEP_RESEARCH | SNAPSHOT_ONLY"),
    ] = "MARKET_SESSION",
    trigger_source: Annotated[str, typer.Option("--trigger-source")] = "manual",
    wakeup_id: Annotated[int | None, typer.Option("--wakeup-id")] = None,
    alert_id: Annotated[int | None, typer.Option("--alert-id")] = None,
    objective: Annotated[str, typer.Option("--objective")] = "",
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Simulate order placement without calling POST /orders")] = False,
    home: Annotated[Path | None, typer.Option("--home")] = None,
) -> None:
    """Execute one locked WarrenBOTfett cycle."""
    valid_modes = {"SNAPSHOT_ONLY", "TACTICAL_CHECK", "MARKET_SESSION", "DEEP_RESEARCH"}
    norm_mode = mode.strip().upper()
    if norm_mode not in valid_modes:
        raise typer.BadParameter(f"Invalid mode '{mode}'. Choose from {sorted(valid_modes)}")

    cfg = load_config(home_dir=home, strict_sops=True)
    if dry_run:
        cfg.risk.dry_run = True
    _configure_observability(
        cfg.secrets.logfire_token.get_secret_value() if cfg.secrets.logfire_token else None
    )

    report = asyncio.run(
        run_cycle(
            cfg,
            run_mode=norm_mode,  # type: ignore[arg-type]
            trigger_source=trigger_source,
            wakeup_id=wakeup_id,
            alert_id=alert_id,
            custom_objective=objective,
        )
    )
    a = report.analytics
    console.print(
        Panel(
            f"[bold]Run #{report.run_id}[/bold] (`{report.run_mode}`) — [green]{report.status}[/green]\n"
            f"NAV: [bold]{a.total_nav:.2f} {a.account_ccy}[/bold] | "
            f"Bot Unit NAV: [cyan]{a.bot_unit_nav:.2f}[/cyan] vs S&P 500: [yellow]{a.sp500_unit_nav:.2f}[/yellow] "
            f"(Alpha: [bold]{a.cumulative_alpha_pct:+.2f}%[/bold])\n"
            f"Tokens: in={report.input_tokens}, out={report.output_tokens} (${report.cost_usd:.4f})\n\n"
            f"{report.decision.executive_summary if report.decision else 'Snapshot recorded.'}",
            title="WarrenBOTfett Cycle Summary",
        )
    )


@app.command("snapshot")
def cmd_snapshot(
    home: Annotated[Path | None, typer.Option("--home")] = None,
) -> None:
    """Reconcile Trading 212 account and update S&P 500 Total Return shadow NAV (0 LLM tokens)."""
    cmd_run(mode="SNAPSHOT_ONLY", trigger_source="cli_snapshot", home=home)


@app.command("pulse")
def cmd_pulse(
    home: Annotated[Path | None, typer.Option("--home")] = None,
) -> None:
    """Run one 60-second self-trigger & conditional price-alert check (invoked by macOS launchd)."""
    if home is None:
        sync_repo_for_pulse(Path.cwd())
    cfg = load_config(home_dir=home)
    cfg.ensure_directories()
    if not cfg.db_path.exists():
        return
    repo = StateRepository(cfg.db_path, embedding_dim=cfg.llm.embedding_dim)
    dispatcher = PulseDispatcher(cfg, repo, read_only_db=(home is None))
    res = dispatcher.tick()
    if res.dispatched:
        console.print(
            f"[bold green]Dispatched[/bold green] {res.dispatched.run_mode} "
            f"({res.dispatched.trigger_source}): {'; '.join(res.notes)}"
        )
    elif res.notes or res.triggered_alerts or res.expired_alerts:
        console.print(
            f"[dim]{res.checked_at_utc}[/dim] alerts_triggered={len(res.triggered_alerts)} "
            f"expired={res.expired_alerts} notes={res.notes}"
        )


@app.command("status")
def cmd_status(
    home: Annotated[Path | None, typer.Option("--home")] = None,
) -> None:
    """Display current portfolio alpha vs. S&P 500, living theses, queued wakeups, and daily LLM budget."""
    cfg = load_config(home_dir=home)
    repo = StateRepository(cfg.db_path, embedding_dim=cfg.llm.embedding_dim)
    snaps = repo.list_nav_snapshots()
    a = compute_performance_analytics(snaps)
    usage = repo.get_today_llm_usage()

    console.print(
        Panel(
            f"Environment: [bold]{cfg.broker.environment.upper()}[/bold] | "
            f"Reserve Mode: [cyan]{cfg.strategy.reserve_mode}[/cyan]\n"
            f"Total NAV: [bold]{a.total_nav:.2f} {a.account_ccy}[/bold] (Cash: {a.cash_weight_pct:.1f}%)\n"
            f"Unit NAV: Bot [bold cyan]{a.bot_unit_nav:.2f}[/bold cyan] vs "
            f"S&P 500 TR [bold yellow]{a.sp500_unit_nav:.2f}[/bold yellow] | "
            f"Alpha: [bold {'green' if a.cumulative_alpha_pct >= 0 else 'red'}]{a.cumulative_alpha_pct:+.2f}%[/]\n"
            f"Today's LLM Budget: {int(usage['llm_runs'])}/{cfg.scheduler.max_llm_runs_per_day} runs | "
            f"${usage['total_cost_usd']:.3f}/${cfg.scheduler.max_daily_llm_cost_usd:.2f}",
            title="WarrenBOTfett v2 Status",
        )
    )

    theses = repo.list_theses(statuses=["HOLDING", "APPROVED", "WATCHING", "TRIMMING"])
    if theses:
        tbl = Table(title="Living Investment Theses")
        tbl.add_column("Ticker", style="cyan")
        tbl.add_column("Status")
        tbl.add_column("Conv")
        tbl.add_column("Target %", justify="right")
        tbl.add_column("Fair Value", justify="right")
        tbl.add_column("Invalidation Rule")
        for t in theses[:12]:
            fv = f"{t.fair_value_estimate:.2f}" if t.fair_value_estimate else "-"
            tbl.add_row(
                f"{t.yf_symbol} ({t.t212_ticker})",
                t.status,
                f"{t.conviction}/5",
                f"{t.target_weight_pct:.1f}%",
                fv,
                t.invalidation_rules[:55],
            )
        console.print(tbl)

    wakeups = repo.list_wakeups(statuses=["PENDING"], limit=8)
    alerts = repo.list_conditional_alerts(statuses=["ARMED"])
    if wakeups or alerts:
        stbl = Table(title="Armed Self-Triggers & Price Alerts")
        stbl.add_column("Type")
        stbl.add_column("When / Condition", style="yellow")
        stbl.add_column("Mode")
        stbl.add_column("Objective")
        for w in wakeups:
            stbl.add_row(f"Wakeup #{w.id}", w.wake_at_utc, w.run_mode, w.objective[:60])
        for al in alerts:
            stbl.add_row(
                f"Alert #{al.id}",
                f"{al.yf_symbol} {al.metric} {al.operator} {al.threshold}",
                al.run_mode,
                al.objective[:60],
            )
        console.print(stbl)


@app.command("export-dashboard")
def cmd_export_dashboard(
    output: Annotated[Path | None, typer.Option("--output", "-o")] = None,
    home: Annotated[Path | None, typer.Option("--home")] = None,
) -> None:
    """Export sanitized JSON telemetry for the static GitHub Pages dashboard."""
    cfg = load_config(home_dir=home)
    repo = StateRepository(cfg.db_path, embedding_dim=cfg.llm.embedding_dim)
    memory = MemoryStore(repo, embed_fn=make_gemini_embedder(None, dim=cfg.llm.embedding_dim))
    out = export_dashboard_bundle(cfg, repo, memory, output_path=output)
    console.print(f"Exported sanitized dashboard bundle to [cyan]{out}[/cyan]")


@app.command("backup")
def cmd_backup(
    home: Annotated[Path | None, typer.Option("--home")] = None,
) -> None:
    """Create an online compressed SQLite backup in ~/.warrenbotfett/backups/."""
    cfg = load_config(home_dir=home)
    target = backup_database(cfg.db_path, cfg.backups_dir)
    console.print(f"Database backup written to [green]{target}[/green]")


@app.command("secrets")
def cmd_secrets(
    action: Annotated[str, typer.Argument(help="check | edit")] = "check",
    home: Annotated[Path | None, typer.Option("--home")] = None,
) -> None:
    """Verify in-memory SOPS decryption (`check`) or edit `secrets.sops.yaml` (`edit`)."""
    import subprocess

    resolved_home = (home or load_config().home_dir).expanduser().resolve()
    sops_file = resolve_sops_secrets_file(resolved_home, workspace_dir=Path.cwd())
    if sops_file is None:
        console.print("[red]No `secrets.sops.yaml` found.[/red]")
        raise typer.Exit(code=1)

    act = action.strip().lower()
    if act == "edit":
        sops_bin = find_sops_binary()
        if not sops_bin:
            console.print("[red]`sops` binary not found on PATH.[/red]")
            raise typer.Exit(code=1)
        sub_env = resolve_age_key_env(resolved_home, workspace_dir=Path.cwd())
        raise typer.Exit(code=subprocess.call([sops_bin, str(sops_file)], env=sub_env))

    if act != "check":
        raise typer.BadParameter("Action must be 'check' or 'edit'.")

    cfg = load_config(home_dir=resolved_home, strict_sops=True)
    sec = cfg.secrets
    tbl = Table(title=f"SOPS Secrets Check ({sops_file.name})")
    tbl.add_column("Secret Key", style="cyan")
    tbl.add_column("Status")
    fields = [
        ("TRADING212_API_KEY", sec.trading212_api_key is not None),
        ("TRADING212_API_SECRET", sec.trading212_api_secret is not None),
        ("GEMINI_API_KEY", sec.gemini_api_key is not None),
        ("OPENAI_API_KEY", sec.openai_api_key is not None),
        ("ANTHROPIC_API_KEY", sec.anthropic_api_key is not None),
        ("FINNHUB_API_KEY", sec.finnhub_api_key is not None),
        ("LOGFIRE_TOKEN", sec.logfire_token is not None),
        ("TELEGRAM_BOT_TOKEN", sec.telegram_bot_token is not None),
        ("DISCORD_WEBHOOK_URL", sec.discord_webhook_url is not None),
        ("WARRENBOT_GH_PAT", sec.github_pat is not None),
        ("YOUTUBE_CLIENT_ID", sec.youtube_client_id is not None),
        ("YOUTUBE_CLIENT_SECRET", sec.youtube_client_secret is not None),
        ("YOUTUBE_REFRESH_TOKEN", sec.youtube_refresh_token is not None),
    ]
    for name, present in fields:
        tbl.add_row(name, "[bold green]✓ decrypted[/]" if present else "[dim]— empty[/]")
    console.print(tbl)


if __name__ == "__main__":
    app()
