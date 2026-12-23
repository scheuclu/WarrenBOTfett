import type { ReactNode } from "react";

function renderCodeSegments(text: string, keyPrefix: string): ReactNode[] {
  return text.split(/(`[^`]+`)/g).map((seg, i) => {
    if (seg.startsWith("`") && seg.endsWith("`")) {
      return (
        <code
          key={`${keyPrefix}-c-${i}`}
          className="rounded bg-[var(--bg-subtle)] px-1 py-0.5 font-mono text-[0.9em] text-[var(--text-primary)]"
        >
          {seg.slice(1, -1)}
        </code>
      );
    }
    return <span key={`${keyPrefix}-t-${i}`}>{seg}</span>;
  });
}

export function RichInlineText({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return (
    <>
      {parts.map((part, idx) => {
        if (part.startsWith("**") && part.endsWith("**")) {
          return (
            <strong key={idx} className="font-semibold text-[var(--text-primary)]">
              {renderCodeSegments(part.slice(2, -2), `b-${idx}`)}
            </strong>
          );
        }
        return <span key={idx}>{renderCodeSegments(part, `p-${idx}`)}</span>;
      })}
    </>
  );
}
