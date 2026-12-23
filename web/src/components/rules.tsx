import { Marked } from "./marked";
import s from "./rules.module.css";

export function Rules({ items }: { items: { text: string; aside?: string }[] }) {
  return (
    <ol className={`panel ${s.rules}`}>
      {items.map(({ text, aside }) => (
        <li key={text}>
          <p>
            <Marked>{text}</Marked>
          </p>
          {aside ? <p className={s.aside}>{aside}</p> : null}
        </li>
      ))}
    </ol>
  );
}
