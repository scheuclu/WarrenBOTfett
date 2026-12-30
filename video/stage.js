/* Draws any moment of an episode on one 1080x1920 canvas. Same time in, same picture out. */
const W = 1080, H = 1920, LEFT = 72, RIGHT = 948;
const C = { ground: "#08171c", panel: "#0d1f26", raised: "#14292f", ink: "#e4edee", soft: "#c0cfd3", quiet: "#93a9af", line: "#1e343c", bot: "#2fa6c0", index: "#e8663a", spark: "#b9f1fb" };
/* The only type sizes in the video. */
const T = { hero: 216, title: 92, large: 54, medium: 44, small: 34 };
/* What is not a company: its name, the word on its seal, its color, its token and its share of the account. */
const FUNDS = { FUND: ["S&P 500 fund", "S&P 500", C.index, "fund_share", "fund"], CASHFUND: ["Cash-like fund", "€", C.soft, "cash_fund_share", "cashFund"] };
const canvas = document.querySelector("canvas"), ctx = canvas.getContext("2d", { willReadFrequently: true });
let data, tones, sparks;
const problems = new Set();

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const mix = (a, b, p) => a + (b - a) * p;
const ease = (p) => 1 - (1 - clamp(p)) ** 3;
const glide = (p) => { const q = clamp(p); return q < 0.5 ? 4 * q ** 3 : 1 - (-2 * q + 2) ** 3 / 2; };
const since = (t, at, length = 0.5) => ease((t - at) / length);
const pct = (v, digits = 1) => `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(digits)}%`;

async function readMap(src) {
  const image = new Image();
  image.src = src;
  await image.decode();
  const n = image.naturalWidth, c = new OffscreenCanvas(n, n).getContext("2d");
  c.drawImage(image, 0, 0);
  const px = c.getImageData(0, 0, n, n).data;
  return { n, light: Float32Array.from({ length: n * n }, (_, i) => px[i * 4] / 255), alpha: Float32Array.from({ length: n * n }, (_, i) => px[i * 4 + 3] / 255) };
}
function sample(map, field, u, v) {
  const x = clamp(u * (map.n - 1), 0, map.n - 1.001), y = clamp(v * (map.n - 1), 0, map.n - 1.001);
  const i = Math.floor(y) * map.n + Math.floor(x), fx = x % 1, fy = y % 1, f = map[field];
  return (f[i] * (1 - fx) + f[i + 1] * fx) * (1 - fy) + (f[i + map.n] * (1 - fx) + f[i + map.n + 1] * fx) * fy;
}

function text(words, x, y, size, { color = C.ink, weight = 600, align = "left", alpha = 1, rise = 0 } = {}) {
  if (alpha <= 0) return 0;
  ctx.save();
  ctx.globalAlpha *= alpha;
  ctx.fillStyle = color;
  ctx.textAlign = align;
  ctx.font = `${weight} ${size}px Mona`;
  ctx.letterSpacing = `${size >= T.title ? -0.04 * size : -0.012 * size}px`;
  ctx.fillText(words, x, y + rise);
  const width = ctx.measureText(words).width, from = align === "right" ? x - width : align === "center" ? x - width / 2 : x;
  if (from < 40 || from + width > W - 40) problems.add(`"${words}" is ${Math.round(from + width - W + 40)} pixels too wide.`);
  ctx.restore();
  return width;
}
function wrap(words, size, width) {
  ctx.save();
  ctx.font = `600 ${size}px Mona`;
  ctx.letterSpacing = `${-0.012 * size}px`;
  const lines = [""];
  for (const word of words.split(" ")) {
    const next = `${lines.at(-1)} ${word}`.trim();
    if (ctx.measureText(next).width <= width) lines[lines.length - 1] = next;
    else lines.push(word);
  }
  ctx.restore();
  return lines;
}
/** The narrowest wrap that needs no extra line, so no word is left alone on the last one. */
function balance(words, size, width) {
  const count = wrap(words, size, width).length;
  let best = width;
  while (count > 1 && best > 120 && wrap(words, size, best - 10).length === count) best -= 10;
  return wrap(words, size, best);
}
/** A title whose lines arrive one after the other, and leave together if another one follows. */
function title(rows, t, at, until = Infinity, still = false) {
  rows.forEach(([words, color], i) => {
    const p = still ? Number(t >= at) : since(t, at + i * 0.1), gone = clamp((t - until + 0.2) / 0.2);
    text(words, LEFT, 330 + i * 98, T.title, { color, alpha: p * (1 - gone), rise: (1 - p) * 34 });
  });
}

/**
 * The site's banknote engraving. The face itself never moves: the voice runs
 * through the circuits on the machine half and ripples the cloth below.
 */
function engrave({ x, y, size, weights, split = 0.5, reveal = 1, energy = 0, t = 0, alpha = 1 }) {
  if (alpha <= 0 || reveal <= 0) return;
  const pitch = Math.max(3.1, size / 142), step = Math.max(1.6, size / 420);
  const ink = new Path2D(), lit = [new Path2D(), new Path2D(), new Path2D()];
  for (const side of [0, 1]) {
    const from = side ? size / 2 + size / 420 : 0, to = side ? size : size / 2 - size / 420;
    for (let row = pitch; row < size + 24; row += pitch) {
      let top = [], low = [];
      const flush = () => {
        if (top.length > 2) {
          ink.moveTo(...top[0]);
          for (const p of top) ink.lineTo(...p);
          for (const p of low.reverse()) ink.lineTo(...p);
          ink.closePath();
        }
        top = []; low = [];
      };
      for (let px = from; px <= to; px += step) {
        const away = Math.abs(px - size / 2) / (size / 2), u = px / size;
        const py = side ? row : row - 13 * (size / 420) * Math.sin(away * Math.PI * 0.92);
        const v = py / size, reach = clamp(reveal * 2.1 - away * 1.1), fade = clamp((1 - v) / 0.16);
        const tone = 0.05 + 1.02 * clamp((sample(tones, "light", u, v) - 0.13) / 0.72) ** 1.25;
        const thick = sample(tones, "alpha", u, v) < 0.5 || fade <= 0 ? 0 : tone * pitch * weights[side] * reach * fade;
        if (thick < 0.2) { flush(); continue; }
        const cloth = clamp((v - 0.84) / 0.1);
        const sway = cloth * energy * pitch * 0.9 * Math.sin(away * 16 - t * 11);
        const h = Math.min(thick, pitch * 1.02) / 2;
        top.push([px, py + sway - h]);
        low.push([px, py + sway + h]);
        if (side && v < 0.88) {
          const wire = sample(sparks, "light", u, v);
          if (wire > 0.25) {
            const wave = 0.5 + 0.5 * Math.sin(Math.hypot(u - 0.5, v - 0.5) * 34 - t * 9);
            const glow = wire * reach * (0.12 + energy * (0.25 + 0.75 * wave));
            if (glow > 0.1) lit[glow > 0.55 ? 2 : glow > 0.28 ? 1 : 0].rect(px, py - pitch * 0.42, step + 0.4, pitch * 0.84);
          }
        }
      }
      flush();
    }
  }
  ctx.save();
  ctx.globalAlpha *= alpha;
  ctx.translate(x, y);
  for (const [color, a, b] of [[C.index, 0, split], [C.bot, split, 1]]) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(a * size - (a ? 0 : 2), -40, (b - a) * size + 4, size + 80);
    ctx.clip();
    ctx.fillStyle = color;
    ctx.fill(ink);
    ctx.restore();
  }
  const base = ctx.globalAlpha;
  ctx.fillStyle = C.spark;
  lit.forEach((path, i) => { ctx.globalAlpha = base * [0.28, 0.6, 1][i]; ctx.fill(path); });
  ctx.restore();
}

/* The company seal from the site: woven rings, one per point of conviction. */
function seal(symbol, conviction, cx, cy, radius, progress, turn, color = C.bot) {
  let seed = 2166136261;
  for (const ch of symbol) seed = Math.imul(seed ^ ch.charCodeAt(0), 16777619);
  seed >>>= 0;
  const pick = (shift, choices) => choices[(seed >>> shift) % choices.length];
  const petals = pick(0, [4, 5, 6, 7, 8, 9]), growth = pick(3, [3, 4, 5, 7]), swell = pick(6, [2, 3, 4, 5, 6, 8]), reach = pick(10, [0.17, 0.2, 0.235]), twist = pick(14, [0, 0.55, 1.1, 1.7]);
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.7;
  for (let i = 0; i < 5; i++) {
    const local = clamp(progress * 1.6 - i * 0.15), middle = 0.3 + reach / 2 + (i * (0.7 - reach)) / 4;
    const woven = i < conviction, strands = woven ? 7 : 1;
    ctx.globalAlpha = woven ? 0.85 : 0.3;
    for (let k = 0; k < strands && local > 0; k++) {
      ctx.beginPath();
      for (let n = 0; n <= 420; n++) {
        const a = (n / 420) * Math.PI * 2 * local;
        const wave = woven ? (reach / 2) * (0.7 + 0.3 * Math.cos(swell * a + i * twist)) * Math.sin((petals + i * growth) * a + (k / strands) * Math.PI * 2 + turn * (i % 2 ? -1 : 1)) : 0;
        const r = (middle + wave) * radius;
        ctx.lineTo(cx + r * Math.cos(a - Math.PI / 2), cy + r * Math.sin(a - Math.PI / 2));
      }
      ctx.stroke();
    }
  }
  ctx.restore();
}

/* ---- Scenes. Each one reads its line, so any day's script can use any of them. ---- */

const near = (p, key) => p.keys.some((k) => k === key || (key.startsWith(".") && k.endsWith(key)));
/** When a fact is first spoken in this scene. The number appears on that word's phrase. */
const when = (l, key, fallback) => l.group.flatMap((q) => q.phrases).find((p) => near(p, key))?.at ?? fallback;
const said = (l, pattern) => l.group.flatMap((q) => q.phrases).find((p) => pattern.test(p.text))?.at;
const begin = (l) => l.group[0].start;

function titles(t, l) {
  l.group.forEach((q, i) => {
    const next = l.group[i + 1];
    title(q.title.map((row) => [row, hue(row)]), t, q.start, next && next.title.join() !== q.title.join() ? next.start : Infinity, i > 0 && l.group[i - 1].title.join() === q.title.join());
  });
}
/** The company a scene is about, unless its title already says so. */
function subject(t, l, color = C.bot) {
  const name = data.facts.companies[l.subjects[0]]?.name ?? FUNDS[l.subjects[0]][0];
  if (!l.title.some((row) => row.includes(name))) text(name, LEFT, 330 + (l.title.length - 1) * 98 + 72, T.medium, { color, alpha: since(t, begin(l) + 0.25) });
}
const names = () => [...Object.values(data.facts.companies).map((c) => c.name)];
const hue = (row) => (row.includes("S&P 500") ? C.index : names().some((n) => row.startsWith(n)) ? C.bot : C.ink);

const BOX = { x: LEFT, y: 560, w: 700, h: 500 };
/** The race against the index. Its labels sit to the right of the lines. */
function race(t, at, labels) {
  const pts = data.facts.curve, all = pts.flatMap((p) => [p.bot, p.index, 0]);
  const spread = Math.max(...all) - Math.min(...all) || 1, lo = Math.min(...all) - spread * 0.14, hi = Math.max(...all) + spread * 0.14;
  const X = (i) => BOX.x + (i / (pts.length - 1)) * BOX.w, Y = (v) => BOX.y + ((hi - v) / (hi - lo)) * BOX.h;
  const head = glide((t - at) / 1.6) * (pts.length - 1), step = [0.2, 0.5, 1, 2, 5, 10, 20, 50].find((s) => spread / s <= 3) ?? 100;
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
    ctx.fillStyle = C.line;
    ctx.fillRect(LEFT, Y(v) - 1, RIGHT - LEFT, 2);
    text(Math.abs(v) < 1e-9 ? "0%" : pct(v, step < 1 ? 1 : 0), RIGHT, Y(v) - 12, T.small, { color: C.quiet, align: "right", weight: 450, alpha: 1 - since(t, labels - 0.4) });
  }
  const between = (key, i) => { const a = Math.floor(i), b = Math.min(a + 1, pts.length - 1); return mix(pts[a][key], pts[b][key], i - a); };
  for (const [key, color] of [["index", C.index], ["bot", C.bot]]) {
    ctx.beginPath();
    ctx.moveTo(X(0), Y(pts[0][key]));
    for (let i = 1; i <= Math.floor(head); i++) ctx.lineTo(X(i), Y(pts[i][key]));
    ctx.lineTo(X(head), Y(between(key, head)));
    ctx.strokeStyle = color;
    ctx.lineWidth = 7;
    ctx.lineJoin = ctx.lineCap = "round";
    ctx.stroke();
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(X(head), Y(between(key, head)), 13, 0, 7);
    ctx.fill();
  }
  text(pts[0].label, BOX.x, BOX.y + BOX.h + 56, T.small, { color: C.quiet, weight: 450 });
  text(pts.at(-1).label, BOX.x + BOX.w, BOX.y + BOX.h + 56, T.small, { color: C.quiet, weight: 450, align: "right" });
  return { X, Y, last: pts.at(-1) };
}

/** A share price with its alarm. Dashed, as on the site: it has not happened yet. */
function price(c, box, t, at, { gap = Infinity, wide = 4 } = {}) {
  const goal = c.alarm ?? c.closes.at(-1), now = c.closes.at(-1);
  const lo = Math.min(goal, c.paid ?? now, ...c.closes) * 0.985, hi = Math.max(c.paid ?? now, ...c.closes);
  const X = (n) => box.x + (n / (c.closes.length - 1)) * (box.w - 14), Y = (v) => box.y + ((hi - v) / (hi - lo)) * box.h;
  const drawn = glide((t - at) / 0.9) * (c.closes.length - 1), end = X(c.closes.length - 1);
  ctx.beginPath();
  c.closes.forEach((v, n) => { if (n <= drawn) ctx.lineTo(X(n), Y(v)); });
  ctx.strokeStyle = C.soft;
  ctx.lineWidth = wide;
  ctx.lineJoin = "round";
  ctx.stroke();
  if (c.alarm) {
    ctx.setLineDash([14, 11]);
    ctx.strokeStyle = C.bot;
    ctx.beginPath();
    ctx.moveTo(box.x, Y(c.alarm));
    ctx.lineTo(box.x + box.w * since(t, at + 0.4, 0.6), Y(c.alarm));
    ctx.stroke();
    ctx.setLineDash([]);
    const fall = since(t, gap, 0.4);
    if (fall > 0) {
      ctx.strokeStyle = C.ink;
      ctx.beginPath(); ctx.moveTo(end, Y(now)); ctx.lineTo(end, mix(Y(now), Y(c.alarm), fall)); ctx.stroke();
    }
  }
  ctx.fillStyle = C.ink;
  if (drawn >= c.closes.length - 1) { ctx.beginPath(); ctx.arc(end, Y(now), wide * 2.2, 0, 7); ctx.fill(); }
  return { X, Y, end };
}

/** Two or three labelled figures in a row. */
function figures(t, y, items) {
  const w = (RIGHT - LEFT) / items.length;
  items.forEach(([value, label, at, color], i) => {
    const p = since(t, at, 0.4), x = LEFT + i * w;
    text(value, x, y, T.large, { alpha: p, rise: (1 - p) * 24, color });
    text(label, x, y + 46, T.small, { alpha: p, color: C.quiet, weight: 450 });
  });
}

const scenes = {
  hook(t, l) {
    const p = since(t, l.start, 0.6), { bought, sold } = data.facts;
    text(l.hero, LEFT - 8, 400, T.hero, { alpha: p, rise: (1 - p) * 50 });
    const rows = [["Bought", bought, said(l, bought ? /\bbought\b/i : /bought nothing/i)], ["Sold", sold, said(l, sold ? /\bsold\b/i : /sold nothing/i)]].filter(([, , at]) => at);
    rows.forEach(([word, n, at], i) => {
      const q = since(t, at, 0.4), rise = (1 - q) * 24, x = rows.length === 1 ? 212 : [212, 652][i];
      const width = text(word, x, 1368, T.large, { alpha: q, color: C.quiet, rise });
      text(String(n), x + width + 18, 1368, T.large, { alpha: q, rise });
    });
  },
  score(t, l) {
    const { gap, side } = data.facts, start = begin(l), final = l.group.at(-1).phrases.at(-1).at;
    const me = when(l, "me_total", start + 1.2), index = when(l, "index_total", me + 0.8), verdict = Math.max(when(l, "gap", final), me, index);
    const outcome = side === "level" ? ["Level with"] : side === "ahead" ? [`${gap} of`] : [gap];
    title([outcome, ["the S&P 500", C.index]], t, verdict);
    title([["Me against"], ["the S&P 500", C.index]], t, start, verdict);
    const { X, Y, last } = race(t, start + 0.3, Math.min(me, index)), x = X(data.facts.curve.length - 1) + 30;
    /* Labels that would touch are pushed apart, evenly. */
    let a = Y(last.bot), b = Y(last.index);
    const push = Math.max(0, 112 - Math.abs(a - b)) / 2, up = a < b ? -1 : 1;
    a += up * push; b -= up * push;
    [["Me", last.bot, C.bot, me, a], ["S&P 500", last.index, C.index, index, b]].forEach(([name, v, color, at, y]) => {
      const q = since(t, at, 0.4), flat = Math.abs(v) < 0.05;
      text(flat ? "0%" : pct(v), x, y, T.large, { color, alpha: q });
      text(name, x, y + 42, T.small, { color: C.quiet, weight: 450, alpha: q });
    });
  },
  share(t, l) {
    const at = when(l, "fund_share", l.start + 0.4), p = since(t, at, 0.6), fund = Math.round(data.facts.account.fund);
    const width = text(`${Math.round(fund * glide((t - at) / 1.3))}%`, LEFT - 8, 400, T.hero, { color: C.index, alpha: p });
    const x = LEFT + Math.max(width, 420) + 28, q = since(t, at + 1.1);
    text("of me", x, 334, T.medium, { alpha: p });
    text("is an S&P 500 fund", x, 392, T.medium, { alpha: q, rise: (1 - q) * 20 });
  },
  trade(t, l) {
    const s = l.subjects[0], deal = data.facts.trades[s], c = data.facts.companies[s], start = begin(l), [, short, tint, token, part] = FUNDS[s] ?? [], color = c ? C.bot : tint;
    titles(t, l);
    subject(t, l, color);
    seal(s, c?.conviction ?? 5, 510, 700, 210, ease((t - start - 0.2) / 2), t * 0.5, color);
    text(c ? s : short, 510, 715, T.medium, { color, align: "center", alpha: since(t, start + 0.5) });
    const weight = c ? c.weight : data.facts.account[part], items = [[deal.show, deal.side === "BUY" ? "Bought today" : "Sold today", when(l, `${s}.traded`, start + 1), color]];
    if (deal.side === "BUY") items.push([`${c ? weight.toFixed(1) : Math.round(weight)}%`, "of me", when(l, c ? `${s}.weight` : token, start + 1.4)]);
    if (c?.paid && deal.side === "BUY") items.push([`$${Math.round(c.paid)}`, "per share", when(l, `${s}.paid`, start + 1.8)]);
    figures(t, 1040, items);
  },
  rejected(t, l) {
    const s = l.subjects[0], start = begin(l), at = said(l, /reject|refus|turned|declin|\bno\b/i) ?? start + 1, p = since(t, at, 0.35);
    titles(t, l);
    subject(t, l, data.facts.companies[s] ? C.bot : FUNDS[s][2]);
    ctx.save(); /* A dashed seal: the order that never happened. */
    ctx.setLineDash([14, 11]);
    ctx.strokeStyle = p > 0 ? C.quiet : C.index;
    ctx.lineWidth = 4;
    [0.42, 0.68, 0.94].forEach((r, i) => {
      ctx.globalAlpha = since(t, start + 0.15 * i);
      ctx.beginPath(); ctx.arc(510, 700, 210 * r, t * 0.1 * (i % 2 ? -1 : 1), t * 0.1 * (i % 2 ? -1 : 1) + 7); ctx.stroke();
    });
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
    ctx.strokeStyle = C.ink;
    ctx.lineWidth = 9;
    ctx.lineCap = "round";
    if (p > 0) { ctx.beginPath(); ctx.moveTo(350, 860); ctx.lineTo(mix(350, 670, p), mix(860, 540, p)); ctx.stroke(); }
    ctx.restore();
    figures(t, 1040, [[data.facts.rejected[s], "Order", when(l, `${s}.rejected`, start + 0.6)], ["Rejected", "by the broker", at]]);
  },
  company(t, l) {
    const s = l.subjects[0], c = data.facts.companies[s], start = begin(l), later = when(l, `${s}.to_go`, Infinity);
    titles(t, l);
    subject(t, l);
    const { Y, end } = price(c, { x: LEFT, y: 560, w: RIGHT - LEFT, h: 360 }, t, start + 0.2, { gap: later, wide: 6 });
    const items = [[`$${Math.round(c.last)}`, "Last price", when(l, `${s}.last`, start + 1)]];
    if (c.paid) {
      const gone = c.last / c.paid - 1, q = since(t, start + 1.1);
      ctx.save(); ctx.globalAlpha = ctx.globalAlpha * q; ctx.fillStyle = C.bot; ctx.fillRect(LEFT, Y(c.paid) - 1.5, end - LEFT, 3); ctx.restore();
      text("What I paid", LEFT, Y(c.paid) - 14, T.small, { color: C.bot, alpha: q });
      items.push([`$${Math.round(c.paid)}`, "What I paid", when(l, `${s}.paid`, start + 1.3), C.bot], [Math.abs(gone) < 0.0005 ? "0%" : pct(gone * 100), "Since then", when(l, `${s}.since`, start + 1.6)]);
    } else if (c.alarm) {
      items.push([`$${Math.round(c.alarm)}`, "My alarm", when(l, `${s}.alarm`, start + 1.3), C.bot], [pct((c.alarm / c.last - 1) * 100), "to go", when(l, `${s}.to_go`, start + 1.8)]);
    }
    figures(t, 1040, items);
  },
  alarms(t, l) {
    titles(t, l);
    l.subjects.forEach((s, i) => {
      const c = data.facts.companies[s], at = when(l, `${s}.alarm`, when(l, `${s}.to_go`, said(l, new RegExp(c.name.replace(/[^\w ]/g, "."))) ?? begin(l) + 0.4 + i * 0.4)), p = since(t, at, 0.6);
      if (p <= 0) return;
      const y = 500 + i * 224 + (1 - p) * 40, turn = when(l, ".to_go", Infinity) + i * 0.12, swap = since(t, turn, 0.4);
      ctx.save();
      ctx.globalAlpha *= p;
      ctx.fillStyle = C.line;
      ctx.fillRect(LEFT, y - 44, RIGHT - LEFT, 2);
      text(c.name, LEFT, y + 34, T.medium);
      text(`Alarm at $${Math.round(c.alarm)}`, LEFT, y + 88, T.small, { color: C.bot, alpha: 1 - swap });
      text(`${pct((c.alarm / c.last - 1) * 100)} to go`, LEFT, y + 88, T.small, { alpha: swap });
      text(`Last price $${Math.round(c.last)}`, LEFT, y + 134, T.small, { color: C.quiet, weight: 450 });
      price({ ...c, paid: null }, { x: 510, y: y + 8, w: 438, h: 124 }, t, at, { gap: turn });
      ctx.restore();
    });
  },
  account(t, l) {
    const { stocks, cash, ...funds } = data.facts.account, start = begin(l), total = RIGHT - LEFT;
    titles(t, l);
    const own = stocks.reduce((sum, s) => sum + s.weight, 0), held = Object.values(FUNDS).map(([name, , color, token, part]) => [name, funds[part], color, token]), whole = held.reduce((sum, f) => sum + f[1], own + cash);
    const parts = [...held, [stocks.length === 1 ? stocks[0].name : `${stocks.length} companies`, own, C.bot, "stock_share"], ["Cash", cash, C.quiet, "cash_share"]].filter((p) => p[1] > 0.05).map((p) => [p[0], p[1] / whole, p[2], p[3], p[1]]);
    stocks.slice(0, 3).forEach((s, i, few) => {
      const cx = 510 + (i - (few.length - 1) / 2) * 290, r = few.length > 2 ? 135 : 170;
      seal(s.symbol, data.facts.companies[s.symbol]?.conviction ?? 3, cx, 650, r, ease((t - start - 0.2 - i * 0.15) / 2.2), t * 0.5);
      text(s.symbol, cx, 665, T.medium, { color: C.bot, align: "center", alpha: since(t, start + 0.5 + i * 0.15) });
    });
    /* The whole account to scale, then everything but its largest part under a lens. */
    const big = parts.length > 2 ? parts.findIndex((p) => p[1] > 0.7) : -1, top = 890, p = since(t, start + 0.1, 0.6);
    const row = (list, x, y, w, h) => list.reduce((at, q) => { ctx.fillStyle = q[2]; ctx.fillRect(at + 1, y, Math.max(0, q[1] * w - 2), h); return at + q[1] * w; }, x);
    const order = big < 0 ? parts : [parts[big], ...parts.filter((_, i) => i !== big)];
    ctx.save();
    ctx.globalAlpha *= p;
    row(order, LEFT, top, total * p, big < 0 ? 70 : 34);
    if (big >= 0) {
      const rest = order.slice(1), share = rest.reduce((sum, q) => sum + q[1], 0), lens = glide((t - start - 0.5) / 0.9), from = LEFT + (1 - share) * total;
      const x0 = mix(from, LEFT, lens), wide = mix(share * total, total, lens), low = mix(top, 978, lens);
      ctx.fillStyle = C.raised;
      ctx.globalAlpha *= lens;
      ctx.beginPath(); ctx.moveTo(from, top + 34); ctx.lineTo(RIGHT, top + 34); ctx.lineTo(x0 + wide, low); ctx.lineTo(x0, low); ctx.fill();
      row(rest.map((q) => [q[0], q[1] / share, q[2]]), x0, low, wide, mix(34, 70, lens));
    }
    ctx.restore();
    const listed = big < 0 ? parts : order.slice(1), gap = total / listed.length, label = big < 0 ? 1008 : 1096;
    let x = LEFT;
    if (big >= 0) text(`${order[0][0]} ${order[0][4].toFixed(1)}%`, LEFT, top - 18, T.small, { alpha: since(t, start + 0.4) });
    listed.forEach((q, i) => { text(`${q[0]} ${q[4].toFixed(1)}%`, x, label, T.small, { alpha: since(t, when(l, q[3], start + 1.1 + i * 0.3)) }); x += gap; });
  },
  sieve(t, l) {
    const start = begin(l), n = l.count, cols = Math.min(6, Math.ceil(Math.sqrt(n * 1.3))), rows = Math.ceil(n / cols);
    titles(t, l);
    const size = Math.min(150, 560 / rows, 760 / cols), left = 510 - ((cols - 1) * size) / 2, high = 780 - ((rows - 1) * size) / 2;
    const cut = l.keptAt ?? l.group.at(-1).phrases.at(-1).at;
    for (let i = 0; i < n; i++) {
      /* Which ones stay is spread over the grid, and is the same every time. */
      const place = (i * 7) % n, stays = Array.from({ length: l.kept }, (_, k) => Math.floor(((k + 0.5) * n) / l.kept)).includes(i);
      const p = since(t, start + 0.2 + i * 0.045, 0.35), out = stays ? 0 : since(t, cut + place * 0.03, 0.4), x = left + (i % cols) * size, y = high + Math.floor(i / cols) * size;
      ctx.save();
      ctx.globalAlpha *= p * (1 - 0.72 * out);
      ctx.fillStyle = C.bot;
      ctx.strokeStyle = C.quiet;
      ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(x, y, size * 0.32 * (stays ? 1 + 0.18 * since(t, cut, 0.5) : 1), 0, 7);
      if (out < 1) { ctx.save(); ctx.globalAlpha *= 1 - out; ctx.fill(); ctx.restore(); }
      if (out > 0) ctx.stroke();
      ctx.restore();
    }
  },
  statement(t, l) {
    const start = l.start + 0.1, end = l.end - 0.5, all = l.title.flatMap((row) => row.split(" ")).length, top = 760 - ((l.title.length - 1) * 112) / 2;
    let n = 0;
    ctx.save();
    ctx.font = `600 ${T.title}px Mona`;
    ctx.letterSpacing = `${-0.04 * T.title}px`;
    const space = ctx.measureText(" ").width;
    ctx.restore();
    l.title.forEach((row, r) => {
      let x = LEFT;
      for (const word of row.split(" ")) {
        const p = since(t, start + (n++ / all) * (end - start) * 0.8, 0.35);
        x += text(word, x, top + r * 112, T.title, { color: hue(row), alpha: Math.max(p, 0.001), rise: (1 - p) * 26 }) + space;
      }
    });
  },
  days(t, l) {
    const { curve, traded, next } = data.facts, recent = curve.slice(-10), w = 160, gap = 19, start = begin(l);
    titles(t, l);
    recent.concat({ next }).forEach((p, i) => {
      const last = i === recent.length, x = LEFT + (last ? 0 : i % 5) * (w + gap), y = 560 + (last ? Math.ceil(recent.length / 5) : Math.floor(i / 5)) * (w + gap);
      const q = since(t, last ? start + 0.9 : start + 0.15 + i * 0.05, 0.4), hit = traded.includes(p.date);
      ctx.save();
      ctx.globalAlpha *= q;
      ctx.beginPath();
      ctx.roundRect(x, y, last ? RIGHT - LEFT : w, w, 20);
      ctx.fillStyle = hit ? C.bot : C.panel;
      if (!last) ctx.fill();
      ctx.lineWidth = 3;
      ctx.strokeStyle = last ? C.quiet : hit ? C.bot : C.line;
      if (last) ctx.setLineDash([14, 11]);
      ctx.stroke();
      ctx.setLineDash([]);
      if (last) text(`Next session: ${next}`, x + 34, y + 97, T.medium);
      else text(p.label.split(" ")[0], x + 24, y + 58, T.medium, { color: hit ? C.ground : C.quiet });
      ctx.restore();
    });
  },
  signoff(t, l) {
    title([["WarrenBOTfett"]], t, l.start);
    text("warrenbotfett.vercel.app", LEFT, 402, T.medium, { color: C.bot, alpha: since(t, l.start + 0.3) });
    ["Not investment advice. AI-generated voice.", "Not affiliated with Warren Buffett", "or Berkshire Hathaway."].forEach((row, i) =>
      text(row, LEFT, 1302 + i * 46, T.small, { color: C.soft, weight: 450, alpha: since(t, l.phrases[1].at + 0.1) }));
  },
};

/* Where the portrait stands: large when it is the subject, small when it is the narrator. */
const LARGE = { x: 130, y: 486, size: 820 }, SMALL = { x: LEFT, y: 1226, size: 306 };
const STAND = { hook: LARGE, share: { x: 110, y: 486, size: 860 }, signoff: { x: 150, y: 462, size: 770 } };
const MOVE = 0.5, EARLY = 0.3; /* A scene changes in the breath before its line. */

function draw(t) {
  const { lines, facts } = data, n = Math.max(0, lines.findLastIndex((l) => t >= l.start - EARLY)), line = lines[n], prev = lines[Math.max(0, n - 1)];
  const enter = line.start - EARLY, move = n ? glide((t - enter) / MOVE) : 1;
  ctx.globalAlpha = 1;
  ctx.fillStyle = C.ground;
  ctx.fillRect(0, 0, W, H);

  text("WarrenBOTfett", LEFT, 176, T.small);
  text(facts.date, RIGHT, 176, T.small, { color: C.quiet, weight: 450, align: "right" });

  const a = STAND[prev.scene] ?? SMALL, b = STAND[line.scene] ?? SMALL, energy = data.energy[Math.round(t * data.fps)] ?? 0;
  /* The index's color fills the portrait up to the fund's share of the account. */
  const full = lines.find((l) => l.scene === "share"), after = lines[lines.indexOf(full) + 1];
  const flood = full ? glide((t - when(full, "fund_share", full.start + 0.4)) / 1.3) * (1 - glide((t - after.start + 0.1) / 0.5)) : 0;
  /* Whoever leads the race is printed heavier, once the score is known. */
  const score = lines.find((l) => l.scene === "score"), known = score && facts.side !== "level" ? since(t, score.group.at(-1).phrases.at(-1).at, 0.6) * (1 - flood) : 0;
  const heavy = mix(1, 1.1, known), light = mix(1, 0.66, known);
  engrave({
    x: mix(a.x, b.x, move), y: mix(a.y, b.y, move), size: mix(a.size, b.size, move), t, energy,
    weights: facts.side === "ahead" ? [light, heavy] : [heavy, light], split: mix(0.5, full ? edge(facts.account.fund / 100) : 0.5, flood), reveal: clamp(0.25 + t / 1.3),
  });

  /* The old scene clears first. The new one waits until the portrait is out of its way. */
  const same = n > 0 && line.group === prev.group, leave = 1 - clamp((t - enter) / 0.14), arrive = clamp((t - enter - (a === b ? 0.12 : 0.34)) / 0.2);
  if (n && leave > 0 && !same) { ctx.save(); ctx.globalAlpha = leave; scenes[prev.scene](t, prev); ctx.restore(); }
  ctx.save();
  ctx.globalAlpha = n && !same ? arrive : 1;
  scenes[line.scene](t, line);
  ctx.restore();

  /* Captions: beside the small portrait, below the large one. */
  const k = line.phrases.findLastIndex((p) => t >= p.at - 0.06);
  if (k >= 0 && t < line.end + 0.12 + (n === lines.length - 1 ? 9 : 0)) {
    const large = Boolean(STAND[line.scene]), x = large ? LEFT : 420, width = RIGHT - x;
    const rows = balance(line.phrases[k].text, T.large, width), p = since(t, line.phrases[k].at - 0.06, 0.22);
    if (rows.length > (large ? 3 : 4)) problems.add(`The caption "${line.phrases[k].text}" is too long: split it.`);
    const y = large ? 1476 : 1400 - (rows.length - 1) * 33;
    rows.forEach((row, r) => text(row, x, y + r * 66, T.large, { alpha: p, rise: (1 - p) * 12 }));
  }
}

/** How far across the portrait a color must reach to cover this share of its ink. */
function edge(share) {
  const n = tones.n, ink = new Float64Array(n);
  for (let i = 0; i < n * n; i++) if (tones.alpha[i] >= 0.5) ink[i % n] += 0.05 + 1.02 * clamp((tones.light[i] - 0.13) / 0.72) ** 1.25;
  const all = ink.reduce((a, b) => a + b);
  let sum = 0, x = 0;
  while (x < n && sum < share * all) sum += ink[x++];
  return x / n;
}

window.setup = async ({ timeline, portrait, circuits, fonts }) => {
  data = timeline;
  data.lines.forEach((l, i) => { /* Neighboring lines about the same thing share one scene. */
    const prev = data.lines[i - 1];
    l.group = prev && prev.scene === l.scene && prev.subjects.join() === l.subjects.join() && l.scene !== "statement" ? prev.group : [];
    l.group.push(l);
  });
  for (const [weight, src] of fonts) document.fonts.add(await new FontFace("Mona", `url(${src})`, { weight: String(weight) }).load());
  [tones, sparks] = await Promise.all([readMap(portrait), readMap(circuits)]);
};
window.frame = (n) => { draw(n / data.fps); return canvas.toDataURL("image/jpeg", 0.95).slice(23); };
/** Draws every caption and the end of every line, and returns whatever does not fit. */
window.check = () => {
  for (const l of data.lines) for (const t of [...l.phrases.map((p) => p.at + 0.7), l.end - 0.05]) draw(t);
  return [...problems];
};
