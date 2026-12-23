import assert from "node:assert/strict";
import { test } from "node:test";
import { checklist, exitPrice, gauges, lean, ruling, tripwires, upcoming, vitals } from "./notes.ts";

test("rules split into conditions, but not inside a date or a side remark", () => {
  assert.deepEqual(
    tripwires("Invalidate if after Jan 12, 2027 it cuts guidance below $22, margin stays below 5%, or if shares close below $315."),
    ["After Jan 12, 2027 it cuts guidance below $22", "Margin stays below 5%", "Shares close below $315"],
  );
  assert.deepEqual(tripwires("Exit if growth, the main driver, turns negative."), ["Growth, the main driver, turns negative"]);
});

test("the exit price is a share price, not guidance or cash flow", () => {
  const rules = "cuts EPS guidance below $22.00, FCF drops below $15.0B, or shares close decisively below $315.00";
  assert.equal(exitPrice(rules, 348), 315);
  assert.equal(exitPrice("a weekly close below 200-DMA ($448.46)", 458), 448.46);
  assert.equal(exitPrice("TTM FCF falls below $6.5B", 60), null);
  assert.equal(exitPrice("stock closes below $40 billion in value", 458), null);
});

test("ratios are quoted as written, first text first", () => {
  assert.deepEqual(vitals("19.1x forward P/E, +18.8% YoY revenue growth", "revenue growth is -0.4% YoY, 44.1% op margins"), [
    { label: "Forward P/E", value: "19.1x" },
    { label: "Revenue growth", value: "+18.8%" },
    { label: "Operating margin", value: "44.1%" },
  ]);
});

test("a catalyst gives up its date and keeps the rest", () => {
  assert.deepEqual(upcoming("Q2 earnings (2027-01-27 after close): cloud growth"), {
    date: "2027-01-27",
    title: "Q2 earnings",
    detail: "Cloud growth",
  });
  assert.deepEqual(upcoming("Q4 earnings on 2027-02-03 (cash flow clarity)"), {
    date: "2027-02-03",
    title: "Q4 earnings",
    detail: "Cash flow clarity",
  });
  assert.deepEqual(upcoming("Pullback toward the average (~$419) for safety"), {
    date: null,
    title: "Pullback toward the average (~$419) for safety",
    detail: "",
  });
});

test("the second opinion opens with its decision", () => {
  assert.deepEqual(ruling("APPROVED ON PULLBACK (strip out the marks)"), {
    title: "Approved",
    text: "On pullback (strip out the marks)",
  });
  assert.deepEqual(ruling("CAUTION_REDUCE_SIZE (max 2.0%): Wait."), { title: "Keep it small", text: "Max 2.0%. Wait." });
  assert.equal(ruling("Something new").title, "Second opinion");
});

test("checklist marks count, and a finished task is finished throughout", () => {
  assert.deepEqual(checklist(["[DONE] audit it", "[TODO] check it", "read it"], false), [
    { text: "Audit it", done: true },
    { text: "Check it", done: false },
    { text: "Read it", done: false },
  ]);
  assert.ok(checklist(["[TODO] check it"], true)[0].done);
});

test("sector notes land on a scale, or nowhere", () => {
  assert.equal(lean("Selective Overweight on pullback"), 1);
  assert.equal(lean("Neutral/Selective"), 0);
  assert.equal(lean("Strong underweight"), -2);
  assert.equal(lean("Watch closely"), null);
});

test("market readings come out of the prose", () => {
  assert.deepEqual(gauges("Bear: SPY $727.39 (-0.57% vs 200-DMA), VIX 17.39, US 10Y yield 4.98%, US 3M 4.29%"), [
    { label: "S&P 500 (SPY)", value: "$727.39", note: "\u22120.57% vs 200-DMA" },
    { label: "Volatility (VIX)", value: "17.39", note: undefined },
    { label: "US 10-year yield", value: "4.98%", note: undefined },
    { label: "US 3-month yield", value: "4.29%", note: undefined },
  ]);
});
