import type { Run } from "./schema";

export type Video = {
  id: string;
  title: string;
  summary: string;
  published: string;
  /** The session it links to. */
  session: number;
};

const CHANNEL_ID = "UCD8lBT0cbc3QZUVgs-kl7Ig";
export const CHANNEL_URL = "https://www.youtube.com/@WarrenBOTfett";
export const FEED_URL = `https://www.youtube.com/feeds/videos.xml?channel_id=${CHANNEL_ID}`;

const ENTITIES: Record<string, string> = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'" };

function decode(text: string): string {
  return text.replace(/&(?:#(\d+)|#x([\da-f]+)|(\w+));/gi, (whole, decimal, hex, name) => {
    if (name) return ENTITIES[name] ?? whole;
    return String.fromCodePoint(decimal ? Number(decimal) : Number.parseInt(hex, 16));
  });
}

/** The bot's videos in the channel's public feed, newest first. A video without a link to a session is not one of them. */
export function readFeed(xml: string): Video[] {
  if (!xml.includes("<feed")) throw new Error("This is not a video feed");
  return xml
    .split("<entry>")
    .slice(1)
    .flatMap((entry) => {
      const read = (tag: string) => decode(entry.match(new RegExp(`<${tag}>([^<]*)</${tag}>`))?.[1] ?? "").trim();
      const about = read("media:description");
      const session = about.match(/\/runs\/(\d+)/)?.[1];
      const video = { id: read("yt:videoId"), title: read("title"), published: read("published") };
      if (!session || !/^[\w-]+$/.test(video.id) || !video.title || Number.isNaN(Date.parse(video.published))) return [];
      return [{ ...video, summary: about.split("\n")[0], session: Number(session) }];
    })
    .toSorted((a, b) => Date.parse(b.published) - Date.parse(a.published));
}

/** A video tells a whole day, so every session of that day gets it. */
export function videoAbout(run: Run, videos: Video[], runs: Run[]): Video | undefined {
  const date = run.started_at.slice(0, 10);
  const sameDay = new Set(runs.filter((other) => other.started_at.slice(0, 10) === date).map((other) => other.id));
  return videos.find((video) => sameDay.has(video.session));
}
