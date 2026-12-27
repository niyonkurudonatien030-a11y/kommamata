// Community corner "Inka" (1.6): the post card shared by the app (logged in) and the public pages.
import { html, icon, fmtDate, ROLE_LABEL } from './ui.js';

export const KINDS = [
  ['feeling', 'How I feel'], ['cow_photo', 'My cow'], ['amazina', "Amazina y'inka"],
  ['ibyivugo', "Ibyivugo by'amahomvu"], ['saying', 'Sayings and proverbs'], ['vocabulary', 'Milk and cow words'],
];
export const KIND_LABEL = Object.fromEntries(KINDS);
export const KIND_HINT = {
  feeling: 'Share how your day, your farm or your work is going.',
  cow_photo: 'A photo of your cow. Add her name and a few words.',
  amazina: "The praise names of a cow and the verses that honour her.",
  ibyivugo: "Herders' praise poems: who you are and the cows you keep.",
  saying: 'Sayings and proverbs about cows and milk, with their meaning.',
  vocabulary: 'Words for cows, milk and dairy work, and what they mean.',
};

export function postCard(p, { publicView = false, staff = false } = {}) {
  const who = html`<b>${p.author.name}</b>${p.author.verified ? html` <span class="pill green">Verified</span>` : ''}
    <div class="muted small">${ROLE_LABEL[p.author.role] || p.author.role}${p.author.district ? ' - ' + p.author.district : ''} - ${fmtDate(p.created_at)}</div>`;
  return html`<article class="card post" data-post="${p.id}">
    <div class="row between post-head"><div>${publicView || !p.author.id ? who : html`<a href="#/user/${p.author.id}" class="plain">${who}</a>`}</div>
      <span class="pill kind-${p.kind}">${KIND_LABEL[p.kind] || p.kind}</span></div>
    ${p.title ? html`<h3 class="post-title">${p.title}</h3>` : ''}
    ${p.has_photo ? html`<img class="post-photo" src="/api/posts/${p.id}/photo" alt="${p.title || KIND_LABEL[p.kind]}" loading="lazy">` : ''}
    ${p.body ? html`<p class="post-body">${p.body}</p>` : ''}
    <div class="row post-actions">
      <button class="btn small ${p.liked ? 'gold' : 'ghost'}" data-act="${publicView ? 'joinPrompt' : 'likePost'}" data-id="${p.id}" aria-label="Like">${icon('heart', 'sm')} <span data-likes>${p.likes}</span></button>
      ${publicView ? html`<button class="btn small ghost" data-act="joinPrompt">${icon('chat', 'sm')} ${p.comments} <span>comments</span></button>` : html`<a class="btn small ghost" href="#/community/${p.id}">${icon('chat', 'sm')} ${p.comments} <span>comments</span></a>`}
      ${publicView ? html`<button class="btn small ghost" data-act="joinPrompt">${icon('chat', 'sm')} Share yours</button>` : ''}
      ${!publicView && p.mine ? html`<button class="btn small ghost" data-act="deletePost" data-id="${p.id}">${icon('trash', 'sm')} Delete</button>` : ''}
      ${!publicView && !p.mine && !staff ? html`<button class="btn small ghost" data-act="reportPost" data-id="${p.id}">${icon('flag', 'sm')} Report</button>` : ''}
      ${staff ? html`<button class="btn small danger" data-act="hidePost" data-id="${p.id}">Hide post</button>` : ''}
    </div></article>`;
}

export const tipCard = (t) => (t ? html`<div class="card tip-card"><div class="row">${icon('bulb')} <b>Did you know?</b></div>
  <p class="small">${t.text}</p>${t.link ? html`<a class="small" href="${t.link.startsWith('#') ? '/app.html' + t.link : t.link}">Learn more</a>` : ''}</div>` : '');

// Pop-up for visitors without an account: shown after every two posts they scroll past, and when they try to like,
// post or book. It can always be closed ("Later").
export function joinSheet(reason) {
  if (document.querySelector('.overlay.join')) return;
  const overlay = document.createElement('div');
  overlay.className = 'overlay join';
  overlay.innerHTML = html`<div class="sheet center" role="dialog" aria-label="Join AmataShield">
    <img src="/assets/logo.svg" alt="AmataShield" width="170">
    <h2>${reason || 'Enjoying the Inka corner?'}</h2>
    <p>Create a free account to share your cow photos, amazina y'inka and ibyivugo, like posts, and buy or sell milk with a clear record.</p>
    <a class="btn gold block" href="/register.html">Create a free account</a>
    <a class="btn ghost block mt8" href="/login.html">I already have an account: log in</a>
    <button class="btn plain block mt8" type="button" data-close>Later</button></div>`.toString();
  document.body.appendChild(overlay);
  overlay.addEventListener('click', (e) => { if (e.target === overlay || e.target.dataset.close !== undefined) overlay.remove(); });
}

// Call after drawing posts for a visitor: when they have scrolled PAST every 2nd post (it leaves the top of the
// screen after being seen), the join pop-up opens, once per pair of posts.
export function watchForJoin(root) {
  if (!('IntersectionObserver' in window)) return;
  const seen = new Set(), done = new Set();
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (e.isIntersecting) { seen.add(e.target); continue; }
      if (seen.has(e.target) && !done.has(e.target) && e.boundingClientRect.top < 0) {
        done.add(e.target);
        io.unobserve(e.target);
        joinSheet();
      }
    }
  }, { threshold: 0 });
  root.querySelectorAll('[data-post]').forEach((el, i) => { if (i % 2 === 1) io.observe(el); });
}
