// Shared start-up for the simple pages (landing, legal): theme, language, footer year.
import { initPrefs } from './prefs.js';
import { mountChat } from './chat.js';

initPrefs();
document.querySelectorAll('[data-year]').forEach((el) => { el.textContent = new Date().getFullYear(); });
if (document.querySelector('[data-chat-fab]')) mountChat();
// Contact details for the legal pages come from the server settings (CONTACT_EMAIL / CONTACT_PHONE on Render).
fetch('/api/public/config').then((r) => r.json()).then((c) => {
  document.querySelectorAll('[data-contact]').forEach((el) => {
    const parts = [c.contact_email, c.contact_phone, c.support_whatsapp && `WhatsApp ${c.support_whatsapp}`].filter(Boolean);
    if (parts.length) el.textContent = parts.join(' | ');
  });
}).catch(() => {});

// Business and legal details the owner fills in the staff console (Console > Business and legal details).
//   <span data-site="dpo_email"></span>         shows the value, or "not yet published" while it is empty
//   <span data-site-show="ncsa_certificate">     is shown only when that value is filled in
//   <span data-site-hide="ncsa_certificate">     is shown only while that value is empty
// Values are inserted as text, never as HTML.
const NOT_YET = { en: 'not yet published', rw: 'ntibiratangazwa' };
fetch('/api/public/site-info').then((r) => r.json()).then((info) => {
  document.querySelectorAll('[data-site]').forEach((el) => {
    const v = (info[el.dataset.site] || '').trim();
    el.textContent = v || (el.dataset.empty || NOT_YET[el.closest('[lang="rw"]') ? 'rw' : 'en']);
    el.classList.toggle('site-empty', !v);
  });
  document.querySelectorAll('[data-site-show]').forEach((el) => { el.hidden = !(info[el.dataset.siteShow] || '').trim(); });
  document.querySelectorAll('[data-site-hide]').forEach((el) => { el.hidden = !!(info[el.dataset.siteHide] || '').trim(); });
}).catch(() => {});
