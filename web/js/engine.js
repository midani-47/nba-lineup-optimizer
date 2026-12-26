// The model in the browser: ratings of any five, exact optimisers, uncertainty.
// No page code in here, so the same file runs in the tests under Node.

const GAME = 48;

export const clamp = (x, a, b) => Math.min(b, Math.max(a, x));

/** Standard normal distribution function. */
export function phi(z) {
  const t = 1 / (1 + 0.2316419 * Math.abs(z));
  const tail =
    (Math.exp((-z * z) / 2) / Math.sqrt(2 * Math.PI)) *
    t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  return z > 0 ? 1 - tail : tail;
}

/** Repeatable random numbers, so that a page always shows the same result. */
export function random(seed) {
  let a = seed >>> 0;
  const uniform = () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const normal = () => Math.sqrt(-2 * Math.log(1 - uniform())) * Math.cos(2 * Math.PI * uniform());
  return { uniform, normal };
}

function bytes(base64) {
  const text = atob(base64);
  const out = new Int8Array(text.length);
  for (let i = 0; i < text.length; i++) out[i] = (text.charCodeAt(i) << 24) >> 24;
  return out;
}

export class League {
  constructor(data) {
    Object.assign(this, { meta: data.meta, model: data.model, teams: data.teams, players: data.players });
    const p = data.players;
    this.size = p.id.length;
    this.o = Float64Array.from(p.o);
    this.d = Float64Array.from(p.d);
    this.usage = Float64Array.from(p.usage);
    this.sd = Float64Array.from([...p.sdo, ...p.sdd]);
    this.correlation = bytes(data.correlation);
    this.byId = new Map(p.id.map((id, i) => [id, i]));
    this.rosters = data.teams.map((_, t) => {
      const list = [];
      for (let i = 0; i < this.size; i++) if (p.team[i] === t) list.push(i);
      return list;
    });
    // last names alone are not enough: how often does each occur in a team and in the league?
    this.names = new Map();
    const count = (key) => this.names.set(key, (this.names.get(key) || 0) + 1);
    for (let i = 0; i < this.size; i++) {
      for (const scope of ['', p.team[i]]) {
        count(`${scope}|${p.last[i]}`);
        count(`${scope}|${(p.first[i] || '')[0]}. ${p.last[i]}`);
      }
    }
    this.record = new Map();
    for (const [a, b, c, d, e, nOff, nDef, ptsOff, ptsDef, expected] of data.fives) {
      this.record.set([a, b, c, d, e].join('-'), { nOff, nDef, ptsOff, ptsDef, expected });
    }
  }

  /** Covariance of two ratings; index i is the offence of player i, size + i the same player's defence. */
  cov(i, j) {
    if (i === j) return this.sd[i] * this.sd[i];
    const [a, b] = i < j ? [i, j] : [j, i];
    const m = 2 * this.size;
    return (this.correlation[a * m - (a * (a + 1)) / 2 + (b - a - 1)] / 127) * this.sd[a] * this.sd[b];
  }

  available(i) {
    return this.players.status[i] !== 'out';
  }

  name(i) {
    const { first, last } = this.players;
    return first[i] ? `${first[i]} ${last[i]}` : last[i];
  }

  /** The shortest name that is still clear within the team, or within the league if `wide`. */
  short(i, wide = false) {
    const { first, last, team } = this.players;
    const scope = wide ? '' : team[i];
    if (!first[i] || this.names.get(`${scope}|${last[i]}`) === 1) return last[i];
    const initial = `${first[i][0]}. ${last[i]}`;
    return this.names.get(`${scope}|${initial}`) === 1 ? initial : this.name(i);
  }
}

/** The last shots of every player, in feet from the basket: x to the right of somebody who faces it. */
export class Shots {
  constructor({ counts, dots, last, league }) {
    Object.assign(this, { counts, last, league }); // counts: made twos, made threes, missed twos, missed threes
    const raw = atob(dots);
    this.x = new Float32Array(raw.length / 2);
    this.y = new Float32Array(raw.length / 2);
    for (let j = 0; j < this.x.length; j++) {
      this.x[j] = (raw.charCodeAt(2 * j) * 2 - 250) / 10;
      this.y[j] = (raw.charCodeAt(2 * j + 1) * 2 - 52) / 10;
    }
    this.start = [0];
    for (let k = 0; k < counts.length; k += 4) this.start.push(this.start[k / 4] + counts[k] + counts[k + 1] + counts[k + 2] + counts[k + 3]);
  }

  /** Shots of one player, the made ones first. */
  of(i) {
    const [from, to] = [this.start[i], this.start[i + 1]];
    return { n: to - from, made: this.counts[4 * i] + this.counts[4 * i + 1], x: this.x.subarray(from, to), y: this.y.subarray(from, to) };
  }

  /** Shares of shots at the rim and from three. */
  habits(i) {
    const { n, x, y } = this.of(i);
    if (!n) return { n, rim: 0, three: 0 };
    let rim = 0;
    for (let j = 0; j < n; j++) rim += Math.hypot(x[j], y[j]) <= 4.001; // 4 feet; the rest is rounding
    return { n, rim: rim / n, three: (this.counts[4 * i + 1] + this.counts[4 * i + 3]) / n };
  }
}

// ------------------------------------------------------------------------- rating a five

/** Squared distance of total usage from 100, in tens; a straight line outside real play. */
export function usageSquare(r, usage) {
  const u = (usage - 100) / 10;
  const edge = clamp(u, (r.low - 100) / 10, (r.high - 100) / 10);
  return edge * edge + 2 * edge * (u - edge);
}

/**
 * Net rating from the sums over a five and the usage of its first option. Beyond the simple sum:
 * one ball for five players, somebody who creates the shots, and less from every further star.
 */
export function netOf(r, o, d, usage, top) {
  return (
    o + d - r.usage * (usageSquare(r, usage) - r.mean_square) + r.first * (Math.min(top, r.enough) - r.mean_first) -
    r.surplus * (Math.max(o - r.knee, 0) - r.mean_excess)
  );
}

function sums(league, five) {
  let o = 0, d = 0, usage = 0, leader = five[0];
  for (const i of five) {
    o += league.o[i];
    d += league.d[i];
    usage += league.usage[i];
    if (league.usage[i] > league.usage[leader]) leader = i;
  }
  return { o, d, usage, leader, top: league.usage[leader] };
}

export function net(league, five) {
  const { o, d, usage, top } = sums(league, five);
  return netOf(league.model.returns, o, d, usage, top);
}

/** Everything the page says about one five. */
export function rate(league, five) {
  const r = league.model.returns;
  const { o, d, usage, top, leader } = sums(league, five);
  const square = usageSquare(r, usage) - r.mean_square;
  const option = Math.min(top, r.enough) - r.mean_first;
  const excess = Math.max(o - r.knee, 0) - r.mean_excess;
  const parts = { usage: -r.usage * square, first: r.first * option, surplus: -r.surplus * excess };
  const offence = o + parts.usage + parts.first + parts.surplus;
  const extra = (r.usage_se * square) ** 2 + (r.first_se * option) ** 2 + (r.surplus_se * excess) ** 2;
  return {
    five, offence, defence: d, net: offence + d, usage, top, leader, parts,
    sum: o + d, sd: Math.sqrt(quadratic(league, gradient(league, five)) + extra),
    extrapolated: usage < r.low || usage > r.high,
  };
}

/** Sensitivity of the net rating to every rating involved: [index, weight] pairs. */
function gradient(league, five, sign = 1) {
  const r = league.model.returns;
  const o = five.reduce((s, i) => s + league.o[i], 0);
  const kept = o > r.knee ? 1 - r.surplus : 1;
  return five.flatMap((i) => [[i, sign * kept], [league.size + i, sign]]);
}

function quadratic(league, g) {
  let v = 0;
  for (let a = 0; a < g.length; a++) {
    v += g[a][1] * g[a][1] * league.cov(g[a][0], g[a][0]);
    for (let b = a + 1; b < g.length; b++) v += 2 * g[a][1] * g[b][1] * league.cov(g[a][0], g[b][0]);
  }
  return v;
}

/** Difference between two fives. Shared players cancel out, and so does their uncertainty. */
export function compare(league, a, b) {
  const g = new Map();
  for (const [i, w] of [...gradient(league, a), ...gradient(league, b, -1)]) g.set(i, (g.get(i) || 0) + w);
  const pairs = [...g].filter(([, w]) => Math.abs(w) > 1e-12);
  const gain = net(league, a) - net(league, b);
  const sd = Math.sqrt(Math.max(quadratic(league, pairs), 0));
  return { gain, sd, better: sd > 0 ? phi(gain / sd) : 0.5 };
}

/** How the average net rating of a rotation moves with every rating: index to weight. */
function leanOf(league, plan) {
  const g = new Map();
  const total = plan.reduce((s, p) => s + p.minutes, 0);
  for (const p of plan) for (const [i, w] of gradient(league, p.five)) g.set(i, (g.get(i) || 0) + (w * p.minutes) / total);
  return g;
}

/** Uncertainty of the average net rating of a rotation. */
export const planSpread = (league, plan) => Math.sqrt(quadratic(league, [...leanOf(league, plan)]));

/** A rotation compared with what the team really did in its last games. */
export function againstRecent(league, team, plan, net) {
  const { recent } = league.teams[team];
  const g = leanOf(league, plan);
  for (const [i, o, d] of recent.lean) {
    g.set(i, (g.get(i) || 0) - o);
    g.set(league.size + i, (g.get(league.size + i) || 0) - d);
  }
  const sd = Math.sqrt(quadratic(league, [...g]) + recent.rest);
  const gain = net - recent.net;
  return { gain, sd, better: phi(gain / sd) };
}

/**
 * Points in the final margin for every point of net rating. Leads melt: the side in front plays
 * below its rating, so only a share of the simple sum over all possessions is left at the end.
 */
export const perGame = ({ model }) => (model.pace / 100) * model.kept;

/** Chance of winning a full game with this difference in net rating. */
export function winChance(league, difference, home = 0) {
  const { home: edge, margin_sd } = league.model;
  return phi(((difference + home * edge) * perGame(league)) / margin_sd);
}

/** Spread of a net rating over a number of possessions per side that comes from luck alone. */
export const luck = (league, nOff, nDef) => 100 * Math.sqrt(league.model.sigma2 * (1 / nOff + 1 / nDef));

// --------------------------------------------------------------------------- best fives

/** Is this the kind of five that real teams use? `model.shape.share` says how much of real play is covered. */
export function realistic(league, five) {
  const { guards, bigs, centres, inches } = league.model.shape;
  const p = league.players;
  let g = 0, b = 0, c = 0, h = 0;
  for (const i of five) {
    g += p.guard[i];
    b += p.big[i];
    c += p.centre[i];
    h += p.inches[i];
  }
  return g >= guards && b <= bigs && c <= centres && h >= inches[0] && h <= inches[1];
}

/** All fives from a list of players, best first. */
export function allFives(league, players, { shape = true, locked = [] } = {}) {
  const r = league.model.returns;
  const { o, d, usage } = league;
  const n = players.length;
  const out = [];
  for (let a = 0; a < n - 4; a++)
    for (let b = a + 1; b < n - 3; b++)
      for (let c = b + 1; c < n - 2; c++)
        for (let e = c + 1; e < n - 1; e++)
          for (let f = e + 1; f < n; f++) {
            const five = [players[a], players[b], players[c], players[e], players[f]];
            if (locked.length && !locked.every((i) => five.includes(i))) continue;
            if (shape && !realistic(league, five)) continue;
            const so = o[five[0]] + o[five[1]] + o[five[2]] + o[five[3]] + o[five[4]];
            const sd = d[five[0]] + d[five[1]] + d[five[2]] + d[five[3]] + d[five[4]];
            const su = usage[five[0]] + usage[five[1]] + usage[five[2]] + usage[five[3]] + usage[five[4]];
            const top = Math.max(usage[five[0]], usage[five[1]], usage[five[2]], usage[five[3]], usage[five[4]]);
            out.push({ five, net: netOf(r, so, sd, su, top) });
          }
  return out.sort((x, y) => y.net - x.net);
}

/** Best single replacement for every bench player in place of one of the five. */
export function swaps(league, five, out, bench, shape = false) {
  const base = net(league, five);
  return bench
    .map((i) => {
      const next = five.map((p) => (p === out ? i : p));
      return { player: i, five: next, change: net(league, next) - base, allowed: !shape || realistic(league, next) };
    })
    .sort((a, b) => b.change - a.change);
}

export function bestSwap(league, five, bench, shape = true) {
  let best = null;
  for (const out of five)
    for (const s of swaps(league, five, out, bench, shape))
      if (s.allowed && (!best || s.change > best.change)) best = { ...s, out };
  return best && best.change > 0 ? best : null;
}

/** Lower-triangular square root of the covariance of these players' ratings. */
function cholesky(league, index) {
  const n = index.length;
  const l = Array.from({ length: n }, () => new Float64Array(n));
  for (let i = 0; i < n; i++)
    for (let j = 0; j <= i; j++) {
      let s = league.cov(index[i], index[j]);
      for (let k = 0; k < j; k++) s -= l[i][k] * l[j][k];
      l[i][j] = i === j ? Math.sqrt(Math.max(s, 1e-9)) : s / l[j][j];
    }
  return l;
}

/** Chance that each of these fives is truly the best one, given how uncertain the ratings are. */
export function chanceOfBest(league, fives, { draws = 2000, seed = 7 } = {}) {
  const players = [...new Set(fives.flat())];
  const place = new Map(players.map((p, i) => [p, i]));
  const index = [...players, ...players.map((p) => league.size + p)];
  const root = cholesky(league, index);
  const mean = index.map((i) => (i < league.size ? league.o[i] : league.d[i - league.size]));
  const own = fives.map((f) => sums(league, f));
  const spots = fives.map((f) => f.map((i) => place.get(i)));
  const base = league.model.returns;
  const { normal } = random(seed);
  const wins = new Float64Array(fives.length);
  const n = index.length, p = players.length;
  const z = new Float64Array(n), x = new Float64Array(n);
  for (let k = 0; k < draws; k++) {
    for (let i = 0; i < n; i++) z[i] = normal();
    for (let i = 0; i < n; i++) {
      let s = mean[i];
      for (let j = 0; j <= i; j++) s += root[i][j] * z[j];
      x[i] = s;
    }
    const r = { ...base };
    for (const c of ['usage', 'first', 'surplus']) r[c] += r[`${c}_se`] * normal();
    let best = -Infinity, winner = 0;
    for (let f = 0; f < fives.length; f++) {
      const [a, b, c, d, e] = spots[f];
      const value = netOf(r, x[a] + x[b] + x[c] + x[d] + x[e], x[p + a] + x[p + b] + x[p + c] + x[p + d] + x[p + e], own[f].usage, own[f].top);
      if (value > best) {
        best = value;
        winner = f;
      }
    }
    wins[winner]++;
  }
  return Array.from(wins, (w) => w / draws);
}

/**
 * Best fives out of the whole league, with proof.
 *
 * The rating is linear except for three corrections. Two are concave, and a concave curve lies
 * below its tangents; the third is at most what the most used player of the pool can give. With
 * tangents and that maximum in their place every player gets a fixed score, and the sum of five
 * scores can never be below the true rating. Searching in order of that score, a branch is
 * dropped as soon as its best possible sum falls short of what has been found already.
 */
export function bestOfLeague(league, { pool, locked = [], top = 5, shape = true } = {}) {
  const r = league.model.returns;
  const { o, d, usage } = league;
  const players = (pool || Array.from({ length: league.size }, (_, i) => i)).filter((i) => !locked.includes(i));
  const need = 5 - locked.length;
  if (need < 0 || players.length < need) return { found: [], rated: 0 };
  const guess = [...players].sort((a, b) => o[b] + d[b] - o[a] - d[a]).slice(0, need);
  const at = [...locked, ...guess].reduce((s, i) => s + usage[i], 0);
  const u0 = (at - 100) / 10;
  const slope = 2 * clamp(u0, (r.low - 100) / 10, (r.high - 100) / 10);
  const score = (i) => (1 - r.surplus) * o[i] + d[i] - (r.usage * slope * usage[i]) / 10;
  const peak = Math.min(Math.max(...[...locked, ...players].map((i) => usage[i])), r.enough);
  const constant =
    -r.usage * (usageSquare(r, at) - slope * u0 - 10 * slope - r.mean_square) +
    Math.max(r.first * peak, 0) - r.first * r.mean_first + r.surplus * (r.knee + r.mean_excess);
  const order = players.map((i) => [i, score(i)]).sort((a, b) => b[1] - a[1]);
  const sums = [0];
  for (const [, s] of order) sums.push(sums[sums.length - 1] + s);
  const found = [];
  let rated = 0;
  const chosen = [...locked];
  const search = (start, left, total) => {
    if (left === 0) {
      rated++;
      if (shape && !realistic(league, chosen)) return;
      const value = net(league, chosen);
      if (found.length < top || value > found[found.length - 1].net) {
        found.push({ five: [...chosen], net: value });
        found.sort((a, b) => b.net - a.net);
        if (found.length > top) found.pop();
      }
      return;
    }
    for (let i = start; i <= order.length - left; i++) {
      const bound = total + sums[i + left] - sums[i] + constant;
      if (found.length === top && bound <= found[found.length - 1].net) return;
      chosen.push(order[i][0]);
      search(i + 1, left - 1, total + order[i][1]);
      chosen.pop();
    }
  };
  search(0, need, locked.reduce((s, i) => s + score(i), 0));
  return { found, rated };
}

// ------------------------------------------------------------------------------ rotation

/**
 * Fewest and most minutes of a player in a suggested rotation: the range that coaches really
 * use in the playoffs for players with the same usual minutes. Nobody has to play straight after
 * an injury.
 */
export function minuteRange(league, i) {
  const { usual: x, low, high, most, short } = league.model.habits;
  const u = league.players.usual[i];
  const at = (y) => {
    if (u <= x[0]) return u + y[0] - x[0];
    const k = x.findIndex((v) => v >= u);
    if (k < 0) return u + y[y.length - 1] - x[x.length - 1];
    const t = (u - x[k - 1]) / (x[k] - x[k - 1]);
    return u + (1 - t) * (y[k - 1] - x[k - 1]) + t * (y[k] - x[k]);
  };
  const top = Math.min(Math.max(at(high), high[0]), most);
  const least = Math.floor(clamp(at(low), 0, top));
  return { low: least < short || !league.available(i) ? 0 : least, high: Math.ceil(top) };
}

/**
 * Linear programme: minutes for every five, 48 in total, every player within the limits, best
 * margin. `limits` maps a player to { low, high }. Revised simplex; all fives are priced in
 * every step, so the result is the exact optimum.
 */
export function rotation(league, fives, limits, minutes = GAME) {
  const players = [...limits.keys()];
  const n = players.length;
  const row = new Map(players.map((p, i) => [p, i]));
  // rows: one upper limit per player, a lower limit where there is one, and the 48 minutes
  const floors = players.map((p, i) => i).filter((i) => limits.get(players[i]).low > 0);
  const floorRow = new Array(n).fill(-1);
  floors.forEach((i, k) => (floorRow[i] = n + k));
  const m = n + floors.length + 1, total = m - 1;
  const perMinute = perGame(league) / GAME;
  const columns = fives.map((f) => {
    const upper = f.five.map((p) => row.get(p));
    return [...upper, ...upper.map((i) => floorRow[i]).filter((r) => r >= 0), total];
  });
  const value = fives.map((f) => f.net * perMinute);
  const BIG = 1e3;
  // basis entries: a five k >= 0; -1 - r is the slack of row r; -1 - m - r its artificial variable
  const basis = Array.from({ length: m }, (_, r) => (r < n ? -1 - r : -1 - m - r));
  const inverse = Array.from({ length: m }, (_, i) => Float64Array.from({ length: m }, (_, j) => +(i === j)));
  const x = Float64Array.from([
    ...players.map((p, i) => limits.get(p).high + 1e-7 * (i + 1)),
    ...floors.map((i, k) => Math.max(limits.get(players[i]).low - 1e-7 * (k + 1), 0)), minutes]);
  const cost = (b) => (b >= 0 ? value[b] : b < -m ? -BIG : 0);
  const y = new Float64Array(m), step = new Float64Array(m);
  for (let iteration = 0; iteration < 5000; iteration++) {
    y.fill(0);
    for (let i = 0; i < m; i++) {
      const c = cost(basis[i]);
      if (c) for (let j = 0; j < m; j++) y[j] += c * inverse[i][j];
    }
    let enter = null, gain = 1e-9;
    for (let k = 0; k < columns.length; k++) {
      let reduced = value[k];
      for (const r of columns[k]) reduced -= y[r];
      if (reduced > gain) {
        gain = reduced;
        enter = k;
      }
    }
    for (let r = 0; r < total; r++) {
      const reduced = r < n ? -y[r] : y[r];
      if (reduced > gain) {
        gain = reduced;
        enter = -1 - r;
      }
    }
    if (enter === null) break;
    for (let i = 0; i < m; i++) {
      const line = inverse[i];
      if (enter < 0) step[i] = enter >= -n ? line[-1 - enter] : -line[-1 - enter];
      else {
        step[i] = 0;
        for (const r of columns[enter]) step[i] += line[r];
      }
    }
    let leave = -1, ratio = Infinity;
    for (let i = 0; i < m; i++)
      if (step[i] > 1e-10 && x[i] / step[i] < ratio) {
        ratio = x[i] / step[i];
        leave = i;
      }
    if (leave < 0) break;
    const pivot = step[leave];
    for (let j = 0; j < m; j++) inverse[leave][j] /= pivot;
    x[leave] = ratio;
    for (let i = 0; i < m; i++) {
      if (i === leave || Math.abs(step[i]) < 1e-14) continue;
      for (let j = 0; j < m; j++) inverse[i][j] -= step[i] * inverse[leave][j];
      x[i] -= step[i] * ratio;
    }
    basis[leave] = enter;
  }
  if (basis.some((b, i) => b < -m && x[i] > 1e-5)) return null; // no full game fits these limits
  const plan = [];
  basis.forEach((b, i) => {
    if (b >= 0 && x[i] > 1e-4) plan.push({ five: fives[b].five, net: fives[b].net, minutes: x[i] });
  });
  plan.sort((a, b) => b.minutes - a.minutes);
  const net = plan.reduce((s, p) => s + p.net * p.minutes, 0) / minutes;
  const played = new Map(players.map((p) => [p, 0]));
  for (const p of plan) for (const i of p.five) played.set(i, played.get(i) + p.minutes);
  return {
    plan, net, played,
    worth: new Map(players.map((p, i) => [p, Math.max(y[i], 0)])), // one more minute allowed
    cost: new Map(players.map((p, i) => [p, floorRow[i] < 0 ? 0 : Math.max(-y[floorRow[i]], 0)])), // the last minute required
  };
}

/** Best rotation within these limits; when injuries make that impossible, within wider ones. */
export function planMinutes(league, fives, limits) {
  for (let extra = 0; extra <= 24; extra += 2) {
    const wide = new Map([...limits].map(([i, { low, high }]) => [i, { low: Math.max(low - extra, 0), high: Math.min(high + extra, GAME) }]));
    const found = rotation(league, fives, wide);
    if (found) return { found, limits: wide, extra };
  }
  return null;
}

/**
 * Drop fives with only a moment on court and solve again, as long as a full game can still be
 * covered. Where that needs it, all limits stretch: as little as possible, at most half a minute.
 * `exact` is the best plan before that, `stretch` the minutes by which the limits have grown.
 */
export function tidyRotation(league, fives, limits, least = 1.5) {
  const exact = rotation(league, fives, limits);
  if (!exact) return null;
  const wider = (by) => new Map([...limits].map(([i, { low, high }]) => [i, { low: Math.max(low - by, 0), high: high > 0 ? high + by : 0 }]));
  let current = { ...exact, stretch: 0 };
  while (current.plan[current.plan.length - 1].minutes < least) {
    const fewer = current.plan.slice(0, -1);
    let next = null;
    for (let tenths = 0; tenths <= 5 && !next; tenths++) {
      const stretch = tenths / 10, found = rotation(league, fewer, wider(stretch));
      if (found) next = { ...found, stretch };
    }
    if (!next) break;
    current = next;
  }
  return { ...current, exact };
}

/** Call `done(player, minutes)` for every time on court without a break. Half-time is a break. */
function spells(order, players, done) {
  const on = new Float64Array(players), last = new Int32Array(players).fill(-1);
  const end = (p) => {
    if (on[p] > 1e-9) done(p, on[p]);
    on[p] = 0;
  };
  let at = 0;
  order.forEach((s, k) => {
    for (const p of s.who) last[p] = k;
    for (let p = 0; p < players; p++) if (last[p] !== k) end(p);
    const before = Math.min(Math.max(GAME / 2 - at, 0), s.minutes);
    for (const p of s.who) {
      on[p] += before;
      if (at < GAME / 2 && at + s.minutes >= GAME / 2 - 1e-6) end(p);
      on[p] += s.minutes - before;
    }
    at += s.minutes;
  });
  for (let p = 0; p < players; p++) end(p);
}

/** Numbers players from 0 and writes these numbers into every stint as `who`. */
function numbered(stints) {
  const index = new Map();
  for (const s of stints) for (const p of s.five) if (!index.has(p)) index.set(p, index.size);
  return { size: index.size, order: stints.map((s) => ({ ...s, who: s.five.map((p) => index.get(p)) })) };
}

/** The longest time that anybody stays on court without a break. */
export function longestSpell(stints) {
  const { size, order } = numbered(stints);
  let longest = 0;
  spells(order, size, (p, minutes) => (longest = Math.max(longest, minutes)));
  return longest;
}

/** The search moves pieces of about this many minutes. Longer ones leave some players without a break. */
const PIECE = 2.4;

/**
 * Put the fives of a rotation into a playable order. The most used five starts and the best one
 * finishes, because leads melt and late points stay. In between, few substitutions are weighed
 * against regular breaks: a spell on court costs nothing up to the median length for regulars in
 * the playoffs, and as much as two substitutions at the 90th percentile. Found by simulated
 * annealing: a sensible suggestion, not an optimum.
 */
export function schedule(plan, { spell, spell_high: long }, { seed = 11, tries = 12000 } = {}) {
  const best = plan.reduce((a, b) => (b.net > a.net && b.minutes > 2 ? b : a), plan[0]);
  const pieces = plan.flatMap((p) => {
    const parts = Math.max(p === best && p === plan[0] ? 2 : 1, Math.round(p.minutes / PIECE));
    return Array.from({ length: parts }, () => ({ five: p.five, net: p.net, minutes: p.minutes / parts }));
  });
  pieces.push(...pieces.splice(pieces.findLastIndex((s) => s.five === best.five), 1));
  const { size, order: first } = numbered(pieces);
  const price = (order) => {
    let total = 0;
    for (let k = 1; k < order.length; k++) for (const p of order[k].who) if (!order[k - 1].who.includes(p)) total++;
    spells(order, size, (p, m) => (total += m > spell ? 2 * ((m - spell) / (long - spell)) ** 2 : Math.max(2.5 - m, 0)));
    return total;
  };
  const { uniform } = random(seed);
  const pick = () => 1 + Math.floor(uniform() * (first.length - 2)); // the ends stay where they are
  let order = first, now = price(first), top = first, low = now;
  for (let k = 0; k < tries && first.length > 3; k++) {
    const heat = 2 * 0.02 ** (k / tries);
    const i = pick(), j = pick(), kind = uniform();
    if (i === j) continue;
    const next = [...order], from = Math.min(i, j), to = Math.max(i, j) + 1;
    if (kind < 0.4) [next[i], next[j]] = [next[j], next[i]];
    else if (kind < 0.8) next.splice(j, 0, next.splice(i, 1)[0]);
    else next.splice(from, to - from, ...order.slice(from, to).reverse());
    const value = price(next);
    if (value > now && uniform() >= Math.exp((now - value) / heat)) continue;
    [order, now] = [next, value];
    if (now < low - 1e-9) [top, low] = [order, now];
  }
  const merged = [];
  let start = 0;
  for (const { five, net, minutes } of top) {
    const previous = merged[merged.length - 1];
    if (previous && previous.five === five) previous.minutes += minutes;
    else merged.push({ five, net, minutes, start });
    start += minutes;
  }
  return merged;
}
