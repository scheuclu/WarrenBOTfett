import { readFile } from "node:fs/promises";
import path from "node:path";

import type { DashboardBundle } from "./types";

const DEFAULT_RAW_URL =
  "https://raw.githubusercontent.com/scheuclu/WarrenBOTfett/main/dashboard/data/dashboard.json";

async function loadLocalFallback(): Promise<DashboardBundle | null> {
  const candidates = [
    path.resolve(process.cwd(), "..", "dashboard", "data", "dashboard.json"),
    path.resolve(process.cwd(), "dashboard", "data", "dashboard.json"),
  ];
  for (const filePath of candidates) {
    try {
      const raw = await readFile(filePath, "utf-8");
      return JSON.parse(raw) as DashboardBundle;
    } catch {
      // Try next candidate
    }
  }
  return null;
}

export async function getDashboardData(): Promise<{
  data: DashboardBundle;
  source: "remote" | "local";
}> {
  const remoteUrl = process.env.DASHBOARD_DATA_URL || DEFAULT_RAW_URL;
  const preferLocal =
    process.env.NODE_ENV === "development" && !process.env.DASHBOARD_DATA_URL;

  if (preferLocal) {
    const local = await loadLocalFallback();
    if (local) return { data: local, source: "local" };
  }

  try {
    const res = await fetch(remoteUrl, {
      next: { revalidate: 60 },
      headers: { Accept: "application/json" },
    });
    if (res.ok) {
      const parsed = (await res.json()) as DashboardBundle;
      return { data: parsed, source: "remote" };
    }
  } catch {
    // Fall back to local repo snapshot if offline or in sandboxed build
  }

  const local = await loadLocalFallback();
  if (local) return { data: local, source: "local" };

  throw new Error("Unable to load WarrenBOTfett dashboard.json from GitHub or local workspace.");
}
