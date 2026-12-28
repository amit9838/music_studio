// The Models page and the model picker.
import {icon, modelChip} from './icons.js';
import {$, SYNTH, api, button, bytes, copy, el, iconOnly, redraw, showError} from './util.js';

export const usable = model => model.installed && !model.install;

/** Whether a model is starting or stopping, or is about to. The server calls this mounting. */
export const switching = mount => mount.state.endsWith('ing') || Boolean(mount.next && mount.next !== mount.model);

const open = new Set();  // ids of the rows whose details are showing
const reading = new Set();  // ids of the models whose prompt guide is showing
const guides = new Map();  // prompt guides that were fetched, by model id

/** What the row says under the model's name, and the colour of its dot. */
function state(model, {active, downloading, mount}) {
  if (downloading === model.id) return ['Downloading', 'busy'];
  if (mount.state !== 'unmounted' && mount.model === model.id) return {mounted: ['In use', 'on'], mounting: ['Starting', 'busy'], unmounting: ['Stopping', 'busy']}[mount.state];
  if (mount.next === model.id) return ['Starting next', 'busy'];
  if (model.blocked) return [model.blocked, 'off'];  // such as: Needs a Mac with Apple Silicon
  if (model.installed && model.install) return ['Needs setup', 'off'];
  if (usable(model) && active === model.id) return ['Chosen, starts when needed', ''];
  return null;
}

function licence({commercial, conditions}) {
  const [kind, name, text] = !commercial ? ['no', 'close', 'Not allowed'] : conditions ? ['some', 'warning', 'With conditions'] : ['yes', 'check', 'Allowed'];
  return el('span', {className: `licence ${kind}`}, icon(name), text);
}

/** A small menu for actions that should not be pressed by accident. */
function more(name, ...items) {
  const menu = el('div', {className: 'row-menu', popover: 'auto'}, ...items);
  const node = iconOnly(el('button', {type: 'button'}), 'more', `More actions for ${name}`);
  node.popoverTargetElement = menu;
  menu.addEventListener('beforetoggle', event => {
    if (event.newState !== 'open') return;
    const box = node.getBoundingClientRect();
    menu.style.top = box.bottom + 4 + 'px';
    menu.style.right = document.documentElement.clientWidth - box.right + 'px';
  });
  addEventListener('scroll', () => { if (menu.isConnected && menu.matches(':popover-open')) menu.hidePopover(); }, {passive: true});
  return [node, menu];
}

/** One row of a list, with details that open below it. */
function row({id, name, best, terms, size, status, current, actions, details, onopen}) {
  const panel = el('dl', {className: 'details', id: `details-${id}`, hidden: !open.has(id)},
    ...details.map(([term, ...value]) => el('div', {}, el('dt', {textContent: term}), el('dd', {}, ...value))));
  const toggle = iconOnly(el('button', {type: 'button', className: 'toggle'}), 'down', `Details of ${name}`);
  const show = () => {
    panel.hidden = !open.has(id);
    toggle.setAttribute('aria-expanded', open.has(id));
    node.classList.toggle('open', open.has(id));
    if (open.has(id)) onopen?.();
  };
  toggle.setAttribute('aria-controls', panel.id);
  toggle.onclick = () => { if (!open.delete(id)) open.add(id); show(); };
  const node = el('article', {className: 'row-model' + (current ? ' current' : '')},
    el('div', {className: 'line'},
      el('div', {className: 'with-chip'}, modelChip(id), el('div', {}, el('h3', {textContent: name}),
        ...(status ? [el('span', {className: 'status with-dot'}, el('span', {className: 'dot ' + status[1]}), el('span', {textContent: status[0]}))] : []))),
      el('div', {className: 'best'}, el('span', {className: 'sr', textContent: 'Best for: '}), best),
      el('div', {}, el('span', {className: 'sr', textContent: 'Commercial use: '}), licence(terms)),
      el('div', {className: 'size', textContent: size}),
      el('div', {className: 'actions'}, ...actions, toggle)),
    panel);
  show();
  return node;
}

/** The prompt guide of a model, fetched when its details first open. */
function guide(id) {
  const text = el('pre', {tabIndex: 0, ariaLabel: 'Prompt guide'});
  const view = button('', () => { if (!reading.delete(id)) reading.add(id); show(); });
  const show = () => {
    text.hidden = !reading.has(id);
    view.textContent = text.hidden ? 'Show guide' : 'Hide guide';
    view.setAttribute('aria-expanded', !text.hidden);
  };
  show();
  const copier = button('Copy guide', () => copy(copier, guides.get(id)), '', 'copy');
  const fill = () => {
    view.disabled = copier.disabled = !guides.has(id);
    text.textContent = guides.get(id) || '';
  };
  fill();
  const load = async () => {
    if (guides.has(id)) return;
    try { guides.set(id, await api('prompt-guide?model=' + id)); fill(); }
    catch (error) { showError(error.message); }
  };
  return {load, parts: [el('span', {className: 'note', textContent: 'Paste it into any AI assistant, then ask for music prompts.'}), el('div', {className: 'actions'}, view, copier), text]};
}

function modelRow(model, data, run) {
  const {license} = model, {mount} = data;
  const change = (path, method, body) => () => run(() => api('models' + path, method, body));
  const mounted = mount.state === 'mounted' && mount.model === model.id;
  const actions = [];
  if (data.downloading === model.id) actions.push(button('Cancel', change('/cancel-download', 'POST')));
  else if (mounted) actions.push(button('Stop using', change('/unmount', 'POST')));
  else if (usable(model)) actions.push(button('Use', change('/active', 'PUT', {id: model.id}), 'primary'));
  else if (!model.installed) actions.push(button(model.frees ? 'Continue' : 'Download', change(`/${model.id}/download`, 'POST'), 'primary', 'download'));
  if (actions[0]) actions[0].disabled = data.downloading ? !usable(model) && data.downloading !== model.id : usable(model) && switching(mount);
  if (model.blocked && actions[0] && data.downloading !== model.id && !mounted) actions[0].disabled = true;
  if (model.frees && !data.downloading) actions.push(...more(model.name, button('Delete from disk', () => {
    if (confirm(`Delete ${model.name}? This frees ${bytes(model.frees)}. You can download it again later. Your tracks are kept.`)) change('/' + model.id, 'DELETE')();
  }, 'danger', 'delete')));
  const {load, parts} = guide(model.id);
  return row({
    id: model.id, name: model.name, best: model.best_for, terms: license, current: mounted, actions, onopen: load,
    status: state(model, data), size: '',
    details: [
      ...(model.install ? [['Setup', 'Needs extra libraries. In the project folder, run: ', el('code', {textContent: model.install})]] : []),
      ['Good at', model.skills.join('; ')],
      ['Prompt guide', ...parts],
      ['Licence', el('a', {href: license.url, target: '_blank', rel: 'noopener', textContent: license.name}), el('span', {className: 'note', textContent: license.note})],
      ['Output', model.output],
    ],
  });
}

/** The row for FluidSynth, which plays the pieces that MCP clients write. */
export function drawSynth(synth) {
  if (!synth) return;  // the server is older than this page
  const {ready, problem, instruments, drum_kits: kits, pieces, total} = synth;
  redraw($('synthRow'), synth, () => [row({
    id: SYNTH.id, name: SYNTH.name, best: 'Exact tunes from an assistant', terms: SYNTH.license, size: bytes(total),
    status: ready ? ['Ready', 'on'] : ['Needs setup', 'off'],
    actions: [el('span', {className: 'hint', textContent: ready ? 'Always available' : 'See details'})],
    details: [
      ...(ready ? [] : [['Setup', problem]]),
      ['How it works', 'A connected AI assistant writes the notes, and FluidSynth plays them with sampled instruments.'],
      ['Try asking', '"Compose a calm piano and strings piece"', el('span', {className: 'note', textContent: `${pieces} written ${pieces === 1 ? 'piece' : 'pieces'} in your library.`})],
      ['Limits', 'Up to 10 minutes and 15 parts, plus drums. Saves a WAV and a MIDI file.'],
      ['Instruments', `${instruments.length} instruments and ${kits.length} drum kits`, el('span', {className: 'note', textContent: [...instruments, ...kits].join(', ')})],
      ['Licence', 'MuseScore General sounds, MIT licence', el('span', {className: 'note', textContent: "This covers the sounds. A piece based on someone else's song still needs their permission."})],
    ],
  })]);
}

const heading = (text, count) => el('h2', {className: 'list-title'}, text, el('span', {className: 'number', textContent: count}));
const columns = () => {
  const node = el('div', {className: 'line columns-head'}, ...['Model', 'Best for', 'Commercial use', 'Size', ''].map((text, i) => el('div', {textContent: text, className: i === 3 ? 'size' : ''})));
  node.setAttribute('aria-hidden', 'true');  // each cell already says what it is
  return node;
};

export function drawModels(data, run) {
  const host = $('modelList');
  const {mount} = data;
  const here = data.models.filter(m => m.installed);  // always in the same order, so rows never jump
  const others = data.models.filter(m => !m.installed);
  const shape = [data.active, mount, data.downloading, data.models.map(m => [m.installed, m.install, m.blocked, m.frees > 0])];
  redraw(host, shape, () => [['On this computer', here], ['Available to download', others]].filter(([, models]) => models.length).flatMap(([title, models]) =>
    [heading(title, models.length), el('div', {className: 'list'}, columns(), ...models.map(m => {
      const node = modelRow(m, data, run);
      node.dataset.model = m.id;
      if (data.downloading === m.id) node.querySelector('.line').after(el('progress', {max: m.total, ariaLabel: `Downloading ${m.name}`}));
      return node;
    }))]));
  for (const m of data.models) {
    const node = host.querySelector(`[data-model="${m.id}"]`), bar = node.querySelector('progress');
    node.querySelector('.line > .size').textContent = bytes(m.installed ? m.total : m.total - m.done);
    if (!bar) continue;
    bar.value = m.done;
    node.querySelector('.status > :last-child').textContent = `${bytes(m.done)} of ${bytes(m.total)}`;
  }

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
