// The main view: five players on the court, what they are worth, and who should replace whom.

import * as E from './engine.js';
import { h, s, $, $$, signed, chance, thousands, tone, count, calm, day, feet, keepFocus } from './dom.js';
import { field } from './colour.js';
import { arrange, face, poster, title } from './poster.js';
import { shotMap } from './map.js';
import { density, contributions } from './charts.js';
import { ALL, rivalPicker, teamPicker } from './pickers.js';

export function lineupView(app) {
  const { league, state } = app;
  const short = (i) => league.short(i, state.team === ALL);
  let shown = E.rate(league, state.five).net, top = null;
  let incoming = null; // a bench player waiting for a place

  // ------------------------------------------------------------------ skeleton

  const players = h('div', { class: 'five', role: 'group', 'aria-label': 'Players on court' });
  const kind = h('p', { class: 'kind' });
  const number = h('output', { 'aria-hidden': 'true' }, signed(shown));
  const said = h('p', { class: 'hidden', role: 'status' }); // the number runs, so its final value is said once
  const curve = h('div');
  const offence = h('dd'), defence = h('dd');
  const versus = h('p');
  const advice = h('div', { class: 'advice' });
  const undo = h('button', { class: 'button', type: 'button', onclick: () => back() }, 'Undo');
  const share = h('button', { class: 'button', type: 'button', onclick: copyLink }, 'Copy link');
  const bestButton = h('button', { class: 'button main', type: 'button', onclick: () => goBest() }, 'Best five');
  const stage = h('section', { class: 'stage lineup' },
    h('h1', { class: 'hidden' }, 'Put any five on the court'),
    h('div', { class: 'chooser' }, teamPicker(app, { all: true, onchange: changeTeam })),
    players,
    advice,
    h('div', { class: 'board' },
      kind,
      h('div', { class: 'net' }, number, said, h('p', { 'aria-hidden': 'true' }, 'points per 100 possessions against an average five')),
      curve,
      h('dl', { class: 'split' },
        h('div', null, h('dt', null, 'Offence'), offence),
        h('div', null, h('dt', null, 'Defence'), defence)),
      h('div', { class: 'versus' }, h('label', { class: 'row' }, 'Against', rivalPicker(app, () => refresh())), versus),
      h('div', { class: 'actions' }, bestButton, undo, window === window.top && share)));

  const bench = h('section', { class: 'section wrap', 'aria-label': 'Bench' });
  const where = shotMap(app);
  const why = h('div'), list = h('div');
  const root = h('div', { onkeydown: (e) => {
    if (e.key !== 'Escape' || (state.selected === null && incoming === null)) return;
    state.selected = incoming = null;
    refresh();
  } }, stage, bench, where, h('div', { class: 'section wrap columns' }, why, list));

  // ------------------------------------------------------------------ actions

  function changeTeam(team) {
    app.setTeam(team);
    top = null;
    state.five = arrange(league, state.five);
    refresh();
  }

  function put(five) {
    app.setFive(arrange(league, five, state.five));
    state.selected = incoming = null;
    refresh();
  }

  /** One player for another. */
  function bringIn(i, out) {
    state.locked.delete(out);
    app.setFive(state.five.map((q) => (q === out ? i : q)));
    state.selected = incoming = null;
    refresh();
    $(`.player[data-player="${i}"]`, players)?.focus({ preventScroll: true });
  }

  function back() {
    if (!state.past.length) return;
    state.five = state.past.pop();
    state.selected = incoming = null;
    refresh();
  }

  function goBest() {
    const result = best();
    if (result.length) put(result[0].five);
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(location.href);
      share.textContent = 'Link copied';
    } catch {
      share.textContent = 'Copy it from the address bar';
    }
    setTimeout(() => (share.textContent = 'Copy link'), 2000);
  }

  /** Best fives for the current pool, keeping the players the user wants to keep. */
  function best() {
    const key = [state.team, state.injured, state.shape, ...[...state.locked].sort()].join();
    if (top?.key === key) return top.found;
    const locked = [...state.locked];
    const pool = app.pool();
    let found, proof = null;
    if (state.team === ALL) {
      proof = E.bestOfLeague(league, { pool, locked, top: 300, shape: state.shape });
      found = proof.found;
    } else {
      const list = [...new Set([...pool, ...locked])];
      found = E.allFives(league, list, { shape: state.shape, locked });
    }
    top = { key, found, rated: proof?.rated, pool: pool.length };
    return found;
  }

  // ------------------------------------------------------------------ drawing

  const cards = new Map(); // who stays on the court keeps the picture

  function person(i, spot) {
    if (!cards.has(i)) {
      cards.set(i, poster(app, i, {
        tag: 'button', class: 'player', type: 'button', 'data-player': String(i), 'data-key': `court-${i}`,
        onclick: () => {
          if (incoming !== null) {
            bringIn(incoming, i);
            return;
          }
          state.selected = state.selected === i ? null : i;
          refresh();
        },
      }, title(league, i)));
    }
    const node = cards.get(i);
    const value = league.o[i] + league.d[i];
    const locked = state.locked.has(i), note = injuryNote(i);
    const change = incoming === null ? null : E.net(league, state.five.map((q) => (q === i ? incoming : q))) - E.net(league, state.five);
    node.style.setProperty('--field', field(league.teams[league.players.team[i]], spot)); // neighbours differ a little
    node.setAttribute('aria-pressed', String(state.selected === i));
    node.setAttribute('aria-label', change === null
      ? `${league.name(i)}, ${signed(value)}${locked ? ', kept' : ''}${note ? `, ${note.filter(Boolean).join(', ')}` : ''}. Select to see replacements.`
      : `Replace ${league.name(i)} with ${league.name(incoming)}: ${signed(change)}`);
    const tag = title(league, i, h('b', null, signed(change ?? value)),
      note && h('small', { class: 'injury' }, note[0]),
      h('span', { class: 'more' }, h('i', null, `Offence ${signed(league.o[i])}`), h('i', null, `Defence ${signed(league.d[i])}`), h('i', null, `Uses ${league.usage[i].toFixed(0)}%`)));
    if (change !== null) tag.classList.add('change', tone(change));
    $('.tag', node).replaceWith(tag);
    $('.lock', node)?.remove();
    if (locked) node.append(h('span', { class: 'lock' }, s('svg', { viewBox: '0 0 16 16', width: 15, height: 15 },
      s('path', { d: 'M4 7V5a4 4 0 0 1 8 0v2h1v7H3V7zm2 0h4V5a2 2 0 0 0-4 0z', fill: 'currentColor' }))));
    return node;
  }

  const refresh = () => keepFocus(root, draw);

  function draw() {
    const { five } = state;
    for (const i of cards.keys()) if (!five.includes(i)) cards.delete(i);
    const nodes = five.map(person);
    for (const node of [...players.children]) if (!nodes.includes(node)) node.remove();
    nodes.forEach((node, k) => { if (players.children[k] !== node) players.insertBefore(node, players.children[k] || null); });
    where.show(five);
    const r = E.rate(league, five);
    count(number, shown, r.net, (x) => signed(x));
    shown = r.net;
    kind.textContent = describe();
    said.textContent = `${signed(r.net)} points per 100 possessions against an average five`;
    curve.replaceChildren(density(r));
    offence.textContent = signed(r.offence);
    defence.textContent = signed(r.defence);
    drawVersus(r);
    drawAdvice();
    undo.disabled = !state.past.length;
    drawBench();
    why.replaceChildren(contributions(league, r, record(r)));
    drawBest();
    app.remember();
  }

  function describe() {
    const same = (list) => list && list.length === 5 && list.every((i) => state.five.includes(i));
    const team = app.team;
    const found = best();
    if (found.length && same(found[0].five)) {
      if (state.team === ALL) return state.locked.size ? 'Best five around the players you keep' : 'Best five in the league';
      return state.locked.size ? 'Best five around the players you keep' : `Best five available to the ${team.name}`;
    }
    if (team && same(team.recent.most_used)) return `The five the ${team.name} use most`;
    return 'Your five';
  }

  function drawVersus(r) {
    const other = league.teams[state.rival];
    const them = E.net(league, other.recent.most_used);
    const p = E.winChance(league, r.net - them);
    versus.replaceChildren('Beats their most used five in ', h('strong', null, chance(p)), ' of full games on a neutral court');
  }

  function drawAdvice() {
    const free = app.pool().filter((i) => !state.five.includes(i));
    if (incoming !== null) {
      advice.replaceChildren(h('span', null, h('strong', null, short(incoming)), ' comes in. Select on the court who goes out.'),
        h('button', { class: 'button', type: 'button', onclick: () => ((incoming = null), refresh()) }, 'Cancel'));
      return;
    }
    if (state.selected !== null && state.five.includes(state.selected)) {
      const out = state.selected;
      const options = E.swaps(league, state.five, out, free, state.shape).filter((c) => c.allowed).slice(0, 3);
      advice.replaceChildren(h('span', null, options.length ? 'Instead of ' : 'Nobody of a usual kind can replace ', h('strong', null, short(out)), options.length ? ':' : '.'),
        ...options.map((c, k) => h('button', { class: 'button', type: 'button', 'data-key': `option-${k}`, onclick: () => bringIn(c.player, out) }, short(c.player), h('b', null, signed(c.change)))));
      return;
    }
    const missing = state.injured ? undefined : state.five.find((i) => !league.available(i) && !state.locked.has(i));
    if (missing !== undefined) {
      const options = E.swaps(league, state.five, missing, free, state.shape);
      const next = options.find((c) => c.allowed) || options[0];
      const [until] = injuryNote(missing);
      advice.replaceChildren(
        h('span', null, h('strong', null, short(missing)), ` is ${until.toLowerCase()}. Best replacement: `, h('strong', null, short(next.player)), `, ${signed(next.change)}`),
        h('button', { class: 'button', type: 'button', 'data-key': 'advice', onclick: () => put(next.five) }, 'Make this change'));
      return;
    }
    const movable = state.five.filter((i) => !state.locked.has(i));
    let swap = null;
    for (const out of movable)
      for (const c of E.swaps(league, state.five, out, free, state.shape))
        if (c.allowed && (!swap || c.change > swap.change)) swap = { ...c, out };
    if (!swap || swap.change < 0.05) {
      advice.replaceChildren(h('span', { class: 'soft' }, 'No single change makes this five better.'));
      return;
    }
    const { better } = E.compare(league, swap.five, state.five);
    advice.replaceChildren(
      h('span', null, 'Best single change: ', h('strong', null, short(swap.player)), ' for ',
        h('strong', null, short(swap.out)), `, ${signed(swap.change)}`,
        h('span', { class: 'soft' }, ` (really better with a chance of ${chance(better)})`)),
      h('button', { class: 'button', type: 'button', 'data-key': 'advice', onclick: () => put(swap.five) }, 'Make this change'));
  }

  /** State and body part, or null for a healthy player. */
  function injuryNote(i) {
    const p = league.players;
    if (!p.status[i]) return null;
    const until = p.back[i] && p.status[i] === 'out' ? ` until ${day(p.back[i]).slice(0, 5)}` : '';
    return [p.status[i] === 'out' ? `Out${until}` : 'Doubtful', p.injury[i] || ''];
  }

  function drawBench() {
    const { selected } = state;
    const out = selected !== null && state.five.includes(selected) ? selected : null;
    let free = app.pool({ injured: true }).filter((i) => !state.five.includes(i));
    const wide = state.team === ALL;
    let rows;
    if (out === null) {
      rows = free.map((i) => ({ player: i, change: null, value: league.o[i] + league.d[i] })).sort((a, b) => b.value - a.value);
    } else {
      rows = E.swaps(league, state.five, out, free);
    }
    const ready = (i) => state.injured || league.available(i);
    rows.sort((a, b) => ready(b.player) - ready(a.player));
    if (wide) rows = rows.slice(0, 24);
    const name = out === null ? null : short(out);
    const seat = (row) => {
      const i = row.player;
      const p = league.players;
      const note = injuryNote(i);
      const about = [wide && league.teams[p.team[i]].code, p.position[i], feet(p.inches[i]), p.mpg[i] !== null && `${p.mpg[i].toFixed(0)} min`];
      return h('button', {
        class: 'seat', type: 'button', disabled: !ready(i), 'data-player': String(i), 'data-key': `seat-${i}`, 'aria-pressed': String(incoming === i),
        onclick: () => {
          if (out !== null) {
            bringIn(i, out);
            return;
          }
          incoming = incoming === i ? null : i;
          refresh();
          if (incoming !== null && players.getBoundingClientRect().bottom < 260) players.scrollIntoView({ behavior: calm() ? 'auto' : 'smooth', block: 'center' });
        },
      },
        face(league, i),
        h('span', { class: 'who' }, h('strong', null, league.name(i)), h('small', null, note ? note.filter(Boolean).join(', ') : about.filter(Boolean).join(', '))),
        out === null
          ? h('span', { class: 'change none' }, signed(row.value))
          : h('span', { class: `change ${tone(row.change)}` }, signed(row.change)));
    };
    const keep = out !== null && h('button', {
      class: 'button', type: 'button', 'data-key': 'keep', 'aria-pressed': String(state.locked.has(out)),
      onclick: () => {
        if (state.locked.has(out)) state.locked.delete(out);
        else state.locked.add(out);
        refresh();
      },
    }, state.locked.has(out) ? `Stop keeping ${name}` : `Keep ${name} in every five`);
    const injured = h('label', { class: 'check' },
      h('input', { type: 'checkbox', 'data-key': 'injured', checked: state.injured, onchange: (e) => ((state.injured = e.target.checked), refresh()) }), 'Include injured players');
    bench.replaceChildren(
      h('div', { class: 'head' },
        h('div', null,
          h('h2', null, out === null ? (wide ? 'Best players not on court' : 'Bench') : `Who instead of ${name}?`),
          h('p', null, out === null
            ? (incoming === null
              ? 'Select a player on the court to compare replacements, or one here to see the effect in each spot. Numbers are points per 100 possessions.'
              : `The court now shows the change if ${short(incoming)} comes in for each of the five. Select who goes out.`)
            : 'Change in net rating if this player comes in. Select one to make the change.')),
        h('div', { class: 'actions' }, keep, wide && finder(), injured)),
      h('div', { class: 'bench' }, rows.map(seat)));
  }

  /** Search box for the whole league. */
  function finder() {
    const id = 'find-player';
    const input = h('input', {
      type: 'search', list: id, placeholder: 'Find a player', 'aria-label': 'Find a player to bring in', class: 'find',
      onchange: () => {
        const i = names.get(input.value);
        if (i === undefined || state.five.includes(i)) return;
        const out = state.selected ?? [...state.five].filter((q) => !state.locked.has(q)).sort((a, b) => league.o[a] + league.d[a] - league.o[b] - league.d[b])[0];
        put(state.five.map((q) => (q === out ? i : q)));
      },
    });
    const names = new Map(Array.from({ length: league.size }, (_, i) => [`${league.name(i)}, ${league.teams[league.players.team[i]].code}`, i]));
    return h('span', null, input, h('datalist', { id }, [...names.keys()].sort().map((n) => h('option', { value: n }))));
  }

  /** What this exact five has done together this season. */
  function record(r) {
    const key = [...state.five].sort((a, b) => a - b).join('-');
    const seen = league.record.get(key);
    if (!seen) return 'These five have not played together this season. In past seasons, fives that had never met before stayed within half a point per 100 of their prediction on average.';
    const net = 100 * (seen.ptsOff / seen.nOff - seen.ptsDef / seen.nDef);
    const spread = 1.28 * E.luck(league, seen.nOff, seen.nDef);
    return `Together this season: ${signed(net)} per 100 over ${thousands(seen.nOff + seen.nDef)} possessions. With these opponents and scores the model expected ${signed(seen.expected)}, and luck alone moves a record of this length by about ${spread.toFixed(0)} either way.`;
  }

  function drawBest() {
    const found = best();
    const shown = found.slice(0, 8);
    if (!shown.length) {
      list.replaceChildren(h('h2', null, 'Best fives'), h('p', { class: 'soft' }, 'No five fits these conditions.'));
      return;
    }
    const chances = E.chanceOfBest(league, found.slice(0, 300).map((f) => f.five));
    const current = new Set(state.five);
    const combinations = (n, k) => Array.from({ length: k }, (_, i) => (n - i) / (i + 1)).reduce((a, b) => a * b, 1);
    const total = combinations(app.pool().length - [...state.locked].filter((i) => app.pool().includes(i)).length, 5 - state.locked.size);
    const row = (f, k) => {
      const here = f.five.every((i) => current.has(i));
      const go = () => put(f.five);
      return h('tr', { class: `link${here ? ' current' : ''}`, onclick: go },
        h('td', null, h('button', { class: 'plainbutton', type: 'button', 'data-key': `five-${k}`, onclick: (e) => (e.stopPropagation(), go()) },
          [...f.five].sort((a, b) => league.o[b] + league.d[b] - league.o[a] - league.d[a])
            .flatMap((i, n) => [n ? ', ' : '', current.has(i) ? short(i) : h('strong', null, short(i))]))),
        h('td', { class: 'number strong' }, signed(f.net)),
        h('td', { class: 'number' }, chance(chances[k])));
    };
    list.replaceChildren(
      h('h2', null, state.locked.size ? 'Best fives around the players you keep' : 'Best fives'),
      h('p', { class: 'lead-in' }, top.rated
        ? `Proved to be the best of ${thousands(total)} possible fives; only ${thousands(top.rated)} had to be rated.`
        : `Out of ${thousands(total)} possible fives, all rated.`, ' Names in bold are not on the court now.'),
      h('div', { class: 'scroll' }, h('table', null,
        h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'Five'), h('th', { scope: 'col', class: 'number' }, 'Net rating'),
          h('th', { scope: 'col', class: 'number' }, 'Chance to be truly the best'))),
        h('tbody', null, shown.map(row)))),
      h('label', { class: 'check', style: { 'margin-top': '10px' } },
        h('input', { type: 'checkbox', 'data-key': 'shape', checked: state.shape, onchange: (e) => ((state.shape = e.target.checked), refresh()) }),
        'Only line-ups of a kind that real teams use'));
  }

  // ------------------------------------------------------------------ start

  state.five = arrange(league, state.five);
  refresh();
  return root;
}
