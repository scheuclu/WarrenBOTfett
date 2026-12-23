import s from "./digits.module.css";

/** Digits that roll to their new value. The real text stays in the DOM for copy and screen readers. */
export function Digits({ value }: { value: string }) {
  const characters = [...value];
  return (
    <span className={s.digits}>
      {characters.map((character, i) => {
        const fromRight = characters.length - i;
        return /\d/.test(character) ? (
          <span key={fromRight} className={s.slot} style={{ "--d": character } as React.CSSProperties}>
            {character}
          </span>
        ) : (
          <span key={`c${fromRight}`}>{character}</span>
        );
      })}
    </span>
  );
}
