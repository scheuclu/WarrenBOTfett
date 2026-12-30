import Link from "next/link";
import { day } from "@/lib/format";
import type { Run } from "@/lib/schema";
import { CHANNEL_URL, type Video } from "@/lib/videos";
import s from "./episode.module.css";
import { Player } from "./player";

/** One of the bot's videos. Pass the session to link to it. */
export function Episode({ video, session }: { video: Video; session?: Run }) {
  return (
    <article className={`panel ${s.episode}`}>
      <Player id={video.id} title={video.title} date={day(session?.started_at ?? video.published)} />
      <div className={s.words}>
        <h3>{video.title}</h3>
        <p className={s.summary}>{video.summary}</p>
        <p className={s.links}>
          {session ? (
            <Link href={`/runs/${session.id}`} prefetch>
              Read the whole session
            </Link>
          ) : null}
          <a href={CHANNEL_URL}>All videos on YouTube</a>
        </p>
      </div>
    </article>
  );
}
