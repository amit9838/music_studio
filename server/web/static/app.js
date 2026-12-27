// Starts the page: navigation, live updates and the form for new clips.
import {barChart, blank, lineChart} from './charts.js';
import {drawModels, switching, usable} from './models.js';
import {drawJobs, drawTracks} from './tracks.js';
import {$, api, bytes, el, redraw, seconds, showError} from './util.js';

const PAGES = ['overview', 'library', 'models', 'claude', 'logs', 'guide'];
const HISTORY = 5 * 60 * 1000;
const SETTINGS = ['seconds', 'guidance', 'temperature'];
const memory = [];
let page = 'overview', timer, latest = null, turn = 0, guideChoice = '', guideShown = '', guideMounted = '', showMounting = false;

/** Do something, report a problem if there is one, then update the page. */
async function run(action) {
  let problem = '';
  try {
    const before = latest?.models.mount;
    const result = await action();
    if (latest && result?.mount) {
      // A quick switch can be over before the reply arrives, so show each step briefly anyway.
      if (before.state === 'mounted' && result.mount.model && result.mount.model !== before.model) {
        result.mount = {...result.mount, state: 'unmounting', model: before.model, next: result.active};
      }
      if (switching(result.mount)) {
        showMounting = true;
        latest.models = result;
        draw();
        clearTimeout(timer);
        turn++;
        timer = setTimeout(update, 400);
        return showError('');
      }
    }
  } catch (error) { problem = error.message; }
  await update();
  showError(problem);
}

async function update() {
  clearTimeout(timer);
  const mine = ++turn;
  let delay = 3000;
  try {
    const [jobs, tracks, models, status] = await Promise.all(['jobs', 'tracks', 'models', 'status'].map(path => api(path)));
    if (mine !== turn) return;  // a newer update has started
    if (!latest) showError('');
    if (showMounting && models.mount.state === 'mounted' && !models.mount.next) models.mount.state = 'mounting';
    showMounting = false;
    latest = {jobs, tracks, models, status};
    const now = Date.now();
    memory.push({time: now, value: status.app_memory});
    while (memory[0].time < now - HISTORY) memory.shift();
    draw();
    if (page === 'logs') await drawLogs();
    if (switching(models.mount)) delay = 400;
    else if (models.downloading || jobs.some(j => j.status !== 'failed')) delay = 1000;
  } catch (error) {
    if (mine !== turn) return;
    latest = null;
    $('dot').className = 'dot off';
    $('sideState').textContent = 'Disconnected';
    showError('Cannot reach the server. Is main.py running?');
  }
  timer = setTimeout(update, delay);
}

function draw() {
  if (!latest) return;
  const {jobs, tracks, models, status} = latest;
  drawModels(models, run);
  if (models.error) showError('Download failed: ' + models.error);
  if (models.mount.error) showError('Could not mount the model. ' + models.mount.error);
  drawMount(latest);
  drawJobs(jobs, run);
  drawTracks({tracks, models: models.models}, {run, reuse});
  drawTiles(latest);
  drawClaude(status);
  $('disk').textContent = `Models use ${bytes(status.model_disk)} of disk space.`;
  if (page === 'overview') drawCharts(latest);
  if (page === 'guide') drawGuide(models);
}

/** Show the guide for the mounted model, or for another one picked on the page. */
async function drawGuide({models, mount}) {
  const mounted = mount.next || mount.model || '';
  if (mounted !== guideMounted) guideChoice = '';  // follow a newly mounted model
  guideMounted = mounted;
  const pick = $('guidePick'), wanted = guideChoice || mounted;
  redraw(pick, [models.map(m => m.id), mounted, !wanted], () => [
    ...(wanted ? [] : [el('option', {value: '', textContent: 'Select a model', disabled: true})]),
    ...models.map(m => el('option', {value: m.id, textContent: m.name + (m.id === mounted ? ' (mounted)' : '')})),
  ]);
  pick.value = wanted;
  $('guideEmpty').hidden = Boolean(wanted);
  $('guideText').hidden = $('guideCopy').hidden = !wanted;
  if (guideShown === wanted) return;
  guideShown = wanted;
  if (!wanted) return;
  try {
    const text = await api('prompt-guide?model=' + wanted);
    if (guideShown === wanted) $('guideText').textContent = text;
  } catch (error) {
    guideShown = '';
    showError(error.message);
  }
}

/** One short description of what the studio is doing, for the sidebar and the first tile. */
function studioState({jobs, models}) {
  const {state, model, next} = models.mount;
  const name = id => models.models.find(m => m.id === id)?.name;
  const running = jobs.find(j => j.status === 'running');
  if (state === 'unmounting' || state === 'mounting') return {dot: 'busy', text: state === 'mounting' ? 'Mounting' : 'Unmounting', detail: name(model)};
  if (running) return {dot: 'busy', text: `Generating ${running.progress}%`, detail: next && next !== model ? `Then switches to ${name(next)}` : name(model) || ''};
  if (next && next !== model) return {dot: 'busy', text: model ? 'Unmounting' : 'Mounting', detail: name(model || next)};
  if (state === 'mounted') return {dot: 'on', text: 'Ready', detail: name(model)};
  return {dot: 'off', text: 'Not ready', detail: models.models.some(usable) ? 'Mount a model' : 'Download a model'};
}

function drawMount({jobs, models}) {
  const {dot, text} = studioState({jobs, models});
  $('dot').className = 'dot ' + dot;
  if ($('sideState').textContent !== text) $('sideState').textContent = text;
  const pick = $('mountPick'), ready = models.models.filter(usable), {state, model, next} = models.mount;
  const current = next || (state === 'unmounted' ? '' : model);
  redraw(pick, [ready.map(m => m.id), !current], () => [
    ...(current ? [] : [el('option', {value: '', textContent: 'Mount a model', disabled: true})]),
    ...ready.map(m => el('option', {value: m.id, textContent: m.name})),
  ]);
  pick.value = current;
  pick.disabled = switching(models.mount);
  pick.hidden = !ready.length;
  $('mountDownload').hidden = ready.length > 0;
}

function drawTiles({jobs, tracks, models, status}) {
  const studio = studioState({jobs, models});
  const licensed = new Set(models.models.filter(m => m.license.commercial).map(m => m.id));
  const commercial = tracks.filter(t => licensed.has(t.model)).length;
  const tiles = [
    ['Studio', studio.text, studio.detail],
    ['Tracks', tracks.length, `${commercial} for commercial use`],
    ['Speed', status.seconds_per_music_second ? seconds(status.seconds_per_music_second) : 'No clips yet', 'per second of music, last 20 clips'],
    ['App memory', bytes(status.app_memory), `${bytes(status.system_memory_free)} free of ${bytes(status.system_memory_total)}`],
    ['App CPU', Math.round(status.app_cpu) + '%', 'of this Mac'],
    ['Claude server', status.mcp_enabled ? 'Running' : 'Stopped', status.client_processes ? `${status.client_processes} started by Claude itself` : 'Controlled on the Claude page'],
  ];
  redraw($('tiles'), tiles, () => tiles.map(([name, value, detail]) => el('div', {},
    el('dt', {textContent: name}), el('dd', {}, el('strong', {textContent: value}), el('span', {className: 'hint', textContent: detail})))));
}

function drawCharts({tracks, models}) {
  if (memory.length > 1) {
    lineChart($('memoryChart'), memory, HISTORY, {format: bytes, label: `App memory, now ${bytes(memory.at(-1).value)}`});
  } else blank($('memoryChart'), 'Collecting data');
  const names = Object.fromEntries(models.models.map(m => [m.id, m.name]));
  const recent = tracks.slice(0, 20).reverse().map(t => {
    const value = t.took_seconds / t.seconds;
    return {value, lines: [`${value.toFixed(1)} s per second`, names[t.model] || t.model, t.prompt.slice(0, 40)]};
  });
  if (recent.length) {
    barChart($('speedChart'), recent, {format: seconds, label: `Time to make the last ${recent.length} clips. Exact times are in the Library.`});
  } else blank($('speedChart'), 'No clips yet');
}

function drawClaude(status) {
  $('mcpState').textContent = status.mcp_enabled ? 'running' : 'stopped';
  $('mcpToggle').textContent = status.mcp_enabled ? 'Stop' : 'Start';
  $('mcpToggle').onclick = () => run(() => api('mcp', 'PUT', {enabled: !status.mcp_enabled}));
  $('mcpCommand').textContent = status.mcp_command;
  $('clients').textContent = status.client_processes
    ? `Claude has also started ${status.client_processes} server(s) of its own, using ${bytes(status.client_memory)}.` : '';
}

async function drawLogs() {
  const box = $('logText'), text = await api('logs');
  if (box.textContent === text) return;
  const following = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  box.textContent = text;
  if (following) box.scrollTop = box.scrollHeight;
}

function showPage() {
  const wanted = location.hash.slice(1);
  page = PAGES.includes(wanted) ? wanted : 'overview';
  for (const name of PAGES) $(name + '-page').hidden = name !== page;
  for (const link of document.querySelectorAll('nav a')) {
    if (link.hash === '#' + page) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  scrollTo(0, 0);
  guideChoice = guideShown = '';  // start from the mounted model
  draw();
  update();
}

function showSettings() {
  $('secondsOut').value = $('seconds').value + ' s';
  $('guidanceOut').value = $('guidance').value;
  $('temperatureOut').value = $('temperature').value;
}

/** Fill the form from an earlier track, including its model when that is ready. */
function reuse(track) {
  for (const name of ['prompt', 'seed', ...SETTINGS]) $(name).value = track[name];
  showSettings();
  location.hash = '#overview';
  const model = latest.models.models.find(m => m.id === track.model);
  if (model && usable(model) && track.model !== latest.models.active) run(() => api('models/active', 'PUT', {id: track.model}));
  $('prompt').focus();
}

$('form').addEventListener('input', showSettings);
$('form').addEventListener('submit', async event => {
  event.preventDefault();
  $('go').disabled = true;
  await run(() => api('jobs', 'POST', {
    prompt: $('prompt').value,
    seed: $('seed').value === '' ? null : +$('seed').value,
    ...Object.fromEntries(SETTINGS.map(name => [name, +$(name).value])),
  }));
});
for (const id of ['modelPick', 'mountPick']) {
  $(id).addEventListener('change', () => run(() => api('models/active', 'PUT', {id: $(id).value})));
}
$('theme').addEventListener('change', event => {
  document.documentElement.dataset.theme = event.target.value;
  try { localStorage.setItem('theme', event.target.value); } catch { /* the choice lasts until the page closes */ }
});
const theme = document.documentElement.dataset.theme;
($('theme').querySelector(`[value="${theme}"]`) || $('theme').querySelector('input')).checked = true;
$('guidePick').addEventListener('change', () => { guideChoice = $('guidePick').value; draw(); });
for (const id of ['search', 'commercial']) $(id).addEventListener('input', draw);
for (const node of document.querySelectorAll('[data-copy]')) {
  const label = node.textContent;
  node.onclick = async () => {
    try { await navigator.clipboard.writeText($(node.dataset.copy).textContent); node.textContent = 'Copied'; }
    catch { node.textContent = 'Copy failed'; }
    setTimeout(() => { node.textContent = label; }, 1500);
  };
}
addEventListener('hashchange', showPage);
new ResizeObserver(() => { if (latest && page === 'overview') drawCharts(latest); }).observe($('overview-page'));

api('config').then(config => {
  $('seconds').max = config.max_seconds;
  $('seconds').value = config.default_seconds;
  $('guidance').value = config.guidance;
  $('temperature').value = config.temperature;
  showSettings();
}).catch(() => {});
showPage();
