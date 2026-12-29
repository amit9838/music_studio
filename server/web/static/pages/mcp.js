// The MCP page: how clients connect, who is connected, and the shared log.
import {useEffect, useRef, useState} from 'preact/hooks';
import {Button, CopyButton, Dot} from '../lib/controls.js';
import {html} from '../lib/html.js';
import {call} from '../lib/mcp.js';
import {useStore} from '../lib/store.js';
import {act, report} from '../lib/studio.js';

export function Tabs({label, tabs, page}) {
  return html`
    <div class="tabs" role="navigation" aria-label=${label}>
      ${tabs.map(([id, text]) => html`<a href=${'#' + id} aria-current=${page === id ? 'page' : undefined}>${text}</a>`)}
    </div>`;
}

function Client({client: {id, name, working}}) {
  const stop = () => {
    const clip = working ? ' The clip it is making will still be finished and saved.' : '';
    if (confirm(`Stop the connection of ${name}?${clip} It can connect again later.`)) act('stop_client', {id});
  };
  return html`
    <div class="client">
      <strong class="with-dot"><${Dot} kind=${working ? 'busy making' : 'on'} />${name}</strong>
      <span class="hint">${working ? 'Working' : 'Connected'}</span>
      <${Button} icon="stop" onClick=${stop}>Stop</${Button}>
    </div>`;
}

export function Connection() {
  const {mcp} = useStore().status;
  const config = JSON.stringify(mcp.config, null, 2);
  return html`
    <section class="page">
      <h2 class="list-title">Connect to this app</h2>
      <div class="list topics">
        <div><h3>Server</h3><div>
          <div class="head">
            <span class="with-dot"><${Dot} kind=${mcp.enabled ? 'on' : ''} /><span role="status">${mcp.enabled ? 'Running' : 'Stopped'}</span></span>
            <${Button} class="primary" icon=${mcp.enabled ? 'stop' : 'play'} onClick=${() => act('set_mcp', {enabled: !mcp.enabled})}>${mcp.enabled ? 'Stop' : 'Start'}</${Button}>
          </div>
          <p class="hint">Lets any MCP client, such as an AI assistant or a code editor, make music through this app. Every client shares the model in memory.</p>
        </div></div>
        <div><h3>Clients</h3><div>
          ${mcp.clients.length ? html`
            ${mcp.clients.map(client => html`<${Client} key=${client.id} client=${client} />`)}
            <p class="hint">Stop ends one client's connection. A client that connects by address may reconnect by itself. To keep every client out, stop the server.</p>`
            : html`<p>None in the last 5 minutes.</p>`}
        </div></div>
        <div><h3>Address</h3><div>
          <p>Add this to your client as a streamable HTTP server.</p>
          <pre>${mcp.url}</pre>
          <${CopyButton} text=${() => mcp.url}>Copy address</${CopyButton}>
        </div></div>
      </div>
      <h2 class="list-title">Or let your client start this app</h2>
      <div class="list topics">
        <div><h3>Settings</h3><div>
          <p>Most clients accept this in their MCP settings file. It starts this app in the background when it is not running, and connects to it.</p>
          <pre>${config}</pre>
          <${CopyButton} text=${() => config}>Copy settings</${CopyButton}>
        </div></div>
      </div>
    </section>`;
}

const LOG_SECONDS = 2;

export function Logs() {
  const [text, setText] = useState('');
  const box = useRef(null), following = useRef(true);
  useEffect(() => {
    let timer;
    const load = async () => {
      try { setText((await call('read_logs')).text); }
      catch (error) { report(error.message); }
      timer = setTimeout(load, LOG_SECONDS * 1000);
    };
    load();
    return () => clearTimeout(timer);
  }, []);
  useEffect(() => { if (following.current) box.current.scrollTop = box.current.scrollHeight; }, [text]);
  const scrolled = () => {
    const node = box.current;
    following.current = node.scrollHeight - node.scrollTop - node.clientHeight < 40;
  };
  const clear = async () => {
    if (confirm('Clear all logs? This cannot be undone.') && await act('clear_logs')) setText('');
  };
  const lines = text ? text.split(/(?<=\n)/) : [];
  return html`
    <section class="page">
      <div class="head">
        <p class="hint">The latest 1,000 lines, from this app and the MCP clients that it serves.</p>
        <div class="actions">
          <${CopyButton} text=${() => text}>Copy logs</${CopyButton}>
          <${Button} class="danger" icon="delete" disabled=${!text} onClick=${clear}>Clear logs</${Button}>
        </div>
      </div>
      <pre class="tall log" tabindex="0" aria-label="Logs" ref=${box} onScroll=${scrolled}>
        ${lines.map(line => html`<span class=${/ ERROR /.test(line) ? 'bad' : / WARNING /.test(line) ? 'warn' : ''}>${line}</span>`)}</pre>
    </section>`;
}
