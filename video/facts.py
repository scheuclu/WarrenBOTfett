"""Everything an episode may say, taken from the bot's own exported data.

A script never contains a number. It contains a token such as {me_total}, and this module
decides what that token shows and how it is spoken. A direction is part of the token
("up 1%"), so a script cannot call a loss a gain.
"""

import re
from dataclasses import dataclass
from datetime import date as Date
from datetime import timedelta
from typing import Any

FUND = "FUND"  # what a script calls the S&P 500 fund
CASH_FUND = "CASHFUND"  # and the fund where money waits for a company
FUNDS = {FUND: "an S&P 500 fund", CASH_FUND: "a fund that behaves like cash"}
ONES = list[str]("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
ORDINALS = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}


@dataclass(frozen=True)
class Token:
    show: str
    say: str
    about: str


def spell(n: float) -> str:
    """156 is "one hundred fifty-six", 1.6 is "one point six"."""
    whole, _, part = f"{n:.10g}".partition(".")
    if part:
        return f"{spell(int(whole))} point {' '.join(ONES[int(d)] for d in part)}"
    n = int(n)
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    size, name = next((s, w) for s, w in ((10**6, "million"), (1000, "thousand"), (100, "hundred")) if n >= s)
    return f"{spell(n // size)} {name}" + (f" {spell(n % size)}" if n % size else "")


def ordinal(n: int) -> tuple[str, str]:
    head, dash, last = spell(n).rpartition("-")
    last = ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    ending = "th" if 10 < n % 100 < 14 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{ending}", head + dash + last


def percent(v: float, about: str) -> Token:
    r = round(abs(v), 1)
    return Token(f"{r:g}%", f"{spell(r)} percent", about)


def moved(v: float, about: str) -> Token:
    size = percent(v, about)
    if size.show == "0%":
        return Token("flat", "flat", about)
    way = "up" if v > 0 else "down"
    return Token(f"{way} {size.show}", f"{way} {size.say}", about)


def euros(v: float, about: str) -> Token:
    """Three figures are enough for a listener: 1,049.92 is 1,050."""
    r = int(float(f"{abs(v):.3g}"))
    return Token(f"€{r:,}", f"{spell(r)} euros", about)


def dollars(v: float, about: str) -> Token:
    """Always in full: "four sixty-four a share" was heard as $4.64."""
    return Token(f"${round(v):,}", f"{spell(round(v))} dollars", about)


def count(n: int, about: str) -> Token:
    return Token(spell(n) if n <= 12 else str(n), spell(n), about)


def on(day: str, about: str) -> Token:
    d = Date.fromisoformat(day)
    show, say = ordinal(d.day)
    return Token(f"the {show} of {d:%B}", f"the {say} of {d:%B}", about)


def plain(text: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*`_#]", "", text or "")).strip()


def symbol_of(order: dict, known: dict[str, str]) -> str:
    ticker: str = order["t212_ticker"]
    return known[ticker] if ticker in known else ticker.split("_")[0]


def next_session(data: dict, day: str) -> str:
    """The weekday the bot works next."""
    start = Date.fromisoformat(day)
    works = {w for s in data.get("regular_sessions") or [{"weekdays": [0, 1, 2, 3, 4, 6]}] for w in s["weekdays"]}
    return next(f"{start + timedelta(n):%A}" for n in range(1, 8) if (start + timedelta(n)).weekday() in works)


def session(data: dict[str, Any], day: str) -> int:
    """The session a day's video links to: its last regular one, or its last check if there was no other."""
    done = [r for r in data["recent_runs"] if r["started_at"][:10] == day and r["status"] == "COMPLETED" and r["run_mode"] != "SNAPSHOT_ONLY"]
    return max(done, key=lambda r: (r["run_mode"] != "TACTICAL_CHECK", r["started_at"]))["id"]


def build(data: dict[str, Any], day: str) -> dict[str, Any]:
    curve = [p for p in data["equity_curve"] if p["date"] <= day]
    if len(curve) < 2 or curve[-1]["date"] != day:
        raise SystemExit(f"The bot has no figures for {day}.")
    now, before = curve[-1], curve[-2]
    today = lambda rows, key="created_at": [r for r in rows if (r[key] or "")[:10] == day]  # noqa: E731
    runs = [r for r in today(data["recent_runs"], "started_at") if r["run_mode"] != "SNAPSHOT_ONLY"]
    done = [r for r in runs if r["status"] == "COMPLETED"]

    fund = {p["yf_symbol"] for p in data["latest_positions"] if p["instrument_type"] == "ETF"} | {"SXR8.DE"}
    kind = lambda p: CASH_FUND if p.get("category") == "Cash-Like Fund" else FUND if p["yf_symbol"] in fund else p["yf_symbol"]  # noqa: E731
    known = {p["ticker"]: kind(p) for p in data["latest_positions"]}
    known |= {t["t212_ticker"]: t["yf_symbol"] for t in data["theses"]} | {"SXR8d_EQ": FUND, "VUAAm_EQ": FUND, "DBXTd_EQ": CASH_FUND}
    held = {kind(p): p for p in data["latest_positions"]}

    companies: dict[str, dict[str, Any]] = {}
    for t in data["theses"]:
        s, history = t["yf_symbol"], (data.get("price_history") or {}).get(t["yf_symbol"])
        seen = [(d, c) for d, c in zip(history["dates"], history["closes"], strict=True) if d <= day] if history else []
        if not seen or Date.fromisoformat(day) - Date.fromisoformat(seen[-1][0]) > timedelta(6):
            continue
        closes, last = [c for _, c in seen], seen[-1][1]
        alarms = [a["threshold"] for a in data["armed_alerts"] if (a["yf_symbol"], a["metric"], a["operator"]) == (s, "PRICE", "<=")]
        name = re.sub(r"\s*\(.*\)| Inc\.?$| Corporation$| US$", "", t["company_name"])
        companies[s] = {
            "name": name, "status": t["status"], "conviction": t["conviction"], "closes": closes[-90:], "last": last,
            "alarm": max((a for a in alarms if a < last), default=None),
            "paid": held[s]["averagePrice"] if s in held else None,
            "weight": held[s]["weight_pct"] if s in held else None,
        }  # fmt: skip

    trades: dict[str, dict[str, Any]] = {}
    rejected: dict[str, float] = {}
    for o in sorted(today(data["recent_orders"]), key=lambda o: o["created_at"]):
        s = symbol_of(o, known)
        if o["status"] == "FAILED":
            rejected[s] = o["requested_notional_ccy"]
        elif o["side"] == "SELL" or s in held:  # a buy counts once the account really holds it
            t = trades.setdefault(s, {"side": o["side"], "amount": 0.0, "orders": 0})
            t["amount"] += o["requested_notional_ccy"] or 0
            t["orders"] += 1

    weights = {s: p["weight_pct"] for s, p in held.items()}
    stocks = sum(w for s, w in weights.items() if s not in FUNDS)
    cash = now["free_cash"] / now["total_nav"] * 100
    gap = (now["bot_unit_nav"] / curve[0]["bot_unit_nav"] - now["sp500_unit_nav"] / curve[0]["sp500_unit_nav"]) * 100
    lead = round(abs(gap), 1)
    unit = "point" if lead == 1 else "points"
    side = "level" if lead == 0 else "ahead" if gap > 0 else "behind"
    was = before["bot_unit_nav"] - before["sp500_unit_nav"]
    change = lambda key, start: (now[key] / start[key] - 1) * 100  # noqa: E731
    traded = sorted({o["created_at"][:10] for o in data["recent_orders"] if o["status"] != "FAILED"})
    # The bot sets its alarms again every day. Only a new price is news.
    before_today = {(a["yf_symbol"], a["threshold"]) for a in data["armed_alerts"] if a["created_at"][:10] < day}
    new_alarms = {a["yf_symbol"] for a in today(data["armed_alerts"]) if a["yf_symbol"] in companies and (a["yf_symbol"], a["threshold"]) not in before_today}
    fresh = [t["yf_symbol"] for t in today(data["theses"]) if t["yf_symbol"] in companies]

    tokens = {
        "day": Token(str(len(curve)), spell(len(curve)), "how many days the bot has been running"),
        "start": on(curve[0]["date"], "the day the race against the S&P 500 began"),
        "me_total": moved(change("bot_unit_nav", curve[0]), "my result since the start"),
        "index_total": moved(change("sp500_unit_nav", curve[0]), "the S&P 500 since the start"),
        "me_today": moved(change("bot_unit_nav", before), "my result today alone"),
        "index_today": moved(change("sp500_unit_nav", before), "the S&P 500 today alone"),
        "gap": Token("level", "level", "me against the S&P 500 since the start") if side == "level" else Token(f"{lead:g} {unit} {side}", f"{spell(lead)} {unit} {side}", "me against the S&P 500 since the start"),
        "cash": euros(now["free_cash"], "cash I hold"),
        "cash_share": percent(cash, "share of me that is cash"),
        "stock_share": percent(stocks, "share of me that is single companies"),
        "watching": count(sum(t["status"] in ("WATCHING", "APPROVED") for t in data["theses"]), "companies I follow but do not own"),
        "trading_days": count(len(traded), "days so far on which I traded"),
    }  # fmt: skip
    if FUND in weights:
        tokens["fund_share"] = Token(f"{weights[FUND]:.0f}%", f"{spell(round(weights[FUND]))} percent", "share of me that is an S&P 500 fund")
    if CASH_FUND in weights:
        tokens["cash_fund_share"] = Token(f"{weights[CASH_FUND]:.0f}%", f"{spell(round(weights[CASH_FUND]))} percent", "share of me that waits in a fund that behaves like cash: it earns a little interest and hardly moves")
    if new_alarms:
        tokens["alarms_today"] = count(len(new_alarms), "companies I set a new price alarm for today")
    for s, c in companies.items():
        name = c["name"]
        tokens[f"{s}.last"] = dollars(c["last"], f"{name}: last share price")
        tokens[f"{s}.month"] = moved((c["last"] / c["closes"][-22] - 1) * 100, f"{name}: share price over the last month")
        if c["alarm"]:
            tokens[f"{s}.alarm"] = dollars(c["alarm"], f"{name}: the price at which my alarm goes off")
            tokens[f"{s}.to_go"] = percent((1 - c["alarm"] / c["last"]) * 100, f"{name}: how far the price must still fall to reach my alarm")
        if c["paid"]:
            tokens[f"{s}.paid"] = dollars(c["paid"], f"{name}: what I paid per share")
            tokens[f"{s}.weight"] = percent(c["weight"], f"{name}: share of me")
            tokens[f"{s}.since"] = moved((c["last"] / c["paid"] - 1) * 100, f"{name}: share price since I bought it")
    name = lambda s: FUNDS.get(s) or companies.get(s, {}).get("name", s)  # noqa: E731
    for s, t in trades.items():
        tokens[f"{s}.traded"] = euros(t["amount"], f"{name(s)}: amount of today's {t['side'].lower()}")
    for s, amount in rejected.items():
        tokens[f"{s}.rejected"] = euros(amount, f"{name(s)}: amount of the order my broker rejected today")

    events = [f"{t['side']} {name(s)} (symbol {s})" + (f" in {t['orders']} orders" if t["orders"] > 1 else "") for s, t in trades.items()]
    events += [f"broker REJECTED my order for {name(s)} (symbol {s})" for s in rejected]
    if len(curve) > 2 and (gap > 0) != (was > 0) and side != "level":
        events.append(f"the lead changed today: I am now {side}")
    events += [f"new on my watch list: {name(s)} (symbol {s})" for s in fresh if s not in trades]
    events += [f"research finished: {t['title']}" for t in today(data["research_tasks"], "updated_at") if t["status"] == "DONE"]
    if new_alarms:
        events.append("new price alarms set today: " + ", ".join(f"{name(s)} ({s})" for s in sorted(new_alarms)))
    if not trades:
        events.append("no trade today" + ("" if len(traded) == 0 else f"; the last one was on {traded[-1]}"))

    sources = [f"MY REPORT ({r['run_mode']}): {plain(r['summary_markdown'])}" for r in reversed(done)]
    sources += [f"WHY I ORDERED {name(symbol_of(o, known))} ({o['status']}): {plain(o['reasoning'])}" for o in today(data["recent_orders"])]
    sources += [f"NOTE TO SELF: {plain(m['title'])}. {plain(m['summary'])}" for m in today(data["episodic_memories"]) if m["memory_type"] != "DECISION"]
    sources += [f"RESEARCH: {plain(t['title'])}. {plain(t['findings_markdown'])}" for t in today(data["research_tasks"], "updated_at") if t["status"] == "DONE"]
    for t in data["theses"]:
        if t["yf_symbol"] in companies:
            sources.append(f"MY VIEW OF {companies[t['yf_symbol']]['name']} ({t['yf_symbol']}, {t['status']}), last worked on {'TODAY' if t['updated_at'][:10] == day else on(t['updated_at'][:10], '').show + ', not today'}: for: {plain(t['bull_case'])} against: {plain(t['bear_case'])} verdict: {plain(t['red_team_verdict'])}")

    labels = lambda d: f"{Date.fromisoformat(d).day} {Date.fromisoformat(d):%b}"  # noqa: E731
    return {
        "date": day, "worked": bool(done), "tokens": tokens, "events": events, "sources": sources, "companies": companies,
        "trades": trades, "rejected": rejected, "side": side,
        "stage": {
            "date": f"{Date.fromisoformat(day).day} {Date.fromisoformat(day):%B %Y}",
            "curve": [{"label": labels(p["date"]), "date": p["date"], "bot": (p["bot_unit_nav"] / curve[0]["bot_unit_nav"] - 1) * 100, "index": (p["sp500_unit_nav"] / curve[0]["sp500_unit_nav"] - 1) * 100} for p in curve],
            "gap": tokens["gap"].show, "side": side, "traded": traded, "next": next_session(data, day),
            "bought": sum(t["side"] == "BUY" for t in trades.values()), "sold": sum(t["side"] == "SELL" for t in trades.values()),
            "companies": companies, "trades": {s: {**t, "show": tokens[f"{s}.traded"].show} for s, t in trades.items()},
            "rejected": {s: tokens[f"{s}.rejected"].show for s in rejected},
            "account": {"fund": weights.get(FUND, 0), "cashFund": weights.get(CASH_FUND, 0), "stocks": [{"symbol": s, "name": name(s), "weight": w} for s, w in weights.items() if s not in FUNDS], "cash": cash},
        },
    }  # fmt: skip
