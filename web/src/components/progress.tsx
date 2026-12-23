import s from "./progress.module.css";

/** A ring that fills as a task gets done, and turns into a tick at the end. */
export function Progress({ done, total }: { done: number; total: number }) {
  const complete = total > 0 && done >= total;
  return (
    <svg className={s.ring} viewBox="0 0 28 28" data-complete={complete} aria-hidden="true">
      <circle cx="14" cy="14" r="12" />
      {complete ? (
        <path d="M8.75 14.4l3.6 3.6 6.9-7.4" />
      ) : (
        <circle cx="14" cy="14" r="12" className={s.done} pathLength={1} strokeDasharray={`${total ? done / total : 0} 1`} />
      )}
    </svg>
  );
}
