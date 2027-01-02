"""SQLite-Zugriff: eine Verbindung, durch ein Lock geschützt."""
import contextlib
import copy
import json
import os
import secrets
import sqlite3
import threading
from pathlib import Path

DATA = Path(os.environ.get("DATA_DIR", "/data"))
SCHEMA_VERSION = 16

# Stand der ersten Version. Spätere Änderungen stehen nur in migrate().
SCHEMA = """
CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE stands(id INTEGER PRIMARY KEY, name TEXT NOT NULL, position INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE users(id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL, password TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'user', must_change INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 0,
  totp_secret TEXT, totp_on INTEGER NOT NULL DEFAULT 0, totp_step INTEGER NOT NULL DEFAULT 0,
  recovery TEXT NOT NULL DEFAULT '[]');
CREATE TABLE devices(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL, hash TEXT NOT NULL UNIQUE, created TEXT NOT NULL, last_used TEXT);
CREATE TABLE requests(id INTEGER PRIMARY KEY, stand_id INTEGER NOT NULL REFERENCES stands(id) ON DELETE CASCADE,
  start TEXT NOT NULL, end TEXT NOT NULL, name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT NOT NULL,
  message TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open', created TEXT NOT NULL, decided TEXT);
CREATE TABLE events(id INTEGER PRIMARY KEY, stand_id INTEGER NOT NULL REFERENCES stands(id) ON DELETE CASCADE,
  href TEXT NOT NULL, uid TEXT NOT NULL, title TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', start TEXT NOT NULL,
  end TEXT NOT NULL, all_day INTEGER NOT NULL DEFAULT 0, recurring INTEGER NOT NULL DEFAULT 0, ical TEXT NOT NULL,
  modified INTEGER NOT NULL, external INTEGER NOT NULL DEFAULT 0, UNIQUE(stand_id, href));
CREATE INDEX events_time ON events(stand_id, start, end);
CREATE TABLE day_status(stand_id INTEGER NOT NULL REFERENCES stands(id) ON DELETE CASCADE, date TEXT NOT NULL,
  status TEXT NOT NULL, PRIMARY KEY(stand_id, date));
CREATE TABLE outbox(id INTEGER PRIMARY KEY, rcpt TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL,
  tries INTEGER NOT NULL DEFAULT 0, next REAL NOT NULL DEFAULT 0);
"""

DAY = {"open": True, "from": "09:00", "to": "19:00"}
DEFAULTS = {
    "org": "Standkalender",
    "outline": {"on": [], "width": 3, "vacation": 5, "hatch": [], "join": True, "phone": True, "line": 2, "gap": 7, "bar": 5, "radius": 12, "pill": 9, "split": "v"},  # Farben nur als Rand, dessen Stärke und die des Urlaubsbalkens in Pixeln, schraffierte Farben (auch auf dem Handy, Stärke und Abstand der Linien), gleichen Status benachbarter Tage verbinden, Teilung bei zwei Trainingsarten (v, h, d)
    "colors": None,  # None = Standardfarben aus style.css
    "labels": {},  # eigene Bezeichnungen der Status, was fehlt, heißt wie in STATUS_NAMES
    "hours": [dict(DAY) for _ in range(7)],
    "training": [{"open": False, "from": "17:00", "to": "20:00", "off": []} for _ in range(7)],  # öffentliches Schießen
    "youth": [{"open": False, "from": "16:00", "to": "18:00", "off": []} for _ in range(7)],  # Jugendtraining
    "max_days": 365,
    "training_name": "",  # eigene Namen der Trainingstage, leer: Standardname
    "youth_name": "",
    "hours_name": "",  # Überschrift der buchbaren Wochentage für Gäste, leer: Schießzeiten
    "retention_days": 30,
    "retention_rejected_days": 7,
    "guest_booking": True,  # Gäste sehen den Status der Stände und können anfragen
    "guest_training": True,  # Gäste sehen das öffentliche Schießen
    "guest_youth": True,  # Gäste sehen das Jugendtraining
    "own_events": True,  # eigene Termine neben Anfragen und Status
    "show_load": True,  # Auslastung der Stände anzeigen
    "week_fill": {"on": False, "light": "#dbe8ec", "dark": "#20343b"},  # Füllung der Felder mit den Wochennummern
    "weeks": False,  # Kalenderwochen in beiden Kalendern
    "holiday_state": "",  # Bundesland, leer = keine Feiertage
    "holiday_mark": {"shape": "cross", "color": "#3b82f6", "size": 100},  # Zeichen am Datum, Größe in Prozent
    "holiday_close": False,  # Stände an Feiertagen schließen
    "guest_cancel": False,  # Link zum Absagen in der Bestätigung
    "logos": {},  # Prüfsummen je Design, die Bilder stehen in logo_light und logo_dark
    "backup_every": "daily",  # daily, weekly oder monthly
    "backup_weekday": 0,
    "backup_day": 1,
    "backup_time": "03:00",
    "backup_keep": 14,
    "smtp": {"host": "", "port": 587, "security": "starttls", "user": "", "password": "", "sender": ""},
    "notify": [],  # Empfänger bei neuen Anfragen, sie dürfen per E-Mail entscheiden
    "mail_error": "",
    "imprint": "",
    "privacy": "",
    "last_backup": "",
    "backup_error": "",
}

lock = threading.RLock()
_conn = None
_depth = 0


def path():
    return DATA / "standkalender.db"


def conn():
    global _conn
    with lock:
        if _conn is None:
            DATA.mkdir(parents=True, exist_ok=True)
            os.umask(0o077)
            c = sqlite3.connect(path(), check_same_thread=False, isolation_level=None, timeout=15)
            c.row_factory = sqlite3.Row
            for p in ("journal_mode=WAL", "foreign_keys=ON", "secure_delete=ON", "synchronous=FULL"):
                c.execute("PRAGMA " + p)
            _conn = c
            migrate()
        return _conn


def close():
    global _conn
    with lock:
        if _conn:
            _conn.close()
        _conn = None


def migrate():
    """Hebt das Schema auf den aktuellen Stand. Neue Versionen ergänzen hier weitere Schritte."""
    with tx():
        v = _conn.execute("PRAGMA user_version").fetchone()[0]
        if v > SCHEMA_VERSION:
            raise RuntimeError("Die Datenbank stammt aus einer neueren Version.")
        if v < 1:
            for stmt in SCHEMA.split(";"):
                if stmt.strip():
                    _conn.execute(stmt)
            _conn.execute("INSERT INTO stands(name, position) VALUES('Stand 1', 1)")
            _conn.execute("INSERT INTO settings VALUES('secret', ?)", (json.dumps(secrets.token_hex(32)),))
        if v < 2:  # 0 = unbekannt, bei Anfragen aus älteren Versionen
            _conn.execute("ALTER TABLE requests ADD COLUMN persons INTEGER NOT NULL DEFAULT 0")
        if v < 3:
            _conn.execute("ALTER TABLE outbox ADD COLUMN html TEXT NOT NULL DEFAULT ''")
        if v < 4:
            # whole: Anfrage gilt für die ganze Schießzeit. signup: daraus entstandene Anmeldung.
            _conn.execute("ALTER TABLE requests ADD COLUMN whole INTEGER NOT NULL DEFAULT 0")
            _conn.execute("ALTER TABLE events ADD COLUMN signup INTEGER NOT NULL DEFAULT 0")
            _conn.execute("ALTER TABLE events ADD COLUMN persons INTEGER NOT NULL DEFAULT 0")
            _conn.execute("CREATE TABLE closures(id INTEGER PRIMARY KEY, first TEXT NOT NULL, last TEXT NOT NULL, "
                          "title TEXT NOT NULL, public INTEGER NOT NULL DEFAULT 0, stands TEXT)")  # stands NULL = alle
        if v < 5:  # Verbindet eine bestätigte Anfrage mit ihrem Termin. Leer bei älteren Anfragen.
            _conn.execute("ALTER TABLE requests ADD COLUMN event_uid TEXT NOT NULL DEFAULT ''")
            # Plätze (Personen) pro Tag, 0 = keine Vorgabe
            _conn.execute("ALTER TABLE stands ADD COLUMN capacity INTEGER NOT NULL DEFAULT 0")
            _conn.execute("UPDATE events SET persons=CAST(note AS INTEGER) WHERE external=1 AND persons=0 "
                          "AND note GLOB '[0-9]* Person*'")
        if v < 6:
            _conn.execute("ALTER TABLE users ADD COLUMN last_login TEXT NOT NULL DEFAULT ''")
            # Von Hand eingetragene Personen bei "Teilweise belegt"
            _conn.execute("ALTER TABLE day_status ADD COLUMN persons INTEGER NOT NULL DEFAULT 0")
        if v < 7:
            _conn.execute("ALTER TABLE requests ADD COLUMN decided_by TEXT NOT NULL DEFAULT ''")
        if v < 8:
            _conn.execute("ALTER TABLE users ADD COLUMN color TEXT NOT NULL DEFAULT ''")  # leer: wird beim ersten Lesen vergeben
            # Wer den Termin eingetragen oder bestätigt hat. by_name nur bei Empfängern ohne Benutzerkonto.
            _conn.execute("ALTER TABLE events ADD COLUMN by_user INTEGER REFERENCES users(id) ON DELETE SET NULL")
            _conn.execute("ALTER TABLE events ADD COLUMN by_name TEXT NOT NULL DEFAULT ''")
            _conn.execute("CREATE TABLE absences(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
                          "date TEXT NOT NULL, PRIMARY KEY(user_id, date))")
        if v < 9:
            _conn.execute("CREATE TABLE day_notes(stand_id INTEGER NOT NULL REFERENCES stands(id) ON DELETE CASCADE, date TEXT NOT NULL, "
                          "note TEXT NOT NULL, by_name TEXT NOT NULL, changed TEXT NOT NULL, PRIMARY KEY(stand_id, date))")
        if v < 10:  # wer den Status oder die belegten Plätze von Hand gesetzt hat
            _conn.execute("ALTER TABLE day_status ADD COLUMN by_user INTEGER REFERENCES users(id) ON DELETE SET NULL")
        if v < 11:  # wer sich um den Termin kümmert. Bisher eingetragene Personen werden übernommen.
            _conn.execute("ALTER TABLE events ADD COLUMN resp INTEGER REFERENCES users(id) ON DELETE SET NULL")
            _conn.execute("UPDATE events SET resp=by_user")
            # Erinnerungen: Tage vor dem Termin, leer = aus
            _conn.execute("ALTER TABLE users ADD COLUMN remind TEXT NOT NULL DEFAULT '[1]'")
            # Schon verschickte Erinnerungen, user_id 0 = an die Empfänger, weil niemand verantwortlich ist
            _conn.execute("CREATE TABLE reminded(event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE, user_id INTEGER NOT NULL, "
                          "date TEXT NOT NULL, days INTEGER NOT NULL, PRIMARY KEY(event_id, user_id, date, days))")
        if v < 12:  # verantwortlich für einen Stand an einem Tag. reminded: Tage vorher der letzten Erinnerung, 0 = noch keine
            _conn.execute("CREATE TABLE day_resp(stand_id INTEGER NOT NULL REFERENCES stands(id) ON DELETE CASCADE, date TEXT NOT NULL, "
                          "user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, reminded INTEGER NOT NULL DEFAULT 0, "
                          "PRIMARY KEY(stand_id, date))")
        if v == 13:  # nur in 1.23.x: Startansicht je Benutzer, wieder entfernt
            _conn.execute("ALTER TABLE users DROP COLUMN view_pc")
            _conn.execute("ALTER TABLE users DROP COLUMN view_phone")
            _conn.execute("DELETE FROM settings WHERE key='views'")
        if v < 15:  # E-Mail, wenn jemand anderes die Person als verantwortlich einträgt
            _conn.execute("ALTER TABLE users ADD COLUMN assign_mail INTEGER NOT NULL DEFAULT 1")
        if v < 16:  # Training, das an einem Tag auf einem Stand ausfällt. kind: training oder youth
            _conn.execute("CREATE TABLE training_off(stand_id INTEGER NOT NULL REFERENCES stands(id) ON DELETE CASCADE, date TEXT NOT NULL, "
                          "kind TEXT NOT NULL, PRIMARY KEY(stand_id, date, kind))")
        _conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")


@contextlib.contextmanager
def tx():
    """Schreibtransaktion, verschachtelbar."""
    global _depth
    with lock:
        c = conn()
        if _depth == 0:
            c.execute("BEGIN IMMEDIATE")
        _depth += 1
        try:
            yield c
        except BaseException:
            _depth -= 1
            if _depth == 0:
                c.execute("ROLLBACK")
            raise
        else:
            _depth -= 1
            if _depth == 0:
                c.execute("COMMIT")


def all(sql, *args):
    with lock:
        return [dict(r) for r in conn().execute(sql, args)]


def one(sql, *args):
    with lock:
        r = conn().execute(sql, args).fetchone()
        return dict(r) if r else None


def run(sql, *args):
    with tx() as c:
        return c.execute(sql, args)


def get(key):
    r = one("SELECT value FROM settings WHERE key=?", key)
    return json.loads(r["value"]) if r else copy.deepcopy(DEFAULTS.get(key))  # Kopie, damit niemand die Vorgabe verändert


def put(key, value):
    run("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, json.dumps(value))
