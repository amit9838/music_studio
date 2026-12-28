// The Help and About pages, which do not change while the page is open.
import {html} from '../lib/html.js';
import {Chip} from '../lib/icons.js';
import {useStore} from '../lib/store.js';

const REPO = 'https://github.com/amit9838/music_studio';
const outside = href => ({href, target: '_blank', rel: 'noopener'});

export const Help = () => html`
  <section class="page">
    <h2 class="list-title">Make your first clip</h2>
    <div class="list topics">
      <div><h3>Choose a model</h3><p>Open <a href="#models">Models</a>, download one and press Use. The list shows what each model is best for, and whether you may use its clips commercially.</p></div>
      <div><h3>Describe the music</h3><p>Open <a href="#overview">Overview</a>, name a style, a few instruments, the mood and the tempo, then press Generate. For example: "Gentle piano and strings, hopeful and calm, 70 BPM".</p></div>
      <div><h3>Find your clips</h3><p>Finished clips are saved in your <a href="#library">Library</a>, where you can play, download or delete them.</p></div>
    </div>
    <h2 class="list-title">Do more</h2>
    <div class="list topics">
      <div><h3>Connect an AI assistant<span class="hint">Optional</span></h3><p>An assistant that supports MCP can make music for you through this app. Open <a href="#mcp">MCP</a> and copy the address or the settings into your assistant.</p></div>
      <div><h3>Ask for written music<span class="hint">Optional</span></h3><p>A connected assistant can also write a piece note by note, up to 10 minutes long. This uses FluidSynth. Open <a href="#models">Models</a> to see whether it is ready.</p></div>
    </div>
    <h2 class="list-title">Get help</h2>
    <div class="list topics">
      <div><h3>If something goes wrong</h3><p>Look at <a href="#logs">Logs</a> first. You can also <a ...${outside(`${REPO}/issues`)}>report the problem on GitHub</a>. Logs contain your prompts, so remove anything private before you share them.</p></div>
    </div>
  </section>`;

const CREDITS = [
  ['wave', 'violet', 'MusicGen Small', 'Meta, converted by Xenova', 'CC BY-NC 4.0'],
  ['drum', 'pink', 'Magenta RealTime 2', 'Google', 'CC BY 4.0, code Apache 2.0'],
  ['sparkle', 'violet', 'Stable Audio 3 Small Music', 'Stability AI', 'Stability AI Community License, code MIT'],
  ['library', 'pink', 'FluidSynth', 'Peter Hanappe and others', 'LGPL 2.1 or later'],
  ['library', 'pink', 'MuseScore General sounds', 'S. Christian Collins, from work by Frank Wen and Michael Cowgill', 'MIT'],
  ['overview', 'green', 'Preact and htm', 'Jason Miller and others', 'MIT, and Apache 2.0 for htm'],
];

const WAVE = 'M7 82v16M21 65v49M35 55v71M49 52v77M63 55v70M77 63v54M91 73v35M105 80v20M119 81v18M133 80v21M147 71v37M161 60v60M175 49v82M189 41v97M203 40v99M217 48v85M231 62v55M245 82v17M259 60v61M273 40v100M287 26v127M301 21v137M315 26v129M329 38v105M343 55v70M357 74v32M371 74v32M385 63v54M399 59v61M413 62v56M427 69v42M441 77v25M455 80v20M469 78v24M483 82v17M497 72v36M511 59v62M525 46v88M539 36v107M553 33v113M567 39v103M581 52v76M595 72v36M609 70v41M623 48v83M637 33v115';

export function About() {
  const {version} = useStore().status;
  return html`
  <section class="page">
    <header class="hero">
      <svg class="hero-wave" viewBox="0 0 644 180" preserveAspectRatio="xMaxYMid slice" aria-hidden="true"><path d=${WAVE} /></svg>
      <img src="/static/logo.svg" alt="" width="84" height="84" />
      <div>
        <div class="hero-name"><h2>Music Studio</h2><span class="version">Version ${version}</span></div>
        <p class="by">Created by <a ...${outside('https://github.com/amit9838')}>Amit Chaudhary</a></p>
        <p>Make instrumental music on your own computer, from this page or any MCP client.</p>
        <div class="actions"><a class="button light" ...${outside(REPO)}>View on GitHub</a><a class="button" ...${outside(`${REPO}/issues`)}>Report a problem</a></div>
      </div>
    </header>
    <div class="features">
      <div class="panel"><${Chip} name="lock" hue="green" /><h2>Runs locally</h2><p>Music is made on this computer, and your tracks are saved here.</p></div>
      <div class="panel"><${Chip} name="library" hue="pink" /><h2>Two ways to make music</h2><p>Describe a clip, or have an assistant write a piece note by note.</p></div>
      <div class="panel"><${Chip} name="plug" hue="violet" /><h2>Works with any MCP client</h2><p>Connect the assistant or code editor you prefer.</p></div>
    </div>
    <h2>Credits</h2>
    <div class="panel flush credits"><table>
      <thead><tr><th>Project</th><th>Made by</th><th>Licence</th></tr></thead>
      <tbody>${CREDITS.map(([icon, hue, name, by, licence]) => html`
        <tr><td><div class="with-chip"><${Chip} name=${icon} hue=${hue} /><strong>${name}</strong></div></td><td>${by}</td><td><span class="badge">${licence}</span></td></tr>`)}
      </tbody>
    </table></div>
    <p class="hint">Powered by Stability AI. The models and instrument sounds keep their own licences.</p>
    <footer class="foot"><span>© 2026 Amit Chaudhary</span><span class="links"><a ...${outside(`${REPO}/blob/main/LICENSE`)}>MIT licence</a><a ...${outside(`${REPO}/blob/main/CONTRIBUTING.md`)}>Contribute</a></span></footer>
  </section>`;
}
