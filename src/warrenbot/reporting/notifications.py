"""Telegram and Discord push alerts for trades, run summaries, and circuit breakers."""

from __future__ import annotations

from typing import Any

import httpx

from warrenbot.benchmark.sp500 import PerformanceAnalytics
from warrenbot.config import AppConfig
from warrenbot.execution.executor import ExecutionReport


async def send_run_notification(
    *,
    config: AppConfig,
    run_mode: str,
    analytics: PerformanceAnalytics,
    decision: Any | None = None,
    execution: ExecutionReport | None = None,
) -> None:
    has_tg = bool(config.secrets.telegram_bot_token and config.secrets.telegram_chat_id)
    has_dc = bool(config.secrets.discord_webhook_url)
    if not has_tg and not has_dc:
        return

    trades_lines: list[str] = []
    if execution and execution.results:
        for r in execution.results:
            trades_lines.append(
                f"• {r.plan.side} {r.plan.quantity} {r.plan.yf_symbol} "
                f"(~{r.plan.estimated_notional_ccy:.0f} {analytics.account_ccy}) [{r.status}]"
            )
    trades_block = "\n".join(trades_lines) if trades_lines else "• No trades executed (patient hold)"
    exec_sum = getattr(decision, "executive_summary", "") if decision else ""

    text = (
        f"🎩 *WarrenBOTfett v2 — {run_mode}*\n"
        f"NAV: `{analytics.total_nav:.2f} {analytics.account_ccy}` | "
        f"Bot: `{analytics.bot_unit_nav:.2f}` vs S&P 500: `{analytics.sp500_unit_nav:.2f}` "
        f"(*Alpha: {analytics.cumulative_alpha_pct:+.2f}%*)\n\n"
        f"*Actions:*\n{trades_block}\n\n"
        f"{exec_sum[:700]}"
    ).strip()

    async with httpx.AsyncClient(timeout=10.0) as client:
        if has_tg and config.secrets.telegram_bot_token:
            token = config.secrets.telegram_bot_token.get_secret_value()
            try:
                await client.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json={
                        "chat_id": config.secrets.telegram_chat_id,
                        "text": text,
                        "parse_mode": "Markdown",
                    },
                )
            except Exception:
                pass

        if has_dc and config.secrets.discord_webhook_url:
            webhook = config.secrets.discord_webhook_url.get_secret_value()
            try:
                await client.post(webhook, json={"content": text[:1950]})
            except Exception:
                pass
