/** Late marks carry their label on the left, so that it stays on the timeline. */
export const hangsLeft = (at: number) => at > 0.9;

// The room a mark takes on the narrowest timeline that shows labels, as parts of a day.
const DOT = 0.03;
const LABEL = 0.12;

/**
 * A row for each mark on a day's timeline, given where it falls in the day
 * (0 to 1). Marks too close to sit side by side go below one another.
 */
export function lanes(marks: number[]): number[] {
  const rows: number[] = new Array(marks.length).fill(0);
  const ends: number[] = [];
  const inOrder = marks.map((_, i) => i).toSorted((a, b) => marks[a] - marks[b]);
  for (const i of inOrder) {
    const [before, after] = hangsLeft(marks[i]) ? [LABEL, DOT] : [DOT, LABEL];
    const free = ends.findIndex((end) => end <= marks[i] - before);
    rows[i] = free === -1 ? ends.length : free;
    ends[rows[i]] = marks[i] + after;
  }
  return rows;
}
