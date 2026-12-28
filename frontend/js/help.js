/* Help in every app: answers of Bwiyando AI, and the way to a person.

   <script src="/help.js" data-app="ingazi" data-know="/static/help-data.json" data-ai="https://bwiyandai.onrender.com" data-contact="/help" defer></script>

   data-app      the app that the page belongs to
   data-know     questions and answers of the app (without it: asked from Bwiyando AI)
   data-ai       the address of Bwiyando AI ("" on its own site)
   data-contact  the page where a person answers
   data-lift     how far above the bottom the round button stands on a phone, in pixels
   data-quiet    no round button; the page has its own
   Anything with data-help opens the help; data-help="a question" asks it at once; data-help-fill="words" only puts them in the box. In a script: BwiHelp.open("a question", "ingazi"). */
(() => {
  "use strict";
  const me = document.currentScript, D = me ? me.dataset : {}, AI = (D.ai || "").replace(/\/$/, "");
  const inChat = (() => { try { return parent !== window && !!parent.BwiHelp; } catch { return false; } })();
  let app = D.app || "bwiyando", know = {}, box, root, busy = false;
  const rw = () => document.documentElement.lang === "rw" || (() => { try { return !document.documentElement.dataset.ownlang && localStorage.getItem("lang") === "rw"; } catch { return false; } })();
  const T = (en, k) => rw() ? k : en;
  const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids.filter((k) => k != null)); return e; };

  const CSS = `
:host{all:initial;--bg:#fff;--ink:#17251e;--soft:#55655d;--line:#d9e1dc;--zone:#f1f6f3;--green:#12783f;--blue:#1f5fbf;font:16px/1.5 system-ui,"Segoe UI",Roboto,"Noto Sans",sans-serif;color:var(--ink)}
:host([data-dark]){--bg:#1a211d;--ink:#e8efea;--soft:#9db0a5;--line:#3a473f;--zone:#26312b;--green:#4fbf7f;--blue:#83b4f5}
*{box-sizing:border-box}button,input,a{font:inherit;color:inherit}[hidden]{display:none!important}
:focus-visible{outline:3px solid #e8b21a;outline-offset:2px}
.fab{position:fixed;right:max(14px,env(safe-area-inset-right));bottom:calc(16px + env(safe-area-inset-bottom) + var(--lift,0px));z-index:2147483000;display:flex;align-items:center;gap:8px;height:46px;padding:0 17px 0 14px;border:2px solid #fff;border-radius:24px;background:#12783f;color:#fff;font-weight:600;font-size:15px;cursor:pointer;box-shadow:0 3px 12px #0004}
.fab svg{width:20px;height:20px}
.panel{position:fixed;right:max(14px,env(safe-area-inset-right));bottom:calc(16px + env(safe-area-inset-bottom));z-index:2147483001;width:min(400px,calc(100vw - 28px));height:min(600px,calc(100dvh - 32px));display:flex;flex-direction:column;border:1px solid var(--line);border-radius:14px;background:var(--bg);color:var(--ink);box-shadow:0 10px 40px #0005;overflow:hidden}
header{display:flex;align-items:center;gap:8px;padding:12px 8px 12px 16px;border-bottom:1px solid var(--line)}header b{flex:1;font-size:17px}
.x{width:44px;height:44px;border:0;border-radius:10px;background:none;font-size:22px;cursor:pointer}.x:hover{background:var(--zone)}
.log{flex:1;overflow:auto;padding:14px 16px;overscroll-behavior:contain}
.q{margin:14px 0 8px auto;width:fit-content;max-width:88%;padding:8px 13px;border-radius:14px;background:var(--zone);overflow-wrap:anywhere}
.a{overflow-wrap:anywhere}.a p{margin:0 0 9px}.a ul{margin:0 0 9px;padding-left:20px}.a a{color:var(--blue)}
.pick{display:block;width:100%;text-align:left;padding:10px 2px;border:0;border-bottom:1px solid var(--line);background:none;cursor:pointer;color:var(--blue)}
.row{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 12px}
.row button,.row a{display:inline-flex;align-items:center;min-height:40px;padding:6px 14px;border:1px solid var(--line);border-radius:20px;background:var(--bg);text-decoration:none;cursor:pointer;font-size:14.5px}
.row .main{background:#12783f;border-color:#12783f;color:#fff}
.soft{color:var(--soft);font-size:14px;margin:0 0 10px}
form{display:flex;gap:8px;padding:10px 12px;border-top:1px solid var(--line)}
input{flex:1;min-width:0;height:44px;padding:0 12px;border:1px solid var(--line);border-radius:10px;background:var(--bg);font-size:16px}
form button{height:44px;padding:0 16px;border:0;border-radius:10px;background:#12783f;color:#fff;font-weight:600;cursor:pointer}form button:disabled{opacity:.5}
.desk{padding:0 14px 12px}.desk a{display:block;text-align:center;padding:10px;border:1px solid var(--line);border-radius:10px;text-decoration:none;font-size:15px}.desk a:hover{background:var(--zone)}
@media(max-width:480px){.panel{right:0;bottom:0;width:100vw;height:min(86dvh,640px);border-radius:16px 16px 0 0;border-width:1px 0 0}.desk{padding-bottom:calc(12px + env(safe-area-inset-bottom))}}
@media(max-width:640px){.fab.tool{width:46px;padding:0;justify-content:center;opacity:.92}.fab.tool span{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}.fab{bottom:calc(14px + env(safe-area-inset-bottom) + var(--lift,0px))}}
@media print{:host{display:none}}`;

  /* ---------- finding the answer on this page, without any server ---------- */
  function words(text, k) {
    let t = " " + text.toLowerCase().replace(/’/g, "'") + " ";
    for (const [p, w] of k.rules) t = t.replace(p, " " + w + " ");
    return (t.match(/[a-z0-9À-ɏ]+(?:'[a-z0-9À-ɏ]+)?/gi) || []).map((w) => { if (w.includes("'")) { const [a, b] = w.split("'"); w = a.length < 4 ? b : a; } return w.length > 4 && /[^sui]s$/.test(w) ? w.slice(0, -1) : w; })
      .filter((w) => (w.length > 1 || /\d/.test(w)) && !k.stop.has(w));
  }
  function near(a, b) {
    if (a === b) return 1;
    if (a.length < 4 || b.length < 4 || Math.abs(a.length - b.length) > 3) return 0;
    const g = (w) => { w = `_${w}_`; return new Set([...w].slice(0, -2).map((_, i) => w.slice(i, i + 3))); }, x = g(a), y = g(b);
    const s = 2 * [...x].filter((t) => y.has(t)).length / (x.size + y.size);
    return s >= .55 ? s : 0;
  }
  function prepare(j) {
    const k = { ...j, stop: new Set([...(j.stop || []), ...(j.name || "").toLowerCase().split(" "), j.app]), rules: [] };
    for (const [p, w] of j.same || []) try { k.rules.push([new RegExp(p, "g"), w]); } catch { /* an old browser */ }
    const seen = {};
    for (const e of k.qa) { e.t = e.q.map((q) => [...new Set(words(q, k))]); e.b = new Set(words(e.en + " " + e.rw, k)); new Set([...e.t.flat(), ...e.b]).forEach((w) => { seen[w] = (seen[w] || 0) + 1; }); }
    k.w = (w) => Math.log(1 + k.qa.length / (1 + (seen[w] || 0)));
    return k;
  }
  function find(text, k) {
    const q = [...new Set(words(text, k))], sum = (l) => l.reduce((s, w) => s + k.w(w), 0), total = sum(q);
    if (!total) return k.qa.length ? [[.9, k.qa.find((e) => e.t.some((t) => !t.length)) || k.qa[0]]] : [];
    return k.qa.map((e) => {
      let best = 0;
      for (const t of e.t) {
        const got = q.reduce((s, w) => s + Math.max(0, ...t.map((x) => near(w, x) * k.w(x))), 0), size = sum(t);
        if (got) best = Math.max(best, got / (total + Math.min(size, total * 2.5)) + .5 * Math.min(1, got / total), t.length > 1 && got >= .8 * size ? .62 : 0);
      }
      return [(best * .85 + .15 * sum(q.filter((w) => e.b.has(w))) / total) * (e.own ? 1 : .9), e];
    }).filter((x) => x[0] > .25).sort((a, b) => b[0] - a[0]).slice(0, 5);
  }
  async function load(id) {
    if (know[id]) return know[id];
    const own = id === (D.app || "bwiyando") && D.know;
    const r = await fetch(own || `${AI}/api/help?app=${encodeURIComponent(id)}`);
    if (!r.ok) throw new Error();
    return (know[id] = prepare(await r.json()));
  }
  async function server(text, more) {
    if (!AI && D.know) throw new Error("");      // this app works without Bwiyando AI
    const stop = new AbortController(), t = setTimeout(() => stop.abort(), 90000);
    try {
      const r = await fetch(AI + "/api/help", { method: "POST", credentials: "omit", signal: stop.signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, app, lang: rw() ? "rw" : "", more }) });
      const j = await r.json(); if (!r.ok) throw new Error(j.error); return j;
    } finally { clearTimeout(t); }
  }

  /* ---------- the panel ---------- */
  const safe = (u) => /^(https?:\/\/|\/(?!\/)|#|mailto:|tel:)/i.test(u) ? u : "#";
  function rich(text) {        // bold, links, lists and paragraphs, built as nodes: no HTML of an answer is ever run
    const line = (s) => { const out = el("span"); let last = 0; for (const m of s.matchAll(/\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|`([^`]+)`/g)) {
      out.append(s.slice(last, m.index), m[1] ? el("b", { textContent: m[1] }) : m[2] ? el("a", { href: safe(m[3]), target: "_blank", rel: "noopener", textContent: m[2] }) : el("code", { textContent: m[4] })); last = m.index + m[0].length; } out.append(s.slice(last)); return out; };
    const box = el("div", { className: "a" }); let ul = null;
    for (const s of text.split("\n")) { if (!s.trim()) { ul = null; continue; } if (/^\s*[-•] /.test(s)) { if (!ul) box.append(ul = el("ul")); ul.append(el("li", {}, line(s.replace(/^\s*[-•] /, "")))); } else { ul = null; box.append(el("p", {}, line(s))); } }
    return box;
  }
  const log = () => root.querySelector(".log");
  function put(node) { log().append(node); node.scrollIntoView({ block: "nearest" }); return node; }
  const title = (e) => rw() ? e.title_rw || e.title : e.title;
  function picks(list) { return el("div", {}, ...list.map((q) => el("button", { type: "button", className: "pick", textContent: q, onclick: () => ask(q) }))); }
  function acts(q, more, go, open) {
    const r = el("div", { className: "row" });
    if (go) r.append(el("a", { className: "main", href: safe(go), textContent: T("Open this page", "Fungura iyi paji") }));
    for (const o of open || []) if (o.id !== app) r.append(el("a", { href: safe(o.url), target: "_blank", rel: "noopener", textContent: T("Open ", "Fungura ") + o.name }));
    if (more) r.append(el("button", { type: "button", textContent: T("Explain more", "Sobanura kurushaho"), onclick: (e) => { e.target.remove(); reply(q, true); } }));
    r.append(el("button", { type: "button", textContent: T("Ask in Bwiyando AI", "Baza muri Bwiyando AI"), onclick: () => chat(q) }));
    return r;
  }
  function chat(q) {
    if (window.BwiAsk) { shut(); return window.BwiAsk(q); }
    window.open(`${AI || ""}/?ask=${encodeURIComponent((know[app]?.name && !q.toLowerCase().includes(know[app].name.toLowerCase()) ? know[app].name + ": " : "") + q)}`, "_blank", "noopener");
  }
  async function reply(q, more) {
    busy = true; root.querySelector("form button").disabled = true;
    let mine = [];
    try { mine = find(q, await load(app)); } catch { /* the server may still answer */ }
    const local = (e, unsure) => { if (unsure) put(rich(T("I am not fully sure. This is the closest thing I know:", "Simbizi neza. Iki ni cyo kiri hafi y'ibyo ubajije:") + `\n\n**${title(e)}**`)); put(rich(rw() && e.rw ? e.rw : e.en)); };
    if (!more && mine[0]?.[0] >= .55) {
      local(mine[0][1]); put(acts(q, true, mine[0][1].go && D.app === app && AI ? mine[0][1].go : ""));
      const also = mine.slice(1, 3).filter((x) => x[0] > .45).map((x) => title(x[1])); if (also.length) put(picks(also));
    } else {
      const wait = put(el("p", { className: "soft", textContent: T("Asking Bwiyando AI…", "Ndabaza Bwiyando AI…") }));
      const slow = setTimeout(() => { wait.textContent = T("Bwiyando AI is waking up. This can take one minute…", "Bwiyando AI irimo gukanguka. Bishobora gutwara umunota umwe…"); }, 5000);
      try { const j = await server(q, more); put(rich(j.text)); put(acts(q, !more && j.more, "", j.open)); if (!j.sure) person(); }
      catch (e) {
        if (mine[0]) local(mine[0][1], true); else put(rich(e.message && !/fetch|abort|network|load/i.test(e.message) ? e.message : T("Bwiyando AI does not answer now. Check your internet, or contact a person.", "Bwiyando AI ntisubiza ubu. Reba interineti yawe, cyangwa uvugane n'umuntu.")));
        person();
      }
      clearTimeout(slow); wait.remove();
    }
    busy = false; root.querySelector("form button").disabled = false;
  }
  function person() { const u = contact(); put(el("div", { className: "row" }, el("a", { className: "main", href: safe(u), target: /^https?:/.test(u) ? "_blank" : "", rel: "noopener", textContent: T("Contact the help desk", "Vugana n'ibiro by'ubufasha") }))); }
  const contact = () => (app === (D.app || "bwiyando") && D.contact) || know[app]?.contact || "#";
  function ask(q) { q = String(q).trim(); if (!q || busy) return; put(el("div", { className: "q", textContent: q })); reply(q); }

  async function open(question, id) {
    app = id || D.app || "bwiyando";
    if (!root) build();
    box.toggleAttribute("data-dark", document.documentElement.dataset.theme === "dark" || document.documentElement.classList.contains("dark") || document.body.dataset.theme === "dark");
    root.querySelector(".panel").hidden = false; const f = root.querySelector(".fab"); if (f) f.hidden = true;
    root.querySelector(".fine").textContent = T("Do not write passwords, PINs or codes here.", "Ntukandike hano amagambo y'ibanga, PIN cyangwa kode.");
    root.querySelector("input").placeholder = T("Write your question", "Andika ikibazo cyawe"); root.querySelector("form button").textContent = T("Ask", "Baza");
    root.querySelector("input").setAttribute("aria-label", T("Your question", "Ikibazo cyawe")); root.querySelector(".x").setAttribute("aria-label", T("Close", "Funga"));
    root.querySelector("header b").textContent = T("Help", "Ubufasha"); log().replaceChildren();
    const desk = root.querySelector(".desk a"), set = () => { const u = contact(); desk.href = safe(u); desk.target = /^https?:/.test(u) ? "_blank" : ""; desk.textContent = T("Contact the help desk", "Vugana n'ibiro by'ubufasha"); }; set();
    root.querySelector("input").focus({ preventScroll: true });
    try {
      const k = await load(app); root.querySelector("header b").textContent = T(`Help with ${k.name}`, `Ubufasha kuri ${k.name}`); set();
      if (!question) { put(el("p", { className: "soft", textContent: T("Choose a question, or write your own.", "Hitamo ikibazo, cyangwa wandike icyawe.") })); put(picks(k.qa.filter((e) => e.own).slice(0, 8).map(title))); }
    } catch { if (!question) put(el("p", { className: "soft", textContent: T("Write your question below.", "Andika ikibazo cyawe hepfo.") })); }
    if (question) ask(question);
  }
  function shut() { if (!root) return; root.querySelector(".panel").hidden = true; const f = root.querySelector(".fab"); if (f) f.hidden = false; }
  function build() {
    box = el("div", { id: "bwihelp" }); root = box.attachShadow({ mode: "open" });
    try { const s = new CSSStyleSheet(); s.replaceSync(CSS); root.adoptedStyleSheets = [s]; } catch { root.append(el("style", { textContent: CSS })); }
    const svg = (() => { const t = document.createElement("template"); t.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M8.500 9a3.600 3.600 0 1 1 5.200 3.200c-1.100.6-1.700 1.200-1.700 2.300M12 18h.01"/></svg>'; return t.content.firstChild; })();
    if (!("quiet" in D) && !inChat) root.append(el("button", { type: "button", className: "fab" + ("tool" in D ? " tool" : ""), onclick: () => open() }, svg, el("span", { textContent: T("Help", "Ubufasha") })));
    const input = el("input", { maxLength: 600, autocomplete: "off", enterKeyHint: "send" });
    const panel = el("section", { className: "panel", hidden: true }, el("header", {}, el("b"), el("button", { type: "button", className: "x", textContent: "×", onclick: shut })), el("div", { className: "log" }),
      el("form", { onsubmit: (e) => { e.preventDefault(); const q = input.value; if (busy || !q.trim()) return; input.value = ""; ask(q); } }, input, el("button")), el("div", { className: "desk" }, el("p", { className: "soft fine" }), el("a", { rel: "noopener" })));
    panel.setAttribute("role", "dialog"); panel.setAttribute("aria-label", "Help"); panel.querySelector(".log").setAttribute("aria-live", "polite");
    panel.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); shut(); } });
    if (+D.lift && matchMedia("(max-width:820px)").matches) box.style.setProperty("--lift", D.lift + "px");
    root.append(panel); document.body.append(box);
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest?.("[data-help],[data-help-fill]"); if (!b) return;
    e.preventDefault(); open(b.dataset.help || "", b.dataset.helpApp);
    if (b.dataset.helpFill) root.querySelector("input").value = b.dataset.helpFill.trim().slice(0, 300);
  });
  window.BwiHelp = { open, close: shut };
  const begin = () => { if (!inChat && !("quiet" in D)) build(); };
  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", begin) : begin();
})();
