// Keeps the store up to date with the studio, and the actions that change the studio.
import {switching, usable} from './format.js';
import {call} from './mcp.js';
import {modelOf, read, update} from './store.js';

export const HISTORY = 5 * 60 * 1000;  // how much of the memory chart to keep

let timer = 0, turn = 0;

/** How soon to ask again: quickly while something changes, slowly while nothing does. */
function delay(status) {
  if (switching(status.models.mount)) return 400;
  if (status.models.downloading || status.jobs.some(job => job.status !== 'failed')) return 1000;
  return 3000;
}

/** Ask for studio_status now, then again and again while the page is open. */
export async function refresh() {
  clearTimeout(timer);
  const mine = ++turn;
  let wait = 3000;
  try {
    const status = await call('studio_status');
    if (mine !== turn) return;  // a newer refresh has started
    const now = Date.now();
    update(state => ({
      status,
      offline: false,
      memory: [...state.memory.filter(point => point.time >= now - HISTORY), {time: now, value: status.system.app_memory}],
      draft: state.draft || newDraft(status.defaults),
    }));
    wait = delay(status);
  } catch {
    if (mine !== turn) return;
    update({offline: true});
  }
  timer = setTimeout(refresh, wait);
}

/** Call a tool, show its error if it fails, then refresh. Returns whether it worked. */
export async function act(tool, args) {
  let problem = '';
  try { await call(tool, args); }
  catch (error) { problem = error.message; }
  update({problem});
  await refresh();
  return !problem;
}

/** Show a problem that is not from an action, such as a prompt guide that would not load. */
export const report = problem => update({problem});

const newDraft = defaults => ({prompt: '', seed: '', seconds: defaults.default_seconds, guidance: defaults.guidance, temperature: defaults.temperature});

/** Fill the form from an earlier track, and use its model again when that is ready. */
export function reuse(track) {
  update({draft: {prompt: track.prompt, seed: String(track.seed), seconds: track.seconds, guidance: track.guidance, temperature: track.temperature}});
  location.hash = '#overview';
  const model = modelOf(track);
  if (model && usable(model) && track.model !== read().status.models.active) act('choose_model', {id: track.model});
}

/** One short description of what the studio is doing, for the sidebar and the first tile. */
export function describe({jobs, models}) {
  const {state, model, next} = models.mount;
  const name = id => models.models.find(m => m.id === id)?.name;
  const running = jobs.find(job => job.status === 'running');
  if (state === 'mounting') return {dot: 'busy', text: 'Starting', detail: name(model)};
  if (state === 'unmounting') return {dot: 'busy', text: 'Stopping', detail: name(model)};
  if (running) {
    const detail = running.client ? `From ${running.client}` : next && next !== model ? `Then switches to ${name(next)}` : name(model) || '';
    return {dot: 'busy making', text: `Generating ${running.progress}%`, detail, running};
  }
  if (next && next !== model) return {dot: 'busy', text: model ? 'Stopping' : 'Starting', detail: name(model || next)};
  if (state === 'mounted') return {dot: 'on', text: 'Ready', detail: name(model)};
  return {dot: 'off', text: 'Not ready', detail: models.models.some(usable) ? 'Choose a model' : 'Download a model'};
}
