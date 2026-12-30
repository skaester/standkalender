'use strict';
/* Oberfläche ohne Framework. h`…` maskiert alle eingesetzten Werte; nur Ergebnisse von h und raw bleiben HTML. */
class Html { constructor(s) { this.s = s; } toString() { return this.s; } }
const raw = s => new Html(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
const out = v => v instanceof Html ? v.s : Array.isArray(v) ? v.map(out).join('') : v === false || v == null ? '' : esc(v);
const h = (t, ...v) => raw(t.reduce((a, s, i) => a + s + (i < v.length ? out(v[i]) : ''), ''));
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const root = $('#v'), dlg = $('#dlg');

const PATHS = {
  cal: 'M4 6h16v14H4zM4 10h16M8 3v5M16 3v5', in: 'M4 13l3-8h10l3 8v6H4zM4 13h5l1 3h4l1-3h5',
  target: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
  gear: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5', user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c1-5 15-5 16 0',
  users: 'M9 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c1-5 13-5 14 0M16 4a4 4 0 0 1 0 8M19 15c2 1 3 3 3 6',
  sync: 'M20 11A8 8 0 0 0 6 6L4 8M4 4v4h4M4 13a8 8 0 0 0 14 5l2-2M20 20v-4h-4', lock: 'M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4',
  light: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5',
  dark: 'M20 14A8 8 0 0 1 10 4a8 8 0 1 0 10 10z', system: 'M3 5h18v12H3zM8 21h8', l: 'M15 5l-7 7 7 7', r: 'M9 5l7 7-7 7',
  up: 'M5 15l7-7 7 7', down: 'M5 9l7 7 7-7', plus: 'M12 5v14M5 12h14', x: 'M6 6l12 12M18 6L6 18',
};
const icon = n => raw(`<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${PATHS[n]}"/></svg>`);
const NAMES = { free: 'Frei', partial: 'Teilweise belegt', full: 'Ausgebucht', closed: 'Geschlossen' };
const SHORT = { ...NAMES, partial: 'Teilweise' };
const WD = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'];
const WDL = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag'];

/* Datumswerte sind durchgehend Text in Ortszeit des Servers, gerechnet wird in UTC. */
const D = s => new Date(s.slice(0, 10) + 'T00:00Z');
const iso = d => d.toISOString().slice(0, 10);
const add = (s, n) => { const d = D(s); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
const wday = s => (D(s).getUTCDay() + 6) % 7;
const fmt = (s, o) => new Intl.DateTimeFormat('de-DE', { timeZone: 'UTC', ...o }).format(D(s));
const long = s => fmt(s, { weekday: 'long', day: 'numeric', month: 'long' });
const full = s => fmt(s, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
const short = s => fmt(s, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
const stamp = s => s ? `${fmt(s, { day: '2-digit', month: '2-digit', year: 'numeric' })}, ${s.slice(11, 16)} Uhr` : '';
const monthName = m => fmt(m + '-01', { month: 'long', year: 'numeric' });
const shift = (m, n) => { const d = D(m + '-01'); d.setUTCMonth(d.getUTCMonth() + n); return iso(d).slice(0, 7); };
const grid = m => {
  const first = add(m + '-01', -wday(m + '-01')), len = 42;
  const all = Array.from({ length: len }, (_, i) => add(first, i));
  return all[35].slice(0, 7) === m ? all : all.slice(0, all[28].slice(0, 7) === m ? 35 : 28);
};
const hrs = min => (min / 60).toLocaleString('de-DE', { maximumFractionDigits: 1 });
const range = e => e.start.slice(0, 10) === e.end.slice(0, 10) ? `${short(e.start)} · ${e.start.slice(11)} bis ${e.end.slice(11)}`
  : `${short(e.start)}, ${e.start.slice(11)} bis ${short(e.end)}, ${e.end.slice(11)}`;

const S = { cfg: null, me: null, month: '', stand: null, day: '', data: null, seq: 0 };

class ApiError extends Error { constructor(d, code) { super(d.error || 'Der Server ist nicht erreichbar.'); this.data = d; this.code = code; } }
async function api(method, url, body) {
  const opt = { method, headers: { 'X-Standkalender': '1' } };
  if (body instanceof FormData || body instanceof Blob) opt.body = body;
  else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers['Content-Type'] = 'application/json'; }
  let r, d;
  try { r = await fetch('/api/' + url, opt); d = await r.json(); } catch { throw new ApiError({}, 0); }
  if (!r.ok) {
    if (r.status === 401 && S.me) { S.me = null; dlg.close(); login(); }
    throw new ApiError(d, r.status);
  }
  return d;
}

let toastTimer;
function toast(t) { const e = $('#toast'); e.textContent = t; e.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { e.hidden = true; }, 4500); }

/* Aktionen: data-do="name" löst A.name aus, Formulare mit data-form="name" F.name. */
const A = {}, F = {};
async function guarded(fn, box, btns) {
  const err = box && $('.err', box); if (err) err.textContent = '';
  btns.forEach(b => { b.disabled = true; });
  try { await fn(); } catch (e) {
    if (!(e instanceof ApiError)) console.error(e);
    const t = e instanceof ApiError ? e.message : 'Unerwarteter Fehler. Bitte Seite neu laden.';
    if (err && err.isConnected) { err.textContent = t; err.scrollIntoView({ block: 'nearest' }); } else toast(t);
  } finally { btns.forEach(b => { b.disabled = false; }); }
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-do]');
  if (b && !b.disabled) guarded(() => A[b.dataset.do](b.dataset, b), null, b.tagName === 'BUTTON' ? [b] : []);
});
document.addEventListener('submit', e => {
  const f = e.target; if (!f.dataset.form) return;
  e.preventDefault(); guarded(() => F[f.dataset.form](f, e.submitter), f, $$('button[type=submit],button:not([type])', f));
});
/* Eigene Zeitfelder: <input type=time> richtet sich nach der Browsersprache und zeigt sonst AM/PM. */
const timeIn = (name, v, label) => h`<input name="${name}" value="${v}" data-time required maxlength="5" inputmode="numeric" autocomplete="off" placeholder="HH:MM" pattern="([01][0-9]|2[0-3]):[0-5][0-9]" title="Uhrzeit im 24-Stunden-Format, z. B. 09:00 oder 18:30" ${label && raw(`aria-label="${esc(label)}"`)}>`;
/* Ergänzt Kurzformen: 9 → 09:00, 930 → 09:30, 18.30 → 18:30 */
function fixTime(e) {
  const m = e.value.trim().match(/^(\d{1,2})(?:[:.,h ]?(\d{2}))?$/);
  if (m) e.value = `${m[1].padStart(2, '0')}:${m[2] || '00'}`;
}
/* Datumsfeld TT.MM.JJJJ. Das unsichtbare native Feld liefert nur die Kalenderauswahl. */
const de = s => s.split('-').reverse().join('.');
const isoDate = v => {
  const m = v.trim().match(/^(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})$/); if (!m) return '';
  const s = `${m[3].length === 2 ? '20' + m[3] : m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}`, d = new Date(s + 'T00:00Z');
  return !isNaN(d) && iso(d) === s ? s : '';
};
const dateIn = (name, v, label) => h`<span class="df"><input name="${name}" value="${de(v)}" data-date required maxlength="10" autocomplete="off" placeholder="TT.MM.JJJJ" aria-label="${label}"><input type="date" tabindex="-1" aria-hidden="true" value="${v}"><button type="button" class="ic" data-do="pickDate" aria-label="${label} im Kalender wählen">${icon('cal')}</button></span>`;
A.pickDate = (_, b) => { const n = $('[type=date]', b.parentNode); try { n.showPicker(); } catch { $('[data-date]', b.parentNode).focus(); } };
function fixDate(e) {
  const s = isoDate(e.value); if (s) { e.value = de(s); e.nextElementSibling.value = s; }
  e.setCustomValidity(s || !e.value ? '' : 'Bitte ein gültiges Datum eingeben, z. B. 05.02.2027');
}
document.addEventListener('change', e => {
  let t = e.target;
  if (t.matches?.('[data-time]')) fixTime(t);
  if (t.matches?.('.df [type=date]') && t.value) { t = t.previousElementSibling; t.value = de(e.target.value); t.dispatchEvent(new Event('input', { bubbles: true })); }
  if (t.matches?.('[data-date]')) {
    fixDate(t);
    if (t.name === 'sd') { const ed = t.form.elements.ed; if (isoDate(t.value) && isoDate(ed.value) < isoDate(t.value)) { ed.value = t.value; fixDate(ed); } }
  }
});
document.addEventListener('input', e => { if (e.target.matches?.('[data-date]')) e.target.setCustomValidity(''); });
const val = (f, n) => f.elements[n]?.value ?? '';

function open(content, wide) { dlg.className = wide ? 'wide' : ''; dlg.innerHTML = content; if (!dlg.open) dlg.showModal(); }
A.close = () => dlg.close();
let answer;
/* Rückfrage; liefert true bei Zustimmung. */
function ask(title, text, yes) {
  return new Promise(ok => {
    answer = ok;
    open(h`<div class="col"><h2>${title}</h2><p class="pre">${text}</p><div class="row wrap"><button class="b p" data-do="yes">${yes}</button><button class="b o" data-do="close">Abbrechen</button></div></div>`);
  });
}
A.yes = () => { const a = answer; answer = null; dlg.close(); a?.(true); };
dlg.addEventListener('close', () => { answer?.(false); answer = null; });
const secret = (title, text, pw) => open(h`<div class="col"><h2>${title}</h2><p>${text}</p><code class="secret">${pw}</code><p class="mut">Es wird nur jetzt angezeigt.</p><button class="b p" data-do="close">Fertig</button></div>`);
/* Wiederholt eine Aktion nach Rückfrage, wenn der Stand schon belegt ist. */
async function forced(fn) {
  try { await fn(false); return true; } catch (e) {
    if (!e.data?.conflicts) throw e;
    const list = e.data.conflicts.map(c => `${c.title}: ${range(c)}`).join('\n');
    if (!await ask('Stand ist schon belegt', list, 'Trotzdem eintragen')) return false;
    await fn(true); return true;
  }
}

/* Design */
const theme = () => { try { return localStorage.getItem('design') || 'system'; } catch { return 'system'; } };
function setTheme(t) {
  try { localStorage.setItem('design', t); } catch { /* gilt dann nur bis zum Neuladen */ }
  if (t === 'system') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = t;
  $$('[data-do=theme][data-t]').forEach(b => b.setAttribute('aria-pressed', b.dataset.t === t));
  $$('[data-do=cycle]').forEach(b => { b.innerHTML = icon(t); });
}
A.theme = d => setTheme(d.t);
A.cycle = () => { const o = ['light', 'dark', 'system'], t = o[(o.indexOf(theme()) + 1) % 3]; setTheme(t); toast({ light: 'Helles Design', dark: 'Dunkles Design', system: 'Design wie im System' }[t]); };
const themes = () => h`<div class="seg th" role="group" aria-label="Design">${[['light', 'Hell'], ['dark', 'Dunkel'], ['system', 'System']].map(([k, n]) => h`<button data-do="theme" data-t="${k}" aria-pressed="${String(theme() === k)}">${icon(k)}${n}</button>`)}</div><button class="ic mb" data-do="cycle" aria-label="Design wechseln">${icon(theme())}</button>`;

const nav = () => h`<div class="row" style="gap:0"><button class="ic" data-do="month" data-n="-1" aria-label="Vorheriger Monat">${icon('l')}</button><button class="ic" data-do="month" data-n="1" aria-label="Nächster Monat">${icon('r')}</button></div>`;
/* Solange niemand geblättert hat, wählt der Server den ersten Monat mit buchbaren Tagen. */
A.month = async d => { S.browsed = true; S.month = shift(S.month, +d.n); await S.reload(); };
A.stand = async d => { S.stand = d.id === 'all' ? 'all' : +d.id; await S.reload(); };
const tabs = (list, all) => list.length < 2 ? '' : h`<div class="tabs" role="group" aria-label="Stand">${all && h`<button data-do="stand" data-id="all" aria-pressed="${String(S.stand === 'all')}">Alle Stände</button>`}${list.map(s => h`<button data-do="stand" data-id="${s.id}" aria-pressed="${String(S.stand === s.id)}">${s.name}</button>`)}</div>`;

/* ---------- Öffentlicher Bereich ---------- */
const head = (right = '') => h`<header class="top"><h1><a href="/">${S.cfg.org}</a></h1><div class="row">${themes()}${right}</div></header>`;
const foot = () => h`<footer class="foot"><button data-do="legal" data-k="privacy">Datenschutz</button>${S.cfg.imprint && h`<button data-do="legal" data-k="imprint">Impressum</button>`}</footer>`;
A.legal = d => open(h`<div class="col"><h2>${d.k === 'privacy' ? 'Datenschutz' : 'Impressum'}</h2><div class="pre">${S.cfg[d.k]}</div><button class="b p" data-do="close">Schließen</button></div>`, true);

async function loadPublic() {
  const seq = ++S.seq, d = await api('GET', `public/month?stand=${S.stand}&month=${S.browsed ? S.month : ''}`);
  if (seq === S.seq) { S.data = d.days; S.month = d.month; drawPublic(); }
}
const askable = s => s >= S.cfg.first && s <= S.cfg.last && ['free', 'partial'].includes(S.data[s]);
function drawPublic() {
  const c = S.cfg, days = grid(S.month), keep = $('#req') && formData($('#req'));
  if (!S.data[S.day] || !askable(S.day)) S.day = '';
  const cells = days.map((s, i) => {
    const st = S.data[s], shown = s.slice(0, 7) === S.month;
    if (!shown) return h`<div class="d out"><span>${+s.slice(8)}</span></div>`;
    const same = n => { const o = days[n]; return o && o.slice(0, 7) === S.month && S.data[o] === st && (o < c.today) === (s < c.today); };
    const cls = ['d', st, i % 7 && same(i - 1) ? '' : 's', i % 7 < 6 && same(i + 1) ? '' : 'e', s < c.today && 'past', s === c.today && 'today', s === S.day && 'sel'].filter(Boolean).join(' ');
    return raw(`<button class="${cls}" data-do="pick" data-d="${s}" ${askable(s) ? '' : 'disabled'} aria-pressed="${s === S.day}" aria-label="${esc(long(s))}, ${NAMES[st]}">${st === 'closed' ? '' : '<i></i>'}<span>${+s.slice(8)}</span></button>`);
  });
  root.innerHTML = h`${head(h`<a class="ic" href="/intern" aria-label="Interner Bereich">${icon('lock')}</a>`)}<main class="pub"><div class="col">${tabs(c.stands)}<div class="row sp"><h2>${monthName(S.month)}</h2>${nav()}</div><div class="cal">${WD.map(w => h`<div class="wd">${w}</div>`)}${cells}</div><div class="leg">${[['free', 'free'], ['partial', 'part'], ['full', 'full']].map(([s, v]) => h`<span><b style="background:var(--${v})"></b>${NAMES[s]}</span>`)}</div></div>${S.day ? requestForm() : h`<div class="col"><h2>Termin anfragen</h2><p class="mut">Wähle im Kalender einen Tag, der frei oder teilweise belegt ist.</p></div>`}</main>${foot()}`;
  if (keep && $('#req')) for (const [k, v] of Object.entries(keep)) { const e = $('#req').elements[k]; if (e && !['from', 'to'].includes(k)) { if (e.type === 'checkbox') e.checked = v; else e.value = v; } }
}
const formData = f => Object.fromEntries([...f.elements].filter(e => e.name).map(e => [e.name, e.type === 'checkbox' ? e.checked : e.value]));
const people = n => +n === 1 ? '1 Person' : `${n} Personen`;
const mins = t => +t.slice(0, 2) * 60 + +t.slice(3);
const hm = m => `${String(m / 60 | 0).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
function times(a, b) { const r = []; for (let m = a; m <= b; m += 30) r.push(hm(m)); if (r.at(-1) !== hm(b)) r.push(hm(b)); return r; }
const options = (list, sel) => list.map(t => h`<option value="${t}" ${raw(t === sel ? 'selected' : '')}>${t}</option>`);
function requestForm() {
  const x = S.cfg.hours[wday(S.day)], t = times(mins(x.from), mins(x.to)), st = S.cfg.stands.find(s => s.id === S.stand);
  return h`<form class="col" id="req" data-form="request"><div><h2>Termin anfragen</h2><p class="mut">${full(S.day)}<br>${st.name} · ${NAMES[S.data[S.day]]}</p></div>
  ${S.data[S.day] === 'partial' && h`<p class="note">An diesem Tag gibt es schon Termine. Wir prüfen, ob deine Wunschzeit passt.</p>`}
  <div class="two"><label>Von<select name="from">${options(t.slice(0, -1))}</select></label><label>Bis<select name="to">${options(t.slice(1), t[Math.min(4, t.length - 1)])}</select></label></div>
  <label>Anzahl der Personen<input name="persons" type="number" inputmode="numeric" min="1" max="99" step="1" required></label>
  <label>Name<input name="name" required maxlength="100" autocomplete="name"></label><label>E-Mail<input name="email" type="email" required maxlength="200" autocomplete="email"></label>
  <label>Telefonnummer<input name="phone" type="tel" required maxlength="30" autocomplete="tel"></label><label>Nachricht (freiwillig)<textarea name="message" rows="2" maxlength="1000"></textarea></label>
  <div hidden><input name="website" tabindex="-1" autocomplete="off" aria-hidden="true"></div>
  <div class="row" style="align-items:flex-start"><input type="checkbox" name="consent" id="consent" required><span style="font-size:15px"><label for="consent" style="display:inline;font-weight:500">Meine Angaben dürfen zur Bearbeitung der Anfrage gespeichert werden.</label> <button type="button" class="lnk" data-do="legal" data-k="privacy">Datenschutz</button></span></div>
  <p class="err" role="alert"></p><button class="b p">Anfrage senden</button></form>`;
}
A.pick = d => { S.day = d.d; drawPublic(); if (innerWidth < 761) $('#req').scrollIntoView({ behavior: 'smooth' }); };
F.request = async f => {
  const d = formData(f);
  await api('POST', 'public/requests', { ...d, persons: +d.persons, stand: S.stand, start: `${S.day}T${d.from}`, end: `${S.day}T${d.to}` });
  f.outerHTML = h`<div class="col" role="status"><h2>Anfrage gesendet</h2><p>${full(S.day)}, ${d.from} bis ${d.to} Uhr · ${people(d.persons)}</p><p class="mut">Der Termin gilt erst, wenn wir ihn bestätigt haben. Wir melden uns per E-Mail oder Telefon.</p></div>`;
  S.day = '';
  $$('.d.sel').forEach(e => e.classList.remove('sel'));
};

/* ---------- Entscheiden über den Link aus der E-Mail ---------- */
async function decision() {
  const link = location.hash.slice(1), reject = link.endsWith('.ablehnen');
  S.token = reject ? link.slice(0, -9) : link;
  const box = c => { root.innerHTML = h`${head()}<main class="login"><div class="col">${c}<p class="err" role="alert"></p><a href="/intern#anfragen">Kontaktdaten im internen Bereich ansehen</a></div></main>`; };
  let d; try { d = await api('POST', 'decision', { token: S.token }); } catch (e) { box(h`<h2>Terminanfrage</h2><p>${e.message}</p>`); return; }
  const info = h`<p><b>${d.stand}</b><br>${full(d.start)}<br>${d.start.slice(11)} bis ${d.end.slice(11)} Uhr${d.persons > 0 && h`<br>${people(d.persons)}`}</p>`;
  if (d.status !== 'open') { box(h`<h2>${d.status === 'confirmed' ? 'Termin ist bestätigt' : 'Anfrage ist abgelehnt'}</h2>${info}<p class="mut">Diese Anfrage wurde bereits bearbeitet.</p>`); return; }
  const btn = (act, text, main) => h`<button class="b ${main ? 'p' : 'o'}" data-do="settle" data-a="${act}" data-f="${d.conflict ? 1 : 0}">${text}</button>`;
  const yes = btn('confirm', d.conflict ? 'Trotzdem bestätigen und eintragen' : 'Bestätigen und eintragen', !reject), no = btn('reject', 'Anfrage ablehnen', reject);
  box(h`<h2>${reject ? 'Anfrage ablehnen?' : 'Termin bestätigen?'}</h2>${info}${d.conflict && h`<p class="note">Zu dieser Zeit gibt es auf dem Stand schon einen Termin.</p>`}${reject ? [no, yes] : [yes, no]}`);
}
A.settle = async d => {
  let r; try { r = await api('POST', 'decision/' + d.a, { token: S.token, force: d.f === '1' }); } catch (e) { await decision(); $('.err').textContent = e.message; return; }
  $('.login .col').innerHTML = h`<h2>${d.a === 'confirm' ? 'Termin bestätigt' : 'Anfrage abgelehnt'}</h2><p role="status">${d.a === 'confirm' && 'Der Termin steht jetzt im Kalender. '}${r.mail ? 'Die anfragende Person bekommt eine E-Mail.' : 'Es ist kein E-Mail-Versand eingerichtet.'}</p><a href="/intern">Zum internen Bereich</a>`;
};

/* ---------- Anmeldung ---------- */
function login() {
  root.innerHTML = h`${head()}<main class="login"><form class="col" data-form="login"><h2>Anmelden</h2><label>E-Mail<input name="email" type="email" required autocomplete="username" autofocus></label><label>Passwort<input name="password" type="password" required autocomplete="current-password"></label><p class="err" role="alert"></p><button class="b p">Anmelden</button><a href="/">Zum öffentlichen Kalender</a></form></main>`;
}
F.login = async f => {
  const d = await api('POST', 'login', formData(f));
  if (!d.totp) return enter(d.me);
  root.innerHTML = h`${head()}<main class="login"><form class="col" data-form="totp"><div><h2>Bestätigungscode</h2><p class="mut">Gib den 6-stelligen Code aus deiner Authenticator-App ein. Ohne Handy hilft einer deiner Wiederherstellungscodes.</p></div><label>Code<input id="code" name="code" required autocomplete="one-time-code" maxlength="14"></label><p class="err" role="alert"></p><button class="b p">Anmelden</button></form></main>`;
  $('#code').focus();
};
F.totp = async f => {
  try { enter((await api('POST', 'login/totp', formData(f))).me); } catch (e) { if (e.data?.restart) { login(); toast(e.message); } else throw e; }
};
A.logout = async () => { await api('POST', 'logout'); S.me = null; location.href = '/'; };
function mustChange() {
  root.innerHTML = h`${head()}<main class="login">${passwordForm('Eigenes Passwort festlegen')}</main>`;
}
const passwordForm = title => h`<form class="col" data-form="password"><h3>${title}</h3><input type="hidden" autocomplete="username" value="${S.me.email}"><label>Bisheriges Passwort<input name="old" type="password" required autocomplete="current-password"></label><label>Neues Passwort (mindestens 10 Zeichen)<input name="new" type="password" required minlength="10" autocomplete="new-password"></label><p class="err" role="alert"></p><div><button class="b p">Passwort speichern</button></div></form>`;
F.password = async f => { const first = S.me.must_change; S.me = (await api('POST', 'me/password', formData(f))).me; toast('Passwort gespeichert'); if (first) enter(S.me); else f.reset(); };

/* ---------- Interner Bereich ---------- */
const VIEWS = { kalender: ['Kalender', 'cal'], anfragen: ['Anfragen', 'in'], staende: ['Stände', 'target', 1], benutzer: ['Benutzer', 'users', 1], sync: ['Synchronisation', 'sync'], system: ['System', 'gear', 1], konto: ['Mein Konto', 'user'] };
const V = {};
function enter(me) { S.me = me; S.stand = null; if (me.must_change) mustChange(); else guarded(route, null, []); }
async function route() {
  if (!S.me) return;
  let v = location.hash.slice(1); if (!VIEWS[v] || (VIEWS[v][2] && S.me.role !== 'admin')) v = 'kalender';
  S.view = v; S.seq++; await V[v]();
}
addEventListener('hashchange', () => { if (S.me && !S.me.must_change) guarded(route, null, []); });
function page(content, right = '') {
  const n = S.open;
  root.innerHTML = h`<div class="app"><div class="side"><h1>${S.cfg.org}</h1><nav>${Object.entries(VIEWS).filter(([, x]) => !x[2] || S.me.role === 'admin').map(([k, x]) => h`<a href="#${k}" class="${k === S.view && 'on'}" ${raw(k === S.view ? 'aria-current="page"' : '')}>${icon(x[1])}${x[0]}${k === 'anfragen' && n > 0 && h`<span class="n">${n}</span>`}</a>`)}</nav><div class="me row" style="padding:12px">${icon('user')}<div><b>${S.me.name}</b><br><button class="lnk" style="color:inherit" data-do="logout">Abmelden</button></div></div></div>
  <main class="main col" style="gap:26px"><div class="row sp wrap">${right || h`<h2>${VIEWS[S.view][0]}</h2>`}<div class="row">${themes()}${S.view === 'kalender' && h`<button class="b p" data-do="newEvent">${icon('plus')}Termin</button>`}</div></div>${content}</main></div>`;
  const on = $('.side a.on'); if (on) $('.side nav').scrollLeft = on.offsetLeft - 60;
}

V.kalender = async () => {
  S.reload = V.kalender;
  const seq = S.seq, d = await api('GET', 'calendar?month=' + S.month);
  if (seq !== S.seq || S.view !== 'kalender') return;
  S.cal = d; S.open = d.open_requests;
  if (S.stand !== 'all' && !d.stands.some(s => s.id === S.stand)) S.stand = d.stands.length > 1 ? 'all' : d.stands[0].id;
  if (S.day.slice(0, 7) !== S.month) S.day = d.today.slice(0, 7) === S.month ? d.today : S.month + '-01';
  drawCalendar();
};
const picked = () => S.cal.stands.filter(s => S.stand === 'all' || s.id === S.stand);
function sum(day) {
  const l = picked().map(s => S.cal.days[s.id][day]), on = l.filter(x => x.status !== 'closed');
  const all = st => on.every(x => x.status === st);
  return { status: !on.length ? 'closed' : all('free') ? 'free' : all('full') ? 'full' : 'partial', booked: on.reduce((a, x) => a + x.booked, 0), open: on.reduce((a, x) => a + x.open, 0) };
}
function drawCalendar() {
  const days = grid(S.month), tot = days.filter(d => d.slice(0, 7) === S.month).map(sum).reduce((a, x) => ({ b: a.b + x.booked, o: a.o + x.open }), { b: 0, o: 0 });
  const cells = days.map(s => {
    const x = sum(s), cls = ['g', s.slice(0, 7) !== S.month && 'out', s === S.day && 'sel', s === S.cal.today && 'today'].filter(Boolean).join(' ');
    return h`<button class="${cls}" data-do="day" data-d="${s}" aria-label="${long(s)}, ${NAMES[x.status]}${x.open ? `, ${hrs(x.booked)} von ${hrs(x.open)} Stunden belegt` : ''}"><b>${+s.slice(8)}</b><span class="st ${x.status}">${SHORT[x.status]}</span>${x.open > 0 && h`<span class="m">${hrs(x.booked)} / ${hrs(x.open)} Std.<u><u style="width:${Math.round(x.booked / x.open * 100)}%"></u></u></span>`}</button>`;
  });
  page(h`${tabs(S.cal.stands, true)}<div class="split"><div><div class="wdg mut">${WD.map(w => h`<span>${w}</span>`)}</div><div class="grid">${cells}</div></div><div class="col" id="day">${dayPanel()}</div></div>`,
    h`<div class="row wrap"><h2>${monthName(S.month)}</h2>${nav()}<span><b>${tot.o ? Math.round(tot.b / tot.o * 100) : 0} % belegt</b> <span class="mut">(${hrs(tot.b)} von ${hrs(tot.o)} Std.)</span></span></div>`);
}
function dayPanel() {
  const d = S.day, next = add(d, 1), many = picked().length > 1;
  return h`<div><h2>${long(d)}</h2><p class="mut">Öffentlich sichtbar ist nur der Status.</p></div>
  ${many && h`<label>Status für alle Stände<select data-chg="allStatus"><option value="-">Bitte wählen</option><option value="">Automatisch</option>${Object.entries(NAMES).map(([k, n]) => h`<option value="${k}">${n}</option>`)}</select></label>`}
  ${picked().map(s => {
    const x = S.cal.days[s.id][d], evs = S.cal.events.filter(e => e.stand_id === s.id && e.start < next && (e.end > d + 'T00:00' || e.start >= d));
    return h`<section class="stand"><h3>${s.name}</h3><label>Status<select data-chg="status" data-id="${s.id}"><option value="">Automatisch (${NAMES[x.auto]})</option>${Object.entries(NAMES).map(([k, n]) => h`<option value="${k}" ${raw(x.manual === k ? 'selected' : '')}>${n}</option>`)}</select></label>
    <div>${evs.length ? evs.map(e => h`<button class="ev" data-do="event" data-i="${S.cal.events.indexOf(e)}"><span><b>${e.all_day ? 'Ganztägig' : e.start < d ? '00:00' : e.start.slice(11)}</b>${!e.all_day && h`<br><small class="mut">bis ${e.end >= next ? '24:00' : e.end.slice(11)}</small>`}</span><i></i><span><b>${e.title}</b>${!!(e.note || e.recurring) && h`<br><small class="mut">${[e.recurring && 'Serie', e.note].filter(Boolean).join(' · ')}</small>`}</span></button>`) : h`<p class="mut">Keine Termine</p>`}</div></section>`;
  })}<div><button class="b o" data-do="newEvent">${icon('plus')}Termin an diesem Tag</button></div>`;
}
A.day = d => { if (d.d.slice(0, 7) !== S.month) { S.month = d.d.slice(0, 7); S.day = d.d; return V.kalender(); } S.day = d.d; drawCalendar(); if (innerWidth < 1281) $('#day').scrollIntoView({ behavior: 'smooth', block: 'start' }); };
const CHG = {
  status: e => api('PUT', 'day', { date: S.day, status: e.value || null, stands: [+e.dataset.id] }),
  allStatus: e => e.value === '-' ? null : api('PUT', 'day', { date: S.day, status: e.value || null, stands: picked().map(s => s.id) }),
};
document.addEventListener('change', e => { const k = e.target.dataset?.chg; if (k) guarded(async () => { try { await CHG[k](e.target); toast('Status gespeichert'); } finally { await V.kalender(); } }, null, []); });

function eventForm(e) {
  const x = S.cal.hours[wday(S.day)], st = e?.stand_id ?? (S.stand === 'all' ? S.cal.stands[0].id : S.stand);
  const from = e ? e.start : `${S.day}T${x.from}`, to = e ? e.end : `${S.day}T${hm(Math.min(mins(x.from) + 120, mins(x.to)))}`;
  open(h`<form class="col" data-form="event" data-id="${e?.id}"><h2>${e ? 'Termin bearbeiten' : 'Neuer Termin'}</h2><label>Titel<input name="title" required maxlength="200" value="${e?.title}"></label>
  <label>Stand<select name="stand">${S.cal.stands.map(s => h`<option value="${s.id}" ${raw(s.id === st ? 'selected' : '')}>${s.name}</option>`)}</select></label>
  ${[['Beginn', 's', from], ['Ende', 'e', to]].map(([n, k, v]) => h`<div class="two"><label>${n}${dateIn(k + 'd', v.slice(0, 10), n)}</label><label>Uhrzeit${timeIn(k + 't', v.slice(11, 16), n + ' Uhrzeit')}</label></div>`)}
  ${!e && h`<div class="two"><label>Wiederholen<select name="repeat"><option value="0">Nie</option><option value="1">Jede Woche</option><option value="2">Alle 2 Wochen</option><option value="4">Alle 4 Wochen</option></select></label><label>Bis einschließlich${dateIn('until', add(S.day, 84), 'Bis einschließlich')}</label></div>`}
  <label>Notiz (nur intern)<textarea name="note" rows="2" maxlength="2000">${e?.note}</textarea></label><p class="err" role="alert"></p><div class="row wrap"><button class="b p">Speichern</button><button type="button" class="b o" data-do="close">Abbrechen</button>${e && h`<button type="button" class="b o d2" data-do="delEvent" data-id="${e.id}">Löschen</button>`}</div></form>`);
}
A.newEvent = () => eventForm();
A.event = d => {
  const e = S.cal.events[+d.i];
  if (!e.recurring && !e.all_day) return eventForm(e);
  open(h`<div class="col"><h2>${e.title}</h2><p>${range(e)}</p>${e.note && h`<p class="pre">${e.note}</p>`}<p class="mut">${e.recurring ? 'Das ist eine Serie. Einzelne Termine änderst du in der Kalender-App auf dem Handy.' : 'Ganztägige Termine änderst du in der Kalender-App auf dem Handy.'}</p><div class="row wrap"><button class="b p" data-do="close">Schließen</button><button class="b o d2" data-do="delEvent" data-id="${e.id}" data-r="${e.recurring}">${e.recurring ? 'Ganze Serie löschen' : 'Löschen'}</button></div></div>`);
};
A.delEvent = async d => { if (!await ask('Termin löschen?', d.r === '1' ? 'Alle Termine dieser Serie werden gelöscht, auch auf den verbundenen Handys.' : 'Er wird auch auf den verbundenen Handys gelöscht.', 'Löschen')) return; await api('DELETE', 'events/' + d.id); toast('Termin gelöscht'); await V.kalender(); };
F.event = async f => {
  const d = formData(f), id = f.dataset.id;
  d.stand = +d.stand; d.repeat = +d.repeat || 0; d.start = `${isoDate(d.sd)}T${d.st}`; d.end = `${isoDate(d.ed)}T${d.et}`; if (d.until) d.until = isoDate(d.until);
  try { await api(id ? 'PUT' : 'POST', id ? 'events/' + id : 'events', { ...d, force: f.dataset.force === '1' }); } catch (e) {
    if (!e.data?.conflicts) throw e;
    $('button.p', f).textContent = 'Trotzdem speichern'; f.dataset.force = '1';
    f.oninput = () => { delete f.dataset.force; $('button.p', f).textContent = 'Speichern'; $('.err', f).textContent = ''; f.oninput = null; };
    throw new ApiError({ error: `${e.message} ${e.data.conflicts.map(c => `${c.title}, ${range(c)}`).join('; ')}` }, 409);
  }
  dlg.close(); toast('Termin gespeichert'); S.day = d.start.slice(0, 10); S.month = S.day.slice(0, 7); await V.kalender();
};

V.anfragen = async () => {
  const seq = S.seq, l = (await api('GET', 'requests')).requests; if (seq !== S.seq) return;
  const o = l.filter(r => r.status === 'open'), done = l.filter(r => r.status !== 'open'); S.open = o.length;
  const info = r => h`<div><b>${r.name}</b><br>${range(r)} · ${r.stand}${r.persons > 0 && ` · ${people(r.persons)}`}<br><span class="mut"><a href="mailto:${r.email}">${r.email}</a> · <a href="tel:${r.phone.replace(/[^+\d]/g, '')}">${r.phone}</a></span>${r.message && h`<p class="pre">${r.message}</p>`}</div>`;
  page(h`<div class="narrow"><h3>Offen</h3>${o.length ? o.map(r => h`<div class="req">${info(r)}${r.conflicts.length > 0 && h`<p class="err">Überschneidet sich mit: ${r.conflicts.map(c => `${c.title} (${c.start.slice(11)} bis ${c.end.slice(11)})`).join(', ')}</p>`}<div class="row"><button class="b p s" data-do="decide" data-id="${r.id}" data-a="confirm">Bestätigen</button><button class="b o s" data-do="decide" data-id="${r.id}" data-a="reject">Ablehnen</button></div></div>`) : h`<p class="mut" style="padding:12px 0">Keine offenen Anfragen.</p>`}
  ${done.length > 0 && h`<h3 style="padding-top:30px">Bearbeitet</h3>${done.map(r => h`<div class="req">${info(r)}<div class="row"><b>${r.status === 'confirmed' ? 'Bestätigt' : 'Abgelehnt'}</b><button class="b o s" data-do="delRequest" data-id="${r.id}">Kontaktdaten löschen</button></div></div>`)}`}</div>`);
};
A.decide = async d => {
  if (d.a === 'reject' && !await ask('Anfrage ablehnen?', 'Die anfragende Person erhält eine Absage per E-Mail, wenn der Versand eingerichtet ist.', 'Ablehnen')) return;
  let r; if (!await forced(async force => { r = await api('POST', `requests/${d.id}/${d.a}`, { force }); })) return;
  toast((d.a === 'confirm' ? 'Bestätigt und eingetragen.' : 'Abgelehnt.') + (r.mail ? ' E-Mail wird gesendet.' : ' Es ist kein E-Mail-Versand eingerichtet.')); await V.anfragen();
};
A.delRequest = async d => { if (await ask('Kontaktdaten löschen?', 'Die Anfrage wird entfernt. Ein bestätigter Termin bleibt im Kalender.', 'Löschen')) { await api('DELETE', 'requests/' + d.id); await V.anfragen(); } };

V.staende = async () => {
  const seq = S.seq, d = await api('GET', 'admin/stands'); if (seq !== S.seq) return;
  S.list = d.stands.map(s => ({ ...s, active: !!s.active })); S.gone = [];
  page(h`<div class="set"><section class="col"><div><h3>Schießstände</h3><p class="mut">Jeder Stand hat eine eigene Belegung. Inaktive Stände sind nirgends sichtbar, ihre Termine bleiben erhalten.</p></div><form class="col" data-form="stands"><div id="stands"></div><p class="err" role="alert"></p><div class="row wrap"><button class="b p">Stände speichern</button><button type="button" class="b o" data-do="addStand">${icon('plus')}Stand hinzufügen</button></div></form></section>
  <section class="col"><div><h3>Buchbare Wochentage</h3><p class="mut">Nicht angehakte Tage erscheinen öffentlich als geschlossen und können nicht angefragt werden.</p></div><form class="col" data-form="booking"><div>${d.hours.map((x, i) => h`<div class="hr"><label class="chk"><input type="checkbox" name="o${i}" ${raw(x.open ? 'checked' : '')}>${WDL[i]}</label>${timeIn('f' + i, x.from, WDL[i] + ' von')}${timeIn('t' + i, x.to, WDL[i] + ' bis')}</div>`)}</div>
  <label>Anfragen möglich bis (Tage im Voraus)<input type="number" name="max_days" min="1" max="1095" required value="${d.max_days}"></label><label>Name der Anlage<input name="org" required maxlength="80" value="${d.org}"></label><p class="err" role="alert"></p><div><button class="b p">Speichern</button></div></form></section></div>`);
  drawStands();
};
function drawStands() {
  $('#stands').innerHTML = h`${S.list.map((s, i) => h`<div class="sr"><button type="button" class="ic" data-do="moveStand" data-i="${i}" data-n="-1" aria-label="Nach oben" ${raw(i ? '' : 'disabled')}>${icon('up')}</button><button type="button" class="ic" data-do="moveStand" data-i="${i}" data-n="1" aria-label="Nach unten" ${raw(i < S.list.length - 1 ? '' : 'disabled')}>${icon('down')}</button><input data-name="${i}" value="${s.name}" required maxlength="60" aria-label="Name"><label class="chk"><input type="checkbox" data-act="${i}" ${raw(s.active ? 'checked' : '')}>Aktiv</label><button type="button" class="ic" data-do="rmStand" data-i="${i}" aria-label="${s.name} löschen">${icon('x')}</button></div>`)}`;
}
const readStands = () => { $$('[data-name]').forEach(e => { S.list[e.dataset.name].name = e.value; }); $$('[data-act]').forEach(e => { S.list[e.dataset.act].active = e.checked; }); };
A.addStand = () => { readStands(); let n = S.list.length + 1; while (S.list.some(s => s.name === 'Stand ' + n)) n++; S.list.push({ name: 'Stand ' + n, active: true }); drawStands(); };
A.moveStand = d => { readStands(); const [x] = S.list.splice(+d.i, 1); S.list.splice(+d.i + +d.n, 0, x); drawStands(); };
A.rmStand = async d => { readStands(); const s = S.list[d.i]; if (s.id && s.events && !await ask(`${s.name} löschen?`, `Mit dem Speichern werden auch ${s.events} Termine und alle Anfragen dieses Standes gelöscht. Zum Ausblenden genügt es, den Haken bei „Aktiv“ zu entfernen.`, 'Zum Löschen vormerken')) return; if (s.id) S.gone.push(s.id); S.list.splice(+d.i, 1); drawStands(); };
F.stands = async () => { readStands(); await api('PUT', 'admin/stands', { stands: S.list.map(({ id, name, active }) => ({ id, name, active })), confirm_delete: S.gone }); toast('Stände gespeichert'); await V.staende(); };
F.booking = async f => {
  const d = formData(f), bad = WDL.find((_, i) => d['f' + i] >= d['t' + i]);
  if (bad) throw new ApiError({ error: `${bad}: Das Ende muss nach dem Beginn liegen.` }, 400);
  await api('PUT', 'admin/booking', { org: d.org, max_days: +d.max_days, hours: WD.map((_, i) => ({ open: d['o' + i], from: d['f' + i], to: d['t' + i] })) }); S.cfg = await api('GET', 'public/config'); toast('Gespeichert'); await V.staende(); };

V.benutzer = async () => {
  const seq = S.seq, l = (await api('GET', 'admin/users')).users; if (seq !== S.seq) return;
  page(h`<div class="set"><section><h3>Benutzer</h3><div style="padding-top:12px">${l.map(u => h`<div class="tr"><div><b>${u.name}</b><br><small class="mut">${u.email}<br>${u.role === 'admin' ? 'Administrator' : 'Benutzer'} · 2FA ${u.totp ? 'aktiv' : 'aus'}${u.must_change && ' · Startpasswort noch nicht geändert'}</small></div>${u.id !== S.me.id && h`<div class="row wrap"><button class="b o s" data-do="user" data-id="${u.id}" data-a="role">${u.role === 'admin' ? 'Zum Benutzer machen' : 'Zum Administrator machen'}</button><button class="b o s" data-do="user" data-id="${u.id}" data-a="password">Neues Passwort</button>${u.totp && h`<button class="b o s" data-do="user" data-id="${u.id}" data-a="totp">2FA zurücksetzen</button>`}<button class="b o s d2" data-do="user" data-id="${u.id}" data-a="del">Löschen</button></div>`}</div>`)}</div></section>
  <section class="col"><div><h3>Benutzer anlegen</h3><p class="mut">Benutzer verwalten Termine und Anfragen. Administratoren verwalten zusätzlich Stände, Benutzer und System.</p></div><form class="col" data-form="user"><label>Name<input name="name" required maxlength="80"></label><label>E-Mail<input name="email" type="email" required></label><label>Rolle<select name="role"><option value="user">Benutzer</option><option value="admin">Administrator</option></select></label><p class="err" role="alert"></p><div><button class="b p">Anlegen</button></div></form></section></div>`);
};
const START = 'Gib es persönlich weiter. Beim ersten Anmelden muss ein eigenes Passwort gewählt werden.';
F.user = async f => { const r = await api('POST', 'admin/users', formData(f)); await V.benutzer(); secret('Startpasswort', START, r.password); };
A.user = async d => {
  const q = { role: ['Rolle ändern?', 'Administratoren haben Zugriff auf alle Einstellungen.', 'Ändern'], password: ['Neues Passwort erzeugen?', 'Das bisherige Passwort gilt dann nicht mehr.', 'Erzeugen'], totp: ['2FA zurücksetzen?', 'Die Anmeldung ist danach ohne Code möglich, bis 2FA neu eingerichtet wird.', 'Zurücksetzen'], del: ['Benutzer löschen?', 'Auch die verbundenen Handys verlieren den Zugriff.', 'Löschen'] }[d.a];
  if (!await ask(...q)) return;
  const r = d.a === 'del' ? await api('DELETE', 'admin/users/' + d.id) : await api('POST', `admin/users/${d.id}/${d.a}`);
  await V.benutzer(); if (r.password) secret('Startpasswort', START, r.password);
};

V.sync = async () => {
  const seq = S.seq, d = await api('GET', 'devices'); if (seq !== S.seq) return; S.dev = d;
  page(h`${!d.url.startsWith('https') && h`<p class="note">Die Adresse ist nicht mit HTTPS erreichbar. iPhones verlangen HTTPS, und ohne HTTPS werden Passwörter unverschlüsselt übertragen. Wie du es einrichtest, steht in der README.</p>`}<div class="set">
  <section class="col"><h3>Gerät verbinden</h3><p>Jedes Handy bekommt ein eigenes Passwort. Geht es verloren, sperrst du nur dieses Gerät.</p><form class="col" data-form="device"><label>Name des Geräts<input name="name" required maxlength="60" placeholder="z. B. Mein iPhone"></label><p class="err" role="alert"></p><div><button class="b p">Gerätepasswort erstellen</button></div></form></section>
  <section class="col"><h3>Verbundene Geräte</h3><div>${d.devices.length ? d.devices.map(x => h`<div class="tr"><div><b>${x.name}</b><br><small class="mut">${x.last_used ? 'Zuletzt ' + stamp(x.last_used) : 'Noch nicht verwendet'}</small></div><button class="b o s d2" data-do="delDevice" data-id="${x.id}">Sperren</button></div>`) : h`<p class="mut">Noch keine Geräte.</p>`}</div></section>
  <section class="col"><h3>iPhone und iPad</h3><p>Öffne in den Einstellungen die Kalender-Accounts, füge einen Account hinzu und wähle „Andere“, dann „CalDAV-Account“. Trage diese Werte ein:</p>${creds()}</section>
  <section class="col"><h3>Android</h3><p>Installiere die App DAVx⁵, wähle „Mit URL und Benutzername anmelden“ und trage diese Werte ein. Danach erscheinen die Termine in deiner Kalender-App.</p>${creds()}</section>
  <section class="col"><h3>Datei exportieren und importieren</h3><label>Stand<select id="icsStand">${d.stands.map(s => h`<option value="${s.id}">${s.name}</option>`)}</select></label><div class="row wrap"><button class="b o" data-do="icsOut">ICS exportieren</button><button class="b o" data-do="icsIn">ICS importieren</button><input type="file" id="icsFile" accept=".ics,text/calendar" hidden></div></section></div>`);
  $('#icsFile').onchange = e => guarded(async () => { const r = await api('POST', `stands/${$('#icsStand').value}/ics`, e.target.files[0]); e.target.value = ''; toast(`${r.done} Termine übernommen${r.skipped ? `, ${r.skipped} übersprungen` : ''}`); }, null, []);
};
const creds = () => h`<div>${kv('Server', S.dev.url)}${kv('Benutzer', S.me.email)}${kv('Passwort', 'Gerätepasswort')}</div>`;
const kv = (k, v) => h`<div class="kv"><span>${k}</span><span style="overflow-wrap:anywhere">${v}</span></div>`;
F.device = async f => { const r = await api('POST', 'devices', formData(f)); await V.sync(); secret('Gerätepasswort', 'Trage es auf dem Handy als Passwort ein.', r.password); };
A.delDevice = async d => { if (await ask('Gerät sperren?', 'Es kann den Kalender dann nicht mehr abgleichen. Bereits geladene Termine können auf dem Gerät bleiben.', 'Sperren')) { await api('DELETE', 'devices/' + d.id); await V.sync(); } };
A.icsOut = () => { location.href = `/api/stands/${$('#icsStand').value}/ics`; };
A.icsIn = () => $('#icsFile').click();

V.konto = async () => {
  const seq = S.seq; S.me = (await api('GET', 'me')).me; if (seq !== S.seq) return;
  page(h`<div class="set"><section class="col"><h3>Zwei-Faktor-Anmeldung (2FA)</h3>${S.me.totp ? h`<p><b class="ok">Aktiv.</b> Du hast noch ${S.me.recovery_left} Wiederherstellungscodes.</p>` : h`<p>Beim Anmelden wird zusätzlich ein Code aus einer Authenticator-App auf deinem Handy abgefragt.</p>`}
  <form class="col" data-form="${S.me.totp ? 'totpOff' : 'totpOn'}"><label>Passwort zur Bestätigung<input name="password" type="password" required autocomplete="current-password"></label><p class="err" role="alert"></p><div><button class="b ${S.me.totp ? 'o' : 'p'}">${S.me.totp ? '2FA ausschalten' : '2FA einrichten'}</button></div></form></section>
  <section class="col">${passwordForm('Passwort ändern')}</section></div><div class="mb"><button class="b o" data-do="logout">Abmelden</button></div>`);
};
F.totpOn = async f => { const r = await api('POST', 'me/totp/start', formData(f)); open(h`<form class="col" data-form="totpConfirm"><h2>2FA einrichten</h2><p>Scanne den QR-Code mit deiner Authenticator-App und gib den angezeigten Code ein.</p><img class="qr" alt="QR-Code für die Authenticator-App" src="${r.qr}"><p>Oder von Hand eintragen:</p><code>${r.secret}</code><label>Code<input id="code" name="code" required inputmode="numeric" autocomplete="one-time-code" maxlength="7"></label><p class="err" role="alert"></p><button class="b p">Aktivieren</button></form>`); };
F.totpConfirm = async f => { const r = await api('POST', 'me/totp/confirm', formData(f)); await V.konto(); open(h`<div class="col"><h2>2FA ist aktiv</h2><p>Bewahre diese Wiederherstellungscodes sicher auf. Jeder ersetzt einmal den Code, falls dein Handy fehlt.</p><code class="pre">${r.codes.join('\n')}</code><p class="mut">Sie werden nur jetzt angezeigt.</p><button class="b p" data-do="close">Ich habe sie gespeichert</button></div>`); };
F.totpOff = async f => { await api('POST', 'me/totp/off', formData(f)); toast('2FA ist ausgeschaltet'); await V.konto(); };

V.system = async () => {
  const seq = S.seq, d = await api('GET', 'admin/system'); if (seq !== S.seq) return; S.sys = d; const m = d.smtp;
  page(h`<div class="set"><section class="col"><h3>Update</h3><div class="col" id="upd">${updateBox(d.update)}</div></section>
  <section class="col"><h3>Backup</h3>${d.backup_error && h`<p class="err">Das letzte automatische Backup ist fehlgeschlagen (${d.backup_error}).</p>`}${!d.backup_password && h`<p class="note">Lege ein Backup-Passwort fest. Ohne dieses Passwort lassen sich Backups nur auf diesem Server wieder einspielen.</p>`}
  <form class="col" data-form="backup"><div class="two"><label>Täglich um${timeIn('time', d.backup_time)}</label><label>Backups behalten<input type="number" name="keep" min="1" max="365" required value="${d.backup_keep}"></label></div><label>${d.backup_password ? 'Neues Backup-Passwort (leer lassen, um es zu behalten)' : 'Backup-Passwort'}<input type="password" name="password" minlength="10" autocomplete="new-password"></label><p class="err" role="alert"></p><div class="row wrap"><button class="b p">Speichern</button><button type="button" class="b o" data-do="mkBackup">Jetzt sichern</button><button type="button" class="b o" data-do="restoreUp">Datei einspielen</button></div></form>
  <div class="tbl">${d.backups.length ? d.backups.map(b => { const t = b.name.match(/-(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)\d\d(?:-(\w+))?/); return h`<div class="tr"><div>${t[3]}.${t[2]}.${t[1]}, ${t[4]}:${t[5]} Uhr<br><small class="mut">${Math.ceil(b.size / 1024).toLocaleString('de-DE')} KB${t[6] && { update: ' · vor Update', vorher: ' · vor Wiederherstellung' }[t[6]]}</small></div><div class="row"><a class="b o s" style="color:inherit;text-decoration:none" href="/api/admin/backups/${b.name}">Laden</a><button class="b o s" data-do="restore" data-n="${b.name}">Einspielen</button><button class="ic" data-do="rmBackup" data-n="${b.name}" aria-label="Backup löschen">${icon('x')}</button></div></div>`; }) : h`<p class="mut" style="padding:12px 0">Noch keine Backups.</p>`}</div></section>
  <section class="col"><div><h3>E-Mail bei neuen Anfragen</h3><p class="mut">Neue Anfragen gehen an alle ${d.users.length} Benutzer und an die weiteren Empfänger.</p></div>${d.mail_error && h`<p class="err">Letzter Versand fehlgeschlagen: ${d.mail_error}</p>`}
  <form class="col" data-form="mail"><label>Weitere Empfänger (eine Adresse pro Zeile)<textarea name="notify" rows="3">${d.notify.join('\n')}</textarea></label><div class="two"><label>SMTP-Server<input name="host" value="${m.host}" placeholder="smtp.example.org"></label><label>Port<input type="number" name="port" min="1" max="65535" required value="${m.port}"></label></div><label>Verschlüsselung<select name="security">${[['starttls', 'STARTTLS (meist Port 587)'], ['ssl', 'TLS (meist Port 465)'], ['none', 'Keine (nur im eigenen Netz)']].map(([k, n]) => h`<option value="${k}" ${raw(k === m.security ? 'selected' : '')}>${n}</option>`)}</select></label><label>Absenderadresse<input name="sender" type="email" value="${m.sender}"></label><div class="two"><label>Benutzername<input name="user" value="${m.user}" autocomplete="off"></label><label>Passwort<input name="password" type="password" autocomplete="new-password" placeholder="${m.has_password ? 'Gespeichert' : ''}"></label></div><p class="err" role="alert"></p><div class="row wrap"><button class="b p">Speichern</button><button type="button" class="b o" data-do="testMail">Testmail an mich</button></div></form></section>
  <section class="col"><div><h3>Datenschutz</h3><p class="mut">Nach Ablauf der Frist werden Anfragen gelöscht und Namen aus vergangenen angefragten Terminen entfernt.</p></div><form class="col" data-form="privacy"><div class="two" style="align-items:end"><label>Kontaktdaten löschen (Tage nach dem Termin)<input type="number" name="retention_days" min="0" max="3650" required value="${d.retention_days}"></label><label>Abgelehnte Anfragen löschen (nach Tagen)<input type="number" name="retention_rejected_days" min="0" max="3650" required value="${d.retention_rejected_days}"></label></div><label>Datenschutzhinweise (Vorlage, bitte prüfen und Verantwortliche ergänzen)<textarea name="privacy" rows="9">${d.privacy || d.privacy_default}</textarea></label><label>Impressum<textarea name="imprint" rows="5">${d.imprint}</textarea></label><p class="err" role="alert"></p><div><button class="b p">Speichern</button></div></form></section></div>`);
};
function updateBox(u) {
  const busy = u.pending || u.state === 'running';
  return h`<div>${kv('Installiert', u.installed)}${u.available && kv('Verfügbar', u.available)}${u.checked && kv('Zuletzt geprüft', stamp(u.checked))}${kv('Vor dem Update', 'Backup wird automatisch erstellt')}</div>
  ${u.state === 'error' && h`<p class="err">${u.message}</p>`}${busy && h`<p role="status">${u.message || 'Wird vorbereitet …'}</p>`}
  ${!u.possible ? h`<p class="mut">In dieser Installation sind Updates über die Weboberfläche nicht eingerichtet.</p>` : h`${u.available && u.changelog && h`<details><summary><b>Änderungen ansehen</b></summary><p class="pre">${u.changelog}</p></details>`}${!u.available && u.checked && u.state !== 'error' && h`<p class="ok"><b>Du nutzt die aktuelle Version.</b></p>`}<div class="row wrap">${u.available && h`<button class="b p" data-do="update" ${raw(busy ? 'disabled' : '')}>Auf ${u.available} aktualisieren</button>`}<button class="b o" data-do="check" ${raw(busy ? 'disabled' : '')}>Nach Updates suchen</button></div>`}`;
}
/* Fragt den Zustand ab, bis das Hilfsprogramm fertig ist. Während des Neustarts ist der Server kurz weg. */
async function watch() {
  const from = S.sys.update.installed, t0 = Date.now();
  while (Date.now() - t0 < 20 * 60e3) {
    await new Promise(r => setTimeout(r, 2000));
    if (S.view !== 'system' || !S.me) return;
    let u; try { u = await api('GET', 'admin/update'); } catch (e) { if (e.code && e.code < 500) return; continue; }
    if (u.installed !== from) { toast('Update auf ' + u.installed + ' abgeschlossen'); setTimeout(() => location.reload(), 1500); return; }
    if ($('#upd')) $('#upd').innerHTML = updateBox(u);
    if (!u.pending && u.state !== 'running') return;
  }
}
A.check = async () => { await api('POST', 'admin/update/check'); $('#upd').innerHTML = updateBox({ ...S.sys.update, pending: true, message: 'Es wird nach Updates gesucht …' }); watch(); };
A.update = async () => { if (!await ask('Jetzt aktualisieren?', 'Der Kalender ist dabei kurz nicht erreichbar. Vorher wird ein Backup erstellt. Startet die neue Version nicht, wird die bisherige wiederhergestellt.', 'Aktualisieren')) return; await api('POST', 'admin/update/update'); $('#upd').innerHTML = updateBox({ ...S.sys.update, pending: true, message: '' }); watch(); };
F.backup = async f => { const d = formData(f); await api('PUT', 'admin/backup', { ...d, keep: +d.keep }); toast('Gespeichert'); await V.system(); };
A.mkBackup = async () => { await api('POST', 'admin/backups'); toast('Backup erstellt'); await V.system(); };
A.rmBackup = async d => { if (await ask('Backup löschen?', d.n, 'Löschen')) { await api('DELETE', 'admin/backups/' + d.n); await V.system(); } };
const restoreForm = n => open(h`<form class="col" data-form="restore" data-n="${n}"><h2>Backup einspielen</h2><p>Alle aktuellen Daten werden durch das Backup ersetzt. Der jetzige Stand wird vorher gesichert. Danach müssen sich alle neu anmelden.</p>${!n && h`<label>Backup-Datei<input type="file" name="file" accept=".skb" required></label>`}<label>Backup-Passwort (nur nötig, wenn es geändert wurde oder das Backup von einem anderen Server stammt)<input type="password" name="password" autocomplete="off"></label><p class="err" role="alert"></p><div class="row wrap"><button class="b p">Einspielen</button><button type="button" class="b o" data-do="close">Abbrechen</button></div></form>`);
A.restore = d => restoreForm(d.n); A.restoreUp = () => restoreForm('');
F.restore = async f => { const b = new FormData(); b.append('password', val(f, 'password')); if (f.dataset.n) b.append('name', f.dataset.n); else b.append('file', f.elements.file.files[0]); await api('POST', 'admin/restore', b); dlg.close(); S.me = null; S.cfg = await api('GET', 'public/config'); login(); toast('Backup eingespielt. Bitte neu anmelden.'); };
F.mail = async f => { const d = formData(f); await api('PUT', 'admin/mail', { ...d, port: +d.port, notify: d.notify.split(/[\s,;]+/).filter(Boolean) }); toast('Gespeichert'); await V.system(); };
A.testMail = async () => { toast('Testmail gesendet an ' + (await api('POST', 'admin/mail/test')).to); };
F.privacy = async f => { const d = formData(f); await api('PUT', 'admin/privacy', { ...d, retention_days: +d.retention_days, retention_rejected_days: +d.retention_rejected_days }); S.cfg = await api('GET', 'public/config'); toast('Gespeichert'); await V.system(); };

/* ---------- Start ---------- */
(async () => {
  try { S.cfg = await api('GET', 'public/config'); } catch (e) { root.textContent = e.message; return; }
  document.title = S.cfg.org; S.month = S.cfg.today.slice(0, 7);
  if (location.pathname === '/anfrage') await decision();
  else if (location.pathname === '/intern') {
    let me; try { me = (await api('GET', 'me')).me; } catch { login(); return; }
    enter(me);
  } else { S.stand = S.cfg.stands[0].id; S.reload = loadPublic; guarded(loadPublic, null, []); }
})();
