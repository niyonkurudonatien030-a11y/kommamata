// Deal chat (version 1.5): one conversation for the seller, the buyer and the driver of a deal.
// New messages are fetched every 5 seconds while the chat is open (only messages newer than the last one seen).
import { api } from './api.js';
import { S } from './state.js';
import { fmtDate, html, icon, setHtml, toast } from './ui.js';

const ROLE = { seller: 'Seller', buyer: 'Buyer', driver: 'Driver', carrier: 'Carrier' };
const POLL_MS = 5000;

export async function chatTab(tx) {
  return html`<div class="card"><h3>${icon('chat')} Deal chat</h3>
      <p class="small muted" id="chatPeople">Loading the conversation...</p>
      <div class="deal-chat">
        <div class="deal-log" id="dealLog" aria-live="polite" aria-label="Messages" data-no-translate></div>
        <form class="deal-form hidden" id="dealForm" autocomplete="off">
          <label class="sr-only" for="dealMsg">Message</label>
          <textarea id="dealMsg" name="body" rows="1" maxlength="1000" placeholder="Message everyone in this deal..."></textarea>
          <button class="btn small" type="submit">Send</button>
        </form>
        <p class="notice info small hidden" id="dealClosed"></p>
      </div>
      <p class="hint">Messages are part of the deal record: they cannot be edited or deleted, and AmataShield staff can read them when they review this deal, for example in a dispute. Never send passwords, PINs or codes.</p></div>`;
}

const day = (s) => new Date(s).toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short' });
const time = (s) => new Date(s).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });

function bubble(m, prev) {
  const newDay = !prev || day(prev.created_at) !== day(m.created_at);
  const sameSender = prev && !newDay && prev.sender_public_id === m.sender_public_id;
  return html`${newDay ? html`<div class="day-sep"><span>${day(m.created_at)}</span></div>` : ''}
    <div class="dmsg ${m.mine ? 'mine' : ''} role-${m.sender_role}" data-id="${m.id}">
      ${!m.mine && !sameSender ? html`<div class="who">${m.sender_name} <span>${ROLE[m.sender_role]}</span></div>` : ''}
      <div class="txt">${m.body}</div><div class="at" title="${fmtDate(m.created_at)}">${time(m.created_at)}</div></div>`;
}

export function startChat(tx) {
  const log = document.getElementById('dealLog');
  const form = document.getElementById('dealForm');
  const people = document.getElementById('chatPeople');
  const closed = document.getElementById('dealClosed');
  const box = form.querySelector('textarea');
  let last = null, lastId = 0, busy = false;

  function append(list) {
    if (!list.length) return;
    const nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 80 || lastId === 0;
    const frag = document.createElement('div');
    setHtml(frag, html`${list.filter((m) => m.id > lastId).map((m) => { const b = bubble(m, last); last = m; return b; })}`);
    while (frag.firstChild) log.appendChild(frag.firstChild);
    lastId = Math.max(lastId, ...list.map((m) => m.id));
    if (nearBottom) log.scrollTop = log.scrollHeight;
  }

  async function load() {
    if (busy || !document.body.contains(log)) return;
    busy = true;
    try {
      const d = await api.get(`/transactions/${tx.id}/messages?after=${lastId}`);
      if (lastId === 0) {
        setHtml(people, html`In this chat: ${d.participants.map((p, i) => html`${i ? ', ' : ''}<b>${p.me ? 'You' : p.name}</b> (${ROLE[p.role]})`)}.${d.read_only_staff ? ' You are reading as staff: you cannot write here.' : ''}`);
        if (!d.messages.length) setHtml(log, html`<div class="empty small" id="noMsg">No messages yet. Agree on the pickup time, the place or the road here, so it stays with the deal.</div>`);
      }
      if (d.messages.length) { const e = document.getElementById('noMsg'); if (e) e.remove(); }
      append(d.messages);
      form.classList.toggle('hidden', !d.can_post);
      closed.classList.toggle('hidden', d.can_post || !d.closed_reason || d.read_only_staff);
      closed.textContent = d.closed_reason || '';
    } catch (e) { /* offline for a moment: the next poll tries again */ }
    busy = false;
  }

  box.addEventListener('input', () => { box.style.height = 'auto'; box.style.height = Math.min(box.scrollHeight, 140) + 'px'; });
  box.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && window.matchMedia('(pointer: fine)').matches) { e.preventDefault(); form.requestSubmit(); } });
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = box.value.trim();
    if (!body) return;
    const btn = form.querySelector('button');
    btn.disabled = true;
    try {
      const m = await api.post(`/transactions/${tx.id}/messages`, { body });
      box.value = ''; box.style.height = 'auto';
      const e2 = document.getElementById('noMsg'); if (e2) e2.remove();
      append([m]);
      log.scrollTop = log.scrollHeight;
    } catch (err) { toast(err.message, true); }
    btn.disabled = false;
    box.focus();
  });

  load();
  S.timers.push(setInterval(load, POLL_MS));     // cleared automatically when the page changes
}
