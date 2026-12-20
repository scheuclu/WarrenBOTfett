"""SQLite WAL connection factory, schema migrations, backups, and advisory file locking."""

from __future__ import annotations

import fcntl
import gzip
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType

SCHEMA_VERSION = 1

CORE_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

-- Layer 1: Constitutional & Macro Strategic Plan
CREATE TABLE IF NOT EXISTS strategic_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period_label TEXT NOT NULL,
    macro_regime_view TEXT NOT NULL,
    target_cash_buffer_pct REAL NOT NULL DEFAULT 2.0,
    sector_tilts_json TEXT NOT NULL DEFAULT '{}',
    active_rules_summary TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Layer 2A: Living Investment Theses
CREATE TABLE IF NOT EXISTS investment_theses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    t212_ticker TEXT NOT NULL UNIQUE,
    yf_symbol TEXT NOT NULL,
    company_name TEXT NOT NULL DEFAULT '',
    sector TEXT NOT NULL DEFAULT 'Unknown',
    status TEXT NOT NULL CHECK (status IN ('WATCHING', 'APPROVED', 'HOLDING', 'TRIMMING', 'EXITED', 'INVALIDATED')),
    conviction INTEGER NOT NULL CHECK (conviction BETWEEN 1 AND 5),
    target_weight_pct REAL NOT NULL DEFAULT 0.0,
    entry_price_target REAL,
    fair_value_estimate REAL,
    currency TEXT NOT NULL DEFAULT 'USD',
    time_horizon_months INTEGER NOT NULL DEFAULT 12,
    bull_case TEXT NOT NULL,
    bear_case TEXT NOT NULL,
    catalysts_json TEXT NOT NULL DEFAULT '[]',
    invalidation_rules TEXT NOT NULL,
    red_team_verdict TEXT NOT NULL DEFAULT '',
    next_review_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS thesis_revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thesis_id INTEGER NOT NULL REFERENCES investment_theses(id) ON DELETE CASCADE,
    run_id INTEGER,
    change_summary TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Layer 2B: Multi-Day Long-Term Research Backlog & Plans
CREATE TABLE IF NOT EXISTS research_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'DEEP_DIVE'
        CHECK (category IN ('SCREENING', 'DEEP_DIVE', 'PORTFOLIO_REVIEW', 'POST_MORTEM', 'MACRO')),
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'IN_PROGRESS', 'DONE', 'CANCELLED')),
    priority INTEGER NOT NULL DEFAULT 3 CHECK (priority BETWEEN 1 AND 5),
    related_tickers_json TEXT NOT NULL DEFAULT '[]',
    checklist_json TEXT NOT NULL DEFAULT '[]',
    findings_markdown TEXT NOT NULL DEFAULT '',
    due_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Layer 3: Episodic Memory + FTS5 + Vector Embeddings
CREATE TABLE IF NOT EXISTS episodic_memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER,
    memory_type TEXT NOT NULL
        CHECK (memory_type IN ('DECISION', 'EARNINGS_NOTE', 'POST_MORTEM', 'COUNTERFACTUAL', 'LESSON_LEARNED', 'MACRO_OBSERVATION')),
    related_tickers TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    importance_score REAL NOT NULL DEFAULT 0.5,
    embedding_blob BLOB,
    created_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS episodic_memories_fts USING fts5(
    title,
    summary,
    related_tickers,
    memory_type,
    content='episodic_memories',
    content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS trg_memories_ai AFTER INSERT ON episodic_memories BEGIN
    INSERT INTO episodic_memories_fts(rowid, title, summary, related_tickers, memory_type)
    VALUES (new.id, new.title, new.summary, new.related_tickers, new.memory_type);
END;

CREATE TRIGGER IF NOT EXISTS trg_memories_ad AFTER DELETE ON episodic_memories BEGIN
    INSERT INTO episodic_memories_fts(episodic_memories_fts, rowid, title, summary, related_tickers, memory_type)
    VALUES ('delete', old.id, old.title, old.summary, old.related_tickers, old.memory_type);
END;

CREATE TRIGGER IF NOT EXISTS trg_memories_au AFTER UPDATE ON episodic_memories BEGIN
    INSERT INTO episodic_memories_fts(episodic_memories_fts, rowid, title, summary, related_tickers, memory_type)
    VALUES ('delete', old.id, old.title, old.summary, old.related_tickers, old.memory_type);
    INSERT INTO episodic_memories_fts(rowid, title, summary, related_tickers, memory_type)
    VALUES (new.id, new.title, new.summary, new.related_tickers, new.memory_type);
END;

CREATE TABLE IF NOT EXISTS seen_articles (
    url_hash TEXT PRIMARY KEY,
    yf_symbol TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    published_at TEXT,
    first_seen_at TEXT NOT NULL
);

-- Layer 4: Broker Universe Cache & Exact Financial Ledger
CREATE TABLE IF NOT EXISTS instruments_cache (
    t212_ticker TEXT PRIMARY KEY,
    isin TEXT NOT NULL DEFAULT '',
    yf_symbol TEXT NOT NULL DEFAULT '',
    sec_cik TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL DEFAULT '',
    short_name TEXT NOT NULL DEFAULT '',
    instrument_type TEXT NOT NULL DEFAULT 'STOCK',
    currency_code TEXT NOT NULL DEFAULT 'USD',
    sector TEXT NOT NULL DEFAULT 'Unknown',
    min_trade_quantity REAL NOT NULL DEFAULT 0.001,
    max_open_quantity REAL,
    working_schedule_id INTEGER,
    is_sp500 INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_instruments_yf ON instruments_cache(yf_symbol);
CREATE INDEX IF NOT EXISTS idx_instruments_isin ON instruments_cache(isin);

CREATE TABLE IF NOT EXISTS exchanges_cache (
    schedule_id INTEGER PRIMARY KEY,
    exchange_id INTEGER NOT NULL,
    exchange_name TEXT NOT NULL,
    time_events_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_uid TEXT NOT NULL UNIQUE,
    run_mode TEXT NOT NULL,
    trigger_source TEXT NOT NULL DEFAULT 'manual',
    wakeup_id INTEGER,
    status TEXT NOT NULL CHECK (status IN ('RUNNING', 'COMPLETED', 'FAILED', 'SKIPPED')),
    model_used TEXT NOT NULL DEFAULT '',
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0.0,
    summary_markdown TEXT NOT NULL DEFAULT '',
    decisions_json TEXT NOT NULL DEFAULT '{}',
    error_message TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS orders_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_order_uid TEXT NOT NULL UNIQUE,
    run_id INTEGER REFERENCES agent_runs(id),
    thesis_id INTEGER REFERENCES investment_theses(id),
    t212_order_id INTEGER,
    t212_ticker TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('BUY', 'SELL')),
    order_type TEXT NOT NULL CHECK (order_type IN ('MARKET', 'LIMIT', 'STOP', 'STOP_LIMIT')),
    requested_notional_ccy REAL NOT NULL DEFAULT 0.0,
    quantity REAL NOT NULL,
    limit_price REAL,
    stop_price REAL,
    status TEXT NOT NULL,
    filled_quantity REAL,
    fill_price REAL,
    reasoning TEXT NOT NULL DEFAULT '',
    raw_response_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cash_flows (
    reference TEXT PRIMARY KEY,
    flow_type TEXT NOT NULL CHECK (flow_type IN ('INITIAL_SEED', 'DEPOSIT', 'WITHDRAW')),
    amount_account_ccy REAL NOT NULL,
    occurred_at TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dividends_ledger (
    reference TEXT PRIMARY KEY,
    t212_ticker TEXT NOT NULL,
    amount_account_ccy REAL NOT NULL,
    paid_on TEXT NOT NULL,
    quantity REAL,
    raw_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS daily_nav_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_date TEXT NOT NULL UNIQUE,
    captured_at TEXT NOT NULL,
    account_ccy TEXT NOT NULL DEFAULT 'EUR',
    free_cash REAL NOT NULL,
    invested_cost REAL NOT NULL,
    positions_market_value REAL NOT NULL,
    total_nav REAL NOT NULL,
    net_external_flow_today REAL NOT NULL DEFAULT 0.0,
    bot_unit_nav REAL NOT NULL,
    sp500_tr_price_ccy REAL NOT NULL,
    sp500_shadow_units REAL NOT NULL,
    sp500_shadow_value REAL NOT NULL,
    sp500_unit_nav REAL NOT NULL,
    cumulative_alpha_pct REAL NOT NULL,
    eur_usd_rate REAL NOT NULL DEFAULT 1.0,
    positions_json TEXT NOT NULL DEFAULT '[]'
);

-- Layer 5: Self-Triggering Wakeup Queue & Zero-Token Price Alerts
CREATE TABLE IF NOT EXISTS scheduled_wakeups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_by_run_id INTEGER REFERENCES agent_runs(id),
    wake_at_utc TEXT NOT NULL,
    run_mode TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 3 CHECK (priority BETWEEN 1 AND 5),
    objective TEXT NOT NULL,
    context_tickers_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'DISPATCHED', 'COMPLETED', 'CANCELLED', 'SKIPPED_BUDGET')),
    dispatched_at TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_wakeups_pending ON scheduled_wakeups(status, wake_at_utc);

CREATE TABLE IF NOT EXISTS conditional_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_by_run_id INTEGER REFERENCES agent_runs(id),
    yf_symbol TEXT NOT NULL,
    metric TEXT NOT NULL CHECK (metric IN ('PRICE', 'INTRADAY_PCT_CHANGE')),
    operator TEXT NOT NULL CHECK (operator IN ('<=', '>=')),
    threshold REAL NOT NULL,
    run_mode TEXT NOT NULL DEFAULT 'TACTICAL_CHECK',
    objective TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ARMED'
        CHECK (status IN ('ARMED', 'TRIGGERED', 'EXPIRED', 'CANCELLED')),
    expires_at_utc TEXT NOT NULL,
    last_checked_value REAL,
    last_checked_at TEXT,
    triggered_at TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_alerts_armed ON conditional_alerts(status, expires_at_utc);
"""


def try_load_sqlite_vec(conn: sqlite3.Connection) -> bool:
    """Attempt to load sqlite-vec extension on connection; return True if loaded."""
    if not hasattr(conn, "enable_load_extension"):
        return False
    try:
        import sqlite_vec

        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        return True
    except Exception:
        return False


def connect_db(db_path: Path, load_vec: bool = True) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    if load_vec:
        try_load_sqlite_vec(conn)
    return conn


def init_db(db_path: Path, embedding_dim: int = 256) -> bool:
    """Initialize schema and optional vec0 virtual table. Returns True if sqlite-vec is active."""
    conn = connect_db(db_path, load_vec=True)
    try:
        vec_loaded = False
        try:
            conn.execute("SELECT vec_version();")
            vec_loaded = True
        except sqlite3.OperationalError:
            vec_loaded = False

        with conn:
            conn.executescript(CORE_DDL)
            if vec_loaded:
                conn.execute(
                    f"""
                    CREATE VIRTUAL TABLE IF NOT EXISTS episodic_memories_vec
                    USING vec0(
                        memory_id INTEGER PRIMARY KEY,
                        embedding float[{int(embedding_dim)}]
                    );
                    """
                )
            now_iso = datetime.now(UTC).isoformat()
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                (SCHEMA_VERSION, now_iso),
            )
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        return vec_loaded
    finally:
        conn.close()


def checkpoint_db(db_path: Path) -> None:
    """Flush all WAL frames into `db_path` and truncate `.db-wal` before Git LFS staging."""
    if not db_path.exists():
        return
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    try:
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    finally:
        conn.close()


def backup_database(db_path: Path, backups_dir: Path, keep_last: int = 14) -> Path:
    """Perform a consistent online SQLite backup compressed with gzip and prune old snapshots."""
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    raw_tmp = backups_dir / f"warrenbot-{stamp}.db"
    gz_target = backups_dir / f"warrenbot-{stamp}.db.gz"

    src = connect_db(db_path, load_vec=False)
    dst = sqlite3.connect(str(raw_tmp))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    with raw_tmp.open("rb") as f_in, gzip.open(gz_target, "wb", compresslevel=6) as f_out:
        shutil.copyfileobj(f_in, f_out)
    raw_tmp.unlink(missing_ok=True)

    backups = sorted(backups_dir.glob("warrenbot-*.db.gz"))
    if keep_last > 0 and len(backups) > keep_last:
        for stale in backups[:-keep_last]:
            stale.unlink(missing_ok=True)
    return gz_target


class RunLockError(RuntimeError):
    """Raised when another WarrenBOTfett run holds the active execution lock."""


class RunLock:
    """Non-blocking POSIX file lock preventing overlapping broker runs on the Mac Mini."""

    def __init__(self, lock_path: Path) -> None:
        self.lock_path = lock_path
        self._fd: int | None = None

    def acquire(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        import os

        fd = os.open(str(self.lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(fd)
            raise RunLockError(
                f"Another WarrenBOTfett process already holds lock {self.lock_path}"
            ) from exc
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()} {datetime.now(UTC).isoformat()}\n".encode("ascii"))
        self._fd = fd

    def release(self) -> None:
        if self._fd is not None:
            import os

            try:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            finally:
                os.close(self._fd)
                self._fd = None

    def __enter__(self) -> RunLock:
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.release()
