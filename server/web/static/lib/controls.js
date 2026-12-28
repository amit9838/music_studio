// Buttons and small pieces that every page uses.
import {useState} from 'preact/hooks';
import {terms} from './format.js';
import {html} from './html.js';
import {Icon} from './icons.js';

/** A button with optional icon. Any other attribute, such as disabled, is passed on. */
export const Button = ({icon, class: className = '', children, ...rest}) => html`
  <button type="button" class=${className} ...${rest}>${icon && html`<${Icon} name=${icon} />`}${children}</button>`;

/** A button or link that shows only an icon, keeping its name for screen readers and as a tooltip. */
export function IconButton({icon, label, href, class: className = '', ...rest}) {
  const props = {title: label, 'aria-label': label, ...rest};
  return href
    ? html`<a href=${href} class=${`button square ${className}`} ...${props}><${Icon} name=${icon} /></a>`
    : html`<button type="button" class=${`square ${className}`} ...${props}><${Icon} name=${icon} /></button>`;
}

/** Copies text, and says on the button whether it worked. */
export function CopyButton({text, children}) {
  const [shown, setShown] = useState(null);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text()); setShown(['check', 'Copied']); }
    catch { setShown(['warning', 'Copy failed']); }
    setTimeout(() => setShown(null), 1500);
  };
  const [icon, label] = shown || ['copy', children];
  return html`<${Button} icon=${icon} onClick=${copy} disabled=${!text()}>${label}</${Button}>`;
}

/** Whether clips made with a model may be used commercially, as a small coloured label. */
export function Badge({model}) {
  const license = model?.license;
  const kind = !license?.commercial ? '' : license.conditions ? ' some' : ' ok';
  return html`<span class=${'badge' + kind}>${license?.commercial && html`<${Icon} name=${license.conditions ? 'warning' : 'check'} />`}${terms(license)}</span>`;
}

export const Dot = ({kind = ''}) => html`<span class=${'dot ' + kind}></span>`;
