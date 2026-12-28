// The player bar at the bottom of the page, and the play buttons that control it.
import {useEffect, useRef} from 'preact/hooks';
import {IconButton} from './controls.js';
import {seconds} from './format.js';
import {html} from './html.js';
import {ModelChip} from './icons.js';
import {nameOf, update, useStore} from './store.js';

export const audioUrl = track => `/tracks/${track.id}/audio`;

let audio = null;  // the player's <audio> element, once it is on the page

/** Play, ignoring the refusal that comes when a newer pause or track interrupts it. */
const start = () => audio.play().catch(() => {});

/** Play or pause a track, loading it first if another one is in the player. */
export function toggle(track, playing) {
  if (playing?.track.id !== track.id) update({playing: {track, name: nameOf(track)}});
  else if (audio.paused) start();
  else audio.pause();
}

export const closePlayer = () => update({playing: null});

export function PlayButton({track}) {
  const {playing, paused} = useStore();
  const active = playing?.track.id === track.id && !paused;
  const action = active ? 'Pause' : 'Play';
  return html`<${IconButton} icon=${action.toLowerCase()} label=${action} aria-label=${`${action}: ${track.prompt}`}
    class=${'play' + (active ? ' playing' : '')} onClick=${() => toggle(track, playing)} />`;
}

export function Player() {
  const {playing, status} = useStore();
  const node = useRef(null);
  useEffect(() => { audio = node.current; }, []);
  useEffect(() => {
    if (playing) {
      audio.src = audioUrl(playing.track);
      start();
    } else {
      audio.pause();
      audio.removeAttribute('src');
    }
  }, [playing?.track.id]);
  useEffect(() => {  // a deleted track stops playing
    if (playing && status && !status.tracks.some(t => t.id === playing.track.id)) closePlayer();
  }, [status]);
  const paused = value => () => update({paused: value});
  return html`
    <div class="player" hidden=${!playing}>
      ${playing && html`<${ModelChip} id=${playing.track.model} />`}
      <div class="now"><strong>${playing?.track.prompt}</strong><span class="hint">${playing && `${playing.name}, ${seconds(playing.track.seconds)}`}</span></div>
      <audio ref=${node} controls onPlay=${paused(false)} onPause=${paused(true)} onEnded=${paused(true)}></audio>
      <${IconButton} icon="close" label="Close player" onClick=${closePlayer} />
    </div>`;
}
