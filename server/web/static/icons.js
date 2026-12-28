// A small icon set drawn on a 24 by 24 grid.
const PATHS = {
  overview: 'M4 4h7v9H4zM13 4h7v5h-7zM13 12h7v8h-7zM4 16h7v4H4z',
  library: 'M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zM20 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0z',
  models: 'm12 3 9 5-9 5-9-5zM3 12.5l9 5 9-5M3 17l9 5 9-5',
  plug: 'M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4',
  logs: 'M4 5h16v14H4zM7.5 9.5 10 12l-2.5 2.5M12.5 15H16',
  more: 'M5 12h.01M12 12h.01M19 12h.01',
  down: 'm6 9 6 6 6-6',
  lock: 'M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3',
  help: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9.5 9.5a2.5 2.5 0 1 1 3.6 2.2c-.7.4-1.1.9-1.1 1.8M12 16.5h.01',
  guide: 'M12 6.5C10 5 7 4.5 3 4.5v14c4 0 7 .5 9 2 2-1.5 5-2 9-2v-14c-4 0-7 .5-9 2zM12 6.5v14',
  wave: 'M3 10v4M7.5 6v12M12 3v18M16.5 7v10M21 10v4',
  drum: 'M3 10c0-2.2 4-4 9-4s9 1.8 9 4-4 4-9 4-9-1.8-9-4zM3 10v6c0 2.2 4 4 9 4s9-1.8 9-4v-6M9 13.7v6M15 13.7v6M14 6l6-4',
  play: 'M8 5v14l11-7z',
  pause: 'M9 5v14M15 5v14',
  download: 'M12 4v11M7 10.5l5 5 5-5M4 20h16',
  reuse: 'M4 12a8 8 0 0 1 14-5.3L20 9M20 4v5h-5M20 12a8 8 0 0 1-14 5.3L4 15M4 20v-5h5',
  delete: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5',
  close: 'M6 6l12 12M18 6 6 18',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
  check: 'm5 12.5 4.5 4.5L19 7',
  eject: 'M12 5l7 8H5zM5 18h14',
  stop: 'M7 7h10v10H7z',
  auto: 'M3 5h18v11H3zM9 20h6M12 16v4',
  light: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6 19 19M5 19l1.4-1.4M17.6 6.4 19 5',
  dark: 'M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z',
  sparkle: 'M11 4l1.8 5.2L18 11l-5.2 1.8L11 18l-1.8-5.2L4 11l5.2-1.8zM19 16v5M16.5 18.5h5',
  warning: 'M12 4 2.5 20h19zM12 10v4M12 17h.01',
};
const FILLED = new Set(['play', 'stop']);

export function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('class', 'icon' + (FILLED.has(name) ? ' filled' : ''));
  const path = document.createElementNS(svg.namespaceURI, 'path');
  path.setAttribute('d', PATHS[name]);
  svg.append(path);
  return svg;
}

/** Replace what a button or link shows with an icon and text. */
export const label = (node, name, text) => node.replaceChildren(icon(name), text);

/** An icon on a softly coloured square. */
function chip(name, hue) {
  const node = document.createElement('span');
  node.className = `chip ${hue}`;
  node.append(icon(name));
  return node;
}

/** The icon and colour that stand for a kind of model. */
export const modelChip = id => id.startsWith('magenta') ? chip('drum', 'pink') : id.startsWith('stable') ? chip('sparkle', 'violet') : id === 'fluidsynth' ? chip('library', 'pink') : chip('wave', 'violet');

/** Add the icons named in the page's HTML. */
for (const node of document.querySelectorAll('[data-icon]')) node.prepend(icon(node.dataset.icon));
