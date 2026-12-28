// Starts the page: navigation, live updates and the form for new clips.
import {barChart, blank, lineChart} from './charts.js';
import {icon, modelChip} from './icons.js';
import {drawModels, drawSynth, switching, usable} from './models.js';
import {drawJobs, drawTracks} from './tracks.js';
import {$, SYNTH, api, button, bytes, copy, el, redraw, seconds, showError, terms, when} from './util.js';

const PAGES = ['overview', 'library', 'models', 'mcp', 'logs', 'help', 'about'];
const TABS = {mcp: ['mcp', 'logs'], help: ['help', 'about']};  // menu items that hold several pages
const HISTORY = 5 * 60 * 1000;
const SETTINGS = ['seconds', 'guidance', 'temperature'];
const memory = [];
let page = 'overview', timer, latest = null, turn = 0, showMounting = false;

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
    memory.push({time: now, value: status.app_memory + status.client_memory});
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
  drawSynth(status.synth);
  if (models.error) showError('Download failed: ' + models.error);
  if (models.mount.error) showError('Could not start the model. ' + models.mount.error);
  drawMount(latest);
  drawJobs(jobs, run);
  drawTracks({tracks, models: models.models}, {run, reuse});
  drawTiles(latest);
  drawMcp(latest);
  $('disk').textContent = `${bytes(status.model_disk)} used on disk`;
  if (page === 'overview') drawCharts(latest);
}

/** One short description of what the studio is doing, for the sidebar and the first tile. */
function studioState({jobs, models}) {
  const {state, model, next} = models.mount;
  const name = id => models.models.find(m => m.id === id)?.name;
  const running = jobs.find(j => j.status === 'running' && !j.external) || jobs.find(j => j.status === 'running');
  if (state === 'unmounting' || state === 'mounting') return {dot: 'busy', text: state === 'mounting' ? 'Starting' : 'Stopping', detail: name(model)};
  if (running) return {dot: 'busy making', text: `Generating ${running.progress}%`, detail: running.external || running.client ? `From ${running.client || 'MCP'}` : next && next !== model ? `Then switches to ${name(next)}` : name(model) || ''};
  if (next && next !== model) return {dot: 'busy', text: model ? 'Stopping' : 'Starting', detail: name(model || next)};
  if (state === 'mounted') return {dot: 'on', text: 'Ready', detail: name(model)};
  return {dot: 'off', text: 'Not ready', detail: models.models.some(usable) ? 'Choose a model' : 'Download a model'};
}

function drawMount({jobs, models}) {
  const {dot, text} = studioState({jobs, models});
  const {state, model, next} = models.mount;
  const ready = models.models.filter(usable), current = next || model;
  const running = jobs.find(j => j.status === 'running' && !j.external) || jobs.find(j => j.status === 'running');
  $('dot').className = 'dot ' + dot;
  if ($('sideState').textContent !== text) $('sideState').textContent = text;
  const shown = running?.external && dot === 'busy making' ? running.model : text === 'Stopping' || running ? model || next : current;  // what the status is about
  $('mountName').textContent = models.models.find(m => m.id === shown)?.name || (ready.length ? 'Choose a model' : 'Download a model');
  $('mountBar').hidden = !running || switching(models.mount) && state !== 'mounted';
  $('mountBar').style.width = (running?.progress || 0) + '%';
  $('mountEject').hidden = state !== 'mounted';
  $('mountEject').disabled = jobs.some(j => j.status === 'running' && !j.external);
  redraw($('mountList'), [ready.map(m => m.id), current, switching(models.mount)], () => ready.length ? ready.map(m => {
    const chosen = m.id === current;
    const node = el('button', {type: 'button', className: 'option', disabled: switching(models.mount), onclick: () => {
      $('mountMenu').hidePopover();
      if (!chosen) run(() => api('models/active', 'PUT', {id: m.id}));
    }}, modelChip(m.id), el('strong', {textContent: m.name}),
      el('span', {className: 'hint', textContent: `${terms(m.license)}, ${bytes(m.total)}`}));
    if (chosen) {
      node.setAttribute('aria-current', 'true');
      node.append(icon('check'));
    }
    return node;
  }) : [el('p', {className: 'blank', textContent: 'No model is downloaded yet.'})]);
}

/** Open the model menu above its button, or below it when the sidebar is at the top. */
function placeMenu() {
  const box = $('mount').getBoundingClientRect(), menu = $('mountMenu').style;
  const above = box.top > innerHeight / 2;
  menu.left = box.left + 'px';
  menu.width = Math.max(300, box.width) + 'px';
  menu.top = above ? 'auto' : box.bottom + 8 + 'px';
  menu.bottom = above ? innerHeight - box.top + 8 + 'px' : 'auto';
}

/** Who is connected, such as "Name", "Name, 2 connections" or "Name and 1 more". */
function clientNames(names) {
  const different = [...new Set(names)].sort((a, b) => (a === 'MCP') - (b === 'MCP'));  // real names first
  if (different.length > 1) return `${different[0]} and ${different.length - 1} more`;
  return names.length > 1 ? `${names[0]}, ${names.length} connections` : names[0];
}

function drawTiles({jobs, tracks, models, status}) {
  const studio = studioState({jobs, models});
  const licensed = new Set([...models.models, SYNTH].filter(m => m.license.commercial).map(m => m.id));
  const commercial = tracks.filter(t => licensed.has(t.model)).length;
  const making = jobs.some(j => (j.external || j.client) && j.status === 'running');
  const live = status.mcp_enabled || status.client_processes > 0;
  const tiles = [
    ['Studio', studio.text.replace('Generating ', ''), (studio.text.startsWith('Generating') ? 'Generating. ' : '') + (studio.detail || ''), studio.dot],
    ['Tracks', tracks.length, `${commercial} for commercial use`],
    ...(status.synth ? [['FluidSynth', status.synth.ready ? 'Ready' : 'Not ready', status.synth.ready ? `${status.synth.instruments.length} instruments, ${status.synth.pieces} written pieces` : 'See the Models page', status.synth.ready ? 'on' : 'off']] : []),
    ['App memory', bytes(status.app_memory + status.client_memory), `${bytes(status.system_memory_free)} free of ${bytes(status.system_memory_total)}`],
    ['App CPU', Math.round(status.app_cpu + status.client_cpu) + '%', status.client_processes ? 'of this computer, with MCP clients' : 'of this computer'],
    ['MCP server', making ? 'Working' : live ? 'Running' : 'Stopped', status.clients?.length ? clientNames(status.clients) : 'Controlled on the MCP page', making ? 'busy making' : live ? 'on' : 'idle'],
  ];
  redraw($('tiles'), tiles, () => tiles.map(([name, value, detail, dot]) => el('div', {},
    el('dt', {textContent: name}), el('dd', {}, el('strong', {}, ...(dot ? [el('span', {className: 'dot ' + dot})] : []), String(value)), el('span', {className: 'hint', textContent: detail})))));
}

function drawCharts({tracks, models}) {
  if (memory.length > 1) {
    lineChart($('memoryChart'), memory, HISTORY, {format: bytes, label: `App memory, now ${bytes(memory.at(-1).value)}`});
  } else blank($('memoryChart'), 'Collecting data');
  const names = Object.fromEntries(models.models.map(m => [m.id, m.name]));
  const recent = tracks.filter(t => t.model !== SYNTH.id).slice(0, 20).reverse().map(t => {
    const value = t.took_seconds / t.seconds;
    return {value, lines: [`${value.toFixed(1)} s per second`, names[t.model] || t.model, t.prompt.slice(0, 40)]};
  });
  if (recent.length) {
    barChart($('speedChart'), recent, {format: seconds, label: `Time to make the last ${recent.length} clips. Exact times are in the Library.`});
  } else blank($('speedChart'), 'No clips yet');
}

function drawMcp({jobs, status}) {
  $('connectionTab').textContent = status.clients?.length ? `Connection (${status.clients.length})` : 'Connection';
  $('mcpState').textContent = status.mcp_enabled ? 'Running' : 'Stopped';
  $('mcpDot').className = 'dot' + (status.mcp_enabled ? ' on' : '');
  redraw($('mcpToggle'), status.mcp_enabled, () => status.mcp_enabled ? [icon('stop'), 'Stop'] : [icon('play'), 'Start']);
  $('mcpToggle').onclick = () => run(() => api('mcp', 'PUT', {enabled: !status.mcp_enabled}));
  $('mcpUrl').textContent = status.mcp_url;
  $('mcpConfig').textContent = JSON.stringify(status.mcp_config, null, 2);
  const working = new Set(jobs.filter(j => j.external).map(j => j.pid));
  redraw($('clients'), [status.servers, [...working]], () => status.servers?.length ? [
    el('p', {className: 'hint', textContent: 'Each session of a client starts its own server, and normally stops it when it closes.'}),
    ...status.servers.map(server => el('div', {className: 'server'},
      el('div', {}, el('strong', {className: 'with-dot'}, el('span', {className: 'dot ' + (working.has(server.pid) ? 'busy making' : 'on')}), server.name), el('span', {className: 'hint', textContent: `Started ${when(server.started)}, ${bytes(server.memory)}${working.has(server.pid) ? ', making a clip' : ''}`})),
      button('Stop', () => {
        const warning = working.has(server.pid) ? ' It is making a clip, which will be lost.' : '';
        if (confirm(`Stop the server that ${server.name} started?${warning} That client cannot make music until it reconnects.`)) run(() => api('mcp/servers/' + server.pid, 'DELETE'));
      }, '', 'stop')))]
    : [el('p', {textContent: 'None right now.'})]);
}

async function drawLogs() {
  const box = $('logText'), text = await api('logs');
  $('clearLogs').disabled = !text;
  if (box.textContent === text) return;
  const following = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  box.replaceChildren(...(text ? text.split(/(?<=\n)/).map(line =>
    el('span', {className: / ERROR /.test(line) ? 'bad' : / WARNING /.test(line) ? 'warn' : '', textContent: line})) : []));
  if (following) box.scrollTop = box.scrollHeight;
}

function showPage() {
  if (location.hash === '#guide') return location.replace('#models');  // the guides moved there
  const wanted = location.hash.slice(1);
  page = PAGES.includes(wanted) ? wanted : 'overview';
  for (const name of PAGES) $(name + '-page').hidden = name !== page;
  const group = Object.keys(TABS).find(name => TABS[name].includes(page));
  for (const name in TABS) $(name + 'Tabs').hidden = name !== group;
  for (const link of document.querySelectorAll('nav a, .tabs a')) {
    if (link.hash === '#' + page || link.closest('nav') && link.hash === '#' + group) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  scrollTo(0, 0);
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
$('modelPick').addEventListener('change', () => run(() => api('models/active', 'PUT', {id: $('modelPick').value})));
$('mountMenu').addEventListener('beforetoggle', event => { if (event.newState === 'open') placeMenu(); });
$('mountMenu').addEventListener('keydown', event => {
  const step = {ArrowDown: 1, ArrowUp: -1}[event.key];
  if (!step) return;
  event.preventDefault();
  const items = [...$('mountMenu').querySelectorAll('button:not(:disabled, [hidden]), a')];
  items[(items.indexOf(document.activeElement) + step + items.length) % items.length].focus();
});
$('mountMenu').addEventListener('toggle', event => {
  if (event.newState === 'open') ($('mountMenu').querySelector('[aria-current]:not(:disabled)') || $('mountMenu').querySelector('button:not(:disabled, [hidden]), a')).focus({focusVisible: false});
});
$('mountMenu').querySelector('a').addEventListener('click', () => $('mountMenu').hidePopover());
$('mountEject').addEventListener('click', () => { $('mountMenu').hidePopover(); run(() => api('models/unmount', 'POST')); });
addEventListener('resize', () => $('mountMenu').hidePopover());
$('theme').addEventListener('change', event => {
  document.documentElement.dataset.theme = event.target.value;
  try { localStorage.setItem('theme', event.target.value); } catch { /* the choice lasts until the page closes */ }
});
const theme = document.documentElement.dataset.theme;
($('theme').querySelector(`[value="${theme}"]`) || $('theme').querySelector('input')).checked = true;
for (const id of ['search', 'commercial']) $(id).addEventListener('input', draw);
for (const node of document.querySelectorAll('[data-copy]')) {
  node.onclick = () => copy(node, $(node.dataset.copy).textContent);
}
$('clearLogs').addEventListener('click', () => {
  if (confirm('Clear all logs? This cannot be undone.')) run(() => api('logs', 'DELETE'));
});
addEventListener('hashchange', showPage);
new ResizeObserver(() => { if (latest && page === 'overview') drawCharts(latest); }).observe($('overview-page'));

api('config').then(config => {
  $('version').textContent = 'Version ' + config.version;
  $('seconds').max = config.max_seconds;
  $('seconds').value = config.default_seconds;
  $('guidance').value = config.guidance;
  $('temperature').value = config.temperature;
  showSettings();
}).catch(() => {});
showPage();
