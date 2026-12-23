const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[c]));

const fmtMoney = (v, ccy = "EUR", digits = 2) => {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  return `${Number(v).toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })} ${ccy}`;
};

const fmtSignedPct = (v, digits = 2) => {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  return `${n >= 0 ? "+" : ""}${n.toFixed(digits)}%`;
};

const fmtSignedMoney = (v, ccy = "EUR") => {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  return `${n >= 0 ? "+" : ""}${n.toFixed(2)} ${ccy}`;
};

const fmtTime = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16);
  return d.toISOString().slice(0, 16).replace("T", " ") + " UTC";
};

const relativeCountdown = (iso) => {
  if (!iso) return "Scheduled";
  const diffMs = new Date(iso).getTime() - Date.now();
  if (Number.isNaN(diffMs)) return fmtTime(iso);
  if (diffMs <= 0) return "Due now";
  const mins = Math.round(diffMs / 60000);
  if (mins < 60) return `in ${mins}m`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 48) return `in ${hrs}h ${mins % 60}m`;
  return `in ${Math.round(hrs / 24)}d`;
};

const categoryVariant = (cat) => {
  const c = String(cat || "").toLowerCase();
  if (c.includes("leveraged")) return "leveraged";
  if (c.includes("s&p 500")) return "core";
  if (c.includes("gold")) return "watching";
  return "info";
};

let navChartInstance = null;
let allocChartInstance = null;
let holdingsBarInstance = null;
let dashboardState = null;

/* --- Color Scheme Comfort Toggle (Modern Web Guidance two-state pattern) --- */
function initThemeToggle() {
  const meta = document.querySelector('meta[name="color-scheme"]');
  const btn = document.getElementById("theme-toggle");
  if (!meta || !btn) return;

  const currentRenderedScheme = () => {
    const stored = meta.content;
    if (stored === "dark" || stored === "light") return stored;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  };

  const syncLabel = () => {
    const scheme = currentRenderedScheme();
    const isPinned = meta.content === "dark" || meta.content === "light";
    btn.textContent = scheme === "dark" ? (isPinned ? "☾ Dark (Pinned)" : "☾ Dark") : (isPinned ? "☀ Light (Pinned)" : "☀ Light");
    btn.setAttribute("aria-label", `Switch to ${scheme === "dark" ? "light" : "dark"} color scheme`);
  };

  btn.addEventListener("click", () => {
    const rendered = currentRenderedScheme();
    const target = rendered === "dark" ? "light" : "dark";
    const sysPref = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    if (target === sysPref) {
      try { localStorage.removeItem("color-scheme"); } catch {}
      meta.content = "light dark";
    } else {
      try { localStorage.setItem("color-scheme", target); } catch {}
      meta.content = target;
    }
    syncLabel();
    if (dashboardState) renderCharts(dashboardState);
  });

  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    syncLabel();
    if (dashboardState) renderCharts(dashboardState);
  });
  window.addEventListener("storage", (e) => {
    if (e.key === "color-scheme") {
      meta.content = e.newValue ?? "light dark";
      syncLabel();
      if (dashboardState) renderCharts(dashboardState);
    }
  });
  syncLabel();
}

/* --- Accessible Single-Row Tabs with hidden="until-found" & keyboard navigation --- */
function initTabs() {
  const tablist = document.querySelector('[role="tablist"]');
  if (!tablist) return;
  const tabs = [...tablist.querySelectorAll('[role="tab"]')];
  const panels = [...document.querySelectorAll('[role="tabpanel"]')];

  const selectTab = (nextTab, moveFocus = false) => {
    for (const tab of tabs) {
      const active = tab === nextTab;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      tab.toggleAttribute("focusgroupstart", active);
    }
    for (const panel of panels) {
      const active = panel.getAttribute("aria-labelledby") === nextTab.id;
      if (active) {
        panel.removeAttribute("hidden");
        panel.tabIndex = 0;
      } else {
        panel.setAttribute("hidden", "until-found");
        panel.removeAttribute("tabindex");
      }
    }
    if (moveFocus) nextTab.focus();
    nextTab.scrollIntoView({ block: "nearest", inline: "nearest" });
  };

  for (const tab of tabs) {
    tab.addEventListener("click", () => selectTab(tab, false));
    tab.addEventListener("keydown", (e) => {
      const idx = tabs.indexOf(tab);
      let targetIdx = -1;
      if (e.key === "ArrowRight") targetIdx = (idx + 1) % tabs.length;
      else if (e.key === "ArrowLeft") targetIdx = (idx - 1 + tabs.length) % tabs.length;
      else if (e.key === "Home") targetIdx = 0;
      else if (e.key === "End") targetIdx = tabs.length - 1;
      if (targetIdx >= 0) {
        e.preventDefault();
        selectTab(tabs[targetIdx], true);
      }
    });
  }

  for (const panel of panels) {
    panel.addEventListener("beforematch", () => {
      const owner = document.getElementById(panel.getAttribute("aria-labelledby"));
      if (owner) selectTab(owner, false);
    });
  }
}

/* --- Sortable Table (Invoker command + moveBefore() + View Transition + Fallback) --- */
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

function reorderNodes(container, orderedNodes) {
  const move = Object.hasOwn(Element.prototype, "moveBefore")
    ? (node) => container.moveBefore(node, null)
    : (node) => container.append(node);
  for (const node of orderedNodes) move(node);
}

function wireSortableTable(tableId, statusId) {
  const table = document.getElementById(tableId);
  const statusEl = document.getElementById(statusId);
  if (!table || !table.tHead || !table.tBodies[0]) return;
  const tbody = table.tBodies[0];

  const sortBy = (button) => {
    const th = button.closest("th");
    if (!th) return;
    const direction = th.getAttribute("aria-sort") === "ascending" ? "descending" : "ascending";
    for (const h of table.tHead.rows[0].cells) h.removeAttribute("aria-sort");
    th.setAttribute("aria-sort", direction);

    const colIdx = th.cellIndex;
    const isNum = th.dataset.type === "number";
    const factor = direction === "ascending" ? 1 : -1;

    const rows = [...tbody.rows];
    const readVal = (r) => {
      const cell = r.cells[colIdx];
      return cell?.dataset.value ?? cell?.textContent.trim() ?? "";
    };
    const pairs = rows.map((r) => ({ row: r, val: readVal(r) }));
    pairs.sort((a, b) =>
      factor * (isNum ? Number(a.val) - Number(b.val) : collator.compare(a.val, b.val))
    );
    const ordered = pairs.map((p) => p.row);

    const apply = () => reorderNodes(tbody, ordered);
    if (table.startViewTransition) table.startViewTransition(apply);
    else if (document.startViewTransition) document.startViewTransition(apply);
    else apply();

    if (statusEl) {
      statusEl.textContent = `Sorted by ${button.textContent.trim()}, ${direction}, ${ordered.length} positions`;
    }
  };

  table.addEventListener("command", (event) => {
    if (event.command === "--sort" && event.source) sortBy(event.source);
  });

  if (!("commandForElement" in HTMLButtonElement.prototype)) {
    for (const btn of table.tHead.querySelectorAll('button[command="--sort"]')) {
      btn.addEventListener("click", () => sortBy(btn));
    }
  }
}

/* --- Light-Dismiss Dialog with Safari closedBy Fallback --- */
function initModalDialog() {
  const dialog = document.getElementById("detail-dialog");
  if (!dialog) return;
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    dialog.addEventListener("click", (event) => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const inside =
        rect.top <= event.clientY &&
        event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX &&
        event.clientX <= rect.left + rect.width;
      if (!inside) dialog.close();
    });
  }
}

function openModal(title, htmlBody) {
  const dialog = document.getElementById("detail-dialog");
  document.getElementById("dialog-title").textContent = title;
  document.getElementById("dialog-content").innerHTML = htmlBody;
  dialog.showModal();
}

/* --- Charts (Theme-aware colors read from computed CSS tokens) --- */
function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function renderCharts(data) {
  const textMuted = cssVar("--text-muted") || "#8899b0";
  const borderSubtle = cssVar("--border-subtle") || "#223047";
  const accentBot = cssVar("--accent-primary") || "#38bdf8";
  const accentSp = cssVar("--accent-benchmark") || "#f59e0b";
  const colorPos = cssVar("--color-pos") || "#34d399";
  const colorNeg = cssVar("--color-neg") || "#fb7185";

  // 1. Unitized TWR Performance Chart
  const curveRaw = data.equity_curve || [];
  const curve =
    curveRaw.length === 1
      ? [{ ...curveRaw[0], date: `${curveRaw[0].date} (Origin)` }, curveRaw[0]]
      : curveRaw;

  const navCtx = document.getElementById("navChart");
  if (navCtx) {
    if (navChartInstance) navChartInstance.destroy();
    navChartInstance = new Chart(navCtx, {
      type: "line",
      data: {
        labels: curve.map((p) => p.date),
        datasets: [
          {
            label: "WarrenBOTfett Unit NAV (TWR)",
            data: curve.map((p) => p.bot_unit_nav),
            borderColor: accentBot,
            backgroundColor: "rgba(56, 189, 248, 0.14)",
            borderWidth: 2.6,
            pointRadius: curveRaw.length <= 5 ? 4 : 2,
            tension: 0.22,
            fill: true,
          },
          {
            label: "S&P 500 Total Return Shadow NAV",
            data: curve.map((p) => p.sp500_unit_nav),
            borderColor: accentSp,
            borderDash: [6, 4],
            borderWidth: 2.2,
            pointRadius: curveRaw.length <= 5 ? 4 : 2,
            tension: 0.22,
            fill: false,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { labels: { color: textMuted, boxWidth: 14, usePointStyle: true } },
        },
        scales: {
          x: { ticks: { color: textMuted }, grid: { color: borderSubtle } },
          y: {
            ticks: { color: textMuted },
            grid: { color: borderSubtle },
            suggestedMin: 98,
            suggestedMax: 102,
          },
        },
      },
    });
  }

  // 2. Capital Allocation Donut
  const a = data.analytics || {};
  const positions = data.latest_positions || [];
  const buckets = new Map();
  if ((a.free_cash || 0) > 0) buckets.set("Free Cash Reserve", a.free_cash);
  for (const p of positions) {
    const cat = p.category || "Equities";
    buckets.set(cat, (buckets.get(cat) || 0) + (p.market_value_ccy || 0));
  }
  const bucketEntries = [...buckets.entries()].sort((x, y) => y[1] - x[1]);
  const palette = ["#38bdf8", "#34d399", "#f59e0b", "#fb7185", "#a78bfa", "#60a5fa"];

  const allocCtx = document.getElementById("allocChart");
  if (allocCtx) {
    if (allocChartInstance) allocChartInstance.destroy();
    allocChartInstance = new Chart(allocCtx, {
      type: "doughnut",
      data: {
        labels: bucketEntries.map((e) => e[0]),
        datasets: [
          {
            data: bucketEntries.map((e) => Number(e[1].toFixed(2))),
            backgroundColor: palette.slice(0, bucketEntries.length),
            borderWidth: 0,
            hoverOffset: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "68%",
        plugins: { legend: { display: false } },
      },
    });

    const total = Math.max(a.total_nav || 1, 1e-6);
    document.getElementById("alloc-legend").innerHTML = bucketEntries
      .map(
        ([label, val], i) => `
        <div class="legend-row">
          <span style="display:inline-flex;align-items:center;gap:0.5rem;">
            <i class="legend-swatch" style="background:${palette[i % palette.length]}"></i>
            <span>${esc(label)}</span>
          </span>
          <span class="mono"><strong>${((val / total) * 100).toFixed(1)}%</strong> <span class="muted">(${fmtMoney(val, a.account_ccy)})</span></span>
        </div>`
      )
      .join("");
  }

  // 3. Holdings Weight & P&L Bar Chart
  const barCtx = document.getElementById("holdingsBarChart");
  if (barCtx && positions.length) {
    if (holdingsBarInstance) holdingsBarInstance.destroy();
    const topPos = positions.slice(0, 12);
    holdingsBarInstance = new Chart(barCtx, {
      type: "bar",
      data: {
        labels: topPos.map((p) => p.short_name || p.ticker),
        datasets: [
          {
            label: "Portfolio Weight (% NAV)",
            data: topPos.map((p) => p.weight_pct),
            backgroundColor: topPos.map((p) => (p.ppl >= 0 ? colorPos : colorNeg)),
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: textMuted }, grid: { display: false } },
          y: {
            ticks: { color: textMuted, callback: (v) => `${v}%` },
            grid: { color: borderSubtle },
          },
        },
      },
    });
  }
}

/* --- Main Render --- */
function renderDashboard(data) {
  const a = data.analytics || {};
  const ccy = a.account_ccy || "EUR";
  const positions = data.latest_positions || [];
  const theses = data.theses || [];
  const tasks = data.research_tasks || [];
  const wakeups = data.upcoming_wakeups || [];
  const alerts = data.armed_alerts || [];
  const runs = (data.recent_runs || []).slice(0, 20);
  const orders = (data.recent_orders || []).slice(0, 30);
  const memories = data.episodic_memories || [];

  // Topbar status chips
  const nextWake = wakeups[0];
  document.getElementById("topbar-chips").innerHTML = `
    <span class="chip chip-live"><i class="pulse-dot" aria-hidden="true"></i> ${esc((data.broker_environment || "demo").toUpperCase())} · ${esc(ccy)}</span>
    <span class="chip">Model: <strong class="mono">${esc((data.primary_model || "gemini-4-carbon").replace("google:", ""))}</strong></span>
    ${nextWake ? `<span class="chip">Next Wakeup: <strong class="mono">${esc(relativeCountdown(nextWake.wake_at_utc))}</strong></span>` : ""}
    <span class="chip">Synced: <span class="mono">${esc(fmtTime(data.generated_at_utc))}</span></span>
  `;

  // Tab count badges
  document.getElementById("count-holdings").textContent = String(positions.length);
  document.getElementById("count-theses").textContent = String(theses.length);
  document.getElementById("count-tasks").textContent = String(tasks.filter((t) => t.status !== "DONE").length);
  document.getElementById("count-autonomy").textContent = String(wakeups.length + alerts.length);

  // KPI Strip
  const alpha = Number(a.cumulative_alpha_pct || 0);
  const totalPnl = Number(data.portfolio_totals?.total_unrealized_pnl_ccy ?? positions.reduce((s, p) => s + (p.ppl || 0), 0));
  const investedVal = Number(data.portfolio_totals?.invested_market_value_ccy ?? Math.max(0, (a.total_nav || 0) - (a.free_cash || 0)));
  const investedPct = (a.total_nav || 0) > 0 ? (investedVal / a.total_nav) * 100 : 0;
  const cashPct = Math.max(0, 100 - investedPct);
  const winners = positions.filter((p) => (p.ppl || 0) >= 0).length;
  const approvedCount = theses.filter((t) => t.status === "APPROVED" || t.status === "HOLDING").length;
  const watchingCount = theses.filter((t) => t.status === "WATCHING").length;
  const latestLlmRun = runs.find((r) => r.run_mode !== "SNAPSHOT_ONLY" && r.status === "COMPLETED") || runs[0];

  document.getElementById("kpi-strip").innerHTML = `
    <article class="kpi-card" data-tone="alpha">
      <div class="kpi-header"><span>Net Alpha vs. S&amp;P 500 TR</span><span class="badge" data-variant="info">TWR</span></div>
      <div class="kpi-figure ${alpha >= 0 ? "pos" : "neg"}">${fmtSignedPct(alpha)}</div>
      <div class="kpi-foot">
        <span>Bot <strong class="mono">${Number(a.bot_unit_nav || 100).toFixed(2)}</strong></span>
        <span>S&amp;P <strong class="mono">${Number(a.sp500_unit_nav || 100).toFixed(2)}</strong></span>
      </div>
    </article>

    <article class="kpi-card" data-tone="bench">
      <div class="kpi-header"><span>Total Portfolio Equity</span><span class="mono">${positions.length} holdings</span></div>
      <div class="kpi-figure">${fmtMoney(a.total_nav || 0, ccy)}</div>
      <div class="alloc-meter" aria-hidden="true">
        <span style="inline-size:${investedPct.toFixed(1)}%;background:var(--accent-primary)"></span>
        <span style="inline-size:${cashPct.toFixed(1)}%;background:var(--accent-benchmark)"></span>
      </div>
      <div class="kpi-foot">
        <span>Invested ${investedPct.toFixed(1)}%</span>
        <span>Cash ${cashPct.toFixed(1)}%</span>
      </div>
    </article>

    <article class="kpi-card" data-tone="${totalPnl >= 0 ? "pos" : "neg"}">
      <div class="kpi-header"><span>Open Unrealized P&amp;L</span><span class="mono">${winners}W / ${positions.length - winners}L</span></div>
      <div class="kpi-figure ${totalPnl >= 0 ? "pos" : "neg"}">${fmtSignedMoney(totalPnl, ccy)}</div>
      <div class="kpi-foot">
        <span>Free Cash: <strong class="mono">${fmtMoney(a.free_cash || 0, ccy)}</strong></span>
      </div>
    </article>

    <article class="kpi-card">
      <div class="kpi-header"><span>Risk &amp; Drawdown</span><span>${a.days_tracked || 1}d tracked</span></div>
      <div class="kpi-figure">${fmtSignedPct(a.bot_max_drawdown_pct || 0)} <span class="muted" style="font-size:0.85rem;font-weight:500;">Max DD</span></div>
      <div class="kpi-foot">
        <span>Sharpe: <strong class="mono">${a.bot_sharpe ?? "Pending (5d+)"}</strong></span>
        <span>Beta: <strong class="mono">${a.beta_vs_sp500 ?? "—"}</strong></span>
      </div>
    </article>

    <article class="kpi-card" data-tone="alpha">
      <div class="kpi-header"><span>Autonomous Intelligence</span><span class="badge" data-variant="approved">Active</span></div>
      <div class="kpi-figure">${approvedCount} <span style="font-size:0.9rem;font-weight:600;color:var(--text-secondary)">Approved</span> · ${watchingCount} <span style="font-size:0.9rem;font-weight:600;color:var(--text-secondary)">Watch</span></div>
      <div class="kpi-foot">
        <span>${alerts.length} price alerts · ${wakeups.length} wakeups</span>
        ${latestLlmRun ? `<span class="mono">$${Number(latestLlmRun.cost_usd || 0).toFixed(3)}</span>` : ""}
      </div>
    </article>
  `;

  // Overview Inception Banner + Latest Executive Briefing + Next Autonomous Action
  const inceptionEl = document.getElementById("inception-callout");
  if ((a.days_tracked || 1) < 3) {
    inceptionEl.hidden = false;
    inceptionEl.innerHTML = `
      <span><strong>Inception Baseline Anchored (${esc(a.inception_date || "Today")})</strong> — Both WarrenBOTfett and the cash-flow-matched S&amp;P 500 Total Return shadow portfolio launched at <code class="mono">100.00</code>. Daily closes build the divergence curve automatically.</span>
      <span class="badge" data-variant="info">Day ${a.days_tracked || 1}</span>
    `;
  } else {
    inceptionEl.hidden = true;
  }

  document.getElementById("latest-briefing").innerHTML = latestLlmRun
    ? `
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:0.5rem;margin-block-end:0.75rem;">
        <span style="display:inline-flex;align-items:center;gap:0.5rem;">
          <span class="badge" data-variant="info">${esc(latestLlmRun.run_mode)}</span>
          <span class="mono muted" style="font-size:0.8rem;">${esc(fmtTime(latestLlmRun.started_at))}</span>
        </span>
        <span class="mono muted" style="font-size:0.78rem;">${esc(latestLlmRun.model_used)} · ${((latestLlmRun.input_tokens + latestLlmRun.output_tokens) / 1000).toFixed(1)}k tok ($${Number(latestLlmRun.cost_usd || 0).toFixed(3)})</span>
      </div>
      <p class="prose-block">${esc(latestLlmRun.summary_markdown)}</p>
    `
    : `<p class="muted">No completed LLM decision cycle recorded yet.</p>`;

  document.getElementById("next-wakeup-box").innerHTML = nextWake
    ? `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;margin-block-end:0.55rem;">
        <span class="badge" data-variant="watching">${esc(nextWake.run_mode)} · P${esc(nextWake.priority)}</span>
        <span class="mono" style="font-size:0.82rem;font-weight:700;">${esc(fmtTime(nextWake.wake_at_utc))} (${esc(relativeCountdown(nextWake.wake_at_utc))})</span>
      </div>
      <p style="font-size:0.86rem;color:var(--text-secondary);margin-block-end:0.65rem;">${esc(nextWake.objective)}</p>
      <div style="display:flex;flex-wrap:wrap;gap:0.35rem;">
        ${(nextWake.context_tickers || []).map((t) => `<span class="badge mono">${esc(t)}</span>`).join("")}
      </div>
    `
    : `<p class="muted">No upcoming self-scheduled wakeups.</p>`;

  // Tab 2: Sortable Holdings Table & Orders
  const sortChevron = `<svg class="sort-icon" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M4 6l4 4 4-4" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  document.getElementById("holdings-thead").innerHTML = `
    <tr>
      <th scope="col" data-type="text"><button type="button" commandfor="holdings-table" command="--sort" aria-description="Sortable">Instrument ${sortChevron}</button></th>
      <th scope="col" data-type="text"><button type="button" commandfor="holdings-table" command="--sort" aria-description="Sortable">Bucket ${sortChevron}</button></th>
      <th scope="col" data-type="number" data-align="end"><button type="button" commandfor="holdings-table" command="--sort" aria-description="Sortable">Shares ${sortChevron}</button></th>
      <th scope="col" data-type="number" data-align="end"><button type="button" commandfor="holdings-table" command="--sort" aria-description="Sortable">Last Price ${sortChevron}</button></th>
      <th scope="col" data-type="number" data-align="end" aria-sort="descending"><button type="button" commandfor="holdings-table" command="--sort" aria-description="Sortable">Value (${esc(ccy)}) ${sortChevron}</button></th>
      <th scope="col" data-type="number" data-align="end"><button type="button" commandfor="holdings-table" command="--sort" aria-description="Sortable">Weight ${sortChevron}</button></th>
      <th scope="col" data-type="number" data-align="end"><button type="button" commandfor="holdings-table" command="--sort" aria-description="Sortable">Unrealized P&amp;L ${sortChevron}</button></th>
    </tr>
  `;

  document.getElementById("holdings-tbody").innerHTML = positions.length
    ? positions
        .map(
          (p) => `
        <tr>
          <th scope="row" data-value="${esc(p.short_name || p.ticker)}">
            <div style="display:flex;align-items:center;gap:0.55rem;">
              <span class="badge mono">${esc(p.short_name || p.ticker)}</span>
              <div>
                <div style="font-weight:700;">${esc(p.name || p.ticker)}</div>
                <div class="mono muted" style="font-size:0.74rem;">${esc(p.ticker)} · Avg ${Number(p.averagePrice || 0).toFixed(2)} ${esc(p.currency || ccy)}</div>
              </div>
            </div>
          </th>
          <td data-label="Bucket" data-value="${esc(p.category)}"><span class="badge" data-variant="${categoryVariant(p.category)}">${esc(p.category)}</span></td>
          <td data-label="Shares" data-align="end" class="mono" data-value="${Number(p.quantity || 0)}">${Number(p.quantity || 0).toFixed(p.quantity < 1 ? 4 : 2)}</td>
          <td data-label="Last Price" data-align="end" class="mono" data-value="${Number(p.currentPrice || 0)}">${Number(p.currentPrice || 0).toFixed(2)} ${esc(p.currency || ccy)}</td>
          <td data-label="Value (${esc(ccy)})" data-align="end" class="mono" data-value="${Number(p.market_value_ccy || 0)}"><strong>${fmtMoney(p.market_value_ccy, ccy)}</strong></td>
          <td data-label="Weight" data-align="end" class="mono" data-value="${Number(p.weight_pct || 0)}">
            <span class="weight-cell">
              <span>${Number(p.weight_pct || 0).toFixed(2)}%</span>
              <span class="weight-bar" aria-hidden="true"><i style="inline-size:${Math.min(100, (p.weight_pct || 0) * 4)}%"></i></span>
            </span>
          </td>
          <td data-label="Unrealized P&L" data-align="end" class="mono ${p.ppl >= 0 ? "pos" : "neg"}" data-value="${Number(p.ppl || 0)}">
            <strong>${fmtSignedMoney(p.ppl, ccy)}</strong>
            <div style="font-size:0.75rem;">(${fmtSignedPct(p.pnl_pct)})</div>
          </td>
        </tr>`
        )
        .join("")
    : `<tr><td colspan="7" class="muted">No open equity positions held.</td></tr>`;

  wireSortableTable("holdings-table", "table-sort-status");

  document.getElementById("orders-box").innerHTML = orders.length
    ? orders
        .map(
          (o) => `
        <div class="feed-item">
          <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:0.5rem;">
            <span><span class="badge" data-variant="${o.side === "BUY" ? "approved" : "invalidated"}">${esc(o.side)}</span> <strong class="mono">${esc(o.t212_ticker)}</strong> · qty ${esc(o.quantity)} (${esc(o.order_type)})</span>
            <span class="mono muted" style="font-size:0.8rem;">${esc(o.status)} · ${esc(fmtTime(o.created_at))}</span>
          </div>
          <p style="font-size:0.84rem;color:var(--text-secondary);margin-block-start:0.35rem;">${esc(o.reasoning)}</p>
        </div>`
        )
        .join("")
    : `<p class="muted" style="font-size:0.88rem;">Zero broker orders submitted by v2 yet — Sunday launch respected closed exchange hours; initial rebalancing is queued for Monday's <code class="mono">14:45 UTC</code> self-wakeup.</p>`;

  // Tab 3: Thesis Lab Cards + Filter + Deep-Dive Modal
  const renderTheses = (filterStatus = "ALL") => {
    const filtered =
      filterStatus === "ALL"
        ? theses
        : theses.filter((t) => t.status.toUpperCase() === filterStatus);

    document.getElementById("theses-grid").innerHTML = filtered
      .map((t) => {
        const upside =
          t.fair_value_estimate && t.entry_price_target
            ? (((t.fair_value_estimate / t.entry_price_target) - 1) * 100).toFixed(1)
            : null;
        const dots = Array.from({ length: 5 }, (_, i) =>
          `<span data-filled="${i < (t.conviction || 0)}"></span>`
        ).join("");
        const linkedAlert = alerts.find((al) => al.yf_symbol === t.yf_symbol);

        return `
          <article class="thesis-card" data-thesis-id="${t.id}">
            <div class="thesis-top">
              <div>
                <div style="display:flex;align-items:center;gap:0.5rem;">
                  <span class="ticker-symbol">${esc(t.yf_symbol)}</span>
                  <span class="badge" data-variant="${esc(t.status.toLowerCase())}">${esc(t.status)}</span>
                </div>
                <div class="muted" style="font-size:0.82rem;">${esc(t.company_name || t.t212_ticker)} · ${esc(t.sector)}</div>
              </div>
              <div style="text-align:end;">
                <div class="conviction-dots" aria-label="Conviction ${t.conviction} of 5">${dots}</div>
                <div class="mono muted" style="font-size:0.76rem;margin-block-start:0.2rem;">Target <strong>${Number(t.target_weight_pct || 0).toFixed(1)}%</strong> NAV</div>
              </div>
            </div>

            <dl class="val-strip">
              <div><dt>Entry Target</dt><dd>${t.entry_price_target ? `$${Number(t.entry_price_target).toFixed(0)}` : "Market"}</dd></div>
              <div><dt>Fair Value</dt><dd>${t.fair_value_estimate ? `$${Number(t.fair_value_estimate).toFixed(0)}` : "—"}</dd></div>
              <div><dt>Upside @ Entry</dt><dd class="${upside > 0 ? "pos" : ""}">${upside ? `+${upside}%` : `${t.time_horizon_months}m`}</dd></div>
            </dl>

            <div class="case-block"><strong>Bull:</strong> ${esc(t.bull_case)}</div>
            <div class="case-block"><strong>Bear:</strong> ${esc(t.bear_case)}</div>

            ${t.red_team_verdict ? `<div class="redteam-callout"><strong>Devil's Advocate:</strong> ${esc(t.red_team_verdict)}</div>` : ""}

            <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;margin-block-start:auto;padding-block-start:0.35rem;">
              ${linkedAlert ? `<span class="badge mono" data-variant="armed">Alert ${esc(linkedAlert.operator)} $${esc(linkedAlert.threshold)}</span>` : `<span class="muted" style="font-size:0.76rem;">Horizon: ${t.time_horizon_months}m</span>`}
              <button type="button" class="btn-icon thesis-inspect-btn" data-id="${t.id}">Inspect Thesis →</button>
            </div>
          </article>
        `;
      })
      .join("");

    for (const btn of document.querySelectorAll(".thesis-inspect-btn")) {
      btn.addEventListener("click", () => {
        const t = theses.find((item) => String(item.id) === btn.dataset.id);
        if (!t) return;
        openModal(
          `${t.yf_symbol} — ${t.company_name || t.t212_ticker} (${t.status})`,
          `
            <div style="display:flex;flex-wrap:wrap;gap:0.5rem;">
              <span class="badge" data-variant="${esc(t.status.toLowerCase())}">${esc(t.status)}</span>
              <span class="badge">Conviction ${esc(t.conviction)}/5</span>
              <span class="badge mono">Target Weight: ${Number(t.target_weight_pct).toFixed(1)}% NAV</span>
              <span class="badge mono">Fair Value: ${t.fair_value_estimate ? `$${t.fair_value_estimate}` : "—"}</span>
              ${t.entry_price_target ? `<span class="badge mono">Entry Target: $${t.entry_price_target}</span>` : ""}
            </div>
            <div><h3 style="font-size:0.92rem;margin-block-end:0.3rem;">Bull Case</h3><p class="prose-block">${esc(t.bull_case)}</p></div>
            <div><h3 style="font-size:0.92rem;margin-block-end:0.3rem;">Bear Case</h3><p class="prose-block">${esc(t.bear_case)}</p></div>
            ${t.red_team_verdict ? `<div class="redteam-callout"><strong>Red-Team Critique:</strong> ${esc(t.red_team_verdict)}</div>` : ""}
            <div>
              <h3 style="font-size:0.92rem;margin-block-end:0.3rem;">Falsifiable Invalidation Rules</h3>
              <p class="prose-block" style="color:var(--color-neg);">${esc(t.invalidation_rules)}</p>
            </div>
            ${(t.catalysts || []).length ? `<div><h3 style="font-size:0.92rem;margin-block-end:0.3rem;">Key Catalysts</h3><ul class="checklist">${t.catalysts.map((c) => `<li><span>◆</span><span>${esc(c)}</span></li>`).join("")}</ul></div>` : ""}
          `
        );
      });
    }
  };

  const filterStatuses = ["ALL", "APPROVED", "WATCHING", "INVALIDATED"];
  document.getElementById("thesis-filters").innerHTML = filterStatuses
    .map((st, idx) => {
      const cnt = st === "ALL" ? theses.length : theses.filter((t) => t.status === st).length;
      return `<button type="button" class="pill-btn" data-filter="${st}" aria-pressed="${idx === 0}">${st === "ALL" ? "All" : st[0] + st.slice(1).toLowerCase()} (${cnt})</button>`;
    })
    .join("");
  for (const fb of document.querySelectorAll("#thesis-filters .pill-btn")) {
    fb.addEventListener("click", () => {
      for (const b of document.querySelectorAll("#thesis-filters .pill-btn")) {
        b.setAttribute("aria-pressed", String(b === fb));
      }
      renderTheses(fb.dataset.filter);
    });
  }
  renderTheses("ALL");

  // Tab 4: Strategic Mandate & Research Backlog
  const sp = data.strategic_plan;
  document.getElementById("strategy-mandate").innerHTML = sp
    ? `
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:0.5rem;margin-block-end:0.75rem;">
        <span class="badge" data-variant="info">${esc(sp.period_label)}</span>
        <span class="mono muted" style="font-size:0.8rem;">Target Cash Buffer: ${Number(sp.target_cash_buffer_pct).toFixed(1)}%</span>
      </div>
      <p class="prose-block" style="margin-block-end:0.95rem;"><strong>Macro Regime Assessment:</strong> ${esc(sp.macro_regime_view)}</p>
      <h3 style="font-size:0.88rem;color:var(--text-muted);margin-block-end:0.2rem;">Sector &amp; Factor Tilts</h3>
      <div class="tilt-grid">
        ${Object.entries(sp.sector_tilts || {})
          .map(
            ([sec, stance]) => `
            <div class="tilt-item">
              <div style="font-weight:700;font-size:0.84rem;">${esc(sec.replaceAll("_", " "))}</div>
              <div style="font-size:0.8rem;color:var(--text-secondary);margin-block-start:0.2rem;">${esc(stance)}</div>
            </div>`
          )
          .join("")}
      </div>
      <div style="margin-block-start:1rem;padding:0.85rem 1rem;border-radius:var(--radius-sm);background:var(--bg-elevated);">
        <div style="font-weight:700;font-size:0.84rem;margin-block-end:0.35rem;">Active Portfolio Rules</div>
        <p class="prose-block" style="font-size:0.84rem;">${esc(sp.active_rules_summary)}</p>
      </div>
    `
    : `<p class="muted">No strategic plan active.</p>`;

  document.getElementById("research-backlog").innerHTML = tasks
    .map(
      (t) => `
      <div class="feed-item">
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:0.5rem;">
          <div style="display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap;">
            <span class="badge" data-variant="${esc(t.status.toLowerCase())}">${esc(t.status)}</span>
            <span class="badge mono">P${esc(t.priority)} · ${esc(t.category)}</span>
            <strong>${esc(t.title)}</strong>
          </div>
          <div style="display:flex;gap:0.3rem;flex-wrap:wrap;">
            ${(t.related_tickers || []).slice(0, 6).map((tk) => `<span class="badge mono">${esc(tk)}</span>`).join("")}
          </div>
        </div>
        ${(t.checklist || []).length ? `<ul class="checklist">${t.checklist.map((step) => `<li><span>${t.status === "DONE" ? "✓" : "○"}</span><span>${esc(step)}</span></li>`).join("")}</ul>` : ""}
        ${t.findings_markdown ? `<div style="margin-block-start:0.6rem;padding:0.65rem 0.8rem;border-radius:var(--radius-sm);background:var(--bg-elevated);font-size:0.83rem;color:var(--text-secondary);"><strong>Findings:</strong> ${esc(t.findings_markdown)}</div>` : ""}
      </div>`
    )
    .join("");

  // Tab 5: Wakeups, Alerts, Searchable Memories & Run History
  document.getElementById("wakeups-feed").innerHTML = [
    ...wakeups.map(
      (w) => `
      <div class="feed-item">
        <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:0.4rem;">
          <span><span class="badge" data-variant="info">${esc(w.run_mode)}</span> <strong class="mono">${esc(fmtTime(w.wake_at_utc))}</strong></span>
          <span class="badge mono" data-variant="watching">${esc(relativeCountdown(w.wake_at_utc))}</span>
        </div>
        <p style="font-size:0.84rem;color:var(--text-secondary);margin-block-start:0.4rem;">${esc(w.objective)}</p>
      </div>`
    ),
    ...alerts.map(
      (al) => `
      <div class="feed-item">
        <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:0.4rem;">
          <span><span class="badge" data-variant="armed">ZERO-TOKEN ALERT</span> <strong class="mono">${esc(al.yf_symbol)} ${esc(al.metric)} ${esc(al.operator)} $${esc(al.threshold)}</strong></span>
          <span class="mono muted" style="font-size:0.76rem;">Exp ${esc(String(al.expires_at_utc).slice(0, 10))}</span>
        </div>
        <p style="font-size:0.84rem;color:var(--text-secondary);margin-block-start:0.35rem;">${esc(al.objective)}</p>
      </div>`
    ),
  ].join("") || `<p class="muted">No active wakeups or conditional alerts.</p>`;

  const drawMemories = (q = "") => {
    const term = q.trim().toLowerCase();
    const list = term
      ? memories.filter((m) =>
          `${m.title} ${m.summary} ${m.related_tickers} ${m.memory_type}`.toLowerCase().includes(term)
        )
      : memories;
    document.getElementById("memories-feed").innerHTML = list
      .map(
        (m) => `
        <div class="feed-item">
          <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:0.4rem;">
            <span style="display:inline-flex;align-items:center;gap:0.45rem;flex-wrap:wrap;">
              <span class="badge" data-variant="info">${esc(m.memory_type)}</span>
              <strong>${esc(m.title)}</strong>
            </span>
            <span class="mono muted" style="font-size:0.76rem;">${esc(String(m.created_at).slice(0, 10))} · ${esc(m.related_tickers || "PORTFOLIO")}</span>
          </div>
          <p class="prose-block" style="font-size:0.84rem;margin-block-start:0.4rem;">${esc(m.summary)}</p>
        </div>`
      )
      .join("") || `<p class="muted">No matching episodic memories.</p>`;
  };
  drawMemories();
  document.getElementById("memory-search")?.addEventListener("input", (e) => drawMemories(e.target.value));

  document.getElementById("runs-feed").innerHTML = runs
    .filter((r) => r.status === "COMPLETED" || r.summary_markdown)
    .map(
      (r) => `
      <div class="feed-item">
        <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:0.5rem;">
          <span style="display:inline-flex;align-items:center;gap:0.45rem;">
            <span class="badge" data-variant="${esc(r.status.toLowerCase())}">${esc(r.status)}</span>
            <span class="badge">${esc(r.run_mode)}</span>
            <span class="mono muted" style="font-size:0.8rem;">#${r.id} · ${esc(r.trigger_source)}</span>
          </span>
          <span class="mono muted" style="font-size:0.78rem;">${esc(fmtTime(r.started_at))} · ${((r.input_tokens + r.output_tokens) / 1000).toFixed(1)}k tok · $${Number(r.cost_usd || 0).toFixed(4)}</span>
        </div>
        ${r.summary_markdown ? `<p class="prose-block" style="font-size:0.84rem;margin-block-start:0.4rem;">${esc(r.summary_markdown)}</p>` : ""}
      </div>`
    )
    .join("");

  renderCharts(data);
}

async function boot() {
  initThemeToggle();
  initTabs();
  initModalDialog();
  const resp = await fetch("./data/dashboard.json", { cache: "no-store" });
  dashboardState = await resp.json();
  renderDashboard(dashboardState);
}

boot().catch((err) => {
  console.error("Failed to initialize WarrenBOTfett dashboard:", err);
});
