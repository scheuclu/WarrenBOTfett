"""Tests for AppConfig, Basic Auth encoding, SQLite WAL schema, hybrid RRF memory, and RunLock."""

from __future__ import annotations

import base64
import shutil
import subprocess
from pathlib import Path

import pytest
from pydantic import SecretStr

from warrenbot.config import AppConfig, SecretsConfig, load_config
from warrenbot.db.memory import MemoryStore, build_cognitive_briefing
from warrenbot.db.repository import (
    ResearchTaskRecord,
    StateRepository,
    StrategicPlanRecord,
    ThesisRecord,
)
from warrenbot.db.schema import RunLock, RunLockError, backup_database, checkpoint_db


def test_trading212_basic_auth_header_encoding() -> None:
    sec = SecretsConfig(
        trading212_api_key=SecretStr("my_key_123"),
        trading212_api_secret=SecretStr("my_secret_456"),
    )
    hdr = sec.trading212_auth_header()
    expected = base64.b64encode(b"my_key_123:my_secret_456").decode("ascii")
    assert hdr == f"Basic {expected}"


def test_sqlite_layers_hybrid_memory_and_backup(tmp_path: Path) -> None:
    cfg = AppConfig(home_dir=tmp_path / "wb_home")
    cfg.write_default_toml()
    assert cfg.config_path.exists()

    repo = StateRepository(cfg.db_path, embedding_dim=128)

    # Layer 1: Strategic Plan
    plan_id = repo.upsert_strategic_plan(
        StrategicPlanRecord(
            period_label="2026-Q4",
            macro_regime_view="Disinflationary expansion with elevated tech capex",
            target_cash_buffer_pct=3.0,
            sector_tilts={"Information Technology": "Overweight"},
            active_rules_summary="Max 15% per stock; require red-team approval.",
        )
    )
    assert plan_id > 0
    active_plan = repo.get_active_strategic_plan()
    assert active_plan is not None
    assert active_plan.period_label == "2026-Q4"

    # Layer 2A: Living Thesis + Revision History
    tid = repo.upsert_thesis(
        ThesisRecord(
            t212_ticker="MSFT_US_EQ",
            yf_symbol="MSFT",
            company_name="Microsoft Corp.",
            sector="Information Technology",
            status="APPROVED",
            conviction=5,
            target_weight_pct=10.0,
            fair_value_estimate=490.0,
            bull_case="Enterprise cloud + Copilot seat expansion driving 15% FCF CAGR.",
            bear_case="AI data center depreciation compressing gross margins.",
            catalysts=["Q2 Azure constant-currency acceleration"],
            invalidation_rules="Exit if Azure growth decelerates below 24% YoY for two quarters.",
        ),
        change_summary="Initial approval",
    )
    assert tid > 0
    fetched_thesis = repo.get_thesis("msft")
    assert fetched_thesis is not None
    assert fetched_thesis.t212_ticker == "MSFT_US_EQ"
    assert fetched_thesis.conviction == 5

    # Layer 2B: Multi-day Research Backlog
    task_id = repo.create_research_task(
        ResearchTaskRecord(
            title="Compare semis capital intensity across AVGO, NVDA, MU",
            category="DEEP_DIVE",
            priority=5,
            related_tickers=["AVGO", "NVDA", "MU"],
            checklist=["Pull 10-K FCF", "Check forward P/E"],
        )
    )
    repo.update_research_task(task_id, status="IN_PROGRESS", findings_append="AVGO FCF conversion >45%.")
    tasks = repo.list_research_tasks(statuses=["IN_PROGRESS"])
    assert len(tasks) == 1
    assert "AVGO FCF" in tasks[0].findings_markdown

    # Layer 3: Hybrid FTS5 + Vector Recall
    mem = MemoryStore(repo)
    mem.add_memory(
        memory_type="LESSON_LEARNED",
        title="Avoid chasing +10% post-earnings gap at >40x forward P/E",
        summary="Chasing euphoric opening gaps without limit price discipline caused -8% mean reversion.",
        related_tickers=["NVDA"],
        importance_score=0.95,
    )
    mem.add_memory(
        memory_type="EARNINGS_NOTE",
        title="MSFT cloud backlog jumped 22%",
        summary="Commercial remaining performance obligations showed durable enterprise demand.",
        related_tickers=["MSFT"],
        importance_score=0.8,
    )

    hits = mem.search("earnings gap mean reversion limit price", tickers=["NVDA"], limit=5)
    assert len(hits) >= 1
    assert "Avoid chasing" in hits[0].title

    # Briefing assembly across all layers
    briefing = build_cognitive_briefing(
        repo,
        mem,
        run_mode="MARKET_SESSION",
        trigger_objective="Check MSFT & NVDA",
        held_tickers=["MSFT"],
        focus_tickers=["NVDA"],
    )
    assert "2026-Q4" in briefing
    assert "MSFT_US_EQ" in briefing
    assert "Compare semis capital intensity" in briefing
    assert "Avoid chasing" in briefing

    # Deduplicated incremental news tracking
    articles = [
        {"title": "Microsoft expands cloud capacity", "url": "https://example.com/a1"},
        {"title": "Duplicate article", "url": "https://example.com/a1"},
    ]
    first_pass = repo.filter_unseen_articles("MSFT", articles)
    assert len(first_pass) == 1
    second_pass = repo.filter_unseen_articles("MSFT", articles)
    assert len(second_pass) == 0

    # Online compressed backup
    gz = backup_database(cfg.db_path, cfg.backups_dir)
    assert gz.exists() and gz.stat().st_size > 100

    # WAL checkpoint flushes all frames into single .db file for Git LFS staging
    checkpoint_db(cfg.db_path)
    wal_file = Path(f"{cfg.db_path}-wal")
    assert not wal_file.exists() or wal_file.stat().st_size == 0


def test_posix_run_lock_prevents_concurrent_runs(tmp_path: Path) -> None:
    lock_file = tmp_path / "run.lock"
    with RunLock(lock_file):
        with pytest.raises(RunLockError):
            with RunLock(lock_file):
                pass
    # Lock released cleanly after context exit
    with RunLock(lock_file):
        pass


@pytest.mark.skipif(
    shutil.which("sops") is None or shutil.which("age-keygen") is None,
    reason="sops and age-keygen required",
)
def test_sops_in_memory_decryption_without_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TRADING212_API_KEY", raising=False)
    monkeypatch.delenv("TRADING212_KEY", raising=False)
    monkeypatch.delenv("TRADING212_API_SECRET", raising=False)

    wb_home = tmp_path / "wb_home"
    ws_dir = tmp_path / "repo"
    wb_home.mkdir()
    ws_dir.mkdir()

    age_key_file = wb_home / "age-key.txt"
    subprocess.run(["age-keygen", "-o", str(age_key_file)], check=True, capture_output=True)
    pub_key = next(
        line.split(":", 1)[1].strip()
        for line in age_key_file.read_text(encoding="utf-8").splitlines()
        if "public key:" in line
    )

    (ws_dir / ".sops.yaml").write_text(
        f"creation_rules:\n  - path_regex: secrets\\.sops\\.ya?ml$\n    age: {pub_key}\n",
        encoding="utf-8",
    )
    sops_file = ws_dir / "secrets.sops.yaml"
    sops_file.write_text(
        "TRADING212_API_KEY: sops_t212_key\nTRADING212_API_SECRET: sops_t212_secret\n",
        encoding="utf-8",
    )
    subprocess.run(
        ["sops", "--encrypt", "--in-place", str(sops_file)],
        cwd=str(ws_dir),
        check=True,
        capture_output=True,
    )
    assert "ENC[AES256_GCM," in sops_file.read_text(encoding="utf-8")
    assert "sops_t212_secret" not in sops_file.read_text(encoding="utf-8")

    cfg = load_config(home_dir=wb_home, workspace_dir=ws_dir, strict_sops=True)
    assert cfg.secrets.trading212_api_key is not None
    assert cfg.secrets.trading212_api_key.get_secret_value() == "sops_t212_key"
    assert cfg.secrets.trading212_api_secret is not None
    assert cfg.secrets.trading212_api_secret.get_secret_value() == "sops_t212_secret"

