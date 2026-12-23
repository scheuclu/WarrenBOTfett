import { dayNumber, monthOf } from "@/lib/format";
import s from "./dated.module.css";

/** A calendar leaf beside whatever is due that day. Without a date the leaf stays blank. */
export function Dated({ date, children }: { date: string | null; children: React.ReactNode }) {
  return (
    <li className={s.item}>
      {date ? (
        <time dateTime={date} className={s.leaf}>
          <span>{monthOf(date)}</span>
          {dayNumber(date)}
        </time>
      ) : (
        <span className={s.leaf} data-open="true" role="img" aria-label="No date yet">
          ?
        </span>
      )}
      <div className={s.what}>{children}</div>
    </li>
  );
}
