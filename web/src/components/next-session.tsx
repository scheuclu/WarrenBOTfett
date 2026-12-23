import type { Wakeup } from "@/lib/schema";
import { humanize } from "@/lib/text";
import { Glyph } from "./glyph";
import s from "./next-session.module.css";

/** What the bot has told itself to do next. Dashed, because it has not happened. */
export function NextSession({ wakeup, title, when }: { wakeup: Wakeup; title: React.ReactNode; when?: string }) {
  return (
    <article className={s.card}>
      <Glyph kind="wake" />
      <div>
        <h3>{title}</h3>
        {when ? <p className={s.when}>{when}</p> : null}
        <p className={s.task}>{humanize(wakeup.objective)}</p>
      </div>
    </article>
  );
}
