// The Overview page: what the studio is doing, the form for new clips, and two charts.
import {useState} from 'preact/hooks';
import {barChart, blank, Chart, lineChart} from '../lib/charts.js';
import {Button, Dot} from '../lib/controls.js';
import {bytes, seconds, SYNTH, usable} from '../lib/format.js';
import {html} from '../lib/html.js';
import {Icon} from '../lib/icons.js';
import {PlayButton} from '../lib/player.js';
import {describe, HISTORY} from '../lib/studio.js';

/** Who is connected, such as "Name", "Name, 2 connections" or "Name and 1 more". */
function clientNames(names) {
  const different = [...new Set(names)].sort((a, b) => (a === 'MCP') - (b === 'MCP'));  // real names first
  if (different.length > 1) return `${different[0]} and ${different.length - 1} more`;
  return names.length > 1 ? `${names[0]}, ${names.length} connections` : names[0];
}

function Tiles({status}) {
  const {jobs, tracks, models, synth, system, mcp} = status;
  const studio = describe(status);
  const licensed = new Set([...models.models, SYNTH].filter(m => m.license.commercial).map(m => m.id));
  const commercial = tracks.filter(t => licensed.has(t.model)).length;
  const making = jobs.some(j => j.client && j.status === 'running');
  const tiles = [
    ['Studio', studio.text.replace('Generating ', ''), (studio.running ? 'Generating. ' : '') + (studio.detail || ''), studio.dot],
    ['Tracks', tracks.length, `${commercial} for commercial use`],
    ['FluidSynth', synth.ready ? 'Ready' : 'Not ready', synth.ready ? `${synth.instruments.length} instruments, ${synth.pieces} written pieces` : 'See the Models page', synth.ready ? 'on' : 'off'],
    ['App memory', bytes(system.app_memory), `${bytes(system.memory_free)} free of ${bytes(system.memory_total)}`],
    ['App CPU', Math.round(system.app_cpu) + '%', 'of this computer'],
    ['MCP server', making ? 'Working' : mcp.enabled ? 'Running' : 'Stopped', mcp.clients.length ? clientNames(mcp.clients) : 'Controlled on the MCP page', making ? 'busy making' : mcp.enabled ? 'on' : 'idle'],
  ];
  return html`
    <dl class="tiles">
      ${tiles.map(([name, value, detail, dot]) => html`
        <div><dt>${name}</dt><dd><strong>${dot && html`<${Dot} kind=${dot} />`}${String(value)}</strong><span class="hint">${detail}</span></dd></div>`)}
    </dl>`;
}

/** The settings of a new clip, kept by the page so that the Library can fill them in. */
export const emptyDraft = defaults => ({prompt: '', seed: '', seconds: defaults.default_seconds, guidance: defaults.guidance, temperature: defaults.temperature});

function NewClip({status, draft, setDraft, act}) {
  const [sending, setSending] = useState(false);
  const {models, defaults} = status;
  const ready = models.models.filter(usable);
  const active = models.models.find(m => m.id === models.active);
  const fixed = active?.adjustable === false;
  const change = name => event => setDraft({...draft, [name]: event.currentTarget.value});
  const submit = async event => {
    event.preventDefault();
    setSending(true);
    const {prompt, seed, ...settings} = draft;
    const numbers = Object.fromEntries(Object.entries(settings).map(([name, value]) => [name, +value]));
    await act('queue_music', {prompt, seed: seed === '' ? null : +seed, ...numbers});
    setSending(false);
  };
  return html`
    <form class="panel" onSubmit=${submit}>
      <h2>New clip</h2>
      <label for="prompt">Describe the music</label>
      <textarea id="prompt" required maxlength="500" placeholder="Hard trap beat, 808 bass, crisp hi-hats, fast" value=${draft.prompt} onInput=${change('prompt')}></textarea>
      <p class="hint">Instrumental only. Name a genre, instruments, mood and tempo.</p>
      <label for="modelPick">Model</label>
      <select id="modelPick" disabled=${!ready.length} value=${models.active} onChange=${event => act('choose_model', {id: event.currentTarget.value})}>
        ${ready.map(m => html`<option value=${m.id}>${m.name}</option>`)}
      </select>
      <p class="hint">${ready.length ? active?.license.note : 'No model is ready yet.'}</p>
      <label for="seconds">Length <output>${draft.seconds} s</output></label>
      <input id="seconds" type="range" min="1" max=${defaults.max_seconds} step="1" value=${draft.seconds} onInput=${change('seconds')} />
      <details>
        <summary>More settings</summary>
        <label for="guidance">Prompt strength <output>${draft.guidance}</output></label>
        <input id="guidance" type="range" min="1" max="10" step="0.5" disabled=${fixed} value=${draft.guidance} onInput=${change('guidance')} />
        <label for="temperature">Variety <output>${draft.temperature}</output></label>
        <input id="temperature" type="range" min="0.1" max="2" step="0.1" disabled=${fixed} value=${draft.temperature} onInput=${change('temperature')} />
        <p class="hint" hidden=${!fixed}>This model does not use prompt strength or variety.</p>
        <label for="seed">Seed</label>
        <input id="seed" type="number" min="0" max="2147483647" step="1" placeholder="Random" value=${draft.seed} onInput=${change('seed')} />
        <p class="hint">Use the same model, seed and settings to repeat a clip.</p>
      </details>
      <button class="primary go" disabled=${sending || !ready.length}><${Icon} name="sparkle" />Generate</button>
    </form>`;
}

function Jobs({jobs, act}) {
  if (!jobs.length) return html`<p class="blank">Nothing is being made right now.</p>`;
  return jobs.map(job => {
    const failed = job.status === 'failed';
    const state = failed ? 'Failed: ' + job.error : job.cancelling ? 'Cancelling' : job.status === 'queued' ? 'Waiting' : `Generating, ${job.progress}%`;
    return html`
      <div class="job" key=${job.id}>
        <span class="clip">${job.prompt}</span>
        <${Button} icon="close" onClick=${() => act('remove_job', {id: job.id})}>${failed ? 'Dismiss' : 'Cancel'}</${Button}>
        <span class=${failed ? 'state bad' : 'state hint'}>${job.client ? `${state}. From ${job.client}` : state}</span>
        ${!failed && html`<progress max="100" value=${job.progress} aria-label="Progress"></progress>`}
      </div>`;
  });
}

function Latest({tracks, nameOf, player}) {
  const latest = tracks.slice(0, 4);
  if (!latest.length) return html`<p class="blank">Your clips will appear here.</p>`;
  return latest.map(track => html`
    <div class="row" key=${track.id}>
      <${PlayButton} player=${player} track=${track} name=${nameOf(track)} />
      <div><span class="clip">${track.prompt}</span><span class="hint">${nameOf(track)}, ${seconds(track.seconds)}</span></div>
    </div>`);
}

function Charts({status, memory}) {
  const names = Object.fromEntries(status.models.models.map(m => [m.id, m.name]));
  const recent = status.tracks.filter(t => t.model !== SYNTH.id).slice(0, 20).reverse().map(t => {
    const value = t.took_seconds / t.seconds;
    return {value, lines: [`${value.toFixed(1)} s per second`, names[t.model] || t.model, t.prompt.slice(0, 40)]};
  });
  const drawMemory = host => memory.length > 1
    ? lineChart(host, memory, HISTORY, {format: bytes, label: `App memory, now ${bytes(memory.at(-1).value)}`})
    : blank(host, 'Collecting data');
  const drawSpeed = host => recent.length
    ? barChart(host, recent, {format: seconds, label: `Time to make the last ${recent.length} clips. Exact times are in the Library.`})
    : blank(host, 'No clips yet');
  return html`
    <div class="charts">
      <section class="panel">
        <h2>App memory</h2>
        <p class="hint">Last 5 minutes, while this page is open</p>
        <${Chart} draw=${drawMemory} data=${memory.at(-1)?.time} />
      </section>
      <section class="panel">
        <h2>Time to make a clip</h2>
        <p class="hint">Seconds of work per second of music. Lower is faster.</p>
        <${Chart} draw=${drawSpeed} data=${JSON.stringify(recent)} />
      </section>
    </div>`;
}

export function Overview({status, memory, draft, setDraft, act, nameOf, player}) {
  return html`
    <section class="page">
      <h1>Overview</h1>
      <${Tiles} status=${status} />
      <div class="columns">
        <${NewClip} status=${status} draft=${draft} setDraft=${setDraft} act=${act} />
        <div class="stack">
          <section class="panel"><h2>In progress</h2><div><${Jobs} jobs=${status.jobs} act=${act} /></div></section>
          <section class="panel">
            <div class="head"><h2>Latest tracks</h2><a href="#library">See all</a></div>
            <div><${Latest} tracks=${status.tracks} nameOf=${nameOf} player=${player} /></div>
          </section>
          <${Charts} status=${status} memory=${memory} />
        </div>
      </div>
    </section>`;
}
