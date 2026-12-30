"""Typed configuration and SOPS + age secret management for WarrenBOTfett v2.

Secrets are stored exclusively in SOPS-encrypted `secrets.sops.yaml` and
decrypted strictly in memory via `sops` (using `SOPS_AGE_KEY`, `SOPS_AGE_KEY_FILE`,
`./age-key.txt`, or `~/.warrenbotfett/age-key.txt`). No plaintext `.env` files are used.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any, Literal

import tomli_w
from pydantic import BaseModel, Field, SecretStr, field_validator


def default_home_dir() -> Path:
    env_home = os.environ.get("WARRENBOT_HOME")
    if env_home:
        return Path(env_home).expanduser().resolve()
    return (Path.home() / ".warrenbotfett").resolve()


def _repo_root_fallback() -> Path:
    return Path(__file__).resolve().parents[2]


class BrokerConfig(BaseModel):
    environment: Literal["demo", "live"] = "demo"
    account_currency: str = "EUR"
    fx_fee_bps: float = Field(
        default=15.0,
        description="Cross-currency FX fee in basis points (Trading 212 charges 15 bps on live cross-currency trades).",
    )
    allow_extended_hours: bool = False
    request_timeout_sec: float = 20.0
    instrument_cache_ttl_hours: int = 24

    @property
    def base_url(self) -> str:
        host = "live.trading212.com" if self.environment == "live" else "demo.trading212.com"
        return f"https://{host}/api/v0"


class StrategyConfig(BaseModel):
    reserve_mode: Literal["money_market", "sp500", "cash"] = Field(
        default="money_market",
        description="Where money that is not in a company waits: a euro overnight-rate fund, an S&P 500 fund, or plain cash.",
    )
    money_market_fund_t212_ticker: str = Field(
        default="DBXTd_EQ",
        description="Xtrackers II EUR Overnight Rate Swap (Acc), XEON.DE. Earns about the euro overnight rate.",
    )
    sp500_fund_t212_ticker: str = Field(
        default="SXR8d_EQ",
        description="iShares Core S&P 500 (Acc), SXR8.DE. Bought in euros, so there is no FX fee.",
    )
    benchmark_yf_total_return_ticker: str = "^SP500TR"
    benchmark_yf_etf_ticker: str = "SPY"
    min_cash_buffer_pct: float = 2.0
    target_position_count_min: int = 6
    target_position_count_max: int = 15

    @field_validator("reserve_mode", mode="before")
    @classmethod
    def _upgrade_saved_mode(cls, value: Any) -> Any:
        """`warrenbot init` saved the former default in every config.toml, so it is not a choice anyone made."""
        return {"sp500_etf_parking": "money_market", "pure_cash": "cash"}.get(value, value)

    @property
    def reserve_ticker(self) -> str | None:
        """The fund that holds the reserve, or None if it stays in cash."""
        return {
            "money_market": self.money_market_fund_t212_ticker,
            "sp500": self.sp500_fund_t212_ticker,
        }.get(self.reserve_mode)

    @property
    def reserve_funds(self) -> list[str]:
        """Both funds, because the account can still hold one after the setting has moved to the other."""
        return [self.money_market_fund_t212_ticker, self.sp500_fund_t212_ticker]

    def is_reserve(self, t212_ticker: str) -> bool:
        return self.reserve_ticker is not None and t212_ticker.upper() == self.reserve_ticker.upper()

    def is_former_reserve(self, t212_ticker: str) -> bool:
        funds = {fund.upper() for fund in self.reserve_funds}
        return t212_ticker.upper() in funds and not self.is_reserve(t212_ticker)


class RiskConfig(BaseModel):
    max_single_position_pct: float = 15.0
    max_sector_weight_pct: float = 35.0
    max_single_order_pct: float = 10.0
    min_trade_notional_eur: float = 25.0
    max_order_pct_of_free_cash: float = Field(
        default=95.0,
        description="Trading 212 rejects a single order worth more than about this share of free cash.",
    )
    min_rebalance_delta_pct: float = 1.5
    max_daily_turnover_pct: float = 25.0
    max_daily_loss_circuit_breaker_pct: float = 4.0
    require_active_thesis_for_buys: bool = True
    require_exchange_open_for_market_orders: bool = True
    dry_run: bool = False


class LLMConfig(BaseModel):
    primary_model: str = "google:gemini-4-carbon"
    primary_fallbacks: list[str] = Field(
        default_factory=lambda: [
            "google:gemini-4-neon",
            "google:gemini-4-hydrogen",
            "google:gemini-4-helium",
            "google:gemini-3.8-flash",
            "google:gemini-3.5-flash-lite",
        ]
    )
    fast_model: str = "google:gemini-4-helium"
    fast_fallbacks: list[str] = Field(
        default_factory=lambda: [
            "google:gemini-4-hydrogen",
            "google:gemini-3.8-flash",
            "google:gemini-3.5-flash-lite",
        ]
    )
    embedding_model: str = "gemini-embedding-2"
    embedding_dim: int = 256
    enable_red_team: bool = True
    red_team_min_buy_weight_pct: float = 3.0


class SchedulerConfig(BaseModel):
    github_repo: str = "scheuclu/WarrenBOTfett"
    workflow_file: str = "warrenbot.yml"
    git_branch: str = "main"
    max_llm_runs_per_day: int = 6
    min_cooldown_minutes: int = 15
    max_daily_llm_cost_usd: float = 5.0
    daily_market_session_utc: str = "15:00"
    daily_snapshot_utc: str = "21:20"
    weekly_deep_research_weekday: int = Field(
        default=6, ge=0, le=6, description="0=Monday .. 6=Sunday"
    )
    weekly_deep_research_utc: str = "16:00"

    def regular_sessions(self) -> list[dict[str, Any]]:
        """The LLM sessions `PulseDispatcher.tick` starts every week. Weekdays: 0=Monday .. 6=Sunday."""
        return [
            {
                "trigger_source": "baseline_market_session",
                "run_mode": "MARKET_SESSION",
                "weekdays": [0, 1, 2, 3, 4],
                "time_utc": self.daily_market_session_utc,
            },
            {
                "trigger_source": "baseline_weekly_research",
                "run_mode": "DEEP_RESEARCH",
                "weekdays": [self.weekly_deep_research_weekday],
                "time_utc": self.weekly_deep_research_utc,
            },
        ]


class ReportingConfig(BaseModel):
    auto_export_dashboard: bool = True
    dashboard_data_relpath: str = "dashboard/data/dashboard.json"
    sec_user_agent: str = "WarrenBOTfett/2.0 (autonomous-research@warrenbotfett.local)"


class SecretsConfig(BaseModel):
    trading212_api_key: SecretStr | None = None
    trading212_api_secret: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    finnhub_api_key: SecretStr | None = None
    logfire_token: SecretStr | None = None
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None
    discord_webhook_url: SecretStr | None = None
    github_pat: SecretStr | None = None
    youtube_client_id: str | None = None
    youtube_client_secret: SecretStr | None = None
    youtube_refresh_token: SecretStr | None = None

    def trading212_auth_header(self) -> str:
        """Build Trading 212 HTTP Authorization header.

        Prefers v0 HTTP Basic Auth (`Basic base64(API_KEY:API_SECRET)`).
        Falls back gracefully if a pre-formatted `Basic ...` header or legacy token was provided.
        """
        if not self.trading212_api_key:
            raise ValueError(
                "Missing TRADING212_API_KEY (and TRADING212_API_SECRET). "
                "Add them to SOPS-encrypted `secrets.sops.yaml` via `warrenbot secrets edit`."
            )
        raw_key = self.trading212_api_key.get_secret_value().strip()
        if raw_key.lower().startswith("basic "):
            return raw_key
        if self.trading212_api_secret:
            raw_secret = self.trading212_api_secret.get_secret_value().strip()
            token = base64.b64encode(f"{raw_key}:{raw_secret}".encode()).decode("ascii")
            return f"Basic {token}"
        if ":" in raw_key:
            token = base64.b64encode(raw_key.encode()).decode("ascii")
            return f"Basic {token}"
        return raw_key


class AppConfig(BaseModel):
    home_dir: Path = Field(default_factory=default_home_dir)
    db_file: Path | None = Field(
        default=None,
        exclude=True,
        description="Explicit path to SQLite DB (defaults to repo `data/warrenbot.db` under Git LFS).",
    )
    broker: BrokerConfig = Field(default_factory=BrokerConfig)
    strategy: StrategyConfig = Field(default_factory=StrategyConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig)
    reporting: ReportingConfig = Field(default_factory=ReportingConfig)
    secrets: SecretsConfig = Field(default_factory=SecretsConfig, exclude=True)

    @property
    def data_dir(self) -> Path:
        if self.db_file is not None:
            return self.db_file.parent
        return self.home_dir / "data"

    @property
    def db_path(self) -> Path:
        if self.db_file is not None:
            return self.db_file
        return self.data_dir / "warrenbot.db"

    @property
    def backups_dir(self) -> Path:
        return self.home_dir / "backups"

    @property
    def cache_dir(self) -> Path:
        return self.home_dir / "cache"

    @property
    def logs_dir(self) -> Path:
        return self.home_dir / "logs"

    @property
    def config_path(self) -> Path:
        return self.home_dir / "config.toml"

    @property
    def lock_path(self) -> Path:
        return self.home_dir / "run.lock"

    @property
    def age_key_path(self) -> Path:
        return self.home_dir / "age-key.txt"

    def ensure_directories(self) -> None:
        self.home_dir.mkdir(parents=True, exist_ok=True)
        for sub in (self.data_dir, self.backups_dir, self.cache_dir, self.logs_dir):
            sub.mkdir(parents=True, exist_ok=True)

    def write_default_toml(self, overwrite: bool = False) -> Path:
        self.ensure_directories()
        if self.config_path.exists() and not overwrite:
            return self.config_path
        payload = self.model_dump(mode="json", exclude={"home_dir", "secrets"})
        with self.config_path.open("wb") as fh:
            tomli_w.dump(payload, fh)
        return self.config_path


def _secret(val: str | None) -> SecretStr | None:
    if val is None:
        return None
    stripped = str(val).strip()
    return SecretStr(stripped) if stripped else None


def find_sops_binary() -> str | None:
    found = shutil.which("sops")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/sops", "/usr/local/bin/sops"):
        if Path(candidate).is_file():
            return candidate
    return None


def resolve_sops_secrets_file(
    home_dir: Path, workspace_dir: Path | None = None
) -> Path | None:
    if explicit := os.environ.get("WARRENBOT_SECRETS_FILE"):
        p = Path(explicit).expanduser().resolve()
        return p if p.is_file() else None
    candidates: list[Path] = []
    if workspace_dir is not None:
        candidates.append(workspace_dir / "secrets.sops.yaml")
    candidates.append(Path.cwd() / "secrets.sops.yaml")
    candidates.append(_repo_root_fallback() / "secrets.sops.yaml")
    candidates.append(home_dir / "secrets.sops.yaml")
    for c in candidates:
        if c.is_file():
            return c.resolve()
    return None


def resolve_age_key_env(
    home_dir: Path,
    workspace_dir: Path | None = None,
    sops_file: Path | None = None,
) -> dict[str, str]:
    """Build subprocess environment with SOPS age key located automatically if not already set."""
    sub_env = dict(os.environ)
    if sub_env.get("SOPS_AGE_KEY") or sub_env.get("SOPS_AGE_KEY_FILE"):
        return sub_env

    key_candidates: list[Path] = []
    if sops_file is not None:
        key_candidates.append(sops_file.parent / "age-key.txt")
    if workspace_dir is not None:
        key_candidates.append(workspace_dir / "age-key.txt")
    key_candidates.append(home_dir / "age-key.txt")
    if workspace_dir is None:
        key_candidates.append(Path.cwd() / "age-key.txt")
    key_candidates.append(_repo_root_fallback() / "age-key.txt")
    key_candidates.append(Path.home() / "Library/Application Support/sops/age/keys.txt")
    key_candidates.append(Path.home() / ".config/sops/age/keys.txt")

    for kp in key_candidates:
        if kp.is_file():
            sub_env["SOPS_AGE_KEY_FILE"] = str(kp.resolve())
            break
    return sub_env


def decrypt_sops_secrets(
    sops_file: Path,
    *,
    home_dir: Path,
    workspace_dir: Path | None = None,
) -> dict[str, str]:
    """Decrypt a SOPS-encrypted YAML/JSON secrets file strictly in memory via `sops -d`."""
    sops_bin = find_sops_binary()
    if not sops_bin:
        raise RuntimeError(
            f"Found encrypted secrets file {sops_file}, but `sops` binary is not installed."
        )
    sub_env = resolve_age_key_env(
        home_dir, workspace_dir=workspace_dir, sops_file=sops_file
    )
    proc = subprocess.run(
        [sops_bin, "--decrypt", "--output-type", "json", str(sops_file)],
        env=sub_env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "unknown error"
        raise RuntimeError(
            f"SOPS failed to decrypt {sops_file}: {err}. "
            "Set SOPS_AGE_KEY or place your private key at ~/.warrenbotfett/age-key.txt (chmod 600)."
        )
    parsed = json.loads(proc.stdout)
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected flat key/value mapping in {sops_file}")
    return {str(k): str(v) for k, v in parsed.items() if v is not None}


def load_secrets(
    home_dir: Path,
    workspace_dir: Path | None = None,
    *,
    strict_sops: bool = False,
) -> SecretsConfig:
    """Load secrets strictly from in-memory SOPS decryption + process environment (no .env files)."""
    sops_values: dict[str, str] = {}
    sops_file = resolve_sops_secrets_file(home_dir, workspace_dir=workspace_dir)
    if sops_file is not None:
        try:
            sops_values = decrypt_sops_secrets(
                sops_file, home_dir=home_dir, workspace_dir=workspace_dir
            )
        except Exception:
            if strict_sops:
                raise
            # Allow offline unit tests / status checks without local age key if env vars suffice
            sops_values = {}

    def _pick(*names: str) -> str | None:
        for n in names:
            env_val = os.environ.get(n)
            if env_val and env_val.strip():
                return env_val.strip()
        for n in names:
            s_val = sops_values.get(n)
            if s_val and str(s_val).strip():
                return str(s_val).strip()
        return None

    t212_key = _pick("TRADING212_API_KEY", "TRADING212_KEY")
    t212_secret = _pick("TRADING212_API_SECRET")
    gemini_key = _pick("GEMINI_API_KEY", "GOOGLE_API_KEY")

    # Expose GEMINI_API_KEY in process memory for pydantic-ai / google-genai SDKs
    if gemini_key and not os.environ.get("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = gemini_key

    return SecretsConfig(
        trading212_api_key=_secret(t212_key),
        trading212_api_secret=_secret(t212_secret),
        gemini_api_key=_secret(gemini_key),
        openai_api_key=_secret(_pick("OPENAI_API_KEY")),
        anthropic_api_key=_secret(_pick("ANTHROPIC_API_KEY")),
        finnhub_api_key=_secret(_pick("FINNHUB_API_KEY")),
        logfire_token=_secret(_pick("LOGFIRE_TOKEN")),
        telegram_bot_token=_secret(_pick("TELEGRAM_BOT_TOKEN")),
        telegram_chat_id=_pick("TELEGRAM_CHAT_ID"),
        discord_webhook_url=_secret(_pick("DISCORD_WEBHOOK_URL")),
        github_pat=_secret(_pick("WARRENBOT_GH_PAT", "GH_TOKEN", "GITHUB_TOKEN")),
        youtube_client_id=_pick("YOUTUBE_CLIENT_ID"),
        youtube_client_secret=_secret(_pick("YOUTUBE_CLIENT_SECRET")),
        youtube_refresh_token=_secret(_pick("YOUTUBE_REFRESH_TOKEN")),
    )


def load_config(
    home_dir: Path | None = None,
    workspace_dir: Path | None = None,
    *,
    strict_sops: bool = False,
) -> AppConfig:
    resolved_home = (home_dir or default_home_dir()).expanduser().resolve()
    resolved_ws = (workspace_dir or Path.cwd()).expanduser().resolve()
    config_file = resolved_home / "config.toml"
    raw: dict = {}
    if config_file.exists():
        with config_file.open("rb") as fh:
            raw = tomllib.load(fh)

    secrets = load_secrets(
        resolved_home, workspace_dir=resolved_ws, strict_sops=strict_sops
    )

    # When home_dir is NOT overridden (normal repo/runner execution), use the
    # Git-LFS-tracked `<repo>/data/warrenbot.db` inside the repository.
    default_db: Path | None = None
    if env_db := os.environ.get("WARRENBOT_DB_PATH"):
        default_db = Path(env_db).expanduser().resolve()
    elif home_dir is None and not os.environ.get("WARRENBOT_HOME"):
        repo_root = (
            resolved_ws
            if (resolved_ws / "pyproject.toml").exists()
            else _repo_root_fallback()
        )
        default_db = (repo_root / "data" / "warrenbot.db").resolve()

    cfg = AppConfig(home_dir=resolved_home, db_file=default_db, secrets=secrets, **raw)

    # Auto-upgrade deprecated defaults in pre-existing ~/.warrenbotfett/config.toml files
    if "google:gemini-4-hydrogen" not in cfg.llm.primary_fallbacks:
        idx = (
            cfg.llm.primary_fallbacks.index("google:gemini-4-neon") + 1
            if "google:gemini-4-neon" in cfg.llm.primary_fallbacks
            else 0
        )
        cfg.llm.primary_fallbacks.insert(idx, "google:gemini-4-hydrogen")
    if "google:gemini-4-hydrogen" not in cfg.llm.fast_fallbacks:
        cfg.llm.fast_fallbacks.insert(0, "google:gemini-4-hydrogen")

    if os.environ.get("WARRENBOT_DRY_RUN", "").lower() in {"1", "true", "yes"}:
        cfg.risk.dry_run = True
    if env_mode := os.environ.get("WARRENBOT_BROKER_ENV"):
        if env_mode in {"demo", "live"}:
            cfg.broker.environment = env_mode  # type: ignore[assignment]

    return cfg
