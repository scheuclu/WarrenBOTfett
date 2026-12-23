import s from "./conviction.module.css";

export function Conviction({ value }: { value: number }) {
  return (
    <span className={s.meter} role="img" aria-label={`${value} of 5`}>
      {[1, 2, 3, 4, 5].map((step) => (
        <i key={step} data-on={step <= value} />
      ))}
    </span>
  );
}
