// The Models page: download, use, stop and delete models, and read their details.
import {useEffect, useRef, useState} from 'preact/hooks';
import {Button, CopyButton, Dot, IconButton} from '../lib/controls.js';
import {bytes, switching, usable} from '../lib/format.js';
import {html} from '../lib/html.js';
import {Icon, ModelChip} from '../lib/icons.js';
import {call} from '../lib/mcp.js';
import {SYNTH, useStore} from '../lib/store.js';
import {act, report} from '../lib/studio.js';

/** What the row says under the model's name, and the colour of its dot. */
function state(model, {active, downloading, mount}) {
  if (downloading === model.id) return [`${bytes(model.done)} of ${bytes(model.total)}`, 'busy'];
  if (mount.state !== 'unmounted' && mount.model === model.id) return {mounted: ['In use', 'on'], mounting: ['Starting', 'busy'], unmounting: ['Stopping', 'busy']}[mount.state];
  if (mount.next === model.id) return ['Starting next', 'busy'];
  if (model.blocked) return [model.blocked, 'off'];  // such as: Needs a Mac with Apple Silicon
  if (model.installed && model.install) return ['Needs setup', 'off'];
  if (usable(model) && active === model.id) return ['Chosen, starts when needed', ''];
  return null;
}

function Licence({license: {commercial, conditions}}) {
  const [kind, icon, text] = !commercial ? ['no', 'close', 'Not allowed'] : conditions ? ['some', 'warning', 'With conditions'] : ['yes', 'check', 'Allowed'];
  return html`<span class=${`licence ${kind}`}><${Icon} name=${icon} />${text}</span>`;
}

/** A small menu for actions that should not be pressed by accident. */
function More({id, name, children}) {
  const menu = useRef(null);
  useEffect(() => {
    const close = () => { if (menu.current?.matches(':popover-open')) menu.current.hidePopover(); };
    addEventListener('scroll', close, {passive: true});
    return () => removeEventListener('scroll', close);
  }, []);
  const place = event => {
    if (event.newState !== 'open') return;
    const box = document.querySelector(`[popovertarget="more-${id}"]`).getBoundingClientRect();
    menu.current.style.top = box.bottom + 4 + 'px';
    menu.current.style.right = document.documentElement.clientWidth - box.right + 'px';
  };
  return html`
    <${IconButton} icon="more" label=${`More actions for ${name}`} popovertarget=${`more-${id}`} />
    <div class="row-menu" id=${`more-${id}`} popover="auto" ref=${menu} onBeforeToggle=${place}>${children}</div>`;
}

/** One row of a list, with details that open below it. */
function Row({id, name, best, terms, size, status, current, actions, details, progress, onOpen}) {
  const [open, setOpen] = useState(false);
  const toggle = () => { if (!open) onOpen?.(); setOpen(!open); };
  return html`
    <article class=${'row-model' + (current ? ' current' : '') + (open ? ' open' : '')}>
      <div class="line">
        <div class="with-chip"><${ModelChip} id=${id} /><div><h3>${name}</h3>
          ${status && html`<span class="status with-dot"><${Dot} kind=${status[1]} /><span>${status[0]}</span></span>`}</div></div>
        <div class="best"><span class="sr">Best for: </span>${best}</div>
        <div><span class="sr">Commercial use: </span><${Licence} license=${terms} /></div>
        <div class="size">${size}</div>
        <div class="actions">${actions}
          <${IconButton} icon="down" label=${`Details of ${name}`} class="toggle" aria-expanded=${String(open)} aria-controls=${`details-${id}`} onClick=${toggle} /></div>
      </div>
      ${progress}
      <dl class="details" id=${`details-${id}`} hidden=${!open}>
        ${details.map(([term, ...value]) => html`<div><dt>${term}</dt><dd>${value}</dd></div>`)}
      </dl>
    </article>`;
}

/** The prompt guide of a model, fetched when its details first open. */
function useGuide(id) {
  const [text, setText] = useState('');
  const load = async () => {
    if (text) return;
    try { setText((await call('model_guide', {id})).text); }
    catch (error) { report(error.message); }
  };
  return [text, load];
}

function Guide({text}) {
  const [shown, setShown] = useState(false);
  return html`
    <span class="note">Paste it into any AI assistant, then ask for music prompts.</span>
    <div class="actions">
      <${Button} disabled=${!text} aria-expanded=${String(shown)} onClick=${() => setShown(!shown)}>${shown ? 'Hide guide' : 'Show guide'}</${Button}>
      <${CopyButton} text=${() => text}>Copy guide</${CopyButton}>
    </div>
    <pre tabindex="0" aria-label="Prompt guide" hidden=${!shown}>${text}</pre>`;
}

function ModelRow({model, models}) {
  const {license} = model, {mount, downloading} = models;
  const [guide, loadGuide] = useGuide(model.id);
  const mounted = mount.state === 'mounted' && mount.model === model.id;
  const id = {id: model.id};
  let main = null;
  if (downloading === model.id) main = html`<${Button} onClick=${() => act('cancel_download')}>Cancel</${Button}>`;
  else if (mounted) main = html`<${Button} onClick=${() => act('stop_model')}>Stop using</${Button}>`;
  else if (usable(model)) main = html`<${Button} class="primary" disabled=${switching(mount)} onClick=${() => act('choose_model', id)}>Use</${Button}>`;
  else if (!model.installed) main = html`<${Button} class="primary" icon="download" disabled=${Boolean(downloading || model.blocked)} onClick=${() => act('download_model', id)}>${model.frees ? 'Continue' : 'Download'}</${Button}>`;
  const remove = () => {
    if (confirm(`Delete ${model.name}? This frees ${bytes(model.frees)}. You can download it again later. Your tracks are kept.`)) act('delete_model', id);
  };
  return html`<${Row}
    id=${model.id} name=${model.name} best=${model.best_for} terms=${license} current=${mounted} onOpen=${loadGuide}
    status=${state(model, models)} size=${bytes(model.installed ? model.total : model.total - model.done)}
    actions=${[main, model.frees > 0 && !downloading && html`<${More} id=${model.id} name=${model.name}><${Button} class="danger" icon="delete" onClick=${remove}>Delete from disk</${Button}></${More}>`]}
    progress=${downloading === model.id && html`<progress max=${model.total} value=${model.done} aria-label=${`Downloading ${model.name}`}></progress>`}
    details=${[
      ...(model.install ? [['Setup', 'Needs extra libraries. In the project folder, run: ', html`<code>${model.install}</code>`]] : []),
      ['Good at', model.skills.join('; ')],
      ['Prompt guide', html`<${Guide} text=${guide} />`],
      ['Licence', html`<a href=${license.url} target="_blank" rel="noopener">${license.name}</a>`, html`<span class="note">${license.note}</span>`],
      ['Output', model.output],
    ]} />`;
}

/** The row for FluidSynth, which plays the pieces that MCP clients write. */
function SynthRow({synth}) {
  const {ready, problem, instruments, drum_kits: kits, pieces, total} = synth;
  return html`<${Row}
    id=${SYNTH.id} name=${SYNTH.name} best="Exact tunes from an assistant" terms=${SYNTH.license} size=${bytes(total)}
    status=${ready ? ['Ready', 'on'] : ['Needs setup', 'off']}
    actions=${html`<span class="hint">${ready ? 'Always available' : 'See details'}</span>`}
    details=${[
      ...(ready ? [] : [['Setup', problem]]),
      ['How it works', 'A connected AI assistant writes the notes, and FluidSynth plays them with sampled instruments.'],
      ['Try asking', '"Compose a calm piano and strings piece"', html`<span class="note">${pieces} written ${pieces === 1 ? 'piece' : 'pieces'} in your library.</span>`],
      ['Limits', 'Up to 10 minutes and 15 parts, plus drums. Saves a WAV and a MIDI file.'],
      ['Instruments', `${instruments.length} instruments and ${kits.length} drum kits`, html`<span class="note">${[...instruments, ...kits].join(', ')}</span>`],
      ['Licence', 'MuseScore General sounds, MIT licence', html`<span class="note">This covers the sounds. A piece based on someone else's song still needs their permission.</span>`],
    ]} />`;
}

const Columns = () => html`
  <div class="line columns-head" aria-hidden="true">
    ${['Model', 'Best for', 'Commercial use', 'Size', ''].map((text, i) => html`<div class=${i === 3 ? 'size' : ''}>${text}</div>`)}
  </div>`;

export function Models() {
  const {models, synth, system} = useStore().status;
  const groups = [['On this computer', models.models.filter(m => m.installed)], ['Available to download', models.models.filter(m => !m.installed)]];
  return html`
    <section class="page">
      <div class="head title"><div><h1>Models</h1><p>Choose the model that makes your clips. MCP clients use the same one.</p></div>
        <span class="hint">${bytes(system.model_disk)} used on disk</span></div>
      ${groups.filter(([, list]) => list.length).map(([title, list]) => html`
        <h2 class="list-title">${title}<span class="number">${list.length}</span></h2>
        <div class="list"><${Columns} />${list.map(m => html`<${ModelRow} key=${m.id} model=${m} models=${models} />`)}</div>`)}
      <h2 class="list-title">Note-by-note music</h2>
      <div class="list"><${SynthRow} synth=${synth} /></div>
    </section>`;
}
