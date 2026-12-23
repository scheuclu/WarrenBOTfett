"use client";

import { useEffect, useRef } from "react";
import map from "@/assets/portrait-map.png";
import s from "./portrait.module.css";

const INTRO_MS = 1700;

/** Ink weight for [human half, machine half] given who is ahead. */
function weights(gap: number, level: boolean): [number, number] {
  if (level) return [1, 1];
  return gap > 0 ? [0.4, 1.1] : [1.1, 0.4];
}

type Tones = { size: number; light: Float32Array; alpha: Float32Array };

async function loadTones(): Promise<Tones> {
  const image = new Image();
  image.src = map.src;
  await image.decode();
  const size = image.naturalWidth;
  const canvas = new OffscreenCanvas(size, size);
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("No 2D canvas");
  ctx.drawImage(image, 0, 0);
  const { data } = ctx.getImageData(0, 0, size, size);
  const light = new Float32Array(size * size);
  const alpha = new Float32Array(size * size);
  for (let i = 0; i < light.length; i++) {
    light[i] = data[i * 4] / 255;
    alpha[i] = data[i * 4 + 3] / 255;
  }
  return { size, light, alpha };
}

function sample({ size, light, alpha }: Tones, u: number, v: number): [number, number] {
  const x = Math.min(size - 1.001, Math.max(0, u * (size - 1)));
  const y = Math.min(size - 1.001, Math.max(0, v * (size - 1)));
  const x0 = Math.floor(x);
  const y0 = Math.floor(y);
  const fx = x - x0;
  const fy = y - y0;
  const i = y0 * size + x0;
  const mix = (field: Float32Array) =>
    (field[i] * (1 - fx) + field[i + 1] * fx) * (1 - fy) +
    (field[i + size] * (1 - fx) + field[i + size + 1] * fx) * fy;
  return [mix(light), mix(alpha)];
}

/**
 * The mascot, engraved the way a banknote portrait is: every tone is the
 * thickness of a line. The human half is cut in curves and inked in the
 * index's colour, the machine half in straight lines and the bot's colour.
 * Whoever is ahead prints heavier.
 */
export function Portrait({ gap, level }: { gap: number; level: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const target = useRef(weights(gap, level));
  const wake = useRef<() => void>(() => {});

  useEffect(() => {
    target.current = weights(gap, level);
    wake.current();
  }, [gap, level]);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let tones: Tones | null = null;
    let size = 0;
    let intro = still ? 1 : 0;
    const now: [number, number] = [...target.current];
    let frame = 0;
    let last = 0;
    let gone = false;

    const engrave = () => {
      if (!tones || size === 0) return;
      const style = getComputedStyle(canvas);
      // On a dark ground the ink is the light, so it goes where the face is bright.
      const dark = Number(style.getPropertyValue("--inverted")) === 1;
      const pitch = Math.max(2.6, size / 132);
      const step = 1.5;
      ctx.clearRect(0, 0, size, size);

      for (const side of [0, 1] as const) {
        ctx.fillStyle = side === 0 ? style.color : style.outlineColor;
        const from = side === 0 ? 0 : size / 2 + 1;
        const to = side === 0 ? size / 2 - 1 : size;
        ctx.beginPath();
        for (let row = pitch; row < size + 14; row += pitch) {
          const upper: number[] = [];
          const lower: number[] = [];
          const flush = () => {
            if (upper.length > 2) {
              ctx.moveTo(upper[0], upper[1]);
              for (let i = 2; i < upper.length; i += 2) ctx.lineTo(upper[i], upper[i + 1]);
              for (let i = lower.length - 2; i >= 0; i -= 2) ctx.lineTo(lower[i], lower[i + 1]);
              ctx.closePath();
            }
            upper.length = 0;
            lower.length = 0;
          };
          for (let x = from; x <= to; x += step) {
            const away = Math.abs(x - size / 2) / (size / 2);
            const y = side === 0 ? row - 13 * (size / 420) * Math.sin(away * Math.PI * 0.92) : row;
            const [light, alpha] = sample(tones, x / size, y / size);
            // The plate inks outward from the seam between the halves.
            const reach = Math.min(1, Math.max(0, intro * 2.1 - away * 1.1));
            const fade = Math.min(1, (size - y) / (size * 0.16));
            const raw = dark ? light : 1 - light;
            const tone = 0.05 + 1.02 * Math.min(1, Math.max(0, (raw - 0.13) / 0.72)) ** 1.25;
            const width = alpha < 0.5 || fade <= 0 ? 0 : tone * pitch * now[side] * reach * fade;
            if (width < 0.16) {
              flush();
              continue;
            }
            const h = Math.min(width, pitch * 1.04) / 2;
            upper.push(x, y - h);
            lower.push(x, y + h);
          }
          flush();
        }
        ctx.fill();
      }
    };

    const tick = (at: number) => {
      const elapsed = Math.min(at - last, 48);
      last = at;
      intro = Math.min(1, intro + elapsed / INTRO_MS);
      const ease = still ? 1 : 1 - Math.exp(-elapsed / 110);
      let moving = intro < 1;
      for (const side of [0, 1] as const) {
        now[side] += (target.current[side] - now[side]) * ease;
        if (Math.abs(target.current[side] - now[side]) > 0.004) moving = true;
        else now[side] = target.current[side];
      }
      engrave();
      frame = moving ? requestAnimationFrame(tick) : 0;
    };
    const start = () => {
      if (frame || !tones) return;
      last = performance.now();
      frame = requestAnimationFrame(tick);
    };
    wake.current = start;

    const resize = new ResizeObserver(([entry]) => {
      size = entry.contentRect.width;
      const density = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(size * density);
      canvas.height = Math.round(size * density);
      ctx.setTransform(density, 0, 0, density, 0, 0);
      engrave();
    });
    resize.observe(canvas);

    loadTones().then(
      (loaded) => {
        if (gone) return;
        tones = loaded;
        start();
      },
      () => {
        // Decorative: without it the page is simply missing a picture.
      },
    );

    window.addEventListener("themechange", engrave);
    const scheme = matchMedia("(prefers-color-scheme: dark)");
    scheme.addEventListener("change", engrave);
    return () => {
      gone = true;
      wake.current = () => {};
      cancelAnimationFrame(frame);
      resize.disconnect();
      window.removeEventListener("themechange", engrave);
      scheme.removeEventListener("change", engrave);
    };
  }, []);

  return (
    <canvas
      ref={ref}
      className={s.portrait}
      role="img"
      aria-label="The WarrenBOTfett mascot: an older man in glasses, half human and half circuitry"
    />
  );
}
