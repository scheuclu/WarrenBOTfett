// "$448.46", "+$55B", "≤3.5-4.0%", "19.1x"
const AMOUNT =
  /([≤≥<>~+\u2212]{0,2}\$\d[\d,]*(?:\.\d+)?[BMk]?(?:-\$?\d[\d,]*(?:\.\d+)?[BMk]?)?|[≤≥<>~+\u2212]{0,2}\d[\d,]*(?:\.\d+)?(?:-\d[\d,]*(?:\.\d+)?)?(?:%|x\b))/g;

/** A sentence with its amounts in bold, so a rule can be read at a glance. */
export function Marked({ children }: { children: string }) {
  // Splitting on a captured group puts every match at an odd index.
  return children.split(AMOUNT).map((part, i) => (i % 2 === 1 ? <b key={`${i}${part}`}>{part}</b> : part));
}
