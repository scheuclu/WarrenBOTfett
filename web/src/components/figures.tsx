import s from "./figures.module.css";

export type Figure = { label: string; value: React.ReactNode };

/** A strip of numbers, meant to run along the edge of a panel. */
export function Figures({ items }: { items: Figure[] }) {
  return (
    <dl className={s.figures}>
      {items.map(({ label, value }) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
