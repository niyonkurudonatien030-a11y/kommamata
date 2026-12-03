// "Continue with Google" (Google Identity Services). Shown only when the server has GOOGLE_CLIENT_ID.
// Google gives the browser a signed token; the server checks it with Google (backend/services/google_auth.py).
import { api } from './api.js';

export async function mountGoogle(onToken, text = 'continue_with') {
  let cfg;
  try { cfg = await api.get('/public/config'); } catch { return; }
  if (!cfg.google_client_id) return;
  const box = document.getElementById('googleBox');
  await new Promise((resolve, reject) => {
    const s = document.createElement('script');
    s.src = 'https://accounts.google.com/gsi/client'; s.async = true; s.onload = resolve; s.onerror = reject;
    document.head.appendChild(s);
  }).catch(() => null);
  if (!window.google || !window.google.accounts) return;
  window.google.accounts.id.initialize({ client_id: cfg.google_client_id, callback: (r) => onToken(r.credential), ux_mode: 'popup' });
  const lang = document.documentElement.lang === 'rw' ? 'rw' : 'en';
  window.google.accounts.id.renderButton(document.getElementById('googleBtn'), { theme: 'outline', size: 'large', text, shape: 'pill', width: 300, locale: lang });
  box.classList.remove('hidden');
}
