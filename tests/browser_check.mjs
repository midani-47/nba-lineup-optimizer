// Drives the app in a real Chrome, the way a visitor would: node tests/browser_check.mjs <address> [part]
// Prints one line per check and ends with exit code 1 if any of them failed. No packages needed.
// The portraits are answered here, so the league's server is never asked.

import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const CHROME = [
  process.env.CHROME, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome',
  '/usr/bin/chromium', '/usr/bin/chromium-browser', 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
].find((path) => path && existsSync(path));
if (process.argv[2] === '--find') process.exit(CHROME ? 0 : 1);
const [, , address, wanted] = process.argv;
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

// ------------------------------------------------------------------------------------ browser

const profile = mkdtempSync(join(tmpdir(), 'lineuplab-'));
const port = 9300 + Math.floor(Math.random() * 600);
const chrome = spawn(CHROME, [
  '--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--no-first-run', '--hide-scrollbars',
  '--disable-extensions', '--allow-file-access-from-files', 'about:blank'], { stdio: 'ignore' });
let target;
for (let i = 0; i < 100 && !target; i++) {
  await wait(100);
  try {
    target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === 'page');
  } catch { /* not up yet */ }
}
const socket = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((done) => (socket.onopen = done));
let last = 0;
const waiting = new Map();
const complaints = [], fetched = new Set(), refused = new Set();
const PORTRAITS = 'https://cdn.nba.com/headshots/nba/latest/';
const PICTURE = Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="760"><circle cx="520" cy="255" r="160"/></svg>').toString('base64');
let portraits = true; // whether they can be reached
socket.onmessage = (message) => {
  const d = JSON.parse(message.data);
  if (d.id) waiting.get(d.id)?.(d.result ?? { error: d.error });
  if (d.method === 'Fetch.requestPaused') {
    const { requestId, request: { url } } = d.params;
    if (portraits && url.startsWith(PORTRAITS)) {
      send('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'image/svg+xml' }], body: PICTURE });
    } else {
      refused.add(url);
      send('Fetch.failRequest', { requestId, errorReason: 'InternetDisconnected' });
    }
  }
  if (d.method === 'Runtime.exceptionThrown') complaints.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
  if (d.method === 'Runtime.consoleAPICalled') complaints.push(d.params.args.map((a) => a.value ?? a.description).join(' '));
  if (d.method === 'Network.requestWillBeSent') fetched.add(d.params.request.url.split('#')[0]);
  if (d.method === 'Log.entryAdded' && !refused.has(d.params.entry.url)) complaints.push(`${d.params.entry.text} ${d.params.entry.url || ''}`);
};
const send = (method, params = {}) => new Promise((done) => {
  waiting.set(++last, done);
  socket.send(JSON.stringify({ id: last, method, params }));
});
for (const domain of ['Runtime', 'Log', 'Page', 'Network']) await send(`${domain}.enable`);
await send('Fetch.enable', { patterns: [{ urlPattern: 'https://*' }] });
await send('Emulation.setFocusEmulationEnabled', { enabled: true }); // like a window that somebody uses

const run = async (code) => {
  const r = await send('Runtime.evaluate', { expression: code, awaitPromise: true, returnByValue: true, userGesture: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
};
/** Wait until an expression is true, so that slow machines do not fail. */
const until = async (code, ms = 8000) => {
  for (const end = Date.now() + ms; Date.now() < end; await wait(60)) if (await run(code)) return true;
  return false;
};
const size = (width, height, mobile = false) => send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile });
const go = async (hash) => {
  await send('Page.navigate', { url: 'about:blank' });
  await send('Page.navigate', { url: address + hash });
  await until('document.querySelector("main h1") !== null && document.querySelector(".loading") === null');
  await wait(250);
};
const KEYS = { Tab: 9, Enter: 13, Escape: 27, ArrowLeft: 37, ArrowRight: 39 };
const press = async (key, times = 1) => {
  for (let i = 0; i < times; i++) {
    const event = { key, code: key, windowsVirtualKeyCode: KEYS[key] };
    await send('Input.dispatchKeyEvent', { type: key === 'Enter' ? 'keyDown' : 'rawKeyDown', ...event, ...(key === 'Enter' && { text: '\r' }) });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', ...event });
  }
  await wait(250);
};

// ------------------------------------------------------------------------------------- checks

let failed = 0;
const check = (name, ok, detail = '') => {
  if (!ok) failed++;
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${ok || detail === '' ? '' : ` (${JSON.stringify(detail)})`}`);
};
const FIVE = '[...document.querySelectorAll(".player")].map((n) => n.dataset.player).sort().join()';
const NET = 'document.querySelector(".net [role=status]").textContent.split(" ")[0]';
const button = (text, scope = 'main') => `[...document.querySelectorAll("${scope} button")].find((b) => b.textContent.startsWith("${text}"))`;
const click = async (code) => {
  await run(`(() => { const node = ${code}; node.focus({ preventScroll: true }); node.click(); })()`);
  await wait(250);
};
const KIND = 'document.querySelector(".kind").textContent';
const value = (text) => parseFloat(text.replace('\u2212', '-'));

const parts = {};

parts.home = async () => {
  await go('');
  check('the app opens on the home page', await run('document.querySelector(".home h1") !== null'));
  check('five players hang there with their portraits', await until('document.querySelectorAll(".exhibit .poster.seen").length === 5'));
  const caption = 'document.querySelector(".legend-home").innerText';
  check('the caption explains the picture', (await run(caption)).includes('the basket at the face'));
  const credit = 'document.querySelector(".foot").innerText.includes("Portraits: NBA")';
  check('the portraits are credited', await run(credit));

  // the claim in the headline is only made if the numbers support it
  const claim = await run('document.querySelector(".crossing")?.getAttribute("aria-label") ?? ""');
  const [starsSum, starsNet, oursSum, oursNet] = [...claim.matchAll(/[+\u2212]\d+\.\d/g)].map(([text]) => value(text));
  const sure = Number((await run('document.querySelector(".why p")?.textContent ?? ""')).match(/(\d+)% sure/)?.[1] ?? 0);
  const bold = (await run('document.querySelector("h1").textContent')) === 'The best five is not the five best players';
  check('the headline agrees with the numbers', bold ? sure >= 80 && oursNet > starsNet && oursSum <= starsSum : sure <= 80, { bold, claim, sure });

  await click(button('Hide the faces'));
  check('the faces can be hidden', await until('[...document.querySelectorAll(".exhibit img")].every((n) => getComputedStyle(n).opacity === "0")'));
  check('and the caption follows', !(await run(caption)).includes('at the face') && (await run(`${button('Show the faces')} !== undefined`)));
  await click(button('Show the faces'));
  check('and brought back', await until('[...document.querySelectorAll(".exhibit img")].every((n) => getComputedStyle(n).opacity === "1")'));

  const worth = await run('document.querySelector(".worth .huge").textContent');
  await click('document.querySelector(".worth .button")');
  await until('document.querySelector(".player") !== null');
  check('the five of the home page opens on the court', (await run(NET)) === worth && (await run(KIND)) === 'Best five in the league', [worth, await run(NET), await run(KIND)]);
  await click('document.querySelector(".mark")');
  check('the name of the app leads back home', await until('document.querySelector(".home") !== null'));

  check('all teams can be chosen', (await run('document.querySelectorAll(".tile").length')) === 30);
  await click(button('Choose a team'));
  check('the button leads to them', await run('document.activeElement.matches(".teams")'));
  const tile = 'document.querySelectorAll(".tile")[12]';
  await run(`${tile}.focus()`);
  check('a team shows its best player', await until(`${tile}.matches(".seen")`));
  const promised = await run(`${tile}.querySelector("b").textContent`);
  await click(tile);
  await until('document.querySelector(".player") !== null');
  check('and opens with its best five', (await run(KIND)).startsWith('Best five available to the ') && Math.abs(value(await run(NET)) - value(promised)) < 0.15, [promised, await run(NET), await run(KIND)]);

  await go('#home');
  check('three findings are drawn', await until('document.querySelectorAll(".three .chart").length === 3'));
  check('every other view is announced', (await run('[...document.querySelectorAll(".index a")].map((n) => n.getAttribute("href").split("/")[0]).join()')) === '#rotation,#league,#players,#evidence');
  check('no placeholder is left on the home page', await run('!/undefined|NaN|null|\\[object/.test(document.querySelector("main").textContent)'));
};

parts.bare = async () => {
  portraits = false;
  await go('#home');
  check('without portraits the shots lie on a court', await until('document.querySelectorAll(".exhibit .poster.bare").length === 5 && document.querySelector(".exhibit img") === null'));
  check('and the caption does not speak of faces', !/face/i.test(await run('document.querySelector(".legend-home").innerText')));
  check('nor the footer of portraits', !(await run('document.querySelector(".foot").innerText')).includes('Portraits'));
  await go('#lineup/BOS');
  check('every player keeps the name', (await until('document.querySelectorAll(".player.bare").length === 5')) && await run('[...document.querySelectorAll(".player strong")].every((n) => n.textContent.length > 1 && n.getBoundingClientRect().height > 10)'));
  check('and on the bench the number', await until('[...document.querySelectorAll(".seat .face")].slice(0, 5).every((n) => n.innerText.trim() !== "" && getComputedStyle(n.querySelector("b")).opacity === "1")'));
  await go('#players');
  check('the card works as well', await until('document.querySelector(".card .poster.bare") !== null'));
};

parts.court = async () => {
  await go('#lineup/DEN');
  const start = await run(FIVE), net = await run(NET);
  check('five players stand on the court', start.split(',').length === 5, start);
  check('the address holds the five', await run('location.hash.split("/")[2].split("-").length === 5'));
  await run('document.querySelector(".player").focus()');
  const chosen = await run('document.activeElement.dataset.player');
  await press('Enter');
  check('a player can be selected with the keyboard', await run('document.activeElement.getAttribute("aria-pressed")') === 'true');
  check('the focus stays on the selected player', await run('document.activeElement.dataset.player') === chosen);
  check('replacements are offered under the court', await run('document.querySelectorAll(".advice button").length') === 3);
  check('the bench shows the change for each player', await run('document.querySelector(".bench .change.good, .bench .change.bad") !== null'));
  await press('Escape');
  check('Escape ends the selection', await run('document.querySelector(".player[aria-pressed=true]") === null'));
  await click('document.querySelector(".player")');
  await click('document.querySelector(".advice button")');
  check('a replacement changes the five', (await run(FIVE)) !== start);
  await click(button('Undo'));
  check('undo brings the old five back', (await run(FIVE)) === start && (await run(NET)) === net);
  await click('document.querySelector(".seat:not(:disabled)")');
  check('a bench player can wait for a place', await run('document.querySelectorAll(".player .tag.change").length') === 5);
  await click('document.querySelector(".player")');
  check('and then takes it', (await run(FIVE)) !== start);

  // keeping a player
  await go('#lineup/DEN');
  const weakest = await run('[...document.querySelectorAll(".player")].sort((a, b) => parseFloat(a.querySelector("b").textContent.replace("\\u2212", "-")) - parseFloat(b.querySelector("b").textContent.replace("\\u2212", "-")))[0].dataset.player');
  await click(`document.querySelector('.player[data-player="${weakest}"]')`);
  await click(button('Keep'));
  check('the focus stays on the keep button', await run('document.activeElement.textContent.startsWith("Stop keeping")'));
  await click(button('Best five'));
  check('the best five includes a player who is kept', (await run(FIVE)).split(',').includes(weakest));
  check('and says so', (await run('document.querySelector(".kind").textContent')) === 'Best five around the players you keep');

  // other pools
  await go('#lineup/DEN');
  const pool = await run('document.querySelectorAll(".seat:not(:disabled)").length');
  await run('document.querySelector(".bench").parentNode.querySelector("[data-key=injured]").focus()');
  await click('document.querySelector("[data-key=injured]")');
  check('injured players can be included', (await run('document.querySelectorAll(".seat:not(:disabled)").length')) >= pool);
  check('the focus stays on the check box', (await run('document.activeElement.dataset.key')) === 'injured');
  await run('(() => { const s = document.querySelector(".chooser select"); s.value = "all"; s.dispatchEvent(new Event("change")); })()');
  await wait(400);
  await click(button('Best five'));
  const dream = parseFloat((await run(NET)).replace('+', ''));
  check('the best five of the league is found', (await run('document.querySelector(".kind").textContent')) === 'Best five in the league' && dream > 20, dream);

  // a link brings back the same five
  const link = await run('location.hash'), linked = await run(FIVE);
  await go(link);
  check('a link opens the same five', (await run(FIVE)) === linked);

  // the skip link
  await run('document.querySelector(".skip").focus()');
  await press('Enter');
  check('the skip link moves the focus and keeps the view', await run('document.activeElement.id === "main" && location.hash.startsWith("#lineup")'));

  // where they shoot from
  await go('#lineup/DEN');
  check('the shot map lists the five', await until('document.querySelectorAll(".where tbody tr").length === 5'));
};

parts.views = async () => {
  // the rotation
  await go('#rotation/DEN');
  const minutes = 'Math.round([...document.querySelectorAll(".lane[data-player] input.high")].reduce((sum, n) => sum + Number(n.getAttribute("aria-valuetext").match(/plays (\\d+)/)[1]), 0))';
  check('the plan fills 240 minutes', Math.abs((await run(minutes)) - 240) <= 4, await run(minutes));
  const before = await run(NET);
  await run('document.querySelector(".lane[data-player] input.high").focus()');
  await press('ArrowLeft', 14);
  await until(`${NET} !== "${before}"`);
  check('a lower limit for the best player costs points', parseFloat((await run(NET)).replace('+', '')) < parseFloat(before.replace('+', '')), await run(NET));
  check('the slider keeps the focus', await run('document.activeElement.matches("input.high")'));
  await run('(() => { for (const n of document.querySelectorAll(".lane input.high")) { n.value = 5; n.dispatchEvent(new Event("input")); } })()');
  await wait(400);
  check('impossible limits are explained', await run('!document.querySelector(".stage .note").hidden && document.querySelector(".stage .note").textContent.includes("240 minutes")'));
  await click(button('Reset'));
  check('reset brings the old plan back', (await run(NET)) === before, [before, await run(NET)]);
  await click('document.querySelector(".strip button")');
  await wait(300);
  check('a five of the plan opens on the court', await run('location.hash.startsWith("#lineup/DEN/") && document.querySelectorAll(".player").length === 5'));

  // the league
  await go('#league');
  check('all teams are listed', (await run('document.querySelectorAll(".team-row:not(.scale)").length')) === 30);
  const first = await run('document.querySelector(".team-row:not(.scale) b").textContent');
  await click(button('Hurt by injuries'));
  check('the table can be sorted', (await run('document.querySelector(".team-row:not(.scale) b").textContent')) !== first);
  await run('document.querySelector(".team-row:not(.scale)").focus()');
  await press('Enter');
  check('a team opens its rotation', await until('location.hash.startsWith("#rotation/") && document.querySelector(".night") !== null'));

  // the players
  await go('#players');
  await until('document.querySelector(".card polyline") !== null');
  check('the card shows the past of a player', await run('document.querySelectorAll(".card polyline").length === 3'));
  await run('document.querySelector("[data-key=sort-1]").focus()');
  await press('Enter');
  check('the player table can be sorted', await run('document.querySelectorAll(".ranking th[aria-sort=descending]").length === 1 && document.activeElement.dataset.key === "sort-1"'));
  await run('(() => { const s = document.querySelector(".head select"); s.value = "2"; s.dispatchEvent(new Event("change")); })()');
  await wait(300);
  check('a team can be highlighted', await run('document.querySelectorAll(".map circle.lit").length > 10'));
  const star = await run('document.querySelector(".card h2").textContent');
  await click(button('Best five around'));
  check('the best five around a player opens', await until(`location.hash.startsWith("#lineup/NBA/") && [...document.querySelectorAll(".player")].some((n) => n.getAttribute("aria-label").startsWith(${JSON.stringify(star)}))`), star);

  // the evidence
  await go('#evidence');
  check('the evidence shows its charts', (await until('document.querySelectorAll(".proof .chart").length >= 9')) && (await run('document.querySelectorAll(".proof, .events").length')) >= 11);
  check('no placeholder is left', await run('!/undefined|NaN|null|\\[object/.test(document.querySelector("main").textContent)'));

  // light and dark
  const paper = 'getComputedStyle(document.body).backgroundColor';
  const old = await run(paper);
  await click('document.querySelector(".theme")');
  check('the theme can be switched', (await run(paper)) !== old);
  await go('#lineup');
  check('and is remembered', (await run(paper)) !== old);
  await click('document.querySelector(".theme")');

};

parts.sizes = async () => {
  const { players } = JSON.parse(readFileSync(new URL('../web/data/league.json', import.meta.url)));
  const letters = (name) => Math.max(...name.split(/[ -]/).map((word) => word.length));
  const longest = [...players.id.keys()].sort((a, b) => letters(players.last[b]) - letters(players.last[a])).slice(0, 5).map((i) => players.id[i]);
  for (const [width, height, mobile] of [[1440, 900, false], [1024, 768, false], [720, 900, true], [390, 844, true], [340, 700, true]]) {
    await size(width, height, mobile);
    for (const view of ['home', 'lineup/BOS', `lineup/NBA/${longest.join('-')}`, 'rotation/BOS', 'league', 'players', 'evidence']) {
      await go(`#${view}`);
      const broad = await run('Math.max(document.documentElement.scrollWidth, document.body.scrollWidth)');
      check(`${view} fits ${width} pixels`, broad <= width, broad);
    }
    await go(`#lineup/NBA/${longest.join('-')}`);
    const names = await run('[...document.querySelectorAll(".player strong")].map((n) => [n.textContent, n.scrollWidth, n.clientWidth])');
    check(`the longest names fit their pictures at ${width} pixels`, names.length === 5 && names.every(([, needs, has]) => needs <= has), names);
  }
};

try {
  for (const name of wanted ? [wanted] : Object.keys(parts)) {
    portraits = true;
    await size(1280, 900);
    await parts[name]();
  }
  const base = new URL('.', address).href;
  const elsewhere = [...fetched].filter((url) => !url.startsWith(base) && !url.startsWith(PORTRAITS) && !/^(data|blob|about):/.test(url));
  check('nothing but portraits is fetched from anywhere else', fetched.size > 0 && elsewhere.length === 0, elsewhere.slice(0, 5));
  check('the console stays quiet', complaints.length === 0, complaints.slice(0, 5));
} catch (error) {
  check(`the run ended early: ${error.message}`, false);
} finally {
  const gone = new Promise((done) => chrome.once('exit', done));
  await Promise.race([send('Browser.close'), wait(2000)]);
  await Promise.race([gone, wait(3000)]);
  chrome.kill();
  rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
}
console.log(failed ? `${failed} checks failed` : 'all checks passed');
process.exit(failed ? 1 : 0);
