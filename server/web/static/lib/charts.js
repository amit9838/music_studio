// Two small single-series charts with hover details.
import {useEffect, useRef} from 'preact/hooks';
import {html} from './html.js';

const NS = 'http://www.w3.org/2000/svg';
const PAD = {top: 8, right: 4, bottom: 20, left: 56};
const HEIGHT = 150;

function svg(tag, attributes, text) {
  const node = document.createElementNS(NS, tag);
  for (const name in attributes) node.setAttribute(name, attributes[name]);
  if (text !== undefined) node.textContent = text;
  return node;
}

/** Round up to 1, 2, 2.5, 4 or 5 times a power of ten, so that half of it is also tidy. */
function tidyMax(value) {
  const power = 10 ** Math.floor(Math.log10(value || 1));
  return power * [1, 2, 2.5, 4, 5, 10].find(step => step * power >= value);
}

function frame(host, values, {format, label}) {
  const width = Math.max(host.clientWidth, 160);
  const max = tidyMax(Math.max(...values));
  const plot = {left: PAD.left, right: width - PAD.right, top: PAD.top, bottom: HEIGHT - PAD.bottom};
  const y = value => plot.bottom - (value / max) * (plot.bottom - plot.top);
  const root = svg('svg', {width, height: HEIGHT, role: 'img', 'aria-label': label});
  for (const tick of [0, max / 2, max]) {
    root.append(svg('line', {class: 'grid', x1: plot.left, x2: plot.right, y1: y(tick), y2: y(tick)}),
      svg('text', {class: 'tick', x: plot.left - 8, y: y(tick) + 4, 'text-anchor': 'end'}, format(tick)));
  }
  return {root, plot, y};
}

function finish(host, root, locate) {
  const tip = host.querySelector('.tip') || document.createElement('div');
  tip.className = 'tip';
  host.replaceChildren(root, tip);
  host.locate = locate;
  if (!host.listening) {
    host.listening = true;
    host.addEventListener('pointermove', event => { host.pointer = event.clientX; hover(host); });
    host.addEventListener('pointerleave', () => { host.pointer = null; hover(host); });
  }
  hover(host);
}

function hover(host) {
  const tip = host.querySelector('.tip');
  if (!tip) return;
  const inside = host.pointer != null && host.locate;
  const found = inside ? host.locate(host.pointer - host.getBoundingClientRect().left) : null;
  tip.hidden = !found;
  host.classList.toggle('hovering', Boolean(found));
  if (!found) return;
  tip.replaceChildren(...found.lines.map((line, i) => Object.assign(document.createElement(i ? 'span' : 'strong'), {textContent: line})));
  const limit = host.clientWidth - tip.offsetWidth;
  tip.style.left = Math.max(0, Math.min(limit, found.x - tip.offsetWidth / 2)) + 'px';
}

export function blank(host, message) {
  host.locate = null;
  host.replaceChildren(Object.assign(document.createElement('p'), {className: 'blank', textContent: message}));
}

/** points: [{time, value}], oldest first. */
export function lineChart(host, points, span, options) {
  const {root, plot, y} = frame(host, points.map(p => p.value), options);
  const end = points.at(-1).time;
  const x = time => plot.right - ((end - time) / span) * (plot.right - plot.left);
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(p.time).toFixed(1)},${y(p.value).toFixed(1)}`).join('');
  root.append(
    svg('path', {class: 'area', d: `${path}L${x(end)},${plot.bottom}L${x(points[0].time)},${plot.bottom}Z`}),
    svg('path', {class: 'line', d: path}),
    svg('text', {class: 'tick', x: plot.left, y: HEIGHT - 4}, '5 min ago'),
    svg('text', {class: 'tick', x: plot.right, y: HEIGHT - 4, 'text-anchor': 'end'}, 'Now'));
  const rule = svg('line', {class: 'rule', y1: plot.top, y2: plot.bottom});
  const mark = svg('circle', {class: 'mark', r: 4});
  root.append(rule, mark);
  finish(host, root, at => {
    const near = points.reduce((a, b) => Math.abs(x(b.time) - at) < Math.abs(x(a.time) - at) ? b : a);
    const px = x(near.time);
    rule.setAttribute('x1', px); rule.setAttribute('x2', px);
    mark.setAttribute('cx', px); mark.setAttribute('cy', y(near.value));
    return {x: px, lines: [options.format(near.value), new Date(near.time).toLocaleTimeString()]};
  });
}

/** items: [{value, lines}], oldest first. */
export function barChart(host, items, options) {
  const {root, plot, y} = frame(host, items.map(i => i.value), options);
  const slot = Math.min(36, (plot.right - plot.left) / items.length);
  const width = Math.max(2, Math.min(24, slot - 2));
  const bars = items.map((item, i) => {
    const left = plot.left + i * slot + (slot - width) / 2, top = y(item.value);
    const r = Math.min(4, width / 2, plot.bottom - top);
    return svg('path', {class: 'bar', d: `M${left},${plot.bottom}V${top + r}q0,${-r} ${r},${-r}h${width - 2 * r}q${r},0 ${r},${r}V${plot.bottom}Z`});
  });
  root.append(...bars, svg('text', {class: 'tick', x: plot.left, y: HEIGHT - 4}, 'Oldest to newest'));
  finish(host, root, at => {
    const i = Math.floor((at - plot.left) / slot);
    return items[i] ? {x: plot.left + (i + 0.5) * slot, lines: items[i].lines} : null;
  });
}

/** A chart that draw(host) fills in, drawn again when its data or its width changes. */
export function Chart({draw, data}) {
  const host = useRef(null);
  const latest = useRef(draw);
  latest.current = draw;
  // The observer can still call after the page has moved on, when there is nothing to draw in.
  const redraw = () => { if (host.current) latest.current(host.current); };
  useEffect(redraw, [data]);
  useEffect(() => {
    const observer = new ResizeObserver(redraw);
    observer.observe(host.current);
    return () => observer.disconnect();
  }, []);
  return html`<div class="chart" ref=${host}></div>`;
}
