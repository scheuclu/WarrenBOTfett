import type { MetadataRoute } from "next";
import { isSession, slug } from "@/lib/bot";
import { getDashboard } from "@/lib/data";
import { siteUrl } from "@/lib/site";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const { generated_at_utc, theses, recent_runs } = await getDashboard();
  return [
    ...["", "/theses", "/activity", "/plan", "/privacy"].map((path) => ({
      url: `${siteUrl}${path}`,
      lastModified: generated_at_utc,
    })),
    ...theses.map((thesis) => ({
      url: `${siteUrl}/theses/${slug(thesis.yf_symbol)}`,
      lastModified: thesis.updated_at,
    })),
    ...recent_runs.filter(isSession).map((run) => ({
      url: `${siteUrl}/runs/${run.id}`,
      lastModified: run.finished_at ?? run.started_at,
    })),
  ];
}
