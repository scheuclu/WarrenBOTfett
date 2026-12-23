import { NextResponse } from "next/server";

import { getDashboardData } from "@/lib/data";

export const revalidate = 60;

export async function GET() {
  try {
    const { data } = await getDashboardData();
    return NextResponse.json(data, {
      headers: {
        "Cache-Control": "public, s-maxage=60, stale-while-revalidate=300",
      },
    });
  } catch (err) {
    return NextResponse.json(
      { error: err instanceof Error ? err.message : "Failed to load dashboard telemetry" },
      { status: 500 }
    );
  }
}
