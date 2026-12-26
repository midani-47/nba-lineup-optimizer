// Menus used by several views.

import { h } from './dom.js';

export const ALL = 'all';

const inOrder = (league) => league.teams.map((t, i) => [`${t.city} ${t.name}`, i]).sort((a, b) => a[0].localeCompare(b[0]));

export function teamPicker({ league, state }, { all = false, onchange, label = 'Team' }) {
  const select = h('select', { 'aria-label': label, onchange: () => onchange(select.value === ALL ? ALL : Number(select.value)) },
    all && h('option', { value: ALL, selected: state.team === ALL }, 'All 30 teams'),
    inOrder(league).map(([name, i]) => h('option', { value: String(i), selected: state.team === i }, name)));
  return h('label', { class: 'pick' }, select);
}

export function rivalPicker({ league, state }, onchange) {
  const select = h('select', { 'aria-label': 'Opponent', onchange: () => ((state.rival = Number(select.value)), onchange()) },
    inOrder(league).map(([name, i]) => h('option', { value: String(i), selected: i === state.rival }, name)));
  return h('span', { class: 'pick' }, select);
}
