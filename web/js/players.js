// The players view: everybody on one map, and one player in detail.

import * as E from './engine.js';
import { h, s, put, signed, tipAt, hideTip, day, feet, keepFocus } from './dom.js';
import { strong } from './colour.js';
import { fit, frame, line, scale } from './charts.js';
import { poster } from './poster.js';
import { ALL, teamPicker } from './pickers.js';

const Z80 = 1.2816;
const FIRST_ROWS = 25;

const COLUMNS = [
  ['Offence', (l, i) => l.o[i], signed],
  ['Defence', (l, i) => l.d[i], signed],
  ['Total', (l, i) => l.o[i] + l.d[i], signed],
  ['Uses', (l, i) => l.usage[i], (v) => `${v.toFixed(0)}%`],
  ['Minutes', (l, i) => l.players.mpg[i] ?? 0, (v) => v.toFixed(0)],
];

const ordinal = (n) => `${n}${n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th'}`;

export function playersView(app) {
  const { league, state } = app;
  const p = league.players;
  const everyone = Array.from({ length: league.size }, (_, i) => i);
  const total = (i) => league.o[i] + league.d[i];
  const byTotal = [...everyone].sort((a, b) => total(b) - total(a));
  state.player ??= byTotal[0];
  let focusTeam = ALL, sortBy = 2, long = false, past = null;

  // a player belongs to the regulars if the minutes are more than garbage time
  const regular = everyone.filter((i) => (p.mpg[i] ?? 0) >= 12 || p.usual[i] >= 12);
  const rank = (value, i) => regular.filter((q) => value(q) > value(i)).length + 1;
  const spread = (i) => Math.sqrt(league.cov(i, i) + league.cov(league.size + i, league.size + i) + 2 * league.cov(i, league.size + i));

  // ------------------------------------------------------------------ map

  const map = h('div', { class: 'map' });
  const card = h('aside', { class: 'card' });
  const said = h('p', { class: 'hidden', role: 'status' });
  const plot = fit((width) => drawMap(width));
  map.append(plot);

  function drawMap(width) {
    const small = width < 560;
    const height = Math.round(Math.min(Math.max(width * 0.74, 380), 660));
    // room for the ellipse of the best players at the upper and right edge
    const bounds = (v, room) => [Math.min(...v) - 0.7, Math.max(...v) + room];
    const f = frame({
      width, height, x: bounds(league.o, 1.7), y: bounds(league.d, 2.4), xStep: 2, yStep: 2,
      xTitle: 'Offence, points per 100 possessions', yTitle: 'Defence',
    });
    const { X, Y, x: [x0, x1], y: [y0, y1] } = f;
    // lines of equal total
    const contours = [];
    for (let t = -5; t <= 10; t += 5) {
      const a = Math.max(x0, t - y1), b = Math.min(x1, t - y0);
      if (a >= b) continue;
      contours.push(s('line', { x1: X(a), y1: Y(t - a), x2: X(b), y2: Y(t - b), class: 'contour' }));
      contours.push(s('text', { x: X(a) + 6, y: Y(t - a) + 13, class: 'faint' }, t ? `total ${signed(t, 0)}` : 'total 0'));
    }
    const lit = (i) => focusTeam === ALL || p.team[i] === focusTeam;
    const ink = focusTeam === ALL ? 'var(--ink)' : strong(league.teams[focusTeam]);
    const dots = [...everyone].sort((a, b) => lit(a) - lit(b)).map((i) => s('circle', {
      cx: X(league.o[i]).toFixed(1), cy: Y(league.d[i]).toFixed(1), r: focusTeam !== ALL && lit(i) ? 6 : small ? 3 : 4,
      style: { fill: lit(i) ? ink : 'var(--ink)' }, class: focusTeam === ALL ? 'dim' : lit(i) ? 'lit' : 'far',
    }));

    // the chosen player: the true value lies inside the ellipse with a chance of 80%
    const i = state.player, r80 = Math.sqrt(-2 * Math.log(0.2));
    const [so, sd] = [Math.sqrt(league.cov(i, i)), Math.sqrt(league.cov(league.size + i, league.size + i))];
    const rho = league.cov(i, league.size + i) / (so * sd);
    const ring = Array.from({ length: 73 }, (_, k) => {
      const a = (k / 72) * 2 * Math.PI;
      const u = r80 * Math.cos(a), v = r80 * Math.sin(a);
      return `${X(league.o[i] + so * u).toFixed(1)},${Y(league.d[i] + sd * (rho * u + Math.sqrt(1 - rho * rho) * v)).toFixed(1)}`;
    });

    // names: the chosen one, then the best, as long as they do not collide
    const boxes = [];
    const names = [];
    const list = focusTeam === ALL ? byTotal.slice(0, small ? 9 : 26) : league.rosters[focusTeam].slice().sort((a, b) => total(b) - total(a));
    for (const q of [i, ...list.filter((v) => v !== i)]) {
      const text = league.short(q, true), w = text.length * 7.6 + 4;
      const [cx, cy] = [X(league.o[q]), Y(league.d[q])];
      const options = [[cx + 8, cy + 5, 'start', cx + 8], [cx - 8, cy + 5, 'end', cx - 8 - w], [cx, cy - 9, 'middle', cx - w / 2], [cx, cy + 19, 'middle', cx - w / 2]];
      for (const [tx, ty, anchor, left] of options) {
        const box = [left, ty - 13, left + w, ty + 3];
        if (box[0] < f.left || box[2] > width - 4 || box[1] < 2 || boxes.some((b) => box[0] < b[2] && b[0] < box[2] && box[1] < b[3] && b[1] < box[3])) continue;
        boxes.push(box);
        names.push(s('text', { x: tx, y: ty, 'text-anchor': anchor, class: q === i ? 'label strong' : 'label' }, text));
        break;
      }
    }
    const near = (event) => {
      const box = f.node.getBoundingClientRect();
      const [mx, my] = [((event.clientX - box.left) * width) / box.width, ((event.clientY - box.top) * height) / box.height];
      let found = null, best = 26 ** 2;
      for (const q of everyone) {
        const distance = (X(league.o[q]) - mx) ** 2 + (Y(league.d[q]) - my) ** 2;
        if (distance < best) [best, found] = [distance, q];
      }
      return found;
    };
    f.node.append(
      ...contours, ...dots,
      s('polygon', { points: ring.join(' '), class: 'ring' }),
      s('circle', { cx: X(league.o[i]), cy: Y(league.d[i]), r: 7, class: 'chosen' }), ...names);
    f.node.setAttribute('role', 'img');
    f.node.setAttribute('aria-label', 'Map of all players by offence and defence. The table below holds the same numbers.');
    f.node.addEventListener('pointermove', (event) => {
      const q = near(event);
      f.node.style.cursor = q === null ? '' : 'pointer';
      if (q === null) hideTip();
      else tipAt(event.clientX, event.clientY, [h('strong', null, `${league.name(q)}, ${league.teams[p.team[q]].code}`),
        `Offence ${signed(league.o[q])}, defence ${signed(league.d[q])}, total ${signed(total(q))}`]);
    });
    f.node.addEventListener('pointerleave', hideTip);
    f.node.addEventListener('click', (event) => {
      const q = near(event);
      if (q !== null) choose(q);
    });
    return f.node;
  }

  // ------------------------------------------------------------------ one player

  function choose(i) {
    state.player = i;
    app.remember();
    plot.redraw();
    drawCard();
    drawTable();
    said.textContent = `${league.name(i)}: ${signed(total(i))} points per 100 possessions`;
  }

  /** What the box score alone suggests, and where the scoreboard moves it. */
  function steps(i) {
    const rows = [['Offence', p.eo[i], league.o[i], league.sd[i], 'attack'], ['Defence', p.ed[i], league.d[i], league.sd[league.size + i], 'guard']];
    const reach = Math.max(6, ...rows.map(([, , v, sd]) => Math.abs(v) + 1.3 * sd));
    return fit((width) => {
      const X = scale(-reach, reach, 74, width - 10);
      return s('svg', { class: 'chart', width, height: 112, viewBox: `0 0 ${width} 112`, role: 'img', 'aria-label': rows.map(([name, e, v]) => `${name}: box score ${signed(e)}, final rating ${signed(v)}`).join('. ') },
        s('line', { x1: X(0), x2: X(0), y1: 4, y2: 84, class: 'zero' }),
        rows.map(([name, expected, value, sd, tint], k) => {
          const y = 24 + 40 * k;
          return [
            s('text', { x: 0, y: y + 5, class: 'label' }, name),
            s('line', { x1: X(value - Z80 * sd), x2: X(value + Z80 * sd), y1: y, y2: y, class: `whisker ${tint}` }),
            s('circle', { cx: X(expected), cy: y, r: 5, class: 'open' }),
            s('circle', { cx: X(value), cy: y, r: 6.5, class: `fill-${tint}` })];
        }),
        [-5, 0, 5].map((t) => s('text', { x: X(t), y: 104, 'text-anchor': 'middle' }, t ? signed(t, 0) : '0')));
    });
  }

  function pastChart(i) {
    const track = past?.players[p.id[i]];
    if (!track || track.length < 3) return null;
    const time = (k) => new Date(past.dates[k]).getTime();
    const points = track.map(([k, o, d]) => [time(k), o, d, o + d]);
    const now = new Date(league.meta.through).getTime();
    points.push([now, league.o[i], league.d[i], total(i)]);
    const values = points.flatMap(([, ...v]) => v);
    return fit((width) => {
      const height = 220;
      const first = new Date(points[0][0]), start = new Date(Date.UTC(first.getUTCFullYear(), 0, 1)).getTime();
      const years = [];
      for (let y = first.getUTCFullYear(); y <= new Date(now).getUTCFullYear(); y++) years.push(Date.UTC(y, 0, 1));
      const f = frame({
        width, height, x: [Math.min(start, points[0][0]), now], y: [Math.min(-2, ...values) - 0.5, Math.max(4, ...values) + 0.5], yStep: 4,
        xTicks: years.filter((_, k) => years.length < 7 || k % 2 === 0), xWrite: (t) => String(new Date(t).getUTCFullYear()), right: 74, bottom: 30, left: 38,
      });
      const ends = [['Offence', 1, 'attack'], ['Defence', 2, 'guard'], ['Total', 3, 'whole']].map(([name, k, tint]) => ({ name, k, tint, y: f.Y(points[points.length - 1][k]) })).sort((a, b) => a.y - b.y);
      ends.forEach((e, k) => { if (k) e.y = Math.max(e.y, ends[k - 1].y + 17); });
      f.node.append(...ends.map(({ k, tint }) => line(points.map((q) => [f.X(q[0]), f.Y(q[k])]), `stroke-${tint}`)),
        ...ends.map(({ name, y, tint }) => s('g', null, s('circle', { cx: width - 66, cy: y, r: 4, class: `fill-${tint}` }), s('text', { x: width - 58, y: y + 5, class: 'label' }, name))));
      const spot = s('line', { y1: f.top, y2: height - f.bottom, class: 'cross', visibility: 'hidden' });
      f.node.append(spot);
      f.node.addEventListener('pointermove', (event) => {
        const box = f.node.getBoundingClientRect();
        const near = points.reduce((a, b) => (Math.abs(f.X(b[0]) - event.clientX + box.left) < Math.abs(f.X(a[0]) - event.clientX + box.left) ? b : a));
        spot.setAttribute('x1', f.X(near[0]));
        spot.setAttribute('x2', f.X(near[0]));
        spot.setAttribute('visibility', 'visible');
        tipAt(event.clientX, event.clientY, [h('strong', null, day(new Date(near[0]).toISOString().slice(0, 10))), `Offence ${signed(near[1])}, defence ${signed(near[2])}, total ${signed(near[3])}`]);
      });
      f.node.addEventListener('pointerleave', () => { spot.setAttribute('visibility', 'hidden'); hideTip(); });
      f.node.setAttribute('role', 'img');
      f.node.setAttribute('aria-label', `Rating of ${league.name(i)} since ${first.getUTCFullYear()}`);
      return f.node;
    });
  }

  let picture = null, pictured = null; // the picture stays while the card is filled again

  function drawCard() {
    const i = state.player, team = league.teams[p.team[i]];
    const isRegular = regular.includes(i);
    const facts = [p.position[i], feet(p.inches[i]), p.age[i] && `${Math.floor(p.age[i])} years`].filter(Boolean).join(', ');
    const played = p.gp[i] > 0;
    const sd = spread(i);
    const chart = pastChart(i);
    const goCourt = () => {
      app.setTeam(ALL);
      state.locked.add(i);
      const pool = everyone.filter((q) => league.available(q) || q === i);
      const best = E.bestOfLeague(league, { pool, locked: [i], top: 1, shape: state.shape });
      if (best.found.length) state.five = best.found[0].five;
      location.hash = app.address('lineup');
    };
    if (pictured !== i) {
      pictured = i;
      picture = poster(app, i, { room: 40 });
    }
    put(card, picture, h('h2', null, league.name(i)), h('p', { class: 'soft' }, `${team.city} ${team.name}, ${facts}`),
      h('div', { class: 'card-net' }, h('output', null, signed(total(i))),
        h('p', null, `points per 100 possessions. 80% sure: ${signed(total(i) - Z80 * sd)} to ${signed(total(i) + Z80 * sd)}.`,
          isRegular && ` ${ordinal(rank(total, i))} of ${regular.length} regular players, ${ordinal(rank((q) => league.o[q], i))} in offence, ${ordinal(rank((q) => league.d[q], i))} in defence.`)),
      h('h3', null, 'How the rating comes about'),
      h('p', { class: 'soft small' }, 'Open circle: what the box score suggests. Full circle: after the scoreboard with and without the player on court. The line covers the true value with a chance of 80%.'),
      steps(i),
      chart && h('h3', null, 'Over the years'), chart,
      h('h3', null, 'This season'),
      h('p', null, played
        ? `${p.pts[i].toFixed(1)} points, ${p.reb[i].toFixed(1)} rebounds, ${p.ast[i].toFixed(1)} assists, ${p.stl[i].toFixed(1)} steals and ${p.blk[i].toFixed(1)} blocks in ${p.mpg[i].toFixed(0)} minutes over ${p.gp[i]} games${p.ts[i] === null ? '' : `, with ${p.ts[i].toFixed(0)}% true shooting`}. Uses ${league.usage[i].toFixed(0)}% of possessions while on court.`
        : 'No game yet this season.'),
      p.seen[i] < 1000 && h('p', { class: 'note' }, 'Few possessions so far. The rating leans on what is typical for such players.'),
      h('div', { class: 'actions' },
        h('button', { class: 'button main', type: 'button', onclick: goCourt }, `Best five around ${p.last[i]}`),
        h('button', { class: 'button', type: 'button', onclick: () => { app.setTeam(p.team[i]); location.hash = app.address('rotation'); } }, `${team.name} rotation`)));
  }

  // ------------------------------------------------------------------ table

  const table = h('div');
  const drawTable = () => keepFocus(table, fillTable);
  function fillTable() {
    const [, value] = COLUMNS[sortBy];
    const rows = everyone.filter((i) => focusTeam === ALL || p.team[i] === focusTeam).sort((a, b) => value(league, b) - value(league, a));
    const seen = long || focusTeam !== ALL ? rows : rows.slice(0, FIRST_ROWS);
    put(table,
      h('div', { class: 'scroll' }, h('table', { class: 'ranking' },
        h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'Player'), h('th', { scope: 'col', class: 'wide' }, 'Team'),
          COLUMNS.map(([name], k) => h('th', { scope: 'col', class: 'number', 'aria-sort': k === sortBy ? 'descending' : 'none' },
            h('button', { type: 'button', class: 'plainbutton', 'data-key': `sort-${k}`, onclick: () => ((sortBy = k), drawTable()) }, name))),
          h('th', { scope: 'col', class: 'number wide' }, '80% range of the total'))),
        h('tbody', null, seen.map((i) => {
          const sd = spread(i);
          return h('tr', { class: `link${i === state.player ? ' current' : ''}`, onclick: () => { choose(i); card.scrollIntoView({ block: 'nearest' }); } },
            h('td', null, h('button', { type: 'button', class: 'plainbutton', 'data-key': `row-${i}` }, league.name(i))), h('td', { class: 'wide soft' }, league.teams[p.team[i]].code),
            COLUMNS.map(([, get, write], k) => h('td', { class: `number${k === 2 ? ' strong' : ''}` }, write(get(league, i)))),
            h('td', { class: 'number wide soft' }, `${signed(total(i) - Z80 * sd)} to ${signed(total(i) + Z80 * sd)}`));
        })))),
      seen.length < rows.length && h('button', { class: 'button', type: 'button', style: { 'margin-top': '16px' }, onclick: () => ((long = true), drawTable()) }, `Show all ${rows.length} players`));
  }

  // ------------------------------------------------------------------ page

  const names = new Map(everyone.map((i) => [`${league.name(i)}, ${league.teams[p.team[i]].code}`, i]));
  const find = h('input', {
    type: 'search', list: 'all-players', placeholder: 'Find a player', 'aria-label': 'Find a player', class: 'find',
    oninput: () => { if (names.has(find.value)) { choose(names.get(find.value)); find.value = ''; } },
  });
  const filter = teamPicker({ league, state: { team: focusTeam } }, {
    all: true, label: 'Highlight a team',
    onchange: (t) => {
      focusTeam = t;
      if (t !== ALL && p.team[state.player] !== t) state.player = [...league.rosters[t]].sort((a, b) => total(b) - total(a))[0];
      choose(state.player);
    },
  });
  drawCard();
  drawTable();
  app.load('history').then((data) => { past = data; drawCard(); }).catch(() => { /* the card works without the past */ });
  app.remember();
  return h('div', null,
    h('section', { class: 'section wrap' },
      h('div', { class: 'head' },
        h('div', null, h('h1', null, 'What each player adds'),
          h('p', null, 'Points per 100 possessions compared with an average player, everything else equal: teammates and opponents are taken into account.')),
        h('div', { class: 'actions' }, filter, find, h('datalist', { id: 'all-players' }, [...names.keys()].sort().map((n) => h('option', { value: n }))))),
      said,
      h('div', { class: 'mapgrid' }, map, card, h('div', { class: 'everyone' }, h('h2', null, 'All players'), table))));
}
