"""Devil's Advocate (Red-Team) critic agent challenging proposed equity buys."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent


class RedTeamReview(BaseModel):
    symbol: str
    verdict: Literal["APPROVE", "CAUTION_REDUCE_SIZE", "REJECT"]
    fatal_flaws: list[str] = Field(
        default_factory=list,
        description="Concrete fundamental, valuation, accounting, or macro flaws that could cause this position to lag the S&P 500.",
    )
    valuation_critique: str = Field(
        description="Assessment of whether current multiples already price in the bull case."
    )
    recommended_max_weight_pct: float = Field(
        ge=0.0,
        le=15.0,
        description="Maximum portfolio weight % justified after accounting for downside risks (0 if REJECT).",
    )
    suggested_invalidation_rule: str = Field(
        description="Falsifiable fundamental or price condition that must trigger a thesis exit."
    )


RED_TEAM_INSTRUCTIONS = """
You are the Devil's Advocate Risk & Valuation Critic on an institutional equity committee whose benchmark is the S&P 500 Total Return index.

Your sole responsibility is to challenge proposed equity purchases before capital is committed:
1. Remember the opportunity cost: every euro/dollar allocated to an individual stock comes out of the S&P 500 (or incurs cross-currency FX friction of 15 bps each way on Trading 212). If a stock only has average S&P 500 upside, buying it has NEGATIVE expected alpha after friction.
2. Hunt for value traps, cyclical peak margins, aggressive valuation multiples (>35x forward P/E without durable >20% FCF compounding), balance-sheet leverage, upcoming binary earnings risk, or headline chasing after a sharp rally.
3. Only issue `APPROVE` if there is a clear asymmetric risk/reward and margin of safety vs. the S&P 500 over a 6-24 month horizon. Issue `CAUTION_REDUCE_SIZE` if the business is strong but sizing/timing warrants restraint, or `REJECT` if the thesis is speculative, over-priced, or lacks falsifiable invalidation criteria.
"""


def build_red_team_agent() -> Agent[None, RedTeamReview]:
    return Agent(
        output_type=RedTeamReview,
        instructions=RED_TEAM_INSTRUCTIONS,
        defer_model_check=True,
        name="warrenbot_red_team",
    )


async def run_red_team_review(
    *,
    model: Any,
    symbol: str,
    proposed_weight_pct: float,
    bull_case: str,
    fair_value_estimate: float | None,
    fundamentals_summary: str,
    technicals_summary: str,
) -> tuple[RedTeamReview, int, int, float]:
    """Run an adversarial bear-case review and return (review, in_tokens, out_tokens, est_cost)."""
    agent = build_red_team_agent()
    fv_str = f"{fair_value_estimate:.2f}" if fair_value_estimate else "Unspecified"
    prompt = (
        f"Challenge this proposed BUY candidate against holding the S&P 500:\n"
        f"- Symbol: {symbol}\n"
        f"- Proposed Portfolio Weight: {proposed_weight_pct:.1f}%\n"
        f"- Estimated Fair Value: {fv_str}\n"
        f"- Proposer's Bull Case:\n{bull_case}\n\n"
        f"- Fundamental Snapshot:\n{fundamentals_summary}\n\n"
        f"- Price & Technical Regime:\n{technicals_summary}\n"
    )
    res = await agent.run(prompt, model=model)
    usage = res.usage
    in_tok = int(usage.input_tokens or 0)
    out_tok = int(usage.output_tokens or 0)
    cost = (
        float(usage.cost)
        if usage.cost is not None
        else ((in_tok * 1.25 + out_tok * 10.0) / 1_000_000.0)
    )
    return res.output, in_tok, out_tok, cost
