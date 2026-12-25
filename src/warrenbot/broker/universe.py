"""Dynamic Trading 212 <-> Yahoo Finance universe mapper, sector tagging, and market hours."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from warrenbot.broker.client import Trading212Client
from warrenbot.broker.models import Exchange, TradeableInstrument
from warrenbot.db.repository import StateRepository, utc_now_iso
from warrenbot.db.schema import connect_db

NY_TZ = ZoneInfo("America/New_York")

# Known Trading 212 legacy ticker quirks where internal T212 prefix differs from modern NYSE/NASDAQ symbol
T212_TO_YF_OVERRIDES: dict[str, str] = {
    "FB_US_EQ": "META",
    "BRK_B_US_EQ": "BRK-B",
    "BF_B_US_EQ": "BF-B",
    "SXR8d_EQ": "SXR8.DE",
    "DBXTd_EQ": "XEON.DE",
}

# Core S&P 500 leaders & sector metadata (11 GICS sectors) used for tagging, screening, and offline fallback
SP500_CORE_SECTORS: dict[str, tuple[str, str]] = {
    # Information Technology
    "AAPL": ("Apple Inc.", "Information Technology"),
    "MSFT": ("Microsoft Corp.", "Information Technology"),
    "NVDA": ("NVIDIA Corp.", "Information Technology"),
    "AVGO": ("Broadcom Inc.", "Information Technology"),
    "ORCL": ("Oracle Corp.", "Information Technology"),
    "CRM": ("Salesforce Inc.", "Information Technology"),
    "AMD": ("Advanced Micro Devices", "Information Technology"),
    "ADBE": ("Adobe Inc.", "Information Technology"),
    "CSCO": ("Cisco Systems", "Information Technology"),
    "ACN": ("Accenture plc", "Information Technology"),
    "NOW": ("ServiceNow Inc.", "Information Technology"),
    "TXN": ("Texas Instruments", "Information Technology"),
    "QCOM": ("QUALCOMM Inc.", "Information Technology"),
    "INTU": ("Intuit Inc.", "Information Technology"),
    "AMAT": ("Applied Materials", "Information Technology"),
    "MU": ("Micron Technology", "Information Technology"),
    "PANW": ("Palo Alto Networks", "Information Technology"),
    "LRCX": ("Lam Research", "Information Technology"),
    "KLAC": ("KLA Corp.", "Information Technology"),
    # Communication Services
    "GOOGL": ("Alphabet Inc. Class A", "Communication Services"),
    "META": ("Meta Platforms Inc.", "Communication Services"),
    "NFLX": ("Netflix Inc.", "Communication Services"),
    "TMUS": ("T-Mobile US", "Communication Services"),
    "DIS": ("Walt Disney Co.", "Communication Services"),
    "VZ": ("Verizon Communications", "Communication Services"),
    "CMCSA": ("Comcast Corp.", "Communication Services"),
    # Consumer Discretionary
    "AMZN": ("Amazon.com Inc.", "Consumer Discretionary"),
    "TSLA": ("Tesla Inc.", "Consumer Discretionary"),
    "HD": ("Home Depot Inc.", "Consumer Discretionary"),
    "MCD": ("McDonald's Corp.", "Consumer Discretionary"),
    "BKNG": ("Booking Holdings", "Consumer Discretionary"),
    "LOW": ("Lowe's Companies", "Consumer Discretionary"),
    "TJX": ("TJX Companies", "Consumer Discretionary"),
    "NKE": ("NIKE Inc.", "Consumer Discretionary"),
    "SBUX": ("Starbucks Corp.", "Consumer Discretionary"),
    # Financials
    "BRK-B": ("Berkshire Hathaway Class B", "Financials"),
    "JPM": ("JPMorgan Chase & Co.", "Financials"),
    "V": ("Visa Inc.", "Financials"),
    "MA": ("Mastercard Inc.", "Financials"),
    "BAC": ("Bank of America", "Financials"),
    "WFC": ("Wells Fargo & Co.", "Financials"),
    "GS": ("Goldman Sachs Group", "Financials"),
    "MS": ("Morgan Stanley", "Financials"),
    "SPGI": ("S&P Global Inc.", "Financials"),
    "BLK": ("BlackRock Inc.", "Financials"),
    "AXP": ("American Express", "Financials"),
    "PGR": ("Progressive Corp.", "Financials"),
    # Health Care
    "LLY": ("Eli Lilly and Co.", "Health Care"),
    "UNH": ("UnitedHealth Group", "Health Care"),
    "JNJ": ("Johnson & Johnson", "Health Care"),
    "ABBV": ("AbbVie Inc.", "Health Care"),
    "MRK": ("Merck & Co.", "Health Care"),
    "TMO": ("Thermo Fisher Scientific", "Health Care"),
    "ABT": ("Abbott Laboratories", "Health Care"),
    "ISRG": ("Intuitive Surgical", "Health Care"),
    "DHR": ("Danaher Corp.", "Health Care"),
    "AMGN": ("Amgen Inc.", "Health Care"),
    "VRTX": ("Vertex Pharmaceuticals", "Health Care"),
    "SYK": ("Stryker Corp.", "Health Care"),
    # Consumer Staples
    "WMT": ("Walmart Inc.", "Consumer Staples"),
    "COST": ("Costco Wholesale", "Consumer Staples"),
    "PG": ("Procter & Gamble", "Consumer Staples"),
    "KO": ("Coca-Cola Co.", "Consumer Staples"),
    "PEP": ("PepsiCo Inc.", "Consumer Staples"),
    "PM": ("Philip Morris International", "Consumer Staples"),
    # Industrials
    "GE": ("GE Aerospace", "Industrials"),
    "CAT": ("Caterpillar Inc.", "Industrials"),
    "RTX": ("RTX Corp.", "Industrials"),
    "UBER": ("Uber Technologies", "Industrials"),
    "HON": ("Honeywell International", "Industrials"),
    "ETN": ("Eaton Corp.", "Industrials"),
    "UNP": ("Union Pacific Corp.", "Industrials"),
    "DE": ("Deere & Co.", "Industrials"),
    "LMT": ("Lockheed Martin", "Industrials"),
    # Energy
    "XOM": ("Exxon Mobil Corp.", "Energy"),
    "CVX": ("Chevron Corp.", "Energy"),
    "COP": ("ConocoPhillips", "Energy"),
    "EOG": ("EOG Resources", "Energy"),
    # Utilities
    "NEE": ("NextEra Energy", "Utilities"),
    "CEG": ("Constellation Energy", "Utilities"),
    "SO": ("Southern Company", "Utilities"),
    # Materials
    "LIN": ("Linde plc", "Materials"),
    "SHW": ("Sherwin-Williams", "Materials"),
    "FCX": ("Freeport-McMoRan", "Materials"),
    # Real Estate
    "PLD": ("Prologis Inc.", "Real Estate"),
    "AMT": ("American Tower Corp.", "Real Estate"),
    "EQIX": ("Equinix Inc.", "Real Estate"),
}


def t212_to_yfinance_symbol(t212_ticker: str, short_name: str = "") -> str:
    """Translate a Trading 212 instrument ticker (e.g. `BRK_B_US_EQ`) into a Yahoo Finance symbol."""
    if t212_ticker in T212_TO_YF_OVERRIDES:
        return T212_TO_YF_OVERRIDES[t212_ticker]
    if t212_ticker.endswith("_US_EQ"):
        base = t212_ticker[: -len("_US_EQ")].replace("_", "-")
        return base
    # European exchange suffix conventions in Trading 212 (`<short><venue>_EQ`)
    venue_map = {
        "l_EQ": ".L",
        "d_EQ": ".DE",
        "p_EQ": ".PA",
        "a_EQ": ".AS",
        "m_EQ": ".MI",
        "s_EQ": ".SW",
        "e_EQ": ".MC",
    }
    for suffix, yf_ext in venue_map.items():
        if t212_ticker.endswith(suffix) and len(t212_ticker) > len(suffix):
            stem = short_name.strip() or t212_ticker[: -len(suffix)]
            stem = re.sub(r"[^A-Za-z0-9.-]", "", stem)
            return f"{stem}{yf_ext}"
    if short_name:
        return short_name.strip().replace("_", "-")
    return t212_ticker.split("_")[0]


class InstrumentInfo(BaseModel):
    t212_ticker: str
    yf_symbol: str
    isin: str = ""
    name: str = ""
    instrument_type: str = "STOCK"
    currency_code: str = "USD"
    sector: str = "Unknown"
    min_trade_quantity: float = 0.001
    max_open_quantity: float | None = None
    working_schedule_id: int | None = None
    is_sp500: bool = False


class UniverseManager:
    """Manages cached Trading 212 instrument metadata, ticker resolution, and exchange schedules."""

    def __init__(self, repo: StateRepository) -> None:
        self.repo = repo
        self.ensure_seed_universe()

    def ensure_seed_universe(self) -> None:
        """Seed baseline S&P 500 core universe so offline tests and first run work before metadata sync."""
        conn = connect_db(self.repo.db_path, load_vec=False)
        try:
            count = conn.execute("SELECT COUNT(*) AS c FROM instruments_cache").fetchone()["c"]
            if count > 0:
                return
            now = utc_now_iso()
            rows: list[tuple[Any, ...]] = []
            for yf_sym, (company, sector) in SP500_CORE_SECTORS.items():
                t212_tkr = "FB_US_EQ" if yf_sym == "META" else f"{yf_sym.replace('-', '_')}_US_EQ"
                rows.append(
                    (
                        t212_tkr,
                        "",
                        yf_sym,
                        "",
                        company,
                        yf_sym,
                        "STOCK",
                        "USD",
                        sector,
                        0.001,
                        None,
                        None,
                        1,
                        now,
                    )
                )
            # Also seed the funds the reserve can wait in
            for t212_tkr, isin, yf_sym, name in (
                ("SXR8d_EQ", "IE00B5BMR087", "SXR8.DE", "iShares Core S&P 500 (Acc)"),
                ("DBXTd_EQ", "LU0290358497", "XEON.DE", "Xtrackers II EUR Overnight Rate Swap (Acc)"),
            ):
                rows.append(
                    (
                        t212_tkr,
                        isin,
                        yf_sym,
                        "",
                        name,
                        yf_sym.removesuffix(".DE"),
                        "ETF",
                        "EUR",
                        "Index ETF",
                        0.001,
                        None,
                        None,
                        0,
                        now,
                    )
                )
            with conn:
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO instruments_cache(
                        t212_ticker, isin, yf_symbol, sec_cik, name, short_name,
                        instrument_type, currency_code, sector, min_trade_quantity,
                        max_open_quantity, working_schedule_id, is_sp500, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )
        finally:
            conn.close()

    def needs_sync(self, ttl_hours: int = 24) -> bool:
        conn = connect_db(self.repo.db_path, load_vec=False)
        try:
            row = conn.execute(
                "SELECT MAX(updated_at) AS last_upd, COUNT(*) AS cnt FROM instruments_cache WHERE isin != ''"
            ).fetchone()
            if not row or not row["last_upd"] or int(row["cnt"]) == 0:
                return True
            last_dt = datetime.fromisoformat(row["last_upd"])
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=UTC)
            return (datetime.now(UTC) - last_dt) > timedelta(hours=ttl_hours)
        finally:
            conn.close()

    async def sync_from_broker(
        self, client: Trading212Client, ttl_hours: int = 24, force: bool = False
    ) -> int:
        """Sync instruments & exchanges from Trading 212 API if cache is older than TTL."""
        if not force and not self.needs_sync(ttl_hours=ttl_hours):
            return 0

        instruments: list[TradeableInstrument] = await client.get_instruments()
        exchanges: list[Exchange] = await client.get_exchanges()
        now = utc_now_iso()

        inst_rows: list[tuple[Any, ...]] = []
        for inst in instruments:
            yf_sym = t212_to_yfinance_symbol(inst.ticker, inst.shortName)
            core_meta = SP500_CORE_SECTORS.get(yf_sym)
            sector = core_meta[1] if core_meta else ("Index ETF" if inst.type == "ETF" else "Unknown")
            is_sp500 = 1 if core_meta else 0
            inst_rows.append(
                (
                    inst.ticker,
                    inst.isin or "",
                    yf_sym,
                    "",
                    inst.name or (core_meta[0] if core_meta else yf_sym),
                    inst.shortName or yf_sym,
                    inst.type or "STOCK",
                    inst.currencyCode or "USD",
                    sector,
                    float(inst.minTradeQuantity or 0.001),
                    inst.maxOpenQuantity,
                    inst.workingScheduleId,
                    is_sp500,
                    now,
                )
            )

        sched_rows: list[tuple[Any, ...]] = []
        for exch in exchanges:
            for ws in exch.workingSchedules:
                events = [
                    {"date": ev.date.isoformat(), "type": ev.type} for ev in ws.timeEvents
                ]
                sched_rows.append((ws.id, exch.id, exch.name, json.dumps(events), now))

        conn = connect_db(self.repo.db_path, load_vec=False)
        try:
            with conn:
                conn.executemany(
                    """
                    INSERT INTO instruments_cache(
                        t212_ticker, isin, yf_symbol, sec_cik, name, short_name,
                        instrument_type, currency_code, sector, min_trade_quantity,
                        max_open_quantity, working_schedule_id, is_sp500, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(t212_ticker) DO UPDATE SET
                        isin = excluded.isin,
                        yf_symbol = excluded.yf_symbol,
                        name = excluded.name,
                        short_name = excluded.short_name,
                        instrument_type = excluded.instrument_type,
                        currency_code = excluded.currency_code,
                        sector = CASE WHEN instruments_cache.sector != 'Unknown' THEN instruments_cache.sector ELSE excluded.sector END,
                        min_trade_quantity = excluded.min_trade_quantity,
                        max_open_quantity = excluded.max_open_quantity,
                        working_schedule_id = excluded.working_schedule_id,
                        is_sp500 = MAX(instruments_cache.is_sp500, excluded.is_sp500),
                        updated_at = excluded.updated_at
                    """,
                    inst_rows,
                )
                if sched_rows:
                    conn.executemany(
                        """
                        INSERT OR REPLACE INTO exchanges_cache(
                            schedule_id, exchange_id, exchange_name, time_events_json, updated_at
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        sched_rows,
                    )
        finally:
            conn.close()
        return len(inst_rows)

    def resolve(self, ticker_or_symbol: str) -> InstrumentInfo | None:
        """Resolve either a Trading 212 ticker (`MSFT_US_EQ`) or Yahoo symbol (`MSFT`) to InstrumentInfo."""
        q = ticker_or_symbol.strip().upper()
        q_norm = q.replace(".", "-")
        conn = connect_db(self.repo.db_path, load_vec=False)
        try:
            row = conn.execute(
                """
                SELECT * FROM instruments_cache
                WHERE UPPER(t212_ticker) = ?
                   OR (UPPER(yf_symbol) IN (?, ?) AND t212_ticker LIKE '%_US_EQ')
                   OR UPPER(yf_symbol) IN (?, ?)
                   OR UPPER(short_name) = ?
                ORDER BY CASE WHEN UPPER(t212_ticker) = ? THEN 0
                              WHEN UPPER(yf_symbol) IN (?, ?) AND t212_ticker LIKE '%_US_EQ' THEN 1
                              WHEN UPPER(yf_symbol) IN (?, ?) THEN 2
                              ELSE 3 END
                LIMIT 1
                """,
                (q, q, q_norm, q, q_norm, q, q, q, q_norm, q, q_norm),
            ).fetchone()
            if not row:
                return None
            return InstrumentInfo(
                t212_ticker=row["t212_ticker"],
                yf_symbol=row["yf_symbol"],
                isin=row["isin"],
                name=row["name"],
                instrument_type=row["instrument_type"],
                currency_code=row["currency_code"],
                sector=row["sector"],
                min_trade_quantity=float(row["min_trade_quantity"]),
                max_open_quantity=row["max_open_quantity"],
                working_schedule_id=row["working_schedule_id"],
                is_sp500=bool(row["is_sp500"]),
            )
        finally:
            conn.close()

    def search_universe(
        self, query: str = "", sector: str = "", sp500_only: bool = True, limit: int = 30
    ) -> list[InstrumentInfo]:
        conn = connect_db(self.repo.db_path, load_vec=False)
        try:
            clauses = ["1=1"]
            params: list[Any] = []
            if sp500_only:
                clauses.append("is_sp500 = 1")
            if sector:
                clauses.append("LOWER(sector) LIKE ?")
                params.append(f"%{sector.lower()}%")
            if query:
                clauses.append("(UPPER(yf_symbol) LIKE ? OR UPPER(name) LIKE ? OR UPPER(t212_ticker) LIKE ?)")
                q_pat = f"%{query.strip().upper()}%"
                params.extend([q_pat, q_pat, q_pat])
            params.append(limit)
            rows = conn.execute(
                f"SELECT * FROM instruments_cache WHERE {' AND '.join(clauses)} "
                "ORDER BY is_sp500 DESC, yf_symbol ASC LIMIT ?",
                tuple(params),
            ).fetchall()
            return [
                InstrumentInfo(
                    t212_ticker=r["t212_ticker"],
                    yf_symbol=r["yf_symbol"],
                    isin=r["isin"],
                    name=r["name"],
                    instrument_type=r["instrument_type"],
                    currency_code=r["currency_code"],
                    sector=r["sector"],
                    min_trade_quantity=float(r["min_trade_quantity"]),
                    max_open_quantity=r["max_open_quantity"],
                    working_schedule_id=r["working_schedule_id"],
                    is_sp500=bool(r["is_sp500"]),
                )
                for r in rows
            ]
        finally:
            conn.close()

    def is_regular_market_open(
        self, t212_ticker: str, at_utc: datetime | None = None
    ) -> tuple[bool, str]:
        """Determine whether the regular cash session is open for `t212_ticker` at `at_utc`."""
        now_utc = at_utc or datetime.now(UTC)
        if now_utc.tzinfo is None:
            now_utc = now_utc.replace(tzinfo=UTC)

        inst = self.resolve(t212_ticker)
        if inst and inst.working_schedule_id is not None:
            conn = connect_db(self.repo.db_path, load_vec=False)
            try:
                row = conn.execute(
                    "SELECT exchange_name, time_events_json FROM exchanges_cache WHERE schedule_id = ?",
                    (inst.working_schedule_id,),
                ).fetchone()
            finally:
                conn.close()
            if row:
                events = json.loads(row["time_events_json"] or "[]")
                parsed: list[tuple[datetime, str]] = []
                for ev in events:
                    try:
                        dt = datetime.fromisoformat(ev["date"])
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=UTC)
                        parsed.append((dt.astimezone(UTC), ev["type"]))
                    except Exception:
                        continue
                parsed.sort(key=lambda item: item[0])
                past = [item for item in parsed if item[0] <= now_utc]
                if past:
                    last_dt, last_type = past[-1]
                    is_open = last_type in {"OPEN", "BREAK_END"}
                    return (
                        is_open,
                        f"{row['exchange_name']} schedule state={last_type} since {last_dt.strftime('%Y-%m-%d %H:%M UTC')}",
                    )

        # Fallback calendar: US regular session (09:30–16:00 America/New_York) vs European session (08:00–16:30 UTC)
        if t212_ticker.endswith("_US_EQ"):
            ny_now = now_utc.astimezone(NY_TZ)
            if ny_now.weekday() >= 5:
                return False, f"US market closed (weekend in New York: {ny_now.strftime('%A %H:%M %Z')})"
            t = ny_now.time()
            if time(9, 30) <= t < time(16, 0):
                return True, f"US regular session open ({ny_now.strftime('%H:%M %Z')})"
            return False, f"Outside US regular session 09:30-16:00 ET (now {ny_now.strftime('%H:%M %Z')})"

        if now_utc.weekday() >= 5:
            return False, "European market closed (weekend)"
        if time(8, 0) <= now_utc.time() < time(16, 30):
            return True, f"European cash session open ({now_utc.strftime('%H:%M UTC')})"
        return False, f"Outside European cash session 08:00-16:30 UTC (now {now_utc.strftime('%H:%M UTC')})"
