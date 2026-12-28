// The player bar at the bottom of the page, and the play buttons that control it.
import {useEffect, useRef, useState} from 'preact/hooks';
import {IconButton} from './controls.js';
import {seconds} from './format.js';
import {html} from './html.js';
import {ModelChip} from './icons.js';

export const audioUrl = track => `/tracks/${track.id}/audio`;

/** Play, ignoring the refusal that comes when a newer pause or track interrupts it. */
const start = node => node.play().catch(() => {});

/** Which track is loaded and whether it plays. toggle(track, modelName) plays or pauses it. */
export function usePlayer() {
  const audio = useRef(null);
  const [now, setNow] = useState(null);  // {track, name}
  const [paused, setPaused] = useState(true);
  const toggle = (track, name) => {
    if (now?.track.id !== track.id) return setNow({track, name});
    if (audio.current.paused) start(audio.current); else audio.current.pause();
  };
  const close = () => setNow(null);
  return {audio, now, paused, setPaused, toggle, close};
}

export function PlayButton({player, track, name}) {
  const active = player.now?.track.id === track.id && !player.paused;
  const action = active ? 'Pause' : 'Play';
  return html`<${IconButton} icon=${action.toLowerCase()} label=${action} aria-label=${`${action}: ${track.prompt}`}
    class=${'play' + (active ? ' playing' : '')} onClick=${() => player.toggle(track, name)} />`;
}

export function Player({player}) {
  const {audio, now, setPaused, close} = player;
  useEffect(() => {
    const node = audio.current;
    if (now) {
      node.src = audioUrl(now.track);
      start(node);
    } else {
      node.pause();
      node.removeAttribute('src');
    }
  }, [now?.track.id]);
  return html`
    <div class="player" hidden=${!now}>
      ${now && html`<${ModelChip} id=${now.track.model} />`}
      <div class="now"><strong>${now?.track.prompt}</strong><span class="hint">${now && `${now.name}, ${seconds(now.track.seconds)}`}</span></div>
      <audio ref=${audio} controls onPlay=${() => setPaused(false)} onPause=${() => setPaused(true)} onEnded=${() => setPaused(true)}></audio>
      <${IconButton} icon="close" label="Close player" onClick=${close} />
    </div>`;
}
