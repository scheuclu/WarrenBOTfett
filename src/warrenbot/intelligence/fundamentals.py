"""SEC EDGAR XBRL financial statements + yfinance valuation & earnings consensus."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx
import yfinance as yf
from pydantic import BaseModel, Field


class AnnualFinancialPoint(BaseModel):
    fiscal_year: int
    revenue_usd: float | None = None
    operating_income_usd: float | None = None
    net_income_usd: float | None = None
    free_cash_flow_usd: float | None = None


class CompanyFundamentals(BaseModel):
    symbol: str
    company_name: str = ""
    sector: str = ""
    industry: str = ""
    currency: str = "USD"
    current_price: float | None = None
    market_cap_usd: float | None = None
    trailing_pe: float | None = None
    forward_pe: float | None = None
    peg_ratio: float | None = None
    price_to_book: float | None = None
    ev_to_ebitda: float | None = None
    fcf_yield_pct: float | None = None
    operating_margin_pct: float | None = None
    profit_margin_pct: float | None = None
    return_on_equity_pct: float | None = None
    revenue_growth_yoy_pct: float | None = None
    earnings_growth_yoy_pct: float | None = None
    dividend_yield_pct: float | None = None
    total_cash_usd: float | None = None
    total_debt_usd: float | None = None
    analyst_target_mean: float | None = None
    analyst_recommendation: str = ""
    next_earnings_date: str | None = None
    sec_annual_history: list[AnnualFinancialPoint] = Field(default_factory=list)


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _resolve_sec_cik(symbol: str, cache_dir: Path, user_agent: str) -> str | None:
    """Resolve US ticker symbol to 10-digit SEC CIK using cached company_tickers.json."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    tickers_file = cache_dir / "sec_company_tickers.json"
    need_download = (
        not tickers_file.exists()
        or (time.time() - tickers_file.stat().st_mtime) > 7 * 86400
    )
    if need_download:
        try:
            resp = httpx.get(
                "https://www.sec.gov/files/company_tickers.json",
                headers={"User-Agent": user_agent, "Accept": "application/json"},
                timeout=12.0,
            )
            if resp.status_code == 200:
                tickers_file.write_text(resp.text, encoding="utf-8")
        except Exception:
            pass

    if not tickers_file.exists():
        return None

    try:
        data = json.loads(tickers_file.read_text(encoding="utf-8"))
        target = symbol.upper().replace(".", "-")
        for entry in data.values():
            if str(entry.get("ticker", "")).upper() == target:
                return f"{int(entry['cik_str']):010d}"
    except Exception:
        return None
    return None


def _extract_annual_gaap_series(
    us_gaap: dict[str, Any], tag_candidates: list[str]
) -> dict[int, float]:
    """Extract 10-K annual USD values keyed by fiscal year from SEC XBRL companyfacts."""
    by_fy: dict[int, float] = {}
    for tag in tag_candidates:
        concept = us_gaap.get(tag)
        if not concept:
            continue
        units = (concept.get("units") or {}).get("USD") or []
        for pt in units:
            if pt.get("form") != "10-K":
                continue
            frame = str(pt.get("frame") or "")
            # Prefer full-year frames (`CY2024`, `CY2025`) or 10-K FY entries without quarterly suffix
            if frame and ("Q" in frame):
                continue
            fy = pt.get("fy")
            val = _safe_float(pt.get("val"))
            if isinstance(fy, int) and val is not None and fy >= 2021:
                by_fy[fy] = val
        if len(by_fy) >= 2:
            break
    return by_fy


def _fetch_sec_annual_history(
    symbol: str, cache_dir: Path, user_agent: str
) -> list[AnnualFinancialPoint]:
    cik = _resolve_sec_cik(symbol, cache_dir=cache_dir, user_agent=user_agent)
    if not cik:
        return []
    facts_cache = cache_dir / f"sec_facts_{cik}.json"
    if not facts_cache.exists() or (time.time() - facts_cache.stat().st_mtime) > 24 * 3600:
        try:
            resp = httpx.get(
                f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
                headers={"User-Agent": user_agent, "Accept": "application/json"},
                timeout=15.0,
            )
            if resp.status_code == 200:
                facts_cache.write_text(resp.text, encoding="utf-8")
        except Exception:
            pass

    if not facts_cache.exists():
        return []

    try:
        payload = json.loads(facts_cache.read_text(encoding="utf-8"))
        us_gaap = ((payload.get("facts") or {}).get("us-gaap")) or {}
        rev = _extract_annual_gaap_series(
            us_gaap,
            [
                "Revenues",
                "RevenueFromContractWithCustomerExcludingAssessedTax",
                "SalesRevenueNet",
            ],
        )
        op_inc = _extract_annual_gaap_series(us_gaap, ["OperatingIncomeLoss"])
        net_inc = _extract_annual_gaap_series(us_gaap, ["NetIncomeLoss"])
        ocf = _extract_annual_gaap_series(
            us_gaap, ["NetCashProvidedByUsedInOperatingActivities"]
        )
        capex = _extract_annual_gaap_series(
            us_gaap,
            [
                "PaymentsToAcquirePropertyPlantAndEquipment",
                "PaymentsToAcquireProductiveAssets",
            ],
        )

        years = sorted(set(rev) | set(op_inc) | set(net_inc) | set(ocf))[-4:]
        out: list[AnnualFinancialPoint] = []
        for yr in years:
            fcf_val: float | None = None
            if yr in ocf:
                fcf_val = ocf[yr] - abs(capex.get(yr, 0.0))
            out.append(
                AnnualFinancialPoint(
                    fiscal_year=yr,
                    revenue_usd=rev.get(yr),
                    operating_income_usd=op_inc.get(yr),
                    net_income_usd=net_inc.get(yr),
                    free_cash_flow_usd=fcf_val,
                )
            )
        return out
    except Exception:
        return []


def fetch_company_fundamentals(
    symbol: str,
    cache_dir: Path,
    sec_user_agent: str = "WarrenBOTfett/2.0 (research@warrenbotfett.local)",
) -> CompanyFundamentals:
    """Gather valuation multiples, margins, consensus targets, earnings date, and SEC 10-K history."""
    clean_sym = symbol.strip().upper().replace("_US_EQ", "").replace("_", "-")
    info: dict[str, Any] = {}
    next_earnings: str | None = None
    is_etf = False
    try:
        tkr = yf.Ticker(clean_sym)
        info = tkr.info or {}
        is_etf = str(info.get("quoteType") or "").upper() == "ETF"
        if not is_etf:
            cal = tkr.calendar
            if isinstance(cal, dict) and cal.get("Earnings Date"):
                dates = cal["Earnings Date"]
                first_dt = dates[0] if isinstance(dates, list) and dates else dates
                next_earnings = str(first_dt)[:10]
    except Exception:
        info = {}

    mkt_cap = _safe_float(info.get("marketCap"))
    fcf = _safe_float(info.get("freeCashflow"))
    fcf_yield = (fcf / mkt_cap * 100.0) if (fcf is not None and mkt_cap and mkt_cap > 0) else None

    def _pct(key: str) -> float | None:
        v = _safe_float(info.get(key))
        return round(v * 100.0, 2) if v is not None else None

    sec_hist = (
        []
        if is_etf
        else _fetch_sec_annual_history(clean_sym, cache_dir=cache_dir, user_agent=sec_user_agent)
    )

    return CompanyFundamentals(
        symbol=clean_sym,
        company_name=str(info.get("longName") or info.get("shortName") or clean_sym),
        sector=str(info.get("sector") or ""),
        industry=str(info.get("industry") or ""),
        currency=str(info.get("currency") or "USD"),
        current_price=_safe_float(
            info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")
        ),
        market_cap_usd=mkt_cap,
        trailing_pe=_safe_float(info.get("trailingPE")),
        forward_pe=_safe_float(info.get("forwardPE")),
        peg_ratio=_safe_float(info.get("trailingPegRatio") or info.get("pegRatio")),
        price_to_book=_safe_float(info.get("priceToBook")),
        ev_to_ebitda=_safe_float(info.get("enterpriseToEbitda")),
        fcf_yield_pct=round(fcf_yield, 2) if fcf_yield is not None else None,
        operating_margin_pct=_pct("operatingMargins"),
        profit_margin_pct=_pct("profitMargins"),
        return_on_equity_pct=_pct("returnOnEquity"),
        revenue_growth_yoy_pct=_pct("revenueGrowth"),
        earnings_growth_yoy_pct=_pct("earningsGrowth"),
        dividend_yield_pct=_pct("dividendYield"),
        total_cash_usd=_safe_float(info.get("totalCash")),
        total_debt_usd=_safe_float(info.get("totalDebt")),
        analyst_target_mean=_safe_float(info.get("targetMeanPrice")),
        analyst_recommendation=str(info.get("recommendationKey") or ""),
        next_earnings_date=next_earnings,
        sec_annual_history=sec_hist,
    )
