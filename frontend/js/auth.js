// Login, registration and the "account not active" + appeal screen.
import { api, apiConfig } from './api.js';
import { initPrefs } from './prefs.js';
import { DISTRICTS, esc } from './ui.js';
import { mountGoogle } from './google.js';

initPrefs();
apiConfig.redirectOn401 = false;   // a 401 on the login page just means "wrong password"
const $ = (id) => document.getElementById(id);
const show = (msg, id = 'err') => { const e = $(id); e.textContent = msg; e.classList.toggle('hidden', !msg); };

// If someone is already logged in, skip straight to the app.
api.get('/auth/me').then(() => { location.href = '/app.html'; }).catch(() => {});

const login = $('login');
if (login) {
  if (new URLSearchParams(location.search).get('reset')) { $('ok').textContent = 'Password changed. Log in with your new password.'; $('ok').classList.remove('hidden'); }
  let creds = null;
  login.addEventListener('submit', async (e) => {
    e.preventDefault(); show('');
    creds = { login: login.phone.value.trim(), phone: login.phone.value.trim(), password: login.password.value };
    try {
      const r = await api.post('/auth/login', creds);
      if (r.note) sessionStorage.setItem('as_note', r.note);
      location.href = '/app.html';
    } catch (err) {
      if (err.code === 'STAFF_LOGIN') { location.href = '/staff.html'; return; }
      if (err.code === 'ACCOUNT_SUSPENDED' || err.code === 'ACCOUNT_BANNED') {
        $('loginCard').classList.add('hidden'); $('blocked').classList.remove('hidden');
        $('blockedMsg').textContent = err.message;
        if (err.data && err.data.document) $('docLink').href = err.data.document;
        if (err.data && err.data.appeal_open) { $('appeal').classList.add('hidden'); show('Your appeal is waiting for review.', 'appealDone'); }
        return;
      }
      show(err.message);
    }
  });
  mountGoogle(async (credential) => {
    show('', 'gerr');
    try {
      const r = await api.post('/auth/google', { credential });
      if (r.need_registration) { location.href = '/register.html?google=1'; return; }
      if (r.note) sessionStorage.setItem('as_note', r.note);
      location.href = '/app.html';
    } catch (err) {
      if (err.code === 'ACCOUNT_SUSPENDED' || err.code === 'ACCOUNT_BANNED') { show(err.message, 'gerr'); return; }
      show(err.message, 'gerr');
    }
  }, 'signin_with');
  const openContact = (e) => { e.preventDefault(); $('loginCard').classList.add('hidden'); $('blocked').classList.add('hidden'); $('contactCard').classList.remove('hidden'); if (creds && creds.phone && !creds.phone.includes('@')) $('c_phone').value = creds.phone; };
  document.querySelectorAll('[data-contact]').forEach((b) => b.addEventListener('click', openContact));
  $('contactBack').addEventListener('click', () => { $('contactCard').classList.add('hidden'); $('loginCard').classList.remove('hidden'); });
  $('contact').addEventListener('submit', async (e) => {
    e.preventDefault(); show('', 'contactErr');
    try {
      const r = await api.post('/public/contact', { kind: $('c_kind').value, full_name: $('c_name').value, phone: $('c_phone').value, message: $('c_msg').value, website: $('c_website').value });
      $('contact').classList.add('hidden'); show(r.message, 'contactDone');
    } catch (err) { show(err.message, 'contactErr'); }
  });
  $('backLogin').addEventListener('click', () => { $('blocked').classList.add('hidden'); $('loginCard').classList.remove('hidden'); });
  $('appeal').addEventListener('submit', async (e) => {
    e.preventDefault(); show('', 'appealErr');
    try {
      const r = await api.post('/appeals', { ...creds, message: $('appealMsg').value });
      $('appeal').classList.add('hidden'); show(r.message, 'appealDone');
    } catch (err) { show(err.message, 'appealErr'); }
  });
}

const reg = $('register');
if (reg) {
  const ROLES = [['farmer', 'Farmer', 'I sell milk'], ['buyer', 'Buyer', 'I buy milk'], ['driver', 'Driver / rider', 'I deliver milk'], ['collector', 'Supplier / collector', 'I gather and sell'], ['coop_admin', 'Cooperative', 'I manage a cooperative']];
  const PERSONAL = [['national_id', 'National ID'], ['passport', 'Passport'], ['driving_licence', 'Driving licence'], ['other_id', 'Other identity document']];
  const ORG = [['company_registration', 'Company registration (RDB)'], ['cooperative_certificate', 'Cooperative certificate (RCA)'], ['other_legal', 'Other legal operation document']];
  let role = 'farmer', google = false;
  const rolesEl = $('roles');
  const extra = $('extra');
  $('district').innerHTML = '<option value="">Choose district</option>' + DISTRICTS.map((d) => `<option>${esc(d)}</option>`).join('');
  const kindSelect = '<label for="account_kind">Account type</label><select id="account_kind"><option value="personal">Personal (one person)</option><option value="company">Company / business</option></select><div class="hint">Companies upload legal documents; personal users upload an ID document.</div>';
  const isOrg = () => role === 'coop_admin' || ($('account_kind') && $('account_kind').value === 'company');
  const drawDocs = () => {
    const org = isOrg();
    $('docTitle').textContent = org ? 'Legal documents *' : 'Identity document *';
    $('docIntro').textContent = org
      ? 'Companies and cooperatives: a document showing you operate legally (RDB registration, RCA cooperative certificate or another legal document). Only staff see it.'
      : 'Farmers and personal accounts: a photo of your national ID, passport, driving licence or another identity document. It lets AmataShield enforce the rules fairly. Only staff see it.';
    const list = org ? ORG : PERSONAL;
    $('doc_type').innerHTML = list.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join('');
    if (role === 'coop_admin') $('doc_type').value = 'cooperative_certificate';
    drawNumber();
  };
  const drawNumber = () => { const need = ['national_id', 'passport', 'driving_licence'].includes($('doc_type').value); $('docNumLabel').textContent = need ? 'Document number *' : 'Document number (if any)'; };
  $('doc_type').addEventListener('change', drawNumber);
  const drawRoles = () => {
    rolesEl.innerHTML = ROLES.map(([v, l, s]) => `<button type="button" class="role-opt ${v === role ? 'on' : ''}" data-role="${v}">${esc(l)}<small>${esc(s)}</small></button>`).join('');
    extra.innerHTML = role === 'driver'
      ? '<label for="vehicle_type">Vehicle</label><select id="vehicle_type"><option>motorcycle</option><option>bicycle</option><option>car</option><option>truck</option></select>'
      : role === 'coop_admin'
        ? '<label for="cooperative_name">Cooperative name *</label><input id="cooperative_name" required>'
        : '<label for="business_name">Business / farm name (optional)</label><input id="business_name">' + (['buyer', 'collector'].includes(role) ? kindSelect : '');
    if ($('account_kind')) $('account_kind').addEventListener('change', drawDocs);
    drawDocs();
  };
  rolesEl.addEventListener('click', (e) => { const b = e.target.closest('[data-role]'); if (b) { role = b.dataset.role; drawRoles(); } });
  drawRoles();

  const useGoogle = (p) => {
    google = true;
    $('full_name').value = $('full_name').value || p.full_name || '';
    $('email').value = p.email; $('email').readOnly = true;
    $('googleBox').classList.add('hidden');
    $('googleOn').textContent = `Signed in with Google as ${p.email}. Finish with your phone number, role and document. A password is optional.`;
    $('googleOn').classList.remove('hidden');
    $('pwHint').textContent = 'Optional with Google. If you add one: at least 8 characters with a letter and a number.';
  };
  if (new URLSearchParams(location.search).get('google')) api.get('/auth/google/pending').then((p) => { if (p.pending) useGoogle(p); }).catch(() => {});
  mountGoogle(async (credential) => {
    show('', 'gerr');
    try {
      const r = await api.post('/auth/google', { credential });
      if (r.need_registration) useGoogle(r); else location.href = '/app.html';
    } catch (err) { show(err.message, 'gerr'); }
  }, 'signup_with');

  reg.addEventListener('submit', async (e) => {
    e.preventDefault(); show('');
    const val = (id) => ($(id) || {}).value || '';
    const file = $('doc_file').files[0];
    if (!file) { show(isOrg() ? 'Attach the legal documents of the company or cooperative.' : 'Attach a photo of your ID or another identity document.'); return; }
    const body = { role, full_name: val('full_name'), phone: val('phone'), password: val('password'), district: val('district'), email: google ? '' : val('email'), consent: $('consent').checked ? 'true' : 'false', language: document.documentElement.lang === 'rw' ? 'rw' : 'en', doc_type: val('doc_type'), doc_number: val('doc_number') };
    if (google) body.use_google = 'true';
    if (role === 'driver') body.vehicle_type = val('vehicle_type');
    else if (role === 'coop_admin') body.cooperative_name = val('cooperative_name');
    else { if (val('business_name')) body.business_name = val('business_name'); if (val('account_kind')) body.account_kind = val('account_kind'); }
    const fd = new FormData();
    for (const [k, v] of Object.entries(body)) if (v !== '') fd.append(k, v);
    fd.append('doc_file', file);
    const btn = reg.querySelector('button[type=submit]'); btn.disabled = true;
    try {
      const r = await fetch('/api/auth/register', { method: 'POST', body: fd, credentials: 'same-origin', headers: { 'X-Requested-With': 'AmataShield' } });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || 'Registration failed');
      sessionStorage.setItem('as_note', 'Account created. Add how you can be paid (MoMo Pay, MoMo wallet or bank) before posting or booking milk.');
      location.href = '/app.html';
    } catch (err) { show(err.message); btn.disabled = false; }
  });
}
