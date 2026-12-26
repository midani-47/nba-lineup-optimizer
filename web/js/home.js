// The home page: one five that surprises and the reason for it, thirty teams to choose from, and what
// the data say. Every number and every name is worked out from the current data.

import * as E from './engine.js';
import { h, s, calm, percent, plain, signed, thousands } from './dom.js';
import { field, hueOf } from './colour.js';
import { fit, line, scale } from './charts.js';
import { arrange, glimpse, poster } from './poster.js';
import { exampleLead, leadChart, luckChart, optionChart } from './evidence.js';

const SURE = 0.8; // how sure the model has to be before the headline makes its claim

const REASONS = {
  usage: 'five players share one ball',
  first: 'somebody has to create the shots',
  surplus: 'the strongest attacks add up to less than their parts',
};

const listed = (words) => (words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`);

/** Two fives: what their ratings add up to, and what they are worth together. */
function crossing(ours, stars) {
  return fit((width) => {
    const height = 286, left = 84, right = width - 84;
    const values = [ours.sum, ours.net, stars.sum, stars.net];
    const Y = scale(Math.min(...values), Math.max(...values), height - 34, 76);
    const rows = [[stars, 'Five best players', 'theirs', -12], [ours, 'Best five', 'ours', 26]];
    return s('svg', {
      class: 'chart crossing', width, height, viewBox: `0 0 ${width} ${height}`, role: 'img',
      'aria-label': rows.map(([r, name]) => `${name}: ratings added up ${signed(r.sum)}, worth together ${signed(r.net)}`).join('. '),
    },
    s('text', { x: 0, y: 14 }, 'Ratings added up'),
    s('text', { x: width, y: 14, 'text-anchor': 'end' }, 'Worth together'),
    [left, right].map((x) => s('line', { x1: x, x2: x, y1: 34, y2: height - 6, class: 'grid' })),
    rows.map(([r, name, kind, gap]) => s('g', { class: kind },
      line([[left, Y(r.sum)], [right, Y(r.net)]], 'way'),
      s('circle', { cx: left, cy: Y(r.sum), r: 5 }), s('circle', { cx: right, cy: Y(r.net), r: 5 }),
      s('text', { x: left - 14, y: Y(r.sum) + 9, 'text-anchor': 'end', class: 'figure' }, signed(r.sum)),
      s('text', { x: right + 14, y: Y(r.net) + 9, class: 'figure' }, signed(r.net)),
      s('text', { x: left + 14, y: Y(r.sum) + gap, class: 'label' }, name))));
  });
}

export function homeView(app) {
  const { league } = app;
  const p = league.players;
  const total = (i) => league.o[i] + league.d[i];
  const name = (i) => league.short(i, true);
  const everyone = Array.from({ length: league.size }, (_, i) => i).sort((a, b) => total(b) - total(a));
  const free = everyone.filter((i) => league.available(i));
  const five = arrange(league, E.bestOfLeague(league, { pool: free, top: 1 }).found[0].five);
  const stars = free.slice(0, 5);
  const ours = E.rate(league, five), theirs = E.rate(league, stars);
  const { gain, better } = E.compare(league, five, stars);
  const stay = stars.filter((i) => !five.includes(i)), come = five.filter((i) => !stars.includes(i));
  const court = (code, list) => `#lineup/${code}/${list.map((i) => p.id[i]).join('-')}`;

  // ------------------------------------------------------------------ the five

  const exhibits = h('div', { class: 'exhibits' }, five.map((i, k) => h('a', { class: 'exhibit', href: `#players/${p.id[i]}`, 'aria-label': `${league.name(i)}, rated ${signed(total(i))}` },
    poster(app, i, { step: k }, h('b', { class: 'rate' }, signed(total(i)))),
    h('span', { class: 'caption' }, h('strong', null, p.last[i]), h('small', null, [p.first[i], league.teams[p.team[i]].city].filter(Boolean).join(', '))))));
  const faces = h('button', { class: 'plainbutton under', type: 'button', onclick: () => {
    faces.textContent = exhibits.classList.toggle('faceless') ? 'Show the faces' : 'Hide the faces';
  } }, 'Hide the faces');

  const range = [-1.2816, 1.2816].map((z) => signed(ours.net + z * ours.sd));
  const reasons = Object.keys(REASONS).filter((key) => ours.parts[key] - theirs.parts[key] > 0.5).map((key) => REASONS[key]);
  const verdict = h('section', { class: 'wrap verdict' },
    h('div', { class: 'worth' },
      h('p', { class: 'huge' }, signed(ours.net)),
      h('p', null, `points per 100 possessions is what these five would be worth together against an average five. 80% sure: ${range[0]} to ${range[1]}. Injured players are left out.`),
      h('a', { class: 'button', href: court('NBA', five) }, 'Open this five')),
    stay.length > 0 && h('div', { class: 'why' },
      h('h2', null, 'Why not the five best players?'),
      h('p', null, `Rated one by one, ${listed(stay.map(name))} ${stay.length > 1 ? 'are' : 'is'} better than ${listed(come.map(name))}.`,
        reasons.length > 0 && ` But ${listed(reasons)}.`,
        ` Together the five best players would be worth ${plain(gain)} points less, and the model is ${percent(Math.min(better, 0.99))} sure that they are the weaker five.`),
      crossing(ours, theirs)));

  // ------------------------------------------------------------------ the teams

  // around the colour wheel from red to purple, the black teams last
  const place = ({ colors: [main] }) => {
    const { chroma, hue } = hueOf(main);
    return chroma < 0.03 ? 9 : (hue + 2 * Math.PI + 0.4) % (2 * Math.PI);
  };
  const tiles = [...league.teams].sort((a, b) => place(a) - place(b) || a.name.localeCompare(b.name)).map((team, k) => {
    const star = team.best.five.reduce((a, b) => (total(b) > total(a) ? b : a));
    const look = () => glimpse(league, star, tile);
    const tile = h('a', { class: 'tile', href: court(team.code, team.best.five), style: { background: field(team, k) }, onpointerenter: look, onfocus: look },
      h('small', null, team.city), h('strong', null, team.name), h('b', null, signed(team.best.net)));
    return tile;
  });
  const teams = h('section', { class: 'teams', tabindex: '-1', 'aria-labelledby': 'teams' },
    h('div', { class: 'wrap head' }, h('div', null, h('h2', { id: 'teams' }, 'Choose a team'),
      h('p', null, 'The number is what the best five of today\u2019s available players would be worth, in points per 100 possessions.'))),
    h('div', { class: 'mosaic' }, tiles));
  const choose = () => {
    teams.scrollIntoView({ behavior: calm() ? 'auto' : 'smooth' });
    teams.focus({ preventScroll: true });
  };

  // ------------------------------------------------------------------ what the data say

  const findings = h('section', { class: 'wrap section findings-home' });
  const proof = h('span', null, 'How the model did on games it had never seen.');
  app.load('evidence').then((e) => {
    const { returns: { all: r }, chemistry: ch, calibration, ladder, audits } = e;
    const lead = exampleLead(e);
    const possessions = audits.reduce((sum, a) => sum + a.possessions, 0);
    const finding = (title, text, chart) => h('article', { class: 'proof' }, h('h3', null, title), h('p', null, text), chart);
    findings.append(
      h('h2', null, `What ${(possessions / 1e6).toFixed(1)} million possessions say`),
      h('div', { class: 'three' },
        finding('Leads melt', `With a lead of ${lead.name} a side plays ${plain(lead.cost)} points per 100 below its rating. The further ahead, the more it loses.`, leadChart(e)),
        finding('Somebody has to create the shots', `A five without a first option falls short of its ratings. Ten points more usage at the top are worth ${plain(10 * r.first)} points per 100.`, optionChart(e)),
        finding('A hot start is mostly luck', `How far a five beat the prediction in one stretch of a season says almost nothing about the next: the correlation is ${plain(ch.surprise, 2)}.`, luckChart(e))));
    const { games } = ladder.find((l) => l.model === 'full').test;
    proof.textContent = `Tested on ${thousands(games)} games it had never seen. For every point that a change of five promised, ${calibration.inside.slope.toFixed(2)} points were delivered.`;
  }, () => findings.remove());

  // ------------------------------------------------------------------ the other views

  const rise = (t) => t.best.rotation - t.recent.net;
  const [needy] = [...league.teams].sort((a, b) => rise(b) - rise(a));
  const strongest = [...league.teams].sort((a, b) => b.best.rotation - a.best.rotation).slice(0, 3);
  const views = [
    [`#rotation/${needy.code}`, 'Rotation', `Who plays when, for all 48 minutes. The best plan for the ${needy.name} would beat their last ${needy.recent.games} games by ${plain(rise(needy))} points per 100.`],
    ['#league', 'League', `What every team is worth, and could be. The strongest today: ${listed(strongest.map((t) => `${t.name} (${signed(t.best.rotation)})`))}.`],
    ['#players', 'Players', `What each of ${league.size} players adds. ${name(everyone[0])} leads with ${signed(total(everyone[0]))}, ahead of ${listed(everyone.slice(1, 3).map(name))}.`],
    ['#evidence', 'Evidence', proof],
  ];

  return h('div', { class: 'home' },
    h('section', { class: 'lead' },
      h('h1', null, stay.length > 0 && better > SURE ? 'The best five is not the five best players' : 'Which five should be on the court?'),
      h('div', null,
        h('p', null, 'Put any five NBA players on the court and see what they are worth together, how sure that is, and who would make them better.'),
        h('div', { class: 'actions' },
          h('a', { class: 'button main', href: court('NBA', five) }, 'Build a five'),
          h('button', { class: 'button', type: 'button', onclick: choose }, 'Choose a team')))),
    exhibits,
    h('p', { class: 'wrap legend-home' }, h('span', null,
      'The number is what a player adds, in points per 100 possessions. Every dot is one of the last 400 shots',
      h('span', { class: 'with' }, ', with the basket at the face: bright ones went in, and threes form the ring above the head. '),
      h('span', { class: 'without' }, '. Bright ones went in. '), faces)),
    verdict, teams, findings,
    h('section', { class: 'wrap section index' }, h('h2', { class: 'hidden' }, 'More to see'),
      views.map(([href, title, text]) => h('a', { href }, h('strong', null, title), h('span', null, text)))));
}
