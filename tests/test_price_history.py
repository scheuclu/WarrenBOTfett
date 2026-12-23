from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from warrenbot.reporting import price_history


def _closes(**columns: list[float | None]) -> pd.DataFrame:
    index = pd.to_datetime(["2026-12-18", "2026-12-21", "2026-12-22"])
    return pd.concat({"Close": pd.DataFrame(columns, index=index, dtype=float)}, axis=1)


def test_closes_are_rounded_and_days_without_a_price_are_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frame = _closes(MSFT=[450.123, 458.76001, None], DEAD=[None, None, None])
    monkeypatch.setattr(price_history.yf, "download", lambda *a, **k: frame)
    assert price_history.fetch_price_history(["MSFT", "DEAD", "MSFT"]) == {
        "MSFT": {"dates": ["2026-12-18", "2026-12-21"], "closes": [450.12, 458.76]}
    }


def test_an_outage_keeps_the_last_known_prices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    known = {"dates": ["2026-12-18", "2026-12-21"], "closes": [1.0, 2.0]}
    export = tmp_path / "dashboard.json"
    export.write_text(json.dumps({"price_history": {"MSFT": known, "GONE": known}}))

    def offline(*args: object, **kwargs: object) -> None:
        raise ConnectionError("offline")

    monkeypatch.setattr(price_history.yf, "download", offline)
    assert price_history.refresh_price_history(["MSFT", "NEW"], export) == {"MSFT": known}
    assert price_history.refresh_price_history(["MSFT"], tmp_path / "missing.json") == {}


def test_nothing_to_chart_means_no_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(price_history.yf, "download", lambda *a, **k: pytest.fail("called"))
    assert price_history.fetch_price_history([]) == {}
