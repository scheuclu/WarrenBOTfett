"""Async Trading 212 Public API v0 client with HTTP Basic Auth and per-route rate limiting."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx

from warrenbot.broker.models import (
    AccountCash,
    AccountInfo,
    Exchange,
    HistoricalOrder,
    HistoryDividendItem,
    HistoryTransactionItem,
    Order,
    Position,
    TimeValidityLiteral,
    TradeableInstrument,
    UnifiedAccountSnapshot,
)
from warrenbot.config import AppConfig


class Trading212APIError(RuntimeError):
    """Structured exception for Trading 212 HTTP or validation failures."""

    def __init__(self, status_code: int, message: str, body: str = "") -> None:
        super().__init__(f"Trading212 HTTP {status_code}: {message} {body}".strip())
        self.status_code = status_code
        self.body = body

    @property
    def reason(self) -> str:
        """What Trading 212 says went wrong, such as "Insufficient funds"."""
        try:
            return str(json.loads(self.body)["detail"])
        except (ValueError, KeyError, TypeError):
            return f"HTTP {self.status_code}"


# Minimum spacing (seconds) derived from Trading 212's v0 OpenAPI 429 specifications
ENDPOINT_MIN_INTERVALS: dict[str, float] = {
    "/equity/metadata/instruments": 50.5,
    "/equity/metadata/exchanges": 30.5,
    "/equity/account/info": 30.5,
    "/equity/account/summary": 5.2,
    "/equity/account/cash": 2.1,
    "/equity/portfolio": 5.2,
    "/equity/orders": 5.2,
    "/equity/orders/market": 1.1,
    "/equity/orders/limit": 2.1,
    "/equity/orders/stop": 2.1,
    "/equity/orders/stop_limit": 2.1,
    "/equity/history/orders": 10.2,
    "/history/dividends": 10.2,
    "/history/transactions": 10.2,
}


class EndpointRateLimiter:
    """Async per-bucket rate limiter preventing HTTP 429 bursts on Trading 212."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self._locks: dict[str, asyncio.Lock] = {}
        self._next_allowed: dict[str, float] = {}

    def _bucket_for(self, path: str) -> tuple[str, float]:
        if path in ENDPOINT_MIN_INTERVALS:
            return path, ENDPOINT_MIN_INTERVALS[path]
        if path.startswith("/equity/orders/"):
            return "/equity/orders/{id}", 1.1
        if path.startswith("/equity/portfolio/"):
            return "/equity/portfolio/{ticker}", 1.1
        return "default", 1.0

    async def acquire(self, path: str) -> None:
        if not self.enabled:
            return
        bucket, interval = self._bucket_for(path)
        lock = self._locks.setdefault(bucket, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            allowed_at = self._next_allowed.get(bucket, 0.0)
            if allowed_at > now:
                await asyncio.sleep(allowed_at - now)
            self._next_allowed[bucket] = time.monotonic() + interval

    def update_from_headers(self, path: str, headers: httpx.Headers) -> None:
        if not self.enabled:
            return
        remaining = headers.get("x-ratelimit-remaining")
        reset_ts = headers.get("x-ratelimit-reset")
        if remaining == "0" and reset_ts:
            try:
                wait_sec = max(0.5, float(reset_ts) - time.time() + 0.25)
                bucket, _ = self._bucket_for(path)
                self._next_allowed[bucket] = max(
                    self._next_allowed.get(bucket, 0.0),
                    time.monotonic() + min(wait_sec, 65.0),
                )
            except ValueError:
                pass


class Trading212Client:
    """Async client for Trading 212 Invest / Demo Equity API v0."""

    def __init__(
        self,
        config: AppConfig,
        *,
        http_client: httpx.AsyncClient | None = None,
        enable_pacing: bool = True,
    ) -> None:
        self.config = config
        self.base_url = config.broker.base_url.rstrip("/")
        self._external_client = http_client is not None
        self._client = http_client
        self._limiter = EndpointRateLimiter(enabled=enable_pacing)

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            headers = {
                "Authorization": self.config.secrets.trading212_auth_header(),
                "Accept": "application/json",
                "User-Agent": "WarrenBOTfett/2.0",
            }
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers=headers,
                timeout=self.config.broker.request_timeout_sec,
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._external_client:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> Trading212Client:
        self._get_client()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        max_retries: int = 3,
    ) -> Any:
        client = self._get_client()
        norm_path = path if path.startswith("/") else f"/{path}"
        if norm_path.startswith("/api/v0"):
            norm_path = norm_path[len("/api/v0") :]

        backoff = 2.0
        for attempt in range(max_retries + 1):
            await self._limiter.acquire(norm_path)
            resp = await client.request(method, norm_path, params=params, json=json_body)
            self._limiter.update_from_headers(norm_path, resp.headers)

            if resp.status_code == 429 and attempt < max_retries:
                reset_hdr = resp.headers.get("x-ratelimit-reset")
                wait = backoff
                if reset_hdr:
                    try:
                        wait = max(1.0, min(60.0, float(reset_hdr) - time.time() + 0.5))
                    except ValueError:
                        wait = backoff
                await asyncio.sleep(wait)
                backoff *= 2.0
                continue

            if resp.status_code in {500, 502, 503, 504} and attempt < max_retries and method == "GET":
                await asyncio.sleep(backoff)
                backoff *= 2.0
                continue

            if resp.status_code >= 400:
                raise Trading212APIError(resp.status_code, resp.reason_phrase, resp.text[:500])

            if not resp.content:
                return None
            return resp.json()

        raise Trading212APIError(429, "Rate limit retries exhausted", norm_path)

    # --- Account & Portfolio ---

    async def get_account_cash(self) -> AccountCash:
        data = await self._request("GET", "/equity/account/cash")
        return AccountCash.model_validate(data)

    async def get_account_info(self) -> AccountInfo:
        data = await self._request("GET", "/equity/account/info")
        return AccountInfo.model_validate(data)

    async def get_positions(self) -> list[Position]:
        data = await self._request("GET", "/equity/portfolio")
        return [Position.model_validate(item) for item in (data or [])]

    async def get_position(self, t212_ticker: str) -> Position:
        data = await self._request("GET", f"/equity/portfolio/{t212_ticker}")
        return Position.model_validate(data)

    async def get_open_orders(self) -> list[Order]:
        data = await self._request("GET", "/equity/orders")
        return [Order.model_validate(item) for item in (data or [])]

    async def get_unified_snapshot(
        self, cached_account_ccy: str | None = None
    ) -> UnifiedAccountSnapshot:
        """Fetch account cash, positions, and pending orders into a normalized snapshot.

        Tries `/equity/account/summary` first (single request returning currency + cash + investments),
        falling back cleanly to `/equity/account/cash` (+ `/equity/account/info` if currency unknown).
        """
        account_id: int | None = None
        currency = cached_account_ccy or self.config.broker.account_currency
        free_cash = 0.0
        blocked_cash = 0.0
        pie_cash = 0.0
        invested_cost = 0.0
        unrealized_pnl = 0.0
        realized_result = 0.0
        total_equity = 0.0
        positions_mv = 0.0

        summary_ok = False
        try:
            summary = await self._request("GET", "/equity/account/summary", max_retries=1)
            if isinstance(summary, dict) and ("totalValue" in summary or "cash" in summary):
                account_id = summary.get("id")
                currency = summary.get("currency") or currency
                cash_obj = summary.get("cash") or {}
                inv_obj = summary.get("investments") or {}
                free_cash = float(cash_obj.get("availableToTrade", cash_obj.get("free", 0.0)) or 0.0)
                blocked_cash = float(cash_obj.get("reservedForOrders", cash_obj.get("blocked", 0.0)) or 0.0)
                pie_cash = float(cash_obj.get("inPies", 0.0) or 0.0)
                invested_cost = float(inv_obj.get("totalCost", 0.0) or 0.0)
                positions_mv = float(inv_obj.get("currentValue", 0.0) or 0.0)
                unrealized_pnl = float(
                    inv_obj.get("unrealizedProfitLoss", positions_mv - invested_cost) or 0.0
                )
                realized_result = float(inv_obj.get("realizedProfitLoss", 0.0) or 0.0)
                total_equity = float(
                    summary.get("totalValue", free_cash + blocked_cash + pie_cash + positions_mv)
                    or 0.0
                )
                summary_ok = True
        except Trading212APIError as exc:
            if exc.status_code not in {404, 400, 403}:
                raise

        if not summary_ok:
            cash = await self.get_account_cash()
            if not cached_account_ccy:
                try:
                    info = await self.get_account_info()
                    account_id = info.id
                    currency = info.currencyCode or currency
                except Trading212APIError:
                    pass
            free_cash = float(cash.free or 0.0)
            blocked_cash = float(cash.blocked or 0.0)
            pie_cash = float(cash.pieCash or 0.0)
            invested_cost = float(cash.invested or 0.0)
            unrealized_pnl = float(cash.ppl or 0.0)
            realized_result = float(cash.result or 0.0)
            positions_mv = max(0.0, invested_cost + unrealized_pnl)
            total_equity = float(
                cash.total
                if cash.total is not None
                else (free_cash + blocked_cash + pie_cash + positions_mv)
            )

        positions = await self.get_positions()
        open_orders = await self.get_open_orders()

        return UnifiedAccountSnapshot(
            account_id=account_id,
            currency=currency,
            free_cash=round(free_cash, 4),
            blocked_cash=round(blocked_cash, 4),
            pie_cash=round(pie_cash, 4),
            invested_cost=round(invested_cost, 4),
            unrealized_pnl=round(unrealized_pnl, 4),
            realized_result=round(realized_result, 4),
            positions_market_value=round(positions_mv, 4),
            total_equity=round(total_equity, 4),
            positions=positions,
            open_orders=open_orders,
        )

    # --- Order Placement & Cancellation ---

    @staticmethod
    def _signed_quantity(side: str, abs_quantity: float) -> float:
        qty = abs(float(abs_quantity))
        if qty <= 0:
            raise ValueError(f"Order quantity must be positive before signing; got {abs_quantity}")
        if side.upper() == "SELL":
            return -qty
        if side.upper() == "BUY":
            return qty
        raise ValueError(f"Invalid order side: {side}")

    async def place_market_order(
        self,
        t212_ticker: str,
        *,
        side: str,
        quantity: float,
        extended_hours: bool | None = None,
    ) -> Order:
        signed_qty = self._signed_quantity(side, quantity)
        payload: dict[str, Any] = {
            "ticker": t212_ticker,
            "quantity": signed_qty,
        }
        ext = self.config.broker.allow_extended_hours if extended_hours is None else extended_hours
        if ext:
            payload["extendedHours"] = True
        data = await self._request("POST", "/equity/orders/market", json_body=payload)
        return Order.model_validate(data)

    async def place_limit_order(
        self,
        t212_ticker: str,
        *,
        side: str,
        quantity: float,
        limit_price: float,
        time_validity: TimeValidityLiteral = "DAY",
    ) -> Order:
        signed_qty = self._signed_quantity(side, quantity)
        payload = {
            "ticker": t212_ticker,
            "quantity": signed_qty,
            "limitPrice": round(float(limit_price), 2),
            "timeValidity": time_validity,
        }
        data = await self._request("POST", "/equity/orders/limit", json_body=payload)
        return Order.model_validate(data)

    async def place_stop_order(
        self,
        t212_ticker: str,
        *,
        side: str,
        quantity: float,
        stop_price: float,
        time_validity: TimeValidityLiteral = "DAY",
    ) -> Order:
        signed_qty = self._signed_quantity(side, quantity)
        payload = {
            "ticker": t212_ticker,
            "quantity": signed_qty,
            "stopPrice": round(float(stop_price), 2),
            "timeValidity": time_validity,
        }
        data = await self._request("POST", "/equity/orders/stop", json_body=payload)
        return Order.model_validate(data)

    async def cancel_order(self, order_id: int) -> bool:
        await self._request("DELETE", f"/equity/orders/{order_id}")
        return True

    async def get_order(self, order_id: int) -> Order:
        data = await self._request("GET", f"/equity/orders/{order_id}")
        return Order.model_validate(data)

    # --- Metadata & Cursor-Paginated History ---

    async def get_instruments(self) -> list[TradeableInstrument]:
        data = await self._request("GET", "/equity/metadata/instruments")
        return [TradeableInstrument.model_validate(item) for item in (data or [])]

    async def get_exchanges(self) -> list[Exchange]:
        data = await self._request("GET", "/equity/metadata/exchanges")
        return [Exchange.model_validate(item) for item in (data or [])]

    async def _paginate(self, initial_path: str, limit: int = 50, max_pages: int = 3) -> list[dict]:
        items: list[dict] = []
        next_path: str | None = f"{initial_path}?limit={limit}"
        pages = 0
        while next_path and pages < max_pages:
            data = await self._request("GET", next_path)
            if not isinstance(data, dict):
                break
            batch = data.get("items") or []
            items.extend(batch)
            next_path = data.get("nextPagePath")
            pages += 1
        return items

    async def get_transactions(
        self, limit: int = 50, max_pages: int = 3
    ) -> list[HistoryTransactionItem]:
        raw = await self._paginate("/history/transactions", limit=limit, max_pages=max_pages)
        return [HistoryTransactionItem.model_validate(r) for r in raw]

    async def get_dividends(
        self, limit: int = 50, max_pages: int = 3
    ) -> list[HistoryDividendItem]:
        raw = await self._paginate("/history/dividends", limit=limit, max_pages=max_pages)
        return [HistoryDividendItem.model_validate(r) for r in raw]

    async def get_historical_orders(
        self, limit: int = 50, max_pages: int = 2
    ) -> list[HistoricalOrder]:
        raw = await self._paginate("/equity/history/orders", limit=limit, max_pages=max_pages)
        return [HistoricalOrder.model_validate(r) for r in raw]
