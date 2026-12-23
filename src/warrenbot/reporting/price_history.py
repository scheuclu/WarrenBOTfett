"""One year of daily closes per company, so the website can chart each thesis."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

PriceHistory = dict[str, dict[str, list[Any]]]


def fetch_price_history(symbols: Iterable[str]) -> PriceHistory:
    """Closes as traded, not dividend-adjusted: the bot's price targets are in traded prices."""
    wanted = sorted({s for s in symbols if s})
    if not wanted:
        return {}
    frame = yf.download(wanted, period="1y", auto_adjust=False, progress=False)
    if frame is None or frame.empty:
        return {}
    closes = pd.DataFrame(frame["Close"])
    history: PriceHistory = {}
    for symbol in wanted:
        if symbol not in closes:
            continue
        series = pd.Series(closes[symbol]).dropna()
        if len(series) < 2:
            continue
        history[symbol] = {
            "dates": list(pd.DatetimeIndex(series.index).strftime("%Y-%m-%d")),
            "closes": [round(float(value), 2) for value in series],
        }
    return history


def refresh_price_history(symbols: Iterable[str], previous_export: Path) -> PriceHistory:
    """Fetch prices, keeping the last known ones for anything Yahoo does not return.

    A chart is never worth failing a run over, so every error ends up here.
    """
    wanted = {s for s in symbols if s}
    kept: PriceHistory = {}
    try:
        before = json.loads(previous_export.read_text(encoding="utf-8")).get("price_history", {})
        kept = {symbol: series for symbol, series in before.items() if symbol in wanted}
    except (OSError, ValueError, AttributeError):
        pass
    try:
        return kept | fetch_price_history(wanted)
    except Exception as exc:
        logger.warning("Price history not refreshed, keeping the previous one: %s", exc)
        return kept
