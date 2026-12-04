// Public community page (1.6): visitors read the Inka corner; a join pop-up appears after every two posts.
import { html, setHtml } from './ui.js';
import { getLang } from './prefs.js';
import { KINDS, postCard, tipCard, joinSheet, watchForJoin } from './postcard.js';

const root = document.getElementById('feed');
const st = { kind: '', posts: [], next: null, tip: null };

async function load(more = false) {
  const q = new URLSearchParams({ lang: getLang() });
  if (st.kind) q.set('kind', st.kind);
  if (more && st.next) q.set('before', st.next);
  const d = await (await fetch('/api/public/posts?' + q)).json();
  st.posts = more ? st.posts.concat(d.posts) : d.posts;
  st.next = d.next; st.tip = d.tip;
}

function draw() {
  setHtml(root, html`${tipCard(st.tip)}
    <div class="chips"><button class="chip ${st.kind === '' ? 'on' : ''}" data-kind="">All</button>${KINDS.map(([v, l]) => html`<button class="chip ${st.kind === v ? 'on' : ''}" data-kind="${v}">${l}</button>`)}</div>
    ${st.posts.length ? st.posts.map((p) => postCard(p, { publicView: true })) : html`<div class="card empty">No posts here yet. Create an account and be the first to share.</div>`}
    ${st.next ? html`<button class="btn ghost block" data-more>Show more</button>` : ''}`);
  watchForJoin(root);
}

root.addEventListener('click', async (e) => {
  const chip = e.target.closest('[data-kind]');
  if (chip) { st.kind = chip.dataset.kind; await load(); draw(); return; }
  if (e.target.closest('[data-more]')) { await load(true); draw(); return; }
  if (e.target.closest('[data-act="joinPrompt"]')) joinSheet('Join to like and share');
});

load().then(draw).catch(() => setHtml(root, html`<div class="card empty">The community could not load. Check your internet and try again.</div>`));
