/**
 * Every company gets its own engraved seal, like the rosettes on old share
 * certificates. The pattern comes from the ticker; the number of woven rings
 * is the bot's conviction out of five.
 */
export const RINGS = 5;

export type Ring = {
  inner: number;
  outer: number;
  petals: number;
  swell: number;
  phase: number;
  woven: boolean;
};

function hash(text: string): number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export function rings(symbol: string, conviction: number): Ring[] {
  const seed = hash(symbol);
  const pick = (shift: number, choices: number[]) => choices[(seed >>> shift) % choices.length];
  const petals = pick(0, [4, 5, 6, 7, 8, 9]);
  const growth = pick(3, [3, 4, 5, 7]);
  const swell = pick(6, [2, 3, 4, 5, 6, 8]);
  const reach = pick(10, [0.17, 0.2, 0.235]);
  const twist = pick(14, [0, 0.55, 1.1, 1.7]);
  const start = 0.3;
  const step = (1 - reach / 2 - (start + reach / 2)) / (RINGS - 1);
  return Array.from({ length: RINGS }, (_, i) => {
    const middle = start + reach / 2 + i * step;
    return {
      inner: middle - reach / 2,
      outer: middle + reach / 2,
      petals: petals + i * growth,
      swell,
      phase: i * twist + (seed % 7),
      woven: i < conviction,
    };
  });
}

/** Radius (0..1) of one strand of a ring at an angle. */
export function strand(ring: Ring, angle: number, offset: number, phase: number): number {
  const middle = (ring.inner + ring.outer) / 2;
  const reach = (ring.outer - ring.inner) / 2;
  const envelope = 0.7 + 0.3 * Math.cos(ring.swell * angle + ring.phase);
  return middle + reach * envelope * Math.sin(ring.petals * angle + offset + ring.phase + phase);
}

/** Static SVG path, used for the social preview cards. */
export function sealPath(symbol: string, conviction: number, radius: number, strands = 5): string {
  const steps = 220;
  let d = "";
  for (const ring of rings(symbol, conviction)) {
    const count = ring.woven ? strands : 1;
    for (let k = 0; k < count; k++) {
      for (let i = 0; i <= steps; i++) {
        const angle = (i / steps) * Math.PI * 2;
        const r = ring.woven
          ? strand(ring, angle, (k / count) * Math.PI * 2, 0) * radius
          : ((ring.inner + ring.outer) / 2) * radius;
        const px = (radius + r * Math.cos(angle)).toFixed(1);
        const py = (radius + r * Math.sin(angle)).toFixed(1);
        d += `${i === 0 ? "M" : "L"}${px} ${py}`;
      }
    }
  }
  return d;
}
