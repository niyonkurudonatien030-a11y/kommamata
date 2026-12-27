// "Download the app" (1.7): any element with data-install. Where the browser allows it, one press installs AmataShield.
// Everywhere else a sheet shows the steps for this phone. Inside the installed app the buttons disappear.
import { html, infoSheet, raw } from './ui.js';

let installer = null;
const root = document.documentElement;
const hideAll = () => root.classList.add('as-app');
if (matchMedia('(display-mode: standalone)').matches || navigator.standalone) hideAll();
window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); installer = e; });
window.addEventListener('appinstalled', () => { installer = null; hideAll(); });

const STEPS = [
  ['android', 'Android phone', ['Open this page in Chrome.', 'Press the three dots at the top right.', 'Press "Add to Home screen" or "Install app".', 'Press "Install".']],
  ['ios', 'iPhone or iPad', ['Open this page in Safari.', 'Press the Share button.', 'Press "Add to Home Screen".', 'Press "Add".']],
  ['inside', 'You opened a link inside WhatsApp, Facebook or Instagram', ['Press the three dots at the top.', 'Press "Open in browser" or "Open in Chrome".', 'Then follow the steps for your phone.']],
  ['computer', 'Computer', ['Open this page in Chrome or Edge.', 'Press the install picture at the right side of the address.', 'Press "Install".']],
];
export function device(ua = navigator.userAgent) {
  if (/FBAN|FBAV|Instagram|WhatsApp|; wv\)/.test(ua)) return 'inside';
  if (/iPhone|iPad|iPod/.test(ua)) return 'ios';
  return /Android/.test(ua) ? 'android' : 'computer';
}

document.addEventListener('click', async (e) => {
  if (!e.target.closest('[data-install]')) return;
  e.preventDefault();
  if (installer) {
    const ask = installer;
    installer = null;                    // a browser lets each question be asked only once
    await ask.prompt();
    return;
  }
  const mine = device();
  infoSheet('Download the app', html`<p>AmataShield goes on your home screen, opens on the full screen and can send alerts. It is small and updates by itself.</p>
    ${STEPS.map(([k, name, steps]) => html`<details class="install-steps" ${k === mine ? raw('open') : ''}><summary>${name}</summary><ol>${steps.map((s) => html`<li>${s}</li>`)}</ol></details>`)}
    <p class="hint">Already downloaded? Open AmataShield from your home screen.</p>`);
});
