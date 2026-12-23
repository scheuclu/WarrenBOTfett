import s from "./fold.module.css";

type Props = { title: string; mark: React.ReactNode; aside: string; children: React.ReactNode };

/** A row that opens in place. */
export function Fold({ title, mark, aside, children }: Props) {
  return (
    <details className={s.fold}>
      <summary>
        {mark}
        <span className={s.title}>{title}</span>
        <span className={s.aside}>{aside}</span>
      </summary>
      <div className={s.inside}>{children}</div>
    </details>
  );
}
