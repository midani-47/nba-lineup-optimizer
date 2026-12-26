// The picture of a player: an official portrait in front of the player's own shots.
//
// The basket sits at the face, seen from behind the backboard. So the threes of a shooter form a ring
// above the head, and who never shoots them has none.
//
// The portraits belong to the NBA. They are loaded from the league's server and are not part of this
// project. Without them (offline, blocked or switched off here) the shots on a court are the picture.

import { h, s } from './dom.js';
import { field, glow } from './colour.js';
import { dots, lines, play, sized } from './court.js';

/** Where the portraits come from. Set it to null to do without them. */
const PORTRAITS = 'https://cdn.nba.com/headshots/nba/latest';

const SHAPE = 760 / 1040; // height by width of a portrait
const FACE = 0.335; // how far down a portrait the middle of the face lies

const reachable = () => PORTRAITS !== null && navigator.onLine !== false;

/** A portrait for a place that is `width` pixels wide; the browser takes the file that fits its screen. */
function portrait(id, width, { seen, missing = () => {}, lazy = false }) {
  const file = (w) => `${PORTRAITS}/${w}x${Math.round(w * SHAPE)}/${id}.png`;
  const image = h('img', {
    alt: '', decoding: 'async', referrerpolicy: 'no-referrer', loading: lazy ? 'lazy' : 'eager',
    onload: seen, onerror: () => { image.remove(); missing(); },
    sizes: `${width}px`, srcset: [260, 520, 1040].map((w) => `${file(w)} ${w}w`).join(', '), src: file(520),
  });
  if (image.complete && image.naturalWidth) seen();
  return image;
}

/** A small round picture; the number on the jersey until the portrait has arrived. */
export function face(league, i) {
  const { id, num, team, last } = league.players;
  const node = h('span', { class: 'face', 'aria-hidden': 'true', style: { background: field(league.teams[team[i]], 1) } }, h('b', null, num[i] || last[i][0]));
  if (reachable()) node.append(portrait(id[i], 100, { seen: () => node.classList.add('seen'), lazy: true }));
  return node;
}

/** Put the portrait of a player into a node that has room for it, once. */
export function glimpse(league, i, node) {
  if (!reachable() || node.dataset.glimpse) return;
  node.dataset.glimpse = 'asked';
  node.prepend(portrait(league.players.id[i], 200, { seen: () => node.classList.add('seen') }));
}

/** A large picture on the colour of the team. `text` lies on top of it, `room` pixels above the ring stay free. */
export function poster(app, i, { tag = 'div', step = 0, room = 70, class: name = '', ...attributes } = {}, ...text) {
  const { league } = app;
  const team = league.teams[league.players.team[i]];
  const canvas = h('canvas'), sheet = s('svg');
  const node = h(tag, { class: `poster ${name}`.trim(), ...attributes },
    h('span', { class: 'shots', 'aria-hidden': 'true' }, canvas, sheet));
  node.style.setProperty('--field', field(team, step));
  if (reachable()) {
    node.append(portrait(league.players.id[i], 330, { seen: () => node.classList.add('seen'), missing: () => node.classList.add('bare') }));
  } else node.classList.add('bare');
  node.append(...text.filter(Boolean));

  let ctx, box, shots = null, started = false;
  const draw = (progress) => {
    ctx.clearRect(0, 0, box.width, box.height);
    dots(ctx, shots, { ...box, colour: glow(team), progress });
  };
  const start = () => {
    if (!box || !shots) return;
    if (started) draw(1);
    else play(draw);
    started = true;
  };
  new ResizeObserver(() => {
    const { clientWidth: width, clientHeight: height } = node;
    if (!width || !height) return;
    const wide = 0.75 * width + 110, tall = wide * SHAPE; // narrow posters show less of the shoulders
    const y = height - tall * (1 - FACE);
    const foot = Math.min(0.455 * width, y - room) / 23.75; // the three-point line just fits
    box = { width, height, x: width / 2, y, foot };
    node.style.setProperty('--width', `${width}px`);
    node.style.setProperty('--wide', `${wide.toFixed(1)}px`);
    // without a portrait the court moves down to the lower edge
    node.style.setProperty('--drop', `${(height - 0.1 * width - 5.25 * foot - y).toFixed(1)}px`);
    ctx = sized(canvas, width, height);
    sheet.setAttribute('viewBox', `0 0 ${width} ${height}`);
    sheet.replaceChildren(lines(box));
    start();
  }).observe(node);
  app.shots().then((all) => {
    shots = all.of(i);
    start();
  }, () => { /* the portrait is enough */ });
  return node;
}

/** Long names get narrower letters and, if that is not enough, smaller ones. */
const names = new ResizeObserver((entries) => {
  for (const { target: name } of entries) {
    name.style.fontStretch = name.style.fontSize = '';
    if (name.scrollWidth <= name.clientWidth) continue;
    name.style.fontStretch = '62.5%';
    const over = name.scrollWidth / name.clientWidth;
    if (over > 1) name.style.fontSize = `${(parseFloat(getComputedStyle(name).fontSize) / over - 0.1).toFixed(1)}px`;
  }
});

/** First and last name on a poster and what follows them. */
export function title(league, i, ...rest) {
  const { first, last } = league.players;
  const name = h('strong', null, last[i]);
  names.observe(name);
  return h('span', { class: 'tag' }, h('small', null, first[i] || '\u00a0'), ' ', name, rest);
}

/** Five players from guard to centre. Whoever was in the last five keeps the place. */
export function arrange(league, five, previous = []) {
  const p = league.players;
  const places = Array(5).fill(null);
  const open = [...five];
  previous.forEach((i, k) => {
    const at = open.indexOf(i);
    if (at >= 0) {
      places[k] = i;
      open.splice(at, 1);
    }
  });
  const size = (i) => p.inches[i] + 3 * p.big[i];
  const lead = (i) => (p.ast[i] || 0) + league.usage[i] / 12 - 8 * p.big[i];
  const take = (k, value) => {
    if (places[k] !== null || !open.length) return;
    open.sort((a, b) => value(b) - value(a));
    places[k] = open.shift();
  };
  take(4, size);
  take(0, lead);
  take(3, size);
  take(2, size);
  take(1, size);
  return places;
}
