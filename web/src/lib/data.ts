import "server-only";
import { readFile } from "node:fs/promises";
import { cacheLife } from "next/cache";
import { connection } from "next/server";
import { cache } from "react";
import { nextSession, type Planned } from "./next";
import { type Dashboard, dashboardSchema } from "./schema";
import { FEED_URL, readFeed, type Video } from "./videos";

const DASHBOARD_URL =
  "https://raw.githubusercontent.com/scheuclu/WarrenBOTfett/main/dashboard/data/dashboard.json";

async function load(): Promise<unknown> {
  const file = process.env.DASHBOARD_FILE;
  if (file) {
    return JSON.parse(await readFile(/* turbopackIgnore: true */ file, "utf8"));
  }
  const response = await fetch(DASHBOARD_URL);
  if (!response.ok) {
    throw new Error(`Could not load the bot's data: HTTP ${response.status}`);
  }
  return response.json();
}

/**
 * The bot commits this file to `main` after every run, so the site only has to
 * re-read it. If GitHub is down or the file is malformed this throws, and
 * visitors keep getting the last good page until the next attempt succeeds.
 */
export async function getDashboard(): Promise<Dashboard> {
  "use cache";
  // Below 300, `stale` would also keep pages out of the prefetched shell.
  cacheLife({ stale: 300, revalidate: 300, expire: 60 * 60 * 24 * 30 });
  return dashboardSchema.parse(await load());
}

/** YouTube's feed fails now and then, so a page never depends on it: without an answer it has no video for a while. */
export async function getVideos(): Promise<Video[]> {
  "use cache";
  cacheLife({ stale: 300, revalidate: 300, expire: 60 * 60 * 24 * 30 });
  const file = process.env.VIDEOS_FILE;
  if (file) return readFeed(await readFile(/* turbopackIgnore: true */ file, "utf8"));
  for (let attempt = 1; ; attempt++) {
    try {
      const response = await fetch(FEED_URL, { signal: AbortSignal.timeout(4000) });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return readFeed(await response.text());
    } catch (error) {
      if (attempt < 3) continue;
      console.error("Could not load the list of videos", error);
      return [];
    }
  }
}

/** Depends on the time as well as the data, so it is worked out afresh as often. */
export async function getNextSession(): Promise<Planned | undefined> {
  "use cache";
  cacheLife({ stale: 300, revalidate: 300, expire: 60 * 60 * 24 * 30 });
  return nextSession(await getDashboard(), Date.now());
}

/** Once per request, shared by the page and its metadata. */
const readNow = cache(async (): Promise<Dashboard> => dashboardSchema.parse(await load()));

/**
 * For pages about one thing. A page's cached copy of the data can predate a
 * thesis or session that a link already points to, so look again before
 * concluding that it does not exist.
 */
export async function getDashboardWith(has: (data: Dashboard) => boolean): Promise<Dashboard> {
  const data = await getDashboard();
  if (has(data)) return data;
  await connection(); // Only ever at request time, so a miss is never baked into a page.
  try {
    return await readNow();
  } catch (error) {
    console.error("Could not re-check the bot's data", error);
    return data;
  }
}
