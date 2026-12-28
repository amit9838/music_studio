// The Models page and the model picker.
import {modelChip} from './icons.js';
import {badge} from './tracks.js';
import {$, SYNTH, api, button, bytes, el, redraw} from './util.js';

export const usable = model => model.installed && !model.install;

/** Whether a model is being mounted or unmounted, or is about to be. */
export const switching = mount => mount.state.endsWith('ing') || Boolean(mount.next && mount.next !== mount.model);

function state(model, data) {
  if (data.downloading === model.id) return 'Downloading';
  const {mount} = data;
  if (mount.state !== 'unmounted' && mount.model === model.id) return {mounted: 'Mounted', mounting: 'Mounting', unmounting: 'Unmounting'}[mount.state];
  if (mount.next === model.id) return 'Mounting next';
  return model.installed ? 'Downloaded' : 'Not downloaded';
}

function card(model, data, run) {
  const {license} = model;
  const busy = data.downloading === model.id;
  const change = (path, method, body) => () => run(() => api('models' + path, method, body));
  const actions = el('div', {className: 'actions'});
  if (busy) actions.append(button('Cancel', change('/cancel-download', 'POST'), '', 'close'));
  const {mount} = data;
  const mounted = mount.state === 'mounted' && mount.model === model.id;
  if (usable(model) && !mounted) {
    const node = button('Mount', change('/active', 'PUT', {id: model.id}), 'primary', 'mount');
    node.disabled = switching(mount);
    actions.append(node);
  }
  if (!data.downloading) {
    if (!model.installed) actions.append(button(model.frees ? 'Continue download' : 'Download', change(`/${model.id}/download`, 'POST'), 'primary', 'download'));
    if (mounted) actions.append(button('Unmount', change('/unmount', 'POST'), '', 'eject'));
    if (model.frees) actions.append(button('Delete', () => {
      if (confirm(`Delete ${model.name}? This frees ${bytes(model.frees)}. You can download it again later.`)) change('/' + model.id, 'DELETE')();
    }, 'danger', 'delete'));
  }
  const status = state(model, data);
  const node = el('article', {className: 'panel model' + (mounted ? ' active' : '')},
    el('div', {className: 'with-chip'}, modelChip(model.id), el('div', {}, el('h2', {textContent: model.name}),
      el('span', {className: 'hint with-dot'}, el('span', {className: 'dot ' + (mounted ? 'on' : /ing/.test(status) ? 'busy' : '')}), status))),
    el('p', {textContent: model.about}),
    el('ul', {}, ...model.skills.map(skill => el('li', {textContent: skill}))),
    el('p', {}, badge(model),
      ' ', el('a', {href: license.url, target: '_blank', rel: 'noopener', textContent: license.name})),
    el('p', {className: 'hint', textContent: license.note}));
  if (model.install) node.append(el('p', {className: 'hint'}, 'Needs extra libraries. In the project folder, run: ', el('code', {textContent: model.install})));
  node.append(el('p', {className: 'hint size'}));
  if (busy) node.append(el('progress', {max: model.total, ariaLabel: 'Download progress'}));
  node.append(actions);
  return node;
}

/** The card for FluidSynth, which plays the pieces that MCP clients write. */
export function drawSynth(synth) {
  if (!synth) return;  // the server is older than this page
  const {ready, problem, instruments, drum_kits: kits, pieces} = synth;
  redraw($('synthCard'), synth, () => [el('article', {className: 'panel model'},
    el('div', {className: 'with-chip'}, modelChip(SYNTH.id), el('div', {}, el('h2', {textContent: SYNTH.name}),
      el('span', {className: 'hint with-dot'}, el('span', {className: 'dot ' + (ready ? 'on' : 'off')}), ready ? 'Ready' : 'Not ready'))),
    el('p', {textContent: 'Plays exact melodies, chords and rhythms, for pieces of up to 10 minutes.'}),
    ...(ready ? [] : [el('p', {className: 'hint', textContent: problem})]),
    el('ul', {}, ...[`${instruments.length} instruments and ${kits.length} drum kits`, 'Up to 15 parts, plus drums', 'Saves a WAV and a MIDI file'].map(text => el('li', {textContent: text}))),
    el('p', {}, badge(SYNTH), ' MuseScore General sounds, MIT licence'),
    el('p', {className: 'hint', textContent: "This covers the sounds. A piece based on someone else's song still needs their permission."}),
    el('details', {}, el('summary', {textContent: 'All instruments'}), el('p', {className: 'hint', textContent: [...instruments, ...kits].join(', ')})),
    el('p', {className: 'hint', textContent: `${pieces} in your library. To make one, ask your connected AI assistant: "Compose a calm piano and strings piece".`}))]);
}

export function drawModels(data, run) {
  const host = $('modelList');
  const shape = [data.active, data.mount, data.downloading, data.models.map(m => [m.installed, m.install, m.frees > 0])];
  redraw(host, shape, () => data.models.map(m => card(m, data, run)));
  data.models.forEach((m, i) => {
    const here = m.done ? `, ${bytes(m.done)} already here` : '';
    host.children[i].querySelector('.size').textContent = data.downloading === m.id ? `${bytes(m.done)} of ${bytes(m.total)}`
      : m.installed ? bytes(m.total) : `${bytes(m.total - m.done)} to download${here}`;
    const bar = host.children[i].querySelector('progress');
    if (bar) bar.value = m.done;
  });

  const ready = data.models.filter(usable);
  const active = data.models.find(m => m.id === data.active);
  const pick = $('modelPick');
  redraw(pick, ready.map(m => m.id), () => ready.map(m => el('option', {value: m.id, textContent: m.name})));
  if (document.activeElement !== pick) pick.value = data.active;
  pick.disabled = $('go').disabled = !ready.length;
  const fixed = active?.adjustable === false;
  $('guidance').disabled = $('temperature').disabled = fixed;
  $('fixedSettings').hidden = !fixed;
  $('modelLicense').textContent = ready.length ? active.license.note : 'No model is ready yet.';

  const downloading = data.models.find(m => m.id === data.downloading);
  $('needModel').hidden = ready.length > 0 || location.hash === '#models';
  $('needModelText').textContent = downloading
    ? `Downloading ${downloading.name}: ${bytes(downloading.done)} of ${bytes(downloading.total)}`
    : 'Download a music model before you make your first clip.';
}
