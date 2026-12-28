// Starts the page: the studio's state, the page chosen in the address, and the player.
import {render} from 'preact';
import {useEffect, useState} from 'preact/hooks';
import {bytes, SYNTH, usable} from './lib/format.js';
import {html} from './lib/html.js';
import {Icon} from './lib/icons.js';
import {Player, usePlayer} from './lib/player.js';
import {useStudio} from './lib/studio.js';
import {About, Help} from './pages/help.js';
import {Library} from './pages/library.js';
import {Connection, Logs, Tabs} from './pages/mcp.js';
import {Models} from './pages/models.js';
import {emptyDraft, Overview} from './pages/overview.js';
import {Sidebar} from './pages/sidebar.js';

const PAGES = ['overview', 'library', 'models', 'mcp', 'logs', 'help', 'about'];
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
    const change = () => { setPage(read()); scrollTo(0, 0); };
    addEventListener('hashchange', change);
    return () => removeEventListener('hashchange', change);
  }, []);
  return page;
}

/** The first problem worth showing: a lost connection, a failed action, download or model start. */
function problemOf({status, offline, problem}) {
  if (offline) return 'Cannot reach the studio. Is main.py running?';
  if (problem) return problem;
  if (status?.models.error) return 'Download failed: ' + status.models.error;
  if (status?.models.mount.error) return 'Could not start the model. ' + status.models.mount.error;
  return '';
}

function NeedModel({models, page}) {
  if (models.models.some(usable) || page === 'models') return null;
  const downloading = models.models.find(m => m.id === models.downloading);
  return html`
    <div class="notice">
      <span>${downloading ? `Downloading ${downloading.name}: ${bytes(downloading.done)} of ${bytes(downloading.total)}` : 'Download a music model before you make your first clip.'}</span>
      <a class="button" href="#models">Open Models</a>
    </div>`;
}

function App() {
  const studio = useStudio();
  const {status, act} = studio;
  const page = usePage();
  const player = usePlayer();
  const [draft, setDraft] = useState(null);
  const [report, setReport] = useState('');
  const section = Object.keys(SECTIONS).find(id => SECTIONS[id].tabs.some(([tab]) => tab === page)) || page;

  useEffect(() => { if (status && !draft) setDraft(emptyDraft(status.defaults)); }, [status]);
  useEffect(() => {  // a deleted track stops playing
    if (status && player.now && !status.tracks.some(t => t.id === player.now.track.id)) player.close();
  }, [status]);
  useEffect(() => setReport(''), [studio.problem, page]);

  const byId = Object.fromEntries([...(status?.models.models || []), SYNTH].map(m => [m.id, m]));
  const modelOf = track => byId[track.model];
  const nameOf = track => byId[track.model]?.name || track.model;
  /** Fill the form from an earlier track, and use its model again when that is ready. */
  const reuse = track => {
    setDraft({prompt: track.prompt, seed: String(track.seed), seconds: track.seconds, guidance: track.guidance, temperature: track.temperature});
    location.hash = '#overview';
    const model = byId[track.model];
    if (model && usable(model) && track.model !== status.models.active) act('choose_model', {id: track.model});
  };

  const problem = report || problemOf(studio);
  const shared = {status, act, player, report: setReport};
  const content = status && draft && {
    overview: () => html`<${Overview} ...${shared} memory=${studio.memory} draft=${draft} setDraft=${setDraft} nameOf=${nameOf} />`,
    library: () => html`<${Library} ...${shared} modelOf=${modelOf} nameOf=${nameOf} reuse=${reuse} />`,
    models: () => html`<${Models} ...${shared} />`,
    mcp: () => html`<${Connection} ...${shared} />`,
    logs: () => html`<${Logs} ...${shared} />`,
    help: () => html`<${Help} />`,
    about: () => html`<${About} version=${status.version} />`,
  }[page]();
  const tabs = SECTIONS[section];

  return html`
    <${Sidebar} status=${status} offline=${studio.offline} section=${section} act=${act} />
    <main>
      ${problem && html`<div class="notice bad" role="alert"><${Icon} name="warning" /><span>${problem}</span></div>`}
      ${status && html`<${NeedModel} models=${status.models} page=${page} />`}
      ${tabs && html`<div class="page"><h1>${tabs.title}</h1><${Tabs} label=${tabs.title} tabs=${tabs.tabs} page=${page} /></div>`}
      ${content}
    </main>
    <${Player} player=${player} />`;
}

if (location.hash === '#guide') location.replace('#models');  // the guides moved there
render(html`<${App} />`, document.body);
