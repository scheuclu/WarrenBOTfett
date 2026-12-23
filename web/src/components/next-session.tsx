import type { Planned } from "@/lib/next";
import { humanize } from "@/lib/text";
import { Glyph } from "./glyph";
import s from "./next-session.module.css";

/** What the bot does next. Dashed, because it has not happened. */
export function NextSession({ session, title, when }: { session: Planned; title: React.ReactNode; when?: string }) {
  return (
    <article className={s.card}>
      <Glyph kind="wake" />
      <div>
        <h3>{title}</h3>
        {when ? <p className={s.when}>{when}</p> : null}
        <p className={s.task}>{humanize(session.objective)}</p>
      </div>
    </article>
  );
}
