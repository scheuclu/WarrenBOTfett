"""Hybrid episodic memory (SQLite FTS5 + sqlite-vec / NumPy cosine RRF) & briefing builder."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import numpy as np
from pydantic import BaseModel

from warrenbot.db.repository import StateRepository
from warrenbot.db.schema import connect_db


class EpisodicMemoryRecord(BaseModel):
    id: int
    run_id: int | None = None
    memory_type: str
    related_tickers: str
    title: str
    summary: str
    importance_score: float
    created_at: str
    score: float = 0.0


def local_hash_embed(text: str, dim: int = 256) -> np.ndarray:
    """Fast, deterministic L2-normalized character/word n-gram embedding fallback (offline-safe)."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    if not tokens:
        vec[0] = 1.0
        return vec
    features: list[str] = list(tokens)
    for i in range(len(tokens) - 1):
        features.append(f"{tokens[i]}_{tokens[i + 1]}")
    for tok in tokens:
        if len(tok) >= 4:
            for j in range(len(tok) - 2):
                features.append(tok[j : j + 3])
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "little")
        idx = h % dim
        sign = 1.0 if ((h >> 32) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    else:
        vec[0] = 1.0
    return vec


def make_gemini_embedder(
    api_key: str | None, model_name: str = "gemini-embedding-001", dim: int = 256
) -> Callable[[str], np.ndarray]:
    """Create an embedding callable using google-genai with seamless local fallback."""
    if not api_key:
        return lambda text: local_hash_embed(text, dim=dim)

    def _embed(text: str) -> np.ndarray:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            resp = client.models.embed_content(
                model=model_name,
                contents=text[:6000],
                config=types.EmbedContentConfig(output_dimensionality=dim),
            )
            if resp.embeddings and resp.embeddings[0].values:
                arr = np.asarray(resp.embeddings[0].values, dtype=np.float32)
                norm = float(np.linalg.norm(arr))
                if norm > 0:
                    arr = arr / norm
                return arr
        except Exception:
            pass
        return local_hash_embed(text, dim=dim)

    return _embed


class MemoryStore:
    """Stores and retrieves episodic memories using Reciprocal Rank Fusion (FTS5 + Vector + Importance)."""

    def __init__(
        self,
        repo: StateRepository,
        embed_fn: Callable[[str], np.ndarray] | None = None,
    ) -> None:
        self.repo = repo
        self.dim = repo.embedding_dim
        self.embed_fn = embed_fn or (lambda text: local_hash_embed(text, dim=self.dim))

    def add_memory(
        self,
        *,
        memory_type: str,
        title: str,
        summary: str,
        related_tickers: list[str] | None = None,
        importance_score: float = 0.6,
        run_id: int | None = None,
    ) -> int:
        now = datetime.now(UTC).isoformat()
        tickers_str = ",".join(sorted({t.strip().upper() for t in (related_tickers or []) if t.strip()}))
        embed_input = f"[{memory_type}] {tickers_str} — {title}\n{summary}"
        vec = np.asarray(self.embed_fn(embed_input), dtype=np.float32)
        if vec.shape != (self.dim,):
            vec = local_hash_embed(embed_input, dim=self.dim)
        blob = vec.tobytes()

        conn = connect_db(self.repo.db_path, load_vec=self.repo.vec_enabled)
        try:
            with conn:
                cur = conn.execute(
                    """
                    INSERT INTO episodic_memories(
                        run_id, memory_type, related_tickers, title, summary,
                        importance_score, embedding_blob, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        memory_type,
                        tickers_str,
                        title.strip(),
                        summary.strip(),
                        max(0.0, min(1.0, importance_score)),
                        blob,
                        now,
                    ),
                )
                mem_id = int(cur.lastrowid or 0)
                if self.repo.vec_enabled:
                    conn.execute(
                        "INSERT OR REPLACE INTO episodic_memories_vec(memory_id, embedding) VALUES (?, ?)",
                        (mem_id, blob),
                    )
            return mem_id
        finally:
            conn.close()

    def search(
        self,
        query: str,
        tickers: list[str] | None = None,
        limit: int = 8,
    ) -> list[EpisodicMemoryRecord]:
        """Hybrid search combining FTS5 keyword rank, vector KNN rank, ticker match, and importance."""
        conn = connect_db(self.repo.db_path, load_vec=self.repo.vec_enabled)
        try:
            rrf_scores: dict[int, float] = {}
            k_rrf = 30.0

            # 1. FTS5 BM25 keyword search
            fts_terms = re.findall(r"[A-Za-z0-9]+", f"{query} {' '.join(tickers or [])}")
            if fts_terms:
                fts_expr = " OR ".join(f'"{t}"' for t in dict.fromkeys(fts_terms[:16]))
                try:
                    fts_rows = conn.execute(
                        """
                        SELECT rowid AS id
                        FROM episodic_memories_fts
                        WHERE episodic_memories_fts MATCH ?
                        ORDER BY bm25(episodic_memories_fts) ASC
                        LIMIT ?
                        """,
                        (fts_expr, limit * 3),
                    ).fetchall()
                    for rank, r in enumerate(fts_rows):
                        mid = int(r["id"])
                        rrf_scores[mid] = rrf_scores.get(mid, 0.0) + 1.0 / (k_rrf + rank + 1)
                except Exception:
                    pass

            # 2. Vector KNN search (sqlite-vec if loaded, else NumPy cosine over embedding_blob)
            q_vec = np.asarray(self.embed_fn(query), dtype=np.float32)
            if q_vec.shape != (self.dim,):
                q_vec = local_hash_embed(query, dim=self.dim)

            vec_ranked_ids: list[int] = []
            if self.repo.vec_enabled:
                try:
                    vec_rows = conn.execute(
                        """
                        SELECT memory_id, distance
                        FROM episodic_memories_vec
                        WHERE embedding MATCH ? AND k = ?
                        ORDER BY distance ASC
                        """,
                        (q_vec.tobytes(), limit * 3),
                    ).fetchall()
                    vec_ranked_ids = [int(r["memory_id"]) for r in vec_rows]
                except Exception:
                    vec_ranked_ids = []

            if not vec_ranked_ids:
                blob_rows = conn.execute(
                    "SELECT id, embedding_blob FROM episodic_memories WHERE embedding_blob IS NOT NULL ORDER BY id DESC LIMIT 1000"
                ).fetchall()
                scored_blobs: list[tuple[float, int]] = []
                for r in blob_rows:
                    arr = np.frombuffer(r["embedding_blob"], dtype=np.float32)
                    if arr.shape == (self.dim,):
                        sim = float(np.dot(q_vec, arr))
                        scored_blobs.append((sim, int(r["id"])))
                scored_blobs.sort(reverse=True)
                vec_ranked_ids = [mid for _, mid in scored_blobs[: limit * 3]]

            for rank, mid in enumerate(vec_ranked_ids):
                rrf_scores[mid] = rrf_scores.get(mid, 0.0) + 1.0 / (k_rrf + rank + 1)

            # 3. Direct ticker boost & high-importance lessons
            ticker_set = {t.strip().upper() for t in (tickers or []) if t.strip()}
            recent_rows = conn.execute(
                "SELECT * FROM episodic_memories ORDER BY id DESC LIMIT 200"
            ).fetchall()
            rows_by_id = {int(r["id"]): r for r in recent_rows}

            missing_ids = [mid for mid in rrf_scores if mid not in rows_by_id]
            if missing_ids:
                placeholders = ",".join("?" for _ in missing_ids)
                extra = conn.execute(
                    f"SELECT * FROM episodic_memories WHERE id IN ({placeholders})",
                    tuple(missing_ids),
                ).fetchall()
                for r in extra:
                    rows_by_id[int(r["id"])] = r

            for mid, row in rows_by_id.items():
                mem_tickers = {t for t in (row["related_tickers"] or "").split(",") if t}
                bonus = float(row["importance_score"]) * 0.01
                if row["memory_type"] == "LESSON_LEARNED":
                    bonus += 0.012
                if ticker_set and (ticker_set & mem_tickers):
                    bonus += 0.03
                if mid in rrf_scores or bonus >= 0.02:
                    rrf_scores[mid] = rrf_scores.get(mid, 0.0) + bonus

            ranked = sorted(rrf_scores.items(), key=lambda kv: kv[1], reverse=True)[:limit]
            results: list[EpisodicMemoryRecord] = []
            for mid, score in ranked:
                r = rows_by_id.get(mid)
                if not r:
                    continue
                results.append(
                    EpisodicMemoryRecord(
                        id=int(r["id"]),
                        run_id=r["run_id"],
                        memory_type=r["memory_type"],
                        related_tickers=r["related_tickers"] or "",
                        title=r["title"],
                        summary=r["summary"],
                        importance_score=float(r["importance_score"]),
                        created_at=r["created_at"],
                        score=round(score, 5),
                    )
                )
            return results
        finally:
            conn.close()

    def list_recent(self, limit: int = 20) -> list[EpisodicMemoryRecord]:
        conn = connect_db(self.repo.db_path, load_vec=False)
        try:
            rows = conn.execute(
                "SELECT * FROM episodic_memories ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [
                EpisodicMemoryRecord(
                    id=int(r["id"]),
                    run_id=r["run_id"],
                    memory_type=r["memory_type"],
                    related_tickers=r["related_tickers"] or "",
                    title=r["title"],
                    summary=r["summary"],
                    importance_score=float(r["importance_score"]),
                    created_at=r["created_at"],
                )
                for r in rows
            ]
        finally:
            conn.close()


def build_cognitive_briefing(
    repo: StateRepository,
    memory_store: MemoryStore,
    *,
    run_mode: str,
    trigger_objective: str = "",
    held_tickers: list[str] | None = None,
    focus_tickers: list[str] | None = None,
    benchmark_summary: dict[str, Any] | None = None,
) -> str:
    """Assemble a dense, structured Markdown context briefing across all 4 memory layers."""
    sections: list[str] = []
    now_str = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    sections.append(
        f"# WarrenBOTfett Cognitive Briefing ({now_str})\n"
        f"- **Run Mode**: `{run_mode}`\n"
        f"- **Trigger Objective**: {trigger_objective or 'Standard scheduled evaluation'}"
    )

    if benchmark_summary:
        sections.append(
            "## 1. Performance vs. S&P 500 Total Return\n"
            f"- **Total Portfolio NAV**: {benchmark_summary.get('total_nav', 0):.2f} {benchmark_summary.get('account_ccy', 'EUR')} "
            f"(Free Cash: {benchmark_summary.get('free_cash', 0):.2f})\n"
            f"- **WarrenBOTfett Unit NAV**: `{benchmark_summary.get('bot_unit_nav', 100.0):.2f}` "
            f"vs. **S&P 500 Unit NAV**: `{benchmark_summary.get('sp500_unit_nav', 100.0):.2f}`\n"
            f"- **Cumulative Net Alpha**: `{benchmark_summary.get('cumulative_alpha_pct', 0.0):+.2f}%` | "
            f"**Max Drawdown**: `{benchmark_summary.get('bot_max_drawdown_pct', 0.0):.2f}%` "
            f"(S&P 500 DD: `{benchmark_summary.get('sp500_max_drawdown_pct', 0.0):.2f}%`)"
        )

    plan = repo.get_active_strategic_plan()
    if plan:
        tilts = ", ".join(f"{k}: {v}" for k, v in plan.sector_tilts.items()) or "Neutral"
        sections.append(
            f"## 2. Active Long-Term Strategic Plan ({plan.period_label})\n"
            f"- **Macro Regime**: {plan.macro_regime_view}\n"
            f"- **Target Cash Buffer**: {plan.target_cash_buffer_pct:.1f}% | **Sector Tilts**: {tilts}\n"
            f"- **Mandate Rules**: {plan.active_rules_summary}"
        )
    else:
        sections.append(
            "## 2. Active Long-Term Strategic Plan\n"
            "- *No strategic plan initialized yet — create one via `update_strategic_plan`.*"
        )

    theses = repo.list_theses(statuses=["HOLDING", "APPROVED", "TRIMMING", "WATCHING"])
    if theses:
        lines = ["## 3. Living Investment Theses"]
        for t in theses[:18]:
            fv = f"{t.fair_value_estimate:.2f} {t.currency}" if t.fair_value_estimate else "N/A"
            lines.append(
                f"- **`{t.t212_ticker}` (`{t.yf_symbol}`)** [{t.status} | Conv {t.conviction}/5 | "
                f"Target Wt {t.target_weight_pct:.1f}% | Fair Value {fv}]\n"
                f"  - *Bull*: {t.bull_case[:220]}\n"
                f"  - *Invalidation*: {t.invalidation_rules[:220]}"
            )
        sections.append("\n".join(lines))
    else:
        sections.append("## 3. Living Investment Theses\n- *No active theses recorded yet.*")

    tasks = repo.list_research_tasks(statuses=["IN_PROGRESS", "PENDING"], limit=6)
    if tasks:
        lines = ["## 4. Long-Term Research Backlog (Top Priority)"]
        for task in tasks:
            tickers = ", ".join(task.related_tickers) if task.related_tickers else "General"
            lines.append(
                f"- **[Task #{task.id} | P{task.priority} | {task.status} | {task.category}]** "
                f"{task.title} *(Tickers: {tickers})*"
            )
        sections.append("\n".join(lines))
    else:
        sections.append("## 4. Long-Term Research Backlog\n- *Backlog is empty — queue multi-day research tasks.*")

    all_focus = list(dict.fromkeys([*(held_tickers or []), *(focus_tickers or [])]))
    query_text = f"{trigger_objective} {' '.join(all_focus)} lessons post-mortem thesis".strip()
    memories = memory_store.search(query=query_text, tickers=all_focus, limit=8)
    if memories:
        lines = ["## 5. Recalled Episodic Memories & Lessons Learned"]
        for m in memories:
            lines.append(
                f"- **[{m.memory_type} | {m.created_at[:10]} | {m.related_tickers or 'PORTFOLIO'}]** "
                f"**{m.title}**: {m.summary[:280]}"
            )
        sections.append("\n".join(lines))

    wakeups = repo.list_wakeups(statuses=["PENDING"], limit=5)
    alerts = repo.list_conditional_alerts(statuses=["ARMED"])
    sched_lines = ["## 6. Armed Self-Triggers & Conditional Alerts"]
    if not wakeups and not alerts:
        sched_lines.append("- *No pending self-scheduled wakeups or price alerts.*")
    for w in wakeups:
        sched_lines.append(f"- **Wakeup #{w.id}** at `{w.wake_at_utc}` (`{w.run_mode}`): {w.objective}")
    for a in alerts[:8]:
        sched_lines.append(
            f"- **Alert #{a.id}** `{a.yf_symbol}` {a.metric} {a.operator} {a.threshold} "
            f"(expires `{a.expires_at_utc[:16]}`): {a.objective}"
        )
    sections.append("\n".join(sched_lines))

    return "\n\n".join(sections)
