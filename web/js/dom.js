// Small helpers for building elements and writing numbers.

const SVG = 'http://www.w3.org/2000/svg';

function fill(node, attributes, children) {
  for (const [key, value] of Object.entries(attributes || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key === 'style' && typeof value === 'object') for (const [k, v] of Object.entries(value)) node.style.setProperty(k, v);
    else if (key === 'class') node.setAttribute('class', value);
    else if (key in node && !(node instanceof SVGElement) && typeof value !== 'string') node[key] = value;
    else node.setAttribute(key, value === true ? '' : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

/** HTML element. Text always goes in as text, never as markup. */
export const h = (tag, attributes, ...children) => fill(document.createElement(tag), attributes, children);

/** SVG element. */
export const s = (tag, attributes, ...children) => fill(document.createElementNS(SVG, tag), attributes, children);

/** Replace everything inside a node; empty and false entries are skipped. */
export function put(node, ...children) {
  node.replaceChildren();
  return fill(node, null, children);
}

/**
 * Draw again without losing the keyboard focus. Elements that are replaced carry a `data-key`,
 * and the one with the same key gets the focus back.
 */
export function keepFocus(root, draw) {
  const held = root.contains(document.activeElement) ? document.activeElement.closest('[data-key]')?.dataset.key : null;
  draw();
  if (!held || root.querySelector(`[data-key="${held}"]:focus`)) return;
  (root.querySelector(`[data-key="${held}"]`) || $('#main')).focus({ preventScroll: true });
}

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const MINUS = '\u2212';

/** +4.2, −1.3, 0.0 with a real minus sign. */
export function signed(x, digits = 1) {
  const text = Math.abs(x).toFixed(digits);
  if (Number(text) === 0) return text;
  return (x > 0 ? '+' : MINUS) + text;
}

export const plain = (x, digits = 1) => (x < 0 && Number(Math.abs(x).toFixed(digits)) !== 0 ? MINUS : '') + Math.abs(x).toFixed(digits);
export const percent = (p, digits = 0) => `${(100 * p).toFixed(digits)}%`;

/** A chance in words that never claim certainty. */
export function chance(p) {
  if (p > 0.99) return 'over 99%';
  if (p < 0.01) return 'under 1%';
  return percent(p);
}

export const thousands = (n) => Math.round(n).toLocaleString('en-GB');
export const day = (iso) => (iso ? iso.split('-').reverse().join('/') : '');
export const feet = (inches) => `${Math.floor(inches / 12)}\u2032${Math.round(inches % 12)}\u2033`;
/** Credit for the data, in the words its publishers ask for. */
export const credit = () => h('a', { href: 'https://github.com/sportsdataverse/sportsdataverse-data/releases', rel: 'noopener' },
  'Data: SportsDataverse (sportsdataverse.org), CC BY 4.0');

export const tone = (x) => (Math.abs(x) < 0.05 ? 'even' : x > 0 ? 'good' : 'bad');

export const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Run a number from its old to its new value. */
export function count(node, from, to, write, time = 600) {
  cancelAnimationFrame(node.counting);
  if (calm() || Math.abs(from - to) < 0.05 || document.hidden) {
    node.textContent = write(to);
    return;
  }
  const start = performance.now();
  const tick = (now) => {
    const t = Math.min((now - start) / time, 1);
    node.textContent = write(from + (to - from) * (1 - (1 - t) ** 3));
    if (t < 1) node.counting = requestAnimationFrame(tick);
  };
  node.counting = requestAnimationFrame(tick);
}

// ------------------------------------------------------------------------------ tooltip

let bubble;

/** Show `content` just above a point of the window. */
export function tipAt(x, y, content) {
  bubble ||= document.body.appendChild(h('div', { class: 'tip', role: 'status' }));
  bubble.replaceChildren(...[content].flat(Infinity).filter(Boolean));
  bubble.classList.add('shown');
  const { offsetWidth: w, offsetHeight: height } = bubble;
  bubble.style.left = `${Math.max(8, Math.min(innerWidth - w - 8, x - w / 2))}px`;
  bubble.style.top = `${y - height - 14 < 8 ? y + 18 : y - height - 14}px`;
}

export const hideTip = () => bubble?.classList.remove('shown');

/** Show `content` near the pointer or the focused element. */
export function tip(node, content) {
  const show = (event) => {
    const box = node.getBoundingClientRect();
    tipAt(event.clientX || box.left + box.width / 2, event.clientY || box.top, content(event));
  };
  node.addEventListener('pointerenter', show);
  node.addEventListener('pointermove', show);
  // after a tap the bubble stays until the next tap or scroll
  node.addEventListener('pointerleave', (event) => event.pointerType !== 'touch' && hideTip());
  node.addEventListener('focus', (event) => node.matches(':focus-visible') && show(event));
  node.addEventListener('blur', hideTip);
  return node;
}

addEventListener('scroll', hideTip, { passive: true });
addEventListener('pointerdown', hideTip, { capture: true });
