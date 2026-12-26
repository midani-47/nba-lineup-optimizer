// The league view: what every team gets out of its players, and what it could get.

import { h, signed, tone, tip } from './dom.js';
import { field } from './colour.js';
import { face } from './poster.js';

const ORDERS = [
  ['best', 'Best rotation', (r) => r.best],
  ['gain', 'Room to improve', (r) => r.gain],
  ['now', 'Last games', (r) => r.now],
  ['hurt', 'Hurt by injuries', (r) => r.hurt],
];

const badge = (team) => h('i', { class: 'chip', style: { background: field(team) } }, team.code);

export function leagueView(app) {
  const { league } = app;
  const rows = league.teams.map((team, index) => ({
    index, team, now: team.recent.net, best: team.best.rotation, healthy: team.best.healthy,
    gain: team.best.rotation - team.recent.net, hurt: Math.max(0, team.best.healthy - team.best.rotation), sd: team.best.gain_sd,
  }));
  const values = rows.flatMap((r) => [r.now, r.best, r.healthy]);
  const low = Math.floor(Math.min(...values) / 5) * 5, high = Math.ceil(Math.max(...values) / 5) * 5;
  const at = (v) => `${((100 * (v - low)) / (high - low)).toFixed(2)}%`;
  const ticks = [];
  for (let t = low; t <= high; t += 5) ticks.push(t);

  let order = 'best';
  const table = h('div', { class: 'dumbbells', role: 'table', 'aria-label': 'Net rating of every team: last games, best rotation, everybody healthy' });
  const buttons = ORDERS.map(([key, label]) => h('button', {
    type: 'button', 'aria-pressed': String(key === order),
    onclick: () => {
      order = key;
      buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(ORDERS[i][0] === key)));
      draw();
    },
  }, label));

  const open = (r) => {
    app.setTeam(r.index);
    location.hash = app.address('rotation');
  };

  function line(r) {
    const { team } = r;
    const [from, to] = [Math.min(r.now, r.best), Math.max(r.now, r.best)];
    const words = [
      h('strong', null, `${team.city} ${team.name}`),
      `Last ${team.recent.games} games ${signed(r.now)}, best with the players available ${signed(r.best)}, everybody healthy ${signed(r.healthy)}.`,
      h('div', null, `Season so far: ${team.won} wins, ${team.lost} losses, real net rating ${signed(team.net)}.`)];
    return tip(h('div', { class: 'team-row', role: 'row', tabindex: '0', onclick: () => open(r), onkeydown: (e) => e.key === 'Enter' && open(r) },
      h('span', { class: 'team-name', role: 'cell' },
        badge(team),
        h('b', null, team.name), h('small', null, `${team.won}-${team.lost}`)),
      h('span', { class: 'track', role: 'cell' },
        h('span', { class: 'hidden' }, `last games ${signed(r.now)}, best rotation ${signed(r.best)}, healthy ${signed(r.healthy)}`),
        h('i', { class: 'zero', style: { left: at(0) } }),
        h('i', { class: `join ${tone(r.gain)}`, style: { left: at(from), right: `${100 - parseFloat(at(to))}%` } }),
        h('i', { class: 'dot healthy', style: { left: at(r.healthy) } }),
        h('i', { class: 'dot now', style: { left: at(r.now) } }),
        h('i', { class: 'dot best', style: { left: at(r.best) } })),
      h('span', { class: 'gain', role: 'cell' }, h('b', null, signed(r.gain)), h('small', null, ` ± ${r.sd.toFixed(1)}`))), () => words);
  }

  function draw() {
    const value = ORDERS.find(([key]) => key === order)[2];
    const sorted = [...rows].sort((a, b) => value(b) - value(a));
    table.replaceChildren(
      h('div', { class: 'team-row scale', 'aria-hidden': 'true' }, h('span'),
        h('span', { class: 'track' }, ticks.map((t) => h('span', { style: { left: at(t) } }, t ? signed(t, 0) : '0'))), h('span', { class: 'gain' }, 'Gain')),
      ...sorted.map(line));
  }

  const top = (key, sign = 1) => {
    const value = ORDERS.find(([k]) => k === key)[2];
    return [...rows].sort((a, b) => value(b) - value(a)).slice(0, 3).map((r) => `${r.team.name} (${signed(sign * value(r))})`).join(', ');
  };
  const fives = [...rows].sort((a, b) => b.team.best.net - a.team.best.net);
  const openFive = (r) => {
    app.setTeam(r.index);
    app.state.five = [...r.team.best.five];
    location.hash = app.address('lineup');
  };
  draw();
  return h('div', null,
    h('section', { class: 'section wrap' },
      h('div', { class: 'head' },
        h('div', null,
          h('h1', null, 'How good each team is, and could be'),
          h('p', null, 'Points per 100 possessions against an average team, as the model rates the players. Select a team to open its rotation.')),
        h('div', { class: 'segments', role: 'group', 'aria-label': 'Sort by' }, buttons)),
      h('ul', { class: 'findings' },
        h('li', null, h('strong', null, 'Most room to improve: '), top('gain'), '.'),
        h('li', null, h('strong', null, 'Hurt most by injuries: '), top('hurt', -1), '.')),
      h('div', { class: 'legend', 'aria-hidden': 'true' },
        h('span', null, h('i', { class: 'dot now' }), `Last ${rows[0].team.recent.games} games, minutes as they were`),
        h('span', null, h('i', { class: 'dot best' }), 'Best rotation with the players available'),
        h('span', null, h('i', { class: 'dot healthy' }), 'Best rotation with everybody healthy')),
      table,
      h('p', { class: 'soft small below' }, 'Gain is the difference between the first two, with its standard error. Minutes stay inside the range that coaches use in the playoffs. Where the best rotation is worse than the last games, players who took part in them are now out.')),
    h('section', { class: 'section wrap' },
      h('div', { class: 'head' }, h('div', null,
        h('h2', null, 'The best five of every team'),
        h('p', null, 'Out of the players available today. Select one to see it on the court.'))),
      h('div', { class: 'fivegrid' }, fives.map((r) => {
        const five = [...r.team.best.five].sort((a, b) => league.o[b] + league.d[b] - league.o[a] - league.d[a]);
        return h('button', { type: 'button', class: 'fivecard', onclick: () => openFive(r) },
          h('strong', null, r.team.name),
          h('span', { class: 'faces' }, five.map((i) => face(league, i))),
          h('span', { class: 'names' }, five.map((i) => league.short(i)).join(', ')),
          h('b', null, signed(r.team.best.net)));
      }))));
}
