"""Technical price regimes, relative strength vs. SPY, batch quotes, and macro/sector dashboard."""

from __future__ import annotations

import math

import numpy as np
import yfinance as yf
from pydantic import BaseModel, Field

SECTOR_ETFS: dict[str, str] = {
    "XLK": "Information Technology",
    "XLF": "Financials",
    "XLV": "Health Care",
    "XLY": "Consumer Discretionary",
    "XLC": "Communication Services",
    "XLI": "Industrials",
    "XLP": "Consumer Staples",
    "XLE": "Energy",
    "XLU": "Utilities",
    "XLB": "Materials",
    "XLRE": "Real Estate",
}


class TechnicalRegime(BaseModel):
    symbol: str
    last_price: float
    return_1d_pct: float = 0.0
    return_5d_pct: float = 0.0
    return_1m_pct: float = 0.0
    return_3m_pct: float = 0.0
    return_1y_pct: float | None = None
    rel_strength_1m_vs_spy_pct: float | None = None
    rel_strength_3m_vs_spy_pct: float | None = None
    sma_50: float | None = None
    sma_200: float | None = None
    pct_vs_sma_50: float | None = None
    pct_vs_sma_200: float | None = None
    rsi_14: float | None = None
    annualized_volatility_pct: float | None = None
    drawdown_from_52w_high_pct: float = 0.0
    trend_regime: str = "NEUTRAL"


class SectorMomentumItem(BaseModel):
    etf: str
    sector: str
    return_1m_pct: float
    return_3m_pct: float


class MacroRegimeSnapshot(BaseModel):
    vix_level: float | None = None
    us_10y_yield_pct: float | None = None
    us_3m_yield_pct: float | None = None
    yield_curve_10y_minus_3m_bps: float | None = None
    eur_usd: float | None = None
    spy_last_price: float | None = None
    spy_pct_vs_sma_200: float | None = None
    market_regime_label: str = "UNKNOWN"
    sector_rankings: list[SectorMomentumItem] = Field(default_factory=list)


def _compute_rsi(closes: np.ndarray, period: int = 14) -> float | None:
    if len(closes) < period + 2:
        return None
    deltas = np.diff(closes[-(period * 3) :])
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = float(np.mean(gains[-period:]))
    avg_loss = float(np.mean(losses[-period:]))
    if avg_loss <= 1e-12:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def _pct_ret(closes: np.ndarray, lookback: int) -> float | None:
    if len(closes) <= lookback or closes[-1 - lookback] <= 0:
        return None
    return round(float((closes[-1] / closes[-1 - lookback] - 1.0) * 100.0), 2)


def fetch_technical_regime(symbol: str) -> TechnicalRegime:
    clean_sym = symbol.strip().upper().replace("_US_EQ", "").replace("_", "-")
    hist = yf.Ticker(clean_sym).history(period="1y", auto_adjust=True)
    if hist is None or hist.empty or "Close" not in hist:
        raise ValueError(f"No OHLCV history available for {clean_sym}")

    closes = hist["Close"].dropna().to_numpy(dtype=np.float64)
    last_px = float(closes[-1])

    sma_50 = float(np.mean(closes[-50:])) if len(closes) >= 50 else None
    sma_200 = float(np.mean(closes[-200:])) if len(closes) >= 200 else None
    pct_50 = round((last_px / sma_50 - 1.0) * 100.0, 2) if sma_50 else None
    pct_200 = round((last_px / sma_200 - 1.0) * 100.0, 2) if sma_200 else None

    rets = np.diff(closes[-65:]) / np.maximum(closes[-65:-1], 1e-9) if len(closes) >= 25 else None
    ann_vol = (
        round(float(np.std(rets, ddof=1) * math.sqrt(252.0) * 100.0), 2)
        if rets is not None and len(rets) > 5
        else None
    )
    high_52w = float(np.max(closes))
    dd_52w = round((last_px / max(high_52w, 1e-9) - 1.0) * 100.0, 2)

    ret_1m = _pct_ret(closes, 21) or 0.0
    ret_3m = _pct_ret(closes, 63) or 0.0

    rel_1m: float | None = None
    rel_3m: float | None = None
    try:
        spy_hist = yf.Ticker("SPY").history(period="6mo", auto_adjust=True)
        if spy_hist is not None and not spy_hist.empty:
            spy_c = spy_hist["Close"].dropna().to_numpy(dtype=np.float64)
            spy_1m = _pct_ret(spy_c, 21)
            spy_3m = _pct_ret(spy_c, 63)
            if spy_1m is not None:
                rel_1m = round(ret_1m - spy_1m, 2)
            if spy_3m is not None:
                rel_3m = round(ret_3m - spy_3m, 2)
    except Exception:
        pass

    regime = "NEUTRAL"
    if sma_50 and sma_200:
        if last_px > sma_50 > sma_200:
            regime = "UPTREND"
        elif last_px < sma_50 < sma_200:
            regime = "DOWNTREND"
        elif last_px < sma_50 and last_px > sma_200:
            regime = "PULLBACK_IN_UPTREND"

    return TechnicalRegime(
        symbol=clean_sym,
        last_price=round(last_px, 4),
        return_1d_pct=_pct_ret(closes, 1) or 0.0,
        return_5d_pct=_pct_ret(closes, 5) or 0.0,
        return_1m_pct=ret_1m,
        return_3m_pct=ret_3m,
        return_1y_pct=_pct_ret(closes, min(len(closes) - 1, 250)) if len(closes) >= 200 else None,
        rel_strength_1m_vs_spy_pct=rel_1m,
        rel_strength_3m_vs_spy_pct=rel_3m,
        sma_50=round(sma_50, 2) if sma_50 else None,
        sma_200=round(sma_200, 2) if sma_200 else None,
        pct_vs_sma_50=pct_50,
        pct_vs_sma_200=pct_200,
        rsi_14=_compute_rsi(closes, 14),
        annualized_volatility_pct=ann_vol,
        drawdown_from_52w_high_pct=dd_52w,
        trend_regime=regime,
    )


def fetch_macro_and_sector_snapshot() -> MacroRegimeSnapshot:
    """Fetch VIX, Treasury curve, EUR/USD, SPY trend, and 11 GICS sector momentum rankings."""

    def _last(sym: str) -> float | None:
        try:
            h = yf.Ticker(sym).history(period="5d", auto_adjust=True)
            if h is not None and not h.empty:
                return round(float(h["Close"].dropna().iloc[-1]), 4)
        except Exception:
            return None
        return None

    vix = _last("^VIX")
    y10 = _last("^TNX")
    y3m = _last("^IRX")
    eur_usd = _last("EURUSD=X")
    curve_bps = round((y10 - y3m) * 100.0, 1) if (y10 is not None and y3m is not None) else None

    spy_px: float | None = None
    spy_vs_200: float | None = None
    try:
        spy_h = yf.Ticker("SPY").history(period="1y", auto_adjust=True)
        if spy_h is not None and not spy_h.empty:
            sc = spy_h["Close"].dropna().to_numpy(dtype=np.float64)
            spy_px = round(float(sc[-1]), 2)
            if len(sc) >= 200:
                sma200 = float(np.mean(sc[-200:]))
                spy_vs_200 = round((spy_px / sma200 - 1.0) * 100.0, 2)
    except Exception:
        pass

    sectors: list[SectorMomentumItem] = []
    for etf, name in SECTOR_ETFS.items():
        try:
            sh = yf.Ticker(etf).history(period="4mo", auto_adjust=True)
            if sh is not None and not sh.empty:
                c = sh["Close"].dropna().to_numpy(dtype=np.float64)
                r1 = _pct_ret(c, 21) or 0.0
                r3 = _pct_ret(c, 63) or 0.0
                sectors.append(
                    SectorMomentumItem(etf=etf, sector=name, return_1m_pct=r1, return_3m_pct=r3)
                )
        except Exception:
            continue
    sectors.sort(key=lambda s: s.return_1m_pct, reverse=True)

    regime_label = "RISK_ON"
    if vix is not None and vix >= 28.0:
        regime_label = "HIGH_VOLATILITY_STRESS"
    elif spy_vs_200 is not None and spy_vs_200 < 0:
        regime_label = "BEAR_BELOW_200DMA"
    elif vix is not None and vix >= 20.0:
        regime_label = "CAUTIOUS_ELEVATED_VOL"

    return MacroRegimeSnapshot(
        vix_level=vix,
        us_10y_yield_pct=y10,
        us_3m_yield_pct=y3m,
        yield_curve_10y_minus_3m_bps=curve_bps,
        eur_usd=eur_usd,
        spy_last_price=spy_px,
        spy_pct_vs_sma_200=spy_vs_200,
        market_regime_label=regime_label,
        sector_rankings=sectors,
    )


def batch_latest_quotes(symbols: list[str]) -> dict[str, dict[str, float]]:
    """Fetch latest price and intraday % change for a batch of Yahoo symbols (0 LLM tokens)."""
    out: dict[str, dict[str, float]] = {}
    unique = sorted({s.strip().upper() for s in symbols if s.strip()})
    for sym in unique:
        try:
            h = yf.Ticker(sym).history(period="5d", auto_adjust=True)
            if h is not None and not h.empty and "Close" in h:
                closes = h["Close"].dropna().to_numpy(dtype=np.float64)
                if len(closes) >= 1:
                    last = float(closes[-1])
                    prev = float(closes[-2]) if len(closes) >= 2 else last
                    pct = ((last / prev) - 1.0) * 100.0 if prev > 0 else 0.0
                    out[sym] = {"price": round(last, 4), "intraday_pct_change": round(pct, 3)}
        except Exception:
            continue
    return out
