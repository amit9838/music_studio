// Starts the page: the studio's state, the page chosen in the address, and the player.
import {render} from 'preact';
import {useEffect, useState} from 'preact/hooks';
import {bytes, usable} from './lib/format.js';
import {html} from './lib/html.js';
import {Icon} from './lib/icons.js';
import {Player} from './lib/player.js';
import {update, useStore} from './lib/store.js';
import {refresh} from './lib/studio.js';
import {About, Help} from './pages/help.js';
import {Library} from './pages/library.js';
import {Connection, Logs, Tabs} from './pages/mcp.js';
import {Models} from './pages/models.js';
import {Overview} from './pages/overview.js';
import {Sidebar} from './pages/sidebar.js';

const PAGES = ['overview', 'library', 'models', 'mcp', 'logs', 'help', 'about'];
const CONTENT = {overview: Overview, library: Library, models: Models, mcp: Connection, logs: Logs, help: Help, about: About};
// Menu items that hold several pages, shown as tabs.
const SECTIONS = {
  mcp: {title: 'MCP', tabs: [['mcp', 'Connection'], ['logs', 'Logs']]},
  help: {title: 'Help', tabs: [['help', 'Getting started'], ['about', 'About']]},
};

function usePage() {
  const read = () => {
    const wanted = location.hash.slice(1);
    return PAGES.includes(wanted) ? wanted : 'overview';
  };
  const [page, setPage] = useState(read);
  useEffect(() => {
    const change = () => { setPage(read()); update({problem: ''}); scrollTo(0, 0); };
    addEventListener('hashchange', change);
    return () => removeEventListener('hashchange', change);
  }, []);
  return page;
}

/** The first problem worth showing: a lost connection, a failed action, download or model start. */
function Problem() {
  const {status, offline, problem} = useStore();
  const text = offline ? 'Cannot reach the studio. Is main.py running?'
    : problem || (status?.models.error && 'Download failed: ' + status.models.error)
    || (status?.models.mount.error && 'Could not start the model. ' + status.models.mount.error);
  return text && html`<div class="notice bad" role="alert"><${Icon} name="warning" /><span>${text}</span></div>`;
}

function NeedModel({page}) {
  const {models} = useStore().status;
  if (models.models.some(usable) || page === 'models') return null;
  const downloading = models.models.find(m => m.id === models.downloading);
  return html`
    <div class="notice">
      <span>${downloading ? `Downloading ${downloading.name}: ${bytes(downloading.done)} of ${bytes(downloading.total)}` : 'Download a music model before you make your first clip.'}</span>
      <a class="button" href="#models">Open Models</a>
    </div>`;
}

function App() {
  const {status} = useStore();
  const page = usePage();
  useEffect(() => { refresh(); }, []);
  const section = Object.keys(SECTIONS).find(id => SECTIONS[id].tabs.some(([tab]) => tab === page)) || page;
  const tabs = SECTIONS[section];
  return html`
    <${Sidebar} section=${section} />
    <main>
      <${Problem} />
      ${status && html`<${NeedModel} page=${page} />`}
      ${tabs && html`<div class="page"><h1>${tabs.title}</h1><${Tabs} label=${tabs.title} tabs=${tabs.tabs} page=${page} /></div>`}
      ${status && html`<${CONTENT[page]} />`}
    </main>
    <${Player} />`;
}

if (location.hash === '#guide') location.replace('#models');  // the guides moved there
render(html`<${App} />`, document.body);
