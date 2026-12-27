// Small helpers shared by every part of the page.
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

export const button = (textContent, onclick, className = '') =>
  el('button', {type: 'button', textContent, onclick, className});

/** Redraw a container only when its data changed, so focus and clicks are not lost. */
export function redraw(host, data, build) {
  const key = JSON.stringify(data);
  if (host.dataset.key === key) return;
  host.dataset.key = key;
  host.replaceChildren(...build());
}

export const bytes = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : Math.round(n / 1e6) + ' MB';
export const seconds = n => +n.toFixed(1) + ' s';
export const when = time => new Date(time * 1000).toLocaleString([], {dateStyle: 'medium', timeStyle: 'short'});

export function showError(message) {
  $('error').textContent = message || '';
  $('error').hidden = !message;
}
