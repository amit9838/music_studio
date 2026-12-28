// The library table, the latest tracks, jobs in progress and the player.
import {icon, modelChip} from './icons.js';
import {$, SYNTH, api, button, el, fileSize, iconOnly, redraw, seconds, terms, when} from './util.js';

const audio = $('audio');
let playing = null;

const audioUrl = track => `/api/tracks/${track.id}/audio`;

export function badge(model) {
  const allowed = model?.license.commercial;
  return el('span', {className: 'badge' + (!allowed ? '' : model.license.conditions ? ' some' : ' ok')}, ...(allowed ? [icon(model.license.conditions ? 'warning' : 'check')] : []), terms(model?.license));
}

function play(track, modelName) {
  if (playing === track.id) {
    if (audio.paused) audio.play(); else audio.pause();
    return;
  }
  playing = track.id;
  audio.src = audioUrl(track);
  $('nowChip').replaceChildren(modelChip(track.model));
  $('nowPrompt').textContent = track.prompt;
  $('nowDetail').textContent = `${modelName}, ${seconds(track.seconds)}`;
  $('player').hidden = false;
  audio.play();
}

function closePlayer() {
  audio.pause();
  audio.removeAttribute('src');
  playing = null;
  $('player').hidden = true;
  labelPlayButtons();
}

function labelPlayButtons() {
  for (const node of document.querySelectorAll('[data-play]')) {
    const active = node.dataset.play === playing && !audio.paused;
    const action = active ? 'Pause' : 'Play';
    if (node.title === action) continue;
    iconOnly(node, action.toLowerCase(), action);
    node.setAttribute('aria-label', `${action}: ${node.dataset.prompt}`);
    node.classList.toggle('playing', active);
  }
}
for (const event of ['play', 'pause', 'ended']) audio.addEventListener(event, labelPlayButtons);
$('closePlayer').onclick = closePlayer;

function playButton(track, name) {
  const node = button('Play', () => play(track, name), 'play');
  node.dataset.play = track.id;
  node.dataset.prompt = track.prompt;
  return node;
}

export function drawTracks({tracks, models}, {run, reuse}) {
  const byId = Object.fromEntries([...models, SYNTH].map(m => [m.id, m]));
  const name = track => byId[track.model]?.name || track.model;
  if (playing && !tracks.some(t => t.id === playing)) closePlayer();

  const words = $('search').value.trim().toLowerCase();
  const shown = tracks.filter(t => t.prompt.toLowerCase().includes(words)
    && (!$('commercial').checked || byId[t.model]?.license.commercial));
  $('navTracks').textContent = tracks.length || '';
  const count = `${tracks.length} ${tracks.length === 1 ? 'track' : 'tracks'}`;
  const space = fileSize(shown.reduce((sum, t) => sum + t.bytes, 0));
  $('shown').textContent = !tracks.length ? '' : shown.length === tracks.length ? `${count}, ${space} on disk` : `${shown.length} of ${count}, ${space} on disk`;
  $('empty').hidden = shown.length > 0;
  $('empty').textContent = tracks.length ? 'No tracks match.' : 'No tracks yet. Make one on the Overview page.';

  redraw($('tracks'), [shown, models.length], () => shown.map(t => el('tr', {},
    el('td', {}, playButton(t, name(t))),
    el('td', {className: 'prompt'}, t.prompt, el('span', {className: 'hint', textContent: t.model === SYNTH.id ? 'Written note by note' : `Seed ${t.seed}`})),
    el('td', {}, el('div', {className: 'with-chip'}, modelChip(t.model), el('div', {}, el('span', {className: 'name', textContent: name(t)}), badge(byId[t.model])))),
    el('td', {className: 'num', textContent: seconds(t.seconds)}),
    el('td', {className: 'num', textContent: fileSize(t.bytes)}, ...(t.midi_path ? [el('span', {className: 'hint', textContent: 'WAV + MIDI'})] : [])),
    el('td', {className: 'num', textContent: seconds(t.took_seconds)}),
    el('td', {textContent: when(t.created)}),
    el('td', {}, el('div', {className: 'actions'},
      iconOnly(el('a', {className: 'button', href: audioUrl(t) + '?download=true'}), 'download', 'Download WAV'),
      ...(t.midi_path ? [iconOnly(el('a', {className: 'button', href: `/api/tracks/${t.id}/midi`}), 'library', 'Download MIDI')] : []),
      ...(t.model === SYNTH.id ? [] : [iconOnly(button('', () => reuse(t)), 'reuse', 'Reuse prompt and settings')]),
      iconOnly(button('', () => {
        if (confirm('Delete this track and its audio file?')) run(() => api('tracks/' + t.id, 'DELETE'));
      }, 'danger'), 'delete', 'Delete'))))));

  const latest = tracks.slice(0, 4);
  redraw($('latest'), [latest, models.length], () => latest.length
    ? latest.map(t => el('div', {className: 'row'}, playButton(t, name(t)),
      el('div', {}, el('span', {className: 'clip', textContent: t.prompt}),
        el('span', {className: 'hint', textContent: `${name(t)}, ${seconds(t.seconds)}`}))))
    : [el('p', {className: 'blank', textContent: 'Your clips will appear here.'})]);
  labelPlayButtons();
}

export function drawJobs(jobs, run) {
  const host = $('jobs');
  const shape = jobs.map(j => [j.id, j.status, j.cancelling]);
  redraw(host, shape, () => jobs.length ? jobs.map(j => {
    const failed = j.status === 'failed';
    const card = el('div', {className: 'job'}, el('span', {className: 'clip', textContent: j.prompt}),
      // Another process makes external jobs, so they can't be cancelled from here.
      j.external ? el('span', {className: 'hint', textContent: `From ${j.client || 'MCP'}`})
        : button(failed ? 'Dismiss' : 'Cancel', () => run(() => api('jobs/' + j.id, 'DELETE')), '', 'close'),
      el('span', {className: failed ? 'state bad' : 'state hint'}));
    if (!failed) card.append(el('progress', {max: 100, ariaLabel: 'Progress'}));
    return card;
  }) : [el('p', {className: 'blank', textContent: 'Nothing is being made right now.'})]);
  jobs.forEach((j, i) => {
    const card = host.children[i], bar = card.querySelector('progress');
    if (bar) bar.value = j.progress;
    card.querySelector('.state').textContent = j.status === 'failed' ? 'Failed: ' + j.error
      : j.cancelling ? 'Cancelling' : j.status === 'queued' ? 'Waiting' : `Generating, ${j.progress}%`;
  });
}
