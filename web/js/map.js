// Where five players shoot from: their dots on one court, and their habits in numbers.

import { h, s, $$, percent } from './dom.js';
import { field, glow } from './colour.js';
import { dots, lines, play, sized } from './court.js';
import { face } from './poster.js';

export function shotMap(app) {
  const { league } = app;
  const canvas = h('canvas', { 'aria-hidden': 'true' });
  const sheet = s('svg', { 'aria-hidden': 'true' });
  const plot = h('div', { class: 'floor' }, canvas, sheet);
  const table = h('table');
  const text = h('p');
  const root = h('section', { class: 'where', 'aria-label': 'Where they shoot from' },
    h('div', { class: 'wrap' }, plot, h('div', { class: 'habits' }, h('h2', null, 'Where they shoot from'), text, table)));
  let five = [], shots = null, chosen = null, drawn = false, ctx, box, stop = () => {};

  function draw(progress) {
    if (!ctx || !shots) return;
    ctx.clearRect(0, 0, box.width, box.height);
    for (const i of five) {
      const lit = chosen === null || chosen === i;
      dots(ctx, shots.of(i), { ...box, colour: glow(league.teams[league.players.team[i]]), strength: lit ? 1 : 0.1, progress });
    }
  }

  function fit() {
    const width = plot.clientWidth;
    if (!width) return;
    const foot = width / 52, height = Math.round(foot * 37);
    plot.style.height = `${height}px`;
    box = { width, height, x: width / 2, y: foot * 6.4, foot, up: -1 };
    ctx = sized(canvas, width, height);
    sheet.setAttribute('viewBox', `0 0 ${width} ${height}`);
    sheet.replaceChildren(lines(box));
    draw(1);
  }

  function light(i) {
    chosen = i;
    for (const row of $$('tbody tr[data-player]', table)) row.classList.toggle('dimmed', i !== null && Number(row.dataset.player) !== i);
    draw(1);
  }

  function fill() {
    const share = (v, name) => h('td', { class: `number ${name}` }, percent(v));
    const habits = five.map((i) => shots.habits(i));
    const used = five.reduce((sum, i) => sum + league.usage[i], 0);
    // a player who is used more also shoots more, so the five together are weighted by usage
    const mean = (key) => habits.reduce((sum, own, k) => sum + own[key] * league.usage[five[k]], 0) / used;
    const { rim, three } = shots.league;
    text.textContent = `The last ${shots.last} shots of each player. Bright dots went in.`;
    table.replaceChildren(
      h('thead', null, h('tr', null, h('th', { scope: 'col' }, h('span', { class: 'hidden' }, 'Player')),
        ['At the rim', 'In between', 'Threes'].map((name) => h('th', { scope: 'col', class: 'number' }, name)))),
      h('tbody', null, five.map((i, k) => h('tr', { 'data-player': String(i), onpointerenter: () => light(i), onpointerleave: () => light(null) },
        h('td', null, h('span', null, face(league, i), league.short(i))), share(habits[k].rim), share(1 - habits[k].rim - habits[k].three), share(habits[k].three)))),
      h('tfoot', null,
        h('tr', null, h('td', null, 'These five'), share(mean('rim')), share(1 - mean('rim') - mean('three')), share(mean('three'))),
        h('tr', { class: 'league' }, h('td', null, 'League'), share(rim), share(1 - rim - three), share(three))));
  }

  new ResizeObserver(fit).observe(plot);
  app.shots().then((all) => {
    shots = all;
    if (five.length) root.show(five);
  }, () => root.remove());

  /** Another five; the dots fly out from the basket. */
  root.show = (next) => {
    if (drawn && next.every((i) => five.includes(i))) return;
    five = [...next];
    chosen = null;
    root.style.setProperty('--field', app.team ? field(app.team) : '#1b1d20');
    if (!shots) return;
    drawn = true;
    fill();
    stop();
    stop = play(draw, 900);
  };
  return root;
}
