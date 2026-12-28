// How the page writes sizes, lengths, dates and licences.

/** Pieces that an MCP client wrote note by note. It is not a model, but its tracks are shown like one's. */
export const SYNTH = {id: 'fluidsynth', name: 'FluidSynth', license: {commercial: true}};

export const bytes = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : Math.round(n / 1e6) + ' MB';
/** The size of a track, which is often only a few megabytes. */
export const fileSize = n => n >= 1e8 ? bytes(n) : n >= 1e6 ? (n / 1e6).toFixed(1) + ' MB' : Math.ceil(n / 1e3) + ' KB';
export const seconds = n => +n.toFixed(1) + ' s';

/** A short date and time, with the year only when it is not this year. */
export function when(time) {
  const date = new Date(time * 1000);
  const year = date.getFullYear() === new Date().getFullYear() ? undefined : 'numeric';
  return date.toLocaleString([], {year, month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'});
}

/** In a few words, whether clips made with a model may be used commercially. */
export const terms = license => !license?.commercial ? 'Non-commercial' : license.conditions ? 'With conditions' : 'Commercial use';

/** Whether a model is downloaded and has its libraries. */
export const usable = model => model.installed && !model.install;

/** Whether a model is starting or stopping, or is about to. The server calls this mounting. */
export const switching = mount => mount.state.endsWith('ing') || Boolean(mount.next && mount.next !== mount.model);
