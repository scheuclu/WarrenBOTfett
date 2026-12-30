# WarrenBOTfett v2

<img src="WarrenBOTfet.jpeg" alt="WarrenBOTfett" width="38%"/>

**See how it is doing: [warrenbotfett.vercel.app](https://warrenbotfett.vercel.app)**

**WarrenBOTfett v2** is a stateful, self-scheduling, long-horizon autonomous equity investor operating on **Trading 212** (`v0` Public API) and benchmarked rigorously against the **S&P 500 Total Return Index**.

It executes via **GitHub Actions on a self-hosted Mac Mini runner**, encrypting all credentials with **SOPS + `age`** (`secrets.sops.yaml` — zero plaintext `.env` files) and versioning its durable cognitive memory, living investment theses, multi-day research plans, and conditional price alerts in **`data/warrenbot.db` under Git LFS** (automatically checkpointed, committed, and pushed after every run).

---

## Key Capabilities

- **4-Layer Persistent Memory & Long-Term Planning (SQLite)**:
  1. **Strategic Plan**: Multi-month macro regime posture, cash buffer target, and sector tilts.
  2. **Living Investment Theses**: Every stock purchase requires an active `APPROVED`/`HOLDING` thesis with explicit fair value, bull/bear cases, and falsifiable invalidation rules.
  3. **Multi-Day Research Backlog**: Persistent prioritized task tree across runs (sector screens, SEC 10-K deep dives, post-mortems).
  4. **Episodic Hybrid Recall**: SQLite `FTS5` BM25 + `sqlite-vec` vector similarity (Reciprocal Rank Fusion) over historical decisions, counterfactual passes, and lessons learned.
- **SOPS + `age` Secret Management (Zero `.env` Files)**:
  - All API keys live encrypted inside `secrets.sops.yaml` governed by `.sops.yaml`.
  - Decrypted strictly in memory at runtime via `sops` using `SOPS_AGE_KEY` (in GitHub Actions) or `~/.warrenbotfett/age-key.txt` / `./age-key.txt` (`chmod 600`) locally.
- **Autonomous Self-Triggering & Zero-Token Price Watchers**:
  - The agent schedules future GitHub Actions runs of itself (`schedule_self_wakeup`) for earnings prints, macro events, or limit-order checks, and arms zero-LLM-token conditional price/volatility alerts (`arm_conditional_price_alert`).
  - A lightweight macOS `launchd` pulse (`warrenbot pulse`, every 60s, 0 LLM tokens) evaluates due wakeups, conditional quotes, and daily LLM run/USD budgets, triggering `.github/workflows/warrenbot.yml` via `workflow_dispatch`.
- **Mathematically Honest S&P 500 Total Return Benchmark**:
  - Cash-flow-matched **Shadow S&P 500 Total Return (`^SP500TR`)** ledger in account base currency with **Time-Weighted Return (TWR)** unitization (`base = 100.00`), tracking Net Alpha, Sharpe, Sortino, Information Ratio, Beta, and Max Drawdown.
  - **Reserve like Berkshire's**: money that is not in a company waits in a euro overnight-rate fund (`reserve_mode = "money_market"`), which behaves like cash. The alternatives are an S&P 500 fund (`"sp500"`) and plain cash (`"cash"`).
- **Adversarial Red-Team & Deterministic Python Risk Gatekeeper**:
  - Proposed buys above 3% NAV face an independent **Devil's Advocate (`RedTeamReview`)** critic before reaching a hard Python `RiskGatekeeper` enforcing position/sector caps, market-hours checks, sell-before-buy settlement sequencing, and order idempotency.
- **Public Website (`web/`)**:
  - A Next.js app at [warrenbotfett.vercel.app](https://warrenbotfett.vercel.app) that shows the score against the S&P 500, a page for every thesis and every session, and the current plan. See [`web/README.md`](web/README.md).
- **Zero-Cost Static Dashboard**:
  - Auto-exports sanitized telemetry (`dashboard/data/dashboard.json`) and publishes a static Chart.js terminal dashboard (`dashboard/index.html`) to **GitHub Pages (`gh-pages`)**.

---

## Managing Secrets with SOPS

```bash
# Edit encrypted secrets in $EDITOR (decrypts & re-encrypts automatically via SOPS + age)
uv run warrenbot secrets edit

# Verify in-memory SOPS decryption without printing secret values
uv run warrenbot secrets check
```

In GitHub Actions, only a single repository secret is needed: **`SOPS_AGE_KEY`** (contents of `age-key.txt`).

---

## CLI Reference

```bash
uv run warrenbot init                        # Initialize ~/.warrenbotfett, config.toml, and SQLite WAL DB
uv run warrenbot secrets check               # Verify SOPS in-memory decryption of secrets.sops.yaml
uv run warrenbot secrets edit                # Open secrets.sops.yaml in SOPS editor
uv run warrenbot status                      # Show NAV, Alpha vs. S&P 500, living theses, and armed wakeups
uv run warrenbot snapshot                    # Reconcile broker & S&P 500 Total Return NAV (0 LLM tokens)
uv run warrenbot run --mode MARKET_SESSION   # Run full portfolio evaluation & execution cycle
uv run warrenbot run --mode DEEP_RESEARCH    # Work through multi-day research backlog & SEC filings
uv run warrenbot run --dry-run               # Run full LLM + risk pipeline without placing broker orders
uv run warrenbot pulse                       # Execute one 60s self-trigger & price-alert dispatcher tick
uv run warrenbot export-dashboard            # Export sanitized dashboard/data/dashboard.json
uv run warrenbot backup                      # Create online compressed SQLite backup
```
