// Small helpers shared by every part of the page.
import {icon, label} from './icons.js';

export const $ = id => document.getElementById(id);

export async function api(path, method = 'GET', body) {
  const options = {method};
  if (body !== undefined) {
    options.headers = {'Content-Type': 'application/json'};
    options.body = JSON.stringify(body);
  }
  const response = await fetch('/api/' + path, options);
  if (!response.ok) {
    const {detail} = await response.json().catch(() => ({}));
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status})`);
  }
  if (response.status === 204) return null;
  return response.headers.get('content-type').includes('json') ? response.json() : response.text();
}

export function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

export function button(text, onclick, className = '', iconName = '') {
  const node = el('button', {type: 'button', onclick, className}, text);
  if (iconName) node.prepend(icon(iconName));
  return node;
}

/** Turn a button or link into an icon, keeping its name for screen readers and as a tooltip. */
export function iconOnly(node, iconName, name) {
  node.classList.add('square');
  node.title = name;
  node.setAttribute('aria-label', name);
  node.replaceChildren(icon(iconName));
  return node;
}

/** Redraw a container only when its data changed, so focus and clicks are not lost. */
export function redraw(host, data, build) {
  const key = JSON.stringify(data);
  if (host.dataset.key === key) return;
  host.dataset.key = key;
  host.replaceChildren(...build());
}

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

/** Copy text, and say on the button whether it worked. */
export async function copy(node, text) {
  const before = node.dataset.label ??= node.textContent;
  try { await navigator.clipboard.writeText(text); label(node, 'check', 'Copied'); }
  catch { label(node, 'warning', 'Copy failed'); }
  setTimeout(() => label(node, 'copy', before), 1500);
}

export function showError(message) {
  if (message) label($('error'), 'warning', el('span', {textContent: message}));
  $('error').hidden = !message;
}
