// The Library page: every saved track, in pages, with search, playback, downloads and deletion.
import {useState} from 'preact/hooks';
import {Badge, Button, IconButton} from '../lib/controls.js';
import {fileSize, seconds, when} from '../lib/format.js';
import {html} from '../lib/html.js';
import {ModelChip} from '../lib/icons.js';
import {audioUrl, PlayButton} from '../lib/player.js';
import {modelOf, nameOf, SYNTH, useStore} from '../lib/store.js';
import {act, reuse} from '../lib/studio.js';

const PAGE_SIZE = 20;

const counted = number => `${number} ${number === 1 ? 'track' : 'tracks'}`;

function Row({track, selecting, picked, onPick}) {
  const remove = () => { if (confirm('Delete this track and its audio file?')) act('delete_tracks', {ids: [track.id]}); };
  const written = track.model === SYNTH.id;
  return html`
    <tr>
      ${selecting && html`<td class="pick"><input type="checkbox" aria-label=${`Select: ${track.prompt}`} checked=${picked} onChange=${event => onPick([track], event.currentTarget.checked)} /></td>`}
      <td><${PlayButton} track=${track} /></td>
      <td class="prompt">${track.prompt}<span class="hint">${written ? 'Written note by note' : `Seed ${track.seed}`}</span></td>
      <td><div class="with-chip"><${ModelChip} id=${track.model} /><div><span class="name">${nameOf(track)}</span><${Badge} model=${modelOf(track)} /></div></div></td>
      <td class="num">${seconds(track.seconds)}</td>
      <td class="num">${fileSize(track.bytes)}${track.midi_path && html`<span class="hint">WAV + MIDI</span>`}</td>
      <td class="num">${seconds(track.took_seconds)}</td>
      <td>${when(track.created)}</td>
      <td><div class="actions">
        <${IconButton} icon="download" label="Download WAV" href=${audioUrl(track) + '?download=true'} />
        ${track.midi_path && html`<${IconButton} icon="library" label="Download MIDI" href=${`/tracks/${track.id}/midi`} />`}
        ${!written && html`<${IconButton} icon="reuse" label="Reuse prompt and settings" onClick=${() => reuse(track)} />`}
        <${IconButton} icon="delete" label="Delete" class="danger" onClick=${remove} />
      </div></td>
    </tr>`;
}

function Selection({tracks, onClose}) {
  const remove = async () => {
    const files = tracks.length === 1 ? 'its audio file' : 'their audio files';
    if (confirm(`Delete ${counted(tracks.length)} and ${files}?`) && await act('delete_tracks', {ids: tracks.map(t => t.id)})) onClose();
  };
  return html`
    <div class="filters">
      <strong role="status">${tracks.length} selected</strong>
      <div class="actions">
        <${Button} icon="delete" class="danger" disabled=${!tracks.length} onClick=${remove}>Delete selected</${Button}>
        <${Button} onClick=${onClose}>Cancel</${Button}>
      </div>
    </div>`;
}

const Pages = ({page, pages, onPage}) => html`
  <div class="pages" role="navigation" aria-label="Pages of tracks">
    <${Button} disabled=${page === 1} onClick=${() => onPage(page - 1)}>Previous</${Button}>
    <span class="hint" role="status">Page ${page} of ${pages}</span>
    <${Button} disabled=${page === pages} onClick=${() => onPage(page + 1)}>Next</${Button}>
  </div>`;

export function Library() {
  const {status} = useStore();
  const [words, setWords] = useState('');
  const [commercial, setCommercial] = useState(false);
  const [wanted, setWanted] = useState(1);
  const [selecting, setSelecting] = useState(false);
  const [picked, setPicked] = useState(new Set());
  const {tracks} = status;
  // A new filter starts again, so no track is deleted that the list no longer shows.
  const filter = change => { change(); setWanted(1); setPicked(new Set()); };
  const stopSelecting = () => { setSelecting(false); setPicked(new Set()); };
  const turnTo = number => { setWanted(number); scrollTo(0, 0); };
  const pick = (some, on) => setPicked(before => {
    const after = new Set(before);
    for (const {id} of some) on ? after.add(id) : after.delete(id);
    return after;
  });
  const search = words.trim().toLowerCase();
  const shown = tracks.filter(t => t.prompt.toLowerCase().includes(search) && (!commercial || modelOf(t)?.license.commercial));
  const pages = Math.max(1, Math.ceil(shown.length / PAGE_SIZE));
  const page = Math.min(wanted, pages);  // deleting tracks can leave fewer pages
  const rows = shown.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const chosen = shown.filter(t => picked.has(t.id));
  const here = rows.filter(t => picked.has(t.id)).length;
  const count = counted(tracks.length);
  const space = fileSize(shown.reduce((sum, t) => sum + t.bytes, 0));
  const summary = !tracks.length ? '' : shown.length === tracks.length ? `${count}, ${space} on disk` : `${shown.length} of ${count}, ${space} on disk`;
  return html`
    <section class="page">
      <h1>Library</h1>
      <div class="filters">
        <input type="search" placeholder="Search prompts" aria-label="Search prompts" value=${words} onInput=${({currentTarget}) => filter(() => setWords(currentTarget.value))} />
        <label class="check"><input type="checkbox" checked=${commercial} onChange=${({currentTarget}) => filter(() => setCommercial(currentTarget.checked))} /> Commercial use allowed</label>
        <span class="hint end" role="status">${summary}</span>
        ${!selecting && rows.length > 0 && html`<${Button} onClick=${() => setSelecting(true)}>Select</${Button}>`}
      </div>
      ${selecting && html`<${Selection} tracks=${chosen} onClose=${stopSelecting} />`}
      ${selecting && rows.length > 0 && html`<label class="check pick-page"><input type="checkbox" checked=${here === rows.length} indeterminate=${here > 0 && here < rows.length} onChange=${event => pick(rows, event.currentTarget.checked)} /> Select this page</label>`}
      <div class="panel flush">
        <table class=${selecting ? 'picking' : ''}>
          <thead><tr>${selecting && html`<th class="pick"><input type="checkbox" aria-label="Select this page" disabled=${!rows.length} checked=${rows.length > 0 && here === rows.length} indeterminate=${here > 0 && here < rows.length} onChange=${event => pick(rows, event.currentTarget.checked)} /></th>`}<th><span class="sr">Play</span></th><th>Prompt</th><th>Model</th><th class="num">Length</th><th class="num">Size</th><th class="num">Made in</th><th>Created</th><th><span class="sr">Actions</span></th></tr></thead>
          <tbody>${rows.map(t => html`<${Row} key=${t.id} track=${t} selecting=${selecting} picked=${picked.has(t.id)} onPick=${pick} />`)}</tbody>
        </table>
        <p class="blank" hidden=${shown.length > 0}>${tracks.length ? 'No tracks match.' : 'No tracks yet. Make one on the Overview page.'}</p>
      </div>
      ${pages > 1 && html`<${Pages} page=${page} pages=${pages} onPage=${turnTo} />`}
    </section>`;
}
