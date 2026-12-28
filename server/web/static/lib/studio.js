// The studio's state for the whole page: one studio_status call, repeated while the page is open.
import {useCallback, useEffect, useRef, useState} from 'preact/hooks';
import {switching, usable} from './format.js';
import {call} from './mcp.js';

export const HISTORY = 5 * 60 * 1000;  // how much of the memory chart to keep

/** How soon to ask again: quickly while something changes, slowly while nothing does. */
function delay(status) {
  if (switching(status.models.mount)) return 400;
  if (status.models.downloading || status.jobs.some(job => job.status !== 'failed')) return 1000;
  return 3000;
}

/**
 * Returns {status, offline, problem, memory, act}. status is null until the first answer.
 * act(tool, args) calls a tool, keeps its error message in problem, then refreshes.
 */
export function useStudio() {
  const [status, setStatus] = useState(null);
  const [offline, setOffline] = useState(false);
  const [problem, setProblem] = useState('');
  const memory = useRef([]);
  const timer = useRef(0);
  const turn = useRef(0);

  const refresh = useCallback(async () => {
    clearTimeout(timer.current);
    const mine = ++turn.current;
    let wait = 3000;
    try {
      const next = await call('studio_status');
      if (mine !== turn.current) return;  // a newer refresh has started
      const now = Date.now();
      memory.current = [...memory.current.filter(point => point.time >= now - HISTORY), {time: now, value: next.system.app_memory}];
      setStatus(next);
      setOffline(false);
      wait = delay(next);
    } catch {
      if (mine !== turn.current) return;
      setOffline(true);
    }
    timer.current = setTimeout(refresh, wait);
  }, []);

  useEffect(() => {
    refresh();
    return () => clearTimeout(timer.current);
  }, [refresh]);

  const act = useCallback(async (tool, args) => {
    let failed = '';
    try { await call(tool, args); }
    catch (error) { failed = error.message; }
    setProblem(failed);
    await refresh();
    return !failed;
  }, [refresh]);

  return {status, offline, problem, memory: memory.current, act};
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
