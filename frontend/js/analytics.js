// My analytics (version 1.5): what I sold and bought, money earned and paid, who I trade with most, recent deals.
// The chart is plain SVG (no library) so it works offline-light and inside the strict Content-Security-Policy.
import { api } from './api.js';
import { S } from './state.js';
import { ROLE_LABEL, STATUS, PAYSTATUS, fmtDay, html, icon, litres, pill, raw, rwf, setHtml } from './ui.js';

const PERIODS = [['30', '30 days'], ['90', '3 months'], ['365', '12 months'], ['all', 'All time']];
let period = '90';

export async function analyticsView(main) {
  const a = await api.get('/analytics?period=' + period);
  const head = html`<div class="row between"><h1>${icon('chart')} My analytics</h1>
      ${a.kind === 'trader' ? html`<a class="btn small ghost" href="/api/analytics/export.csv?period=${period}" download>Download CSV</a>` : ''}</div>
    <div class="chips">${PERIODS.map(([v, l]) => html`<button class="chip ${period === v ? 'on' : ''}" data-act="anPeriod" data-v="${v}">${l}</button>`)}</div>`;
  setHtml(main, html`${head}${a.kind === 'driver' ? driverBody(a) : traderBody(a)}
    <p class="muted small center mt12">Numbers come from your deal records and the payments both sides confirmed. AmataShield does not move money.</p>`);
}

export const actions = {
  anPeriod: (el) => { period = el.dataset.v; S.rerender(); },
};

// ---------- trader (farmer, buyer, collector, cooperative) ----------
function traderBody(a) {
  const m = a.money, sold = a.sold, bought = a.bought, o = a.outcomes;
  const sells = ['farmer', 'collector', 'coop_admin'].includes(S.user.role);
  const buys = ['buyer', 'collector', 'coop_admin'].includes(S.user.role);
  const money = html`<div class="grid2 wide">
      ${sells || m.earned_confirmed_rwf ? html`<div class="stat"><b>${rwf(m.earned_confirmed_rwf)}</b><span>Earned (payments confirmed)</span></div>
        <div class="stat gold"><b>${rwf(m.waiting_to_receive_rwf)}</b><span>Waiting to receive</span></div>` : ''}
      ${buys || m.paid_confirmed_rwf ? html`<div class="stat navy"><b>${rwf(m.paid_confirmed_rwf)}</b><span>Paid (confirmed)</span></div>
        <div class="stat red"><b>${rwf(m.still_to_pay_rwf)}</b><span>Still to pay</span></div>` : ''}</div>`;
  const side = (title, s, verb) => html`<div class="card flat an-side"><h3>${title}</h3>
      <div class="an-big">${litres(s.litres)}</div><div class="muted small">${s.deals} deal${s.deals === 1 ? '' : 's'} ${verb}</div>
      <div class="an-line"><span>Value</span><b>${rwf(s.value_rwf)}</b></div>
      <div class="an-line"><span>Average price</span><b>${s.avg_price_per_litre != null ? rwf(s.avg_price_per_litre) + ' / L' : '-'}</b></div></div>`;
  const sides = [sells || sold.deals ? side('Milk sold', sold, 'accepted by buyers') : '', buys || bought.deals ? side('Milk bought', bought, 'accepted by you') : ''].filter(Boolean);
  const finished = o.completed + o.disputed + o.ended_without_deal;
  return html`${money}
    <div class="${sides.length > 1 ? 'grid2' : ''} mt12">${sides}</div>
    <div class="card mt12"><h3>Value over time</h3>${chart(a.chart, [['sold_rwf', 'Sold', 'sold'], ['bought_rwf', 'Bought', 'bought']].filter(([k]) => a.chart.points.some((p) => p[k] > 0) || (k === 'sold_rwf' ? sells : buys)))}</div>
    <div class="card"><h3>How my deals ended</h3>
      <div class="an-outcomes">${[['completed', 'Completed', 'green'], ['in_progress', 'In progress', ''], ['waiting_confirmation', 'Waiting for confirmation', 'gold'], ['disputed', 'Disputed', 'red'], ['ended_without_deal', 'Expired, declined or cancelled', '']].map(([k, l, c]) => html`<div><b class="${c}">${o[k]}</b><span>${l}</span></div>`)}</div>
      ${a.completion_rate != null ? html`<p class="small mt8"><b>${Math.round(a.completion_rate * 100)}%</b> of my finished deals were completed (${o.completed} of ${finished}).</p>` : ''}
      ${a.quality.pickup_checks ? html`<p class="small"><b>${a.quality.within_terms} of ${a.quality.pickup_checks}</b> pickup lactometer checks on milk I sold were within the agreed terms.</p>` : ''}</div>
    ${partners(a.top_partners, (p) => html`${p.deals} deal${p.deals === 1 ? '' : 's'}${p.sold_to ? ` - sold to ${p.sold_to}` : ''}${p.bought_from ? ` - bought from ${p.bought_from}` : ''} - ${litres(p.litres)} - ${rwf(p.value_rwf)}`, 'People I trade with most', (p) => p.deals)}
    <div class="card"><div class="row between"><h3>Recent deals</h3><a href="#/deals">All deals</a></div>
      ${a.recent.length ? a.recent.map((t) => html`<a class="list-item" href="#/transaction/${t.id}"><div class="row between"><b>${t.my_side === 'seller' ? 'Sold to' : 'Bought from'} ${t.other_party}</b>${pill(STATUS[t.status])}</div>
        <div class="small">${litres(t.litres)} at ${rwf(t.price_per_litre)}/L = <b>${rwf(t.value_rwf)}</b></div>
        <div class="muted small">${t.id} - ${fmtDay(t.created_at)}${['ACCEPTED', 'COMPLETED'].includes(t.status) ? html` - payment ${pill(PAYSTATUS[t.payment_status])}` : ''}</div></a>`) : html`<div class="empty">No deals in this period.</div>`}</div>
    <details class="card small"><summary><b>How these numbers are counted</b></summary>
      <p class="mt8"><b>Sold / bought</b>: deals where the buyer accepted the delivery, with the accepted litres times the agreed price. A deal is dated on the day it was booked.</p>
      <p><b>Earned / paid</b>: payments the receiver confirmed (milk and transport), dated on the day of confirmation. <b>Waiting</b>: payments not confirmed yet.</p>
      <p>The period counts from today: ${a.since ? 'since ' + fmtDay(a.since) : 'all your deals'}.</p></details>`;
}

// ---------- driver ----------
function driverBody(a) {
  const m = a.money, j = a.jobs;
  return html`<div class="grid2 wide">
      <div class="stat"><b>${rwf(m.earned_transport_rwf)}</b><span>Wages earned (confirmed)</span></div>
      <div class="stat gold"><b>${rwf(m.waiting_to_receive_rwf)}</b><span>Waiting to receive</span></div>
      <div class="stat navy"><b>${j.completed} / ${j.taken}</b><span>Jobs completed / taken</span></div>
      <div class="stat"><b>${litres(j.litres_carried)}</b><span>Milk carried</span></div></div>
    <div class="card mt12"><h3>Wages over time</h3>${chart(a.chart, [['earned_rwf', 'Wages confirmed', 'sold']], 'No wages confirmed in this period yet. Wages count when the person who hired you confirms the payment.')}</div>
    ${partners(a.top_partners, (p) => html`${p.jobs} job${p.jobs === 1 ? '' : 's'} - ${rwf(p.wages_rwf)} agreed`, 'Customers who hire me most', (p) => p.jobs)}
    <div class="card"><h3>Recent jobs</h3>${a.recent.length ? a.recent.map((r) => html`<a class="list-item" href="#/transaction/${r.id}"><div class="row between"><b>${r.customer}</b>${pill([r.status, r.status === 'COMPLETED' ? 'green' : ''])}</div>
      <div class="small">${r.from || 'pickup'} to ${r.to || 'the buyer'} - ${litres(r.litres)} - <b>${rwf(r.wage_rwf)}</b></div><div class="muted small">${fmtDay(r.created_at)}</div></a>`) : html`<div class="empty">No jobs in this period.</div>`}</div>`;
}

function partners(list, line, title, weight) {
  if (!list.length) return html`<div class="card"><h3>${title}</h3><div class="empty small">Nobody yet in this period.</div></div>`;
  const max = Math.max(...list.map(weight));
  return html`<div class="card"><h3>${title}</h3>${list.map((p, i) => html`<a class="list-item an-partner" href="#/user/${p.public_id}">
      <div class="row between"><b>${i + 1}. ${p.name}</b>${p.role ? html`<span class="muted small">${ROLE_LABEL[p.role] || p.role}</span>` : ''}</div>
      <svg class="an-meter" viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true"><rect class="track" width="100" height="6" rx="3"/><rect class="fill" width="${Math.max(4, Math.round(100 * weight(p) / max))}" height="6" rx="3"/></svg>
      <div class="small muted">${line(p)}</div></a>`)}</div>`;
}

// ---------- bar chart (SVG) ----------
function chart(c, series, empty = 'No accepted deals or confirmed payments in this period yet.') {
  const pts = c.points;
  const total = pts.reduce((s, p) => s + series.reduce((t, [k]) => t + (p[k] || 0), 0), 0);
  if (!total) return html`<div class="empty small">${empty}</div>`;
  const W = 320, H = 150, L = 4, B = 22, T = 14;
  const max = Math.max(...pts.flatMap((p) => series.map(([k]) => p[k] || 0)));
  const slot = (W - L) / pts.length, n = series.length;
  const bw = Math.max(2, Math.min(18, (slot - 3) / n));
  const y = (v) => H - B - (v / max) * (H - B - T);
  const every = Math.ceil(pts.length / 6);
  const bars = pts.map((p, i) => series.map(([k, label, cls], s) => {
    const v = p[k] || 0;
    if (!v) return '';
    const x = L + i * slot + (slot - n * bw - (n - 1)) / 2 + s * (bw + 1);
    return `<rect class="bar-${cls}" x="${x.toFixed(1)}" y="${y(v).toFixed(1)}" width="${bw.toFixed(1)}" height="${(H - B - y(v)).toFixed(1)}" rx="2"><title>${esc(p.label)}: ${esc(label)} ${Number(v).toLocaleString('en-US')} RWF</title></rect>`;
  }).join('')).join('');
  const anchor = (i) => (i === 0 ? 'start' : i === pts.length - 1 ? 'end' : 'middle');
  const lx = (i) => (i === 0 ? L : i === pts.length - 1 ? W : L + i * slot + slot / 2);
  const labels = pts.map((p, i) => (i % every === 0 || i === pts.length - 1 ? `<text x="${lx(i).toFixed(1)}" y="${H - 6}" text-anchor="${anchor(i)}">${esc(p.label)}</text>` : '')).join('');
  const svg = `<svg class="an-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Bar chart of value per ${c.bucket}">
    <line class="grid" x1="${L}" x2="${W}" y1="${y(max)}" y2="${y(max)}"/><line class="grid" x1="${L}" x2="${W}" y1="${y(max / 2)}" y2="${y(max / 2)}"/>
    <line class="axis" x1="${L}" x2="${W}" y1="${H - B}" y2="${H - B}"/>${bars}${labels}
    <text class="max" x="${W}" y="${y(max) - 3}" text-anchor="end">${esc(short(max))}</text></svg>`;
  return html`${series.length > 1 ? html`<div class="an-legend">${series.map(([, label, cls]) => html`<span><i class="key-${cls}"></i>${label}</span>`)}</div>` : ''}
    ${raw(svg)}<p class="hint">One bar per ${c.bucket}. Tap a bar to see its value.</p>
    <details class="small"><summary>Show as a table</summary><table class="an-table"><thead><tr><th>${c.bucket === 'month' ? 'Month' : c.bucket === 'week' ? 'Week of' : 'Day'}</th>${series.map(([, label]) => html`<th>${label}</th>`)}</tr></thead>
      <tbody>${pts.filter((p) => series.some(([k]) => p[k])).map((p) => html`<tr><td>${p.label}</td>${series.map(([k]) => html`<td>${rwf(p[k] || 0)}</td>`)}</tr>`)}</tbody></table></details>`;
}

const short = (v) => (v >= 1e6 ? (v / 1e6).toFixed(1) + 'M' : v >= 1e3 ? Math.round(v / 1e3) + 'k' : String(v)) + ' RWF';
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
