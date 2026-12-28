// Templates for the page: html`<p>${text}</p>` builds Preact elements without a build step.
// Values in ${…} are always text or elements, never markup, so prompts cannot inject HTML.
import {h} from 'preact';
import htm from 'htm';

export const html = htm.bind(h);
