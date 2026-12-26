// The rotation view: who plays when. Limits on the left, 48 minutes of basketball on the right.

import * as E from './engine.js';
import { h, $, $$, signed, chance, tone, tip, tipAt, hideTip, count, thousands } from './dom.js';
import { field, strong } from './colour.js';
import { face } from './poster.js';
import { teamPicker, rivalPicker } from './pickers.js';

export function rotationView(app) {
  const { league, state } = app;
  if (!app.team) app.setTeam(state.rival);
  const team = app.team;
  const clock = (m) => `${Math.floor(m)}:${String(Math.floor((m % 1) * 60)).padStart(2, '0')}`;
  let players, fives, plan, stints, inUse, shown = null, later;

  // ------------------------------------------------------------------ skeleton

  const number = h('output', { 'aria-hidden': 'true' });
  const said = h('p', { class: 'hidden', role: 'status' }); // the number runs, so its final value is said once
  const gain = h('p'), duel = h('p'), bold = h('p'), trouble = h('p', { class: 'note', role: 'status', hidden: true });
  const reset = h('button', { class: 'button reset', type: 'button', onclick: () => {
    for (const i of league.rosters[state.team]) state.limits.delete(i);
    build();
  } }, 'Reset limits');
  const free = h('label', { class: 'check free', title: 'Sets every lower limit to zero' },
    h('input', { type: 'checkbox', checked: state.free, onchange: (e) => ((state.free = e.target.checked), build()) }), 'Anyone may sit out');
  const injured = h('label', { class: 'check' },
    h('input', { type: 'checkbox', checked: state.injured, onchange: (e) => ((state.injured = e.target.checked), build()) }), 'Include injured players');
  const edit = h('button', { class: 'button edit', type: 'button', 'aria-pressed': 'false', onclick: () => {
    const on = root.classList.toggle('editing');
    edit.textContent = on ? 'Done' : 'Change limits';
    edit.setAttribute('aria-pressed', String(on));
  } }, 'Change limits');
  const lanes = h('div', { class: 'lanes' });
  const strip = h('div', { class: 'strip', role: 'group', 'aria-label': 'Net rating of the five on court, in order of play' });
  const night = h('div', { class: 'night' },
    h('div', { class: 'lane top-row', 'aria-hidden': 'true' },
      h('span', null, 'Player'), h('span', { class: 'limithead' }, 'Fewest and most minutes'), h('span', { class: 'mins' }, 'Plays'),
      h('span', { class: 'quarters' }, ['1st quarter', '2nd quarter', '3rd quarter', '4th quarter'].map((q) => h('span', null, q)))),
    lanes,
    h('div', { class: 'lane foot-row' }, h('span', { class: 'striphead' }, 'Net rating of the five on court'), h('div', { class: 'stripbox' }, strip)));
  const list = h('div'), notes = h('div');
  const root = h('div', { class: 'rotation-page' },
    h('section', { class: 'stage' },
      h('div', { class: 'team-band' }, h('div', { class: 'wrap' },
        h('h1', { class: 'hidden' }, `Best rotation for the ${team.name}`),
        h('div', { class: 'chooserow' },
          teamPicker(app, { onchange: (t) => { app.setTeam(t); app.remember(); app.show(); } }),
          h('label', { class: 'row' }, 'against', rivalPicker(app, () => summary()))),
        h('div', { class: 'headline' },
          h('div', { class: 'net' }, number, said, h('p', { 'aria-hidden': 'true' }, 'points per 100 possessions over the whole game')),
          h('div', { class: 'claims' }, gain, duel, bold)))),
      h('div', { class: 'wrap' }, h('div', { class: 'chooserow rules' }, injured, free, reset, edit), trouble, night)),
    h('div', { class: 'section wrap columns' }, list, notes));
  root.style.setProperty('--team', strong(team));
  root.style.setProperty('--field', field(team));

  // ------------------------------------------------------------------ numbers

  const limitOf = (i) => {
    if (state.limits.has(i)) return state.limits.get(i);
    const range = E.minuteRange(league, i);
    return state.free ? { ...range, low: 0 } : range;
  };

  /** New pool of players: rate all fives again and draw the rows. */
  function build() {
    players = app.pool();
    fives = E.allFives(league, players);
    solve();
    const minutes = (i) => plan?.played.get(i) || 0;
    players = [...players].sort((a, b) => minutes(b) - minutes(a) || league.players.usual[b] - league.players.usual[a]);
    lanes.replaceChildren(...players.map(lane));
    order();
    draw();
  }

  function solve() {
    const limits = (inUse = new Map(players.map((i) => [i, limitOf(i)])));
    const own = players.some((i) => state.limits.has(i));
    let next = E.tidyRotation(league, fives, limits), text = '';
    if (!next && !own) {
      // many injuries: nobody has set these limits by hand, so widen them for everybody
      const wider = E.planMinutes(league, fives, limits);
      if (wider) {
        inUse = wider.limits;
        next = E.tidyRotation(league, fives, inUse);
        text = `With this many players out the usual limits cannot fill a game. They are ${wider.extra} minutes wider here.`;
      }
    }
    if (next) plan = next;
    else {
      const [least, most] = ['low', 'high'].map((k) => [...limits.values()].reduce((sum, r) => sum + r[k], 0));
      const why = most < 240 ? `these limits allow only ${most}` : least > 240 ? `these limits demand ${least}` : 'no line-up of a usual kind can keep to all these limits';
      text = `Five players for 48 minutes make 240 minutes of play, and ${why}. The plan below is the last one that worked.`;
    }
    trouble.textContent = text;
    trouble.hidden = !text;
    reset.disabled = !own;
    night.classList.toggle('stale', !next);
  }

  const order = () => (stints = plan ? E.schedule(plan.plan, league.model.habits) : []);

  // ------------------------------------------------------------------ drawing

  function lane(i) {
    const p = league.players;
    const name = league.short(i);
    const range = inUse.get(i);
    const knob = (end, label) => h('input', {
      type: 'range', class: end, min: '0', max: '48', step: '1', value: String(range[end]), 'aria-label': `${label} minutes for ${league.name(i)}`,
      oninput: () => {
        // the knobs push each other, they never cross
        if (Number(low.value) > Number(high.value)) (end === 'low' ? high : low).value = end === 'low' ? low.value : high.value;
        state.limits.set(i, { low: Number(low.value), high: Number(high.value) });
        solve();
        draw({ times: false });
        clearTimeout(later);
        later = setTimeout(() => { order(); draw(); }, 140);
      },
    });
    const low = knob('low', 'Fewest'), high = knob('high', 'Most');
    return h('div', { class: 'lane', 'data-player': String(i) },
      tip(h('span', { class: 'who' }, face(league, i), h('strong', null, name)), () => [
        h('strong', null, league.name(i)),
        `Rating ${signed(league.o[i] + league.d[i])}, usual minutes ${p.usual[i].toFixed(0)}, last ${team.recent.games} games ${p.recent[i].toFixed(0)} a game`]),
      h('span', { class: 'limit' }, h('span', { class: 'rail' },
        h('i', { class: 'band' }), h('i', { class: 'plays' }), h('i', { class: 'usual', style: { left: `${(100 * Math.min(p.usual[i], 48)) / 48}%` } })), low, high),
      h('span', { class: 'mins' }, h('b')),
      h('span', { class: 'time' }));
  }

  function draw({ times = true } = {}) {
    if (!plan) return;
    summary();
    for (const row of $$('.lane[data-player]', lanes)) {
      const i = Number(row.dataset.player);
      const minutes = plan.played.get(i) || 0;
      const range = inUse.get(i);
      row.classList.toggle('idle', minutes < 0.5);
      $('.plays', row).style.width = `${(100 * minutes) / 48}%`;
      Object.assign($('.band', row).style, { left: `${(100 * range.low) / 48}%`, width: `${(100 * (range.high - range.low)) / 48}%` });
      $('.mins b', row).textContent = minutes < 0.5 ? '0' : minutes.toFixed(0);
      for (const end of ['low', 'high']) $(`input.${end}`, row).setAttribute('aria-valuetext', `${range[end]} minutes, plays ${minutes.toFixed(0)}`);
      // with both knobs far right the lower one must stay within reach
      $('input.low', row).style.zIndex = range.low > 40 ? '2' : '';
      if (times) bars($('.time', row), i);
    }
    if (times) {
      drawStrip();
      drawList();
      said.textContent = `${signed(plan.net)} points per 100 possessions over the whole game`;
    }
  }

  /** The stretches one player is on court; existing bars glide to their new place. */
  function bars(cell, i) {
    const runs = [];
    stints.forEach((st, k) => {
      if (!st.five.includes(i)) return;
      const last = runs[runs.length - 1];
      if (last && last.to === k - 1) Object.assign(last, { to: k, end: st.start + st.minutes });
      else runs.push({ from: k, to: k, start: st.start, end: st.start + st.minutes });
    });
    const nodes = $$('i', cell);
    while (nodes.length > runs.length) nodes.pop().remove();
    while (nodes.length < runs.length) nodes.push(cell.appendChild(h('i', { style: { left: '50%', width: '0' } })));
    // read once, so that new bars start from their first position
    if (runs.length) cell.getBoundingClientRect();
    runs.forEach((r, k) => {
      nodes[k].style.left = `${(100 * r.start) / 48}%`;
      nodes[k].style.width = `calc(${(100 * (r.end - r.start)) / 48}% - 3px)`;
      nodes[k].dataset.from = r.from;
      nodes[k].dataset.to = r.to;
    });
  }

  const words = (st) => [
    h('strong', null, `${signed(st.net)} per 100 possessions`),
    [...st.five].sort((a, b) => league.o[b] + league.d[b] - league.o[a] - league.d[a]).map((i) => league.short(i)).join(', '),
    h('div', null, `Minute ${clock(st.start)} to ${clock(st.start + st.minutes)}`)];

  function drawStrip() {
    const reach = Math.max(12, ...stints.map((st) => Math.abs(st.net)));
    const lowest = Math.min(0, ...stints.map((st) => st.net));
    const below = lowest < -0.5 ? 0.36 : 0;
    const wide = strip.clientWidth / 48;
    strip.replaceChildren(h('div', { class: 'zero', style: { bottom: `${100 * below}%` } }), ...stints.map((st, k) => {
      const share = (Math.abs(st.net) / reach) * (st.net >= 0 ? 1 - below : below);
      return tip(h('button', {
        type: 'button', style: { left: `${(100 * st.start) / 48}%`, width: `calc(${(100 * st.minutes) / 48}% - 3px)` },
        'aria-label': `${signed(st.net)}: ${st.five.map((i) => league.name(i)).join(', ')}, minute ${clock(st.start)} to ${clock(st.start + st.minutes)}`,
        onpointerenter: () => focus(k), onpointerleave: () => focus(null), onfocus: () => focus(k), onblur: () => focus(null),
        onclick: () => open(st.five),
      },
        h('i', { class: tone(st.net), style: { height: `${Math.max(2, 100 * share)}%`, [st.net >= 0 ? 'bottom' : 'top']: st.net >= 0 ? `${100 * below}%` : `${100 * (1 - below)}%` } }),
        st.minutes * wide > 27 && h('span', { style: { bottom: `calc(${100 * (st.net >= 0 ? below + share : below)}% + 3px)` } }, signed(st.net, 0))), () => words(st));
    }));
  }

  /** Light up one five and dim everybody else. */
  function focus(k) {
    night.classList.toggle('focused', k !== null);
    for (const bar of $$('.time i', lanes)) bar.classList.toggle('on', k !== null && Number(bar.dataset.from) <= k && k <= Number(bar.dataset.to));
    for (const row of $$('.lane[data-player]', lanes)) row.classList.toggle('on', k !== null && stints[k].five.includes(Number(row.dataset.player)));
  }

  lanes.addEventListener('pointermove', (event) => {
    const cell = event.target.closest('.time');
    if (!cell || !stints.length) return leave();
    const box = cell.getBoundingClientRect();
    const minute = (48 * (event.clientX - box.left)) / box.width;
    const k = stints.findIndex((st) => minute >= st.start && minute < st.start + st.minutes);
    if (k < 0) return leave();
    focus(k);
    tipAt(event.clientX, event.clientY, words(stints[k]));
  });
  const leave = () => { focus(null); hideTip(); };
  lanes.addEventListener('pointerleave', leave);

  function summary() {
    if (!plan) return;
    count(number, shown ?? plan.net, plan.net, (x) => signed(x));
    shown = plan.net;
    const { gain: more, better } = E.againstRecent(league, state.team, plan.plan, plan.net);
    gain.replaceChildren(h('strong', null, signed(more)), ` against what the ${team.name} did in their last ${team.recent.games} games. `,
      more >= 0 ? `Truly better with a chance of ${chance(better)}.` : `Truly worse with a chance of ${chance(1 - better)}${state.injured ? '' : ', because of the injuries'}.`);
    const other = league.teams[state.rival];
    duel.replaceChildren(h('strong', null, chance(E.winChance(league, plan.net - other.recent.net))),
      ` of games won against the recent rotation of the ${other.name}, on a neutral court.`);
    const moved = [...plan.played].reduce((sum, [i, m]) => sum + Math.max(0, m - league.players.recent[i]), 0);
    const { moved_low: low, moved_high: high, moved: usual } = league.model.habits;
    const verdict = moved < low ? 'so this is a small change'
      : moved < usual + 6 ? 'so this is about a playoff rotation'
        : moved <= high ? 'so this is on the bold side' : 'so this is bolder than nine in ten playoff rotations';
    bold.replaceChildren(h('strong', null, moved.toFixed(0)), ` of 240 minutes go to other players than lately. In the playoffs teams move ${usual.toFixed(0)} on average, ${verdict}.`);
  }

  const open = (five) => {
    state.past = [];
    state.selected = null;
    state.five = [...five];
    location.hash = `#lineup/${team.code}/${five.map((i) => league.players.id[i]).join('-')}`;
  };

  function drawList() {
    list.replaceChildren(
      h('h2', null, 'The fives of this plan'),
      h('p', { class: 'lead-in' }, 'Select one to see it on the court.'),
      h('div', { class: 'scroll' }, h('table', null,
        h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'Five'), h('th', { scope: 'col', class: 'number' }, 'Minutes'), h('th', { scope: 'col', class: 'number' }, 'Net rating'))),
        h('tbody', null, plan.plan.map((p) => h('tr', { class: 'link', onclick: () => open(p.five) },
          h('td', null, h('button', { class: 'plainbutton', type: 'button' },
            [...p.five].sort((a, b) => league.o[b] + league.d[b] - league.o[a] - league.d[a]).map((i) => league.short(i)).join(', '))),
          h('td', { class: 'number' }, p.minutes.toFixed(0)), h('td', { class: 'number strong' }, signed(p.net))))))));
    const most = (map) => [...map].filter(([, w]) => w > 0.005).sort((a, b) => b[1] - a[1]).slice(0, 3);
    const worth = most(plan.exact.worth), cost = most(plan.exact.cost);
    const say = (list) => list.map(([i, w]) => `${league.short(i)} (${w.toFixed(2)})`).join(', ');
    // minutes above the usual load build up during the game, so on average half of them count
    const load = [...plan.played].reduce((sum, [i, m]) => sum + (m * (m - league.players.usual[i])) / 2, 0) / 240;
    const { habits, fatigue: { all, late } } = league.model;
    const tired = [all, late].map((f) => Math.max(0, -f.per_minute * load));
    const { exact, stretch } = plan;
    const tidied = exact.plan.length === plan.plan.length ? 'No other split within these limits rates higher.'
      : `The best one rates ${signed(exact.net, 2)} and needs ${exact.plan.length} fives, some only for a moment. Without those, this plan has ${plan.plan.length} fives and rates ${signed(plan.net, 2)}.${
        stretch ? ` For that the limits stretch by ${Math.round(stretch * 60)} seconds.` : ''}`;
    notes.replaceChildren(
      h('h2', null, 'How to read this'),
      h('ul', { class: 'plainlist' },
        h('li', null, h('strong', null, 'Where the minutes come from: '), `a linear programme finds the best split of 48 minutes over all ${thousands(fives.length)} usable fives. `, tidied),
        h('li', null, h('strong', null, 'The order is a suggestion. '), `The best five finishes the game: leads melt, so points scored late are worth a little more. Breaks are planned as in the playoffs, where regulars stay on court for ${habits.spell.toFixed(0)} minutes at a time. Here nobody stays on for more than ${Math.ceil(E.longestSpell(stints) - 0.01)}. Half-time counts as a break. The net rating is the same in any order.`),
        h('li', null, h('strong', null, 'The starting limits come from the playoffs. '), `Of ${thousands(habits.runs)} playoff runs since 2016, eight in ten stayed inside the range shown for players with the same usual minutes. The thin line marks the usual minutes.`),
        worth.length > 0 && h('li', null, h('strong', null, 'Worth more minutes: '), `${say(worth)}. In brackets, the points one more allowed minute would add to the final margin.`),
        cost.length > 0 && h('li', null, h('strong', null, 'Costly minimum: '), `${say(cost)}. In brackets, the points gained if the lower limit were one minute less.`),
        h('li', null, h('strong', null, 'Tired legs are not subtracted. '), load > 0.05
          ? `Measured on ${(all.possessions / 1e6).toFixed(1)} million possessions, the extra load of this plan would cost about ${tired[0].toFixed(1)} points per 100, or ${tired[1].toFixed(1)} at the rate of fourth quarters.`
          : 'This plan does not ask for more minutes than usual.'),
        h('li', null, h('strong', null, 'What the model cannot see: '), 'foul trouble and the match-ups of one particular night. Use the limits to put that knowledge in.')));
  }

  build();
  requestAnimationFrame(drawStrip); // labels depend on the width, known only once the page is laid out
  app.remember();
  return root;
}
