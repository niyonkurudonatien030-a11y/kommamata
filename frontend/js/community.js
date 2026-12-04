// App screen for the community corner "Inka" (1.6): read, post, like, report; staff can hide posts.
import { api } from './api.js';
import { S } from './state.js';
import { formSheet, confirmSheet, html, icon, setHtml, toast } from './ui.js';
import { KINDS, postCard, tipCard } from './postcard.js';

const st = { kind: '', posts: [], next: null, tip: null };
let mainEl = null;
const isStaff = () => S.user && S.user.role === 'admin';

function draw() {
  setHtml(mainEl, html`<h1>${icon('cow')} Inka corner</h1>
    <p class="muted small">Share how you feel, photos of your cows, amazina y'inka, ibyivugo, sayings and milk words. Everyone can see posts here, also people without an account.</p>
    ${!isStaff() ? html`<button class="btn gold block" data-act="newPost">${icon('plus', 'sm')} Share something</button>` : ''}
    ${tipCard(st.tip)}
    <div class="chips"><button class="chip ${st.kind === '' ? 'on' : ''}" data-act="postKind" data-v="">All</button>${KINDS.map(([v, l]) => html`<button class="chip ${st.kind === v ? 'on' : ''}" data-act="postKind" data-v="${v}">${l}</button>`)}</div>
    ${st.posts.length ? st.posts.map((p) => postCard(p, { staff: isStaff() })) : html`<div class="card empty">No posts here yet. Be the first to share.</div>`}
    ${st.next ? html`<button class="btn ghost block" data-act="morePosts">Show more</button>` : ''}`);
}

async function load(more = false) {
  const q = new URLSearchParams();
  if (st.kind) q.set('kind', st.kind);
  if (more && st.next) q.set('before', st.next);
  const d = await api.get('/posts' + (q.toString() ? '?' + q : ''));
  st.posts = more ? st.posts.concat(d.posts) : d.posts;
  st.next = d.next; st.tip = d.tip;
}

export async function communityView(main, pid) {
  mainEl = main;
  if (pid) {
    const p = await api.get('/posts/' + pid);
    setHtml(main, html`<a href="#/community" class="small">&larr; Inka corner</a>${postCard(p, { staff: isStaff() })}`);
    return;
  }
  await load();
  draw();
}

function openComposer() {
  formSheet({
    title: 'Share with the community', submitLabel: 'Post',
    intro: 'Everyone can see your post, also people without an account (they see your first name, role and district). Do not post ID cards, phone numbers, money details or other people without their permission.',
    fields: [
      { name: 'kind', label: 'What are you sharing?', type: 'select', required: true, value: st.kind || 'feeling', options: KINDS.map(([value, label]) => ({ value, label })), hint: 'Choose the type that fits best.' },
      { name: 'title', label: 'Title (optional)', maxlength: 80, placeholder: "e.g. Rugira, my best cow" },
      { name: 'body', label: 'Your words', type: 'textarea', maxlength: 2000, placeholder: 'Write in Kinyarwanda, English or French' },
      { name: 'photo', label: 'Photo (optional; required for "My cow")', type: 'photo' },
    ],
    onSubmit: async (v) => {
      if (v.kind === 'cow_photo' && !v.photo) throw new Error('Add the photo of your cow');
      if (v.kind !== 'cow_photo' && !(v.body || '').trim()) throw new Error('Write a few words');
      const fd = new FormData();
      fd.append('kind', v.kind); if (v.title) fd.append('title', v.title); fd.append('body', v.body || '');
      if (v.photo) fd.append('photo', v.photo);
      await api.upload('/posts', fd);
      toast('Posted. Thank you for sharing!');
      st.kind = ''; await load(); draw();
    },
  });
}

export const actions = {
  newPost: () => openComposer(),
  postKind: async (el) => { st.kind = el.dataset.v; await load(); draw(); },
  morePosts: async () => { await load(true); draw(); },
  likePost: async (el) => {
    const r = await api.post(`/posts/${el.dataset.id}/like`, {});
    el.querySelector('[data-likes]').textContent = r.likes;
    el.classList.toggle('gold', r.liked); el.classList.toggle('ghost', !r.liked);
  },
  deletePost: (el) => confirmSheet('Delete this post?', 'It disappears for everyone. This cannot be undone.', 'Delete', async () => {
    await api.del('/posts/' + el.dataset.id); toast('Deleted'); el.closest('[data-post]').remove();
  }, true),
  reportPost: (el) => formSheet({
    title: 'Report this post', submitLabel: 'Send report',
    intro: 'Tell us what is wrong. We confirm every report within 72 hours and look at scams and threats first.',
    fields: [
      { name: 'category', label: 'Reason', type: 'select', required: true, options: [
        { value: 'harassment', label: 'Insults, threats or harassment' }, { value: 'scam', label: 'Scam or fraud' },
        { value: 'fake_user', label: 'Pretends to be someone else' }, { value: 'other', label: 'Something else (false news, private data, indecent)' }] },
      { name: 'description', label: 'What happened?', type: 'textarea', required: true, maxlength: 1000 },
    ],
    onSubmit: async (v) => { const r = await api.post(`/posts/${el.dataset.id}/report`, v); toast(r.message); },
  }),
  hidePost: (el) => formSheet({
    title: 'Hide this post', submitLabel: 'Hide', danger: true,
    intro: 'The post disappears for everyone and the author is told the reason. This is recorded in the audit history.',
    fields: [{ name: 'reason', label: 'Reason (shown to the author)', type: 'textarea', required: true, maxlength: 300 }],
    onSubmit: async (v) => { await api.post(`/posts/${el.dataset.id}/hide`, v); toast('Post hidden'); el.closest('[data-post]').remove(); },
  }),
};
