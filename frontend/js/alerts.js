// Alerts on this phone: a loud sound and a phone notification when something new happens (a booking, a payment,
// a dispute...). While AmataShield is open it asks the server every 20 seconds; since 1.7 the phone's own push service also
// brings alerts when AmataShield is closed. The browser asks the user's
// permission first; the sound only starts after the user has tapped a button once (browsers require that).
// Emails cover the time when the site is closed (see backend/services/mailer.py).
import { api } from './api.js';
import { html, setHtml } from './ui.js';

const LS_SOUND = 'as_alert_sound', LS_LAST = 'as_last_notif', LS_DISMISS = 'as_alert_banner_off';
const POLL_MS = 20000;
const get = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const put = (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } };

export const supported = () => 'Notification' in window && 'serviceWorker' in navigator;
export const permission = () => (supported() ? Notification.permission : 'unsupported');   // default | granted | denied | unsupported
export const soundOn = () => get(LS_SOUND) !== '0';
export function setSound(on) { put(LS_SOUND, on ? '1' : '0'); }

let audio = null, reg = null, timer = null;

export function playAlert(force = false) {
  if (!force && !soundOn()) return;
  try {
    audio = audio || new Audio('/assets/alert.wav');
    audio.volume = 1.0;
    audio.currentTime = 0;
    const p = audio.play();
    if (p && p.catch) p.catch(() => { /* the browser blocks sound until the user taps something */ });
  } catch { /* no audio support */ }
  if (navigator.vibrate) navigator.vibrate([400, 150, 400, 150, 400]);
}

async function registration() {
  if (reg || !('serviceWorker' in navigator)) return reg;
  try { reg = await navigator.serviceWorker.register('/sw.js', { scope: '/' }); } catch { reg = null; }
  return reg;
}

// Called from a button tap: asks the permission and plays the sound once (this also unlocks sound on iPhone/Android).
export async function enableAlerts() {
  playAlert(true);
  setSound(true);
  if (!supported()) return 'unsupported';
  const result = await Notification.requestPermission();
  if (result === 'granted') {
    const r = await registration();
    await phoneOn();
    show(r, { id: 0, message: 'Alerts are on. You will hear this sound when something new happens.', link: '#/notifications' });
  }
  return result;
}

// ---- alerts when AmataShield is closed (Web Push). The phone keeps its key; the push service sees no words. ----
const plain = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const bytes = (s) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
export async function phoneOn() {
  try {
    await registration();
    const r = await navigator.serviceWorker.ready;
    if (!r.pushManager) return false;
    const { key } = await api.post('/push/key');
    let sub = await r.pushManager.getSubscription();
    if (sub && sub.options.applicationServerKey && plain(sub.options.applicationServerKey) !== key) { await sub.unsubscribe(); sub = null; }   // the server's database was new
    sub = sub || await r.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(key) });
    await api.post('/push/on', { endpoint: sub.endpoint, p256dh: plain(sub.getKey('p256dh')), auth: plain(sub.getKey('auth')) });
    return true;
  } catch { return false; }      // no push service on this browser: alerts still work while the site is open
}
export async function phoneOff() {
  try {
    const r = await navigator.serviceWorker.getRegistration('/');
    const sub = r && r.pushManager && await r.pushManager.getSubscription();
    if (sub) { await api.post('/push/off', { endpoint: sub.endpoint }); await sub.unsubscribe(); }
  } catch { /* logging out must always work */ }
}

function show(r, n) {
  if (permission() !== 'granted') return;
  const opts = { body: n.message, icon: '/assets/icon_192.png', badge: '/assets/icon_192.png', tag: 'as-' + n.id,
    renotify: true, vibrate: [400, 150, 400], data: { url: '/app.html' + (n.link || '#/notifications') } };
  try {
    if (r && r.showNotification) r.showNotification('AmataShield', opts);
    else new Notification('AmataShield', opts);       // desktop browsers without a service worker
  } catch { /* some browsers only allow notifications from a service worker */ }
}

// Polls for new notifications. The first answer only sets the starting point (no sound for old notifications).
export function startAlerts(setBell) {
  if (timer) return;
  if (permission() === 'granted') phoneOn();
  const stored = get(LS_LAST);
  let last = stored === null ? null : Number(stored);
  const tick = async () => {
    try {
      const d = await api.get('/notifications/poll' + (last === null ? '' : '?after=' + last));
      setBell(d.unread);
      if (last !== null && d.new.length) {
        playAlert();
        const r = await registration();
        d.new.slice(0, 3).reverse().forEach((n) => show(r, n));
      }
      if (last === null || d.latest_id > last) { last = d.latest_id; put(LS_LAST, String(last)); }
    } catch { /* offline or logged out: try again later */ }
  };
  tick();
  timer = setInterval(tick, POLL_MS);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) tick(); });
}

// Banner asking for permission (shown until the user decides).
export function drawBanner(el) {
  if (!el) return;
  const p = permission();
  if (p !== 'default' || get(LS_DISMISS)) { el.innerHTML = ''; return; }
  setHtml(el, html`<div class="alert-banner" role="region" aria-label="Alerts">
    <div class="alert-banner-text"><b>Turn on alerts</b><span>Hear a loud sound and get a phone notification when a buyer books your milk, a deal changes or a payment is reported.</span></div>
    <div class="btn-row"><button class="btn small gold" data-act="alertsOn">Turn on alerts</button><button class="btn small ghost" data-act="alertsLater">Not now</button></div></div>`);
}

export function dismissBanner(el) { put(LS_DISMISS, '1'); if (el) el.innerHTML = ''; }

export const STATUS_TEXT = {
  granted: ['On', 'green'], denied: ['Blocked in the browser', 'red'], default: ['Not turned on yet', 'gold'], unsupported: ['Not supported by this browser', ''],
};
