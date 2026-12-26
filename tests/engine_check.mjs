// Runs the browser engine on the exported data and prints its answers for the Python tests.
import { readFileSync } from 'node:fs';
import * as E from '../web/js/engine.js';

const data = JSON.parse(readFileSync(new URL('../web/data/league.json', import.meta.url)));
const league = new E.League(data);
const answer = { teams: [], dream: null, rate: [], times: {} };
let t = performance.now();
for (const roster of league.rosters) {
  const free = roster.filter((i) => league.available(i));
  const fives = E.allFives(league, free);
  const { found: plan, limits, extra } = E.planMinutes(league, fives, new Map(free.map((i) => [i, E.minuteRange(league, i)])));
  answer.teams.push({
    count: fives.length, best: [...fives[0].five].sort((a, b) => a - b), net: fives[0].net, rotation: plan.net,
    total: plan.plan.reduce((s, p) => s + p.minutes, 0),
    over: Math.max(...[...plan.played].map(([p, m]) => Math.max(m - limits.get(p).high, limits.get(p).low - m))),
    worth: free.map((i) => plan.worth.get(i)), cost: free.map((i) => plan.cost.get(i)), extra,
    gain: E.againstRecent(league, league.rosters.indexOf(roster), plan.plan, plan.net),
  });
  const tidy = E.tidyRotation(league, fives, limits), last = answer.teams[answer.teams.length - 1];
  last.tidy = {
    net: tidy.net, exact: tidy.exact.net, stretch: tidy.stretch, shortest: Math.min(...tidy.plan.map((p) => p.minutes)),
    total: tidy.plan.reduce((s, p) => s + p.minutes, 0), fives: [tidy.exact.plan.length, tidy.plan.length],
    over: Math.max(...[...tidy.played].map(([p, m]) => Math.max(m - limits.get(p).high, limits.get(p).low - m))),
  };
  const order = E.schedule(tidy.plan, league.model.habits);
  const minutes = (list, five) => list.filter((s) => s.five === five).reduce((s, p) => s + p.minutes, 0);
  last.order = {
    starts: order[0].five === tidy.plan[0].five,
    ends: order[order.length - 1].net === Math.max(...tidy.plan.filter((p) => p.minutes > 2).map((p) => p.net)),
    wrong: Math.max(...tidy.plan.map((p) => Math.abs(p.minutes - minutes(order, p.five)))),
    longest: E.longestSpell(order), unordered: E.longestSpell(tidy.plan),
  };
  const r = E.rate(league, fives[0].five);
  answer.rate.push({ five: fives[0].five, net: r.net, sd: r.sd, offence: r.offence, defence: r.defence });
}
answer.times.teams = performance.now() - t;
t = performance.now();
answer.dream = E.bestOfLeague(league, { top: 10 });
answer.times.dream = performance.now() - t;
answer.free = E.bestOfLeague(league, { top: 10, shape: false });
answer.phi = [-3, -1, 0, 0.5, 2].map(E.phi);
const shots = new E.Shots(JSON.parse(readFileSync(new URL('../web/data/shots.json', import.meta.url))));
const sum = (list) => list.reduce((a, b) => a + b, 0);
answer.shots = Array.from({ length: league.size }, (_, i) => {
  const { n, made, x, y } = shots.of(i);
  return { i, n, made, x: sum([...x]), y: sum([...y]), rim: shots.habits(i).rim, three: shots.habits(i).three };
});
console.log(JSON.stringify(answer));
