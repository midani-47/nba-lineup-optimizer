// The court from above, true to scale, and real shots on it.
//
// Everything is measured in feet from the centre of the basket. `up` says how the court lies on the
// screen: 1 with the basket at the bottom, -1 with the basket at the top. That is a half turn, so left
// and right change as well.

import { s, calm } from './dom.js';

const ARC = 23.75, CORNER = 22, BASELINE = 5.25, FREE = 13.75;
const BEND = Math.sqrt(ARC ** 2 - CORNER ** 2); // where the straight part of the three-point line ends

/** The lines of one half. */
export function lines({ x, y, foot, up = 1 }) {
  const at = (a, b) => `${(x + a * foot).toFixed(1)} ${(y - up * b * foot).toFixed(1)}`;
  const over = up > 0 ? 1 : 0;
  const arc = (r, a, b, away = true) => `M${at(-a, b)}A${(r * foot).toFixed(1)} ${(r * foot).toFixed(1)} 0 0 ${away ? over : 1 - over} ${at(a, b)}`;
  return s('g', { class: 'courtlines' },
    s('path', { d: `M${at(-25, -BASELINE)}L${at(25, -BASELINE)}` }),
    s('path', { d: `M${at(-CORNER, -BASELINE)}L${at(-CORNER, BEND)}${arc(ARC, CORNER, BEND).replace(/^M[^A]+/, '')}L${at(CORNER, -BASELINE)}` }),
    s('path', { d: `M${at(-8, -BASELINE)}L${at(-8, FREE)}L${at(8, FREE)}L${at(8, -BASELINE)}` }),
    s('path', { d: arc(6, 6, FREE) }),
    s('path', { d: arc(6, 6, FREE, false), 'stroke-dasharray': `${(1.2 * foot).toFixed(1)}` }),
    s('path', { d: arc(4, 4, 0) }),
    s('path', { d: `M${at(-3, -1.25)}L${at(3, -1.25)}` }),
    s('circle', { class: 'rim', cx: x, cy: y, r: (0.75 * foot).toFixed(1) }));
}

/** Shots as dots: made ones bright, missed ones pale. While `progress` runs to 1 they fly out from the basket. */
export function dots(ctx, shots, { x, y, height, foot, up = 1, colour, strength = 1, progress = 1 }) {
  const size = Math.min(Math.max(1.1, foot * 0.4), 3.4);
  ctx.fillStyle = colour;
  for (const [from, to, alpha] of [[shots.made, shots.n, 0.42], [0, shots.made, 0.95]]) {
    ctx.globalAlpha = alpha * strength;
    ctx.beginPath();
    for (let j = from; j < to; j++) {
      const start = 0.35 * ((j * 0.618034) % 1);
      const t = progress === 1 ? 1 : Math.min(1, Math.max(0, (progress - start) / 0.65));
      if (t === 0) continue;
      const way = 1 - (1 - t) ** 3;
      const px = x - up * shots.x[j] * foot * way, py = y - up * shots.y[j] * foot * way;
      if (py < size || py > height - size) continue; // no half dots at the edge
      ctx.moveTo(px + size, py);
      ctx.arc(px, py, size, 0, 2 * Math.PI);
    }
    ctx.fill();
  }
  ctx.globalAlpha = 1;
}

/** Fit a canvas to its box and to the pixels of the screen. */
export function sized(canvas, width, height) {
  const ratio = Math.min(devicePixelRatio || 1, 2.5);
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext('2d');
  ctx.scale(ratio, ratio);
  return ctx;
}

/** Run `draw` from 0 to 1. */
export function play(draw, time = 1100) {
  if (calm() || document.hidden) {
    draw(1);
    return () => {};
  }
  let frame;
  const start = performance.now();
  const tick = (now) => {
    const t = Math.min(1, Math.max(0, (now - start) / time));
    draw(t);
    if (t < 1) frame = requestAnimationFrame(tick);
  };
  draw(0);
  frame = requestAnimationFrame(tick);
  return () => cancelAnimationFrame(frame);
}
