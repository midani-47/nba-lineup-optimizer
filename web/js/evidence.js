// The evidence view: how well the model did on games it had never seen, and where it falls short.
// Every number on this page comes from data/evidence.json, which `lineuplab train` writes.

import { h, s, put, signed, plain, percent, thousands, day, feet, tip } from './dom.js';
import { fit, frame, line, scale, whole } from './charts.js';

const pm = (value, se, digits = 1) => `${signed(value, digits)}\u00a0±\u00a0${se.toFixed(digits)}`; // never broken over two lines
const season = (y) => `${y - 1}-${String(y % 100).padStart(2, '0')}`;
const span = (seasons) => `${season(seasons[0])} to ${season(seasons[seasons.length - 1])}`;
const range = (from, to, step) => Array.from({ length: Math.round((to - from) / step) + 1 }, (_, k) => from + k * step);

// ------------------------------------------------------------------------------ building blocks

const grid = (head, rows) => h('div', { class: 'scroll' }, h('table', null,
  h('thead', null, h('tr', null, head.map((t, k) => h('th', { scope: 'col', class: k ? 'number' : '' }, t)))),
  h('tbody', null, rows.map((r) => h('tr', null, r.map((c, k) => h('td', { class: k ? 'number' : '' }, c)))))));

/** The numbers behind a chart, for a closer look and for screen readers. */
const numbers = (head, rows, title = 'Show the numbers') => h('details', { class: 'numbers' }, h('summary', null, title), grid(head, rows));

const proof = (title, text, ...rest) => h('article', { class: 'proof' }, h('h3', null, title), h('p', null, text), rest);

const section = (title, text, ...rest) => h('section', { class: 'section wrap' },
  h('div', { class: 'head' }, h('div', null, title, text && h('p', null, text))), rest);

/** Dots with 95% bars; optionally the line of perfect agreement or the curve that the model uses. */
function dots(points, { x, y, words, diagonal = false, curve = null, tall = 340, ...axes }) {
  return fit((width) => {
    const f = frame({ width, height: Math.min(tall, width * 0.95), x, y, ...axes });
    if (diagonal) {
      const [a, b] = [Math.max(x[0], y[0]), Math.min(x[1], y[1])];
      f.node.append(s('line', { x1: f.X(a), y1: f.Y(a), x2: f.X(b), y2: f.Y(b), class: 'ideal' }));
    }
    if (curve) f.node.append(line(range(curve.from, curve.to, (curve.to - curve.from) / 80).map((v) => [f.X(v), f.Y(curve.at(v))]), 'stroke-whole thin'));
    f.node.setAttribute('role', 'img');
    f.node.setAttribute('aria-label', points.map(words).join('. '));
    const inside = (v) => Math.min(Math.max(v, y[0]), y[1]);
    for (const p of points) {
      f.node.append(tip(s('g', null,
        s('line', { x1: f.X(p.x), x2: f.X(p.x), y1: f.Y(inside(p.y - 1.96 * p.se)), y2: f.Y(inside(p.y + 1.96 * p.se)), class: 'bar95' }),
        s('circle', { cx: f.X(p.x), cy: f.Y(p.y), r: 5.5, class: 'fill-key' }),
        s('circle', { cx: f.X(p.x), cy: f.Y(p.y), r: 16, fill: 'transparent' })), () => words(p)));
    }
    return f.node;
  });
}

/** One line per entry, a dot for every value in it, all on one axis; `apart` sets the dots one below the other. */
function ranking(entries, { from = 0, to, step, ticks = whole, write, title, apart = 0, line = 40 }) {
  const longest = Math.max(...entries.map((e) => e.name.length));
  return fit((width) => {
    const small = width < 520;
    const left = small ? 0 : 7.2 * longest + 14, gap = small ? 54 + apart / 2 : line, right = write ? 62 : 14;
    const bottom = 6 + entries.length * gap;
    const X = scale(from, to, left + 8, width - right);
    const line95 = (v, y) => v.se && s('line', { x1: X(Math.max(v.value - 1.96 * v.se, from)), x2: X(Math.min(v.value + 1.96 * v.se, to)), y1: y, y2: y, class: `bar95 ${v.name || ''}` });
    return s('svg', { class: 'chart', width, height: bottom + 48, viewBox: `0 0 ${width} ${bottom + 48}`, role: 'img', 'aria-label': entries.map((e) => e.words).join('. ') },
      range(from, to, step).map((t) => [
        s('line', { x1: X(t), x2: X(t), y1: 6, y2: bottom, class: Math.abs(t) < 1e-9 ? 'zero' : 'grid' }),
        s('text', { x: X(t), y: bottom + 19, 'text-anchor': 'middle' }, ticks(t))]),
      s('text', { x: width - right, y: bottom + 41, 'text-anchor': 'end', class: 'title' }, title),
      entries.map((e, k) => {
        const y = 6 + gap * k + (small ? 36 + apart / 2 : line / 2);
        const values = (e.values || [e]).map((v, k, all) => ({ ...v, y: y + (k - (all.length - 1) / 2) * apart }));
        return tip(s('g', null,
          s('rect', { x: 0, y: 7 + gap * k, width, height: gap - 2, fill: 'transparent' }),
          s('text', { x: 0, y: small ? 27 + gap * k : y + 5, class: e.main ? 'label' : 'plain' }, e.name),
          !e.values && !e.se && s('line', { x1: X(Math.max(from, 0)), x2: X(e.value), y1: y, y2: y, class: e.main ? 'lead-line main' : 'lead-line' }),
          values.map((v) => line95(v, v.y)),
          values.map((v) => s('circle', { cx: X(v.value), cy: v.y, r: 6, class: e.values ? `fill-${v.name} ringed` : e.main ? 'fill-key' : 'fill-even' })),
          write && s('text', { x: width, y: y + 5, 'text-anchor': 'end', class: 'label' }, write(e.value))), () => e.words);
      }));
  });
}

// ----------------------------------------------------------------- charts that the home page shows too

const missed = (what, unit = '') => (p) => `${what} ${p.x.toFixed(0)}${unit}: ${pm(p.y, p.se)} against the simple sum, ${thousands(p.n)} possessions`;
const points = (list) => list.map((b) => ({ x: b.x, y: b.missed, se: b.se, n: b.possessions }));
const ahead = (b) => (b.to === null ? `${b.from} points or more` : `${b.from} to ${b.to} points`);

/** How a five does against the sum of its ratings, by the usage of its most used player. */
export function optionChart({ returns }) {
  const r = returns.all;
  return dots(points(returns.first), {
    x: [16, 38], y: [-4.5, 2.5], xStep: 5, yStep: 2, tall: 300, xWrite: (v) => `${v}%`, words: missed('First option used to', '%'),
    xTitle: 'Usage of the most used player', yTitle: 'Points per 100 against the simple sum', curve: { from: 17, to: 37, at: (u) => r.first * (Math.min(u, r.enough) - r.mean_first) },
  });
}

/** What the first stretch of a five says about its next one. */
export function luckChart({ chemistry: ch }) {
  return ranking([
    { name: 'What the model expects', value: ch.model, main: true, words: `The model: correlation ${ch.model.toFixed(3)}` },
    { name: 'The five\'s own record so far', value: ch.raw, words: `Record so far: correlation ${ch.raw.toFixed(3)}` },
    { name: 'Hidden chemistry so far', value: ch.surprise, words: `How far the five beat the prediction so far: correlation ${ch.surprise.toFixed(3)}` },
  ], { to: 0.3, step: 0.1, write: (v) => v.toFixed(2), ticks: (t) => (t ? t.toFixed(1) : '0'), title: 'Correlation with the next stretch' });
}

/** The lead around fifteen points, as an example. */
export const exampleLead = ({ leads }) => {
  const b = leads.curve.find(({ from, to }) => from <= 15 && to >= 15);
  return { name: ahead(b), cost: -b.net };
};

/** How a side does against its rating, by its lead. */
export function leadChart({ leads }) {
  return dots(leads.curve.map((b) => ({ name: ahead(b), x: b.lead, y: b.net, se: b.se, n: b.possessions })), {
    x: [0, 26], y: [-14, 2], xStep: 5, yStep: 4, tall: 300, xTitle: 'Points ahead', yTitle: 'Points per 100 against the rating, both ends together',
    words: (p) => `Ahead by ${p.name}: ${pm(p.y, p.se)} against the rating, ${thousands(p.n)} possessions`,
    curve: { from: 0, to: 26, at: (x) => 2 * leads.per_point * Math.min(x, leads.most) },
  });
}

// ----------------------------------------------------------------------------------- the proofs

function works(e) {
  const test = span(e.test_seasons), tuning = span(e.tuning_seasons);
  const { calibration: c, rules: { all, test: late }, win } = e;
  const full = e.ladder.find((l) => l.model === 'full').test;

  const agree = (p) => `Predicted ${signed(p.x)}, observed ${pm(p.y, p.se)}, ${thousands(p.n)} possessions`;
  const calibration = proof('A better five on paper is better on the floor',
    [`Every possession of ${test} falls into one of twelve groups, by how much the model expects from the players on court compared with the fives both teams used in their previous five games. If the model is right, the dots lie on the line. The slope is `,
      h('strong', null, `${c.inside.slope.toFixed(2)} ± ${c.inside.se.toFixed(2)}`), ': for every point promised, about one point was delivered.'],
    dots(c.inside_bins.map((b) => ({ x: b.predicted, y: b.observed, se: b.se, n: b.possessions })), {
      x: [-10, 10], y: [-11, 11], xStep: 5, yStep: 5, diagonal: true, words: agree, xTitle: 'Predicted points per 100, against the usual five', yTitle: 'Observed',
    }),
    numbers(['Predicted', 'Observed', 'Possessions'], c.inside_bins.map((b) => [signed(b.predicted), pm(b.observed, b.se), thousands(b.possessions)])));

  const RULES = [['model', 'The model\'s favourite'], ['used', 'The coach\'s most used five'], ['all', 'Any regular five'], ['record', 'The five with the best record so far']];
  const picking = proof('Its favourite beats the coach\'s habit and the best record',
    `${all.model.choices} times since ${season(2018)} the model picked its favourite among the regular fives of a team. In the games that followed, its pick did ${pm(all.used.behind, all.used.behind_se)} points per 100 better than the most used five. The five with the best record so far was no better than any other regular five. In the test seasons alone the lead over the most used five is ${pm(late.used.behind, late.used.behind_se)}, too few games for a verdict.`,
    ranking(RULES.map(([key, name]) => ({
      name, value: all[key].outcome, se: all[key].se, main: key === 'model',
      words: `${name}: ${pm(all[key].outcome, all[key].se)} per 100 in the games that followed, promised ${signed(all[key].promised)}`,
    })), { to: 12, step: 3, write: signed, title: 'Net rating in the games that followed' }),
    numbers(['Rule', `Since ${season(2018)}`, `Only ${test}`], RULES.map(([key, name]) => [name, pm(all[key].outcome, all[key].se), pm(late[key].outcome, late[key].se)])));

  const ladder = proof('Every part of the model earns its place',
    `Correlation between the predicted and the real margin of ${thousands(full.games)} games in ${test}, knowing who was on court. Each game is predicted from earlier games only. A single game holds a lot of chance, so no model comes close to 1.`,
    ranking(e.ladder.filter((l) => l.model !== 'home').map((l) => ({
      name: l.label, value: l.test.corr, main: l.model === 'full',
      words: `${l.label}: correlation ${l.test.corr.toFixed(3)}, typical miss ${l.test.rmse.toFixed(1)} points`,
    })), { to: 0.5, step: 0.1, write: (v) => v.toFixed(3), ticks: (t) => (t ? t.toFixed(1) : '0'), title: 'Correlation with the real margin' }),
    numbers(['Model', `Correlation ${test}`, 'Typical miss, points', `Correlation ${tuning}`], e.ladder.map((l) => [l.label, l.test.corr.toFixed(3), l.test.rmse.toFixed(2), l.tuning.corr.toFixed(3)])));

  const near = win.bins.reduce((a, b) => (Math.abs(b.promised - 0.75) < Math.abs(a.promised - 0.75) ? b : a));
  const outsiders = win.bins.filter((b) => b.promised < 0.3);
  const [games, promised, won] = [() => 1, (b) => b.promised, (b) => b.won].map((f) => outsiders.reduce((sum, b) => sum + b.games * f(b), 0));
  const short = promised - won > 1.96 * Math.sqrt((promised * (games - promised)) / games);
  const odds = proof('Win chances mean what they say',
    `The same ${thousands(win.games)} games as chances: when the model gave the home team ${percent(near.promised)}, it won ${percent(near.won)} of the time. The side with the better chance won ${percent(win.right, 1)} of all games. Always picking the home team gets ${percent(win.home, 1)}.${short ? ` Clear outsiders at home won less often than promised: ${percent(won / games)} instead of ${percent(promised / games)}.` : ''}`,
    dots(win.bins.map((b) => ({ x: 100 * b.promised, y: 100 * b.won, se: 100 * Math.sqrt((b.won * (1 - b.won)) / b.games), n: b.games })), {
      x: [0, 100], y: [0, 100], xStep: 25, yStep: 25, diagonal: true, xWrite: (v) => `${v}%`, yWrite: (v) => `${v}%`, xTitle: 'Predicted chance of the home team', yTitle: 'Games won',
      words: (p) => `Promised ${p.x.toFixed(0)}%, won ${p.y.toFixed(0)}% of ${p.n} games`,
    }),
    numbers(['Promised', 'Won', 'Games'], win.bins.map((b) => [percent(b.promised), percent(b.won), b.games])));

  const sum = (key) => thousands(e.audits.reduce((total, a) => total + a[key], 0));
  const facts = [
    [sum('possessions'), `possessions from ${sum('games_used')} games since 2015`],
    [thousands(full.games), `test games in ${test}, each predicted from earlier games only`],
    [c.inside.slope.toFixed(2), 'points delivered for every point promised when a team changes its five'],
    [percent(e.intervals.inside['80']), `of ${thousands(e.intervals.units)} regular fives ended inside their 80% range`],
  ];
  return section(h('h1', null, 'How we know it works'),
    'The model walks through the seasons like a forecaster: it sees only the games already played, predicts the next stretch, and is then compared with what happened. Every ± is one standard error, every bar in a chart a 95% range.',
    h('dl', { class: 'facts' }, facts.map(([n, t]) => h('div', null, h('dt', null, n), h('dd', null, t)))),
    h('div', { class: 'proofs' }, calibration, picking, ladder, odds));
}

function together(e) {
  const { chemistry: ch, returns } = e, r = returns.all;
  const square = (u) => {
    const v = (u - 100) / 10, edge = Math.min(Math.max(v, (r.low - 100) / 10), (r.high - 100) / 10);
    return edge * edge + 2 * edge * (v - edge);
  };

  const usage = proof('There is only one ball',
    'Every player normally uses a certain share of the team\'s possessions. If five of them add up to about 100%, all can play their usual game. Five scorers who are used to 120% together, or five helpers with 80%, fall short of the simple sum of their ratings.',
    dots(points(returns.usage), {
      x: [74, 132], y: [-6.5, 2], xStep: 10, yStep: 2, tall: 300, xWrite: (v) => `${v}%`, words: missed('Usual shares add up to', '%'),
      xTitle: 'Usual shares of the five, added up', yTitle: 'Points per 100 against the simple sum', curve: { from: 76, to: 130, at: (u) => -r.usage * (square(u) - r.mean_square) },
    }),
    numbers(['Shares added up', 'Against the sum', 'Possessions'], returns.usage.map((b) => [`${b.x.toFixed(0)}%`, pm(b.missed, b.se), thousands(b.possessions)])));

  const ten = (v) => pm(10 * v.first, 10 * v.first_se), [opening] = returns.seasons;
  const option = proof('Somebody has to be the first option',
    `Without a player who creates the shots, a five falls short of its ratings. It gains with the usage of its most used player, up to ${r.enough}%; more than that does not help further. Ten points more usage at the top are worth ${ten(r)} points per 100, even if the ratings add up to the same. Seasons ${span(e.tuning_seasons)} say ${ten(returns.tuning)}, ${span(e.test_seasons)} say ${ten(returns.test)}. One season alone is too short for a verdict: ${season(opening.season)} saw nothing of it, ${ten(opening)}.`,
    optionChart(e),
    numbers(['Usage of the first option', 'Against the sum', 'Possessions'], returns.first.map((b) => [`${b.x.toFixed(0)}%`, pm(b.missed, b.se), thousands(b.possessions)])));

  const surplus = proof('Stars add up to a little less than their parts',
    `Up to a combined offence of ${signed(r.knee, 0)} the ratings simply add up. Above that, about ${percent(r.surplus)} (±\u00a0${percent(r.surplus_se)}) of every further point is lost. The curve is what the model uses.`,
    dots(points(returns.offence), {
      x: [-13, 15], y: [-6, 2.5], xStep: 5, yStep: 2, tall: 300, words: missed('Combined offence'), xTitle: 'Offence of the five, added up', yTitle: 'Points per 100 against the simple sum',
      curve: { from: -12, to: 14, at: (o) => -r.surplus * (Math.max(o - r.knee, 0) - r.mean_excess) },
    }),
    numbers(['Offence added up', 'Against the sum', 'Possessions'], returns.offence.map((b) => [signed(b.x), pm(b.missed, b.se), thousands(b.possessions)])));

  const HALVES = [['tuning', span(e.tuning_seasons)], ['test', span(e.test_seasons)]];
  const others = e.traits.slice(1);
  const firm = (sign) => others.filter((t) => HALVES.every(([k]) => sign * t[k].value > 2 * t[k].se)).map((t) => t.name).join(' and ');
  const mix = proof('The rest of the mix is already in the ratings',
    `Shooting, passing, rebounding and size matter, but through the players who bring them. Does the mix add something on top? ${e.traits.length} traits of a five were tested next to the three effects here, in two separate halves of the seasons. The first option stands out in both. ${firm(1) && `${firm(1)} helped a little in both. `}${firm(-1) && `${firm(-1)} hurt a little in both. `}Nothing else repeats.`,
    h('div', null,
      h('div', { class: 'legend' }, HALVES.map(([k, name]) => h('span', null, h('i', { class: k }), name))),
      ranking(e.traits.map((t, k) => ({
        name: t.name, main: !k, values: HALVES.map(([key]) => ({ name: key, ...t[key] })),
        words: `${t.name}: ${HALVES.map(([key, name]) => `${pm(t[key].value, t[key].se, 2)} in ${name}`).join(', ')}`,
      })), { from: -1, to: 1, step: 0.5, ticks: (t) => (Math.abs(t) < 1e-9 ? '0' : signed(t, 1)), title: 'Points per 100 for one standard deviation more', apart: 12, line: 31 })),
    numbers(['Trait of the five', ...HALVES.map(([, name]) => name)], e.traits.map((t) => [t.name, ...HALVES.map(([k]) => pm(t[k].value, t[k].se, 2))])));

  const chemistry = proof('A hot start of a five is mostly luck',
    [`${thousands(ch.pairs)} times a regular five played in two stretches of a season in a row. How far it beat the prediction in the first says almost nothing about the second: correlation `,
      h('strong', null, `${plain(ch.surprise, 2)} (95% range ${plain(ch.surprise_low, 2)} to ${plain(ch.surprise_high, 2)})`),
      '. The model says far more about the next stretch than the five\'s own record.'],
    luckChart(e));

  const bands = ch.familiarity.map((b) => ({ ...b, name: b.from === 0 ? 'Never together before' : `${b.to === null ? `${b.from} or more` : `${b.from} to ${b.to - 1}`} possessions` }));
  const [near, most] = bands.slice(-2);
  const familiar = proof('Familiar fives are a little better',
    `Fives with 200 or more possessions together did ${pm(near.net, near.se)} and ${pm(most.net, most.se)} points per 100 better than predicted. That may be familiarity, or coaches keeping what works. It is small and uncertain, so it is not in the ratings.`,
    ranking(bands.map((b) => ({ name: b.name, value: b.net, se: b.se, words: `${b.name}: ${pm(b.net, b.se)} above the prediction, ${thousands(b.possessions)} possessions` })),
      { from: -1, to: 2, step: 1, write: signed, title: 'Net rating above the prediction' }));

  return section(h('h2', null, 'Why a five is more than five players'),
    'Adding up ratings is not enough, because talent on the same team overlaps. These are the effects that could be measured.',
    h('div', { class: 'proofs' }, usage, option, surplus, mix, chemistry, familiar));
}

/** Leads and tired legs: what moves the score besides the ten players on court. */
function beyond(league, e) {
  const { leads, fatigue } = e;
  const shown = exampleLead(e);
  const melting = proof('Leads melt',
    `A side in front plays below its rating, and more so the further it is ahead: with a lead of ${shown.name} it loses ${plain(shown.cost)} per 100. Whether it eases off or the other side fights harder, these data cannot say. Good teams lead more often, so without a correction their players would look worse than they are. That is why all ratings here are for a level score, and why only ${percent(league.model.kept)} of a five's advantage counts in the final margin.`,
    leadChart(e),
    numbers(['Lead', 'Against the rating', 'Possessions'], leads.curve.map((b) => [ahead(b), pm(b.net, b.se), thousands(b.possessions)])));

  const rows = [['Whole game', fatigue.all], ['Fourth quarter', fatigue.late], [span(e.test_seasons), fatigue.test], [span(e.tuning_seasons), fatigue.tuning]];
  const tired = proof('Tired legs cost something, but not much',
    `Every minute that a five has already played beyond its usual load goes with ${pm(fatigue.all.per_minute, fatigue.all.se, 2)} points per 100, in fourth quarters with ${pm(fatigue.late.per_minute, fatigue.late.se, 2)}. Five extra minutes for the best players cost a few tenths of a point, much less than most suggested rotations gain. This is small and uncertain, so it is not in the ratings; the Rotation view states what a plan would cost.`,
    ranking(rows.map(([label, f], k) => ({ name: label, value: f.per_minute, se: f.se, main: !k, words: `${label}: ${pm(f.per_minute, f.se, 2)} per extra minute, ${thousands(f.possessions)} possessions` })),
      { from: -0.6, to: 0.2, step: 0.2, write: (v) => signed(v, 2), ticks: (t) => (Math.abs(t) < 1e-9 ? '0' : signed(t, 1)), title: 'Points per 100 for every extra minute' }));

  return section(h('h2', null, 'What else moves the score'),
    `Two things change during a game and have nothing to do with talent. Both were measured possession by possession since ${season(2018)}, against forecasts made before the games.`,
    h('div', { class: 'proofs' }, melting, tired));
}

function box(e) {
  const events = [...e.events].sort((a, b) => b.offence + b.defence - a.offence - a.defence);
  const of = (name) => events.find((v) => v.name === name);
  const total = (v) => v.offence + v.defence;
  return section(h('h2', null, 'What the box score is worth'),
    `Before looking at the scoreboard, the model forms an expectation of every player. It learned these weights from how players did in later games: one more event per 100 possessions goes with so many points per 100. A made three is worth about ${total(of('Made three')).toFixed(0)}, not 3, because the possession would have brought a point anyway. A steal is worth as much, probably not for the steal alone: it marks defenders who also do a lot that no box score counts.`,
    h('div', { class: 'legend' }, h('span', null, h('i', { class: 'attack' }), 'Offence'), h('span', null, h('i', { class: 'guard' }), 'Defence')),
    h('div', { class: 'events' }, ranking(events.map((v) => ({
      name: v.name, values: [{ name: 'guard', value: v.defence, se: v.defence_se }, { name: 'attack', value: v.offence, se: v.offence_se }],
      words: `${v.name}: offence ${pm(v.offence, v.offence_se, 2)}, defence ${pm(v.defence, v.defence_se, 2)}`,
    })), { from: -1, to: 2.5, step: 0.5, ticks: (t) => (Math.abs(t) < 1e-9 ? '0' : signed(t, 1)), title: 'Points per 100 for one more event per 100 possessions' })),
    numbers(['One more per 100 possessions', 'Offence', 'Defence'], events.map((v) => [v.name, pm(v.offence, v.offence_se, 2), pm(v.defence, v.defence_se, 2)])));
}

function method(league, e) {
  const { shape } = league.model, n = league.size;
  const short = e.shapes.find((s) => s.name === 'short');
  const average = (inches) => feet(Math.round(inches / 5));
  const fives = (n * (n - 1) * (n - 2) * (n - 3) * (n - 4)) / 120;
  return section(h('h2', null, 'The method'), null, h('div', { class: 'columns prose' },
    h('div', null,
      h('h3', null, 'One equation'),
      h('p', { class: 'formula' }, 'points on a possession = season average + home court + score + five attackers \u2212 five defenders + luck'),
      h('p', null, 'Every player gets one number for offence and one for defence. All are estimated together, from every possession of the last four years. A game counts half as much after 600 days. That separates a player from the teammates and opponents who happened to be there.'),
      h('p', null, 'Plus-minus alone is too noisy: teammates share the court so often that their effects blur. So every rating starts from what box score, age, height, draft position and role suggest, and moves away from it only as far as the scoreboard justifies. Statisticians call this a Bayesian regression. It also gives the uncertainty of every number in this app, including how the errors of teammates hang together.')),
    h('div', null,
      h('h3', null, 'Finding the best'),
      h('p', null, `For one team every possible five is rated. The whole league has ${Math.round(fives / 1e9)} billion, so the search uses a proof: as soon as the best remaining players could not beat what has been found, all fives after them can be skipped. The answer is still exact.`),
      h('p', null, `A rotation is a linear programme. It splits 48 minutes over all fives so that the expected margin is as large as possible, while every player stays inside a range of minutes. The first range comes from what coaches did in ${thousands(e.habits.runs)} playoff runs of single players.`),
      h('p', null, `Suggested fives have a guard, at most three bigs, at most two pure centres and an average height from ${average(shape.inches[0])} to ${average(shape.inches[1])}. ${percent(shape.share, 1)} of real play this season looks like that. Smaller fives did ${pm(short.net, short.se)} points per 100 against their prediction, and of the other kinds there are too few to learn from. The Lineup view can switch this rule off.`))));
}

function care(e) {
  const { intervals: { inside } } = e;
  const limits = [
    `The ranges are slightly too narrow: ${percent(inside['50'])}, ${percent(inside['80'])} and ${percent(inside['95'])} of regular fives ended inside their 50%, 80% and 95% range.`,
    'The form of four curves above, for one ball, for the first option, for stars and for leads, was chosen with all seasons in view. How strong each is gets relearned at every step of the test, but the form is not an independent finding.',
    `Basketball changes. Box-score weights learned before and since ${season(e.drift.from)} differ somewhat more than chance explains, above all in defence. The app uses the weights of all seasons together. Home court and the melting of leads have become weaker, so there recent seasons count more.`,
    'Match-ups are not modelled. A five is rated against average opponents, not against one particular team.',
    'Foul trouble, illness, travel and game plans are unknown to the model.',
    'Coaches choose who plays with whom. The model corrects for teammates, opponents and home court, but not for reasons that the data do not show.',
    'Rookies and players with few minutes stay close to what is typical for their type, with wide ranges.',
  ];
  return section(h('h2', null, 'Where to be careful'), null, h('ul', { class: 'plainlist limits' }, limits.map((t) => h('li', null, t))));
}

function data(league, e) {
  const exact = e.audits.map((a) => a.plus_minus_exact);
  return section(h('h2', null, 'The data'),
    `Play-by-play, players on court, box scores, schedules and injury lists come from the open collection of SportsDataverse. From them the plus-minus of every player in every game is rebuilt and compared with the league's own figure. It is exactly equal in ${percent(Math.min(...exact), 1)} to ${percent(Math.max(...exact), 1)} of cases, depending on the season. Games that do not add up are left out. The ratings use games through ${day(league.meta.through)}.`,
    numbers(['Season', 'Games', 'Used', 'Possessions', 'Exact plus-minus', 'Within 2 points'],
      e.audits.map((a) => [season(a.season), thousands(a.games), thousands(a.games_used), thousands(a.possessions), percent(a.plus_minus_exact, 1), percent(a.plus_minus_within_2, 1)]), 'Show the check of every season'));
}

export function evidenceView(app) {
  const { league } = app;
  const root = h('div', null, h('p', { class: 'loading' }, 'Loading the evidence'));
  app.load('evidence')
    .then((e) => put(root, works(e), together(e), beyond(league, e), box(e), method(league, e), care(e), data(league, e)))
    .catch((error) => put(root, h('p', { class: 'loading' }, `The evidence could not be loaded: ${error.message}`)));
  app.remember();
  return root;
}
