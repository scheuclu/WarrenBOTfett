import { ImageResponse } from "next/og";

import { getDashboardData } from "@/lib/data";
import { formatCurrency, formatModelDisplay, formatNumber, formatSignedPct } from "@/lib/format";

export const alt = "WarrenBOTfett — Autonomous Equity Investor vs. S&P 500";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";
export const revalidate = 300;

export default async function OpenGraphImage() {
  const { data } = await getDashboardData();
  const a = data.analytics;
  const alphaPos = a.cumulative_alpha_pct >= 0;

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          backgroundColor: "#090a0c",
          color: "#f3f4f2",
          padding: "56px 64px",
          fontFamily: "system-ui, -apple-system, sans-serif",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", flexDirection: "column" }}>
            <div style={{ fontSize: 44, fontWeight: 700, letterSpacing: "-0.02em" }}>
              WarrenBOTfett
            </div>
            <div style={{ fontSize: 20, color: "#9ca3af", marginTop: 6 }}>
              Autonomous Equity Investor · Benchmarked vs. S&amp;P 500 Total Return
            </div>
          </div>
          <div
            style={{
              display: "flex",
              fontSize: 16,
              color: "#34d399",
              border: "1px solid rgba(52, 211, 153, 0.35)",
              backgroundColor: "rgba(16, 185, 129, 0.12)",
              padding: "8px 18px",
              borderRadius: 999,
            }}
          >
            {`${formatModelDisplay(data.primary_model)} · LIVE TELEMETRY`}
          </div>
        </div>

        <div style={{ display: "flex", gap: 28 }}>
          <div
            style={{
              flex: 1,
              display: "flex",
              flexDirection: "column",
              backgroundColor: "#111317",
              border: "1px solid #232732",
              borderRadius: 18,
              padding: "28px 32px",
            }}
          >
            <div style={{ display: "flex", fontSize: 16, color: "#9ca3af", textTransform: "uppercase" }}>
              Cumulative Net Alpha
            </div>
            <div
              style={{
                display: "flex",
                fontSize: 64,
                fontWeight: 700,
                marginTop: 12,
                color: alphaPos ? "#34d399" : "#f87171",
              }}
            >
              {formatSignedPct(a.cumulative_alpha_pct)}
            </div>
            <div style={{ display: "flex", fontSize: 18, color: "#9ca3af", marginTop: 10 }}>
              {`Unit NAV ${formatNumber(a.bot_unit_nav, 2)} vs. S&P 500 ${formatNumber(a.sp500_unit_nav, 2)}`}
            </div>
          </div>

          <div
            style={{
              flex: 1,
              display: "flex",
              flexDirection: "column",
              backgroundColor: "#111317",
              border: "1px solid #232732",
              borderRadius: 18,
              padding: "28px 32px",
            }}
          >
            <div style={{ display: "flex", fontSize: 16, color: "#9ca3af", textTransform: "uppercase" }}>
              Total Account NAV
            </div>
            <div style={{ display: "flex", fontSize: 58, fontWeight: 700, marginTop: 12 }}>
              {formatCurrency(a.total_nav, a.account_ccy)}
            </div>
            <div style={{ display: "flex", fontSize: 18, color: "#9ca3af", marginTop: 14 }}>
              {`${data.latest_positions.length} open positions · ${data.theses.length} living theses`}
            </div>
          </div>
        </div>

        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            fontSize: 16,
            color: "#6b7280",
            borderTop: "1px solid #1f242e",
            paddingTop: 20,
          }}
        >
          <span>github.com/scheuclu/WarrenBOTfett</span>
          <span>{`Inception ${a.inception_date ?? "2026-12-20"} · Net of FX Friction`}</span>
        </div>
      </div>
    ),
    { ...size }
  );
}
