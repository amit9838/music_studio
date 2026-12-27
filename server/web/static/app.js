const $ = id => document.getElementById(id);
const sliders = {seconds: v => v + ' s', guidance: v => v, temperature: v => v};
let shownTracks = null, shownJobs = null, timer;

async function api(path, options) {
  const r = await fetch('/api/' + path, options);
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Request failed (' + r.status + ')');
  }
  if (r.status === 204) return null;
  return r.headers.get('content-type').includes('json') ? r.json() : r.text();
}
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}
function showLabels() { for (const k in sliders) $(k + 'Out').value = sliders[k]($(k).value); }
function act(fn) {
  return async () => {
    $('message').textContent = '';
    try { await fn(); } catch (e) { $('message').textContent = e.message; }
    refresh();
  };
}
function jobCard(j) {
  const failed = j.status === 'failed';
  const card = el('div', {className: 'item'}, el('p', {textContent: j.prompt}));
  if (failed) card.append(el('div', {className: 'bad', textContent: 'Failed: ' + j.error}));
  else card.append(
    el('div', {className: 'meta', textContent: j.cancel ? 'Cancelling' : j.status === 'queued' ? 'Waiting' : 'Generating, ' + j.progress + '%'}),
    el('progress', {max: 100, value: j.progress, ariaLabel: 'Generation progress'}));
  card.append(el('div', {className: 'actions'}, el('button', {type: 'button', textContent: failed ? 'Dismiss' : 'Cancel',
    onclick: act(() => api('jobs/' + j.id, {method: 'DELETE'}))})));
  return card;
}
function trackCard(t) {
  const url = '/api/tracks/' + t.id + '/audio';
  return el('div', {className: 'item'}, el('p', {textContent: t.prompt}),
    el('div', {className: 'meta', textContent: t.seconds + ' s, ' + modelName(t.model) + ', seed ' + t.seed + ', ' + new Date(t.created * 1000).toLocaleString()}),
    el('audio', {controls: true, preload: 'none', src: url}),
    el('div', {className: 'actions'},
      el('a', {className: 'link', href: url + '?download=true', textContent: 'Download'}),
      el('button', {type: 'button', textContent: 'Reuse settings', onclick: () => {
        for (const k of ['prompt', 'seconds', 'guidance', 'temperature', 'seed']) $(k).value = t[k];
        showLabels(); $('prompt').focus();
      }}),
      el('button', {type: 'button', textContent: 'Delete', onclick: () => {
        if (confirm('Delete this track and its audio file?')) act(() => api('tracks/' + t.id, {method: 'DELETE'}))();
      }})));
}
async function refresh() {
  clearTimeout(timer);
  let delay = 5000;
  try {
    const [jobs, tracks] = await Promise.all([api('jobs'), api('tracks')]);
    // Only redraw on change, so playback is not interrupted.
    const jobKey = JSON.stringify(jobs), trackKey = tracks.map(t => t.id).join();
    if (jobKey !== shownJobs) { $('jobs').replaceChildren(...jobs.map(jobCard)); shownJobs = jobKey; }
    if (trackKey !== shownTracks) {
      const keep = new Map([...$('tracks').children].map(n => [n.dataset.id, n]));
      const wanted = new Set(tracks.map(t => t.id));
      for (const [id, n] of keep) if (!wanted.has(id)) n.remove();
      tracks.forEach((t, i) => {
        if (keep.has(t.id)) return;
        const card = trackCard(t); card.dataset.id = t.id;
        $('tracks').insertBefore(card, $('tracks').children[i] || null);
      });
      shownTracks = trackKey;
    }
    $('empty').hidden = jobs.length + tracks.length > 0;
    if (jobs.some(j => j.status !== 'failed')) delay = 1000;
  } catch (e) { $('message').textContent = 'Cannot reach the server. Is main.py running?'; }
  clearTimeout(timer);
  timer = setTimeout(refresh, delay);
}
const size = b => b >= 1e9 ? (b / 1e9).toFixed(1) + ' GB' : Math.round(b / 1e6) + ' MB';
const modelName = id => (modelData.models.find(m => m.id === id) || {name: id}).name;
let modelTimer, modelData = {models: []};
const modelAct = (path, method, body) => () => modelStatus(() => api('models' + path, {method,
  ...(body && {headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)})}));

function modelCard(m, d) {
  const busy = d.downloading === m.id, active = d.active === m.id && m.installed && !m.install;
  const button = (textContent, onclick) => el('button', {type: 'button', textContent, onclick});
  const card = el('div', {className: 'item'},
    el('div', {className: 'head'}, el('p', {}, el('strong', {textContent: m.name})),
      el('span', {className: 'meta', textContent: busy ? 'Downloading' : active ? 'In use' + (d.loaded === m.id ? ', loaded in memory' : '')
        : m.installed ? 'Downloaded' : 'Not downloaded'})),
    el('p', {textContent: m.about}), el('div', {className: 'meta'}),
    el('ul', {}, ...m.skills.map(s => el('li', {textContent: s}))),
    el('p', {}, el('strong', {textContent: m.license.commercial ? 'Commercial use allowed' : 'Non-commercial only'}), '. Licence: ',
      el('a', {href: m.license.url, target: '_blank', rel: 'noopener', textContent: m.license.name}), m.license.commercial ? '. ' + m.license.note.replace('Commercial use allowed. ', '') : '.'));
  if (m.install) card.append(el('p', {className: 'meta'}, 'Needs extra libraries. In the project folder, run: ', el('code', {textContent: m.install})));
  if (busy) card.append(el('progress', {max: m.total, ariaLabel: 'Download progress'}));
  const actions = el('div', {className: 'actions'});
  if (busy) actions.append(button('Cancel', modelAct('/cancel-download', 'POST')));
  else {
    if (m.installed && !m.install && !active) actions.append(button('Use this model', modelAct('/active', 'PUT', {id: m.id})));
    if (!m.installed && !d.downloading) actions.append(button(m.partial ? 'Continue download' : 'Download', modelAct('/' + m.id + '/download', 'POST')));
    if (d.loaded === m.id) actions.append(button('Unload from memory', modelAct('/unload', 'POST')));
    if (m.frees && !d.downloading) actions.append(button('Delete', () => {
      if (confirm('Delete ' + m.name + '? This frees ' + size(m.frees) + '. You can download it again later.')) modelAct('/' + m.id, 'DELETE')();
    }));
  }
  card.append(actions);
  return card;
}
function showModels(d) {
  const first = !modelData.models.length;
  modelData = d;
  if (first) { shownTracks = null; $('tracks').replaceChildren(); refresh(); }  // show model names, not ids
  d.models.forEach((m, i) => {
    m.partial = !m.installed && m.frees > 0;
    // Redraw a card only when its state changes; progress is updated in place.
    const key = JSON.stringify([m.installed, m.install, m.frees && !d.downloading, m.partial, d.downloading, d.active, d.loaded]);
    let card = $('modelList').children[i];
    if (!card || card.dataset.key !== key) {
      const fresh = modelCard(m, d);
      fresh.dataset.key = key;
      card ? card.replaceWith(fresh) : $('modelList').append(fresh);
      card = fresh;
    }
    const left = m.total - m.done;
    card.querySelector('div.meta').textContent = d.downloading === m.id ? size(m.done) + ' of ' + size(m.total)
      : m.installed ? size(m.total) : size(left) + ' to download' + (m.done ? ', ' + size(m.done) + ' already here' : '');
    const bar = card.querySelector('progress');
    if (bar) bar.value = m.done;
  });
  const ready = d.models.some(m => m.installed && !m.install), main = d.models.find(m => m.id === (d.downloading || d.active));
  $('model').hidden = ready || location.hash === '#models';
  $('go').disabled = !ready;
  $('using').hidden = !ready;
  const using = d.models.find(m => m.id === d.active);
  $('usingName').textContent = using.name + (using.license.commercial ? ' (commercial use allowed)' : ' (non-commercial use only)');
  $('modelText').textContent = d.downloading
    ? 'Downloading ' + main.name + ': ' + size(main.done) + ' of ' + size(main.total)
    : 'A music model is needed before you can generate clips (' + size(main.total - main.done) + ' to download).';
  $('modelGet').hidden = !!d.downloading;
  $('modelGet').textContent = main.done ? 'Continue download' : 'Download';
  $('modelGet').onclick = modelAct('/' + main.id + '/download', 'POST');
  $('modelBar').hidden = !d.downloading;
  $('modelBar').max = main.total; $('modelBar').value = main.done;
}
async function modelStatus(action) {
  clearTimeout(modelTimer);
  let delay = 5000;
  try {
    const d = await (action ? action() : api('models'));
    showModels(d);
    $('modelError').textContent = $('modelsError').textContent = d.error ? 'Download failed: ' + d.error : '';
    if (d.downloading) delay = 1000;
  } catch (e) { $('modelError').textContent = $('modelsError').textContent = e.message; }
  clearTimeout(modelTimer);
  modelTimer = setTimeout(modelStatus, delay);
}
let dashTimer, mcpOn = false;
async function dashboard() {
  clearTimeout(dashTimer);
  if ($('dashboard-page').hidden) return;
  try {
    const [s, logs] = await Promise.all([api('status'), api('logs')]);
    mcpOn = s.mcp_enabled;
    $('mcpState').textContent = mcpOn ? 'running' : 'stopped';
    $('mcpToggle').textContent = mcpOn ? 'Stop' : 'Start';
    $('mcpCommand').textContent = s.mcp_command;
    $('clients').textContent = s.client_processes
      ? 'Also running: ' + s.client_processes + ' MCP server(s) started by Claude itself, using ' + size(s.client_memory) + '.' : '';
    const rows = {
      'Model': s.generating ? 'Generating' : s.model_loaded ? modelName(s.model_loaded) + ', idle' : 'Not loaded',
      'Time per second of music': s.seconds_per_music_second ? s.seconds_per_music_second.toFixed(1) + ' s' : 'No clips yet',
      'App memory': size(s.app_memory),
      'App CPU': Math.round(s.app_cpu) + '% of this Mac',
      'Free memory': size(s.system_memory_free) + ' of ' + size(s.system_memory_total),
      'Models on disk': size(s.model_disk),
      'Saved tracks': s.tracks};
    $('stats').replaceChildren(...Object.entries(rows).map(([k, v]) =>
      el('div', {}, el('dt', {textContent: k}), el('dd', {textContent: v}))));
    const box = $('logs');
    if (box.textContent !== logs) {
      const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
      box.textContent = logs;
      if (atEnd) box.scrollTop = box.scrollHeight;
    }
    $('dashError').textContent = '';
  } catch (e) { $('dashError').textContent = 'Cannot load the dashboard: ' + e.message; }
  clearTimeout(dashTimer);
  dashTimer = setTimeout(dashboard, 3000);
}
$('mcpToggle').onclick = async () => {
  try {
    await api('mcp', {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({enabled: !mcpOn})});
  } catch (e) { $('dashError').textContent = e.message; return; }
  dashboard();
};
for (const b of document.querySelectorAll('[data-copy]')) {
  const label = b.textContent;
  b.onclick = async () => {
    try { await navigator.clipboard.writeText($(b.dataset.copy).textContent); b.textContent = 'Copied'; }
    catch (e) { b.textContent = 'Copy failed'; }
    setTimeout(() => b.textContent = label, 1500);
  };
}
function showPage() {
  const page = ['models', 'dashboard', 'guide'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'create';
  for (const p of ['create', 'models', 'dashboard', 'guide']) $(p + '-page').hidden = p !== page;
  for (const a of document.querySelectorAll('nav a')) a.hash === '#' + page ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current');
  dashboard();
  modelStatus();
  if (page === 'guide') api('prompt-guide').then(t => $('guideText').textContent = t).catch(e => $('guideText').textContent = e.message);
}
addEventListener('hashchange', showPage);
showPage();
$('form').addEventListener('input', showLabels);
$('form').addEventListener('submit', async event => {
  event.preventDefault();
  $('go').disabled = true;
  await act(() => api('jobs', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({
    prompt: $('prompt').value, seconds: +$('seconds').value, guidance: +$('guidance').value,
    temperature: +$('temperature').value, seed: $('seed').value === '' ? null : +$('seed').value})}))();
  $('go').disabled = false;
});
api('config').then(c => {
  $('seconds').max = c.max_seconds; $('seconds').value = c.default_seconds;
  $('guidance').value = c.guidance; $('temperature').value = c.temperature;
  showLabels();
}).catch(() => {}).finally(refresh);
