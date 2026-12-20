"""Typed Pydantic v2 models for Trading 212 Public API v0."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AccountInfo(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int | None = None
    currencyCode: str = "EUR"


class AccountCash(BaseModel):
    model_config = ConfigDict(extra="ignore")

    free: float = 0.0
    blocked: float = 0.0
    invested: float = 0.0
    pieCash: float = 0.0
    ppl: float = 0.0
    result: float = 0.0
    total: float = 0.0


class Position(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ticker: str
    quantity: float = 0.0
    averagePrice: float = 0.0
    currentPrice: float = 0.0
    ppl: float = 0.0
    fxPpl: float | None = None
    initialFillDate: datetime | None = None
    frontend: str | None = None
    maxBuy: float | None = None
    maxSell: float | None = None
    pieQuantity: float | None = None


TimeValidityLiteral = Literal["DAY", "GOOD_TILL_CANCEL"]
OrderTypeLiteral = Literal["MARKET", "LIMIT", "STOP", "STOP_LIMIT"]


class Order(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int | None = None
    ticker: str
    type: str = "MARKET"
    strategy: str | None = "QUANTITY"
    status: str = "NEW"
    quantity: float | None = None
    filledQuantity: float | None = None
    value: float | None = None
    filledValue: float | None = None
    limitPrice: float | None = None
    stopPrice: float | None = None
    creationTime: datetime | None = None


class TradeableInstrument(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ticker: str
    type: str = "STOCK"
    workingScheduleId: int | None = None
    isin: str = ""
    currencyCode: str = "USD"
    name: str = ""
    shortName: str = ""
    minTradeQuantity: float = 0.001
    maxOpenQuantity: float | None = None
    addedOn: datetime | None = None


class TimeEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    date: datetime
    type: str


class WorkingSchedule(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    timeEvents: list[TimeEvent] = Field(default_factory=list)


class Exchange(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    name: str
    workingSchedules: list[WorkingSchedule] = Field(default_factory=list)


class HistoryTransactionItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    reference: str
    type: str
    amount: float
    dateTime: datetime


class HistoryDividendItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    reference: str
    ticker: str
    amount: float
    amountInEuro: float | None = None
    grossAmountPerShare: float | None = None
    quantity: float | None = None
    paidOn: datetime
    type: str | None = None


class HistoricalOrder(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int | None = None
    ticker: str | None = None
    type: str | None = None
    status: str | None = None
    orderedQuantity: float | None = None
    filledQuantity: float | None = None
    fillPrice: float | None = None
    fillCost: float | None = None
    filledValue: float | None = None
    dateCreated: datetime | None = None
    dateExecuted: datetime | None = None


class UnifiedAccountSnapshot(BaseModel):
    """Normalized account + portfolio state in account base currency."""

    account_id: int | None = None
    currency: str = "EUR"
    free_cash: float = 0.0
    blocked_cash: float = 0.0
    pie_cash: float = 0.0
    invested_cost: float = 0.0
    unrealized_pnl: float = 0.0
    realized_result: float = 0.0
    positions_market_value: float = 0.0
    total_equity: float = 0.0
    positions: list[Position] = Field(default_factory=list)
    open_orders: list[Order] = Field(default_factory=list)
