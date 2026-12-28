// The page's one store, so components read what they need instead of passing it down.
import {useEffect, useState} from 'preact/hooks';

const state = {
  status: null,     // the last studio_status answer, or null before the first
  offline: false,   // whether the last refresh failed
  problem: '',      // the error of the last action, or of a part of the page
  memory: [],       // app memory over the last few minutes: [{time, value}]
  draft: null,      // the settings of the next clip
  playing: null,    // {track, name} loaded in the player
  paused: true,
};
const listeners = new Set();

/** Change some values and redraw every component that uses the store. */
export function update(change) {
  Object.assign(state, typeof change === 'function' ? change(state) : change);
  for (const listener of listeners) listener();
}

/** The current state, for code outside components. */
export const read = () => state;

/** The current state. The component redraws whenever it changes. */
export function useStore() {
  const [, redraw] = useState(0);
  useEffect(() => {
    const listener = () => redraw(n => n + 1);
    listeners.add(listener);
    return () => listeners.delete(listener);
  }, []);
  return state;
}

/** The model of a track, or FluidSynth for written pieces. */
export function modelOf(track) {
  if (track.model === SYNTH.id) return SYNTH;
  return state.status?.models.models.find(m => m.id === track.model);
}

export const nameOf = track => modelOf(track)?.name || track.model;

/** Pieces that an MCP client wrote note by note. It is not a model, but its tracks are shown like one's. */
export const SYNTH = {id: 'fluidsynth', name: 'FluidSynth', license: {commercial: true}};
