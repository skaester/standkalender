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
  look: 'M12 3a9 9 0 1 0 0 18c1.9 0 2.2-1.3 1.5-2.5-.8-1.4.2-2.8 1.8-2.8H18a3 3 0 0 0 3-3C21 7.4 17 3 12 3zM7.5 12h.01M10 7.8h.01M15 7.8h.01',
  gear: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5', user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c1-5 15-5 16 0',
  users: 'M9 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c1-5 13-5 14 0M16 4a4 4 0 0 1 0 8M19 15c2 1 3 3 3 6',
  sync: 'M20 11A8 8 0 0 0 6 6L4 8M4 4v4h4M4 13a8 8 0 0 0 14 5l2-2M20 20v-4h-4', lock: 'M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4',
  light: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5',
  dark: 'M20 14A8 8 0 0 1 10 4a8 8 0 1 0 10 10z', system: 'M3 5h18v12H3zM8 21h8', l: 'M15 5l-7 7 7 7', r: 'M9 5l7 7-7 7',
  out: 'M14 4H5v16h9M10 12h11M17 8l4 4-4 4',
  edit: 'M12 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-7M18 3.5a2 2 0 0 1 2.7 2.7L12 15l-4 1 1-4z', trash: 'M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6M14 11v6', off: 'M4 6h16v14H4zM4 10h16M8 3v5M16 3v5M9.5 13l5 5M14.5 13l-5 5',
  eye: 'M2 12c4-8 16-8 20 0-4 8-16 8-20 0zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', eyeoff: 'M4 4l16 16M9 5.6c5-1.500 10.500.500 13 6.400a13 13 0 0 1-3 4M6 7.500A13 13 0 0 0 2 12c3 6.500 9.500 8 14.500 5.500M10 10a3 3 0 0 0 4 4',
  duty: 'M9 5H5v16h14V5h-4M9 3h6v4H9zM8.5 14l2.500 2.500 4.500-5', clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2', up: 'M5 15l7-7 7 7', warn: 'M12 4L2.5 20h19zM12 10v4M12 17v.1', down: 'M5 9l7 7 7-7', plus: 'M12 5v14M5 12h14', x: 'M6 6l12 12M18 6L6 18',
};
const icon = n => raw(`<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${PATHS[n]}"/></svg>`);
const noteIcon = raw('<svg viewBox="0 0 24 24" aria-hidden="true"><path class="nb" d="M5 3h14a2 2 0 0 1 2 2v9l-7 7H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path class="nc" d="M21 14h-5a2 2 0 0 0-2 2v5z"/><path class="nl" d="M7.5 8.5h9M7.5 12.5h6"/></svg>');
const STDN = { free: 'Frei', partial: 'Teilweise belegt', full: 'Ausgebucht', closed: 'Geschlossen' };
/* Bezeichnungen der Status, unter „System“ änderbar. SHORT steht in den Kalenderfeldern. */
const NAMES = { ...STDN }, SHORT = {};
function setNames(l) { for (const k in STDN) { NAMES[k] = l?.[k] || STDN[k]; SHORT[k] = k === 'partial' && NAMES[k] === STDN[k] ? 'Teilweise' : NAMES[k]; } }
const WD = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'];
/* Trainingstage: S.train kommt fertig berechnet vom Server, {art: {datum: {from, to, stands, off}}}, off: an dem Tag abgesagt */
const KIND = { hours: 'Schießzeiten', training: 'Öffentliches Schießen', youth: 'Jugendtraining' }; // Standardnamen
const KINDS = { training: { v: 'tr', get name() { return S.names?.training || KIND.training; }, h: 'Trainingstage - öffentliches Schießen' }, youth: { v: 'yt', get name() { return S.names?.youth || KIND.youth; }, h: 'Trainingstage - Jugend' } };
const trains = (d, st) => Object.entries(KINDS).map(([k, x]) => { const t = S.train?.[k]?.[d]; return { ...x, ...t, l: t ? st.filter(s => t.stands.includes(s.id)) : [] }; }).filter(x => x.l.length);
const trCls = (d, st) => { const t = trains(d, st); return t.length > 1 ? 'trd both' : t.length ? `trd k-${t[0].v}` : ''; };
/* Geplante Trainings eines Tages, auch abgesagte. Im Tagesfenster zählen die noch nicht gespeicherten Haken mit. */
const plans = (d, st, edit) => Object.entries(KINDS).map(([k, x]) => {
  const t = S.train?.[k]?.[d], l = t ? st.filter(s => t.stands.includes(s.id) || t.off.includes(s.id)) : [], on = l.filter(s => (edit && draft().train[`${k}-${s.id}`]) ?? t.stands.includes(s.id));
  return { ...x, k, from: t?.from, to: t?.to, all: l, l: on, out: l.filter(s => !on.includes(s)) };
}).filter(x => x.all.length);
const trainInfo = (d, st, edit) => plans(d, st, edit).map(t => h`${t.l.length > 0 && h`<p class="trl k-${t.v}"><b>${t.name}</b><br>${t.from} bis ${t.to} Uhr · ${t.l.map(s => s.name).join(', ')}</p>`}${t.out.length > 0 && h`<p class="trx">${t.name} fällt aus${t.l.length > 0 && `: ${t.out.map(s => s.name).join(', ')}`}</p>`}`);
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
/* Kalenderwoche nach ISO 8601: Woche 1 enthält den 4. Januar. */
const week = s => { const t = add(s, 3 - wday(s)); return Math.floor((D(t) - D(t.slice(0, 4) + '-01-01')) / 6048e5) + 1; };
/* Stellt jeder Zeile die Kalenderwoche voran, wenn sie eingeschaltet ist. */
const withWeeks = (days, cells) => S.cfg.weeks ? cells.map((c, i) => i % 7 ? c : h`<span class="wk"><span class="vh">Kalenderwoche </span>${week(days[i])}</span>${c}`) : cells;
const weekHead = () => S.cfg.weeks && h`<span class="wk" title="Kalenderwoche">KW</span>`;
const range = e => e.start.slice(0, 10) === e.end.slice(0, 10) ? `${short(e.start)} · ${e.start.slice(11)} bis ${e.end.slice(11)}`
  : `${short(e.start)}, ${e.start.slice(11)} bis ${short(e.end)}, ${e.end.slice(11)}`;

const S = { cfg: null, me: null, month: '', stand: null, day: '', data: null, seq: 0 };

class ApiError extends Error { constructor(d, code) { super(d.error || 'Der Server ist nicht erreichbar.'); this.data = d; this.code = code; } }
/* Antworten der Ansichten, die sich selbst aktualisieren. calls zählt alles, was die Person selbst auslöst. */
const seen = new Map(); let calls = 0;
async function api(method, url, body, quiet) {
  if (!quiet) calls++;
  const opt = { method, headers: { 'X-Standkalender': '1' } };
  if (body instanceof FormData || body instanceof Blob) opt.body = body;
  else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers['Content-Type'] = 'application/json'; }
  if (quiet) opt.headers['X-Background'] = '1';
  let r, d, t;
  try { r = await fetch('/api/' + url, opt); t = await r.text(); d = JSON.parse(t); } catch { throw new ApiError({}, 0); }
  if (!r.ok) {
    if (r.status === 401 && S.me) { S.me = null; dlg.close(); login(); }
    throw new ApiError(d, r.status);
  }
  if (quiet) return t;
  if (method === 'GET' && /^(public\/(config|month)|calendar|duties$|requests$)/.test(url)) { if (seen.size > 30) seen.clear(); seen.set(url, t); }
  return d;
}

let toastTimer;
/* Als Popover liegt die Meldung auch über offenen Fenstern. */
function toast(t) {
  const e = $('#toast'), hide = () => { if (e.matches(':popover-open')) e.hidePopover(); };
  hide(); e.textContent = t; e.showPopover(); clearTimeout(toastTimer); toastTimer = setTimeout(hide, 4500);
}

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
  e.preventDefault(); if ('auto' in f.dataset) { autosave(f); return; }
  $$('.pw input', f).forEach(i => { i.type = 'password'; }); $$('.pw button', f).forEach(b => eye(b, false)); guarded(() => F[f.dataset.form](f, e.submitter), f, $$('button[type=submit],button:not([type])', f));
});
/* Formulare mit data-auto haben keinen Speichern-Knopf: Jede Änderung wird sofort übernommen, immer eine nach der anderen.
   Liefert, ob der aktuelle Stand gespeichert ist. */
const autos = new WeakMap();
function autosave(f) {
  const a = autos.get(f) || {}; autos.set(f, a); a.again = true;
  return a.run ||= (async () => {
    while (a.again) { a.again = a.ok = false; await guarded(async () => { try { await saveNow(f); a.ok = true; } catch (e) { throw e instanceof ApiError ? new ApiError({ error: 'Noch nicht gespeichert. ' + e.message }, e.code) : e; } }, f, []); }
    a.run = null; return a.ok;
  })();
}
async function saveNow(f) {
  const bad = [...f.elements].find(e => e.willValidate && !e.validity.valid && !e.closest('[hidden]'));
  if (bad) {
    const v = bad.validity, name = bad.getAttribute('aria-label') || bad.closest('label')?.firstChild.textContent || ''; // eigene Texte, die des Browsers richten sich nach dessen Sprache
    throw new ApiError({ error: `${name}: ${v.valueMissing ? 'Bitte ausfüllen.' : bad.type === 'number' ? `Bitte eine ganze Zahl von ${bad.min} bis ${bad.max} eingeben.` : bad.type === 'email' ? 'Bitte eine gültige E-Mail-Adresse eingeben.' : bad.title || bad.validationMessage}` }, 400);
  }
  await F[f.dataset.form](f);
}
// Wer die App verlässt, ohne das Feld zu verlassen, verliert sonst den letzten Eintrag.
document.addEventListener('visibilitychange', () => { const e = document.activeElement; if (document.hidden && e?.closest?.('[data-auto]')) e.blur(); });
/* Eigene Zeitfelder: <input type=time> richtet sich nach der Browsersprache und zeigt sonst AM/PM. */
const timeIn = (name, v, label) => h`<span class="df"><input name="${name}" value="${v}" data-time required maxlength="5" inputmode="numeric" autocomplete="off" placeholder="HH:MM" pattern="([01][0-9]|2[0-3]):[0-5][0-9]" title="Uhrzeit im 24-Stunden-Format, z. B. 09:00 oder 18:30" ${label && raw(`aria-label="${esc(label)}"`)}><button type="button" class="ic" tabindex="-1" data-do="pickTime" aria-label="Uhrzeit auswählen">${icon('clock')}</button></span>`;
/* Ergänzt Kurzformen: 9 → 09:00, 930 → 09:30, 18.30 → 18:30 */
function fixTime(e) {
  const m = e.value.trim().match(/^(\d{1,2})[:.,h ]?(\d{0,2})$/);
  if (m) e.value = `${m[1].padStart(2, '0')}:${m[2].padEnd(2, '0')}`;
}
/* Setzt den Doppelpunkt schon beim Tippen: 9 → 09:, 14 → 14:, 1430 → 14:30 */
function typeTime(v) {
  v = v.replace(/[.,;h ]/g, ':').replace(/[^\d:]/g, '').replace(/:+/g, ':');
  if (v.includes(':')) { const [a, b] = v.split(':'); return a ? `${a.padStart(2, '0')}:${b.slice(0, 2)}` : ''; }
  if (v.length === 1) return +v > 2 ? `0${v}:` : v;
  if (v.length > 1) return +v.slice(0, 2) < 24 ? `${v.slice(0, 2)}:${v.slice(2, 4)}` : `0${v[0]}:${v.slice(1, 3)}`;
  return v;
}
/* Auswahlliste in 30-Minuten-Schritten. Sie hängt am Feld, damit sie auch in Fenstern bedienbar ist. */
let timeList = null;
const HALF = Array.from({ length: 48 }, (_, i) => `${String(i >> 1).padStart(2, '0')}:${i % 2 ? '30' : '00'}`);
const nearest = v => { const m = v.match(/^(\d{1,2}):?(\d{0,2})/); return m ? Math.min(47, Math.max(0, Math.round((+m[1] * 60 + +(m[2] || '0').padEnd(2, '0')) / 30))) : 18; };
function closeTimes() { timeList?.remove(); timeList = null; }
function markTime(i) {
  if (!timeList) return;
  const b = timeList.children[nearest(i.value)]; $('.on', timeList)?.classList.remove('on'); b.classList.add('on');
  timeList.scrollTop = b.offsetTop - timeList.clientHeight / 2 + b.offsetHeight / 2;
}
function openTimes(i) {
  closeTimes();
  timeList = document.createElement('div'); timeList.className = 'tl'; timeList.popover = 'manual';
  timeList.innerHTML = h`${HALF.map(t => h`<button type="button" tabindex="-1" data-t="${t}">${t}</button>`)}`;
  timeList.addEventListener('mousedown', e => e.preventDefault());
  timeList.addEventListener('click', e => { const t = e.target.dataset.t; if (t) { setTime(i, t); closeTimes(); } });
  i.parentNode.append(timeList); timeList.showPopover();
  const r = i.getBoundingClientRect(), up = innerHeight - r.bottom < 250 && r.top > 250;
  Object.assign(timeList.style, { left: r.left + 'px', width: Math.min(r.width, 220) + 'px', top: up ? 'auto' : r.bottom + 4 + 'px', bottom: up ? innerHeight - r.top + 4 + 'px' : 'auto' });
  markTime(i);
}
function setTime(i, t) { i.value = t; i.setCustomValidity(''); i.dispatchEvent(new Event('input', { bubbles: true })); i.dispatchEvent(new Event('change', { bubbles: true })); }
A.pickTime = (_, b) => { const i = $('input', b.parentNode); if (document.activeElement === i && timeList) closeTimes(); else { i.focus(); if (!timeList) openTimes(i); } };
document.addEventListener('mousedown', e => { if (e.target.closest('[data-do=pickTime]')) e.preventDefault(); });
document.addEventListener('focusin', e => { if (e.target.matches('[data-time]')) { e.target.select(); openTimes(e.target); } else if (e.target.matches('[data-date]')) e.target.select(); });
document.addEventListener('focusout', e => { if (e.target.matches('[data-time]')) closeTimes(); });
addEventListener('scroll', e => { if (timeList && e.target !== timeList) closeTimes(); }, true);
addEventListener('resize', closeTimes);
document.addEventListener('input', e => {
  const i = e.target; if (!i.matches?.('[data-time]')) return;
  if (e.inputType?.startsWith('insert') && i.selectionStart === i.value.length) i.value = typeTime(i.value);
  markTime(i);
});
document.addEventListener('keydown', e => {
  const i = e.target; if (!i.matches?.('[data-time]')) return;
  if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
    e.preventDefault(); if (!timeList) openTimes(i);
    const n = nearest(i.value), exact = HALF[n] === i.value, step = e.key === 'ArrowDown' ? 1 : -1;
    setTime(i, HALF[Math.min(47, Math.max(0, exact ? n + step : n))]); i.select();
  } else if (e.key === 'Escape' && timeList) { e.preventDefault(); e.stopPropagation(); closeTimes(); } else if (e.key === 'Enter') closeTimes();
});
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
/* Passwortfeld mit Auge. attrs ist fester Text aus dieser Datei, nie eine Eingabe. */
const pw = attrs => h`<span class="df pw"><input ${raw(attrs)}><button type="button" class="ic" data-do="eye" aria-label="Passwort anzeigen">${icon('eye')}</button></span>`;
function eye(b, on) { b.innerHTML = icon(on ? 'eyeoff' : 'eye'); b.setAttribute('aria-label', on ? 'Passwort verbergen' : 'Passwort anzeigen'); }
A.eye = (_, b) => { const i = $('input', b.parentNode), on = i.type === 'password'; i.type = on ? 'text' : 'password'; eye(b, on); i.focus(); };
const val = (f, n) => f.elements[n]?.value ?? '';

/* Eine Farbauswahl für alle Farbfelder, auf jedem Gerät gleich. „Eigene Farbe“ öffnet die Auswahl des Browsers. */
const HUES = ['Rot', 'Orange', 'Gelb', 'Grün', 'Türkis', 'Blau', 'Lila', 'Pink'];
const SHADES = [['hell', '#ffb3a8 #ffd0a1 #e3ea87 #a8e6b8 #93e9f6 #b3d0ff #d6c4ff #ffc2e0'], ['mittel', '#ff6b5e #ff9d45 #f2cf3b #4cc97a #33c3d6 #5b9dff #a98bf8 #f07dbb'],
  ['kräftig', '#d92d20 #e8730c #c99a06 #22a565 #1292a5 #3b82f6 #8b5cf6 #e0529c'], ['dunkel', '#8c2117 #8f4a0b #626a1c #17663f #15606f #1f4fa8 #5530b0 #8f2a66']];
const GREYS = [['Weiß', '#ffffff'], ['Hellgrau', '#d3d9db'], ['Grau', '#9aa5a9'], ['Mittelgrau', '#64748b'], ['Dunkelgrau', '#36454a'], ['Schwarz', '#000000']];
const SWATCHES = [...SHADES.flatMap(([t, l]) => l.split(' ').map((c, i) => [`${HUES[i]}, ${t}`, c])), ...GREYS];
document.addEventListener('click', e => {
  const t = e.target; if (!t.matches?.('input[type=color]') || !HTMLElement.prototype.showPopover) return;
  e.preventDefault(); $('#swt')?.remove();
  const box = document.createElement('div'), now = t.value.toLowerCase();
  box.id = 'swt'; box.popover = 'auto'; box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', 'Farbe auswählen');
  box.innerHTML = h`<h3>Farbe auswählen</h3><div class="sws">${SWATCHES.map(([n, c]) => h`<button type="button" data-v="${c}" style="background:${c};color:${inkOn(c)}" title="${n}" aria-label="${n}" aria-pressed="${c === now}"></button>`)}</div><div class="row sp"><button type="button" class="b o s" data-own><i style="background:${now}"></i>Eigene Farbe</button><button type="button" class="b o s" data-shut>Abbrechen</button></div>`;
  (t.closest('dialog') || document.body).append(box); // im offenen Fenster wäre alles außerhalb gesperrt
  box.addEventListener('toggle', x => { if (x.newState === 'closed') { box.remove(); if (document.activeElement === document.body) t.focus({ preventScroll: true }); } });
  box.addEventListener('click', x => {
    const b = x.target.closest('button'); if (!b) return;
    x.stopPropagation(); box.hidePopover();
    if (b.dataset.v) { t.value = b.dataset.v; for (const k of ['input', 'change']) t.dispatchEvent(new Event(k, { bubbles: true })); }
    if ('own' in b.dataset) try { t.showPicker(); } catch { toast('Die Farbauswahl des Browsers lässt sich hier nicht öffnen.'); }
  });
  box.showPopover(); ($('[aria-pressed=true]', box) || $('button', box)).focus();
});

function open(content, wide) { dlg.className = wide ? 'wide' : ''; dlg.innerHTML = content; if (!dlg.open) dlg.showModal(); dlg.scrollTop = 0; }
A.close = () => dlg.close();
let answer;
/* Rückfrage; liefert true bei Zustimmung. */
function ask(title, text, yes, extra, no = 'Abbrechen') {
  return new Promise(ok => {
    answer = ok;
    open(h`<div class="col"><h2>${title}</h2><p class="pre">${text}</p>${extra}<div class="row wrap"><button class="b p" data-do="yes">${yes}</button><button class="b o" data-do="close">${no}</button></div></div>`);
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
    if (!await ask(e.message, list, 'Trotzdem eintragen')) return false;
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
A.stand = async d => {
  S.stand = d.id === 'all' ? 'all' : +d.id;
  const t = $('.ph .tbs'); if (t) $$('.tb', t).forEach((b, i) => { const on = b.dataset.id === d.id; b.setAttribute('aria-pressed', on); if (on) t.style.setProperty('--i', i); });
  await S.reload();
};
/* „Stand A [Trap]“ wird zweizeilig: Name und klein darunter der Zusatz. */
const twoLines = (name, more = '') => { const [, a, b] = name.match(/^(.*?)\s*([[(].*)?$/); return h`<span>${a || name}${more}</span>${a && b && h`<small>${b}</small>`}`; };
/* Auf dem Handy ist die Standauswahl ein Schieber wie im Tagesfenster. */
const slider = list => {
  if (list.length < 2) return '';
  const l = [...list, { id: 'all', name: 'Alle' }], at = l.findIndex(s => s.id === S.stand);
  return h`<div class="tbs ${list.length > 4 && 'many'}" style="--n:${l.length};--i:${Math.max(at, 0)}" role="group" aria-label="Stand"><i class="knob"></i>${l.map(s => h`<button type="button" class="tb" data-do="stand" data-id="${s.id}" aria-pressed="${String(s.id === S.stand)}">${twoLines(s.name)}</button>`)}</div>`;
};
const reveal = t => { const b = t?.matches('.many') && $('[aria-pressed=true]', t); if (b) t.scrollLeft = b.offsetLeft - (t.clientWidth - b.offsetWidth) / 2; };
/* Seite neu zeichnen, ohne dass der Schieber springt: Er gleitet von dort weiter, wo er gerade steht. */
function redraw(html) {
  const o = $('.ph .knob'), w = o?.offsetWidth, was = w && (o.getBoundingClientRect().left - o.parentNode.getBoundingClientRect().left + o.parentNode.scrollLeft - 4) / w;
  root.innerHTML = html;
  const t = $('.ph .tbs'); if (!t) return;
  reveal(t);
  if (w) { const to = t.style.getPropertyValue('--i'); t.style.setProperty('--i', was); void t.offsetWidth; t.style.setProperty('--i', to); }
}
const tabs = (list, all) => list.length < 2 ? '' : h`<div class="tabs" role="group" aria-label="Stand">${all && h`<button data-do="stand" data-id="all" aria-pressed="${String(S.stand === 'all')}">Alle Stände</button>`}${list.map(s => h`<button data-do="stand" data-id="${s.id}" aria-pressed="${String(S.stand === s.id)}">${s.name}</button>`)}</div>`;

/* Einstellbare Farben. Die Schrift darauf wird nach Kontrast gewählt. */
const STD = { light: { free: '#93e9f6', partial: '#e3ea87', full: '#d3d9db', closed: '#ffffff', vacation: '#e8730c', training: '#e6defc', youth: '#fde0b8', load: '#1f7391', brim: '#e5484d' }, dark: { free: '#15606f', partial: '#626a1c', full: '#36454a', closed: '#10191c', vacation: '#ff9d45', training: '#35295c', youth: '#57391a', load: '#5fc0dd', brim: '#e5484d' } }; // closed: Farbe des Hintergrunds, also nur ein Umriss
const VARS = { free: 'free', partial: 'part', full: 'full', closed: 'cl', vacation: 'vac', training: 'tr', youth: 'yt', load: 'load', brim: 'brim' };
const CNAMES = { ...STDN, vacation: 'Urlaub (Balken)', training: 'Trainingstag (Kästchen)', youth: 'Trainingstag Jugend (Kästchen)', load: 'Noch Plätze frei', brim: 'Alle Plätze belegt' };
const color = (c, m, k) => c?.[m][k] || STD[m][k]; // ältere Einstellungen kennen den Urlaub noch nicht
const lum = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255).map(x => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4).reduce((a, x, i) => a + x * [.2126, .7152, .0722][i], 0);
const inkOn = c => (lum(c) + .05) / .061 > 1.05 / (lum(c) + .05) ? '#0b1a1e' : '#ffffff';
/* Hat „Geschlossen“ eine eigene Farbe? Sonst bleibt es beim Umriss mit gedämpfter Schrift. */
const ownClosed = c => ['light', 'dark'].some(m => color(c, m, 'closed') !== STD[m].closed);
/* Alles, was sich aus der Konfiguration für das Aussehen ergibt. */
function look() { const r = document.documentElement; setNames(S.cfg.labels); document.title = S.cfg.org; paint(r, S.cfg.colors); paintEdge(S.cfg.outline); paintMark(r, S.cfg.holiday_mark); paintWeeks(S.cfg.week_fill); tabIcon(); }
/* Füllung der Felder mit den Wochennummern, die Schriftfarbe passt sich an */
function paintWeeks(w) { const r = document.documentElement; r.classList.toggle('wkf', w.on); r.style.setProperty('--wk', `light-dark(${w.light},${w.dark})`); r.style.setProperty('--wk-t', `light-dark(${inkOn(w.light)},${inkOn(w.dark)})`); }
/* Farben, die nur als Rand oder schraffiert erscheinen: je Farbe eine Klasse am Dokument, dazu die Stärke. */
const PHONE = matchMedia('(max-width:760px)');
PHONE.addEventListener('change', () => S.cfg && paintEdge($('#prev') ? readEdge() : S.cfg.outline));
function paintEdge(o) { const r = document.documentElement, lines = o.phone || !PHONE.matches; // ohne Schraffur auf dem Handy bleibt dort der Rand
  for (const k of Object.keys(VARS)) { r.classList.toggle('o-' + k, o.on.includes(k) || o.hatch.includes(k)); r.classList.toggle('h-' + k, lines && o.hatch.includes(k)); } r.classList.toggle('apart', !o.join); r.style.setProperty('--ow', o.width + 'px'); r.style.setProperty('--hw', o.line + 'px'); r.style.setProperty('--hg', o.gap + 'px'); r.style.setProperty('--vh', o.vacation + 'px'); r.style.setProperty('--lh', o.bar + 'px'); r.style.setProperty('--rb', o.radius + 'px'); r.style.setProperty('--rs', o.pill + 'px'); r.style.setProperty('--sd', { v: '90deg', h: '180deg', d: 'to bottom right' }[o.split]); r.classList.toggle('low', o.split !== 'v'); }
function paint(el, c) {
  const own = (m, f, std) => { const v = color(c, m, 'closed'); return v === STD[m].closed ? std : f(v); };
  for (const [n, f, std] of [['', x => x, 'transparent'], ['-t', inkOn, 'var(--ink)'], ['-m', inkOn, 'var(--mut)']]) el.style.setProperty('--cl' + n, `light-dark(${own('light', f, std)},${own('dark', f, std)})`);
  for (const [k, v] of Object.entries(VARS).filter(([k]) => k !== 'closed')) for (const [n, f] of [['', x => x], ['-t', inkOn]]) {
    if (c) el.style.setProperty(`--${v}${n}`, `light-dark(${f(color(c, 'light', k))},${f(color(c, 'dark', k))})`); else el.style.removeProperty(`--${v}${n}`);
  }
}

/* ---------- Öffentlicher Bereich ---------- */
/* Logo je Design. Fehlt eines, gilt das andere für beide. */
const logoUrl = m => { const l = S.cfg.logos, k = l[m] ? m : m === 'dark' ? 'light' : 'dark'; return l[k] ? `/logo/${k}?v=${l[k]}` : ''; };
const logo = m => logoUrl(m) && h`<img class="logo" src="${logoUrl(m)}" alt="">`;
const bothLogos = () => { const l = logoUrl('light'), d = logoUrl('dark'); return l === d ? logo('light') : h`<span class="ll">${logo('light')}</span><span class="ld">${logo('dark')}</span>`; };
/* Symbol im Browser-Tab: quadratisch, damit breite Logos nicht verzerrt werden. */
function tabIcon() {
  const link = $('link[rel=icon]'), url = logoUrl('light');
  if (!url) { link.href = '/static/icon.svg'; return; }
  const img = new Image();
  img.onload = () => {
    const c = document.createElement('canvas'), f = 64 / Math.max(img.width, img.height), w = img.width * f, y = img.height * f; c.width = c.height = 64;
    c.getContext('2d').drawImage(img, (64 - w) / 2, (64 - y) / 2, w, y); link.href = c.toDataURL();
  };
  img.src = url;
}
const head = (right = '') => h`<header class="top"><h1><a class="name" href="/">${bothLogos()}<span>${S.cfg.org}</span></a></h1><div class="row">${themes()}${right}</div></header>`;
const foot = () => h`<footer class="foot"><button data-do="legal" data-k="privacy">Datenschutz</button>${S.cfg.imprint && h`<button data-do="legal" data-k="imprint">Impressum</button>`}</footer>`;
A.legal = d => open(h`<div class="col"><h2>${d.k === 'privacy' ? 'Datenschutz' : 'Impressum'}</h2><div class="pre">${S.cfg[d.k]}</div><button class="b p" data-do="close">Schließen</button></div>`, true);

const monthUrl = () => `public/month?stand=${S.stand}&month=${S.browsed ? S.month : ''}`;
async function loadPublic() {
  const seq = ++S.seq, d = await api('GET', monthUrl());
  if (seq === S.seq) { S.data = d.days; S.shut = d.closures; S.vac = new Set(d.vacation); S.mixed = new Set(d.mixed); S.bookable = d.bookable; S.feast = d.holidays; S.train = d.training; S.names = d.names; S.week = d.training_week; S.month = d.month; drawPublic(); }
}
const mixName = l => `${l.length > 2 ? 'Einzelne Stände' : 'Ein Stand'} ${NAMES.full === STDN.full ? 'ausgebucht' : `„${NAMES.full}“`}`;
const askable = s => s >= S.cfg.first && s <= S.cfg.last && ['free', 'partial'].includes(S.data[s]);
function drawPublic() {
  const c = S.cfg, days = grid(S.month), keep = $('#req') && formData($('#req'));
  if ($('#req [name=stand]')?.options.length === 1) delete keep.stand; // war nur vorausgewählt, nicht selbst gewählt
  if (!S.data[S.day] || !askable(S.day)) S.day = '';
  const isVac = s => s?.slice(0, 7) === S.month && S.vac.has(s);
  const vac = (s, i) => isVac(s) ? `<u class="vac${i % 7 && isVac(days[i - 1]) ? '' : ' s'}${i % 7 < 6 && isVac(days[i + 1]) ? '' : ' e'}"></u>` : '';
  const cells = days.map((s, i) => {
    const st = S.data[s], shown = s.slice(0, 7) === S.month;
    if (!shown) return h`<div class="d out"><span>${+s.slice(8)}</span></div>`;
    const same = n => { const o = days[n]; return o && o.slice(0, 7) === S.month && S.data[o] === st && (o < c.today) === (s < c.today); };
    const cls = ['d', st, i % 7 && same(i - 1) ? '' : 's', i % 7 < 6 && same(i + 1) ? '' : 'e', s < c.today && 'past', s === c.today && 'today', s === S.day && 'sel', trCls(s, c.stands)].filter(Boolean).join(' ');
    return raw(`<button class="${cls}" data-do="pick" data-d="${s}" ${askable(s) ? '' : 'disabled'} aria-pressed="${s === S.day}" aria-label="${esc(long(s))}${c.booking ? ', ' + NAMES[st] : ''}${trains(s, c.stands).map(t => ', ' + t.name).join('')}${S.feast[s] ? ', ' + esc(S.feast[s]) : ''}${S.vac.has(s) ? ', Urlaub' : ''}${S.mixed.has(s) ? ', ' + mixName(c.stands) : ''}"><i></i>${vac(s, i)}${S.mixed.has(s) ? '<u class="mix"></u>' : ''}<span${S.feast[s] && st === 'closed' ? ` class="${fx()}"` : ''}>${+s.slice(8)}</span></button>`);
  });
  const kinds = Object.keys(KINDS).filter(k => S.week[k]?.length);
  // Buchbare Wochentage der gewählten Stände, in derselben Liste wie die Trainingstage
  const book = c.hours.map((t, i) => ({ t, i, st: t.open ? c.stands.filter(s => (S.stand === 'all' || s.id === S.stand) && !(t.off || []).includes(s.id)) : [] })).filter(x => x.st.length);
  const gone = days.filter(s => s.slice(0, 7) === S.month && s >= c.today).flatMap(s => plans(s, c.stands).filter(t => t.out.length).map(t => h`<p><b>${long(s)}:</b> ${t.name} fällt aus${t.l.length > 0 && ` (${t.out.map(x => x.name).join(', ')})`}</p>`));
  const plan = h`<div class="trn">${book.length > 0 && h`<div><b>${c.hours_name || KIND.hours}</b>${book.map(({ t, i, st }) => h`<p>${WDL[i]} ${t.from} bis ${t.to} Uhr <span class="mut">${st.map(s => s.name).join(', ')}</span></p>`)}</div>`}${kinds.map(k => h`<div><b>${KINDS[k].name}</b>${S.week[k].map(t => h`<p>${WDL[t.day]} ${t.from} bis ${t.to} Uhr <span class="mut">${c.stands.filter(s => t.stands.includes(s.id)).map(s => s.name).join(', ')}</span></p>`)}</div>`)}${gone.length > 0 && h`<div class="trg">${gone}</div>`}</div>`;
  redraw(h`${head(h`<a class="ic" href="/intern" aria-label="Interner Bereich">${icon('lock')}</a>`)}<main class="pub"><div class="col">${tabs(c.stands, true)}<div class="row sp"><h2>${monthName(S.month)}</h2>${nav()}</div>${c.stands.length > 1 && h`<div class="ph">${slider(c.stands)}</div>`}<div class="cal ${c.weeks && 'kw'}">${weekHead()}${WD.map(w => h`<div class="wd">${w}</div>`)}${withWeeks(days, cells)}</div><div class="leg">${(c.booking ? [['free', 'free'], ['partial', 'part'], ['full', 'full'], ownClosed(c.colors) && ['closed', 'cl']] : []).filter(Boolean).map(([s, v]) => h`<span><b class="k" data-k="${s}" style="--k:var(--${v})"></b>${NAMES[s]}</span>`)}${days.some(s => s.slice(0, 7) === S.month && S.mixed.has(s)) && h`<span><b class="vl ml"></b>${mixName(c.stands)}</span>`}${days.some(isVac) && h`<span><b class="vl"></b>Urlaub</span>`}${kinds.map(k => h`<span><b class="k" data-k="${k}" style="--k:var(--${KINDS[k].v})"></b>${KINDS[k].name}</span>`)}</div>${c.booking && kinds.length + book.length > 0 && plan}${feastList(S.feast)}${S.shut.length > 0 && h`<div class="note">${S.shut.map(c => h`<p>${NAMES.closed} ${c.first === c.last ? `am ${de(c.first)}` : `vom ${de(c.first)} bis ${de(c.last)}`}: <b>${c.title}</b>${c.stands.length > 0 && ` (nur ${c.stands.join(', ')})`}</p>`)}</div>`}</div>${!c.booking ? h`<div class="col"><h2>Trainingstage</h2>${plan}</div>` : S.day ? requestForm() : h`<div class="col"><h2>Termin anfragen</h2><p class="mut">Wähle im Kalender einen Tag, der frei oder teilweise belegt ist.</p></div>`}</main>${foot()}`);
  if (keep && $('#req')) for (const [k, v] of Object.entries(keep)) { const e = $('#req').elements[k]; if (e && (e.tagName !== 'SELECT' || [...e.options].some(o => o.value === v))) { if (e.type === 'checkbox') e.checked = v; else e.value = v; } }
}
const formData = f => Object.fromEntries([...f.elements].filter(e => e.name).map(e => [e.name, e.type === 'checkbox' ? e.checked : e.value]));
const groups = (g, p) => `${g === 1 ? '1 Gruppe' : g + ' Gruppen'}${p ? ', ' + people(p) : ''}`;
const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const people = n => +n === 1 ? '1 Person' : `${n} Personen`;
const mins = t => +t.slice(0, 2) * 60 + +t.slice(3);
const hm = m => `${String(m / 60 | 0).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
function requestForm() {
  const x = S.cfg.hours[wday(S.day)], st = S.cfg.stands.find(s => s.id === S.stand), can = S.cfg.stands.filter(s => S.bookable[S.day][s.id]);
  return h`<form class="col" id="req" data-form="request"><div><h2>Termin anfragen</h2><p class="mut">${full(S.day)}<br>${st && `${st.name} · `}${NAMES[S.data[S.day]]}</p><p class="when">Schießzeit: <b>${x.from} bis ${x.to} Uhr</b></p></div>
  ${Object.values(S.bookable[S.day]).includes('partial') && h`<p class="note">An diesem Tag gibt es schon Termine oder Anmeldungen. Wir prüfen, ob noch Platz ist.</p>`}
  ${!st && h`<label>Stand<select name="stand" required>${can.length > 1 && h`<option value="">Bitte wählen</option>`}${can.map(s => h`<option value="${s.id}">${s.name} (${NAMES[S.bookable[S.day][s.id]]})</option>`)}</select></label>`}
  <label>Anzahl der Personen<input name="persons" type="number" inputmode="numeric" min="1" max="99" step="1" required></label>
  <label>Name<input name="name" required maxlength="100" autocomplete="name"></label><label>E-Mail<input name="email" type="email" required maxlength="200" autocomplete="email"></label>
  <label>Telefonnummer<input name="phone" type="tel" required maxlength="30" autocomplete="tel"></label><label>Nachricht (freiwillig)<textarea name="message" rows="2" maxlength="1000"></textarea></label>
  <div hidden><input name="website" tabindex="-1" autocomplete="off" aria-hidden="true"></div>
  <div class="row" style="align-items:flex-start"><input type="checkbox" name="consent" id="consent" required><span style="font-size:15px"><label for="consent" style="display:inline;font-weight:500">Meine Angaben dürfen zur Bearbeitung der Anfrage gespeichert werden.</label> <button type="button" class="lnk" data-do="legal" data-k="privacy">Datenschutz</button></span></div>
  <p class="err" role="alert"></p><button class="b p">Anfrage senden</button></form>`;
}
A.pick = d => { S.day = d.d; drawPublic(); if (innerWidth < 761) $('#req').scrollIntoView({ behavior: 'smooth' }); };
F.request = async f => {
  const d = formData(f), x = S.cfg.hours[wday(S.day)], id = +(d.stand || S.stand);
  const r = await api('POST', 'public/requests', { ...d, persons: +d.persons, stand: id, date: S.day });
  f.outerHTML = h`<div class="col" role="status"><h2>Anfrage gesendet</h2><p>${S.cfg.stands.find(s => s.id === id)?.name}<br>${full(S.day)}<br>Schießzeit ${x.from} bis ${x.to} Uhr<br>${people(d.persons)}</p><p class="mut">Der Termin gilt erst, wenn wir ihn bestätigt haben. Wir melden uns per E-Mail oder Telefon.${r.mail && ' Du bekommst gleich eine E-Mail, dass die Anfrage eingegangen ist.'}</p></div>`;
  S.day = '';
  $$('.d.sel').forEach(e => e.classList.remove('sel'));
};

/* „Bestätigt von … am …“. Ältere Anfragen kennen nur den Zeitpunkt. */
const settled = r => r.status === 'cancelled' ? `Vom Gast abgesagt am ${stamp(r.decided)}` : `${r.status === 'confirmed' ? 'Bestätigt' : 'Abgelehnt'}${r.decided_by && ` von ${r.decided_by}`}${r.decided ? ` am ${stamp(r.decided)}` : ''}`;

/* ---------- Entscheiden über den Link aus der E-Mail ---------- */
async function decision() {
  const link = location.hash.slice(1), reject = link.endsWith('.ablehnen');
  S.token = reject ? link.slice(0, -9) : link;
  const box = c => { root.innerHTML = h`${head()}<main class="login"><div class="col">${c}<p class="err" role="alert"></p><a href="/intern#anfragen">Kontaktdaten im internen Bereich ansehen</a></div></main>`; };
  let d; try { d = await api('POST', 'decision', { token: S.token }); } catch (e) { box(h`<h2>Terminanfrage</h2><p>${e.message}</p>`); return; }
  const info = h`<p><b>${d.stand}</b><br>${full(d.start)}<br>${d.whole ? 'Schießzeit ' : ''}${d.start.slice(11)} bis ${d.end.slice(11)} Uhr${d.persons > 0 && h`<br>${people(d.persons)}`}</p>`;
  if (d.status !== 'open') { box(h`<h2>${{ confirmed: 'Termin ist bestätigt', rejected: 'Anfrage ist abgelehnt', cancelled: 'Termin wurde abgesagt' }[d.status]}</h2>${info}<p class="mut">Diese Anfrage wurde bereits bearbeitet.<br>${settled(d)}</p>`); return; }
  const btn = (act, text, main) => h`<button class="b ${main ? 'p' : 'o'}" data-do="settle" data-a="${act}" data-f="${d.warning ? 1 : 0}">${text}</button>`;
  const yes = btn('confirm', d.warning ? 'Trotzdem bestätigen und eintragen' : 'Bestätigen und eintragen', !reject), no = btn('reject', 'Anfrage ablehnen', reject);
  box(h`<h2>${reject ? 'Anfrage ablehnen?' : 'Termin bestätigen?'}</h2>${info}${d.day_groups > 0 && h`<p>Bisher angemeldet: ${groups(d.day_groups, d.day_persons)}</p>`}${d.warning && h`<p class="note">${d.warning}</p>`}${reject ? [no, yes] : [yes, no]}`);
}
A.settle = async d => {
  let r; try { r = await api('POST', 'decision/' + d.a, { token: S.token, force: d.f === '1' }); } catch (e) { await decision(); $('.err').textContent = e.message; return; }
  $('.login .col').innerHTML = h`<h2>${d.a === 'confirm' ? 'Termin bestätigt' : 'Anfrage abgelehnt'}</h2><p role="status">${d.a === 'confirm' && 'Der Termin steht jetzt im Kalender. '}${r.mail ? 'Die anfragende Person bekommt eine E-Mail.' : 'Es ist kein E-Mail-Versand eingerichtet.'}</p><a href="/intern">Zum internen Bereich</a>`;
};

/* ---------- Absagen über den Link aus der Bestätigung ---------- */
const guestBox = c => { root.innerHTML = h`${head()}<main class="login"><div class="col">${c}<p class="err" role="alert"></p>${S.cfg.guests && h`<a href="/">Zum öffentlichen Kalender</a>`}</div></main>`; };
const cancelled = h`<h2>Termin abgesagt</h2><p role="status">Danke, dass du Bescheid gibst. Der Termin ist abgesagt.</p>`;
async function guestCancel() {
  S.token = location.hash.slice(1);
  let d; try { d = await api('POST', 'cancel', { token: S.token }); } catch (e) { guestBox(h`<h2>Termin absagen</h2><p>${e.message}</p>`); return; }
  if (d.done) { guestBox(cancelled); return; }
  guestBox(h`<h2>Termin absagen?</h2><p><b>${d.stand}</b><br>${full(d.start)}<br>${d.whole ? 'Schießzeit ' : ''}${d.start.slice(11)} bis ${d.end.slice(11)} Uhr${d.persons > 0 && h`<br>${people(d.persons)}`}</p><p class="mut">Das lässt sich nicht rückgängig machen. Für einen neuen Termin stellst du einfach eine neue Anfrage.</p><button class="b p" data-do="guestCancel">Termin absagen</button>`);
}
A.guestCancel = async () => {
  try { await api('POST', 'cancel/confirm', { token: S.token }); } catch (e) { await guestCancel(); if (e.code && e.code < 500) return; $('.err').textContent = e.message; return; }
  guestBox(cancelled);
};

/* ---------- Anmeldung ---------- */
function login() {
  root.innerHTML = h`${head()}<main class="login"><form class="col" data-form="login"><h2>Anmelden</h2><label>E-Mail<input name="email" type="email" required autocomplete="username" autofocus></label><label>Passwort${pw(`name="password" type="password" required autocomplete="current-password"`)}</label><p class="err" role="alert"></p><button class="b p">Anmelden</button>${S.cfg.guests && h`<a href="/">Zum öffentlichen Kalender</a>`}</form></main>${!S.cfg.guests && foot()}`;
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
A.logout = async () => { if (!await ask('Abmelden', 'Möchtest du dich wirklich abmelden?', 'Abmelden')) return; await api('POST', 'logout'); S.me = null; location.href = '/'; };
function mustChange() {
  root.innerHTML = h`${head()}<main class="login">${passwordForm('Eigenes Passwort festlegen')}</main>`;
}
const passwordForm = title => h`<form class="col" data-form="password"><h3>${title}</h3><input type="hidden" autocomplete="username" value="${S.me.email}"><label>Bisheriges Passwort${pw(`name="old" type="password" required autocomplete="current-password"`)}</label><label>Neues Passwort (mindestens 10 Zeichen)${pw(`name="new" type="password" required minlength="10" autocomplete="new-password"`)}</label><p class="err" role="alert"></p><div><button class="b p">Passwort speichern</button></div></form>`;
F.password = async f => { const first = S.me.must_change; S.me = (await api('POST', 'me/password', formData(f))).me; toast('Passwort gespeichert'); if (first) enter(S.me); else f.reset(); };

/* ---------- Interner Bereich ---------- */
const VIEWS = { kalender: ['Kalender', 'cal'], dienste: ['Dienste', 'duty', 2], anfragen: ['Anfragen', 'in', 2], urlaub: ['Urlaub', 'off', 2], staende: ['Stände', 'target', 1], benutzer: ['Benutzer', 'users', 1], sync: ['Synchronisation', 'sync', 2], darstellung: ['Darstellung', 'look', 1], system: ['System', 'gear', 1], konto: ['Mein Konto', 'user'] };
const V = {};
const ROLES = { viewer: 'Betrachter', user: 'Benutzer', admin: 'Administrator' };
/* Betrachter sehen nur den Kalender: Belegung, Termine und Verantwortliche, keine Beschreibungen. Durchgesetzt wird das auf dem Server. */
const looker = () => S.me.role === 'viewer';
/* VIEWS, dritter Wert: 1 = nur Administratoren, 2 = nicht für Betrachter */
const mayOpen = k => { const n = VIEWS[k][2]; return !n || (n === 1 ? S.me.role === 'admin' : !looker()); };
/* Wer verantwortlich sein kann. now: bereits eingetragene Person, sie bleibt immer wählbar. */
const crew = now => S.cal.users.filter(u => u.role !== 'viewer' || u.id === now);
function enter(me) { S.me = me; S.open = me.open_requests; S.stand = null; if (me.must_change) mustChange(); else guarded(route, null, []); }
async function route() {
  if (!S.me) return;
  let [v, id] = location.hash.slice(1).split('/'); if (!VIEWS[v] || !mayOpen(v)) v = 'kalender';
  if (dlg.open) { S.back = false; dlg.close(); }
  S.focus = +id || 0; S.view = v; S.seq++; await V[v]();
  const to = S.jump; S.jump = ''; if (to && v === 'kalender' && S.view === v && S.day === to) freshDay();
}
addEventListener('hashchange', () => { if (S.me && !S.me.must_change) guarded(route, null, []); });
/* Logo und Name führen zum Kalender mit dem heutigen Tag. Der Server sagt, welcher das ist. */
A.home = async () => {
  S.cfg = await api('GET', 'public/config'); look(); S.day = S.cfg.today; S.month = S.day.slice(0, 7); scrollTo(0, 0);
  if (S.view === 'kalender') await route(); else location.hash = 'kalender';
};
/* Zurück zum Kalender, so wie er zuletzt stand. Steht er schon da, geht es zum heutigen Tag. */
A.toCal = async () => { if (S.view === 'kalender') return A.home(); scrollTo(0, 0); location.hash = 'kalender'; };
const headBtns = h`<button class="ic lgo" data-do="toCal" aria-label="Zum Kalender" title="Zum Kalender">${icon('cal')}</button><button class="ic lgo" data-do="logout" aria-label="Abmelden" title="Abmelden">${icon('out')}</button>`;
/* Ohne Gästebuchung kommen keine neuen Anfragen. Der Punkt bleibt nur, solange noch eine offen ist oder ein Link dorthin führt. */
const menu = () => { const n = S.open; return h`${Object.entries(VIEWS).filter(([k]) => mayOpen(k) && (k !== 'anfragen' || S.cfg.booking || n > 0 || S.view === k)).map(([k, x]) => h`<a href="#${k}" class="${k === S.view && 'on'}" ${raw(k === S.view ? 'aria-current="page"' : '')}>${icon(x[1])}${x[0]}${k === 'anfragen' && n > 0 && h`<span class="n">${n}</span>`}</a>`)}`; };
function page(content, right = '') {
  redraw(h`<div class="app"><div class="side"><div class="hdr"><h1><button class="name" data-do="home" title="Zum aktuellen Tag">${logo('dark')}<span>${S.cfg.org}</span></button></h1>${headBtns}</div><nav>${menu()}</nav><div class="me row" style="padding:12px">${icon('user')}<div><b>${S.me.name}</b></div></div></div>
  <main class="main col" style="gap:26px"><div class="row bar"><div class="row sp wrap">${right || h`<h2>${VIEWS[S.view][0]}</h2>`}<div class="row">${themes()}</div></div>${headBtns}</div>${content}</main></div>`);
  const on = $('.side a.on'); if (on) $('.side nav').scrollLeft = on.offsetLeft - 60;
}

V.kalender = async () => {
  S.reload = V.kalender;
  const seq = S.seq, month = S.month, d = await api('GET', 'calendar?month=' + month);
  if (seq !== S.seq || month !== S.month || S.view !== 'kalender') return; // inzwischen weitergeblättert
  S.cal = d; S.train = d.training; S.names = d.names; S.open = d.open_requests;
  d.requests.forEach(r => { r.conflicts ??= []; });
  if (S.stand !== 'all' && !d.stands.some(s => s.id === S.stand)) S.stand = d.stands.length > 1 ? 'all' : d.stands[0].id;
  if (S.day.slice(0, 7) !== S.month) S.day = d.today.slice(0, 7) === S.month ? d.today : S.month + '-01';
  if (idle(S.day)) { const l = grid(S.month).filter(s => s.slice(0, 7) === S.month && !idle(s)); S.day = l.find(s => s > S.day) || l.at(-1) || S.day; }
  drawCalendar();
};
const picked = () => S.cal.stands.filter(s => S.stand === 'all' || s.id === S.stand);
function sum(day) {
  const l = picked().map(s => S.cal.days[s.id][day]), on = l.filter(x => x.status !== 'closed');
  const open = on.filter(x => x.status !== 'full').length;
  const off = l.filter(x => x.status === 'closed'), mine = new Set(picked().map(s => s.id));
  const tot = (list, k) => list.reduce((n, x) => n + x[k], 0), capped = on.filter(x => x.cap);
  return {
    status: !on.length ? 'closed' : !open ? 'full' : on.every(x => x.status === 'free') ? 'free' : 'partial', mixed: open > 0 && open < on.length,
    used: tot(capped, 'used'), cap: tot(capped, 'cap'), brim: capped.length > 0 && capped.every(x => x.used >= x.cap), // brim: an jedem offenen Stand sind alle Plätze belegt
    loose: tot(on.filter(x => !x.cap), 'used'), groups: tot(on, 'groups'), // loose: Stände ohne vorgegebene Plätze
    late: tot(off, 'events'), latePeople: tot(off, 'persons'), lateGroups: tot(off, 'groups'), vac: off.find(x => x.closure && !x.holiday)?.closure,
    reqs: S.cal.requests.filter(r => mine.has(r.stand_id) && r.start.slice(0, 10) === day).length,
  };
}
/* Zeichen am Datum eines Feiertags. Farbe und Größe stehen als Variablen an der Seite, in der Vorschau am Beispiel. */
const fx = (shape = S.cfg.holiday_mark.shape) => `fx fx-${shape}`;
function paintMark(el, m) { el.style.setProperty('--fx', m.color); el.style.setProperty('--fxs', m.size / 100); }
/* Feiertage im gezeigten Monat als Zeile unter dem Kalender. */
const feastList = (l, cls = '') => { const d = Object.entries(l).filter(([s]) => s.slice(0, 7) === S.month); return d.length > 0 && h`<p class="mut feasts ${cls}">${d.length > 1 ? 'Feiertage' : 'Feiertag'}: ${d.map(([s, n]) => `${+s.slice(8)}.${+s.slice(5, 7)}. ${n}`).join(', ')}</p>`; };
/* Benutzer erscheinen mit Vornamen, bei gleichen Vornamen mit Anfangsbuchstaben des Nachnamens. */
const byId = id => S.cal.users.find(u => u.id === id);
function first(u) {
  const part = n => n.trim().split(/\s+/), [f, ...rest] = part(u.name);
  if (f.endsWith('.')) return u.name; // „S. Meier“ hat keinen Vornamen
  return rest.length && S.cal.users.some(o => o.id !== u.id && part(o.name)[0].toLowerCase() === f.toLowerCase()) ? `${f} ${rest.at(-1)[0]}.` : f;
}
const runOn = (id, d) => S.cal.away.find(r => r.user === id && r.first <= d && d <= r.last);
const shut = d => S.cal.stands.every(s => S.cal.days[s.id][d].status === 'closed');
/* An geschlossenen Tagen bleiben Namen ausgeblendet. */
const awayOn = d => shut(d) ? [] : S.cal.users.filter(u => runOn(u.id, d));
/* Für den Stand an diesem Tag eingetragene Person. Sie gilt für alle Termine ohne eigene Angabe. */
const dutyOf = (id, d) => S.cal.duty.find(x => x.stand_id === id && x.date === d)?.user_id;
const dutyNow = (id, d) => d === S.day && S.draft && id in S.draft.duty ? +S.draft.duty[id] || undefined : dutyOf(id, d); // mit noch nicht Gespeichertem
const respOf = e => byId(e.resp) || byId(dutyOf(e.stand_id, e.start.slice(0, 10)));
/* Verantwortliche für Stände und Termine eines Tages. none: ein noch nicht vergangener Termin hat niemanden. */
function respOn(d, stands = picked()) {
  const l = stands.flatMap(s => { const { evs, ups } = eventsOn(s.id, d); return [...evs, ...ups]; });
  return { who: S.cal.users.filter(u => l.some(e => respOf(e) === u) || stands.some(s => dutyOf(s.id, d) === u.id)), none: l.some(orphan) };
}
/* Handy: eine Zeile je Stand mit den Punkten der Verantwortlichen und dem Status als Linie. Die Reihenfolge bleibt immer gleich. */
function lines(d) {
  const l = picked().map(s => ({ st: S.cal.days[s.id][d].status, ...respOn(d, [s]) })), dots = r => r.who.length > 0 || r.none, open = l.some(r => r.st !== 'closed');
  const rows = open ? l : l.filter(dots), wide = rows.some(dots);
  return rows.length > 0 && h`<span class="lns">${rows.map(r => h`<span>${wide && h`<span class="dts">${r.who.slice(0, 3).map(u => h`<i style="background:${u.color}"></i>`)}${r.none && h`<i class="no"></i>`}</span>`}${open && h`<b class="${r.st}"></b>`}</span>`)}</span>`;
}
/* Computer: je Stand erst die verantwortliche Person, dann der Status. So ist auch die Anzahl der offenen Stände zu sehen.
   Ist alles geschlossen, gibt es nur eine Zeile. */
function duo(d) {
  const on = picked().filter(s => S.cal.days[s.id][d].status !== 'closed'), rows = on.length ? on.map(s => ({ st: S.cal.days[s.id][d].status, ...respOn(d, [s]) })) : [{ st: 'closed', ...respOn(d) }];
  return h`<span class="duo">${rows.map(r => h`<span class="du">${r.who.slice(0, 3).map(u => h`<span class="pp rp" style="--u:${u.color};--ut:${inkOn(u.color)}">${icon('user')}<span>${first(u)}</span></span>`)}${r.none && h`<span class="pp rp no">${icon('user')}<span>Niemand</span></span>`}<span class="st ${r.st}">${SHORT[r.st]}</span></span>`)}</span>`;
}
/* Passt der Name nicht ins Feld, bleibt nur die farbige Figur. */
const fit = () => $$('.du').forEach(e => { e.classList.remove('tight'); e.classList.toggle('tight', e.scrollWidth > e.clientWidth); });
addEventListener('resize', fit); document.fonts.ready.then(fit);
/* Maus über einem Tag: Feiertag oder Urlaub, dazu Beschreibungen der Stände und Termine. Betrachter bekommen nur den ersten Teil. */
const tip = document.createElement('div'); tip.id = 'tip'; tip.setAttribute('role', 'tooltip'); tip.hidden = true; document.body.append(tip);
function showTip(g) {
  const d = g.dataset.d, off = [S.cal.holidays[d], sum(d).vac].filter(Boolean).join(', '), l = looker() ? [] : picked().map(s => { const { evs, ups } = eventsOn(s.id, d); return { s, n: noteOf(s.id, d)?.note, ev: [...evs, ...ups] }; }).filter(x => x.n || x.ev.length);
  if (!off && !l.length && !plans(d, picked()).length) return;
  tip.innerHTML = h`<div><b>${long(d)}</b>${trainInfo(d, picked())}${off && h`<p class="mut">${off}</p>`}</div>${l.map(x => h`<div><b class="tn">${x.s.name}</b>${x.n && h`<p class="pre">${x.n}</p>`}${x.ev.map(e => h`<p class="te" style="--u:${respOf(e)?.color || 'var(--line)'}"><b>${e.title}</b><br><span class="mut">${e.start.slice(11, 16)} bis ${e.end.slice(11, 16)} Uhr</span>${e.note && h`<br><span class="pre">${e.note}</span>`}</p>`)}</div>`)}`;
  tip.hidden = false;
  const r = g.getBoundingClientRect(), w = tip.offsetWidth, t = tip.offsetHeight;
  tip.style.left = Math.max(8, r.right + 8 + w < innerWidth ? r.right + 8 : r.left - w - 8) + 'px'; tip.style.top = Math.max(8, Math.min(r.top, innerHeight - t - 8)) + 'px';
}
for (const t of ['scroll', 'keydown']) addEventListener(t, () => { tip.hidden = true; }, true);
document.documentElement.addEventListener('pointerleave', () => { tip.hidden = true; });
document.addEventListener('pointerover', e => { if (e.pointerType !== 'mouse') return; const g = e.target.closest?.('.g[data-d]'); tip.hidden = true; if (g && !document.querySelector('dialog[open]')) showTip(g); });
const orphan = e => !respOf(e) && e.end.slice(0, 10) >= S.cal.today;
const noteOf = (id, d) => S.cal.notes.find(n => n.stand_id === id && n.date === d);
const noteBy = n => n ? `Zuletzt geändert von ${n.by_name} am ${stamp(n.changed)}` : '';
const span = r => `${de(r.first)} bis ${de(r.last)}`;
function drawCalendar() {
  const days = grid(S.month), tot = days.filter(d => d.slice(0, 7) === S.month).map(sum).reduce((a, x) => ({ used: a.used + x.used, cap: a.cap + x.cap, loose: a.loose + x.loose }), { used: 0, cap: 0, loose: 0 });
  const cells = days.map(s => {
    const x = sum(s), cls = ['g', s.slice(0, 7) !== S.month && 'out', s === S.day && 'sel', s === S.cal.today && 'today', idle(s) && 'idle', trCls(s, picked())].filter(Boolean).join(' ');
    const notes = picked().map(p => [p, noteOf(p.id, s)]).filter(n => n[1]), hint = notes.map(([p, n]) => picked().length > 1 ? `${p.name}: ${n.note}` : n.note).join('\n');
    const off = awayOn(s), duty = respOn(s), late = x.lateGroups ? x.latePeople ? people(x.latePeople) : groups(x.lateGroups, 0) : '';
    const say = [NAMES[x.status], x.mixed && mixName(S.cal.stands), S.cfg.load && x.cap && `${x.used} von ${x.cap} Plätzen belegt`, S.cfg.load && x.loose && people(x.loose), x.late && `${count(x.late, 'Termin', 'Termine')} trotz Schließung`, late && `${late} trotz Schließung angemeldet`, x.reqs && count(x.reqs, 'offene Anfrage', 'offene Anfragen'), S.cal.holidays[s] && `Feiertag: ${S.cal.holidays[s]}`, x.vac && `Urlaub: ${x.vac}`, off.length > 0 && `keine Zeit: ${off.map(first).join(', ')}`, duty.who.length > 0 && `verantwortlich: ${duty.who.map(first).join(', ')}`, duty.none && 'ein Termin ohne verantwortliche Person', notes.length > 0 && 'mit Beschreibung'].filter(Boolean).join(', ');
    return h`<button class="${cls}" ${raw(idle(s) ? 'aria-disabled="true" tabindex="-1"' : 'data-do="day"')} data-d="${s}" aria-label="${long(s)}, ${say}">${x.vac && h`<u class="vac"></u>`}<span class="hd"><b class="${S.cal.holidays[s] && fx()}">${+s.slice(8)}</b>${off.length > 0 && h`<span class="aw" title="Keine Zeit: ${off.map(first).join(', ')}">${off.slice(0, 3).map(u => h`<s style="--u:${u.color};--ut:${inkOn(u.color)}">${first(u)}</s>`)}${off.length > 3 && h`<span>+${off.length - 3}</span>`}</span>`}</span>${S.cal.holidays[s] && h`<span class="hol">${S.cal.holidays[s]}</span>`}${lines(s)}${duo(s)}<span class="inf">${x.late > 0 && h`<span class="pp bad">${icon('warn')}${count(x.late, 'Termin', 'Termine')}</span>`}${late && h`<span class="pp bad">${icon('warn')}${late}</span>`}${S.cfg.load && x.loose > 0 && h`<span class="pp plain">${people(x.loose)}</span>`}${x.reqs > 0 && h`<span class="pp ask">${count(x.reqs, 'Anfrage', 'Anfragen')}</span>`}${notes.length > 0 && h`<span class="pp nt">${noteIcon}</span>`}</span>${S.cfg.load && x.cap > 0 && h`<span class="m">${x.used} / ${x.cap} Pers.<u><u class="${x.brim && 'brim'}" style="width:${Math.min(100, Math.round(x.used / x.cap * 100))}%"></u></u></span>`}</button>`;
  });
  const load = !S.cfg.load ? '' : tot.cap ? h`<span class="occ"><b>${Math.round(tot.used / tot.cap * 100)} % belegt</b> <span class="mut">(${tot.used} von ${tot.cap} Personen)</span></span>` : h`<span class="occ"><b>${people(tot.loose)}</b> <span class="mut">${S.me.role === 'admin' && '(Plätze je Stand unter „Stände“ vorgeben)'}</span></span>`;
  page(h`${tabs(S.cal.stands, true)}<div class="ph">${slider(S.cal.stands)}${load && h`<p>${load}</p>`}</div><div class="split"><div><div class="wdg mut ${S.cfg.weeks && 'kw'}">${weekHead()}${WD.map(w => h`<span>${w}</span>`)}</div><div class="grid ${S.cfg.weeks && 'kw'}">${withWeeks(days, cells)}</div>${feastList(S.cal.holidays, 'small')}<p class="mut hold">${!looker() && 'Zum Bearbeiten lange auf den Tag tippen. '}Wischen wechselt den Monat.</p></div><div class="col" id="day">${dayInfo()}</div></div>`,
    h`<div class="row wrap"><h2>${monthName(S.month)}</h2>${nav()}${load}</div>`);
  if (dlg.open && $('.dayw', dlg)) openDay();
  fit();
}
/* Fenster mit allem zu einem Tag. Änderungen sammelt S.draft, gespeichert wird erst mit „Speichern“. Termine und
   Anfragen speichern für sich, danach kehrt die Ansicht mit den gesammelten Änderungen hierher zurück (S.back). */
const draft = () => S.draft ||= { status: {}, seats: {}, mine: {}, note: {}, duty: {}, train: {}, away: {}, ranges: [] };
const pending = () => !!S.draft && Object.values(S.draft).some(v => Object.keys(v).length);
function openDay() {
  const at = dlg.scrollTop, on = dlg.contains(document.activeElement) && document.activeElement.dataset, key = on && (on.chg ? `[data-chg="${on.chg}"]` : on.do ? `[data-do="${on.do}"]` : '') + (on.k ? `[data-k="${on.k}"]` : '') + (on.id ? `[data-id="${on.id}"]` : '') + (on.all ? '[data-all]' : '');
  open(h`<div class="col dayw">${dayPanel()}<div class="acts"><button class="b p" data-do="apply">Speichern</button><button class="b o" data-do="discard">Abbrechen</button></div></div>`);
  if (key) $(key, dlg)?.focus({ preventScroll: true });
  const t = $('.tbs', dlg); // Schieber von der alten Stelle aus gleiten lassen
  if (t) { const to = t.style.getPropertyValue('--i'); if (S.tabAt != null) { t.style.setProperty('--i', S.tabAt); void t.offsetWidth; t.style.setProperty('--i', to); } S.tabAt = to; reveal(t); }
  dlg.scrollTop = at;
}
const freshDay = () => { if (looker()) return; S.draft = null; S.trOpen = false; S.tabAt = null; S.tab = S.stand === 'all' ? null : S.stand; openDay(); };
A.tab = d => { S.tab = d.id === 'all' ? 'all' : +d.id; openDay(); };
A.discard = () => { const p = pending(); S.draft = null; dlg.close(); if (p) toast('Änderungen verworfen'); };
A.apply = async () => {
  const wrong = Object.keys(draft().seats).find(id => statusOf(id) === 'partial' && !/^\d{0,4}$/.test(draft().seats[id]));
  if (wrong && S.tab !== +wrong) { S.tab = +wrong; openDay(); }
  const bad = $$('[data-chg=seats]', dlg).find(i => !i.checkValidity()); if (bad) { bad.reportValidity(); return; }
  if (!pending()) { dlg.close(); return; }
  const D = draft(), date = S.day, free = [], noted = Object.keys(D.note); let merged = false;
  S.busy = true;
  try { // Gespeichertes fällt aus dem Entwurf heraus, nach einem Fehler bleibt nur der Rest stehen.
    for (const id of noted) { merged = (await api('PUT', 'note', { date, stand: +id, note: D.note[id].v, old: D.note[id].old })).merged || merged; delete D.note[id]; }
    for (const u of new Set(Object.values(D.duty))) { // Stände derselben Person zusammen, dann kommt nur eine E-Mail
      const ids = Object.keys(D.duty).filter(id => D.duty[id] === u); await api('PUT', 'duty', { date, stands: ids.map(Number), user: +u || null }); ids.forEach(id => delete D.duty[id]);
    }
    for (const id of new Set([...Object.keys(D.status), ...Object.keys(D.seats), ...Object.keys(D.mine)])) {
      const x = S.cal.days[id][date], status = statusOf(id);
      if (id in D.status || D.mine[id] || status === 'partial') free.push(...(await api('PUT', 'day', { date, status: status || null, stands: [+id], ...status === 'partial' && { persons: Number(D.seats[id] ?? x.extra ?? 0) } })).notes);
      delete D.status[id]; delete D.seats[id]; delete D.mine[id];
    }
    // Nach dem Status, denn ein wieder stattfindendes Training kann die Freigabe beenden
    for (const k of Object.keys(KINDS)) for (const on of [true, false]) {
      const keys = Object.keys(D.train).filter(x => x.startsWith(k + '-') && D.train[x] === on); if (!keys.length) continue;
      await api('PUT', 'training-off', { date, kind: k, on, stands: keys.map(x => +x.split('-')[1]) }); keys.forEach(x => delete D.train[x]);
    }
    for (const id of Object.keys(D.away)) { const v = D.away[id]; await api('PUT', 'absence', { date, on: v === true, whole: v === 'all', user: +id }); delete D.away[id]; }
    while (D.ranges.length) { const x = D.ranges[0]; await api('PUT', 'absence', { date: x.first, until: x.last, on: true, user: x.user }); D.ranges.shift(); }
    S.draft = null; dlg.close();
  } finally { S.busy = false; await V.kalender(); }
  toast(merged ? 'Gespeichert. Jemand hat eine Beschreibung gleichzeitig geändert, beide Fassungen stehen jetzt untereinander.' : 'Änderungen gespeichert');
  const l = free.filter(n => !noted.includes(String(n.stand_id))); // gerade erst geschriebene Beschreibungen bleiben
  if (l.length) { await dropNotes(l); await V.kalender(); }
};
/* Schieber mit Finger oder Maus ziehen. Er rastet beim nächsten wählbaren Stand ein. */
let drag = null;
document.addEventListener('pointerdown', e => { const t = e.target.closest?.('.tbs:not(.many)'); drag = t && e.isPrimary && e.button === 0 ? { t, x: e.clientX } : null; });
document.addEventListener('pointermove', e => {
  if (!drag || !drag.on && Math.abs(e.clientX - drag.x) < 7) return;
  const { t } = drag, b = t.getBoundingClientRect(), n = $$('.tb', t).length;
  if (!drag.on) { drag.on = true; t.setPointerCapture(e.pointerId); t.classList.add('drag'); }
  drag.i = Math.max(0, Math.min(n - 1, (e.clientX - b.left) / b.width * n - .5)); t.style.setProperty('--i', drag.i);
});
['pointerup', 'pointercancel'].forEach(k => document.addEventListener(k, () => {
  const d = drag; drag = null; if (!d?.on) return;
  const near = $$('.tb', d.t).map((b, i) => [Math.abs(i - d.i), b]).filter(([, b]) => !b.disabled).sort((x, y) => x[0] - y[0])[0];
  if (!dlg.contains(d.t)) { // Monatsansicht
    d.t.classList.remove('drag');
    guarded(() => A.stand(near && k === 'pointerup' ? near[1].dataset : { id: String(S.stand) }), null, []); return;
  }
  S.tabAt = d.i; if (near && k === 'pointerup') A.tab(near[1].dataset); else openDay();
}));
/* Tipp neben das Fenster: im Kalender und bei Rückfragen schließen, ohne zu speichern. Der Druck muss schon außerhalb
   beginnen, sonst schlösse auch das Markieren von Text. Andere Fenster bleiben offen, sie zeigen z. B. Startpasswörter. */
let outside = false;
const beside = e => { const b = dlg.getBoundingClientRect(); return e.target === dlg && (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom); };
document.addEventListener('pointerdown', e => { outside = dlg.open && beside(e); }, true);
const dismiss = () => { if (S.busy) return; if (answer) dlg.close(); else if ($('.dayw', dlg)) A.discard(); else A.back(); };
dlg.addEventListener('click', e => { if (outside && beside(e) && (answer || S.view === 'kalender')) dismiss(); outside = false; });
dlg.addEventListener('cancel', e => { if (e.target === dlg && !answer && S.view === 'kalender') { e.preventDefault(); dismiss(); } });
const leave = () => { S.back = dlg.open && !!$('.dayw', dlg); };
async function done() { await V[S.view](); if (S.back && S.view === 'kalender') openDay(); S.back = false; }
A.back = () => { if (S.back) { S.back = false; openDay(); } else dlg.close(); };
function eventsOn(id, d) {
  const next = add(d, 1), all = S.cal.events.filter(e => e.stand_id === id && e.start < next && (e.end > d + 'T00:00' || e.start >= d));
  return { evs: all.filter(e => !e.signup), ups: all.filter(e => e.signup) };
}
/* Freigegeben sind Stände, die an dem Wochentag angehakt sind oder deren Training ausfällt. Andere erscheinen nur, wenn dort etwas eingetragen ist. */
const released = (id, d) => { const x = S.cal.days[id]?.[d]; if (x) return x.released; const t = S.cal.hours[wday(d)]; return t.open && !(t.off || []).includes(id); };
const asksOn = (id, d) => S.cal.requests.filter(r => r.stand_id === id && r.start.slice(0, 10) === d);
const holds = (id, d) => { const { evs, ups } = eventsOn(id, d); return released(id, d) || evs.length > 0 || ups.length > 0 || asksOn(id, d).length > 0 || !!noteOf(id, d); };
/* Ohne eigene Termine gibt es an nicht freigegebenen Tagen ohne Einträge nichts zu tun, sie sind dann nicht wählbar. */
const idle = d => !plans(d, S.cal.stands).length && !S.cal.own_events && !S.cal.stands.some(s => holds(s.id, d));
const shown = d => picked().filter(s => holds(s.id, d));
const notShown = d => shown(d).length ? '' : h`<p class="mut">${S.stand === 'all' || !S.cal.hours[wday(d)].open ? `${NAMES.closed}, kein buchbarer Wochentag.` : NAMES.closed + ', der Stand ist an diesem Wochentag nicht freigegeben.'}</p>`;
const tag = u => h`<span class="who"><u style="--u:${u.color}"></u>${u.name}</span>`;
const reqLink = e => h`<a href="#anfragen/${e.request}">Anfrage öffnen</a>`;
/* Terminzeile, im Fenster zum Antippen. Strich und Name zeigen, wer verantwortlich ist, klein darunter, wer eingetragen oder bestätigt hat. */
function eventRow(e, edit) {
  const d = S.day, next = add(d, 1), u = respOf(e), by = byId(e.by_user)?.name || e.by_name, sub = [e.signup && 'Anmeldung', e.persons > 0 && people(e.persons), e.recurring && 'Serie', e.note !== people(e.persons) && e.note].filter(Boolean).join(' · ');
  const c = h`<span><b>${e.all_day ? 'Ganztägig' : e.start < d ? '00:00' : e.start.slice(11)}</b>${!e.all_day && h`<br><small class="mut">bis ${e.end >= next ? '24:00' : e.end.slice(11)}</small>`}</span><i ${u && raw(`style="background:${esc(u.color)}"`)}></i><span><b>${e.title}</b>${sub && h`<br><small class="mut">${sub}</small>`}${u ? h`<br><span class="who"><u style="--u:${u.color}"></u>Verantwortlich: ${u.name}</span>${runOn(u.id, d) && h`<br><small class="err">Hat an diesem Tag keine Zeit</small>`}` : orphan(e) && h`<br><small class="err">Niemand verantwortlich</small>`}${by && h`<br><small class="mut">${e.external ? 'Bestätigt' : 'Eingetragen'} von ${by}</small>`}</span>`;
  const link = e.request && h`<p class="rq">${reqLink(e)}</p>`;
  return edit ? h`<button class="ev" data-do="event" data-i="${S.cal.events.indexOf(e)}">${c}</button>${link}` : h`<div class="ev">${c}</div>${link}`;
}
/* Von Hand gesetzter Status, dargestellt wie ein Termin. Ältere Einträge ohne Person lassen sich im Fenster übernehmen. */
function manualRow(x, id) {
  if (!x.manual || id && id in draft().status) return '';
  const u = byId(id && draft().mine[id] ? S.me.id : x.by), seats = x.manual === 'partial' && x.extra > 0;
  return h`<div class="ev"><span><b>Ganzer Tag</b></span><i ${u && raw(`style="background:${esc(u.color)}"`)}></i><span><b>${NAMES[x.manual]}</b>${seats && h`<br><small class="mut">${people(x.extra)}</small>`}${u ? h`<br>${tag(u)}` : id && h`<br><button type="button" class="lnk" data-do="mine" data-id="${id}">Mir zuordnen</button>`}</span></div>`;
}
A.mine = d => { draft().mine[d.id] = true; openDay(); };
/* Genau eine Person kümmert sich um den Termin und bekommt die Erinnerung. */
const nobody = (sid, d) => { const u = byId(dutyNow(sid, d)); return u ? `${u.name} (für den Stand eingetragen)` : 'Niemand'; };
const respIn = (id, attrs, sid, d) => h`<label>Verantwortlich<select ${raw(attrs)}><option value="">${nobody(sid, d)}</option>${crew(id).map(u => h`<option value="${u.id}" ${raw(u.id === id ? 'selected' : '')}>${u.name}</option>`)}</select></label>`;
const dayEvents = (x, evs, ups, edit) => h`<div>${evs.length ? evs.map(e => eventRow(e, edit)) : !ups.length && !x.manual && h`<p class="mut">Keine Termine</p>`}</div>${ups.length > 0 && h`<div><p><b>Angemeldet: ${groups(x.groups, x.persons)}</b></p>${ups.map(e => eventRow(e, edit))}</div>`}`;
/* Informationen zum gewählten Tag, nur zur Ansicht. */
function dayInfo() {
  const d = S.day, t = S.cal.hours[wday(d)], off = awayOn(d);
  return h`<div><h2>${long(d)}</h2>${trainInfo(d, picked())}${S.cal.holidays[d] && h`<p class="mut">Feiertag: ${S.cal.holidays[d]}</p>`}${off.length > 0 && h`<p class="nms">Keine Zeit: ${off.map(u => h`<s class="nm" style="--u:${u.color};--ut:${inkOn(u.color)}">${u.name}</s>`)}</p>`}</div>${notShown(d)}${shown(d).map(s => {
    const x = S.cal.days[s.id][d], n = noteOf(s.id, d), { evs, ups } = eventsOn(s.id, d), asks = asksOn(s.id, d), free = released(s.id, d);
    const why = x.status !== 'closed' || x.manual ? '' : free ? x.closure : 'An diesem Wochentag geschlossen';
    const lines = [S.cfg.load && x.cap > 0 && x.status !== 'closed' && `${x.used} von ${x.cap} Personen${x.manual === 'full' || x.nobody ? `, davon ${x.real} angemeldet` : ''}`, x.status !== 'closed' && `Schießzeit ${t.from} bis ${t.to} Uhr`, why, x.nobody && 'Alle Benutzer haben keine Zeit'].filter(Boolean);
    return h`<section class="stand"><div class="row sp"><h3>${s.name}</h3><span class="badge st ${x.status}">${free ? NAMES[x.status] : 'Nicht freigegeben'}</span></div>${lines.length > 0 && h`<p class="mut pre">${lines.join('\n')}</p>`}${dutyLine(s.id, d)}${manualRow(x)}${n && h`<div><p class="pre"><b>Beschreibung:</b> ${n.note}</p><small class="mut">${noteBy(n)}</small></div>`}
    ${asks.length > 0 && h`<div><p><b>${count(asks.length, 'offene Anfrage', 'offene Anfragen')}</b></p>${asks.map(r => h`<p>${r.name}${r.persons > 0 && `, ${people(r.persons)}`}</p>`)}</div>`}${dayEvents(x, evs, ups)}</section>`;
  })}${!looker() && h`<p class="mut dbl">Zum Bearbeiten doppelt auf den Tag klicken.</p>`}`;
}
const busyHint = (u, d) => u && runOn(u.id, d) && h`<small class="err">${u.name} hat an diesem Tag keine Zeit</small>`;
const usable = (id, d) => holds(id, d) || plans(d, S.cal.stands.filter(s => s.id === id)).length > 0;
const dutyLine = (id, d) => { const u = byId(dutyNow(id, d)); return u && h`<div><span class="who"><u style="--u:${u.color}"></u>Verantwortlich: ${u.name}</span>${runOn(u.id, d) && h`<br>${busyHint(u, d)}`}</div>`; };
/* Auswahl im Tagesfenster. id fehlt im Reiter „Alle“. */
function dutyBox(ids, d, id) {
  const vals = new Set(ids.map(i => dutyNow(i, d) || '')), now = vals.size === 1 ? [...vals][0] : '-';
  return h`<label>${id ? 'Verantwortlich' : 'Verantwortlich für alle Stände'}<select ${raw(id ? `data-chg="duty" data-id="${+id}"` : 'data-chg="allDuty"')}>${now === '-' && h`<option value="-" selected>Unterschiedlich</option>`}<option value="" ${raw(now === '' ? 'selected' : '')}>Niemand</option>${crew(now).map(u => h`<option value="${u.id}" ${raw(u.id === now ? 'selected' : '')}>${u.name}</option>`)}</select></label>${busyHint(byId(now), d)}`;
}
const statusOf = id => draft().status[id] ?? (S.cal.days[id][S.day].manual || '');
/* Reiter je Stand. Nicht freigegebene sind grau und nur wählbar, wenn dort trotzdem etwas eingetragen ist. */
const touched = id => Object.keys(KINDS).some(k => `${k}-${id}` in draft().train) || ['status', 'seats', 'mine', 'note', 'duty'].some(k => id in draft()[k]);
function dayTabs(d) {
  const l = S.cal.stands; if (l.length < 2) return '';
  const tab = (id, name, off, dead) => {
    const n = id === 'all' ? 0 : asksOn(id, d).length;
    return h`<button type="button" class="tb ${off && 'gone'}" data-do="tab" data-id="${id}" aria-pressed="${S.tab === id}" ${raw(dead ? 'disabled' : '')} ${off && raw('title="An diesem Wochentag nicht freigegeben"')}>${twoLines(name, id !== 'all' && touched(id) && h`<i class="dot" title="Noch nicht gespeichert"></i>`)}${n > 0 && h`<small>${count(n, 'Anfrage', 'Anfragen')}</small>`}</button>`;
  };
  const none = !l.some(s => released(s.id, d));
  const at = S.tab === 'all' ? l.length : l.findIndex(s => s.id === S.tab), grey = at >= 0 && at < l.length && !released(l[at].id, d);
  return h`<div class="tbs ${l.length > 4 && 'many'} ${grey && 'grey'}" style="--n:${l.length + 1};--i:${Math.max(at, 0)}" role="group" aria-label="Stand">${at >= 0 && h`<i class="knob"></i>`}${l.map(s => tab(s.id, s.name, !released(s.id, d), !usable(s.id, d)))}${tab('all', 'Alle', none, none && !plans(d, l).length)}</div>`;
}
function dayPanel() {
  const d = S.day, l = S.cal.stands, free = l.filter(s => released(s.id, d));
  if (l.length < 2 || !(S.tab === 'all' ? free.length || plans(d, l).length : l.some(s => s.id === S.tab) && usable(S.tab, d))) S.tab = (free[0] || l.find(s => usable(s.id, d)))?.id;
  const all = S.tab === 'all', asks = S.cal.requests.filter(r => r.start.slice(0, 10) === d && (all || r.stand_id === S.tab));
  return h`<div><h2>${long(d)}</h2>${S.cal.holidays[d] && h`<p class="mut">Feiertag: ${S.cal.holidays[d]}</p>`}${S.cal.stands.some(s => released(s.id, d)) && h`<p class="mut">${S.cal.hours[wday(d)].from} Uhr - ${S.cal.hours[wday(d)].to} Uhr</p>`}${trainInfo(d, S.cal.stands, true)}</div>${dayTabs(d)}
  ${S.cal.own_events && h`<div><button class="b o" data-do="newEvent">${icon('plus')}Termin an diesem Tag</button></div>`}
  ${asks.map((r, i) => h`<section class="stand">${!i && h`<h3>Offene Anfragen</h3>`}${requestInfo(r)}</section>`)}
  ${!S.tab ? h`<p class="mut">${NAMES.closed}, kein buchbarer Wochentag.</p>` : all ? allBox(d, free) : standBox(l.find(s => s.id === S.tab), d)}
  ${awayBox(d)}`;
}
const statusOptions = now => Object.entries(NAMES).map(([k, n]) => h`<option value="${k}" ${raw(now === k ? 'selected' : '')}>${n}</option>`);
/* Reiter „Alle“: ein Status für alle freigegebenen Stände, darunter die Übersicht. */
function allBox(d, free) {
  const vals = new Set(free.map(s => statusOf(s.id))), now = vals.size === 1 ? [...vals][0] : '-';
  return h`<section class="stand">${free.length > 0 && h`<label>Status für alle Stände<select data-chg="allStatus">${now === '-' && h`<option value="-" selected>Unterschiedlich</option>`}<option value="" ${raw(now === '' ? 'selected' : '')}>Automatisch</option>${statusOptions(now)}</select></label>${dutyBox(free.map(s => s.id), d)}`}${trainBox(S.cal.stands, d)}${free.length > 0 && allNote(free, d)}</section>
  ${S.cal.stands.filter(s => holds(s.id, d)).map(s => {
    const x = S.cal.days[s.id][d], { evs, ups } = eventsOn(s.id, d), ok = released(s.id, d), st = !(s.id in draft().status) ? x.status : statusOf(s.id) || x.auto, note = draft().note[s.id]?.v ?? noteOf(s.id, d)?.note;
    return h`<section class="stand"><div class="row sp"><h3>${s.name}</h3><span class="badge st ${ok ? st : 'closed'}">${ok ? NAMES[st] : 'Nicht freigegeben'}</span></div>${ok && S.cfg.load && x.cap > 0 && h`<p class="mut">${x.used} von ${x.cap} Personen</p>`}${ok && dutyLine(s.id, d)}<p class="pre" data-show="${s.id}" ${raw(note ? '' : 'hidden')}><b>Beschreibung:</b> <span>${note}</span></p>${dayEvents(x, evs, ups, true)}</section>`;
  })}`;
}
/* Aufklappbar. Haken weg: Das Training fällt an diesem Tag auf dem Stand aus. */
function trainBox(st, d) {
  const l = plans(d, st, true), out = l.filter(t => t.out.length);
  const soon = S.cal.hours[wday(d)].open ? st.filter(s => !released(s.id, d) && (S.cal.hours[wday(d)].sub || []).includes(s.id) && out.some(t => t.out.includes(s)) && !l.some(t => t.l.includes(s))) : [];
  return l.length > 0 && h`<details class="tro" ${raw(S.trOpen ? 'open' : '')}><summary>Schießzeiten${out.length ? h`<small class="bad">${out.map(t => `${t.name} fällt aus${t.l.length ? `: ${t.out.map(s => s.name).join(', ')}` : ''}`).join(', ')}</small>` : h`<small class="mut">${l.map(t => t.name).join(', ')}</small>`}</summary><div>${l.map(t => h`<label class="chk"><input type="checkbox" data-chg="train" data-k="${t.k}" data-id="${st.length > 1 ? 'all' : st[0].id}" ${raw(t.l.length ? 'checked' : '')}><span>${t.name} findet statt<br><small class="mut">${t.from} bis ${t.to} Uhr</small></span></label>`)}${soon.length > 0 && h`<small class="mut">Nach dem Speichern an diesem Tag buchbar: ${soon.map(s => s.name).join(', ')}</small>`}</div></details>`;
}
dlg.addEventListener('toggle', e => { if (e.target.matches('.tro')) S.trOpen = e.target.open; }, true);
function standBox(s, d) {
  const x = S.cal.days[s.id][d], { evs, ups } = eventsOn(s.id, d), now = statusOf(s.id);
  if (!released(s.id, d)) return h`<section class="stand"><div><h3>${s.name}</h3><p class="mut">An diesem Wochentag nicht freigegeben.</p></div>${trainBox([s], d)}${noteOf(s.id, d) && noteBox(s.id, d)}${dayEvents(x, evs, ups, true)}</section>`;
  return h`<section class="stand"><div><h3>${s.name}</h3>${S.cfg.load && x.cap > 0 && h`<p class="mut">${x.used} von ${x.cap} Personen${(x.manual === 'full' || x.nobody) && `, davon ${x.real} angemeldet`}</p>`}${x.nobody && h`<p class="mut">${NAMES.full}, weil alle Benutzer keine Zeit haben.</p>`}</div><label>Status<select data-chg="status" data-id="${s.id}"><option value="">Automatisch</option>${statusOptions(now)}</select></label>
  ${now === 'partial' && h`<label>Belegte Plätze (Personen, zusätzlich zu Anmeldungen)<input type="number" inputmode="numeric" min="0" max="9999" step="1" data-chg="seats" data-id="${s.id}" value="${draft().seats[s.id] ?? (x.extra || '')}" placeholder="freiwillig"></label>${x.manual === now && x.status === 'full' && !x.nobody && h`<p class="mut">Alle Plätze sind belegt, öffentlich steht der Tag auf „${NAMES.full}“.</p>`}`}
  ${dutyBox([s.id], d, s.id)}${manualRow(x, s.id)}${trainBox([s], d)}${noteBox(s.id, d)}${dayEvents(x, evs, ups, true)}</section>`;
}
/* „Keine Zeit“: jeder für sich, Administratoren auch für andere. */
function awayBox(d) {
  const all = [byId(S.me.id), ...S.me.role === 'admin' ? crew().filter(u => u.id !== S.me.id) : []].filter(Boolean), off = awayOn(d).map(u => u.id);
  return h`<section class="stand"><h3>Keine Zeit</h3>${shut(d) ? h`<p class="mut">An diesem Tag ist geschlossen.</p>` : all.map(u => {
    const r = runOn(u.id, d);
    const v = draft().away[u.id], out = (all, t) => h`<button class="b ${v === (all ? 'all' : 'day') ? 'p' : 'o'} s" data-do="unaway" data-id="${u.id}" ${all && raw('data-all="1"')} aria-pressed="${v === (all ? 'all' : 'day')}">${t}</button>`;
    if (r && r.first !== r.last) return h`<div class="run"><p>${tag(u)}<br>${span(r)}</p><div class="row wrap">${out(false, 'Nur diesen Tag austragen')}${out(true, 'Ganzen Zeitraum austragen')}</div></div>`;
    return h`<label class="chk"><input type="checkbox" data-chg="away" data-id="${u.id}" ${raw(v ?? !!r ? 'checked' : '')}><span>${tag(u)}</span></label>`;
  })}
  ${S.me.role !== 'admin' && off.some(i => i !== S.me.id) && h`<p class="mut">Außerdem keine Zeit: ${awayOn(d).filter(u => u.id !== S.me.id).map(u => u.name).join(', ')}</p>`}
  ${draft().ranges.map((x, i) => h`<div class="run row sp"><p>${tag(byId(x.user))}<br>${span(x)} wird eingetragen</p><button class="ic red" data-do="unrange" data-id="${i}" title="Entfernen" aria-label="Zeitraum entfernen">${icon('trash')}</button></div>`)}
  <details><summary>Mehrere Tage eintragen</summary><form class="col" data-form="away">${all.length > 1 && h`<label>Benutzer<select name="user">${all.map(u => h`<option value="${u.id}">${u.name}</option>`)}</select></label>`}<div class="two"><label>Von${dateIn('sd', d, 'Von')}</label><label>Bis einschließlich${dateIn('ed', add(d, 7), 'Bis einschließlich')}</label></div><p class="err" role="alert"></p><div><button class="b o s">Hinzufügen</button></div></form></details></section>`;
}
F.away = async f => {
  const d = formData(f), first = isoDate(d.sd), last = isoDate(d.ed);
  if (!first || !last) throw new ApiError({ error: 'Bitte ein gültiges Datum eingeben, z. B. 24.12.2027.' }, 400);
  if (last < first || last > add(first, 366)) throw new ApiError({ error: 'Das Ende muss nach dem Beginn liegen, höchstens ein Jahr später.' }, 400);
  draft().ranges.push({ user: +(d.user || S.me.id), first, last }); openDay();
};
A.unrange = d => { draft().ranges.splice(+d.id, 1); openDay(); };
A.unaway = d => { const a = draft().away, v = d.all ? 'all' : 'day'; if (a[d.id] === v) delete a[d.id]; else a[d.id] = v; openDay(); };
/* Beschreibung je Stand. */
const noteNow = (id, d = S.day) => draft().note[id]?.v ?? (noteOf(id, d)?.note || '');
const setNote = (id, v) => { const D = draft(), old = D.note[id]?.old ?? (noteOf(id, S.day)?.note || ''); if (v === old) delete D.note[id]; else D.note[id] = { v, old }; };
/* Eine Beschreibung für alle freigegebenen Stände. Haben sie verschiedene, bleibt das Feld leer, bis jemand etwas schreibt. */
function allNote(free, d) {
  const l = free.map(s => noteNow(s.id, d)), same = l.every(x => x === l[0]);
  return h`<label>Beschreibung für alle Stände (nur intern)<textarea rows="5" maxlength="10000" data-note="all" ${!same && raw('data-mixed="1" placeholder="Die Stände haben verschiedene Beschreibungen. Ein Text hier ersetzt sie."')}>${same ? l[0] : ''}</textarea></label>`;
}
const noteBox = (id, d) => { const n = noteOf(id, d); return h`<label>Beschreibung (nur intern)<textarea rows="5" maxlength="10000" data-note="${id}">${draft().note[id]?.v ?? n?.note}</textarea><small class="mut">${noteBy(n)}</small></label>`; };
/* Änderungen im Tagesfenster vormerken. Was wieder dem gespeicherten Stand entspricht, fällt heraus. */
const keep = (part, id, v, saved) => { if (v === saved) delete draft()[part][id]; else draft()[part][id] = v; };
dlg.addEventListener('input', ({ target: t }) => {
  const id = t.dataset.note || t.dataset.id, D = draft();
  if (id === 'all' && t.dataset.note) {
    const free = S.cal.stands.filter(s => released(s.id, S.day));
    if (t.dataset.mixed) t.was ??= free.map(s => noteNow(s.id)); // wieder geleert: die einzelnen Beschreibungen bleiben
    free.forEach((s, i) => { setNote(s.id, t.was && !t.value.trim() ? t.was[i] : t.value); const p = $(`[data-show="${s.id}"]`, dlg); if (p) { p.hidden = !noteNow(s.id); $('span', p).textContent = noteNow(s.id); } });
  } else if (t.dataset.note) setNote(+id, t.value);
  if (t.dataset.chg === 'seats') keep('seats', id, t.value, String(S.cal.days[id][S.day].extra || ''));
});
dlg.addEventListener('change', ({ target: t }) => {
  const set = id => keep('status', id, t.value, S.cal.days[id][S.day].manual || '');
  if (t.dataset.chg === 'away') keep('away', t.dataset.id, t.checked, !!runOn(+t.dataset.id, S.day));
  if (t.dataset.chg === 'status') { set(t.dataset.id); openDay(); }
  const put = id => keep('duty', id, t.value, String(dutyOf(+id, S.day) || ''));
  if (t.dataset.chg === 'train') {
    const { k, id } = t.dataset, x = S.train[k][S.day];
    for (const i of id === 'all' ? [...x.stands, ...x.off] : [+id]) keep('train', `${k}-${i}`, t.checked, x.stands.includes(i));
    openDay();
  }
  if (t.dataset.chg === 'duty') { put(t.dataset.id); openDay(); }
  if (t.dataset.chg === 'allDuty' && t.value !== '-') { S.cal.stands.filter(s => released(s.id, S.day)).forEach(s => put(s.id)); openDay(); }
  if (t.dataset.chg === 'allStatus' && t.value !== '-') { S.cal.stands.filter(s => released(s.id, S.day)).forEach(s => set(s.id)); openDay(); }
  if (t.dataset.chg === 'resp') guarded(async () => {
    try { if (await forced(force => api('PUT', `events/${t.dataset.id}/resp`, { resp: +t.value || null, force }))) toast('Gespeichert'); } finally { await (dlg.open ? V.kalender() : done()); } // die Rückfrage ersetzt den Dialog
  }, null, []);
});

/* Klick und kurzer Tipp wählen den Tag aus. Das Tagesfenster öffnen Doppelklick, langer Tipp und Enter.
   Eigene Zeitmessung, weil das Feld nach dem ersten Klick neu gezeichnet wird. */
let pointer = '', last = { t: 0 }, press = null, pressed = false;
const release = () => { if (press) clearTimeout(press.timer); press = null; };
document.addEventListener('pointerdown', e => {
  pointer = e.pointerType; pressed = false; release();
  const b = e.target.closest?.('.g:not(.idle)');
  if (!b || pointer === 'mouse' || !e.isPrimary) return;
  press = { x: e.clientX, y: e.clientY, timer: setTimeout(() => {
    press = null; pressed = true; if (!looker()) navigator.vibrate?.(15);
    guarded(async () => { await showDay(b.dataset.d); freshDay(); }, null, []);
  }, 500) };
}, true);
document.addEventListener('pointermove', e => { if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > 10) release(); }, true);
['pointerup', 'pointercancel', 'scroll'].forEach(n => document.addEventListener(n, release, true));
// Nach einem langen Tipp weder das Kontextmenü zeigen noch den Klick beim Loslassen auswerten.
document.addEventListener('contextmenu', e => { if (pointer !== 'mouse' && e.target.closest?.('.g')) e.preventDefault(); });
document.addEventListener('click', e => { if (pressed) { pressed = false; e.preventDefault(); e.stopPropagation(); } }, true);
/* Waagerecht über den Kalender wischen blättert den Monat. Senkrecht scrollt weiterhin die Seite (touch-action). */
let swipe = null;
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const settle = el => { el.style.transform = el.style.opacity = ''; };
const glide = (el, from) => { settle(el); if (!calm.matches) el.animate([{ transform: `translateX(${from}px)`, opacity: .3 }, { transform: 'none', opacity: 1 }], { duration: 200, easing: 'ease-out' }); };
document.addEventListener('pointerdown', e => {
  if (swipe?.on) settle(swipe.el); // zweiter Finger: Zoomen statt Blättern
  const el = e.isPrimary && e.pointerType !== 'mouse' && !dlg.open && e.target.closest?.('main .cal,main .grid');
  swipe = el && !el.closest('.prev') ? { el, x: e.clientX, y: e.clientY, t: e.timeStamp, dx: 0 } : null;
}, true);
document.addEventListener('pointermove', e => {
  if (!swipe || !e.isPrimary) return;
  const dx = e.clientX - swipe.x, dy = e.clientY - swipe.y;
  if (!swipe.on) {
    if (Math.hypot(dx, dy) < 12) return;
    if (pressed || Math.abs(dx) < 1.5 * Math.abs(dy)) { swipe = null; return; }
    swipe.on = true;
  }
  swipe.dx = dx;
  if (!calm.matches) { swipe.el.style.transform = `translateX(${dx * .6}px)`; swipe.el.style.opacity = Math.max(.3, 1 - Math.abs(dx) / 400); }
}, true);
['pointerup', 'pointercancel'].forEach(k => document.addEventListener(k, e => {
  const s = swipe; if (!e.isPrimary) return;
  swipe = null; if (!s?.on) return;
  pressed = true; setTimeout(() => { pressed = false; }, 350); // das Loslassen wählt keinen Tag aus
  const far = Math.abs(s.dx);
  if (k === 'pointercancel' || far < 60 && !(far > 30 && e.timeStamp - s.t < 250)) { glide(s.el, s.dx * .6); return; }
  const n = s.dx < 0 ? 1 : -1; s.el.style.transform = ''; // am Platz auf den neuen Monat warten, damit der nächste Wischer trifft
  guarded(async () => {
    try { await A.month({ n }); } finally { settle(s.el); }
    const el = $('main .cal,main .grid'); if (el && !swipe?.on) glide(el, n * 90);
  }, null, []);
}, true));
async function showDay(day) {
  S.day = day;
  if (day.slice(0, 7) !== S.month) { S.month = day.slice(0, 7); await V.kalender(); } else drawCalendar();
}
document.addEventListener('keydown', () => { pointer = 'key'; }, true);
A.day = async d => {
  if (pointer === 'key') { await showDay(d.d); freshDay(); return; }
  const mouse = pointer === 'mouse', now = performance.now();
  if (mouse && now - last.t < 500 && (last.jump || last.d === d.d)) { const jump = last.jump; last = { t: 0 }; await jump; freshDay(); return; }
  last = { t: now, d: d.d };
  const jump = d.d.slice(0, 7) !== S.month, load = showDay(d.d);
  if (jump && mouse) { last.jump = load.catch(() => {}); guarded(() => load, null, []); } else await load; // Knopf nicht sperren, der zweite Klick soll ankommen
};
/* Ein Stand wurde auf frei gestellt: Beschreibungen auf Wunsch gleich mit löschen. */
async function dropNotes(l) {
  const name = n => S.cal.stands.find(s => s.id === n.stand_id)?.name, many = l.length > 1;
  if (!await ask(many ? 'Beschreibungen auch löschen?' : 'Beschreibung auch löschen?', l.map(n => `${name(n)}, ${short(n.date)}:\n${n.note}`).join('\n\n'), many ? 'Beschreibungen löschen' : 'Beschreibung löschen', '', many ? 'Beschreibungen behalten' : 'Beschreibung behalten')) return;
  let kept = false;
  for (const n of l) kept = (await api('PUT', 'note', { date: n.date, stand: n.stand_id, note: '', old: n.note })).merged || kept;
  toast(kept ? 'Eine Beschreibung wurde gerade geändert und deshalb behalten.' : many ? 'Beschreibungen gelöscht' : 'Beschreibung gelöscht');
}
/* Im Termindialog sind alle Stände wählbar, auch nicht freigegebene. */
const standLabel = (s, d) => s.name + (released(s.id, d) ? '' : ` (${WDL[wday(d)].toLowerCase()}s nicht freigegeben)`);
document.addEventListener('change', e => {
  const f = e.target.form, d = f?.dataset.form === 'event' && f.elements.sd && isoDate(f.elements.sd.value);
  if (d) $('[name=resp] option', f).textContent = nobody(+f.elements.stand.value, d);
  if (d) $$('[name=stand] option', f).forEach(o => { o.textContent = standLabel(S.cal.stands.find(s => s.id === +o.value), d); });
});
function eventForm(e) {
  const day = S.day, x = S.cal.hours[wday(day)], st = e?.stand_id ?? (S.back && S.tab > 0 ? S.tab : S.stand === 'all' ? (S.cal.stands.find(s => released(s.id, day)) || S.cal.stands[0]).id : S.stand);
  const from = e ? e.start : `${day}T${x.from}`, to = e ? e.end : `${day}T${hm(Math.min(mins(x.from) + 120, mins(x.to)))}`;
  open(h`<form class="col" data-form="event" data-id="${e?.id}"><h2>${e ? 'Termin bearbeiten' : 'Neuer Termin'}</h2>${e?.request && h`<p>${reqLink(e)}</p>`}<label>Titel<input name="title" required maxlength="200" value="${e?.title}"></label>
  <label>Stand<select name="stand">${S.cal.stands.map(s => h`<option value="${s.id}" ${raw(s.id === st ? 'selected' : '')}>${standLabel(s, from.slice(0, 10))}</option>`)}</select></label><label>Personen (freiwillig, zählt zur Belegung)<input name="persons" type="number" inputmode="numeric" min="0" max="999" step="1" value="${e?.persons || ''}"></label>
  ${[['Beginn', 's', from], ['Ende', 'e', to]].map(([n, k, v]) => h`<div class="two"><label>${n}${dateIn(k + 'd', v.slice(0, 10), n)}</label><label>Uhrzeit${timeIn(k + 't', v.slice(11, 16), n + ' Uhrzeit')}</label></div>`)}
  ${!e && h`<div class="two"><label>Wiederholen<select name="repeat"><option value="0">Nie</option><option value="1">Jede Woche</option><option value="2">Alle 2 Wochen</option><option value="4">Alle 4 Wochen</option></select></label><label>Bis einschließlich${dateIn('until', add(S.day, 84), 'Bis einschließlich')}</label></div>`}
  ${respIn(e ? e.resp : dutyNow(st, day) ? null : S.me.id, 'name="resp"', st, from.slice(0, 10))}<label>Beschreibung (nur intern)<textarea name="note" rows="5" maxlength="2000">${e?.note}</textarea></label><div class="acts"><p class="err" role="alert"></p><button class="b p">Speichern</button><button type="button" class="b o" data-do="back">Abbrechen</button>${e && h`<button type="button" class="b o d2" data-do="delEvent" data-id="${e.id}">Löschen</button>`}</div></form>`);
}
A.newEvent = () => { leave(); eventForm(); };
A.event = d => {
  leave();
  const e = S.cal.events[+d.i];
  if (!e.recurring && !e.all_day) return eventForm(e);
  open(h`<div class="col"><h2>${e.title}</h2><p>${range(e)}</p>${e.request && h`<p>${reqLink(e)}</p>`}${e.note && h`<p class="pre">${e.note}</p>`}<p class="mut">${e.recurring ? 'Das ist eine Serie. Einzelne Termine änderst du in der Kalender-App auf dem Handy.' : 'Ganztägige Termine änderst du in der Kalender-App auf dem Handy.'}</p>${respIn(e.resp, `data-chg="resp" data-id="${+e.id}"`, e.stand_id, e.start.slice(0, 10))}<div class="row wrap"><button class="b p" data-do="back">Schließen</button><button class="b o d2" data-do="delEvent" data-id="${e.id}" data-r="${e.recurring}">${e.recurring ? 'Ganze Serie löschen' : 'Löschen'}</button></div></div>`);
};
A.delEvent = async d => { if (!await ask('Termin löschen?', d.r === '1' ? 'Alle Termine dieser Serie werden gelöscht, auch auf den verbundenen Handys.' : 'Er wird auch auf den verbundenen Handys gelöscht.', 'Löschen')) return A.back(); await api('DELETE', 'events/' + d.id); toast('Termin gelöscht'); await done(); };
F.event = async f => {
  const d = formData(f), id = f.dataset.id;
  d.stand = +d.stand; d.repeat = +d.repeat || 0; d.persons = +d.persons || 0;
  d.resp = +d.resp || null;
  d.start = `${isoDate(d.sd)}T${d.st}`; d.end = `${isoDate(d.ed)}T${d.et}`; if (d.until) d.until = isoDate(d.until);
  try { await api(id ? 'PUT' : 'POST', id ? 'events/' + id : 'events', { ...d, force: f.dataset.force === '1' }); } catch (e) {
    if (!e.data?.conflicts) throw e;
    $('button.p', f).textContent = 'Trotzdem speichern'; f.dataset.force = '1';
    f.oninput = () => { delete f.dataset.force; $('button.p', f).textContent = 'Speichern'; $('.err', f).textContent = ''; f.oninput = null; };
    throw new ApiError({ error: `${e.message} ${e.data.conflicts.map(c => `${c.title}, ${range(c)}`).join('; ')}` }, 409);
  }
  dlg.close(); toast('Termin gespeichert');
  if (!(S.back && pending())) { S.day = d.start.slice(0, 10); S.month = S.day.slice(0, 7); }
  await done();
};

const requestHead = r => h`<div><b>${r.name}</b><br>${range(r)} · ${r.stand}${r.persons > 0 && ` · ${people(r.persons)}`}<br><span class="mut"><a href="mailto:${r.email}">${r.email}</a> · <a href="tel:${r.phone.replace(/[^+\d]/g, '')}">${r.phone}</a></span>${r.message && h`<p class="pre">${r.message}</p>`}</div>`;
const requestInfo = r => h`${requestHead(r)}${r.day_groups > 0 && h`<p>An diesem Tag schon angemeldet: ${groups(r.day_groups, r.day_persons)}</p>`}${r.objections.map(t => h`<p class="err">${t}</p>`)}${r.conflicts.length > 0 && h`<p class="${r.whole ? 'mut' : 'err'}">${r.whole ? 'Termine an diesem Tag' : 'Überschneidet sich mit'}: ${r.conflicts.map(c => `${c.title} (${c.start.slice(11)} bis ${c.end.slice(11)})`).join(', ')}</p>`}<div class="row"><button class="b p s" data-do="decide" data-id="${r.id}" data-a="confirm">Bestätigen</button><button class="b o s" data-do="decide" data-id="${r.id}" data-a="reject">Ablehnen</button></div>`;
V.anfragen = async () => {
  const seq = S.seq, l = (await api('GET', 'requests')).requests; if (seq !== S.seq) return;
  const o = l.filter(r => r.status === 'open'), done = l.filter(r => r.status !== 'open'); S.open = o.length;
  const info = requestHead, focus = S.focus; S.done = done; S.focus = 0;
  page(h`<div class="narrow">${focus > 0 && !l.some(r => r.id === focus) && h`<p class="note" role="status">Diese Anfrage wurde gelöscht.</p>`}<h3>Offen</h3>${o.length ? o.map(r => h`<div class="req" id="r${r.id}">${requestInfo(r)}</div>`) : h`<p class="mut" style="padding:12px 0">Keine offenen Anfragen.</p>`}
  ${done.length > 0 && h`<h3 style="padding-top:30px">Bearbeitet</h3>${done.map(r => h`<div class="req" id="r${r.id}">${info(r)}<b>${settled(r)}</b><div class="row wrap">${r.again && h`<button class="b p s" data-do="again" data-id="${r.id}">Doch bestätigen</button>`}<button class="b o s" data-do="delRequest" data-id="${r.id}">${r.event ? 'Kontakt und Termin löschen' : 'Kontaktdaten löschen'}</button></div></div>`)}`}</div>`);
  const hit = focus > 0 && $('#r' + focus); if (hit) { hit.classList.add('hit'); hit.scrollIntoView({ block: 'center' }); }
};
A.decide = async d => {
  leave();
  if (d.a === 'reject' && !await ask('Anfrage ablehnen?', 'Die anfragende Person erhält eine Absage per E-Mail, wenn der Versand eingerichtet ist.', 'Ablehnen')) return A.back();
  let r; if (!await forced(async force => { r = await api('POST', `requests/${d.id}/${d.a}`, { force }); })) return A.back();
  toast((d.a === 'confirm' ? 'Bestätigt und eingetragen.' : 'Abgelehnt.') + (r.mail ? ' E-Mail wird gesendet.' : ' Es ist kein E-Mail-Versand eingerichtet.')); await done();
};
A.again = async d => {
  const r = S.done.find(x => x.id === +d.id), warn = r.objections.length > 0;
  if (!await ask('Doch bestätigen?', `${r.name}\n${r.stand}\n${range(r)}\n\nDer Termin wird eingetragen. Die Person bekommt eine E-Mail, dass er entgegen der früheren Absage doch stattfindet.`, warn ? 'Trotzdem bestätigen' : 'Bestätigen', r.objections.map(t => h`<p class="err">${t}</p>`))) return;
  let o; if (!await forced(async force => { o = await api('POST', `requests/${d.id}/confirm`, { again: true, force: force || warn }); })) return;
  toast('Bestätigt und eingetragen.' + (o.mail ? ' E-Mail wird gesendet.' : ' Es ist kein E-Mail-Versand eingerichtet.')); await V.anfragen();
};
A.delRequest = async d => {
  const r = S.done.find(x => x.id === +d.id), e = r.event; let cancel = false;
  const text = e ? h`Die Kontaktdaten von ${r.name} und dieser Termin werden gelöscht, auch auf den verbundenen Handys:\n\n${e.stand}\n${range(e)}`
    : r.unclear ? 'Die Anfrage wird entfernt. Der Termin lässt sich nicht eindeutig zuordnen und bleibt im Kalender. Bitte lösche ihn dort bei Bedarf selbst.' : 'Die Anfrage wird entfernt. Im Kalender gibt es dazu keinen Termin.';
  const box = e?.upcoming && h`<label class="chk"><input type="checkbox" id="cancel">Absage per E-Mail senden</label>`;
  const wait = ask(e ? 'Kontakt und Termin löschen?' : 'Kontaktdaten löschen?', text, 'Löschen', box);
  $('#cancel')?.addEventListener('change', x => { cancel = x.target.checked; });
  if (!await wait) return;
  const o = await api('DELETE', 'requests/' + d.id, { event: !!e, cancel });
  toast((o.event ? 'Kontakt und Termin gelöscht.' : 'Kontaktdaten gelöscht.') + (cancel ? o.mail ? ' Die Absage wird gesendet.' : ' Es wurde keine Absage gesendet, der E-Mail-Versand ist nicht eingerichtet.' : ''));
  await V.anfragen();
};

V.staende = async () => {
  const seq = S.seq, d = await api('GET', 'admin/stands'); if (seq !== S.seq) return;
  S.list = d.stands.map(s => ({ ...s, active: !!s.active })); S.gone = [];
  S.plans = { hours: d.hours, training: d.training, youth: d.youth, names: { ...d.names, hours: d.hours_name } };
  page(h`<p class="mut">Änderungen werden sofort gespeichert.</p><div class="set"><section class="col"><div><h3>Schießstände</h3><p class="mut">Jeder Stand hat eine eigene Belegung. Inaktive Stände sind nirgends sichtbar, ihre Termine bleiben erhalten. Sind alle Plätze eines Tages belegt, erscheint er als „${NAMES.full}“. Ohne Angabe gibt es keine Obergrenze.</p></div><form class="col" data-form="stands" data-auto><div id="stands"></div><p class="err" role="alert"></p><div class="row wrap"><button type="button" class="b o" data-do="addStand">${icon('plus')}Stand hinzufügen</button></div></form><form class="col" data-form="general" data-auto><label>Anfragen möglich bis (Tage im Voraus)<input type="number" name="max_days" min="1" max="1095" required value="${d.max_days}"></label><label>Name der Anlage<input name="org" required maxlength="80" value="${d.org}"></label><p class="err" role="alert"></p></form></section>
  <section class="col">${fold('hours', 'Buchbare Wochentage', 'Nicht angehakte Tage und Stände erscheinen öffentlich als geschlossen und können nicht angefragt werden. Auch intern lässt sich dort kein Status setzen, nur eigene Termine gehen trotzdem, solange sie unter „System“ eingeschaltet sind. Ist an dem Wochentag Training geplant, macht ein zweiter Tipp den Haken grau: Der Stand ist dann nur buchbar, wenn das Training ausfällt.', d)}${Object.entries(KINDS).map(([k, x]) => fold(k, x.h, 'An diesen Tagen bekommt das Kästchen im Kalender eine eigene Farbe. Uhrzeit und Stände stehen unter dem Datum. Anfragen und Belegung ändern sich dadurch nicht.', d))}</section></div>`);
  drawStands(); copyLabel();
};
const dayLine = days => days.some(x => x.open) ? days.map((x, i) => x.open && h`<span>${WD[i]} ${x.from} bis ${x.to}</span>`) : h`<span>Keine Tage eingestellt</span>`;
const fold = (k, title, text, d) => h`<details class="fo"><summary><b>${title}</b><span class="dl">${dayLine(S.plans[k])}</span></summary><div class="col"><p class="mut">${text}</p><form class="col" data-form="week" data-k="${k}" data-auto>${weekFields(k, d.stands)}</form></div></details>`;
const weekFields = (k, stands) => { const act = stands.filter(s => s.active), days = S.plans[k]; return h`<div class="tx"><input name="title" value="${S.plans.names[k]}" placeholder="${KIND[k]}" aria-label="Name" title="Name im Kalender, Standard: ${KIND[k]}" maxlength="40" autocomplete="off"></div><div>${days.map((x, i) => h`<div class="hr"><label class="chk"><input type="checkbox" name="o${i}" ${raw(x.open ? 'checked' : '')}>${WDL[i]}</label>${timeIn('f' + i, x.from, WDL[i] + ' von')}${timeIn('t' + i, x.to, WDL[i] + ' bis')}${act.length > 1 && h`<div class="sts" role="group" aria-label="${WDL[i]}: Stände">${act.map(s => h`<label class="chk"><input type="checkbox" data-wd="${i}" value="${s.id}" ${raw((x.off || []).includes(s.id) ? '' : 'checked')} ${raw((x.sub || []).includes(s.id) ? 'data-sub' : '')}><span><span data-sn="${s.id}">${s.name}</span><small class="mut">nur wenn Training ausfällt</small></span></label>`)}</div>`}</div>`)}</div>
  ${k === 'hours' && h`<div><button type="button" class="b o wr" data-do="copyHours" data-i="${Math.max(0, days.findIndex(x => x.open))}"></button></div>`}<p class="err" role="alert"></p>`; };
/* Buchbare Stände haben drei Zustände: angehakt, grau (nur buchbar, wenn das Training ausfällt) und leer. Grau gibt es nur,
   wo an dem Wochentag ein Training geplant ist. */
document.addEventListener('input', ({ target: t }) => {
  if (!t.dataset?.wd || t.form?.dataset.k !== 'hours') return;
  const x = +t.value, busy = Object.keys(KINDS).some(k => { const p = S.plans[k][t.dataset.wd]; return p.open && !(p.off || []).includes(x); });
  if ('sub' in t.dataset) { delete t.dataset.sub; t.checked = false; } else if (!t.checked && busy) t.dataset.sub = '';
});
// Eine Fehlermeldung darf nicht hinter einem zugeklappten Abschnitt verschwinden.
document.addEventListener('toggle', e => { 
  const f = e.target; if (!f.matches?.('.fo') || f.open) return;
  if ($$('.err[role=alert]', f).some(x => x.textContent)) f.open = true; else if (f.dataset.f in LINES) foldLine(f.dataset.f);
}, true);
/* Übernimmt die Zeiten des zuletzt angeklickten Tages. Welche Tage buchbar sind, bleibt gleich. */
function copyLabel(i) { const b = $('[data-do=copyHours]'); if (i !== undefined) b.dataset.i = i; b.textContent = `Zeiten von ${WDL[b.dataset.i]} für alle Tage übernehmen`; }
A.copyHours = (d, b) => { const e = b.form.elements, i = d.i; WDL.forEach((_, n) => { e['f' + n].value = e['f' + i].value; e['t' + n].value = e['t' + i].value; }); return autosave(b.form); };
document.addEventListener('focusin', e => { const m = e.target.name?.match(/^[oft](\d)$/); if (m && e.target.form?.dataset.k === 'hours') copyLabel(+m[1]); });
function drawStands() {
  $('#stands').innerHTML = h`${S.list.map((s, i) => h`<div class="sr"><button type="button" class="ic" data-do="moveStand" data-i="${i}" data-n="-1" aria-label="Nach oben" ${raw(i ? '' : 'disabled')}>${icon('up')}</button><button type="button" class="ic" data-do="moveStand" data-i="${i}" data-n="1" aria-label="Nach unten" ${raw(i < S.list.length - 1 ? '' : 'disabled')}>${icon('down')}</button><input data-name="${i}" value="${s.name}" required maxlength="60" aria-label="Name"><label class="chk"><input type="checkbox" data-act="${i}" ${raw(s.active ? 'checked' : '')}>Aktiv</label><button type="button" class="ic red" data-do="rmStand" data-i="${i}" aria-label="${s.name} löschen" title="Löschen">${icon('trash')}</button><label class="cap">Plätze pro Tag (Personen)<input type="number" inputmode="numeric" data-cap="${i}" min="0" max="9999" step="1" value="${s.capacity || ''}" placeholder="–"></label></div>`)}`;
}
const readStands = () => { $$('[data-name]').forEach(e => { S.list[e.dataset.name].name = e.value; }); $$('[data-act]').forEach(e => { S.list[e.dataset.act].active = e.checked; }); $$('[data-cap]').forEach(e => { S.list[e.dataset.cap].capacity = +e.value || 0; }); };
A.addStand = () => { readStands(); let n = S.list.length + 1; while (S.list.some(s => s.name === 'Stand ' + n)) n++; S.list.push({ name: 'Stand ' + n, active: true, capacity: 0 }); drawStands(); const e = $(`[data-name="${S.list.length - 1}"]`); e.focus(); e.select(); return saveStands(); };
A.moveStand = d => { readStands(); const [x] = S.list.splice(+d.i, 1); S.list.splice(+d.i + +d.n, 0, x); drawStands(); return saveStands(); };
const saveStands = () => autosave($('[data-form=stands]'));
A.rmStand = async d => { readStands(); const s = S.list[d.i]; if (!S.list.some(x => x !== s && x.active)) { toast('Mindestens ein Stand muss aktiv sein.'); return; } if (s.id && !await ask(`${s.name} löschen?`, `Der Stand wird sofort gelöscht, ebenso alle Anfragen und Beschreibungen dazu${s.events ? ` und ${count(s.events, 'Termin', 'Termine')}` : ''}. Zum Ausblenden genügt es, den Haken bei „Aktiv“ zu entfernen.`, 'Löschen')) return; if (s.id) S.gone.push(s.id); S.list.splice(S.list.indexOf(s), 1); drawStands(); return saveStands(); };
F.stands = async () => { readStands(); await api('PUT', 'admin/stands', { stands: S.list.map(({ id, name, active, capacity }) => ({ id, name, active, capacity })), confirm_delete: S.gone });
  const sent = [...S.list], d = await api('GET', 'admin/stands'); toast('Gespeichert');
  sent.forEach((s, i) => { s.id = d.stands[i]?.id; s.events = d.stands[i]?.events; }); S.gone = [];
  // Wochentage nur neu zeichnen, wenn sich die Auswahl der Stände ändert. Sonst ginge ein Klick dort ins Leere.
  const act = d.stands.filter(s => s.active), want = act.length > 1 ? act.map(s => s.id) : [];
  for (const box of $$('[data-form=week]')) {
    const k = box.dataset.k, shown = $$('[data-wd="0"]', box).map(x => +x.value);
    if (String(shown) !== String(want)) { S.plans[k] = d[k]; box.innerHTML = weekFields(k, d.stands); if (k === 'hours') copyLabel(); }
    else act.forEach(s => $$(`[data-sn="${s.id}"]`, box).forEach(e => { e.textContent = s.name; }));
  }
};
F.week = async f => {
  const k = f.dataset.k, d = formData(f), bad = WDL.find((_, i) => d['f' + i] >= d['t' + i]);
  if (bad) throw new ApiError({ error: `${bad}: Das Ende muss nach dem Beginn liegen.` }, 400);
  const days = WDL.map((name, i) => {
    const all = $$(`[data-wd="${i}"]`, f), no = all.filter(x => !x.checked).map(x => +x.value);
    if (d['o' + i] && all.length && no.length === all.length && !all.some(x => 'sub' in x.dataset)) throw new ApiError({ error: `${name}: Bitte mindestens einen Stand anhaken oder den Tag abwählen.` }, 400);
    const off = [...(S.plans[k][i].off || []).filter(id => !all.some(x => +x.value === id)), ...no]; // Inaktive Stände behalten ihre Einstellung
    const sub = [...(S.plans[k][i].sub || []).filter(id => !all.some(x => +x.value === id)), ...all.filter(x => 'sub' in x.dataset).map(x => +x.value)];
    return { open: d['o' + i], from: d['f' + i], to: d['t' + i], off, ...sub.length && { sub } };
  });
  await (k === 'hours' ? api('PUT', 'admin/booking', { hours: days, hours_name: d.title }) : api('PUT', 'admin/training', { kind: k, days, name: d.title }));
  S.plans.names[k] = d.title.trim();
  S.plans[k] = days; $('.dl', f.closest('details')).innerHTML = h`${dayLine(days)}`; S.cfg = await api('GET', 'public/config');
  // Ohne Training kann auch keines ausfallen: Der Server macht aus einem grauen Haken dann einen normalen.
  if (k !== 'hours') {
    const n = await api('GET', 'admin/stands'), subs = l => JSON.stringify(l.map(x => x.sub || [])), box = $('[data-form=week][data-k=hours]');
    if (subs(n.hours) !== subs(S.plans.hours) && box) {
      const on = WDL.flatMap((w, i) => n.stands.filter(s => s.active && S.plans.hours[i].open && (S.plans.hours[i].sub || []).includes(s.id) && !(n.hours[i].off || []).includes(s.id)).map(s => `${s.name} ist ${w.toLowerCase()}s wieder immer buchbar`));
      S.plans.hours = n.hours; box.innerHTML = weekFields('hours', n.stands); copyLabel();
      if (on.length) { toast(`Gespeichert. ${on.join(', ')}.`); return; }
    }
  }
  toast('Gespeichert');
};
F.general = async f => {
  const d = formData(f);
  await api('PUT', 'admin/booking', { org: d.org, max_days: +d.max_days }); S.cfg = await api('GET', 'public/config');
  document.title = S.cfg.org; const n = $('.side .name span'); if (n) n.textContent = S.cfg.org; toast('Gespeichert');
};

/* Schließzeiten */
V.urlaub = async edit => {
  const seq = S.seq, d = await api('GET', 'closures'); if (seq !== S.seq) return; S.clo = d;
  const c = edit || { first: d.today, last: d.today, title: '', public: 0, stands: null };
  const when = x => x.first === x.last ? short(x.first) : `${short(x.first)} bis ${short(x.last)}`;
  const row = x => { const n = x.affected && [[x.affected.events.length, 'Termin', 'Termine'], [x.affected.requests.length, 'offene Anfrage', 'offene Anfragen']].filter(y => y[0]).map(([k, a, b]) => `${k} ${k === 1 ? a : b}`).join(' und ');
    return h`<div class="tr"><div><b>${x.title}</b><br>${when(x)}<br><small class="mut">${x.stands ? d.stands.filter(s => x.stands.includes(s.id)).map(s => s.name).join(', ') || 'Nur inaktive Stände' : 'Alle Stände'} · ${x.public ? 'Bezeichnung öffentlich' : 'Bezeichnung nur intern'}</small>${n && h`<br><button class="lnk" data-do="affected" data-id="${x.id}">${n} in diesem Zeitraum</button>`}</div><div class="row"><button class="ic blue" data-do="editClosure" data-id="${x.id}" aria-label="${x.title} bearbeiten" title="Bearbeiten">${icon('edit')}</button><button class="ic red" data-do="rmClosure" data-id="${x.id}" aria-label="${x.title} löschen" title="Löschen">${icon('trash')}</button></div></div>`; };
  const now = d.closures.filter(x => x.last >= d.today), old = d.closures.filter(x => x.last < d.today).reverse();
  page(h`<div class="set"><section class="col"><div><h3>${c.id ? 'Schließzeit bearbeiten' : 'Schließzeit eintragen'}</h3><p class="mut">In diesem Zeitraum erscheinen die Stände als geschlossen und können nicht angefragt werden. Einzelne Tage kannst du im Kalender über den Status trotzdem öffnen.</p></div>
  <form class="col" data-form="closure" data-id="${c.id}"><div class="two"><label>Erster Tag${dateIn('sd', c.first, 'Erster Tag')}</label><label>Letzter Tag${dateIn('ed', c.last, 'Letzter Tag')}</label></div><label>Bezeichnung<input name="title" required maxlength="80" value="${c.title}" placeholder="z. B. Sommerferien"></label>
  ${d.stands.length > 1 && h`<fieldset><legend>Gilt für</legend>${d.stands.map(s => h`<label class="chk"><input type="checkbox" data-stand="${s.id}" ${raw(!c.stands || c.stands.includes(s.id) ? 'checked' : '')}>${s.name}</label>`)}</fieldset>`}
  <label class="chk"><input type="checkbox" name="public" ${raw(c.public ? 'checked' : '')}>Bezeichnung öffentlich anzeigen</label><p class="err" role="alert"></p><div class="row wrap"><button class="b p">Speichern</button>${c.id && h`<button type="button" class="b o" data-do="newClosure">Abbrechen</button>`}</div></form></section>
  <section class="col"><h3>Geplante Schließzeiten</h3><div>${now.length ? now.map(row) : h`<p class="mut">Keine Schließzeiten eingetragen.</p>`}</div>${old.length > 0 && h`<details><summary>Vergangene (${old.length})</summary>${old.map(row)}</details>`}</section></div>`);
};
const findClosure = id => S.clo.closures.find(x => x.id === +id);
function showAffected(a, title) {
  const list = (n, l) => l.length > 0 && h`<h3>${n}</h3><div>${l.map(e => h`<div class="tr"><div><b>${e.title}</b><br><small class="mut">${range(e)} · ${e.stand}</small></div></div>`)}</div>`;
  open(h`<div class="col"><h2>${title}</h2><p>Diese Einträge fallen in den Zeitraum. Sie bleiben bestehen, bitte kümmere dich bei Bedarf darum.</p>${list('Offene Anfragen', a.requests)}${list('Termine', a.events)}<button class="b p" data-do="close">Verstanden</button></div>`);
}
A.affected = d => showAffected(findClosure(d.id).affected, findClosure(d.id).title);
A.newClosure = () => V.urlaub();
A.editClosure = async d => { await V.urlaub(findClosure(d.id)); $('[data-form=closure]').scrollIntoView({ block: 'center' }); };
A.rmClosure = async d => { if (await ask('Schließzeit löschen?', `${findClosure(d.id).title}: Die Tage sind danach wieder nach den normalen Öffnungszeiten buchbar.`, 'Löschen')) { await api('DELETE', 'closures/' + d.id); toast('Schließzeit gelöscht'); await V.urlaub(); } };
F.closure = async f => {
  const d = formData(f), all = $$('[data-stand]', f), on = all.filter(x => x.checked).map(x => +x.dataset.stand), id = f.dataset.id;
  const r = await api(id ? 'PUT' : 'POST', id ? 'closures/' + id : 'closures', { first: isoDate(d.sd), last: isoDate(d.ed), title: d.title, public: d.public, stands: on.length === all.length ? null : on });
  toast('Schließzeit gespeichert'); await V.urlaub();
  if (r.affected.events.length || r.affected.requests.length) showAffected(r.affected, 'Einträge in diesem Zeitraum');
};

V.benutzer = async () => {
  const seq = S.seq, l = (await api('GET', 'admin/users')).users; if (seq !== S.seq) return; S.users = l;
  page(h`<div class="set"><section><h3>Benutzer</h3><div style="padding-top:12px">${l.map(u => h`<div class="tr"><div><b>${tag(u)}</b><br><small class="mut">${u.email}<br>${ROLES[u.role]} · 2FA ${u.totp ? 'aktiv' : 'aus'}${u.must_change && ' · Startpasswort noch nicht geändert'}<br>Letzter Login: ${u.last_login ? stamp(u.last_login) : 'noch nicht erfasst'}</small></div><div class="row wrap">${u.id !== S.me.id && h`<button class="b o s" data-do="user" data-id="${u.id}" data-a="password">Neues Passwort</button>${u.totp && h`<button class="b o s" data-do="user" data-id="${u.id}" data-a="totp">2FA zurücksetzen</button>`}`}<div class="row" style="gap:0"><button class="ic blue" data-do="editUser" data-id="${u.id}" aria-label="${u.name} bearbeiten" title="Bearbeiten">${icon('edit')}</button>${u.id !== S.me.id && h`<button class="ic red" data-do="user" data-id="${u.id}" data-a="del" aria-label="${u.name} löschen" title="Löschen">${icon('trash')}</button>`}</div></div></div>`)}</div></section>
  <section class="col"><div><h3>Benutzer anlegen</h3><p class="mut">${ROLEINFO}</p></div><form class="col" data-form="user"><label>Name<input name="name" required maxlength="80"></label><label>E-Mail<input name="email" type="email" required></label><label>Rolle${roleIn('user')}</label><p class="err" role="alert"></p><div><button class="b p">Anlegen</button></div></form></section></div>`);
};
const ROLEINFO = 'Betrachter sehen im Kalender, wie weit die Stände belegt sind, wer sie belegt hat und wer verantwortlich ist. Beschreibungen und Kontaktdaten sehen sie nicht. Benutzer verwalten Termine und Anfragen. Administratoren verwalten zusätzlich Stände, Benutzer und System.';
const roleIn = now => h`<select name="role">${Object.entries(ROLES).map(([k, n]) => h`<option value="${k}" ${raw(k === now ? 'selected' : '')}>${n}</option>`)}</select>`;
const START = 'Gib es persönlich weiter. Beim ersten Anmelden muss ein eigenes Passwort gewählt werden.';
A.editUser = d => {
  const u = S.users.find(x => x.id === +d.id);
  open(h`<form class="col" data-form="editUser" data-id="${u.id}"><h2>Benutzer bearbeiten</h2><label>Name<input name="name" required maxlength="80" value="${u.name}"></label><label>Farbe<input type="color" name="color" value="${u.color}"></label><p class="mut">Die Farbe steht intern bei den Terminen und bei „Keine Zeit“.</p>${u.id !== S.me.id && h`<label>Rolle${roleIn(u.role)}</label><p class="mut">${ROLEINFO}</p>`}<p class="err" role="alert"></p><div class="row wrap"><button class="b p">Speichern</button><button type="button" class="b o" data-do="close">Abbrechen</button></div></form>`);
};
F.editUser = async f => {
  const d = formData(f), u = S.users.find(x => x.id === +f.dataset.id);
  if (d.role === 'viewer' && u.role !== 'viewer' && !await ask('Zum Betrachter machen?', `${u.name} sieht dann nur noch den Kalender mit Belegung und Verantwortlichen, ohne Beschreibungen. Verbundene Handys gleichen nicht mehr ab. Dienste und „Keine Zeit“ dieser Person ab heute werden ausgetragen, ihre Termine sind danach ohne verantwortliche Person.`, 'Ändern')) return;
  S.me = (await api('PUT', 'admin/users/' + u.id, d)).me; dlg.close(); await V.benutzer(); toast('Gespeichert');
};
F.user = async f => { const r = await api('POST', 'admin/users', formData(f)); await V.benutzer(); secret('Startpasswort', START, r.password); };
A.user = async d => {
  const q = { password: ['Neues Passwort erzeugen?', 'Das bisherige Passwort gilt dann nicht mehr.', 'Erzeugen'], totp: ['2FA zurücksetzen?', 'Die Anmeldung ist danach ohne Code möglich, bis 2FA neu eingerichtet wird.', 'Zurücksetzen'], del: ['Benutzer löschen?', 'Auch die verbundenen Handys verlieren den Zugriff.', 'Löschen'] }[d.a];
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
  <section class="col"><h3>${d.own_events ? 'Datei exportieren und importieren' : 'Datei exportieren'}</h3><label>Stand<select id="icsStand">${d.stands.map(s => h`<option value="${s.id}">${s.name}</option>`)}</select></label><div class="row wrap"><button class="b o" data-do="icsOut">ICS exportieren</button>${d.own_events && h`<button class="b o" data-do="icsIn">ICS importieren</button>`}<input type="file" id="icsFile" accept=".ics,text/calendar" hidden></div></section></div>`);
  $('#icsFile').onchange = e => guarded(async () => { const r = await api('POST', `stands/${$('#icsStand').value}/ics`, e.target.files[0]); e.target.value = ''; toast(`${r.done} Termine übernommen${r.skipped ? `, ${r.skipped} übersprungen` : ''}`); }, null, []);
};
const creds = () => h`<div>${kv('Server', S.dev.url)}${kv('Benutzer', S.me.email)}${kv('Passwort', 'Gerätepasswort')}</div>`;
const kv = (k, v) => h`<div class="kv"><span>${k}</span><span style="overflow-wrap:anywhere">${v}</span></div>`;
F.device = async f => { const r = await api('POST', 'devices', formData(f)); await V.sync(); secret('Gerätepasswort', 'Trage es auf dem Handy als Passwort ein.', r.password); };
A.delDevice = async d => { if (await ask('Gerät sperren?', 'Es kann den Kalender dann nicht mehr abgleichen. Bereits geladene Termine können auf dem Gerät bleiben.', 'Sperren')) { await api('DELETE', 'devices/' + d.id); await V.sync(); } };
A.icsOut = () => { location.href = `/api/stands/${$('#icsStand').value}/ics`; };
A.icsIn = () => $('#icsFile').click();

/* ---------- Dienste ---------- */
V.dienste = async () => {
  const seq = S.seq, d = await api('GET', 'duties'); if (seq !== S.seq) return; S.duties = d;
  const row = (x, i, open) => {
    const ev = x.event !== null, at = !ev ? `Schießzeit ${x.from} bis ${x.to} Uhr` : x.all_day ? 'Ganztägig' : x.start.slice(0, 10) === x.end.slice(0, 10) ? `${x.start.slice(11)} bis ${x.end.slice(11)} Uhr` : range(x);
    const sub = [ev && x.stand, at, ev && x.persons > 0 && people(x.persons), x.recurring && 'Serie'].filter(Boolean).join(' · ');
    return h`<div class="tr dy"><button class="go" data-do="goDay" data-d="${x.date}"><b>${ev ? x.title : x.stand}</b><br><small class="mut">${sub}</small>${x.events.map(e => h`<br><small>${[e.time, e.title, e.persons > 0 && people(e.persons)].filter(Boolean).join(' · ')}</small>`)}${x.closed && h`<br><small class="mut">An diesem Tag geschlossen</small>`}${x.away && h`<br><small class="err">Du hast an diesem Tag keine Zeit</small>`}</button>${open && h`<button class="b o s" data-do="take" data-i="${i}">Ich übernehme</button>`}</div>`;
  };
  const list = (l, open) => { let last = ''; return l.map(([x, i]) => { const top = x.date !== last && h`<h4>${short(x.date)}${x.date === d.today && ' (heute)'}</h4>`; last = x.date; return h`${top}${row(x, i, open)}`; }); };
  const part = (all, open, none) => { const l = all.map((x, i) => [x, i]), n = 20; return !l.length ? h`<p class="mut">${none}</p>` : h`<div>${list(l.slice(0, n), open)}</div>${l.length > n && h`<details><summary>Weitere anzeigen (${l.length - n})</summary>${list(l.slice(n), open)}</details>`}`; };
  page(h`<div class="set"><section class="col"><div><h3>Meine Dienste</h3><p class="mut">Hier bist du verantwortlich. Ein Tipp öffnet den Tag.</p></div>${part(d.mine, false, 'Du hast zurzeit keine Dienste.')}</section>
  <section class="col"><div><h3>Offene Dienste</h3><p class="mut">Für diese Tage in den nächsten 8 Wochen ist noch niemand eingetragen.</p></div>${part(d.open, true, 'Alle Dienste sind besetzt.')}</section></div>`);
};
A.goDay = d => { S.jump = S.day = d.d; S.month = d.d.slice(0, 7); S.stand = S.stand === null ? null : 'all'; location.hash = 'kalender'; };
A.take = async d => {
  const x = S.duties.open[+d.i], who = x.event !== null ? { event: x.event } : { stand: x.stand_id, date: x.date };
  if (x.recurring && !await ask('Ganze Serie übernehmen?', `„${x.title}“ ist eine Serie. Du bist dann für alle Termine dieser Serie verantwortlich.`, 'Übernehmen')) return;
  try { if (await forced(force => api('POST', 'duties/take', { ...who, force }))) toast('Du bist eingetragen'); } finally { await V.dienste(); }
};

V.konto = async () => {
  const seq = S.seq, r = await api('GET', 'me'); S.me = r.me; if (seq !== S.seq) return;
  page(h`<div class="set">${!looker() && h`<section class="col"><div><h3>Erinnerung per E-Mail</h3><p class="mut">Du bekommst sie morgens ab 7 Uhr an ${S.me.email}, aber nur für Termine, für die du verantwortlich bist. Ohne Haken kommt keine Erinnerung.</p></div>${!r.mail && h`<p class="note">Der E-Mail-Versand ist noch nicht eingerichtet. Das geht unter „System“, nur für Administratoren.</p>`}
  <form class="col" data-form="remind" data-auto><fieldset class="rmd"><legend>Wie lange vorher?</legend>${[1, 2, 3, 4, 5, 6, 7].map(n => h`<label class="chk"><input type="checkbox" data-day="${n}" ${raw(S.me.remind.includes(n) ? 'checked' : '')}>${n === 1 ? '1 Tag' : n === 7 ? '7 Tage (1 Woche)' : `${n} Tage`}</label>`)}</fieldset><p class="err" role="alert"></p></form></section>
  <section class="col"><div><h3>E-Mail bei neuer Zuteilung</h3><p class="mut">Du bekommst eine E-Mail, wenn dich jemand anderes als verantwortlich einträgt.</p></div><label class="chk"><input type="checkbox" data-do="assignOn" ${raw(S.me.assign_mail ? 'checked' : '')}>Bei neuer Zuteilung benachrichtigen</label></section>`}
  <section class="col"><div><h3>App auf dem Startbildschirm</h3><p class="mut">Der Kalender öffnet sich dann wie eine App, mit eigenem Symbol und ohne Browserleiste.</p></div><div><p><b>iPhone und iPad</b></p><ol class="how"><li>Diese Seite in Safari öffnen.</li><li>Auf „Teilen“ tippen (Quadrat mit Pfeil nach oben).</li><li>„Zum Home-Bildschirm“ wählen und mit „Hinzufügen“ bestätigen.</li></ol></div><div><p><b>Android</b></p><ol class="how"><li>Diese Seite in Chrome öffnen.</li><li>Oben rechts auf die drei Punkte tippen.</li><li>„Zum Startbildschirm hinzufügen“ oder „App installieren“ wählen.</li></ol></div><p class="mut">Beim ersten Öffnen meldest du dich dort einmal neu an.</p></section>
  <section class="col"><h3>Zwei-Faktor-Anmeldung (2FA)</h3>${S.me.totp ? h`<p><b class="ok">Aktiv.</b> Du hast noch ${S.me.recovery_left} Wiederherstellungscodes.</p>` : h`<p>Beim Anmelden wird zusätzlich ein Code aus einer Authenticator-App auf deinem Handy abgefragt.</p>`}
  <form class="col" data-form="${S.me.totp ? 'totpOff' : 'totpOn'}"><label>Passwort zur Bestätigung${pw(`name="password" type="password" required autocomplete="current-password"`)}</label><p class="err" role="alert"></p><div><button class="b ${S.me.totp ? 'o' : 'p'}">${S.me.totp ? '2FA ausschalten' : '2FA einrichten'}</button></div></form></section>
  <section class="col">${passwordForm('Passwort ändern')}</section></div>`);
};
F.remind = async f => { await api('PUT', 'me/remind', { days: $$('[data-day]:checked', f).map(b => +b.dataset.day) }); toast('Gespeichert'); };
F.totpOn = async f => { const r = await api('POST', 'me/totp/start', formData(f)); open(h`<form class="col" data-form="totpConfirm"><h2>2FA einrichten</h2><p>Scanne den QR-Code mit deiner Authenticator-App und gib den angezeigten Code ein.</p><img class="qr" alt="QR-Code für die Authenticator-App" src="${r.qr}"><p>Oder von Hand eintragen:</p><code>${r.secret}</code><label>Code<input id="code" name="code" required inputmode="numeric" autocomplete="one-time-code" maxlength="7"></label><p class="err" role="alert"></p><button class="b p">Aktivieren</button></form>`); };
F.totpConfirm = async f => { const r = await api('POST', 'me/totp/confirm', formData(f)); await V.konto(); open(h`<div class="col"><h2>2FA ist aktiv</h2><p>Bewahre diese Wiederherstellungscodes sicher auf. Jeder ersetzt einmal den Code, falls dein Handy fehlt.</p><code class="pre">${r.codes.join('\n')}</code><p class="mut">Sie werden nur jetzt angezeigt.</p><button class="b p" data-do="close">Ich habe sie gespeichert</button></div>`); };
F.totpOff = async f => { await api('POST', 'me/totp/off', formData(f)); toast('2FA ist ausgeschaltet'); await V.konto(); };

/* Kurzfassung der zugeklappten Abschnitte, gelesen aus den Feldern darin. Was mit ! beginnt, ist eine Warnung. */
const onOff = e => [$('input', e).checked ? 'Eingeschaltet' : 'Ausgeschaltet'], chosen = e => e.selectedOptions[0].textContent;
const LINES = {
  backup: e => { const f = $('[data-form=backup]', e).elements, k = f.every.value; return [S.sys.backup_error && '!Letztes automatisches Backup fehlgeschlagen', !S.sys.backup_password && '!Backup-Passwort fehlt', `${chosen(f.every)}${k === 'weekly' ? `, ${chosen(f.weekday)}` : k === 'monthly' ? `, am ${f.day.value}.` : ''}, ${f.time.value} Uhr`]; },
  mail: e => { const n = $('[name=notify]', e).value.split('\n').filter(x => x.trim()).length; return [S.sys.mail_error && '!Letzter Versand fehlgeschlagen', n ? `${n} Empfänger` : '!Kein Empfänger eingetragen']; },
  privacy: e => [`Kontaktdaten löschen nach ${count($('[name=retention_days]', e).value, 'Tag', 'Tagen')}`],
  colors: () => [S.cfg.colors ? 'Eigene Farben' : 'Standardfarben', Object.keys(S.cfg.labels || {}).length > 0 && 'Eigene Texte'],
  load: () => [S.cfg.load ? 'Wird angezeigt' : 'Ausgeblendet'],
  mark: e => [chosen($('#fxShape', e)), `${$('#fxSize', e).value} %`],
  logo: () => [Object.keys(S.cfg.logos || {}).length ? 'Eigenes Logo' : 'Kein Logo'],
  holidays: e => { const l = $('#land', e); return [l.value ? chosen(l) : 'Keine Feiertage', l.value && $('#holClose', e).checked && 'Stände geschlossen']; },
  weeks: onOff, own: onOff,
  guests: e => { const l = $$('.gs input', e).map((x, i) => x.checked && ['Termine und Anfragen', KINDS.training.name, KINDS.youth.name][i]).filter(Boolean); return l.length ? l : ['Nichts freigegeben']; },
};
function foldLine(k) { const e = $(`[data-f="${k}"]`); if (e) $('.dl', e).innerHTML = h`${LINES[k](e).filter(Boolean).map(x => x[0] === '!' ? h`<span class="err">${x.slice(1)}</span>` : h`<span>${x}</span>`)}`; }
const foldBox = () => { const open = new Set($$('.fo[open]').map(e => e.dataset.f)); // nach dem Neuzeichnen bleibt offen, was offen war
  return (k, title, c) => h`<details class="fo" data-f="${k}" ${raw(open.has(k) ? 'open' : '')}><summary><b>${title}</b><span class="dl"></span></summary><div class="col">${c}</div></details>`; };
/* Drei Felder aus dem internen Kalender als Beispiel. */
const mini = l => h`<div class="grid mini">${l.map(([c, st, n, used]) => h`<div class="g ${(c === 'both' || c.startsWith('k-')) && 'trd'} ${c}"><span class="hd"><b>${n}</b></span><span class="st ${st}">${NAMES[st]}</span><span class="lns"><span><b class="${st}"></b></span></span>${used && h`<span class="m">${used} / 6 Pers.<u><u class="${used === 6 && 'brim'}" style="width:${used / 6 * 100}%"></u></u></span>`}</div>`)}</div>`;
/* Füllung je Farbe: Haken = gefüllt, Strich = schraffiert, leer = nur Rand. Jeder Tipp schaltet weiter. */
const FILL = { fill: 'gefüllt', hatch: 'schraffiert', none: 'nur Rand' }, nextFill = { fill: 'hatch', hatch: 'none', none: 'fill' };
const fillSign = v => h`<input type="checkbox" tabindex="-1" aria-hidden="true" ${raw(v === 'none' ? '' : 'checked')} ${raw(v === 'hatch' ? 'data-sub' : '')}>`;
const fillBox = (k, v) => h`<label class="oc"><input type="checkbox" data-fill="${k}" data-v="${v}" ${raw(v === 'none' ? '' : 'checked')} ${raw(v === 'hatch' ? 'data-sub' : '')} title="${FILL[v]}" aria-label="${CNAMES[k]}: ${FILL[v]}"></label>`;
V.darstellung = async () => {
  const seq = S.seq, d = await api('GET', 'admin/system'); if (seq !== S.seq) return; S.sys = d; S.names = d.names;
  const box = foldBox();
  page(h`<p class="mut">Änderungen werden sofort gespeichert und gelten für alle.</p><div class="set"><section class="col">${box('colors', 'Farben und Texte im Kalender', h`<p class="mut">Sie gelten für alle, öffentlich und intern. Die Schriftfarbe passt sich automatisch an. Ein leeres Textfeld stellt den Standardtext wieder her.</p><form class="col" data-form="colors" data-auto><div class="clr"><b>Text</b><b>Hell</b><b>Dunkel</b><b>Füllung</b>${Object.keys(VARS).filter(k => k !== 'load' && k !== 'brim').map(k => h`${k in STDN ? h`<label class="tx"><input title="Ursprünglicher Text: ${STDN[k]}" data-l="${k}" maxlength="24" value="${S.cfg.labels?.[k] || ''}" placeholder="${STDN[k]}" aria-label="Text für ${STDN[k]}" autocomplete="off"></label>` : h`<span>${CNAMES[k]}</span>`}${['light', 'dark'].map(m => h`<input type="color" data-c="${m}.${k}" value="${color(S.cfg.colors, m, k)}" aria-label="${CNAMES[k]}, ${m === 'light' ? 'helles' : 'dunkles'} Design">`)}${k === 'vacation' ? h`<i></i>` : fillBox(k, S.cfg.outline.hatch.includes(k) ? 'hatch' : S.cfg.outline.on.includes(k) ? 'none' : 'fill')}`)}</div><p class="mut fl"><span>${fillSign('fill')}gefüllt</span><span>${fillSign('hatch')}schraffiert</span><span>${fillSign('none')}nur Rand</span></p><label class="chk"><input type="checkbox" id="join" ${raw(S.cfg.outline.join ? 'checked' : '')}><span>Gleichen Status an benachbarten Tagen verbinden<br><small class="mut">Gilt für den Gästekalender.</small></span></label><div class="col" id="phl" ${raw(S.cfg.outline.hatch.length ? '' : 'hidden')}><label class="chk"><input type="checkbox" id="phone" ${raw(S.cfg.outline.phone ? 'checked' : '')}><span>Schraffur auch auf dem Handy<br><small class="mut">Ohne Haken erscheint dort nur der Rand.</small></span></label></div><label>Tage mit beiden Trainingsarten teilen<select id="split">${[['v', 'Vertikal, nebeneinander'], ['h', 'Horizontal, übereinander'], ['d', 'Diagonal']].map(([k, t]) => h`<option value="${k}" ${raw(S.cfg.outline.split === k ? 'selected' : '')}>${t}</option>`)}</select></label><div><h3>Maße in Pixeln</h3><p class="mut">Bei den Ecken bedeutet 0 eckig, je höher, desto runder.</p></div><div class="nums"><label>Ecken der Tageskästchen<input type="number" inputmode="numeric" id="rb" min="0" max="24" step="1" required value="${S.cfg.outline.radius}"></label><label>Ecken der Statusfelder<input type="number" inputmode="numeric" id="rs" min="0" max="12" step="1" required value="${S.cfg.outline.pill}"></label><label>Urlaubsbalken<input type="number" inputmode="numeric" id="vh" min="2" max="10" step="1" required value="${S.cfg.outline.vacation}"></label><label data-if="edge" ${raw(S.cfg.outline.on.length || S.cfg.outline.hatch.length ? '' : 'hidden')}>Rand<input type="number" inputmode="numeric" id="ow" min="1" max="6" step="1" required value="${S.cfg.outline.width}"></label><label data-if="hatch" ${raw(S.cfg.outline.hatch.length ? '' : 'hidden')}>Schraffur, Stärke<input type="number" inputmode="numeric" id="hw" min="1" max="4" step="1" required value="${S.cfg.outline.line}"></label><label data-if="hatch" ${raw(S.cfg.outline.hatch.length ? '' : 'hidden')}>Schraffur, Abstand<input type="number" inputmode="numeric" id="hg" min="3" max="14" step="1" required value="${S.cfg.outline.gap}"></label></div><div class="two" id="prev">${['light', 'dark'].map(m => h`<div class="prev" style="color-scheme:${m}" aria-hidden="true"><div class="cal">${[['free', 's', 4], ['free', 'e', 5], ['partial', 's e', 6], ['full', 's e', 7]].map(([s, c, n]) => h`<div class="d ${s} ${c}"><i></i><span>${n}</span></div>`)}${[8, 9, 10, 11].map(n => h`<div class="d closed ${n === 8 && 's'} ${n === 11 && 'e'} ${n === 9 && 'trd k-tr'} ${n === 10 && 'trd k-yt'}"><i></i><u class="vac ${n === 8 && 's'} ${n === 11 && 'e'}"></u><span>${n}</span></div>`)}</div>${mini([['k-tr', 'free', 20], ['k-yt', 'partial', 21], ['both', 'full', 22]])}</div>`)}</div><p class="err" role="alert"></p><div class="row wrap"><button type="button" class="b o" data-do="stdColors">Standardfarben</button></div></form>`)}</section>
  <section class="col">${box('load', 'Auslastung der Stände', h`<form class="col" data-form="load" data-auto><label class="chk"><input type="checkbox" id="loadOn" ${raw(S.cfg.load ? 'checked' : '')}><span>Auslastung anzeigen<br><small class="mut">Ohne Haken verschwinden Prozentangabe, Personenzahlen der Stände und der Balken überall. Der Status wird weiter automatisch berechnet, ein voller Stand steht also auf „${NAMES.full}“.</small></span></label>
  <div class="col" id="loadset" ${raw(S.cfg.load ? '' : 'hidden')}><div class="clr lc"><b>Balken</b><b>Hell</b><b>Dunkel</b>${['load', 'brim'].map(k => h`<span>${CNAMES[k]}</span>${['light', 'dark'].map(m => h`<input type="color" data-c="${m}.${k}" value="${color(S.cfg.colors, m, k)}" aria-label="${CNAMES[k]}, ${m === 'light' ? 'helles' : 'dunkles'} Design">`)}`)}</div>
  <div class="nums"><label>Stärke in Pixeln<input type="number" inputmode="numeric" id="lh" min="2" max="12" step="1" required value="${S.cfg.outline.bar}"></label></div><div class="two" id="lprev">${['light', 'dark'].map(m => h`<div class="prev" style="color-scheme:${m}" aria-hidden="true">${mini([['', 'free', 20, 2], ['', 'partial', 21, 4], ['', 'full', 22, 6]])}</div>`)}</div></div><p class="err" role="alert"></p></form>`)}
  ${box('logo', 'Logo', h`<p class="mut">Es steht vor dem Namen und als Symbol im Browser-Tab. Am besten eignet sich ein PNG mit durchsichtigem Hintergrund, JPG und WebP gehen auch.</p>
  ${[['light', 'Logo'], ['dark', 'Für dunkles Design (freiwillig)']].map(([m, n]) => h`<div class="lrow"><div class="lbox" style="color-scheme:${m}">${logo(m) || h`<span class="mut">Kein Logo</span>`}</div><div class="col" style="gap:6px"><b>${n}</b>${!S.cfg.logos[m] && logoUrl(m) && h`<small class="mut">Hier gilt das andere Logo mit.</small>`}<div class="row"><button class="b o s" data-do="logoUp" data-m="${m}">${S.cfg.logos[m] ? 'Ersetzen' : 'Hochladen'}</button>${S.cfg.logos[m] && h`<button class="ic red" data-do="rmLogo" data-m="${m}" aria-label="${n} löschen" title="Löschen">${icon('trash')}</button>`}</div></div></div>`)}<input type="file" id="logoFile" accept="image/png,image/jpeg,image/webp" hidden>`)}
  ${box('mark', 'Zeichen für Feiertage', h`<p class="mut">Für Gäste erscheint es nur, wenn an dem Feiertag geschlossen ist.</p>${!d.holiday_state && h`<p class="note">Noch keine Feiertage im Kalender. Wähle dafür unter „System“ bei „Feiertage“ dein Bundesland.</p>`}<div class="col" id="mark"><div class="nums"><label>Form<select id="fxShape" data-hol>${[['cross', 'Kreuz'], ['line', 'Unterstrich'], ['circle', 'Kreis']].map(([k, n]) => h`<option value="${k}" ${raw(k === S.cfg.holiday_mark.shape ? 'selected' : '')}>${n}</option>`)}</select></label><label>Farbe<input type="color" id="fxColor" data-hol value="${S.cfg.holiday_mark.color}"></label><label>Größe in Prozent<input type="number" inputmode="numeric" id="fxSize" data-hol min="60" max="140" required value="${S.cfg.holiday_mark.size}"></label></div>
  <div class="two fxp" id="fxPrev" aria-hidden="true">${['light', 'dark'].map(m => h`<div class="prev" style="color-scheme:${m}"><b>25</b><b class="${fx()}">26</b><b>27</b></div>`)}</div><div><button type="button" class="b o s" data-do="stdMark">Standard</button></div></div>`)}
  ${box('weeks', 'Kalenderwochen', h`<p class="mut">Die Nummer der Woche steht links neben jeder Zeile, im öffentlichen und im internen Kalender.</p><label class="chk"><input type="checkbox" data-do="weeksOn" ${raw(S.cfg.weeks ? 'checked' : '')}>Kalenderwochen anzeigen</label><form class="col" id="wkSet" data-form="weekFill" data-auto ${raw(S.cfg.weeks ? '' : 'hidden')}><label class="chk"><input type="checkbox" id="wkOn" ${raw(S.cfg.week_fill.on ? 'checked' : '')}><span>Felder der Kalenderwochen füllen<br><small class="mut">Gilt intern und für Gäste. Die Schriftfarbe passt sich automatisch an.</small></span></label><div id="wkCol" ${raw(S.cfg.week_fill.on ? '' : 'hidden')}><div class="clr lc"><b></b><b>Hell</b><b>Dunkel</b><span>Farbe</span>${['light', 'dark'].map(m => h`<input type="color" id="wk-${m}" value="${S.cfg.week_fill[m]}" aria-label="Kalenderwochen, ${m === 'light' ? 'helles' : 'dunkles'} Design">`)}</div></div><p class="err" role="alert"></p></form>`)}</section></div>`);
  for (const k in LINES) foldLine(k);
};
V.system = async () => {
  const seq = S.seq, d = await api('GET', 'admin/system'); if (seq !== S.seq) return; S.sys = d; S.names = d.names; const m = d.smtp;
  const box = foldBox();
  page(h`<p class="mut">Änderungen werden sofort gespeichert.</p><div class="set"><section class="col"><h3>Update</h3><div class="col" id="upd">${updateBox(d.update)}</div>
  ${box('backup', 'Backup', h`${d.backup_error && h`<p class="err">Das letzte automatische Backup ist fehlgeschlagen (${d.backup_error}).</p>`}${!d.backup_password && h`<p class="note">Lege ein Backup-Passwort fest. Ohne dieses Passwort lassen sich Backups nur auf diesem Server wieder einspielen.</p>`}
  <form class="col" data-form="backup" data-auto><div class="two"><label>Rhythmus<select name="every">${[['daily', 'Täglich'], ['weekly', 'Wöchentlich'], ['monthly', 'Monatlich']].map(([k, n]) => h`<option value="${k}" ${raw(k === d.backup_every ? 'selected' : '')}>${n}</option>`)}</select></label><label>Uhrzeit${timeIn('time', d.backup_time)}</label>
  <label data-every="weekly">Wochentag<select name="weekday">${WDL.map((n, i) => h`<option value="${i}" ${raw(i === d.backup_weekday ? 'selected' : '')}>${n}</option>`)}</select></label><label data-every="monthly">Tag im Monat<input type="number" name="day" min="1" max="31" required value="${d.backup_day}"></label><label>Backups behalten<input type="number" name="keep" min="1" max="365" required value="${d.backup_keep}"></label></div><p class="mut">Nächstes Backup: <span id="bnext">${nextBackup()}</span><span data-every="monthly"><br>Gibt es den Tag in einem Monat nicht, läuft das Backup am letzten Tag des Monats.</span></p><p class="err" role="alert"></p></form>
  <form class="col" data-form="backupPw"><label>${d.backup_password ? 'Neues Backup-Passwort' : 'Backup-Passwort'}${pw(`type="password" name="password" required minlength="10" autocomplete="new-password"`)}</label><p class="err" role="alert"></p><div class="row wrap"><button class="b o">Passwort festlegen</button><button type="button" class="b o" data-do="mkBackup">Jetzt sichern</button><button type="button" class="b o" data-do="restoreUp">Datei einspielen</button></div></form>
  <div class="tbl">${d.backups.length ? d.backups.map(b => { const t = b.name.match(/-(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)\d\d(?:-(\w+))?/); return h`<div class="tr"><div>${t[3]}.${t[2]}.${t[1]}, ${t[4]}:${t[5]} Uhr<br><small class="mut">${Math.ceil(b.size / 1024).toLocaleString('de-DE')} KB${t[6] && { update: ' · vor Update', vorher: ' · vor Wiederherstellung', reset: ' · vor Zurücksetzen' }[t[6]]}</small></div><div class="row"><a class="b o s" style="color:inherit;text-decoration:none" href="/api/admin/backups/${b.name}">Laden</a><button class="b o s" data-do="restore" data-n="${b.name}">Einspielen</button><button class="ic red" data-do="rmBackup" data-n="${b.name}" aria-label="Backup löschen" title="Löschen">${icon('trash')}</button></div></div>`; }) : h`<p class="mut" style="padding:12px 0">Noch keine Backups.</p>`}</div>`)}
  ${box('mail', 'E-Mail bei neuen Anfragen', h`<p class="mut">Neue Anfragen gehen nur an die Adressen in diesem Feld. Alle Empfänger können sie über die Knöpfe in der E-Mail bestätigen oder ablehnen, auch ohne Benutzerkonto. Trage deshalb nur persönliche Adressen ein. Ist für einen Termin niemand verantwortlich, werden diese Adressen 7 Tage vorher daran erinnert.</p>${!d.notify.length && h`<p class="note"><b>Kein Empfänger eingetragen.</b> Bei neuen Anfragen wird niemand per E-Mail benachrichtigt.</p>`}${d.mail_error && h`<p class="err">Letzter Versand fehlgeschlagen: ${d.mail_error}</p>`}
  <form class="col" data-form="mail" data-auto><label>Empfänger (eine Adresse pro Zeile)<textarea name="notify" rows="3">${d.notify.join('\n')}</textarea></label><div class="two"><label>SMTP-Server<input name="host" value="${m.host}" placeholder="smtp.example.org"></label><label>Port<input type="number" name="port" min="1" max="65535" required value="${m.port}"></label></div><label>Verschlüsselung<select name="security">${[['starttls', 'STARTTLS (meist Port 587)'], ['ssl', 'TLS (meist Port 465)'], ['none', 'Keine (nur im eigenen Netz)']].map(([k, n]) => h`<option value="${k}" ${raw(k === m.security ? 'selected' : '')}>${n}</option>`)}</select></label><label>Absenderadresse<input name="sender" type="email" value="${m.sender}"></label><div class="two"><label>Benutzername<input name="user" value="${m.user}" autocomplete="off"></label><label>Passwort${pw(`name="password" type="password" autocomplete="new-password" placeholder="${m.has_password ? 'Gespeichert' : ''}"`)}</label></div><p class="err" role="alert"></p><div class="row wrap"><button type="button" class="b o" data-do="testMail">Testmail an mich</button></div></form>`)}
  ${box('privacy', 'Datenschutz', h`<p class="mut">Nach Ablauf der Frist werden Anfragen gelöscht und Namen aus vergangenen angefragten Terminen entfernt.</p><form class="col" data-form="privacy" data-auto><div class="two" style="align-items:end"><label>Kontaktdaten löschen (Tage nach dem Termin)<input type="number" name="retention_days" min="0" max="3650" required value="${d.retention_days}"></label><label>Abgelehnte und abgesagte Anfragen löschen (nach Tagen)<input type="number" name="retention_rejected_days" min="0" max="3650" required value="${d.retention_rejected_days}"></label></div><label>Datenschutzhinweise (Vorlage, bitte prüfen und Verantwortliche ergänzen)<textarea name="privacy" rows="9">${d.privacy || d.privacy_default}</textarea></label><label>Impressum<textarea name="imprint" rows="5">${d.imprint}</textarea></label><p class="err" role="alert"></p></form>`)}
  ${box('reset', 'Kalender zurücksetzen', h`<p class="mut">Löscht alle Termine, Anfragen, Status, Beschreibungen, Dienste, „Keine Zeit“ und Schließzeiten. Benutzer, Stände und Einstellungen bleiben.</p><div><button class="b o d2" data-do="reset">Zurücksetzen …</button></div>`)}</section>
  <section class="col">${box('holidays', 'Feiertage', h`<p class="mut">Der Name des Feiertags steht im Kalender, auch für Gäste. Feiertage, die nur in einzelnen Gemeinden gelten, sind nicht enthalten.</p><label>Bundesland<select id="land" data-hol>${[['', 'Keine Feiertage anzeigen'], ...Object.entries(d.states)].map(([k, n]) => h`<option value="${k}" ${raw(k === d.holiday_state ? 'selected' : '')}>${n}</option>`)}</select></label><label class="chk"><input type="checkbox" id="holClose" data-hol ${raw(d.holiday_close ? 'checked' : '')} ${raw(d.holiday_state ? '' : 'disabled')}><span>Stände an Feiertagen schließen<br><small class="mut">Einzelne Tage kannst du im Kalender über den Status trotzdem öffnen.</small></span></label><p class="mut">Form, Farbe und Größe des Zeichens am Datum stellst du unter „Darstellung“ ein.</p>`)}
  ${box('guests', 'Was Gäste sehen', h`<p class="mut">Gäste sehen im öffentlichen Kalender nur, was hier angehakt ist, angemeldete Benutzer immer alles. Trainingstage erscheinen, sobald unter „Stände“ welche eingestellt sind. Gibt es nichts zu sehen, erscheint dort nur die Anmeldung. Termine, Anfragen und schon verschickte Links bleiben immer erhalten.</p><div class="col gs">${[['guestsOn', '', d.guest_booking, 'Freie Termine und Anfragen', 'Status der Stände und Formular zum Anfragen'], ['guestTrain', 'training', d.guest_training, KINDS.training.name, 'Trainingstage mit Uhrzeit und Ständen'], ['guestTrain', 'youth', d.guest_youth, KINDS.youth.name, 'Trainingstage der Jugend mit Uhrzeit und Ständen']].map(([a, k, on, n, x]) => h`<label class="chk"><input type="checkbox" data-do="${a}" data-k="${k}" ${raw(on ? 'checked' : '')}><span>${n}<br><span class="mut">${x}</span></span></label>`)}</div><div class="col" id="cancels" ${raw(d.guest_booking ? '' : 'hidden')}><div><h3>Absagen durch Gäste</h3><p class="mut">Eingeschaltet enthält jede neue Bestätigung einen persönlichen Link zum Absagen, gültig bis zum Beginn der Schießzeit. Die Empfänger für neue Anfragen bekommen dann eine E-Mail. Beim Ausschalten werden auch schon verschickte Links ungültig.</p></div><label class="chk"><input type="checkbox" data-do="cancelOn" ${raw(d.guest_cancel ? 'checked' : '')}>Gäste dürfen ihren Termin selbst absagen</label>${(!d.public_url || !m.host) && h`<p class="note">Dafür fehlt noch ${[!m.host && 'der E-Mail-Versand', !d.public_url && 'die öffentliche Adresse (BASE_URL)'].filter(Boolean).join(' und ')}. Solange enthält die Bestätigung keinen Link.</p>`}</div>`)}
  ${box('own', 'Individuelle Termine', h`<p class="mut">Eingeschaltet können alle Benutzer über „Termin an diesem Tag“ eigene Termine anlegen. Ausgeschaltet ist das für alle ausgeblendet, auch für Administratoren, den ICS-Import und verbundene Handys. Vorhandene Termine bleiben und lassen sich weiter ändern oder löschen. Anfragen und Status sind nicht betroffen.</p><label class="chk"><input type="checkbox" data-do="ownOn" ${raw(d.own_events ? 'checked' : '')}>Benutzer können eigene Termine anlegen</label>`)}</section></div>`);
  for (const k in LINES) foldLine(k);
  showEvery();
};
const showEvery = () => { const f = $('[data-form=backup]'); if (f) $$('[data-every]', f).forEach(e => { e.hidden = e.dataset.every !== f.elements.every.value; }); };
document.addEventListener('change', e => { if (e.target.name === 'every') showEvery(); });
const readColors = () => { const c = { light: {}, dark: {} }; $$('[data-c]').forEach(e => { const [m, k] = e.dataset.c.split('.'); c[m][k] = e.value; }); return c; };
const fills = v => $$('[data-fill]').filter(e => e.dataset.v === v).map(e => e.dataset.fill);
const px = (id, k) => { const e = $('#' + id); return e.value !== '' && e.validity.valid ? +e.value : S.cfg.outline[k]; }; // beim Tippen gilt so lange der alte Wert
const readEdge = () => ({ on: fills('none'), width: px('ow', 'width'), vacation: px('vh', 'vacation'), hatch: fills('hatch'), join: $('#join').checked, phone: $('#phone').checked, line: px('hw', 'line'), gap: px('hg', 'gap'), bar: px('lh', 'bar'), radius: px('rb', 'radius'), pill: px('rs', 'pill'), split: $('#split').value });
document.addEventListener('input', e => {
  if (e.target.dataset?.c) for (const p of ['#prev', '#lprev']) paint($(p), readColors());
  if (e.target.id === 'loadOn') $('#loadset').hidden = !e.target.checked;
  const od = e.target.dataset || {};
  if (od.fill || ['ow', 'vh', 'join', 'phone', 'hw', 'hg', 'lh', 'rb', 'rs', 'split'].includes(e.target.id)) {
    if (od.fill) { const t = e.target, v = od.v = nextFill[od.v]; t.checked = v !== 'none'; t.toggleAttribute('data-sub', v === 'hatch'); t.title = FILL[v]; t.setAttribute('aria-label', `${CNAMES[od.fill]}: ${FILL[v]}`); }
    const o = readEdge(); paintEdge(o); $('#phl').hidden = !o.hatch.length; $$('[data-if]').forEach(l => { l.hidden = !o.hatch.length && (l.dataset.if === 'hatch' || !o.on.length); });
  }
});
A.stdColors = () => { $$('[data-form=colors] [data-c]').forEach(e => { const [m, k] = e.dataset.c.split('.'); e.value = STD[m][k]; }); paint($('#prev'), readColors()); return autosave($('[data-form=colors]')); };
async function saveLook() {
  const o = readEdge(); if (JSON.stringify(o) !== JSON.stringify(S.cfg.outline)) { await api('PUT', 'admin/outline', o); S.cfg.outline = o; }
  const c = readColors(), same = JSON.stringify(c) === JSON.stringify(STD); await api('PUT', 'admin/colors', { colors: same ? null : c }); S.cfg.colors = same ? null : c; paint(document.documentElement, S.cfg.colors);
}
F.weekFill = async () => {
  const w = { on: $('#wkOn').checked, light: $('#wk-light').value, dark: $('#wk-dark').value }; $('#wkCol').hidden = !w.on;
  await api('PUT', 'admin/week-fill', w); S.cfg.week_fill = w; paintWeeks(w); toast('Gespeichert');
};
F.load = async () => {
  const on = $('#loadOn').checked; if (on !== S.cfg.load) { await api('PUT', 'admin/load', { on }); S.cfg.load = on; }
  await saveLook(); toast('Gespeichert');
};
F.colors = async f => {
  const l = Object.fromEntries($$('[data-l]', f).map(e => [e.dataset.l, e.value.trim()]));
  if (Object.keys(STDN).some(k => (l[k] || STDN[k]) !== NAMES[k])) {
    S.cfg.labels = (await api('PUT', 'admin/labels', { labels: l })).labels; setNames(S.cfg.labels);
    $$('[data-l]', f).forEach(e => { if (e !== document.activeElement) e.value = S.cfg.labels[e.dataset.l] || ''; });
  }
  await saveLook(); toast('Gespeichert');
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
F.backup = async f => { const d = formData(f); await api('PUT', 'admin/backup', { ...d, keep: +d.keep, weekday: +d.weekday, day: +d.day }); S.sys = await api('GET', 'admin/system'); const n = $('#bnext'); if (n) n.textContent = nextBackup(); toast('Gespeichert'); };
const nextBackup = () => `${short(S.sys.backup_next)}, ${S.sys.backup_next.slice(11)} Uhr`;
F.backupPw = async f => { await api('PUT', 'admin/backup', { keep: S.sys.backup_keep, time: S.sys.backup_time, password: formData(f).password }); toast('Backup-Passwort festgelegt'); await V.system(); };
const newLogo = async t => { S.cfg = await api('GET', 'public/config'); tabIcon(); toast(t); await V[S.view](); };
/* Verkleinert das Bild vor dem Hochladen. Das spart Ladezeit und entfernt Zusatzangaben wie den Aufnahmeort. */
async function shrink(file) {
  let img; try { img = await createImageBitmap(file); } catch { throw new ApiError({ error: 'Das Bild lässt sich nicht öffnen. Bitte PNG, JPG oder WebP auswählen.' }, 400); }
  const c = document.createElement('canvas'), f = Math.min(1, 640 / img.width, 320 / img.height);
  c.width = Math.max(1, Math.round(img.width * f)); c.height = Math.max(1, Math.round(img.height * f));
  const x = c.getContext('2d'); x.imageSmoothingQuality = 'high'; x.drawImage(img, 0, 0, c.width, c.height);
  return new Promise(r => c.toBlob(r, 'image/png'));
}
A.logoUp = d => {
  const i = $('#logoFile'); i.value = '';
  i.onchange = () => i.files[0] && guarded(async () => { await api('PUT', 'admin/logo/' + d.m, await shrink(i.files[0])); await newLogo('Logo gespeichert'); }, null, []);
  i.click();
};
A.rmLogo = async d => { if (await ask('Logo löschen?', d.m === 'dark' ? 'Das Logo für das dunkle Design wird entfernt.' : 'Das Logo wird entfernt.', 'Löschen')) { await api('DELETE', 'admin/logo/' + d.m); await newLogo('Logo gelöscht'); } };
A.mkBackup = async () => { await api('POST', 'admin/backups'); toast('Backup erstellt'); await V.system(); };
A.rmBackup = async d => { if (await ask('Backup löschen?', d.n, 'Löschen')) { await api('DELETE', 'admin/backups/' + d.n); await V.system(); } };
const restoreForm = n => open(h`<form class="col" data-form="restore" data-n="${n}"><h2>Backup einspielen</h2><p>Alle aktuellen Daten werden durch das Backup ersetzt. Der jetzige Stand wird vorher gesichert. Danach müssen sich alle neu anmelden.</p>${!n && h`<label>Backup-Datei<input type="file" name="file" accept=".skb" required></label>`}<label>Backup-Passwort (nur nötig, wenn es geändert wurde oder das Backup von einem anderen Server stammt)${pw(`type="password" name="password" autocomplete="off"`)}</label><p class="err" role="alert"></p><div class="row wrap"><button class="b p">Einspielen</button><button type="button" class="b o" data-do="close">Abbrechen</button></div></form>`);
A.restore = d => restoreForm(d.n); A.restoreUp = () => restoreForm('');
F.restore = async f => { const b = new FormData(); b.append('password', val(f, 'password')); if (f.dataset.n) b.append('name', f.dataset.n); else b.append('file', f.elements.file.files[0]); await api('POST', 'admin/restore', b); dlg.close(); S.me = null; S.cfg = await api('GET', 'public/config'); look(); login(); toast('Backup eingespielt. Bitte neu anmelden.'); };
F.mail = async f => {
  const d = formData(f), had = S.sys.smtp.has_password;
  if (d.host.trim() && !d.sender.trim()) throw new ApiError({ error: 'Bitte ergänze die Absenderadresse.' }, 400);
  await api('PUT', 'admin/mail', { ...d, port: +d.port, notify: d.notify.split(/[\s,;]+/).filter(Boolean) });
  S.sys = await api('GET', 'admin/system'); const has = S.sys.smtp.has_password; f.elements.password.placeholder = has ? 'Gespeichert' : '';
  toast(had && !has && d.user ? 'Gespeichert. Server oder Benutzername sind neu, bitte gib das Passwort noch einmal ein.' : 'Gespeichert');
};
A.assignOn = async (d, e) => { const on = e.checked; try { await api('PUT', 'me/assign-mail', { on }); } catch (x) { e.checked = !on; throw x; } toast(on ? 'E-Mail bei neuer Zuteilung eingeschaltet' : 'E-Mail bei neuer Zuteilung ausgeschaltet'); };
A.ownOn = async (d, e) => {
  const on = e.checked;
  try { await api('PUT', 'admin/own-events', { on }); } catch (x) { e.checked = !on; throw x; }
  toast(on ? 'Individuelle Termine eingeschaltet' : 'Individuelle Termine ausgeschaltet');
};
A.weeksOn = async (d, e) => {
  const on = e.checked;
  try { await api('PUT', 'admin/weeks', { on }); } catch (x) { e.checked = !on; throw x; }
  $('#wkSet').hidden = !on; S.cfg = await api('GET', 'public/config'); toast(on ? 'Kalenderwochen eingeschaltet' : 'Kalenderwochen ausgeschaltet');
};
A.guestsOn = async (d, e) => {
  const on = e.checked;
  if (!on && !await ask('Anfragen für Gäste ausschalten?', 'Gäste sehen dann nicht mehr, was frei ist, und können nichts anfragen.', 'Ausschalten')) { e.checked = true; return; }
  try { await api('PUT', 'admin/guest-booking', { on }); } catch (x) { e.checked = !on; throw x; }
  S.cfg = await api('GET', 'public/config'); $('#cancels').hidden = !on; $('.side nav').innerHTML = menu(); toast(on ? 'Anfragen für Gäste eingeschaltet' : 'Anfragen für Gäste ausgeschaltet');
};
A.guestTrain = async (d, e) => {
  const on = e.checked;
  try { await api('PUT', 'admin/guest-training', { kind: d.k, on }); } catch (x) { e.checked = !on; throw x; }
  S.cfg = await api('GET', 'public/config'); toast(`${KINDS[d.k].name}: für Gäste ${on ? 'sichtbar' : 'ausgeblendet'}`);
};
document.addEventListener('change', ({ target: t }) => {
  if (!t.matches?.('[data-hol]')) return;
  guarded(async () => {
    if (t.id === 'land' || t.id === 'holClose') {
      const state = $('#land').value, c = $('#holClose'), close = !!state && c.checked;
      try { await api('PUT', 'admin/holidays', { state, close }); } catch (e) { await V.system(); throw e; }
      c.disabled = !state; c.checked = close; S.sys.holiday_state = state; S.sys.holiday_close = close;
    } else {
      if (!t.validity.valid) { const o = S.cfg.holiday_mark.size; t.value = o; showMark(); throw new ApiError({ error: 'Größe: bitte eine Zahl von 60 bis 140 eingeben.' }, 400); }
      const mark = markIn(); await api('PUT', 'admin/holidays', { state: S.sys.holiday_state, close: S.sys.holiday_close, mark });
      S.cfg.holiday_mark = mark; paintMark(document.documentElement, mark); showMark();
    }
    toast('Gespeichert');
  }, null, []);
});
const markIn = () => ({ shape: $('#fxShape').value, color: $('#fxColor').value, size: $('#fxSize').validity.valid ? +$('#fxSize').value : S.cfg.holiday_mark.size });
function showMark() { const m = markIn(), p = $('#fxPrev'); paintMark(p, m); $$('.fx', p).forEach(e => { e.className = fx(m.shape); }); }
document.addEventListener('input', ({ target: t }) => { if (t.matches?.('#fxShape, #fxColor, #fxSize')) showMark(); });
A.stdMark = () => { $('#fxShape').value = 'cross'; $('#fxColor').value = '#3b82f6'; $('#fxSize').value = 100; $('#fxSize').dispatchEvent(new Event('change', { bubbles: true })); };
/* Zurücksetzen: erst zeigen, was gelöscht wird, dann Passwort und gegebenenfalls 2FA-Code abfragen. */
A.reset = async () => {
  const d = await api('GET', 'admin/reset');
  open(h`<form class="col" data-form="reset"><h2>Kalender zurücksetzen</h2><p>Diese Einträge werden für alle Benutzer gelöscht, auch auf den verbundenen Handys:</p><div class="cnt">${d.counts.map(c => h`<span>${c.name}</span><b>${c.count.toLocaleString('de-DE')}</b>`)}</div><p class="mut">Benutzer, Stände, Logo, Farben und Einstellungen bleiben. Direkt davor wird ein Backup erstellt. Klappt das nicht, wird nichts gelöscht.</p>
  <input type="hidden" autocomplete="username" value="${S.me.email}"><label>Dein Passwort${pw(`name="password" type="password" required autocomplete="current-password"`)}</label>${d.totp && h`<label>2FA-Code<input name="code" required inputmode="text" autocomplete="one-time-code" maxlength="40"></label>`}<p class="err" role="alert"></p><div class="row wrap"><button class="b dng">Endgültig löschen</button><button type="button" class="b o" data-do="close">Abbrechen</button></div></form>`);
};
F.reset = async f => { await api('POST', 'admin/reset', formData(f)); dlg.close(); S.open = 0; toast('Kalender zurückgesetzt. Das Backup steht in der Liste.'); await V.system(); };
A.cancelOn = async (d, e) => { const on = e.checked; try { await api('PUT', 'admin/guest-cancel', { on }); } catch (x) { e.checked = !on; throw x; } toast(on ? 'Gäste dürfen selbst absagen' : 'Absagen durch Gäste ausgeschaltet'); };
A.testMail = async () => { if (await autosave($('[data-form=mail]'))) toast('Testmail gesendet an ' + (await api('POST', 'admin/mail/test')).to); };
F.privacy = async f => {
  const short = ['retention_days', 'retention_rejected_days'].filter(k => +f.elements[k].value < S.sys[k]);
  // Eine kürzere Frist löscht sofort und endgültig, deshalb nicht ohne Rückfrage.
  if (short.length && !await ask('Löschfrist verkürzen?', 'Ältere Kontaktdaten und Anfragen außerhalb der neuen Frist werden sofort und endgültig gelöscht.', 'Verkürzen')) short.forEach(k => { f.elements[k].value = S.sys[k]; });
  const d = formData(f); await api('PUT', 'admin/privacy', { ...d, retention_days: +d.retention_days, retention_rejected_days: +d.retention_rejected_days });
  S.sys = await api('GET', 'admin/system'); S.cfg = await api('GET', 'public/config'); if (!d.privacy.trim()) f.elements.privacy.value = S.sys.privacy_default; toast('Gespeichert');
};
document.addEventListener('change', e => { const f = e.target.form; if (f && 'auto' in f.dataset) autosave(f); });

/* ---------- Selbsttätig aktualisieren ---------- */
/* Beim Zurückkehren sofort, sonst alle 30 Sekunden. Neu gezeichnet wird nur, wenn sich wirklich etwas geändert hat.
   Nach einem Update lädt die Seite neu. Solange jemand etwas eingibt, ein Fenster offen ist oder ein Finger aufliegt, wird gewartet. */
const EVERY = 30000;
let checked = Date.now(), lastTouch = 0, held = false, checking = false;
for (const t of ['touchstart', 'touchend', 'touchcancel']) document.addEventListener(t, e => { held = e.touches.length > 0; lastTouch = Date.now(); }, { capture: true, passive: true });
document.addEventListener('pointerdown', () => { lastTouch = Date.now(); }, true);
const LIVE = { kalender: () => 'calendar?month=' + S.month, dienste: () => 'duties', anfragen: () => 'requests' };
function liveUrl() {
  if (S.me) return !S.me.must_change && $('.app') ? LIVE[S.view]?.() : undefined;
  return S.reload === loadPublic && $('.pub') ? monthUrl() : undefined;
}
function atRest() {
  if (document.hidden || dlg.open || S.busy || held || Date.now() - lastTouch < 700 || $('.pub [role=status]')) return false;
  if (document.activeElement?.matches('input,select,textarea')) return false;
  return ![...$('#req')?.elements || []].some(e => e.matches('input:not([type=checkbox]),textarea') && e.value);
}
/* Angefangene Eingaben, auch wenn gerade kein Feld den Fokus hat. */
const typed = () => $$('form:not([data-auto]) input:not([type=checkbox],[type=radio],[type=file]), form:not([data-auto]) textarea').some(e => e.value !== e.defaultValue);
async function refresh() {
  const url = liveUrl(); if (checking || !atRest()) return;
  checking = true; checked = Date.now();
  try {
    const n = calls, [cfg, now] = await Promise.all([api('GET', 'public/config', undefined, true), url && api('GET', url, undefined, true)]);
    if (n !== calls || url !== liveUrl() || !atRest()) { checked = 0; return; } // inzwischen selbst etwas getan, gleich noch einmal
    if (JSON.parse(cfg).version !== S.version && !typed()) { location.reload(); return; } // neue Programmversion
    if (!url) return;
    const setup = cfg !== seen.get('public/config');
    if (!setup && now === seen.get(url)) return;
    if (setup) {
      S.cfg = JSON.parse(cfg); seen.set('public/config', cfg);
      if (!S.me && !S.cfg.guests) { location.replace('/intern'); return; }
      look();
      if (!S.me && S.stand !== 'all' && !S.cfg.stands.some(s => s.id === S.stand)) S.stand = S.cfg.stands.length > 1 ? 'all' : S.cfg.stands[0].id;
    }
    const b = document.activeElement?.dataset || {}, key = b.do && `[data-do="${b.do}"]` + ['d', 'id', 'n'].filter(k => k in b).map(k => `[data-${k}="${b[k]}"]`).join(''), y = scrollY;
    await (S.me ? V[S.view]() : loadPublic());
    if (key && !dlg.open) $$(key).find(e => e.offsetParent)?.focus({ preventScroll: true });
    if (!held) scrollTo(0, y);
  } catch { /* ohne Verbindung beim nächsten Mal */ } finally { checking = false; }
}
setInterval(() => { if (Date.now() - checked >= EVERY) refresh(); }, 2000);
const back = () => { checked = 0; refresh(); };
document.addEventListener('visibilitychange', () => { if (!document.hidden) back(); });
addEventListener('pageshow', e => { if (e.persisted) back(); });
addEventListener('focus', () => { if (Date.now() - checked > 3000) back(); });
addEventListener('online', back);

/* ---------- Start ---------- */
(async () => {
  try { S.cfg = await api('GET', 'public/config'); } catch (e) { root.textContent = e.message; return; }
  S.version = S.cfg.version; look(); S.month = S.cfg.today.slice(0, 7);
  if (location.pathname === '/anfrage') await decision();
  else if (location.pathname === '/absage') await guestCancel();
  else if (location.pathname === '/' && !S.cfg.guests) location.replace('/intern');
  else if (location.pathname === '/intern') {
    let me; try { me = (await api('GET', 'me')).me; } catch { login(); return; }
    enter(me);
  } else { S.stand = S.cfg.stands.length > 1 ? 'all' : S.cfg.stands[0].id; S.reload = loadPublic; guarded(loadPublic, null, []); }
})();
