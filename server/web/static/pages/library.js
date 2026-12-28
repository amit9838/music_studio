// The Library page: every saved track, with search, playback, downloads and deletion.
import {useState} from 'preact/hooks';
import {Badge, IconButton} from '../lib/controls.js';
import {fileSize, seconds, SYNTH, when} from '../lib/format.js';
import {html} from '../lib/html.js';
import {ModelChip} from '../lib/icons.js';
import {audioUrl, PlayButton} from '../lib/player.js';

function Row({track, model, name, player, act, reuse}) {
  const remove = () => { if (confirm('Delete this track and its audio file?')) act('delete_track', {id: track.id}); };
  const written = track.model === SYNTH.id;
  return html`
    <tr>
      <td><${PlayButton} player=${player} track=${track} name=${name} /></td>
      <td class="prompt">${track.prompt}<span class="hint">${written ? 'Written note by note' : `Seed ${track.seed}`}</span></td>
      <td><div class="with-chip"><${ModelChip} id=${track.model} /><div><span class="name">${name}</span><${Badge} model=${model} /></div></div></td>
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

export function Library({status, modelOf, nameOf, player, act, reuse}) {
  const [words, setWords] = useState('');
  const [commercial, setCommercial] = useState(false);
  const {tracks} = status;
  const search = words.trim().toLowerCase();
  const shown = tracks.filter(t => t.prompt.toLowerCase().includes(search) && (!commercial || modelOf(t)?.license.commercial));
  const count = `${tracks.length} ${tracks.length === 1 ? 'track' : 'tracks'}`;
  const space = fileSize(shown.reduce((sum, t) => sum + t.bytes, 0));
  const summary = !tracks.length ? '' : shown.length === tracks.length ? `${count}, ${space} on disk` : `${shown.length} of ${count}, ${space} on disk`;
  return html`
    <section class="page">
      <h1>Library</h1>
      <div class="filters">
        <input type="search" placeholder="Search prompts" aria-label="Search prompts" value=${words} onInput=${event => setWords(event.currentTarget.value)} />
        <label class="check"><input type="checkbox" checked=${commercial} onChange=${event => setCommercial(event.currentTarget.checked)} /> Commercial use allowed</label>
        <span class="hint end" role="status">${summary}</span>
      </div>
      <div class="panel flush">
        <table>
          <thead><tr><th><span class="sr">Play</span></th><th>Prompt</th><th>Model</th><th class="num">Length</th><th class="num">Size</th><th class="num">Made in</th><th>Created</th><th><span class="sr">Actions</span></th></tr></thead>
          <tbody>${shown.map(t => html`<${Row} key=${t.id} track=${t} model=${modelOf(t)} name=${nameOf(t)} player=${player} act=${act} reuse=${reuse} />`)}</tbody>
        </table>
        <p class="blank" hidden=${shown.length > 0}>${tracks.length ? 'No tracks match.' : 'No tracks yet. Make one on the Overview page.'}</p>
      </div>
    </section>`;
}
