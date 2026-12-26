// Charts, drawn by hand as SVG. One axis each, thin marks, text in text colours.

import { h, s, signed } from './dom.js';

export const scale = (a, b, from, to) => (x) => from + ((x - a) / (b - a)) * (to - from);

/** A chart that is drawn again for the width it really has, so its text never shrinks. */
export function fit(draw) {
  const box = h('div', { class: 'plot' });
  let last = 0;
  const paint = () => last && box.replaceChildren(draw(last));
  new ResizeObserver(() => {
    const width = Math.floor(box.clientWidth);
    if (!width || width === last) return;
    last = width;
    paint();
  }).observe(box);
  box.redraw = paint;
  return box;
}

const steps = (a, b, step) => {
  const out = [];
  for (let t = Math.ceil(a / step) * step; t <= b + 1e-9; t += step) out.push(Math.round(t * 1e6) / 1e6);
  return out;
};

export const whole = (v) => (v ? signed(v, 0) : '0');

/** Axes with a light grid. Returns the drawing and the two scales. */
export function frame({
  width, height, x, y, xStep, yStep, xTicks, yTicks, xTitle, yTitle,
  xWrite = whole, yWrite = whole, left = 44, right = 12, top = yTitle ? 30 : 12, bottom = xTitle ? 50 : 30,
}) {
  const X = scale(x[0], x[1], left, width - right), Y = scale(y[0], y[1], height - bottom, top);
  const xs = xTicks || steps(x[0], x[1], xStep), ys = yTicks || steps(y[0], y[1], yStep);
  const node = s('svg', { class: 'chart', width, height, viewBox: `0 0 ${width} ${height}` },
    ys.map((t) => s('line', { x1: left, x2: width - right, y1: Y(t), y2: Y(t), class: t === 0 ? 'zero' : 'grid' })),
    xs.map((t) => s('line', { x1: X(t), x2: X(t), y1: top, y2: height - bottom, class: t === 0 ? 'zero' : 'grid' })),
    ys.map((t) => s('text', { x: left - 8, y: Y(t) + 5, 'text-anchor': 'end' }, yWrite(t))),
    xs.map((t) => s('text', { x: X(t), y: height - bottom + 19, 'text-anchor': 'middle' }, xWrite(t))),
    xTitle && s('text', { x: width - right, y: height - 8, 'text-anchor': 'end', class: 'title' }, xTitle),
    yTitle && s('text', { x: 0, y: 12, class: 'title' }, yTitle));
  return { node, X, Y, x, y, left, right, top, bottom };
}

export const line = (points, name) => s('polyline', { points: points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' '), class: name, fill: 'none' });

/** Where the true net rating of this five probably lies. */
export function density(r) {
  const W = 340, H = 104, base = 66;
  const low = Math.min(-15, r.net - 3 * r.sd), high = Math.max(25, r.net + 3 * r.sd);
  const x = scale(low, high, 4, W - 4);
  const y = (v) => base - 52 * Math.exp(-0.5 * ((v - r.net) / r.sd) ** 2);
  const path = (a, b) => {
    const points = Array.from({ length: 61 }, (_, i) => a + ((b - a) * i) / 60);
    return points.map((v) => `${x(v).toFixed(1)},${y(v).toFixed(1)}`);
  };
  const a = r.net - 1.2816 * r.sd, b = r.net + 1.2816 * r.sd;
  const ticks = [];
  for (let t = Math.ceil(low / 10) * 10; t <= high; t += 10) ticks.push(t);
  return s('svg', { class: 'chart', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `The true value lies between ${signed(a)} and ${signed(b)} with a chance of 80%.` },
    s('line', { class: 'axis', x1: 4, x2: W - 4, y1: base, y2: base }),
    s('path', { d: `M${x(a)},${base}L${path(a, b).join('L')}L${x(b)},${base}Z`, fill: 'currentColor', opacity: 0.24 }),
    s('path', { d: `M${path(r.net - 3 * r.sd, r.net + 3 * r.sd).join('L')}`, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }),
    s('line', { x1: x(r.net), x2: x(r.net), y1: base, y2: y(r.net), stroke: 'currentColor', 'stroke-width': 2 }),
    ticks.map((t) => s('text', { x: x(t), y: base + 16, 'text-anchor': 'middle' }, t === 0 ? '0' : signed(t, 0))),
    s('text', { x: Math.min(Math.max((x(a) + x(b)) / 2, 92), W - 92), y: base + 35, 'text-anchor': 'middle', class: 'label' }, `80% sure: ${signed(a)} to ${signed(b)}`));
}

/** One horizontal bar that starts at zero. */
function bar(value, reach) {
  const x = scale(-reach, reach, 0, 200);
  const width = Math.abs(x(value) - x(0));
  return s('svg', { class: 'bar', viewBox: '0 0 200 22', preserveAspectRatio: 'none', 'aria-hidden': 'true' },
    s('line', { x1: 100, x2: 100, y1: -9, y2: 31, stroke: 'var(--line)', 'vector-effect': 'non-scaling-stroke' }),
    s('rect', { x: Math.min(x(value), 100), y: 5, width, height: 12, fill: value >= 0 ? 'var(--good)' : 'var(--bad)' }));
}

/** Table of what each player and each correction adds to the net rating. */
export function contributions(league, r, record) {
  const players = [...r.five].sort((a, b) => league.o[b] + league.d[b] - league.o[a] - league.d[a]);
  const values = players.flatMap((i) => [league.o[i], league.d[i]]).concat(Object.values(r.parts));
  const reach = Math.max(5, ...values.map(Math.abs));
  const cell = (v) => h('td', { class: 'withbar' }, h('div', null, h('span', null, signed(v)), bar(v, reach)));
  const row = (name, o, d, total, note) => h('tr', null,
    h('td', null, name, note && h('small', null, note)), o === null ? h('td') : cell(o), d === null ? h('td') : cell(d),
    h('td', { class: 'number strong' }, signed(total)));
  const extra = (name, part, note) => row(name, part, null, part, note);
  return h('div', null,
    h('h2', null, 'Where the number comes from'),
    h('p', { class: 'lead-in' }, record),
    h('div', { class: 'scroll' }, h('table', { class: 'sum' },
      h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'Player'), h('th', { scope: 'col' }, 'Offence'), h('th', { scope: 'col' }, 'Defence'), h('th', { scope: 'col', class: 'number' }, 'Total'))),
      h('tbody', null,
        players.map((i) => row(league.name(i), league.o[i], league.d[i], league.o[i] + league.d[i])),
        extra('Sharing one ball', r.parts.usage, `Together they are used to ${r.usage.toFixed(0)}% of the shots and turnovers`),
        extra('First option', r.parts.first, `${league.short(r.leader)} is used to ${r.top.toFixed(0)}% alone. Somebody has to create the shots`),
        extra('Diminishing returns', r.parts.surplus, 'The strongest attacks add up to less than their parts')),
      h('tfoot', null, h('tr', null, h('td', null, 'Net rating'), h('td', { class: 'withbar' }, h('div', null, h('span', null, signed(r.offence)))), h('td', { class: 'withbar' }, h('div', null, h('span', null, signed(r.defence)))), h('td', { class: 'number' }, signed(r.net)))))),
    r.extrapolated && h('p', { class: 'note' }, 'Hardly any real five has shared the ball like this, so this rating goes beyond the evidence.'));
}
