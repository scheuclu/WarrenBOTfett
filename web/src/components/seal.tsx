"use client";

import { useLayoutEffect, useRef } from "react";
import { type Ring, rings, strand } from "@/lib/guilloche";
import s from "./seal.module.css";

type Props = {
  symbol: string;
  conviction: number;
  tone?: "bot" | "ink" | "faint";
};

const DRAW_MS = 1400;
const TAU = Math.PI * 2;

/** Seals from this width up carry their finished drawing over to the next page. */
const LARGE = 100;

/** Large seals already drawn this visit. They carry over between pages, so they must arrive finished. */
const drawn = new Set<string>();

function paint(
  ctx: CanvasRenderingContext2D,
  size: number,
  pattern: Ring[],
  progress: number,
  phase: number,
) {
  const radius = size / 2 - 1;
  const small = size < 90;
  const strands = small ? 2 : 7;
  ctx.clearRect(0, 0, size, size);
  ctx.lineJoin = "round";
  for (const [i, ring] of pattern.entries()) {
    // Rings start one after another, from the centre out.
    const local = Math.min(1, Math.max(0, progress * 1.6 - i * 0.15));
    if (local === 0) continue;
    const direction = i % 2 === 0 ? 1 : -1;
    const sweep = TAU * local;
    const from = -Math.PI / 2;
    if (!ring.woven) {
      ctx.globalAlpha = 0.3;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(size / 2, size / 2, ((ring.inner + ring.outer) / 2) * radius, from, from + sweep);
      ctx.stroke();
      continue;
    }
    ctx.globalAlpha = small ? 0.9 : 0.82;
    ctx.lineWidth = small ? 0.75 : 0.9;
    const steps = Math.ceil((small ? 9 : 14) * ring.petals * local) + 8;
    for (let k = 0; k < strands; k++) {
      ctx.beginPath();
      for (let n = 0; n <= steps; n++) {
        const angle = from + (n / steps) * sweep;
        const r = strand(ring, angle, (k / strands) * TAU, phase * direction) * radius;
        const x = size / 2 + r * Math.cos(angle);
        const y = size / 2 + r * Math.sin(angle);
        if (n === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
  }
}

/**
 * The company's engraved seal. It draws itself when it scrolls into view, and
 * its rings counter-rotate while the surrounding `[data-seal-host]` is hovered.
 */
export function Seal({ symbol, conviction, tone = "ink" }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);

  // Before paint, so a page transition captures the finished seal and not an empty canvas.
  useLayoutEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const pattern = rings(symbol, conviction);
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const host = canvas.closest("[data-seal-host]");
    let size = 0;
    const large = canvas.clientWidth >= LARGE;
    let progress = still || (large && drawn.has(symbol)) ? 1 : 0;
    let phase = 0;
    let speed = 0;
    let hovered = false;
    let started = false;
    let frame = 0;
    let last = 0;

    const render = () => {
      if (size === 0) return; // Not laid out yet. The resize observer calls again once it is.
      ctx.strokeStyle = getComputedStyle(canvas).color;
      const eased = 1 - (1 - progress) ** 3;
      paint(ctx, size, pattern, eased, phase);
    };
    const tick = (now: number) => {
      const elapsed = Math.min(now - last, 48);
      last = now;
      if (started) progress = Math.min(1, progress + elapsed / DRAW_MS);
      speed += ((hovered ? 0.0016 : 0) - speed) * Math.min(1, elapsed / 220);
      phase += speed * elapsed;
      render();
      const moving = (started && progress < 1) || hovered || speed > 0.00002;
      frame = moving ? requestAnimationFrame(tick) : 0;
    };
    const wake = () => {
      if (frame) return;
      last = performance.now();
      frame = requestAnimationFrame(tick);
    };

    const fit = () => {
      size = canvas.clientWidth;
      const density = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(size * density);
      canvas.height = Math.round(size * density);
      ctx.setTransform(density, 0, 0, density, 0, 0);
      render();
    };
    fit();
    const resize = new ResizeObserver(fit);
    resize.observe(canvas);

    const seen = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        started = true;
        if (large) drawn.add(symbol);
        seen.disconnect();
        wake();
      },
      { threshold: 0.2 },
    );
    seen.observe(canvas);

    const enter = () => {
      if (still) return;
      hovered = true;
      wake();
    };
    const leave = () => {
      hovered = false;
    };
    host?.addEventListener("pointerenter", enter);
    host?.addEventListener("pointerleave", leave);
    window.addEventListener("themechange", render);
    const scheme = matchMedia("(prefers-color-scheme: dark)");
    scheme.addEventListener("change", render);

    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
      seen.disconnect();
      host?.removeEventListener("pointerenter", enter);
      host?.removeEventListener("pointerleave", leave);
      window.removeEventListener("themechange", render);
      scheme.removeEventListener("change", render);
    };
  }, [symbol, conviction]);

  return (
    <span className={s.seal} data-tone={tone} aria-hidden="true">
      <canvas ref={ref} />
    </span>
  );
}
