// "Download the app" (1.7.1). Every button is a normal link to /download.html, so it works even if no script runs.
// Where the browser offers its install question, one press opens it instead, and every ending gives an answer:
// accepted -> a message; closed, refused or failed -> the page with the steps. The buttons disappear in the installed app.
import { toast } from './ui.js';

let installer = null, apk = false;
const PAGE = '/download.html';
const onPage = location.pathname === PAGE;
const root = document.documentElement;
const ready = (on) => document.querySelectorAll('[data-ready]').forEach((el) => el.classList.toggle('hidden', !on));
const hideAll = () => root.classList.add('as-app');
if (matchMedia('(display-mode: standalone)').matches || navigator.standalone) hideAll();
window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); installer = e; ready(!apk); });
window.addEventListener('appinstalled', () => { installer = null; hideAll(); toast('AmataShield is on your home screen'); });

export function device(ua = navigator.userAgent) {
  if (/FBAN|FBAV|Instagram|WhatsApp|; wv\)/.test(ua)) return 'inside';
  if (/iPhone|iPad|iPod/.test(ua)) return 'ios';
  return /Android/.test(ua) ? 'android' : 'computer';
}
if (onPage) document.querySelectorAll('[data-device]').forEach((d) => { d.open = d.dataset.device === device(); });

// 1.7.2: on Android the buttons download the real app file when the server has it.
if (device() === 'android') {
  fetch('/api/public/android').then((r) => r.json()).then((d) => {
    if (!d.apk) return;
    apk = true;
    document.querySelectorAll('[data-apk]').forEach((el) => el.classList.remove('hidden'));
    document.querySelectorAll('[data-apk-size]').forEach((el) => { el.textContent = d.size_mb + ' MB'; });
    ready(false);
  }).catch(() => { /* the steps are still there */ });
}

const showSteps = () => { if (onPage) { toast('Follow the steps for your phone'); document.querySelector('[data-steps]').scrollIntoView(); } else location.href = PAGE; };

document.addEventListener('click', async (e) => {
  if (!e.target.closest('[data-install]')) return;
  if (apk) {                             // download page first: it says what Android will ask
    if (onPage) { e.preventDefault(); location.href = '/AmataShield.apk'; }
    return;
  }
  if (!installer) return;                // no question to ask: the link opens the page
  e.preventDefault();
  const ask = installer;
  installer = null;                      // a browser lets each question be asked only once; the next press opens the steps
  ready(false);
  toast('If no install question opens, press again for the steps');
  try {
    await ask.prompt();
    const { outcome } = await ask.userChoice;
    if (outcome === 'accepted') toast('Installing. Look for AmataShield on your home screen in about a minute.');
    else showSteps();
  } catch { showSteps(); }
});
