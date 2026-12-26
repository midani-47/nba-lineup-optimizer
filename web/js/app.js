// Start-up, navigation and the state shared by all views.

import { h, $, $$, credit, day, hideTip } from './dom.js';
import { League, Shots } from './engine.js';
import { homeView } from './home.js';
import { lineupView } from './lineup.js';
import { rotationView } from './rotation.js';
import { leagueView } from './league.js';
import { playersView } from './players.js';
import { evidenceView } from './evidence.js';
import { ALL } from './pickers.js';

const TITLES = { lineup: 'Any five on the court', rotation: 'Best rotation', league: 'All teams', players: 'All players', evidence: 'Evidence' };
const VIEWS = { home: homeView, lineup: lineupView, rotation: rotationView, league: leagueView, players: playersView, evidence: evidenceView };

const FONTS = ['400 16px Archivo', '500 40px "Noto Serif Display"']; // names are measured, so the letters come first

/** Data files; the single-file build puts them into the page instead. */
export async function load(name) {
  const inline = document.getElementById(`data-${name}`);
  if (inline) return JSON.parse(inline.textContent);
  const answer = await fetch(`data/${name}.json`);
  if (!answer.ok) throw new Error(`data/${name}.json could not be loaded (${answer.status})`);
  return answer.json();
}

class App {
  constructor(league) {
    this.league = league;
    this.state = { team: 0, five: [], selected: null, locked: new Set(), injured: false, shape: true, rival: 0, past: [], limits: new Map(), free: false };
    const strongest = league.teams.map((t, i) => [t.recent.net, i]).sort((a, b) => b[0] - a[0]);
    this.setTeam(strongest[0][1]);
    this.state.rival = strongest[1][1];
  }

  get team() {
    return this.state.team === ALL ? null : this.league.teams[this.state.team];
  }

  /** A data file that the ratings do not need, fetched once. */
  load(name) {
    this.files ||= {};
    return (this.files[name] ||= load(name));
  }

  /** The last shots of every player. */
  shots() {
    return (this.allShots ||= this.load('shots').then((data) => new Shots(data)));
  }

  /** Players to choose from: one roster or the whole league. */
  pool({ injured = this.state.injured } = {}) {
    const { league, state } = this;
    const list = state.team === ALL ? Array.from({ length: league.size }, (_, i) => i) : league.rosters[state.team];
    return injured ? list : list.filter((i) => league.available(i));
  }

  setTeam(team) {
    this.state.team = team;
    this.state.locked.clear();
    this.state.selected = null;
    this.state.past = [];
    if (team === ALL) return;
    this.state.home = team;
    this.state.five = [...this.league.teams[team].recent.most_used];
  }

  setFive(five) {
    this.state.past.push([...this.state.five]);
    this.state.five = [...five];
  }

  address(view = this.view) {
    const { league, state } = this;
    const team = state.team === ALL ? 'NBA' : league.teams[state.team].code;
    const five = state.five.map((i) => league.players.id[i]).join('-');
    if (view === 'lineup') return `#lineup/${team}/${five}`;
    if (view === 'rotation') return `#rotation/${league.teams[state.home].code}`;
    if (view === 'players' && state.player !== undefined) return `#players/${league.players.id[state.player]}`;
    return `#${view}`;
  }

  /** Keep the address in step, so that a link always shows the same five. */
  remember() {
    try {
      history.replaceState(null, '', this.address());
    } catch { /* some embedded pages may not change their address */ }
  }

  route() {
    const [view, team, detail] = location.hash.slice(1).split('/');
    this.view = VIEWS[view] ? view : 'home';
    const { league, state } = this;
    if (team && ['lineup', 'rotation'].includes(this.view)) {
      const index = team === 'NBA' ? ALL : league.teams.findIndex((t) => t.code === team);
      if (index !== -1 && index !== state.team) this.setTeam(index);
      const five = (detail || '').split('-').map((id) => league.byId.get(Number(id))).filter((i) => i !== undefined);
      if (new Set(five).size === 5) state.five = five;
    }
    if (this.view === 'players' && league.byId.has(Number(team))) state.player = league.byId.get(Number(team));
    this.show();
  }

  show() {
    hideTip();
    document.title = [TITLES[this.view], 'NBA Lineup Optimizer'].filter(Boolean).join(' | ');
    for (const a of $$('.top nav a')) {
      if (a.dataset.view === this.view) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
      a.href = this.address(a.dataset.view);
    }
    const main = $('#main');
    main.replaceChildren(VIEWS[this.view](this));
    window.scrollTo(0, 0);
  }
}

function theme() {
  const root = document.documentElement;
  const read = () => root.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  try {
    const saved = localStorage.getItem('theme');
    if (saved && !root.dataset.theme) root.dataset.theme = saved;
  } catch { /* storage can be blocked, the page works without it */ }
  $('.theme').addEventListener('click', () => {
    root.dataset.theme = read() === 'dark' ? 'light' : 'dark';
    try {
      localStorage.setItem('theme', root.dataset.theme);
    } catch { /* see above */ }
  });
}

async function start() {
  theme();
  // a line under the header as soon as something lies beneath it
  const edge = () => $('.top').classList.toggle('moved', scrollY > 6);
  addEventListener('scroll', edge, { passive: true });
  $('.skip').addEventListener('click', (event) => {
    event.preventDefault(); // the address belongs to the views
    $('#main').focus();
  });
  try {
    const [data] = await Promise.all([load('league'), ...FONTS.map((font) => document.fonts?.load(font).catch(() => { /* another font will do */ }))]);
    const app = new App(new League(data));
    window.addEventListener('hashchange', () => app.route());
    app.route();
    const { meta } = data;
    $('.foot').replaceChildren(h('p', null,
      `Games through ${day(meta.through)}, injuries as listed on ${day(meta.injuries)}. `, credit(), '. ',
      h('span', { class: 'portraits' }, 'Portraits: NBA, loaded from nba.com. '), 'Independent project, not connected to the NBA or its teams.'));
  } catch (error) {
    $('#main').replaceChildren(h('p', { class: 'loading' },
      `The ratings could not be loaded: ${error.message}. Start the app with "lineuplab serve", or open the single-file version.`));
  }
}

start();
