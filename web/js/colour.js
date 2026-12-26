// Team colours, brought to one lightness and strength, so that thirty teams look like one family.
//
// The work is done in the OKLCH space, where equal numbers look equally light and equally strong.
// Of a team's own colour only the hue is kept.

const toLinear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const toScreen = (c) => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);

/** Chroma and hue of a colour such as #1d428a. */
export function hueOf(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => toLinear(parseInt(hex.slice(i, i + 2), 16) / 255));
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const a = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
  const d = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return { chroma: Math.hypot(a, d), hue: Math.atan2(d, a) };
}

/** The colour with this lightness, chroma and hue; less chroma where a screen cannot show it. */
export function colourOf(light, chroma, hue) {
  for (let c = chroma; ; c -= 0.004) {
    const a = Math.max(c, 0) * Math.cos(hue), b = Math.max(c, 0) * Math.sin(hue);
    const l = (light + 0.3963377774 * a + 0.2158037573 * b) ** 3;
    const m = (light - 0.1055613458 * a - 0.0638541728 * b) ** 3;
    const s = (light - 0.0894841775 * a - 1.291485548 * b) ** 3;
    const rgb = [
      4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
      -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
      -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ];
    if (c > 0 && rgb.some((v) => v < -0.0005 || v > 1.0005)) continue;
    return `#${rgb.map((v) => Math.round(255 * Math.min(1, Math.max(0, toScreen(Math.max(v, 0))))).toString(16).padStart(2, '0')).join('')}`;
  }
}

function tone(team, light, chroma) {
  const own = hueOf(team.colors[0]);
  return colourOf(light, own.chroma < 0.03 ? 0 : chroma, own.hue); // black teams stay grey
}

/** The deep ground of a team; neighbours of one team take turns between two steps. */
export const field = (team, step = 0) => tone(team, step % 2 ? 0.335 : 0.31, 0.075);

/** Light marks on that ground. */
export const glow = (team) => tone(team, 0.86, 0.085);

/** Marks of this team on the page itself, in light and in dark. */
export const strong = (team) => `light-dark(${tone(team, 0.45, 0.15)}, ${tone(team, 0.78, 0.11)})`;
