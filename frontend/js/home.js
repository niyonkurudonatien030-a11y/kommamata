// Homepage (1.6): hot deals, what buyers are looking for, live numbers, tip of the day and community highlights.
// Visitors see no names, phones or exact places in deals: only district, role, Verified badge, litres and price.
import { html, icon, setHtml, rwf, litres, ROLE_LABEL } from './ui.js';
import { getLang } from './prefs.js';
import { postCard, tipCard, joinSheet, watchForJoin } from './postcard.js';

const box = (sel) => document.querySelector(sel);
const range = (d) => (d.min_lactometer && d.max_lactometer ? `Lactometer ${d.min_lactometer} - ${d.max_lactometer}` : '');

const dealCard = (d) => html`<div class="card deal-card"><div class="row between"><b class="big">${litres(d.litres)}</b><b class="price">${rwf(d.price_per_litre)}/L</b></div>
  <div class="small">${ROLE_LABEL[d.role] || d.role} in <b>${d.district || 'Rwanda'}</b>${d.verified ? html` <span class="pill green">Verified</span>` : ''}</div>
  ${range(d) ? html`<div class="small muted">${range(d)}${d.max_temperature_c ? ` - max ${d.max_temperature_c} °C` : ''}</div>` : ''}
  <button class="btn gold small block mt8" data-join="${d.type === 'SELL' ? 'Create an account to book this milk' : 'Create an account to offer your milk'}">${d.type === 'SELL' ? 'Book this milk' : 'I can supply'}</button></div>`;

async function main() {
  const d = await (await fetch('/api/public/home?lang=' + getLang())).json();
  const s = d.stats;
  setHtml(box('[data-home-stats]'), html`<div class="stat"><b>${s.open_offers}</b><span>Milk offers open now</span></div>
    <div class="stat gold"><b>${litres(s.litres_available)}</b><span>Litres available</span></div>
    <div class="stat navy"><b>${s.lowest_price ? rwf(s.lowest_price) : '-'}</b><span>Lowest price per litre</span></div>
    <div class="stat"><b>${s.completed_deals}</b><span>Deals completed</span></div>`);
  setHtml(box('[data-home-deals]'), d.hot_deals.length ? html`${d.hot_deals.map(dealCard)}` : html`<div class="card empty">No milk offers right now. Farmers post every morning: create an account to be told first.</div>`);
  setHtml(box('[data-home-buys]'), d.buy_requests.length ? html`${d.buy_requests.map(dealCard)}` : html`<div class="card empty">No buy requests right now.</div>`);
  setHtml(box('[data-home-tip]'), tipCard(d.tip));
  const posts = box('[data-home-posts]');
  setHtml(posts, d.posts.length ? html`${d.posts.map((p) => postCard(p, { publicView: true }))}` : html`<div class="card empty">Be the first to share a photo of your cow.</div>`);
  watchForJoin(posts);
}

document.addEventListener('click', (e) => {
  const j = e.target.closest('[data-join]');
  if (j) { joinSheet(j.dataset.join); return; }
  if (e.target.closest('[data-act="joinPrompt"]')) joinSheet('Join to like and share');
});

main().catch(() => {
  const b = box('[data-home-deals]');
  if (b) setHtml(b, html`<div class="card empty">Offers could not load. Check your internet and refresh.</div>`);
});
