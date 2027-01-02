"""Web-API und Auslieferung der Oberfläche."""
import base64
import datetime as dt
import functools
import hashlib
import io
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

import pyotp
import segno
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from flask import Flask, g, jsonify, request, send_file, session
from flask.sessions import SecureCookieSessionInterface
from itsdangerous import BadData, URLSafeSerializer
from markupsafe import escape
from PIL import Image
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from werkzeug.middleware.proxy_fix import ProxyFix

from . import backup, db, events, holidays, jobs
from .events import WEEKDAYS, people, split_link

PH = PasswordHasher()
DUMMY = PH.hash("unbenutzt")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}")
PHONE = re.compile(r"\+?[0-9][0-9 ()/.-]{4,28}[0-9]")
VERSION = (Path(__file__).parent.parent / "VERSION").read_text().strip()
CONTROL = Path(os.environ.get("CONTROL_DIR", "/control"))
BASE_URL = os.environ.get("BASE_URL", "").rstrip("/")
STATUS = ("free", "partial", "full", "closed")
STATUS_NAMES = {"free": "Frei", "partial": "Teilweise belegt", "full": "Ausgebucht", "closed": "Geschlossen"}


class Throttle:
    """Zählt Fehlversuche im Arbeitsspeicher. Es werden keine IP-Adressen gespeichert."""

    def __init__(self):
        self.hits, self.lock = {}, threading.Lock()

    def count(self, key, window):
        with self.lock:
            now = time.time()
            if len(self.hits) > 5000:
                self.hits = {k: v for k, v in self.hits.items() if v[-1] > now - 3600}
            hits = [t for t in self.hits.get(key, []) if t > now - window]
            return len(hits)

    def blocked(self, key, limit=10, window=900):
        return self.count(key, window) >= limit

    def fail(self, key):
        with self.lock:
            self.hits[key] = self.hits.get(key, [])[-99:] + [time.time()]

    def clear(self, key):
        with self.lock:
            self.hits.pop(key, None)


throttle = Throttle()


class Err(Exception):
    def __init__(self, text, code=400, **extra):
        self.text, self.code, self.extra = text, code, extra


class Sessions(SecureCookieSessionInterface):
    def get_cookie_secure(self, app):
        return request.is_secure

    def get_signing_serializer(self, app):
        app.secret_key = db.get("secret")  # wechselt nach dem Einspielen eines Backups
        return super().get_signing_serializer(app)

    def should_set_cookie(self, app, session):
        # Die selbsttätige Aktualisierung zählt nicht als Nutzung, sonst liefe eine offene Seite nie ab.
        return session.modified if request.headers.get("X-Background") else super().should_set_cookie(app, session)


app = Flask(__name__, static_folder="static", static_url_path="/static")
app.session_interface = Sessions()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_NAME="sk",
                  PERMANENT_SESSION_LIFETIME=dt.timedelta(hours=12), MAX_CONTENT_LENGTH=1_000_000)
app.json.sort_keys = False


def new_password():
    abc = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(abc) for _ in range(5)) for _ in range(4))


def body():
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        raise Err("Ungültige Anfrage.")
    return d


def text(d, key, label, limit=200, need=True):
    v = d.get(key, "")
    if not isinstance(v, str) or len(v) > limit:
        raise Err(f"{label} ist ungültig.")
    v = v.replace("\r\n", "\n").strip()
    if key not in ("note", "message", "imprint", "privacy"):
        v = re.sub(r"[\x00-\x1f\x7f]+", " ", v)
    if need and not v:
        raise Err(f"{label} fehlt.")
    return v


def email(v):
    v = v.strip().lower() if isinstance(v, str) else ""
    if not EMAIL.fullmatch(v):
        raise Err("Bitte eine gültige E-Mail-Adresse eingeben.")
    return v


def date(v):
    try:
        d = dt.date.fromisoformat(v)
    except (TypeError, ValueError):
        raise Err("Ungültiges Datum.") from None
    if not 2000 <= d.year <= 2100:
        raise Err("Ungültiges Datum.")
    return d


def span(d):
    try:
        s, e = (dt.datetime.strptime(d.get(k) or "", events.FMT) for k in ("start", "end"))
    except (TypeError, ValueError):
        raise Err("Ungültige Uhrzeit.") from None
    date(s.date().isoformat())
    if e <= s:
        raise Err("Das Ende muss nach dem Beginn liegen.")
    if e - s > dt.timedelta(days=60):
        raise Err("Der Termin ist zu lang.")
    return s, e


def number(d, key, lo, hi, label):
    v = d.get(key)
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise Err(f"{label}: bitte eine Zahl von {lo} bis {hi} eingeben.")
    return v


def stand_ids(d):
    ids = d.get("stands")
    if not isinstance(ids, list) or not ids:
        raise Err("Stand fehlt.")
    return [stand(i)["id"] for i in ids]


def stand(sid, active=False):
    r = db.one("SELECT * FROM stands WHERE id=?", sid) if isinstance(sid, int) else None
    if not r or (active and not r["active"]):
        raise Err("Stand nicht gefunden.", 404)
    return r


def fetch(table, rid):
    r = db.one(f"SELECT * FROM {table} WHERE id=?", rid)
    if not r:
        raise Err("Nicht gefunden.", 404)
    return r


def need(role="user", fresh=False):
    """Verlangt eine Anmeldung. fresh=True erlaubt auch Konten, die ihr Startpasswort noch ändern müssen.
    Betrachter sehen nur die Belegung. Für sie ist alles gesperrt, was nicht mit role="any" ausdrücklich erlaubt ist."""
    def deco(fn):
        @functools.wraps(fn)
        def inner(*a, **k):
            u = db.one("SELECT * FROM users WHERE id=?", session.get("uid", 0))
            if not u or u["version"] != session.get("v"):
                if "uid" in session:  # eine halb fertige 2FA-Anmeldung bleibt bestehen
                    session.clear()
                raise Err("Bitte anmelden.", 401)
            if u["must_change"] and not fresh:
                raise Err("Bitte zuerst das Passwort ändern.", 403)
            if role == "admin" and u["role"] != "admin":
                raise Err("Dafür fehlen dir die Rechte.", 403)
            if u["role"] == "viewer" and role != "any":
                raise Err("Mit deinem Konto kannst du nur die Belegung ansehen.", 403)
            g.user = u
            return fn(*a, **k)
        return inner
    return deco


def check_password(user, pw):
    try:
        return PH.verify(user["password"] if user else DUMMY, pw if isinstance(pw, str) else "") and bool(user)
    except (Argon2Error, InvalidHashError):
        return False


def confirm_password(pw):
    key = f"pw:{g.user['id']}"
    if throttle.blocked(key):
        raise Err("Zu viele Versuche. Bitte in 15 Minuten erneut versuchen.", 429)
    if not check_password(g.user, pw):
        throttle.fail(key)
        raise Err("Das Passwort ist falsch.")


def check_totp(user, code):
    """Akzeptiert den Code der App (einmalig) oder einen Wiederherstellungscode."""
    code = re.sub(r"[\s-]", "", code if isinstance(code, str) else "").lower()
    with db.tx():
        user = db.one("SELECT * FROM users WHERE id=?", user["id"])
        step = int(time.time()) // 30
        if re.fullmatch(r"\d{6}", code):
            for s in (step - 1, step, step + 1):
                if s > user["totp_step"] and secrets.compare_digest(pyotp.TOTP(user["totp_secret"]).at(s * 30), code):
                    db.run("UPDATE users SET totp_step=? WHERE id=?", s, user["id"])
                    return True
        elif code:
            for h in json.loads(user["recovery"]):
                if h == recovery_hash(user, code):
                    rest = [x for x in json.loads(user["recovery"]) if x != h]
                    db.run("UPDATE users SET recovery=? WHERE id=?", json.dumps(rest), user["id"])
                    return True
    return False


def recovery_hash(user, code):
    return hashlib.sha256(f"{user['id']}:{code}".encode()).hexdigest()


def login_session(user, login=False):
    if login:
        db.run("UPDATE users SET last_login=? WHERE id=?", events.now().strftime(events.FMT), user["id"])
    session.clear()
    session.permanent = True
    session.update(uid=user["id"], v=user["version"])


def me(u):
    return {"id": u["id"], "email": u["email"], "name": u["name"], "role": u["role"], "totp": bool(u["totp_on"]),
            "must_change": bool(u["must_change"]), "recovery_left": len(json.loads(u["recovery"])), "remind": json.loads(u["remind"]), "assign_mail": bool(u["assign_mail"]),
            "open_requests": db.one("SELECT count(*) n FROM requests WHERE status='open'")["n"] if u["role"] != "viewer" else 0}


PALETTE = ("#3b82f6", "#e0529c", "#22a565", "#e8890c", "#8b5cf6", "#14a3b8", "#d94a3d", "#a3821a", "#64748b", "#b5388a")


def team():
    """Alle Benutzer mit Farbe. Wer noch keine hat, bekommt die erste freie."""
    rows = db.all("SELECT id, name, color, role FROM users ORDER BY id")
    for u in rows:
        if not u["color"]:
            used = {x["color"] for x in rows}
            u["color"] = next((c for c in PALETTE if c not in used), PALETTE[u["id"] % len(PALETTE)])
            db.run("UPDATE users SET color=? WHERE id=?", u["color"], u["id"])
    return rows


def ok(**k):
    return jsonify({"ok": True, **k})


@app.before_request
def guard():
    # Eigener Header: Fremde Webseiten können ihn ohne CORS-Freigabe nicht senden.
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-Standkalender") != "1":
        raise Err("Ungültige Anfrage.", 403)


@app.after_request
def headers(r):
    r.headers.update({
        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                   "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()"})
    if request.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    elif request.path.startswith("/logo/") and request.args.get("v") and r.status_code == 200:
        r.headers["Cache-Control"] = "public, max-age=31536000, immutable"  # ein neues Logo hat eine neue Adresse
    elif not request.path.startswith("/static/fonts/"):
        r.headers["Cache-Control"] = "no-cache"
    return r


@app.errorhandler(Err)
def on_err(e):
    return jsonify({"error": e.text, **e.extra}), e.code


@app.errorhandler(ValueError)
def on_value(e):
    app.logger.info("Abgelehnt: %s", e)
    return jsonify({"error": str(e)}), 400


@app.errorhandler(HTTPException)
def on_http(e):
    names = {404: "Nicht gefunden.", 405: "Nicht erlaubt.", 413: "Die Datei ist zu groß."}
    return jsonify({"error": names.get(e.code, "Ungültige Anfrage.")}), e.code


@app.errorhandler(Exception)
def on_crash(e):
    app.logger.exception("Interner Fehler")
    return jsonify({"error": "Interner Fehler. Details stehen im Protokoll des Containers."}), 500


# --- Seiten ---------------------------------------------------------------------------------------------------------

@app.get("/")
@app.get("/intern")
@app.get("/anfrage")
@app.get("/absage")
def index():
    return app.send_static_file("index.html")


@app.get("/logo/<mode>")
def logo(mode):
    if mode not in db.get("logos"):
        raise Err("Nicht gefunden.", 404)
    x = db.get("logo_" + mode)
    return app.response_class(base64.b64decode(x["data"]), mimetype=x["type"])


ICON_SIZES = (180, 192, 512)


@functools.lru_cache(maxsize=12)
def icon_png(size, mark, safe):
    """Quadratisches Symbol aus dem Logo. safe lässt Rand, weil Android Symbole rund zuschneiden kann."""
    mode = "light" if "light" in db.get("logos") else "dark"
    img = Image.open(io.BytesIO(base64.b64decode(db.get("logo_" + mode)["data"])))
    img.thumbnail((2048, 2048))
    img = img.convert("RGBA")
    edge = round(size * (.66 if safe else .86))
    f = edge / max(img.size)
    img = img.resize([max(1, round(x * f)) for x in img.size], Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (size, size), "#ffffff" if mode == "light" else "#10191c")
    out.alpha_composite(img, ((size - img.width) // 2, (size - img.height) // 2))
    buf = io.BytesIO()
    out.convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def icon_mark():
    logos = db.get("logos")
    return logos.get("light") or logos.get("dark") or ""


@app.get("/app-icon/<int:size>.png")
@app.get("/app-icon/<int:size>-rund.png", defaults={"safe": True})
def app_icon(size, safe=False):
    if size not in ICON_SIZES:
        raise Err("Nicht gefunden.", 404)
    try:
        blob = icon_mark() and icon_png(size, icon_mark(), safe)
    except (OSError, ValueError, Image.DecompressionBombError):
        blob = None  # unlesbares Logo
    return app.response_class(blob, mimetype="image/png") if blob else app.send_static_file(f"app-{size}.png")


@app.get("/manifest.webmanifest")
def manifest():
    mark = icon_mark()[:16] or VERSION
    icon = lambda n, name, purpose: {"src": f"/app-icon/{name}.png?v={mark}", "sizes": f"{n}x{n}", "type": "image/png", "purpose": purpose}
    r = jsonify({"id": "/intern", "name": db.get("org"), "short_name": db.get("org"), "lang": "de", "start_url": "/intern", "scope": "/",
                 "display": "standalone", "background_color": "#10191c", "theme_color": "#123f50",
                 "icons": [icon(192, "192", "any"), icon(512, "512", "any"), icon(512, "512-rund", "maskable")]})
    r.mimetype = "application/manifest+json"
    return r


@app.get("/healthz")
def health():
    db.one("SELECT 1")
    return ok(version=VERSION)


@app.route("/.well-known/caldav", methods=["GET", "HEAD", "OPTIONS", "PROPFIND"])
def wellknown():
    return "", 301, {"Location": "/dav/"}


# --- Öffentlich -----------------------------------------------------------------------------------------------------

def stands_public():
    return db.all("SELECT id, name FROM stands WHERE active=1 ORDER BY position, id")


def training_names(kinds=events.TRAINING):
    return {k: db.get(k + "_name") for k in kinds}


def guest_training():
    """Arten von Trainingstagen, die Gäste sehen dürfen und für die es Tage mit einem aktiven Stand gibt."""
    ids = {s["id"] for s in stands_public()}
    return [k for k in events.TRAINING if db.get(f"guest_{k}") and any(t["open"] and ids - set(t["off"]) for t in db.get(k))]


@app.get("/api/public/config")
def public_config():
    today, booking = events.now().date(), db.get("guest_booking")
    guests = bool(booking or guest_training())
    return ok(org=db.get("org"), guests=guests, booking=booking, stands=stands_public() if guests else [], hours=events.hours() if booking else [],
              hours_name=db.get("hours_name") if booking else "", today=today.isoformat(),
              first=first_day().isoformat(), colors=db.get("colors"), outline=db.DEFAULTS["outline"] | db.get("outline"), load=db.get("show_load"), version=VERSION, labels=db.get("labels"), weeks=db.get("weeks"), week_fill=db.get("week_fill"), holiday_mark=db.get("holiday_mark"), logos=db.get("logos"),
              last=(today + dt.timedelta(days=db.get("max_days"))).isoformat(), imprint=db.get("imprint"),
              privacy=db.get("privacy") or default_privacy())


def default_privacy():
    return (f"Welche Daten wir verarbeiten\nBei einer Terminanfrage speichern wir Name, E-Mail-Adresse, Telefonnummer, "
            f"Wunschtermin, Personenzahl und deine Nachricht. Wir nutzen sie nur, um die Anfrage zu bearbeiten.\n\n"
            f"Wie lange wir sie speichern\nKontaktdaten löschen wir {db.get('retention_days')} Tage nach dem Termin, "
            f"abgelehnte und abgesagte Anfragen nach {db.get('retention_rejected_days')} Tagen. In verschlüsselten Backups können sie "
            f"bis zu deren Löschung enthalten sein.\n\nWas öffentlich ist\nDer öffentliche Kalender zeigt nur, ob ein "
            f"Stand frei, teilweise belegt, ausgebucht oder geschlossen ist.\n\nCookies und Dienste\nWir setzen kein Tracking ein und "
            f"laden keine Inhalte von anderen Anbietern. Ein Cookie wird nur bei der internen Anmeldung gesetzt.\n\n"
            f"Deine Rechte\nDu kannst Auskunft, Berichtigung und Löschung deiner Daten verlangen und dich bei einer "
            f"Datenschutzaufsichtsbehörde beschweren.")


def month_arg(m=None):
    m = m or request.args.get("month", "")
    first = date(m + "-01" if re.fullmatch(r"\d{4}-\d{2}", m) else "")
    return first - dt.timedelta(days=first.weekday()), 42


def first_day():
    """Heute, solange heute noch eine halbe Stunde Öffnungszeit übrig ist, sonst morgen."""
    now = events.now()
    late = now + dt.timedelta(minutes=30) >= events.day_hours(now.date())[2]
    return now.date() + dt.timedelta(days=int(late))


def next_month(ids):
    """Erster Monat mit einem buchbaren Tag, höchstens ein Jahr voraus. Sonst der aktuelle Monat."""
    today = events.now().date()
    day, last = first_day(), today + dt.timedelta(days=min(db.get("max_days"), 366))
    while day <= last:
        end = min(last, (day.replace(day=1) + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1))
        found = events.days(ids, day, (end - day).days + 1)
        if any(v["status"] in ("free", "partial") for sid in ids for v in found[sid].values()):
            return day.isoformat()[:7]
        day = end + dt.timedelta(days=1)
    return today.isoformat()[:7]


def guests_only():
    if not db.get("guest_booking"):
        raise Err("Der öffentliche Kalender ist zurzeit ausgeschaltet.", 403)


@app.get("/api/public/month")
def public_month():
    """Status je Tag für einen Stand oder zusammengefasst für alle (stand=all)."""
    booking, kinds = db.get("guest_booking"), guest_training()
    if not kinds:
        guests_only()
    names = {s["id"]: s["name"] for s in stands_public()}
    ids = list(names) if request.args.get("stand") == "all" else [stand(request.args.get("stand", type=int), active=True)["id"]]
    month = request.args.get("month") or (next_month(ids) if booking else events.now().date().isoformat()[:7])
    first, count = month_arg(month)
    # Bewusst nur der Status: keine Zeiten, keine Titel, keine Auslastung.
    shut = [c | {"on": [i for i in ids if c["stands"] is None or i in c["stands"]]}
            for c in events.closures(first, first + dt.timedelta(days=count - 1)) if c["public"]]
    by_stand, days, vacation, mixed, bookable = events.days(ids, first, count), {}, [], [], {}
    for d in by_stand[ids[0]]:
        each = {i: by_stand[i][d]["status"] for i in ids}
        days[d] = merged(each.values())
        if "full" in each.values() and days[d] in ("free", "partial"):
            mixed.append(d)
        # Nur öffentliche Schließzeiten sind als Urlaub erkennbar, andere Tage sind einfach geschlossen.
        if days[d] == "closed" and all(any(c["first"] <= d <= c["last"] and i in c["on"] for c in shut) for i in ids):
            vacation.append(d)
        bookable[d] = {i: v for i, v in each.items() if v in ("free", "partial")}
    shown = {d: n for d, n in holidays.between(first, first + dt.timedelta(days=count - 1)).items() if d[:7] == month}
    if not booking:  # nur Trainingstage freigegeben, dann verlässt auch kein Status den Server
        days, mixed, bookable = dict.fromkeys(days, "closed"), [], {}
    week = {k: [{"day": n, "from": t["from"], "to": t["to"], "stands": on} for n, t in enumerate(db.get(k))
                if t["open"] and (on := [i for i in ids if i not in t["off"]])] for k in kinds}
    return ok(month=month, holidays=shown, days=days, vacation=vacation, mixed=mixed, bookable=bookable,
              training=events.training(kinds, by_stand), training_week=week, names=training_names(kinds),
              closures=[{k: c[k] for k in ("first", "last", "title")}
                        | {"stands": [] if len(c["on"]) == len(ids) else [names[i] for i in c["on"]]} for c in shut if c["on"]])


def merged(each):
    """Status mehrerer Stände an einem Tag. Geschlossene zählen nicht. Ist nur ein Teil ausgebucht, ist der Tag teilweise belegt."""
    on = {v for v in each if v != "closed"}
    return "closed" if not on else on.pop() if len(on) == 1 else "partial"


@app.post("/api/public/requests")
def public_request():
    guests_only()
    d = body()
    if d.get("website"):  # unsichtbares Feld, das nur Bots ausfüllen
        return ok()
    ip = "req:" + (request.remote_addr or "")
    if throttle.blocked(ip, 5, 3600) or throttle.blocked("req", 60, 3600):
        raise Err("Zu viele Anfragen. Bitte später erneut versuchen.", 429)
    s = stand(d.get("stand"), active=True)
    day = date(d.get("date"))
    name, message = text(d, "name", "Name", 100), text(d, "message", "Nachricht", 1000, need=False)
    persons = number(d, "persons", 1, 99, "Anzahl der Personen")
    mail = email(d.get("email"))
    phone = text(d, "phone", "Telefonnummer", 30)
    if not PHONE.fullmatch(phone):
        raise Err("Bitte eine gültige Telefonnummer eingeben.")
    if d.get("consent") is not True:
        raise Err("Bitte der Speicherung deiner Angaben zustimmen.")
    now = events.now()
    if not first_day() <= day <= now.date() + dt.timedelta(days=db.get("max_days")):
        raise Err("Dieser Tag kann nicht angefragt werden.")
    if events.days([s["id"]], day, 1)[s["id"]][day.isoformat()]["status"] not in ("free", "partial"):
        raise Err("Dieser Tag kann nicht mehr angefragt werden.", 409)
    _, start, end = events.day_hours(day)  # Die Uhrzeit ist nicht wählbar, es gilt die ganze Schießzeit.
    throttle.fail(ip)
    throttle.fail("req")
    rid = db.run("INSERT INTO requests(stand_id,start,end,name,email,phone,message,created,persons,whole) "
           "VALUES(?,?,?,?,?,?,?,?,?,1)", s["id"],
           start.strftime(events.FMT), end.strftime(events.FMT), name, mail, phone, message, now.strftime(events.FMT), persons).lastrowid
    # Kontaktdaten stehen absichtlich nicht in der Benachrichtigung.
    notify_new(db.one("SELECT * FROM requests WHERE id=?", rid), when(s, start, end, persons, True),
               f"Neue Terminanfrage: {s['name']}, {start:%d.%m.%Y}")
    # Ohne Name und Nachricht, damit niemand über das Formular eigene Texte an fremde Adressen schicken kann.
    jobs.queue(mail, f"Anfrage eingegangen: {start:%d.%m.%Y}",
               f"Guten Tag,\n\ndeine Terminanfrage ist bei uns eingegangen.\n\n{when(s, start, end, persons, True)}\n\n"
               f"Der Termin ist noch NICHT bestätigt. Wir prüfen die Anfrage und melden uns.\n\n"
               f"Du hast nichts angefragt? Dann kannst du diese E-Mail ignorieren.\n\n{db.get('org')}\n")
    return ok(mail=bool(db.get("smtp")["host"]))


def notify_new(r, info, subject):
    """Alle eingetragenen Empfänger bekommen persönliche Knöpfe zum Entscheiden."""
    for rcpt in jobs.recipients():
        text, html = f"Es gibt eine neue Terminanfrage.\n\n{info}\n\n", ""
        if not BASE_URL:
            text += "Details stehen im internen Bereich.\n"
        else:
            link = f"{BASE_URL}/anfrage#{decision_token(r, rcpt)}"
            text += f"Bestätigen oder ablehnen: {link}\n\nKontaktdaten ansehen: {BASE_URL}/intern#anfragen\n"
            html = request_mail(info, link)
        jobs.queue(rcpt, subject, text, html)


def request_mail(info, link):
    stand_name, *rest = info.split("\n")
    rows = "".join(f"<p style='margin:0 0 4px'>{escape(x)}</p>" for x in rest)
    btn = "display:inline-block;padding:13px 24px;border-radius:24px;font-weight:bold;text-decoration:none;"
    return f"""<!DOCTYPE html><html lang="de"><body style="margin:0;padding:24px;background:#ffffff;color:#13282e;\
font:16px/1.5 Arial,sans-serif"><h1 style="font-size:22px;margin:0 0 16px">Neue Terminanfrage</h1>
<p style="margin:0 0 4px"><b>{escape(stand_name)}</b></p>{rows}
<p style="margin:24px 0"><a href="{escape(link)}" style="{btn}background:#1f7391;color:#ffffff">Bestätigen</a>
&nbsp;<a href="{escape(link)}.ablehnen" style="{btn}background:#e6ecee;color:#13282e">Ablehnen</a></p>
<p style="margin:0 0 16px">Beim Bestätigen wird der Termin in den Kalender eingetragen.</p>
<p style="margin:0"><a href="{escape(BASE_URL)}/intern#anfragen" style="color:#1f7391">Kontaktdaten im internen Bereich ansehen</a></p>
<p style="margin:24px 0 0;font-size:14px;color:#566a70">Die Knöpfe gelten nur für dich und diese Anfrage. Bitte leite die E-Mail nicht weiter.</p>
</body></html>"""


# --- Entscheiden über den Link aus der E-Mail -------------------------------------------------------------------------

def signer():
    return URLSafeSerializer(db.get("secret"), salt="entscheidung")


def fingerprint(r):
    """Bindet den Link an genau diese Anfrage, auch falls ihre Nummer nach dem Löschen neu vergeben wird."""
    return hashlib.sha256("|".join(str(r[k]) for k in ("id", "created", "start", "end", "email", "phone")).encode()).hexdigest()[:20]


def decision_token(r, rcpt):
    return signer().dumps([r["id"], rcpt, fingerprint(r)])


def by_token(token):
    gone = Err("Dieser Link ist nicht mehr gültig.", 404)
    try:
        rid, rcpt, mark = signer().loads(token if isinstance(token, str) else "")
    except (BadData, ValueError, TypeError):
        raise gone from None
    r = db.one("SELECT r.*, s.name stand FROM requests r JOIN stands s ON s.id=r.stand_id WHERE r.id=?", rid)
    if not r or fingerprint(r) != mark or rcpt not in jobs.recipients():
        raise gone
    if r["end"] < events.now().strftime(events.FMT):
        raise Err("Dieser Termin liegt in der Vergangenheit.")
    return r, rcpt


@app.post("/api/decision")
def decision_info():
    r, _ = by_token(body().get("token"))
    start, end = req_span(r)
    info = day_of(r)
    # Ohne Anmeldung keine Kontaktdaten und keine fremden Termine, nur der Hinweis auf eine Überschneidung.
    return ok(**{k: r[k] for k in ("stand", "persons", "status", "whole", "decided", "decided_by")}, start=start.strftime(events.FMT),
              end=end.strftime(events.FMT), warning=warning(r) if r["status"] == "open" else "",
              day_groups=info["groups"], day_persons=info["persons"])


@app.post("/api/decision/<action>")
def decision_do(action):
    d = body()
    r, rcpt = by_token(d.get("token"))
    # Empfänger ohne eigenes Konto erscheinen mit ihrer Adresse.
    u = db.one("SELECT id, name FROM users WHERE lower(email)=?", rcpt.lower())
    try:
        return settle(r["id"], action, d.get("force"), u["name"] if u else rcpt, u and u["id"])
    except Err as e:
        if "conflicts" in e.extra:
            raise Err(e.text, 409, conflict=True) from None
        raise


# --- Absagen über den Link aus der Bestätigung ------------------------------------------------------------------------

def cancel_signer():
    return URLSafeSerializer(db.get("secret"), salt="absage")


def cancel_link(r):
    """Absatz mit dem persönlichen Link, leer solange Gäste nicht selbst absagen dürfen."""
    if not (db.get("guest_cancel") and BASE_URL):
        return ""
    return f"Du kannst doch nicht kommen? Hier kannst du den Termin absagen:\n{BASE_URL}/absage#{cancel_signer().dumps([r['id'], fingerprint(r)])}\n\n"


def by_cancel_token(token):
    """Anfrage und Termin zum Link. Der Termin fehlt, wenn schon abgesagt wurde."""
    gone = Err("Dieser Link ist nicht mehr gültig.", 404)
    try:
        rid, mark = cancel_signer().loads(token if isinstance(token, str) else "")
    except (BadData, ValueError, TypeError):
        raise gone from None
    r = db.one("SELECT r.*, s.name stand FROM requests r JOIN stands s ON s.id=r.stand_id WHERE r.id=?", rid)
    if not r or fingerprint(r) != mark:
        raise gone
    if r["status"] == "cancelled":
        return r, None
    if not db.get("guest_cancel"):
        raise Err("Absagen über diesen Link sind nicht möglich. Bitte melde dich direkt bei uns.", 403)
    e = event_of(r)[0] if r["status"] == "confirmed" else None
    if not e:
        raise Err("Dieser Termin steht nicht mehr im Kalender. Bei Fragen melde dich bitte direkt bei uns.", 404)
    if e["start"] <= events.now().strftime(events.FMT):
        raise Err("Der Termin hat schon begonnen oder ist vorbei. Bitte melde dich direkt bei uns.", 409)
    return r, e


@app.post("/api/cancel")
def cancel_info():
    r, e = by_cancel_token(body().get("token"))
    if not e:
        return ok(done=True)
    return ok(done=False, stand=e["stand"], start=e["start"], end=e["end"], whole=e["signup"], persons=r["persons"])


@app.post("/api/cancel/confirm")
def cancel_do():
    with db.tx():
        r, e = by_cancel_token(body().get("token"))
        if not e:
            return ok()
        db.run("DELETE FROM events WHERE id=?", e["id"])
        db.run("UPDATE requests SET status='cancelled', decided=? WHERE id=?", events.now().strftime(events.FMT), r["id"])
    start, end = (dt.datetime.fromisoformat(e[k]) for k in ("start", "end"))
    x = events.days([e["stand_id"]], start.date(), 1)[e["stand_id"]][start.date().isoformat()]
    text = f"Ein Gast hat einen bestätigten Termin selbst abgesagt.\n\n{when({'name': e['stand']}, start, end, r['persons'], e['signup'])}\n\n"
    text += (f"Der Tag steht im Kalender von Hand auf „{status_name('full')}“. Ändere den Status, wenn die Plätze wieder angefragt werden sollen.\n"
             if x["manual"] == "full" else "Der Termin ist aus dem Kalender entfernt.\n")
    if BASE_URL:
        text += f"\nKontaktdaten ansehen: {BASE_URL}/intern#anfragen\n"
    for rcpt in jobs.recipients():
        jobs.queue(rcpt, f"Termin abgesagt: {e['stand']}, {start:%d.%m.%Y}", text)
    return ok()


def req_span(r):
    """Zeitraum einer Anfrage. Ohne eigene Uhrzeit gilt die aktuell eingestellte Schießzeit des Tages."""
    start, end = (dt.datetime.fromisoformat(r[k]) for k in ("start", "end"))
    return events.day_hours(start.date())[1:] if r["whole"] else (start, end)


def day_of(r):
    day = r["start"][:10]
    return events.days([r["stand_id"]], dt.date.fromisoformat(day), 1)[r["stand_id"]][day]


def objections(r):
    """Was gegen eine Bestätigung spricht. Sie ist trotzdem möglich, aber nur nach Rückfrage."""
    x, found = day_of(r), []
    if x["status"] == "closed":
        found.append("An diesem Tag ist der Stand geschlossen.")
    if x["manual"] == "full":
        found.append(f"Der Tag ist auf „{status_name('full')}“ gestellt, alle Plätze sind belegt.")
    elif x["nobody"]:
        found.append("An diesem Tag haben alle Benutzer keine Zeit.")
    elif x["cap"] and x["used"] + r["persons"] > x["cap"]:
        found.append(f"Mit dieser Anfrage wären es {x['used'] + r['persons']} Personen bei {x['cap']} Plätzen.")
    return found


def warning(r):
    """Hinweis vor dem Bestätigen, ohne Angaben zu anderen Terminen."""
    if objections(r):
        return " ".join(objections(r))
    if not r["whole"] and events_at(r["stand_id"], *req_span(r)):
        return "Zu dieser Zeit gibt es auf dem Stand schon einen Termin."
    return ""


def when(s, start, end, persons, whole=False):
    return (f"{s['name']}\n{WEEKDAYS[start.weekday()]}, {start:%d.%m.%Y}, "
            f"{'Schießzeit ' if whole else ''}{start:%H:%M} bis {end:%H:%M} Uhr"
            + (f"\n{people(persons)}" if persons else ""))


# --- Anmeldung und Konto --------------------------------------------------------------------------------------------

@app.post("/api/login")
def login():
    d = body()
    mail = str(d.get("email", "")).strip().lower()[:200]
    keys = [f"login:{mail}:{request.remote_addr}", f"login:{mail}", f"login:{request.remote_addr}"]
    if any(throttle.blocked(k, n) for k, n in zip(keys, (5, 30, 30))):
        raise Err("Zu viele Versuche. Bitte in 15 Minuten erneut versuchen.", 429)
    u = db.one("SELECT * FROM users WHERE email=?", mail)
    if not check_password(u, d.get("password")):
        for k in keys:
            throttle.fail(k)
        raise Err("E-Mail oder Passwort ist falsch.", 401)
    throttle.clear(keys[0])
    if u["totp_on"]:
        session.clear()
        session.update(pending=u["id"], v=u["version"], t=int(time.time()))
        return ok(totp=True)
    login_session(u, True)
    return ok(me=me(u))


@app.post("/api/login/totp")
def login_totp():
    u = db.one("SELECT * FROM users WHERE id=?", session.get("pending", 0))
    if not u or u["version"] != session.get("v") or time.time() - session.get("t", 0) > 600:
        session.clear()
        raise Err("Die Anmeldung ist abgelaufen. Bitte erneut anmelden.", 401, restart=True)
    key = f"totp:{u['id']}"
    if throttle.blocked(key, 6):
        raise Err("Zu viele Versuche. Bitte in 15 Minuten erneut versuchen.", 429)
    if not check_totp(u, body().get("code")):
        throttle.fail(key)
        raise Err("Der Code ist falsch oder wurde schon verwendet.")
    throttle.clear(key)
    login_session(u, True)
    return ok(me=me(db.one("SELECT * FROM users WHERE id=?", u["id"])))


@app.post("/api/logout")
def logout():
    session.clear()
    return ok()


@app.get("/api/me")
@need("any", fresh=True)
def get_me():
    return ok(me=me(g.user), mail=bool(db.get("smtp")["host"]))


@app.put("/api/me/assign-mail")
@need()
def set_assign_mail():
    db.run("UPDATE users SET assign_mail=? WHERE id=?", int(body().get("on") is True), g.user["id"])
    return ok()


@app.put("/api/me/remind")
@need()
def set_remind():
    """Tage vor einem Termin, an denen eine Erinnerung kommt. Eine leere Liste schaltet sie aus."""
    days = body().get("days")
    if not isinstance(days, list) or any(type(x) is not int or not 1 <= x <= 7 for x in days):
        raise Err("Bitte Zeitpunkte von 1 bis 7 Tagen wählen.")
    db.run("UPDATE users SET remind=? WHERE id=?", json.dumps(sorted(set(days))), g.user["id"])
    return ok()


@app.post("/api/me/password")
@need("any", fresh=True)
def set_password():
    d = body()
    confirm_password(d.get("old"))
    new = d.get("new")
    if not isinstance(new, str) or not 10 <= len(new) <= 200:
        raise Err("Das neue Passwort braucht mindestens 10 Zeichen.")
    if new == d.get("old"):
        raise Err("Bitte ein anderes Passwort wählen.")
    db.run("UPDATE users SET password=?, must_change=0, version=version+1 WHERE id=?", PH.hash(new), g.user["id"])
    u = db.one("SELECT * FROM users WHERE id=?", g.user["id"])
    login_session(u)
    return ok(me=me(u))


@app.post("/api/me/totp/start")
@need("any")
def totp_start():
    if g.user["totp_on"]:
        raise Err("2FA ist bereits aktiv.")
    confirm_password(body().get("password"))
    secret = pyotp.random_base32()
    db.run("UPDATE users SET totp_secret=?, totp_step=0 WHERE id=?", secret, g.user["id"])
    uri = pyotp.TOTP(secret).provisioning_uri(g.user["email"], issuer_name=db.get("org"))
    return ok(secret=secret, qr=segno.make(uri, micro=False).svg_data_uri(scale=5, border=3, light="#fff"))


@app.post("/api/me/totp/confirm")
@need("any")
def totp_confirm():
    key = f"totp:{g.user['id']}"
    if throttle.blocked(key, 6):
        raise Err("Zu viele Versuche. Bitte in 15 Minuten erneut versuchen.", 429)
    if g.user["totp_on"] or not g.user["totp_secret"] or not check_totp(g.user | {"recovery": "[]"}, body().get("code")):
        throttle.fail(key)
        raise Err("Der Code ist falsch. Stimmt die Uhrzeit auf deinem Handy?")
    codes = [secrets.token_hex(5) for _ in range(8)]
    db.run("UPDATE users SET totp_on=1, recovery=?, version=version+1 WHERE id=?",
           json.dumps([recovery_hash(g.user, c) for c in codes]), g.user["id"])
    login_session(db.one("SELECT * FROM users WHERE id=?", g.user["id"]))
    return ok(codes=[c[:5] + "-" + c[5:] for c in codes])


@app.post("/api/me/totp/off")
@need("any")
def totp_off():
    confirm_password(body().get("password"))
    db.run("UPDATE users SET totp_on=0, totp_secret=NULL, recovery='[]' WHERE id=?", g.user["id"])
    return ok()


# --- Kalender -------------------------------------------------------------------------------------------------------

@app.get("/api/calendar")
@need("any")
def calendar():
    stands = db.all("SELECT * FROM stands WHERE active=1 ORDER BY position, id")
    first, count = month_arg()
    begin, stop = (dt.datetime.combine(first + dt.timedelta(days=n), dt.time()) for n in (0, count))
    ids = [s["id"] for s in stands]
    lo, hi = first.isoformat(), (first + dt.timedelta(days=count - 1)).isoformat()
    evs, asked, days = events.between(ids, begin, stop), request_ids(lo), events.days(ids, first, count)
    training = events.training(events.TRAINING, days)
    duty = [{"stand_id": s, "date": d, "user_id": u} for (s, d), u in events.duties(first, first + dt.timedelta(days=count - 1)).items()]
    if g.user["role"] == "viewer":  # wer belegt hat und wer verantwortlich ist, aber keine Beschreibungen, Anfragen und Abwesenheiten
        return ok(own_events=False, holidays=holidays.between(first, first + dt.timedelta(days=count - 1)), users=team(), away=[], stands=stands,
                  hours=events.hours(), training=training, names=training_names(), days=viewer_days(days), events=[e | {"note": ""} for e in evs],
                  today=events.now().date().isoformat(), duty=duty, notes=[], open_requests=0, requests=[])
    for e in evs:
        e["note"] = split_link(e["note"])[0]
        e["request"] = asked.get(e["id"])
    return ok(own_events=db.get("own_events"), holidays=holidays.between(first, first + dt.timedelta(days=count - 1)), users=team(), away=[r for r in absence_runs() if r["last"] >= lo and r["first"] <= hi], stands=stands,
              hours=events.hours(), training=training, names=training_names(), days=days, events=evs, today=events.now().date().isoformat(),
              duty=duty,
              notes=db.all("SELECT * FROM day_notes WHERE date>=? AND date<=?", lo, hi),
              open_requests=db.one("SELECT count(*) n FROM requests WHERE status='open'")["n"],
              requests=request_rows("r.status='open' AND r.start>=? AND r.start<?", lo, stop.date().isoformat()))


def viewer_days(all_days):
    """Tage für Betrachter: ohne interne Bezeichnungen von Schließzeiten und ohne Hinweis auf Abwesenheiten."""
    public = {c["title"] for c in db.all("SELECT title FROM closures WHERE public=1")}
    hide = {} if db.get("show_load") else {"cap": None, "used": 0, "real": 0, "extra": 0}  # Auslastung ausgeblendet
    return {sid: {d: x | {"nobody": False, "closure": x["closure"] and (x["closure"] if x["holiday"] or x["closure"] in public else "Schließzeit")} | hide
                  for d, x in days.items()} for sid, days in all_days.items()}


def request_ids(since):
    """Zu welcher gespeicherten Anfrage ein Termin gehört: {Termin: Anfrage}"""
    out = {x["eid"]: x["rid"] for x in db.all("SELECT e.id eid, r.id rid FROM requests r JOIN events e ON e.uid=r.event_uid "
                                             "WHERE e.external=1 AND r.status='confirmed' AND r.event_uid<>''")}
    for r in db.all("SELECT * FROM requests WHERE status='confirmed' AND event_uid='' AND start>=?", since):
        e = event_of(r)[0]
        if e:
            out[e["id"]] = r["id"]
    return out


NOT_RELEASED = "An diesem Wochentag ist der Stand nicht freigegeben."


@app.put("/api/day")
@need()
def set_day():
    d = body()
    day, status = date(d.get("date")), d.get("status")
    if status is not None and status not in STATUS:
        raise Err("Ungültiger Status.")
    ids = stand_ids(d)
    persons = number(d, "persons", 0, 9999, "Belegte Plätze") if "persons" in d else None
    ids = [i for i in ids if events.released(i, day)]
    if not ids:
        raise Err(NOT_RELEASED)
    day = day.isoformat()
    with db.tx():
        for sid in ids:
            old = db.one("SELECT persons FROM day_status WHERE stand_id=? AND date=?", sid, day) if persons is None else None
            count = 0 if status != "partial" else old["persons"] if old else persons or 0
            db.run("DELETE FROM day_status WHERE stand_id=? AND date=?", sid, day)
            if status:
                db.run("INSERT INTO day_status(stand_id, date, status, persons, by_user) VALUES(?,?,?,?,?)", sid, day, status, count, g.user["id"])
    return ok(notes=free_notes(ids, day) if status in (None, "free") else [])


@app.put("/api/training-off")
@need()
def set_training_off():
    """Training an einem Tag auf einzelnen Ständen absagen (on=false) oder wieder stattfinden lassen."""
    d = body()
    ids, day = stand_ids(d), date(d.get("date")).isoformat()
    if d.get("kind") not in events.TRAINING or not isinstance(d.get("on"), bool):
        raise Err("Ungültige Auswahl.")
    with db.tx():
        for sid in ids:
            db.run("DELETE FROM training_off WHERE stand_id=? AND date=? AND kind=?", sid, day, d["kind"])
            if not d["on"]:
                db.run("INSERT INTO training_off VALUES(?,?,?)", sid, day, d["kind"])
    return ok()


@app.put("/api/duty")
@need()
def set_duty():
    """Verantwortliche Person für einen oder mehrere Stände an einem Tag, None trägt sie aus."""
    d = body()
    day, uid = date(d.get("date")), person(d.get("user"))
    ids = [i for i in stand_ids(d) if events.released(i, day)]
    if not ids:
        raise Err(NOT_RELEASED)
    with db.tx():
        before = events.duties(day, day)
        for sid in ids:
            put_duty(sid, day, uid)
        fresh = [sid for sid in ids if before.get((sid, day.isoformat())) != uid]
        if uid and fresh and day >= events.now().date():
            jobs.assigned(uid, g.user, duty_info(fresh, day))
    return ok()


def put_duty(sid, day, uid):
    db.run("DELETE FROM day_resp WHERE stand_id=? AND date=?", sid, day.isoformat())
    if uid:
        db.run("INSERT INTO day_resp(stand_id, date, user_id) VALUES(?,?,?)", sid, day.isoformat(), uid)


def duty_info(ids, day):
    _, opens, closes = events.day_hours(day)
    names = [stand(i)["name"] for i in ids]
    return f"{WEEKDAYS[day.weekday()]}, {day:%d.%m.%Y}, Schießzeit {opens:%H:%M} bis {closes:%H:%M} Uhr\n" + "\n".join(names)


def tell_event(eid, uid):
    """Benachrichtigt die neu eingetragene Person, bei Serien nur einmal mit dem nächsten Termin."""
    if not uid or uid == g.user["id"]:
        return
    now = events.now()
    today = dt.datetime.combine(now.date(), dt.time())
    e = next((x for x in events.between([fetch("events", eid)["stand_id"]], today, today + dt.timedelta(days=1100))
              if x["id"] == eid and x["end"] > now.strftime(events.FMT)), None)
    if e:
        left = (dt.date.fromisoformat(e["start"][:10]) - now.date()).days
        jobs.assigned(uid, g.user, jobs.describe(e, stand(e["stand_id"])["name"], max(left, 0)), bool(e["recurring"]))


OPEN_DAYS = 56  # so weit im Voraus werden offene Dienste gezeigt


@app.get("/api/duties")
@need()
def duties_list():
    """Eigene und offene Dienste. Ein Stand steht für alle Termine des Tages, für die niemand eigens eingetragen ist."""
    now, me_id = events.now(), g.user["id"]
    today, stop = now.date(), now.strftime(events.FMT)
    names = {s["id"]: s["name"] for s in stands_public()}
    begin = dt.datetime.combine(today, dt.time())
    duty = events.duties(today, dt.date(2100, 12, 31))
    span_days = max([400] + [(dt.date.fromisoformat(d) - today).days + 1 for (_, d), u in duty.items() if u == me_id])
    evs = [e for e in events.between(list(names), begin, begin + dt.timedelta(days=min(span_days, 1200))) if e["end"] > stop]
    shown, until = events.days(list(names), today, span_days), (today + dt.timedelta(days=OPEN_DAYS)).isoformat()
    off = {r["date"] for r in db.all("SELECT date FROM absences WHERE user_id=?", me_id)}
    day = lambda e: max(e["start"][:10], today.isoformat())
    free = [e for e in evs if not e["resp"]]  # Termine ohne eigene Angabe, es gilt die Person am Stand

    def over(d):
        return events.day_hours(dt.date.fromisoformat(d))[2] <= now

    def row(sid, d, e=None, titles=()):
        _, a, b = events.day_hours(dt.date.fromisoformat(d))
        return {"stand_id": sid, "stand": names[sid], "date": d, "from": f"{a:%H:%M}", "to": f"{b:%H:%M}", "event": e and e["id"],
                "title": e["title"] if e else "", "start": e["start"] if e else "", "end": e["end"] if e else "",
                "all_day": bool(e and e["all_day"]), "recurring": bool(e and e["recurring"]), "persons": e["persons"] if e else 0,
                "closed": not e and shown[sid][d]["status"] == "closed", "events": list(titles), "away": d in off}

    def titles(sid, d):
        return [{"title": e["title"], "time": "" if e["all_day"] or e["signup"] else e["start"][11:], "persons": e["persons"]}
                for e in free if (e["stand_id"], e["start"][:10]) == (sid, d)]

    mine = [row(sid, d, titles=titles(sid, d)) for (sid, d), u in duty.items() if u == me_id and sid in names and not over(d)]
    mine += [row(e["stand_id"], day(e), e) for e in evs if e["resp"] == me_id]
    todo, covered = [], set()
    for sid in names:
        for d, x in shown[sid].items():
            if d < until and x["status"] != "closed" and (sid, d) not in duty and not over(d):
                todo.append(row(sid, d, titles=titles(sid, d)))
                covered.add((sid, d))
    series = set()
    for e in free:
        key = (e["stand_id"], e["start"][:10])
        if key in duty or key in covered or day(e) >= until or e["id"] in series:
            continue
        series.add(e["id"])
        todo.append(row(e["stand_id"], day(e), e))
    order = lambda x: (x["date"], x["start"][11:] if x["start"][:10] == x["date"] else "", list(names).index(x["stand_id"]))
    return ok(today=today.isoformat(), mine=sorted(mine, key=order), open=sorted(todo, key=order))


@app.post("/api/duties/take")
@need()
def take_duty():
    """Trägt die angemeldete Person ein, aber nur solange noch niemand eingetragen ist."""
    d, uid = body(), g.user["id"]
    with db.tx():
        if d.get("event") is not None:
            e = fetch("events", number(d, "event", 1, 2**53, "Termin"))
            at = e["start"][:10]
            taken = e["resp"] or events.duties(*[dt.date.fromisoformat(at)] * 2).get((e["stand_id"], at)) if not e["recurring"] else e["resp"]
            spans = [(dt.datetime.fromisoformat(e["start"]), dt.datetime.fromisoformat(e["end"]))] if not e["recurring"] else coming(e)
        else:
            s, day = stand(d.get("stand"), active=True), date(d.get("date"))
            if not events.released(s["id"], day):
                raise Err(NOT_RELEASED)
            taken = events.duties(day, day).get((s["id"], day.isoformat()))
            spans = [(dt.datetime.combine(day, dt.time()), dt.datetime.combine(day, dt.time(23, 59)))]
        if taken and taken != uid:
            raise Err(f"Inzwischen hat sich schon jemand eingetragen: {fetch('users', taken)['name']}.", 409)
        warn = no_time(uid, spans)
        if warn and d.get("force") is not True:
            raise Err(warn, 409, conflicts=[])
        if d.get("event") is not None:
            db.run("UPDATE events SET resp=? WHERE id=?", uid, e["id"])
        else:
            put_duty(s["id"], day, uid)
    return ok()


def coming(e):
    """Kommende Zeiten eines Termins, auch einer Serie."""
    today = dt.datetime.combine(events.now().date(), dt.time())
    return [tuple(dt.datetime.fromisoformat(x[k]) for k in ("start", "end"))
            for x in events.between([e["stand_id"]], today, today + dt.timedelta(days=400)) if x["id"] == e["id"]]


def free_notes(ids, day):
    """Beschreibungen der Stände, die jetzt frei sind. Die Oberfläche bietet an, sie zu löschen."""
    marks = ",".join("?" * len(ids))
    rows = db.all(f"SELECT stand_id, date, note FROM day_notes WHERE stand_id IN ({marks}) AND date=? ORDER BY stand_id", *ids, day)
    info = events.days(ids, dt.date.fromisoformat(day), 1) if rows else {}
    return [r for r in rows if info[r["stand_id"]][day]["status"] == "free"]


@app.put("/api/note")
@need()
def set_note():
    """Beschreibung je Stand und Tag. Hat inzwischen jemand anderes geschrieben (old weicht ab), bleiben beide Fassungen
    untereinander stehen."""
    d = body()
    sid, day, merged = stand(d.get("stand"))["id"], date(d.get("date")), False
    note, allowed, day = text(d, "note", "Beschreibung", 10000, need=False), events.released(sid, day), day.isoformat()
    with db.tx():
        row = db.one("SELECT note FROM day_notes WHERE stand_id=? AND date=?", sid, day)
        if not allowed and not row:  # vorhandene Beschreibungen bleiben auch an nicht freigegebenen Tagen änderbar
            raise Err(NOT_RELEASED)
        now = row["note"] if row else ""
        if now and now != note and d.get("old", now) != now:
            note, merged = f"{now}\n{note}".strip(), True
        if note != now:
            db.run("DELETE FROM day_notes WHERE stand_id=? AND date=?", sid, day)
            if note:
                db.run("INSERT INTO day_notes VALUES(?,?,?,?,?)", sid, day, note, g.user["name"], events.now().strftime(events.FMT))
    return ok(merged=merged, note=db.one("SELECT * FROM day_notes WHERE stand_id=? AND date=?", sid, day))


def open_days(first, count):
    """Tage, an denen mindestens ein Stand offen ist."""
    shown = events.days([x["id"] for x in db.all("SELECT id FROM stands WHERE active=1")], first, count).values()
    return {d for one in shown for d, x in one.items() if x["status"] != "closed"}


def absence_runs(uid=None):
    """Zusammenhängende Zeiträume je Benutzer. Gespeichert sind einzelne Tage."""
    runs = []
    for x in db.all("SELECT * FROM absences WHERE ? IS NULL OR user_id=? ORDER BY user_id, date", uid, uid):
        r = runs[-1] if runs else None
        if r and r["user"] == x["user_id"] and dt.date.fromisoformat(r["last"]) + dt.timedelta(days=1) == dt.date.fromisoformat(x["date"]):
            r["last"] = x["date"]
        else:
            runs.append({"user": x["user_id"], "first": x["date"], "last": x["date"]})
    return runs


@app.put("/api/absence")
@need()
def set_absence():
    """„Keine Zeit“ für einen Tag oder Zeitraum. Für andere dürfen das nur Administratoren.
    Beim Austragen entfernt whole den ganzen Zeitraum, in dem der Tag liegt.
    Ein Zeitraum wird ganz gespeichert, die Oberfläche blendet geschlossene Tage nur aus. So stimmt er auch, wenn sich
    Wochentage oder Urlaub später ändern."""
    d = body()
    uid = d.get("user", g.user["id"])
    if uid != g.user["id"]:
        if g.user["role"] != "admin":
            raise Err("Das dürfen nur Administratoren für andere eintragen.", 403)
        person(uid)
    first = date(d.get("date"))
    last = date(d.get("until")) if d.get("until") else first
    if not 0 <= (last - first).days <= 366:
        raise Err("Das Ende muss nach dem Beginn liegen, höchstens ein Jahr später.")
    if not isinstance(d.get("on"), bool):
        raise Err("Ungültige Anfrage.")
    days = [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]
    count = len(days)
    if d["on"]:
        there = open_days(days[0], (days[-1] - days[0]).days + 1)
        count = sum(x.isoformat() in there for x in days)
        if not count:
            raise Err("An diesem Tag ist geschlossen." if len(days) == 1 else "An diesen Tagen ist kein Stand offen.")
    with db.tx():
        if d.get("whole") is True and not d["on"]:
            for r in absence_runs(uid):
                if r["first"] <= first.isoformat() <= r["last"]:
                    db.run("DELETE FROM absences WHERE user_id=? AND date>=? AND date<=?", uid, r["first"], r["last"])
                    break
        for x in days:
            db.run("DELETE FROM absences WHERE user_id=? AND date=?", uid, x.isoformat())
            if d["on"]:
                db.run("INSERT INTO absences VALUES(?,?)", uid, x.isoformat())
    return ok(count=count)


def events_at(sid, start, end, skip=None):
    """Termine mit eigener Uhrzeit. Anmeldungen für die ganze Schießzeit gelten nicht als Überschneidung."""
    return [e for e in events.between([sid], start, end, skip) if not e["signup"]]


def clash(sid, start, end, force, skip=None, warn=""):
    """Fragt bei Überschneidungen und beim Hinweis warn nach."""
    found = events_at(sid, start, end, skip)
    if (found or warn) and force is not True:
        raise Err(" ".join(x for x in (found and "Zu dieser Zeit ist der Stand schon belegt.", warn) if x), 409, conflicts=[
            {k: e[k] for k in ("title", "start", "end")} for e in found[:5]])


def person(uid, now=None):
    """Prüft die Angabe zur verantwortlichen Person, None heißt niemand. Betrachter gehen nur, wenn sie schon eingetragen sind (now)."""
    if uid is None:
        return None
    if type(uid) is not int:
        raise Err("Benutzer nicht gefunden.", 404)
    if fetch("users", uid)["role"] == "viewer" and uid != now:
        raise Err("Betrachter können nicht eingetragen werden.")
    return uid


def no_time(uid, spans):
    """Hinweis, wenn die verantwortliche Person an einem der Tage „Keine Zeit“ eingetragen hat."""
    off = {r["date"] for r in db.all("SELECT date FROM absences WHERE user_id=?", uid)} if uid else ()
    hit = set()
    for start, end in spans if off else ():
        day = start.date()
        while day <= max(start, end - dt.timedelta(minutes=1)).date():
            if day.isoformat() in off:
                hit.add(day)
            day += dt.timedelta(days=1)
    if not hit:
        return ""
    days = [f"{x:%d.%m.%Y}" for x in sorted(hit)]
    more = f" und {len(days) - 5} weiteren" if len(days) > 5 else ""
    return f"{fetch('users', uid)['name']} hat am {', '.join(days[:5])}{more} keine Zeit."


def own_events():
    if not db.get("own_events"):
        raise Err("Neue Termine sind zurzeit ausgeschaltet. Das ändert ein Administrator unter „System“.", 403)


@app.post("/api/events")
@need()
def add_event():
    own_events()
    d = body()
    s = stand(d.get("stand"))
    start, end = span(d)
    title, note = text(d, "title", "Titel"), text(d, "note", "Beschreibung", 2000, need=False)
    persons = number(d, "persons", 0, 999, "Personen") if "persons" in d else 0
    repeat, until = d.get("repeat") or None, None
    if repeat:
        repeat, until = number(d, "repeat", 1, 4, "Wiederholung"), date(d.get("until"))
        if not start.date() < until <= start.date() + dt.timedelta(days=1100):
            raise Err("Bitte ein Enddatum innerhalb von drei Jahren wählen.")
    resp = person(d["resp"]) if "resp" in d else g.user["id"]
    with db.tx():
        spans = [(start, end)]
        while repeat and (spans[-1][0] + dt.timedelta(weeks=repeat)).date() <= until:
            spans.append(tuple(x + dt.timedelta(weeks=repeat) for x in spans[-1]))
        warn = no_time(resp, spans)
        for at in spans:
            clash(s["id"], *at, d.get("force"), warn=warn)
        eid = events.create(s["id"], title, note, start, end, repeat=repeat, until=until, persons=persons, by=g.user["id"])
        db.run("UPDATE events SET resp=? WHERE id=?", resp, eid)
        tell_event(eid, resp)
        return ok(id=eid)


@app.put("/api/events/<int:eid>")
@need()
def edit_event(eid):
    d, e = body(), fetch("events", eid)
    if e["recurring"]:
        raise Err("Serien bitte in der Kalender-App ändern oder hier löschen und neu anlegen.")
    s = stand(d.get("stand"))
    start, end = span(d)
    title, note = text(d, "title", "Titel"), split_link(text(d, "note", "Beschreibung", 2000, need=False))[0]
    with db.tx():
        resp = person(d["resp"], e["resp"]) if "resp" in d else e["resp"]
        moved = (resp, start.date(), end.date()) != (e["resp"], *(dt.date.fromisoformat(e[k][:10]) for k in ("start", "end")))
        warn = no_time(resp, [(start, end)]) if moved else ""
        if not e["signup"]:
            clash(s["id"], start, end, d.get("force"), skip=eid, warn=warn)
        elif warn and d.get("force") is not True:
            raise Err(warn, 409, conflicts=[])
        persons = number(d, "persons", 0, 999, "Personen") if "persons" in d else e["persons"]
        if e["persons"] and persons and note == people(e["persons"]):
            note = people(persons)  # Beschreibung aus der Anfrage, sie steht auch auf den Handys
        note = "\n".join(x for x in (note, split_link(e["note"])[1]) if x)
        cal = events.build(title, note, start, end, old=e["ical"])
        db.run("UPDATE events SET persons=?, resp=? WHERE id=?", persons, resp, eid)
        if s["id"] != e["stand_id"]:
            db.run("UPDATE events SET stand_id=? WHERE id=?", s["id"], eid)
        events.save(s["id"], e["href"], cal)
        if resp != e["resp"]:
            tell_event(eid, resp)
    return ok()


@app.put("/api/events/<int:eid>/resp")
@need()
def event_resp(eid):
    """Verantwortliche Person allein ändern, für Serien und ganztägige Termine."""
    d, e = body(), fetch("events", eid)
    resp = person(d.get("resp"), e["resp"])
    warn = no_time(resp, coming(e) if resp else [])
    if warn and d.get("force") is not True:
        raise Err(warn, 409, conflicts=[])
    with db.tx():
        db.run("UPDATE events SET resp=? WHERE id=?", resp, eid)
        if resp != e["resp"]:
            tell_event(eid, resp)
    return ok()


@app.delete("/api/events/<int:eid>")
@need()
def del_event(eid):
    fetch("events", eid)
    db.run("DELETE FROM events WHERE id=?", eid)
    return ok()


@app.post("/api/stands/<int:sid>/ics")
@need()
def ics_in(sid):
    own_events()
    stand(sid)
    done, skipped = events.import_ics(sid, request.get_data(), g.user["id"])
    return ok(done=done, skipped=skipped)


@app.get("/api/stands/<int:sid>/ics")
@need()
def ics_out(sid):
    return send_file(io.BytesIO(events.export_ics(stand(sid)["id"])), "text/calendar", True, f"stand-{sid}.ics")


# --- Anfragen -------------------------------------------------------------------------------------------------------

@app.get("/api/requests")
@need()
def requests_list():
    return ok(requests=request_rows("1"))


def request_rows(where, *args):
    rows = db.all(f"SELECT r.*, s.name stand FROM requests r JOIN stands s ON s.id=r.stand_id WHERE {where} "
                  "ORDER BY r.status<>'open', r.start", *args)
    for r in rows:
        if r["status"] == "confirmed":
            e, r["unclear"] = event_of(r)
            r["event"] = e and {"start": e["start"], "end": e["end"], "stand": e["stand"], "upcoming": upcoming(e)}
        r["again"] = r["status"] == "rejected" and r["end"] > events.now().strftime(events.FMT)
        if r["again"]:
            r["objections"] = objections(r)
        if r["status"] == "open":
            at, info = req_span(r), day_of(r)
            r["start"], r["end"] = (x.strftime(events.FMT) for x in at)
            r["conflicts"] = [{k: e[k] for k in ("title", "start", "end")} for e in events_at(r["stand_id"], *at)]
            r["objections"] = objections(r)
            r |= {"day_status": info["status"], "day_groups": info["groups"], "day_persons": info["persons"]}
    return rows


@app.post("/api/requests/<int:rid>/<action>")
@need()
def decide(rid, action):
    d = body()
    return settle(rid, action, d.get("force"), g.user["name"], g.user["id"], d.get("again") is True)


def settle(rid, action, force, by, uid=None, again=False):
    """Entscheidet eine offene Anfrage. Mit again wird eine schon abgelehnte doch noch bestätigt."""
    if action not in ("confirm", "reject") or again and action != "confirm":
        raise Err("Nicht gefunden.", 404)
    with db.tx():
        r = fetch("requests", rid)
        if r["status"] != ("rejected" if again else "open"):
            raise Err("Diese Anfrage wurde schon bearbeitet.", 409)
        start, end = req_span(r)
        if again and end <= events.now():
            raise Err("Dieser Termin ist schon vorbei.")
        if action == "confirm":
            if objections(r) and force is not True:
                raise Err(" ".join(objections(r)), 409, conflicts=[])
            if not r["whole"]:
                clash(r["stand_id"], start, end, force)
            # Nur Name und Personenzahl gelangen in den Kalender und damit auf die Handys, nicht die Kontaktdaten.
            # Der Link zeigt die Kontaktdaten erst nach der Anmeldung.
            link = BASE_URL and f"Anfrage öffnen: {BASE_URL}/intern#anfragen/{rid}"
            eid = events.create(r["stand_id"], r["name"], "\n".join(x for x in (people(r["persons"]), link) if x), start, end, external=1,
                                signup=r["whole"], persons=r["persons"], by=uid, by_name="" if uid else by)
            if (r["stand_id"], start.date().isoformat()) in events.duties(start.date(), start.date()):
                db.run("UPDATE events SET resp=NULL WHERE id=?", eid)  # es gilt die für den Stand eingetragene Person
            db.run("UPDATE requests SET event_uid=(SELECT uid FROM events WHERE id=?) WHERE id=?", eid, rid)
        db.run("UPDATE requests SET status=?, decided=?, decided_by=? WHERE id=?", {"confirm": "confirmed", "reject": "rejected"}[action],
               events.now().strftime(events.FMT), by, rid)
    org, info = db.get("org"), when(stand(r["stand_id"]), start, end, r["persons"], r["whole"])
    if action == "confirm":
        jobs.queue(r["email"], f"Termin bestätigt: {start:%d.%m.%Y}",
                   f"Guten Tag {r['name']},\n\n"
                   + ("entgegen unserer früheren Absage kann dein Termin doch stattfinden. Er ist hiermit bestätigt."
                      if again else "dein Termin ist bestätigt.") + f"\n\n{info}\n\n{cancel_link(r)}{org}\n")
    else:
        jobs.queue(r["email"], f"Terminanfrage für den {start:%d.%m.%Y}",
                   f"Guten Tag {r['name']},\n\nleider können wir diesen Termin nicht anbieten.\n\n{info}\n\n{org}\n")
    return ok(mail=bool(db.get("smtp")["host"]))


@app.delete("/api/requests/<int:rid>")
@need()
def del_request(rid):
    """Löscht die Kontaktdaten und auf Wunsch den dazugehörigen Termin, dann auch mit Absage per E-Mail."""
    d = request.get_json(silent=True)
    d = d if isinstance(d, dict) else {}
    with db.tx():
        r = fetch("requests", rid)
        e = event_of(r)[0] if d.get("event") is True and r["status"] == "confirmed" else None
        if e:
            db.run("DELETE FROM events WHERE id=?", e["id"])
        db.run("DELETE FROM requests WHERE id=?", rid)
    mail = bool(e and d.get("cancel") is True and upcoming(e) and db.get("smtp")["host"])
    if mail:
        start, end = (dt.datetime.fromisoformat(e[k]) for k in ("start", "end"))
        info = when({"name": e["stand"]}, start, end, r["persons"], e["signup"])
        jobs.queue(r["email"], f"Termin abgesagt: {start:%d.%m.%Y}",
                   f"Guten Tag {r['name']},\n\nleider müssen wir deinen bestätigten Termin absagen.\n\n{info}\n\n{db.get('org')}\n")
    return ok(event=bool(e), mail=mail)


def upcoming(e):
    return e["end"] > events.now().strftime(events.FMT)


def event_of(r):
    """Termin einer bestätigten Anfrage: (Termin oder None, ob die Zuordnung unklar ist)."""
    sql = "SELECT e.*, s.name stand FROM events e JOIN stands s ON s.id=e.stand_id WHERE e.external=1 AND "
    if r["event_uid"]:
        return db.one(sql + "e.uid=?", r["event_uid"]), False
    # Ältere Anfragen kennen ihren Termin nicht. Er zählt nur, wenn Stand, Tag und Name eindeutig passen.
    found = db.all(sql + "e.stand_id=? AND e.title=? AND substr(e.start,1,10)=? "
                   "AND e.uid NOT IN (SELECT event_uid FROM requests)", r["stand_id"], r["name"], r["start"][:10])
    twins = db.one("SELECT count(*) n FROM requests WHERE status='confirmed' AND event_uid='' AND stand_id=? AND name=? "
                   "AND substr(start,1,10)=?", r["stand_id"], r["name"], r["start"][:10])["n"]
    if len(found) == 1 and twins == 1:
        return found[0], False
    return None, bool(found)


# --- Schließzeiten ---------------------------------------------------------------------------------------------------

def affected(c):
    """Termine und offene Anfragen, die in eine Schließzeit fallen."""
    first, last = dt.date.fromisoformat(c["first"]), dt.date.fromisoformat(c["last"])
    names = {s["id"]: s["name"] for s in db.all("SELECT id, name FROM stands WHERE active=1")}
    ids = [i for i in names if c["stands"] is None or i in c["stands"]]
    begin = dt.datetime.combine(first, dt.time())
    found = events.between(ids, begin, dt.datetime.combine(last, dt.time()) + dt.timedelta(days=1))
    return {"events": [{k: e[k] for k in ("title", "start", "end")} | {"stand": names[e["stand_id"]]} for e in found[:100]],
            "requests": [{"title": r["name"], "start": r["start"], "end": r["end"], "stand": r["stand"]}
                         for r in request_rows("r.status='open' AND r.start>=? AND r.start<?", c["first"],
                                               (last + dt.timedelta(days=1)).isoformat()) if r["stand_id"] in ids]}


def closure_body():
    d = body()
    first, last, title = date(d.get("first")), date(d.get("last")), text(d, "title", "Bezeichnung", 80)
    if last < first:
        raise Err("Das Ende darf nicht vor dem Beginn liegen.")
    if (last - first).days > 400:
        raise Err("Der Zeitraum ist zu lang.")
    ids = d.get("stands")
    if ids is not None:
        if not isinstance(ids, list) or not ids:
            raise Err("Bitte mindestens einen Stand auswählen.")
        ids = sorted({stand(i)["id"] for i in ids})
    return (first.isoformat(), last.isoformat(), title, int(d.get("public") is True), json.dumps(ids) if ids else None)


def closure_ok(cid):
    c = fetch("closures", cid)
    return ok(id=cid, affected=affected(c | {"stands": json.loads(c["stands"]) if c["stands"] else None}))


@app.get("/api/closures")
@need()
def closures_list():
    rows = events.closures(dt.date(2000, 1, 1), dt.date(2100, 12, 31))
    return ok(today=events.now().date().isoformat(), stands=stands_public(),
              closures=[c | ({"affected": affected(c)} if c["last"] >= events.now().date().isoformat() else {}) for c in rows])


@app.post("/api/closures")
@need()
def closure_add():
    return closure_ok(db.run("INSERT INTO closures(first,last,title,public,stands) VALUES(?,?,?,?,?)", *closure_body()).lastrowid)


@app.put("/api/closures/<int:cid>")
@need()
def closure_edit(cid):
    fetch("closures", cid)
    db.run("UPDATE closures SET first=?, last=?, title=?, public=?, stands=? WHERE id=?", *closure_body(), cid)
    return closure_ok(cid)


@app.delete("/api/closures/<int:cid>")
@need()
def closure_del(cid):
    fetch("closures", cid)
    db.run("DELETE FROM closures WHERE id=?", cid)
    return ok()


# --- Geräte ---------------------------------------------------------------------------------------------------------

@app.get("/api/devices")
@need()
def devices():
    return ok(url=(BASE_URL or request.url_root.rstrip("/")) + "/dav/", stands=stands_public(), own_events=db.get("own_events"),
              devices=db.all("SELECT id, name, created, last_used FROM devices WHERE user_id=? ORDER BY id", g.user["id"]))


@app.post("/api/devices")
@need()
def add_device():
    from .dav import device_hash
    name, pw = text(body(), "name", "Gerätename", 60), new_password()
    db.run("INSERT INTO devices(user_id,name,hash,created) VALUES(?,?,?,?)", g.user["id"], name, device_hash(pw),
           events.now().strftime(events.FMT))
    return ok(password=pw)


@app.delete("/api/devices/<int:did>")
@need()
def del_device(did):
    db.run("DELETE FROM devices WHERE id=? AND user_id=?", did, g.user["id"])
    return ok()


# --- Verwaltung -----------------------------------------------------------------------------------------------------

@app.get("/api/admin/stands")
@need("admin")
def admin_stands():
    return ok(stands=db.all("SELECT s.*, (SELECT count(*) FROM events e WHERE e.stand_id=s.id) events "
                            "FROM stands s ORDER BY position, id"), names=training_names(),
              hours=events.hours(), **{k: db.get(k) for k in ("org", "hours_name", "max_days", *events.TRAINING)})


@app.put("/api/admin/stands")
@need("admin")
def save_stands():
    """Speichert die ganze Liste. Fehlende Stände werden gelöscht, wenn confirm_delete sie nennt."""
    rows = body().get("stands")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50 or not all(isinstance(r, dict) for r in rows):
        raise Err("Es muss 1 bis 50 Stände geben.")
    if not any(r.get("active") for r in rows):
        raise Err("Mindestens ein Stand muss aktiv sein.")
    names = [text(r, "name", "Name des Standes", 60) for r in rows]
    if len(set(names)) != len(names):
        raise Err("Jeder Stand braucht einen eigenen Namen.")
    caps = [number(r, "capacity", 0, 9999, "Plätze") if "capacity" in r else None for r in rows]
    with db.tx():
        gone = {s["id"] for s in db.all("SELECT id FROM stands")} - {r.get("id") for r in rows}
        if gone - set(body().get("confirm_delete") or []):
            raise Err("Die Liste wurde zwischenzeitlich geändert. Bitte neu laden.", 409)
        for sid in gone:
            db.run("DELETE FROM stands WHERE id=?", sid)
            for c in db.all("SELECT id, stands FROM closures WHERE stands IS NOT NULL"):
                rest = [i for i in json.loads(c["stands"]) if i != sid]
                if rest:
                    db.run("UPDATE closures SET stands=? WHERE id=?", json.dumps(rest), c["id"])
                else:  # Eine leere Liste darf nicht zu "alle Stände" werden.
                    db.run("DELETE FROM closures WHERE id=?", c["id"])
        # Nummern können neu vergeben werden, deshalb gelöschte Stände auch bei den Wochentagen austragen.
        for k in ("hours", *events.TRAINING):
            db.put(k, [h | {x: [i for i in h.get(x, ()) if i not in gone] for x in ("off", "sub") if x == "off" or x in h} for h in db.get(k)])
        for i, (r, n, cap) in enumerate(zip(rows, names, caps)):
            if r.get("id") is None:
                db.run("INSERT INTO stands(name, position, active, capacity) VALUES(?,?,?,?)", n, i, int(bool(r.get("active"))), cap or 0)
            else:
                stand(r["id"])
                db.run("UPDATE stands SET name=?, position=?, active=?, capacity=coalesce(?, capacity) WHERE id=?", n, i,
                       int(bool(r.get("active"))), cap, r["id"])
    return ok()


@app.put("/api/admin/booking")
@need("admin")
def save_booking():
    """Übernimmt nur, was mitgeschickt wird."""
    d, new = body(), {}
    if "org" in d:
        new["org"] = text(d, "org", "Name", 80)
    if "max_days" in d:
        new["max_days"] = number(d, "max_days", 1, 1095, "Tage im Voraus")
    if "hours" in d:
        new["hours"] = week_arg(d["hours"])
    if "hours_name" in d:
        new["hours_name"] = text(d, "hours_name", "Name", 40, need=False)
    with db.tx():
        for k, v in new.items():
            db.put(k, v)
    return ok()


@app.put("/api/admin/training")
@need("admin")
def save_training():
    d = body()
    kind, days = kind_arg(d), week_arg(d.get("days"))
    name = text(d, "name", "Name", 40, need=False) if "name" in d else None
    with db.tx():
        db.put(kind, days)
        if name is not None:
            db.put(kind + "_name", name)
    return ok()


@app.put("/api/admin/guest-training")
@need("admin")
def save_guest_training():
    d = body()
    db.put("guest_" + kind_arg(d), d.get("on") is True)
    return ok()


def kind_arg(d):
    if d.get("kind") not in events.TRAINING:
        raise Err("Unbekannte Art von Trainingstagen.")
    return d["kind"]


def week_arg(hours):
    """Sieben Wochentage mit Uhrzeit und den nicht angehakten Ständen (off). Davon sind die in sub buchbar, wenn ihr Training ausfällt."""
    known = {s["id"] for s in db.all("SELECT id FROM stands")}
    try:
        assert len(hours) == 7
        clean = []
        for h in hours:
            a, b = (dt.time.fromisoformat(h[k]).strftime("%H:%M") for k in ("from", "to"))
            assert a < b
            clean.append({"open": h["open"] is True, "from": a, "to": b, "off": sorted(known & set(h.get("off") or []))})
            if sub := sorted(set(clean[-1]["off"]) & set(h.get("sub") or [])):
                clean[-1]["sub"] = sub
    except (AssertionError, KeyError, TypeError, ValueError):
        raise Err("Bitte die Zeiten prüfen. Das Ende muss nach dem Beginn liegen.") from None
    return clean


@app.get("/api/admin/users")
@need("admin")
def users():
    colors = {u["id"]: u["color"] for u in team()}
    return ok(users=[me(u) | {"last_login": u["last_login"], "color": colors[u["id"]]} for u in db.all("SELECT * FROM users ORDER BY name")])


def role_arg(d):
    if d.get("role") not in ("viewer", "user", "admin"):
        raise Err("Unbekannte Rolle.")
    return d["role"]


@app.post("/api/admin/users")
@need("admin")
def add_user():
    d = body()
    role = role_arg(d)
    mail, name, pw = email(d.get("email")), text(d, "name", "Name", 80), new_password()
    if db.one("SELECT 1 FROM users WHERE email=?", mail):
        raise Err("Diese E-Mail-Adresse gibt es schon.")
    db.run("INSERT INTO users(email,name,password,role,must_change) VALUES(?,?,?,?,1)", mail, name, PH.hash(pw), role)
    return ok(password=pw)


@app.put("/api/admin/users/<int:uid>")
@need("admin")
def edit_user(uid):
    d = body()
    fetch("users", uid)
    name, c = text(d, "name", "Name", 80), d.get("color")
    if not isinstance(c, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", c):
        raise Err("Ungültige Farbe.")
    with db.tx():
        db.run("UPDATE users SET name=?, color=? WHERE id=?", name, c.lower(), uid)
        if "role" in d and role_arg(d) != fetch("users", uid)["role"]:
            other(uid)
            db.run("UPDATE users SET role=? WHERE id=?", d["role"], uid)
            if d["role"] == "viewer":
                step_back(uid)
    return ok(me=me(db.one("SELECT * FROM users WHERE id=?", g.user["id"])))


def step_back(uid):
    """Betrachter haben keine Dienste. Was ab heute eingetragen ist, wird wieder frei, Vergangenes bleibt stehen."""
    today = events.now().date().isoformat()
    db.run("DELETE FROM day_resp WHERE user_id=? AND date>=?", uid, today)
    db.run("DELETE FROM absences WHERE user_id=? AND date>=?", uid, today)
    db.run("UPDATE events SET resp=NULL WHERE resp=? AND (recurring=1 OR end>=?)", uid, today)


def other(uid):
    if uid == g.user["id"]:
        raise Err("Das eigene Konto kannst du hier nicht ändern.")
    return fetch("users", uid)


@app.post("/api/admin/users/<int:uid>/<action>")
@need("admin")
def user_action(uid, action):
    other(uid)
    if action == "password":
        pw = new_password()
        db.run("UPDATE users SET password=?, must_change=1, version=version+1 WHERE id=?", PH.hash(pw), uid)
        return ok(password=pw)
    if action == "totp":
        db.run("UPDATE users SET totp_on=0, totp_secret=NULL, recovery='[]', version=version+1 WHERE id=?", uid)
    else:
        raise Err("Nicht gefunden.", 404)
    return ok()


@app.delete("/api/admin/users/<int:uid>")
@need("admin")
def del_user(uid):
    other(uid)
    db.run("DELETE FROM users WHERE id=?", uid)
    return ok()


@app.get("/api/admin/system")
@need("admin")
def system():
    s = db.get("smtp")
    return ok(smtp=s | {"password": "", "has_password": bool(s["password"])}, notify=db.get("notify"), backup_next=jobs.backup_due(1).strftime(events.FMT), public_url=bool(BASE_URL),
              users=[u["email"] for u in db.all("SELECT email FROM users ORDER BY email")], backups=backup.listing(),
              backup_password=backup.key()["user"], privacy_default=default_privacy(), update=update_state(),
              **{k: db.get(k) for k in ("mail_error", "backup_error", "last_backup", "backup_time", "backup_keep", "backup_every", "backup_weekday", "backup_day",
                                        "retention_days", "retention_rejected_days", "imprint", "privacy", "guest_cancel", "guest_booking", "guest_training", "guest_youth", "own_events", "holiday_state", "holiday_close")},
              states=holidays.STATES, names=training_names())


@app.put("/api/admin/mail")
@need("admin")
def save_mail():
    d = body()
    notify = d.get("notify")
    if not isinstance(notify, list) or len(notify) > 50:
        raise Err("Die Liste der Empfänger ist ungültig.")
    notify = sorted({email(x) for x in notify})
    s = {"host": text(d, "host", "SMTP-Server", need=False), "user": text(d, "user", "Benutzername", need=False),
         "port": number(d, "port", 1, 65535, "Port"), "security": d.get("security"), "sender": "", "password": ""}
    if s["security"] not in ("starttls", "ssl", "none"):
        raise Err("Ungültige Verschlüsselung.")
    if s["host"]:
        s["sender"] = email(d.get("sender"))
    old = db.get("smtp")
    if d.get("password"):
        s["password"] = str(d["password"])[:500]
    elif s["user"] and (s["host"], s["user"]) == (old["host"], old["user"]):
        s["password"] = old["password"]  # nie an einen anderen Server weitergeben
    with db.tx():
        db.put("smtp", s)
        db.put("notify", notify)
        db.put("mail_error", "")
    return ok()


@app.put("/api/admin/holidays")
@need("admin")
def save_holidays():
    d = body()
    if d.get("state") not in ("", *holidays.STATES):
        raise Err("Unbekanntes Bundesland.")
    mark = d.get("mark", db.get("holiday_mark"))
    if not isinstance(mark, dict) or mark.get("shape") not in ("cross", "line", "circle"):
        raise Err("Ungültige Form.")
    if not isinstance(mark.get("color"), str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", mark["color"]):
        raise Err("Ungültige Farbe.")
    mark = {"shape": mark["shape"], "color": mark["color"].lower(), "size": number(mark, "size", 60, 140, "Größe")}
    with db.tx():
        db.put("holiday_state", d["state"])
        db.put("holiday_mark", mark)
        db.put("holiday_close", bool(d["state"]) and d.get("close") is True)
    return ok()


# Nur die Kalenderdaten. Benutzer, Stände und Einstellungen bleiben.
RESET = {"events": "Termine", "requests": "Anfragen", "day_status": "Status", "day_notes": "Beschreibungen", "day_resp": "Dienste", "training_off": "Abgesagte Schießzeiten",
         "absences": "„Keine Zeit“", "closures": "Schließzeiten"}


@app.get("/api/admin/reset")
@need("admin")
def reset_info():
    return ok(counts=[{"name": n, "count": db.one(f"SELECT count(*) n FROM {t}")["n"]} for t, n in RESET.items()], totp=bool(g.user["totp_on"]))


@app.post("/api/admin/reset")
@need("admin")
def reset():
    """Löscht alle Kalenderdaten. Passwort, zweiter Faktor und ein gelungenes Backup sind Bedingung."""
    d = body()
    confirm_password(d.get("password"))
    if g.user["totp_on"]:
        key = f"totp:{g.user['id']}"
        if throttle.blocked(key, 6):
            raise Err("Zu viele Versuche. Bitte in 15 Minuten erneut versuchen.", 429)
        if not check_totp(g.user, d.get("code")):
            throttle.fail(key)
            raise Err("Der Code ist falsch oder wurde schon verwendet.")
        throttle.clear(key)
    with db.lock:  # zwischen Backup und Löschen darf nichts mehr dazukommen
        try:
            name = backup.create("reset")
        except Exception as e:
            app.logger.exception("Backup vor dem Zurücksetzen fehlgeschlagen")
            raise Err("Das Backup ist fehlgeschlagen. Es wurde nichts gelöscht.", 500) from e
        with db.tx():
            for t in ("reminded", "outbox", *RESET):
                db.run(f"DELETE FROM {t}")
    app.logger.warning("Kalender zurückgesetzt, vorher gesichert als %s", name)
    return ok(backup=name)


@app.put("/api/admin/guest-booking")
@need("admin")
def save_guest_booking():
    db.put("guest_booking", body().get("on") is True)
    return ok()


@app.put("/api/admin/own-events")
@need("admin")
def save_own_events():
    db.put("own_events", body().get("on") is True)
    return ok()


@app.put("/api/admin/load")
@need("admin")
def save_load():
    db.put("show_load", body().get("on") is True)
    return ok()


@app.put("/api/admin/weeks")
@need("admin")
def save_weeks():
    db.put("weeks", body().get("on") is True)
    return ok()


@app.put("/api/admin/week-fill")
@need("admin")
def save_week_fill():
    d = body()
    if not isinstance(d.get("on"), bool) or any(not isinstance(d.get(m), str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", d[m]) for m in ("light", "dark")):
        raise Err("Ungültige Farbe.")
    db.put("week_fill", {"on": d["on"], "light": d["light"].lower(), "dark": d["dark"].lower()})
    return ok()


@app.put("/api/admin/guest-cancel")
@need("admin")
def save_guest_cancel():
    db.put("guest_cancel", body().get("on") is True)
    return ok()


@app.post("/api/admin/mail/test")
@need("admin")
def test_mail():
    if not db.get("smtp")["host"]:
        raise Err("Bitte zuerst den SMTP-Server speichern.")
    try:
        jobs.deliver(g.user["email"], "Testmail vom Standkalender", "Der E-Mail-Versand funktioniert.\n")
    except Exception as e:
        raise Err(f"Der Versand ist fehlgeschlagen: {type(e).__name__}: {str(e)[:200]}") from e
    return ok(to=g.user["email"])


@app.put("/api/admin/privacy")
@need("admin")
def save_privacy():
    d = body()
    vals = {"retention_days": number(d, "retention_days", 0, 3650, "Kontaktdaten löschen"),
            "retention_rejected_days": number(d, "retention_rejected_days", 0, 3650, "Abgelehnte und abgesagte Anfragen löschen"),
            "imprint": text(d, "imprint", "Impressum", 10000, False), "privacy": text(d, "privacy", "Datenschutz", 30000, False)}
    if vals["privacy"] == default_privacy():
        vals["privacy"] = ""
    with db.tx():
        for k, v in vals.items():
            db.put(k, v)
    jobs.wake.set()
    return ok()


def image_type(b):
    return ("image/png" if b.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg" if b.startswith(b"\xff\xd8\xff")
            else "image/webp" if b[:4] == b"RIFF" and b[8:12] == b"WEBP" else "")


@app.route("/api/admin/logo/<any(light, dark):mode>", methods=["PUT", "DELETE"])
@need("admin")
def save_logo(mode):
    logos = db.get("logos")
    if request.method == "DELETE":
        logos.pop(mode, None)
        data = None
    else:
        request.max_content_length = 2_000_000
        blob = request.get_data()
        if not (kind := image_type(blob)):
            raise Err("Bitte ein Bild als PNG, JPG oder WebP auswählen.")
        logos[mode] = hashlib.sha256(blob).hexdigest()[:16]
        data = {"type": kind, "data": base64.b64encode(blob).decode()}
    with db.tx():
        db.put("logos", logos)
        db.put("logo_" + mode, data)
    return ok()


def status_name(s):
    return db.get("labels").get(s) or STATUS_NAMES[s]


@app.put("/api/admin/labels")
@need("admin")
def save_labels():
    d, out = body().get("labels"), {}
    if not isinstance(d, dict) or set(d) - set(STATUS) or not all(isinstance(v, str) for v in d.values()):
        raise Err("Ungültige Bezeichnung.")
    for s, v in d.items():
        v = " ".join(v.split())
        if len(v) > 24:
            raise Err(f"Die Bezeichnung für „{STATUS_NAMES[s]}“ darf höchstens 24 Zeichen lang sein.")
        if v and v != STATUS_NAMES[s]:
            out[s] = v
    names = [out.get(s, STATUS_NAMES[s]).lower() for s in STATUS]
    if len(set(names)) < len(names):
        raise Err("Jeder Status braucht eine eigene Bezeichnung.")
    db.put("labels", out)
    return ok(labels=out)


@app.put("/api/admin/colors")
@need("admin")
def save_colors():
    c = body().get("colors")
    if c is not None:
        try:
            c = {m: {s: c[m][s].lower() for s in ("free", "partial", "full", "vacation", "closed", "training", "youth", "load", "brim")
                     if s in c[m] or s not in ("closed", "training", "youth", "load", "brim")} for m in ("light", "dark")}
            assert all(re.fullmatch(r"#[0-9a-f]{6}", v) for m in c.values() for v in m.values())
        except (AssertionError, AttributeError, KeyError, TypeError):
            raise Err("Ungültige Farbe.") from None
    db.put("colors", c)
    return ok()


@app.put("/api/admin/outline")
@need("admin")
def save_outline():
    """Welche Farben nur als Rand oder schraffiert erscheinen. Der Urlaub ist ohnehin nur ein Balken."""
    d, kinds = body(), ("free", "partial", "full", "closed", "training", "youth")
    for key in ("on", "hatch"):
        if not isinstance(d.get(key), list) or any(k not in kinds for k in d[key]):
            raise Err("Ungültige Auswahl.")
    if set(d["on"]) & set(d["hatch"]):
        raise Err("Bitte je Farbe nur eins wählen: Nur Rand oder Schraffiert.")
    if not isinstance(d.get("join"), bool) or not isinstance(d.get("phone"), bool) or d.get("split") not in ("v", "h", "d"):
        raise Err("Ungültige Auswahl.")
    db.put("outline", {"on": [k for k in kinds if k in d["on"]], "width": number(d, "width", 1, 6, "Stärke"),
                       "vacation": number(d, "vacation", 2, 10, "Stärke"), "hatch": [k for k in kinds if k in d["hatch"]], "join": d["join"], "phone": d["phone"],
                       "line": number(d, "line", 1, 4, "Stärke der Schraffur"), "gap": number(d, "gap", 3, 14, "Abstand der Schraffur"),
                       "bar": number(d, "bar", 2, 12, "Stärke des Balkens"), "radius": number(d, "radius", 0, 24, "Ecken der Tageskästchen"),
                       "pill": number(d, "pill", 0, 12, "Ecken der Statusfelder"), "split": d["split"]})
    return ok()


@app.put("/api/admin/backup")
@need("admin")
def save_backup():
    d = body()
    keep = number(d, "keep", 1, 365, "Aufbewahrung")
    every = d.get("every", db.get("backup_every"))
    if every not in ("daily", "weekly", "monthly"):
        raise Err("Ungültiger Rhythmus.")
    weekday = number(d, "weekday", 0, 6, "Wochentag") if "weekday" in d else db.get("backup_weekday")
    monthday = number(d, "day", 1, 31, "Tag im Monat") if "day" in d else db.get("backup_day")
    try:
        at = dt.time.fromisoformat(d.get("time")).strftime("%H:%M")
    except (TypeError, ValueError):
        raise Err("Ungültige Uhrzeit.") from None
    pw = d.get("password")
    if pw and (not isinstance(pw, str) or not 10 <= len(pw) <= 200):
        raise Err("Das Backup-Passwort braucht mindestens 10 Zeichen.")
    with db.tx():
        db.put("backup_keep", keep)
        db.put("backup_time", at)
        db.put("backup_every", every)
        db.put("backup_weekday", weekday)
        db.put("backup_day", monthday)
        # Ein neuer Rhythmus gilt ab dem nächsten Termin und holt keinen vergangenen nach.
        if (db.get("last_auto_backup") or "") < jobs.backup_due(-1).date().isoformat():
            db.put("last_auto_backup", jobs.backup_due(-1).date().isoformat())
        if pw:
            backup.set_password(pw)
    return ok()


@app.post("/api/admin/backups")
@need("admin")
def make_backup():
    return ok(name=backup.create())


@app.get("/api/admin/backups/<name>")
@need("admin")
def get_backup(name):
    return send_file(backup.file(name), "application/octet-stream", True, name)


@app.delete("/api/admin/backups/<name>")
@need("admin")
def del_backup(name):
    backup.file(name).unlink()
    return ok()


@app.post("/api/admin/restore")
@need("admin")
def restore():
    request.max_content_length = 64_000_000
    up, name = request.files.get("file"), request.form.get("name", "")
    blob = up.read() if up else backup.file(name).read_bytes()
    backup.restore(blob, request.form.get("password", ""))
    jobs.wake.set()
    session.clear()
    return ok()


def update_state():
    """Den Zustand schreibt das Hilfsprogramm außerhalb des Containers, die Anwendung liest ihn nur."""
    state = {"installed": VERSION, "available": "", "changelog": "", "state": "", "message": "", "checked": ""}
    try:
        raw = json.loads((CONTROL / "status" / "status.json").read_text())
        state |= {k: str(raw.get(k, "")) for k in state if k != "installed"}
    except (OSError, ValueError, AttributeError):
        pass
    folder = CONTROL / "request"
    state["possible"] = folder.is_dir() and os.access(folder, os.W_OK)
    state["pending"] = any((folder / n).exists() for n in ("check", "update"))
    return state


@app.get("/api/admin/update")
@need("admin")
def get_update():
    return ok(**update_state())


@app.post("/api/admin/update/<action>")
@need("admin")
def ask_update(action):
    if action not in ("check", "update"):
        raise Err("Nicht gefunden.", 404)
    if not update_state()["possible"]:
        raise Err("Updates sind in dieser Installation nicht eingerichtet.")
    (CONTROL / "request" / action).touch()
    return ok()


def wsgi():
    from .dav import application
    out = DispatcherMiddleware(app, {"/dav": application(throttle)})
    if os.environ.get("TRUST_PROXY") == "1":
        out = ProxyFix(out, x_for=1, x_proto=1, x_host=1)
    return out
