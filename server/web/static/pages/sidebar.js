// The sidebar: navigation, the model in use with its menu, and the theme.
import {useEffect, useRef, useState} from 'preact/hooks';
import {Dot} from '../lib/controls.js';
import {bytes, switching, terms, usable} from '../lib/format.js';
import {html} from '../lib/html.js';
import {Icon, ModelChip} from '../lib/icons.js';
import {useStore} from '../lib/store.js';
import {act, describe} from '../lib/studio.js';

const LINKS = [['overview', 'Overview'], ['library', 'Library'], ['models', 'Models'], ['mcp', 'MCP', 'plug'], ['help', 'Help']];

export function Sidebar({section}) {
  const {status} = useStore();
  return html`
    <aside class="side">
      <a class="brand" href="#overview"><${Icon} name="wave" />Music Studio</a>
      <nav aria-label="Main">
        ${LINKS.map(([id, label, icon = id]) => html`
          <a href=${'#' + id} aria-current=${section === id ? 'page' : undefined}><${Icon} name=${icon} />${label}
            ${id === 'library' && html` <span class="count">${status?.tracks.length || ''}</span>`}</a>`)}
      </nav>
      <${ModelMenu} />
      <${Theme} />
    </aside>`;
}

function ModelMenu() {
  const {status, offline} = useStore();
  const button = useRef(null), menu = useRef(null);
  useEffect(() => {
    const close = () => menu.current?.hidePopover();
    addEventListener('resize', close);
    return () => removeEventListener('resize', close);
  }, []);
  if (!status) {
    return html`<button type="button" class="mount" disabled><span class="mount-text"><strong>Music model</strong>
      <span class="mount-state"><${Dot} kind="off" /><span role="status">${offline ? 'Disconnected' : 'Connecting'}</span></span></span></button>`;
  }
  const {jobs, models} = status;
  const {state, model, next} = models.mount;
  const {dot, text, running} = offline ? {dot: 'off', text: 'Disconnected'} : describe(status);
  const ready = models.models.filter(usable), current = next || model;
  const shown = text === 'Stopping' || running ? model || next : current;  // the model the status is about
  const name = models.models.find(m => m.id === shown)?.name || (ready.length ? 'Choose a model' : 'Download a model');
  const busy = switching(models.mount);

  /** Open the menu above its button, or below it when the sidebar is at the top. */
  const place = event => {
    if (event.newState !== 'open') return;
    const box = button.current.getBoundingClientRect(), style = menu.current.style;
    const above = box.top > innerHeight / 2;
    style.left = box.left + 'px';
    style.width = Math.max(300, box.width) + 'px';
    style.top = above ? 'auto' : box.bottom + 8 + 'px';
    style.bottom = above ? innerHeight - box.top + 8 + 'px' : 'auto';
  };
  const items = () => [...menu.current.querySelectorAll('button:not(:disabled, [hidden]), a')];
  const focusFirst = event => {
    if (event.newState === 'open') (menu.current.querySelector('[aria-current]:not(:disabled)') || items()[0])?.focus({focusVisible: false});
  };
  const move = event => {
    const step = {ArrowDown: 1, ArrowUp: -1}[event.key];
    if (!step) return;
    event.preventDefault();
    const list = items();
    list[(list.indexOf(document.activeElement) + step + list.length) % list.length].focus();
  };
  const choose = id => {
    menu.current.hidePopover();
    if (id !== current) act('choose_model', {id});
  };

  return html`
    <button type="button" class="mount" ref=${button} popovertarget="mountMenu" aria-describedby="sideState">
      <span class="mount-text">
        <strong>${name}</strong>
        <span class="mount-state"><${Dot} kind=${dot} /><span id="sideState" role="status">${text}</span></span>
      </span>
      <svg class="chevrons" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="m5 6 3-3 3 3M5 10l3 3 3-3" /></svg>
      <span class="mount-bar" hidden=${!running || busy && state !== 'mounted'} style=${{width: (running?.progress || 0) + '%'}}></span>
    </button>
    <div class="mount-menu" id="mountMenu" popover ref=${menu} aria-label="Choose a model" onBeforeToggle=${place} onToggle=${focusFirst} onKeyDown=${move}>
      <div>
        ${ready.length ? ready.map(m => html`
          <button type="button" class="option" disabled=${busy} aria-current=${m.id === current ? 'true' : undefined} onClick=${() => choose(m.id)}>
            <${ModelChip} id=${m.id} /><strong>${m.name}</strong><span class="hint">${terms(m.license)}, ${bytes(m.total)}</span>
            ${m.id === current && html`<${Icon} name="check" />`}
          </button>`) : html`<p class="blank">No model is downloaded yet.</p>`}
      </div>
      <div class="mount-foot">
        <button type="button" hidden=${state !== 'mounted'} disabled=${jobs.some(j => j.status === 'running')}
          onClick=${() => { menu.current.hidePopover(); act('stop_model'); }}><${Icon} name="eject" />Stop using</button>
        <a href="#models" onClick=${() => menu.current.hidePopover()}>Manage models</a>
      </div>
    </div>`;
}

const THEMES = [['auto', 'Auto'], ['light', 'Light'], ['dark', 'Dark']];

function Theme() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme || 'auto');
  const choose = value => {
    document.documentElement.dataset.theme = value;
    setTheme(value);
    try { localStorage.setItem('theme', value); } catch { /* the choice lasts until the page closes */ }
  };
  return html`
    <fieldset class="theme">
      <legend class="sr">Theme</legend>
      ${THEMES.map(([value, label]) => html`
        <label><input type="radio" name="theme" value=${value} checked=${theme === value} onChange=${() => choose(value)} />
          <span><${Icon} name=${value} />${label}</span></label>`)}
    </fieldset>`;
}
