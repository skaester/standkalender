import datetime as dt
import io
import json
import os
import re
import sys
import tempfile
import time

import pyotp
import pytest

os.environ.update(DATA_DIR=tempfile.mkdtemp(), CONTROL_DIR=tempfile.mkdtemp(), TZ="Europe/Berlin", TRUST_PROXY="1",
                  BASE_URL="https://kalender.example.org")
os.mkdir(os.environ["CONTROL_DIR"] + "/request")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from werkzeug.test import Client  # noqa: E402

from standkalender import backup, db, events, jobs, web  # noqa: E402

WSGI = web.wsgi()
PW = "ein-langes-passwort"


class C(Client):
    def __init__(self):
        super().__init__(WSGI)

    def api(self, method, url, body=None, code=200, **kw):
        r = self.open("/api/" + url, method=method, json=body, headers={"X-Standkalender": "1"}, **kw)
        assert r.status_code == code, r.text
        return r.json


def user(mail="admin@example.org", role="admin"):
    db.run("INSERT INTO users(email,name,password,role) VALUES(?,?,?,?)", mail, "A", web.PH.hash(PW), role)
    c = C()
    c.api("POST", "login", {"email": mail, "password": PW})
    return c


@pytest.fixture(autouse=True)
def fresh():
    db.close()
    for f in db.DATA.rglob("*"):
        if f.is_file():
            f.unlink()
    web.throttle.hits.clear()


def monday():
    d = events.now().date() + dt.timedelta(days=7)
    return d + dt.timedelta(days=-d.weekday() + 7)


def req(day, **kw):
    return {"stand": 1, "date": day if isinstance(day, str) else day.isoformat(), "name": "Max Muster", "email": "max@example.org",
            "phone": "+49 151 5550142", "message": "Hallo", "consent": True, "persons": 4} | kw


def pub(day, stand=1):
    return C().api("GET", f"public/month?stand={stand}&month={str(day)[:7]}")["days"][str(day)]


def ev(day, a="10:00", b="12:00", **kw):
    return {"stand": 1, "title": "Geheim", "note": "", "start": f"{day}T{a}", "end": f"{day}T{b}"} | kw


def test_public_shows_only_status():
    a, day = user(), monday()
    a.api("POST", "events", ev(day))
    r = C().open(f"/api/public/month?stand=1&month={str(day)[:7]}")
    assert r.json["days"][str(day)] == "partial"
    assert "Geheim" not in r.text and set(map(type, r.json["days"].values())) == {str}
    for url in ("calendar?month=2027-01", "requests", "devices", "admin/system", "admin/users", "stands/1/ics"):
        C().api("GET", url, code=401)


def test_status_rules():
    a, day = user(), monday()
    assert pub(day) == "free"
    a.api("POST", "events", ev(day, "09:00", "19:00", persons=8))
    assert pub(day) == "partial"  # Stunden zählen nicht, nur Personen
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "A", "active": True, "capacity": 8}]})
    assert pub(day) == "full"
    a.api("PUT", "day", {"date": str(day), "stands": [1], "status": "free"})
    assert pub(day) == "free"
    a.api("PUT", "day", {"date": str(day), "stands": [1], "status": "full"})
    C().api("POST", "public/requests", req(day), code=409)
    a.api("PUT", "day", {"date": str(day), "stands": [1], "status": None})
    assert pub(day) == "full"


def test_weekdays_configurable():
    a, day = user(), monday()
    hours = [{"open": i != 0, "from": "10:00", "to": "18:00"} for i in range(7)]
    a.api("PUT", "admin/booking", {"org": "Verein", "max_days": 100, "hours": hours})
    assert pub(day) == "closed" and pub(day + dt.timedelta(days=1)) == "free"
    C().api("POST", "public/requests", req(day), code=409)
    hours[2]["to"] = "09:00"
    a.api("PUT", "admin/booking", {"org": "Verein", "max_days": 100, "hours": hours}, code=400)


def test_stands_configurable():
    a, day = user(), monday()
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "25 m", "active": True}, {"name": "50 m", "active": True}]})
    a.api("POST", "events", ev(day, stand=2))
    assert (pub(day, 1), pub(day, 2)) == ("free", "partial")
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "25 m", "active": True}]}, code=409)
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "25 m", "active": True}], "confirm_delete": [2]})
    assert db.all("SELECT * FROM events") == []


def test_request_flow_and_recipients(monkeypatch):
    a, day = user(), monday()
    user("zwei@example.org", "user")
    a.api("PUT", "admin/mail", {"host": "smtp.example.org", "port": 587, "security": "starttls", "user": "u",
                                "password": "p", "sender": "s@example.org",
                                "notify": ["Extra@example.org", "admin@example.org"]})
    C().api("POST", "public/requests", req(day))
    mails = db.all("SELECT * FROM outbox")
    assert sorted(m["rcpt"] for m in mails) == ["admin@example.org", "extra@example.org", "max@example.org"]
    assert not any(x in m["body"] + m["html"] for m in mails for x in ("Max", "max@", "5550142"))
    a.api("POST", "events", ev(day, "11:00", "13:00"))
    r = a.api("GET", "requests")["requests"][0]
    assert r["conflicts"][0]["title"] == "Geheim"
    a.api("POST", "requests/1/confirm", {})  # Anmeldung für die ganze Schießzeit, keine Überschneidung
    a.api("POST", "requests/1/confirm", {"force": True}, code=409)
    e = db.one("SELECT * FROM events WHERE external=1")
    assert all("4 Personen" in m["body"] for m in db.all("SELECT * FROM outbox"))
    assert e["note"] == "4 Personen\nAnfrage öffnen: https://kalender.example.org/intern#anfragen/1"
    assert e["title"] == "Max Muster" and "max@" not in e["ical"]
    sent = []
    monkeypatch.setattr(jobs, "deliver", lambda *x: sent.append(x))
    jobs.send_mails()
    assert len(sent) == 4 and not db.all("SELECT * FROM outbox")
    # Das SMTP-Passwort verlässt den Server nicht und wandert nicht zu einem anderen Host.
    assert a.api("GET", "admin/system")["smtp"]["password"] == ""
    a.api("PUT", "admin/mail", {"host": "evil.example.org", "port": 587, "security": "starttls", "user": "u",
                                "sender": "s@example.org", "notify": []})
    assert db.get("smtp")["password"] == ""


@pytest.mark.parametrize("bad", [{"email": "x"}, {"email": "a@b.de\nBcc: c@d.de"}, {"phone": "abc"}, {"name": ""},
                                 {"consent": False}, {"stand": 9}, {"date": "2020-01-01"},
                                 {"date": "x"}, {"date": None}, {"date": "2099-01-01"}, {"name": 5}, {"persons": 0}, {"persons": "4"}, {"persons": 100}, {"persons": None}])
def test_request_validation(bad):
    r = C().open("/api/public/requests", method="POST", json=req(monday(), **bad), headers={"X-Standkalender": "1"})
    assert r.status_code in (400, 404) and not db.all("SELECT * FROM requests")


def test_request_limit_and_csrf():
    for _ in range(5):
        C().api("POST", "public/requests", req(monday()))
    C().api("POST", "public/requests", req(monday()), code=429)
    assert C().open("/api/public/requests", method="POST", json=req(monday())).status_code == 403


def test_retention():
    user()
    old = events.now() - dt.timedelta(days=40)
    events.create(1, "Max Muster", "", old, old + dt.timedelta(hours=1), external=1)
    events.create(1, "Training", "", old, old + dt.timedelta(hours=1))
    s = [(old + dt.timedelta(hours=i)).strftime(events.FMT) for i in (0, 1)]
    db.run("INSERT INTO requests(stand_id,start,end,name,email,phone,created) VALUES(1,?,?,'M','m@x.de','1','x')", *s)
    jobs.cleanup()
    assert not db.all("SELECT * FROM requests")
    assert sorted(e["title"] for e in db.all("SELECT title FROM events")) == ["Externe Buchung", "Training"]
    assert "Muster" not in json.dumps(db.all("SELECT * FROM events"))


def test_roles_and_first_login():
    a, u = user(), user("u@example.org", "user")
    for m, url in (("GET", "admin/system"), ("GET", "admin/users"), ("POST", "admin/backups"), ("POST", "admin/update/update")):
        u.api(m, url, {} if m == "POST" else None, code=403)
    pw = a.api("POST", "admin/users", {"email": "neu@example.org", "name": "Neu", "role": "user"})["password"]
    n = C()
    assert n.api("POST", "login", {"email": "neu@example.org", "password": pw})["me"]["must_change"]
    n.api("GET", "requests", code=403)
    n.api("POST", "me/password", {"old": pw, "new": "kurz"}, code=400)
    n.api("POST", "me/password", {"old": pw, "new": PW})
    n.api("GET", "requests")
    a.api("POST", "admin/users/3/password", {})
    n.api("GET", "requests", code=401)  # alte Sitzung ist ungültig
    a.api("DELETE", "admin/users/1", code=400)


def test_totp():
    a = user()
    a.api("POST", "me/totp/start", {"password": "falsch"}, code=400)
    secret = a.api("POST", "me/totp/start", {"password": PW})["secret"]
    t = pyotp.TOTP(secret)
    codes = a.api("POST", "me/totp/confirm", {"code": t.at(time.time() - 30)})["codes"]
    c = C()
    assert c.api("POST", "login", {"email": "admin@example.org", "password": PW}) == {"ok": True, "totp": True}
    c.api("GET", "requests", code=401)
    c.api("POST", "login/totp", {"code": "000000"}, code=400)
    code = t.now()
    c.api("POST", "login/totp", {"code": code})
    c.api("GET", "requests")
    c.api("POST", "login", {"email": "admin@example.org", "password": PW})
    c.api("POST", "login/totp", {"code": code}, code=400)  # kein zweites Mal
    c.api("POST", "login/totp", {"code": codes[0]})
    c.api("POST", "login", {"email": "admin@example.org", "password": PW})
    c.api("POST", "login/totp", {"code": codes[0]}, code=400)


def test_login_throttle():
    user()
    for _ in range(5):
        C().api("POST", "login", {"email": "admin@example.org", "password": "x"}, code=401)
    C().api("POST", "login", {"email": "admin@example.org", "password": PW}, code=429)


def test_series_and_dst():
    a = user()
    a.api("POST", "events", ev("2027-03-22", repeat=1, until="2027-04-05"))
    es = [e for e in a.api("GET", "calendar?month=2027-03")["events"]]
    assert [e["start"] for e in es] == ["2027-03-22T10:00", "2027-03-29T10:00", "2027-04-05T10:00"]
    a.api("POST", "events", ev("2027-03-29"), code=409)


def test_backup_restore():
    a, day = user(), monday()
    a.api("PUT", "admin/backup", {"time": "02:00", "keep": 3, "password": "backup-passwort"})
    a.api("POST", "events", ev(day))
    name = a.api("POST", "admin/backups", {})["name"]
    blob = a.open("/api/admin/backups/" + name).data
    assert b"SQLite" not in blob and b"Geheim" not in blob
    a.api("DELETE", "events/1")
    a.api("GET", "admin/backups/..%2Fstandkalender.db", code=404)
    with pytest.raises(ValueError):
        backup.restore(blob, "falsch-falsch")
    with pytest.raises(ValueError):
        backup.restore(blob[:-20] + b"x" * 20)
    # wie auf einem neuen Server: anderer Schlüssel, nur mit Passwort lesbar
    db.close()
    db.path().unlink()
    with pytest.raises(ValueError):
        backup.restore(blob)
    b = user("neu@example.org")
    r = b.open("/api/admin/restore", method="POST", headers={"X-Standkalender": "1"},
               data={"password": "", "file": (io.BytesIO(b"x" * 9_000_000), "x.skb")})
    assert r.status_code == 400 and "kein Standkalender-Backup" in r.json["error"]
    r = b.open("/api/admin/restore", method="POST", headers={"X-Standkalender": "1"},
               data={"password": "backup-passwort", "file": (io.BytesIO(blob), "x.skb")})
    assert r.status_code == 200, r.text
    assert db.one("SELECT title FROM events")["title"] == "Geheim"
    a.api("GET", "requests", code=401)
    C().api("POST", "login", {"email": "admin@example.org", "password": PW})
    for _ in range(5):
        backup.create()
        time.sleep(1.01)
    assert len(backup.listing()) == 3


def test_update_request():
    a = user()
    a.api("POST", "admin/update/check", {})
    assert a.api("GET", "admin/update")["pending"]
    a.api("POST", "admin/update/rm", {}, code=404)


def test_cookie_secure_behind_proxy():
    user()
    r = C().open("/api/login", method="POST", json={"email": "admin@example.org", "password": PW},
                 headers={"X-Standkalender": "1", "X-Forwarded-Proto": "https"})
    assert "Secure" in r.headers["Set-Cookie"] and "HttpOnly" in r.headers["Set-Cookie"]


def test_first_bookable_month(monkeypatch):
    a = user()
    at = lambda *x: monkeypatch.setattr(events, "now", lambda: dt.datetime(*x))
    month = lambda s=1: C().api("GET", f"public/month?stand={s}")["month"]
    weekend = [{"open": i in (4, 5), "from": "09:00", "to": "19:00"} for i in range(7)]
    a.api("PUT", "admin/booking", {"org": "V", "max_days": 365, "hours": weekend})
    at(2026, 12, 20, 12)
    assert month() == "2026-12"
    at(2026, 12, 30, 12)  # nach dem letzten Samstag
    assert month() == "2027-01"
    at(2026, 12, 26, 12)  # letzter offener Tag, noch geöffnet
    assert month() == "2026-12"
    at(2026, 12, 26, 18, 45)
    assert month() == "2027-01" and C().api("GET", "public/config")["first"] == "2026-12-27"
    for d in ("01-01", "01-02", "01-08", "01-09", "01-15", "01-16", "01-22", "01-23", "01-29", "01-30"):
        a.api("PUT", "day", {"date": "2027-" + d, "stands": [1], "status": "full"})
    assert month() == "2027-02"
    assert C().api("GET", "public/month?stand=1&month=2026-12")["month"] == "2026-12"
    a.api("PUT", "admin/booking", {"org": "V", "max_days": 10, "hours": weekend})
    assert month() == "2026-12"  # nichts buchbar


def test_migration_from_first_version():
    import sqlite3
    c = sqlite3.connect(db.path())
    c.executescript(db.SCHEMA + "PRAGMA user_version=1;")
    c.execute("INSERT INTO settings VALUES('secret', '\"x\"')")
    c.execute("INSERT INTO stands(name) VALUES('Stand A')")
    c.execute("INSERT INTO requests(stand_id,start,end,name,email,phone,created) "
              "VALUES(1,'2030-01-05T10:00','2030-01-05T11:00','Alt','a@example.org','1','x')")
    c.commit()
    c.close()
    r = user().api("GET", "requests")["requests"][0]
    assert (r["name"], r["persons"], r["stand"]) == ("Alt", 0, "Stand A")
    user("b@example.org").api("POST", "requests/1/confirm", {})
    assert web.split_link(db.one("SELECT note FROM events")["note"])[0] == ""


def mail_setup():
    db.put("smtp", db.get("smtp") | {"host": "smtp.example.org", "sender": "s@example.org"})
    db.put("notify", ["admin@example.org", "extra@example.org"])


def tokens():
    import re
    return {m["rcpt"]: re.findall(r"/anfrage#(\S+)", m["body"]) for m in db.all("SELECT * FROM outbox")
            if "/anfrage#" in m["body"]}


def test_decide_from_mail():
    a, day = user(), monday()
    mail_setup()
    C().api("POST", "public/requests", req(day, name="Max <Muster>"))
    t = tokens()
    assert len(t["extra@example.org"]) == 1 and t["extra@example.org"] != t["admin@example.org"]
    tok = t["admin@example.org"][0]
    m = db.one("SELECT * FROM outbox WHERE rcpt='admin@example.org'")
    assert tok in m["html"] and "Bestätigen" in m["html"]
    # Ansehen ändert nichts und verrät nichts
    assert C().open("/anfrage").status_code == 200
    info = C().api("POST", "decision", {"token": tok})
    assert info["status"] == "open" and not info["warning"] and "Muster" not in str(info) and "max@" not in str(info)
    for bad in ("", "x", tok[:-2] + "aa", None, 5, ["x"]):
        C().api("POST", "decision/confirm", {"token": bad}, code=404)
    C().api("POST", "decision/loeschen", {"token": tok}, code=404)
    db.run("INSERT INTO day_status(stand_id, date, status) VALUES(1,?,'closed')", day.isoformat())
    assert "geschlossen" in C().api("POST", "decision", {"token": tok})["warning"]
    r = C().api("POST", "decision/confirm", {"token": tok}, code=409)
    assert r["conflict"]
    C().api("POST", "decision/confirm", {"token": tok, "force": True})
    assert db.one("SELECT * FROM events WHERE external=1")["title"] == "Max <Muster>"
    C().api("POST", "decision/reject", {"token": tok}, code=409)
    assert C().api("POST", "decision", {"token": tok})["status"] == "confirmed"
    assert db.one("SELECT * FROM outbox WHERE rcpt='max@example.org'")


def test_mail_link_bound_to_request_and_user():
    a, day = user(), monday()
    user("b@example.org")
    mail_setup()
    C().api("POST", "public/requests", req(day))
    t = {k: v[0] for k, v in tokens().items() if v}
    assert "b@example.org" not in t  # Benutzerkonto allein genügt nicht
    C().api("POST", "decision", {"token": t["extra@example.org"]})
    db.put("notify", ["admin@example.org"])
    C().api("POST", "decision", {"token": t["extra@example.org"]}, code=404)
    a.api("DELETE", "requests/1")
    C().api("POST", "public/requests", req(day, email="andere@example.org"))
    assert db.one("SELECT id FROM requests")["id"] == 1  # Nummer neu vergeben, alter Link gilt trotzdem nicht
    C().api("POST", "decision/confirm", {"token": t["admin@example.org"]}, code=404)


def test_mail_has_both_formats(monkeypatch):
    sent = []

    class Smtp:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def starttls(self, **k): pass
        def send_message(self, m): sent.append(m)
    monkeypatch.setattr(jobs.smtplib, "SMTP", Smtp)
    user()
    mail_setup()
    C().api("POST", "public/requests", req(monday()))
    jobs.send_mails()
    kinds = {m["To"]: [p.get_content_type() for p in m.walk()] for m in sent}
    assert kinds.pop("max@example.org") == ["text/plain"]  # Eingangsbestätigung
    assert kinds == {"admin@example.org": ["multipart/alternative", "text/plain", "text/html"],
                     "extra@example.org": ["multipart/alternative", "text/plain", "text/html"]}


def close(a, first, last, **kw):
    return a.api("POST", "closures", {"first": first.isoformat(), "last": last.isoformat(), "title": "Sommerferien",
                                      "public": False, "stands": None} | kw)


def test_whole_day_signups():
    a, day = user(), monday()
    for n in (4, 8):
        C().api("POST", "public/requests", req(day, persons=n, start=f"{day}T11:00", end=f"{day}T11:30"))
    lo, hi = (x.strftime(events.FMT) for x in events.day_hours(day)[1:])
    rows = a.api("GET", "requests")["requests"]
    assert {(r["start"], r["end"]) for r in rows} == {(lo, hi)}
    a.api("POST", "events", ev(day))  # Training am selben Tag ist keine Überschneidung
    for r in rows:
        a.api("POST", f"requests/{r['id']}/confirm", {})
    info = events.days([1], day, 1)[1][day.isoformat()]
    assert (info["status"], info["groups"], info["persons"], info["used"]) == ("partial", 2, 12, 12)
    a.api("POST", "events", ev(day, "13:00", "14:00"))  # auch umgekehrt keine Überschneidung
    C().api("POST", "public/requests", req(day))  # weitere Gruppen bleiben möglich


def test_old_request_keeps_time():
    a, day = user(), monday()
    db.run("INSERT INTO requests(stand_id,start,end,name,email,phone,message,created,persons) VALUES(1,?,?,'Alt','a@example.org','1','',?,2)",
           f"{day}T10:00", f"{day}T12:00", "2026-01-01T00:00")
    a.api("POST", "requests/1/confirm", {})
    e = db.one("SELECT * FROM events")
    assert e["start"].endswith("10:00") and not e["signup"]


def test_closures():
    a, day = user(role="user"), monday()
    end = day + dt.timedelta(days=3)
    a.api("POST", "events", ev(day))
    C().api("POST", "public/requests", req(day))
    r = close(a, day, end)
    assert len(r["affected"]["events"]) == 1 and len(r["affected"]["requests"]) == 1
    assert pub(day) == pub(end) == "closed" and pub(end + dt.timedelta(days=1)) != "closed"
    C().api("POST", "public/requests", req(end), code=409)
    month = f"public/month?stand=1&month={day:%Y-%m}"
    assert C().api("GET", month)["closures"] == [] and "Sommerferien" not in str(C().api("GET", month))
    a.api("PUT", f"closures/{r['id']}", {"first": day.isoformat(), "last": end.isoformat(), "title": "Ferien", "public": True, "stands": None})
    assert C().api("GET", month)["closures"][0]["title"] == "Ferien"
    a.api("POST", "requests/1/confirm", {}, code=409)
    a.api("POST", "requests/1/confirm", {"force": True})
    a.api("DELETE", f"closures/{r['id']}")
    assert pub(day) != "closed"
    a.api("POST", "closures", {"first": end.isoformat(), "last": day.isoformat(), "title": "x", "stands": None}, code=400)
    a.api("POST", "closures", {"first": day.isoformat(), "last": day.isoformat(), "title": "x", "stands": []}, code=400)
    C().api("GET", "closures", code=401)


def test_closure_single_stand_and_exception():
    user()
    a, day = user("b@example.org"), monday()
    db.run("INSERT INTO stands(name, active) VALUES('Zwei', 1)")
    sid = db.one("SELECT max(id) i FROM stands")["i"]
    close(a, day, day + dt.timedelta(days=1), stands=[sid])
    assert pub(day, sid) == "closed" and pub(day) == "free"
    db.run("INSERT INTO day_status(stand_id, date, status) VALUES(?,?,'free')", sid, day.isoformat())
    assert pub(day, sid) == "free"


def test_colors():
    a = user()
    c = {m: {"free": "#112233", "partial": "#445566", "full": "#778899", "vacation": "#aabbcc"} for m in ("light", "dark")}
    a.api("PUT", "admin/colors", {"colors": c})
    assert C().api("GET", "public/config")["colors"] == c
    for bad in ({}, "x", c | {"dark": {}}, c | {"dark": {"free": "red;}", "partial": "#445566", "full": "#778899", "vacation": "#aabbcc"}}):
        a.api("PUT", "admin/colors", {"colors": bad}, code=400)
    user("u@example.org", "user").api("PUT", "admin/colors", {"colors": None}, code=403)
    a.api("PUT", "admin/colors", {"colors": None})
    assert C().api("GET", "public/config")["colors"] is None


def test_stands_per_weekday():
    a, day = user(), monday()
    db.run("INSERT INTO stands(name, active) VALUES('Zwei', 1)")
    sid = db.one("SELECT max(id) i FROM stands")["i"]
    hours = [{"open": True, "from": "10:00", "to": "18:00", "off": [sid, 99] if i == 0 else []} for i in range(7)]
    a.api("PUT", "admin/booking", {"org": "V", "max_days": 100, "hours": hours})
    assert db.get("hours")[0]["off"] == [sid]
    assert pub(day) == "free" and pub(day, sid) == "closed" and pub(day + dt.timedelta(days=1), sid) == "free"
    C().api("POST", "public/requests", req(day, stand=sid), code=409)
    C().api("POST", "public/requests", req(day))
    a.api("PUT", "admin/booking", {"org": "V", "max_days": 100, "hours": [h | {"off": [{}]} for h in hours]}, code=400)
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "Eins", "active": True}], "confirm_delete": [sid]})
    assert db.get("hours")[0]["off"] == []


def test_delete_contact_with_event():
    a, day = user(), monday()
    mail_setup()
    for mail in ("eins@example.org", "zwei@example.org", "drei@example.org"):
        C().api("POST", "public/requests", req(day, email=mail))  # gleicher Name, gleicher Tag
    for i in (1, 2, 3):
        a.api("POST", f"requests/{i}/confirm", {})
    a.api("POST", "events", ev(day, title="Max Muster"))
    db.run("DELETE FROM outbox")
    r = next(r for r in a.api("GET", "requests")["requests"] if r["id"] == 2)
    assert r["event"]["upcoming"] and not r["unclear"]
    uid = db.one("SELECT event_uid u FROM requests WHERE id=2")["u"]
    assert a.api("DELETE", "requests/2", {"event": True, "cancel": True}) == {"ok": True, "event": True, "mail": True}
    assert not db.one("SELECT * FROM events WHERE uid=?", uid) and len(db.all("SELECT * FROM events")) == 3
    m = db.all("SELECT * FROM outbox")
    assert [x["rcpt"] for x in m] == ["zwei@example.org"] and "absagen" in m[0]["body"]
    a.api("DELETE", "requests/1", {"event": True, "cancel": False})
    a.api("DELETE", "requests/3")  # ohne ausdrücklichen Wunsch bleibt der Termin
    assert len(db.all("SELECT * FROM outbox")) == 1 and len(db.all("SELECT * FROM events")) == 2


def test_delete_old_contact_only_if_unique():
    a, day = user(), monday()
    s, e = (dt.datetime.combine(day, dt.time(x)) for x in (10, 12))
    for name, n in (("Anna", 1), ("Bert", 2)):
        for _ in range(n):
            events.create(1, name, "", s, e, external=1)
        db.run("INSERT INTO requests(stand_id,start,end,name,email,phone,created,status) VALUES(1,?,?,?,'a@example.org','1','x','confirmed')",
               f"{day}T10:00", f"{day}T12:00", name)
    rows = {r["name"]: r for r in a.api("GET", "requests")["requests"]}
    assert rows["Anna"]["event"] and rows["Bert"]["event"] is None and rows["Bert"]["unclear"]
    assert a.api("DELETE", "requests/1", {"event": True})["event"]
    assert not a.api("DELETE", "requests/2", {"event": True})["event"]
    assert [x["title"] for x in db.all("SELECT * FROM events")] == ["Bert", "Bert"]


def test_no_recipients_no_mail():
    user()
    mail_setup()
    db.put("notify", [])
    C().api("POST", "public/requests", req(monday()))
    assert [m["rcpt"] for m in db.all("SELECT * FROM outbox")] == ["max@example.org"]


def test_vacation_days_public():
    a, day = user(), monday()
    get = lambda: C().api("GET", f"public/month?stand=1&month={day:%Y-%m}")["vacation"]
    c = close(a, day, day + dt.timedelta(days=1))
    assert get() == []
    a.api("PUT", f"closures/{c['id']}", {"first": f"{day}", "last": f"{day + dt.timedelta(days=1)}", "title": "Ferien", "public": True, "stands": None})
    assert get() == [f"{day}", f"{day + dt.timedelta(days=1)}"]
    db.run("INSERT INTO day_status(stand_id, date, status) VALUES(1,?,'free')", f"{day}")
    assert get() == [f"{day + dt.timedelta(days=1)}"]
    a.api("POST", "events", ev(day + dt.timedelta(days=1)))
    x = events.days([1], day, 2)[1][f"{day + dt.timedelta(days=1)}"]
    assert x["status"] == "closed" and x["events"] == 1


def test_capacity():
    a, day = user(), monday()
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "A", "active": True, "capacity": 10}]})
    a.api("POST", "events", ev(day, persons=3))
    for n in (4, 5):
        C().api("POST", "public/requests", req(day, persons=n))
    a.api("POST", "requests/1/confirm", {})
    rows = {r["id"]: r for r in a.api("GET", "requests")["requests"]}
    assert "12 Personen bei 10 Plätzen" in rows[2]["objections"][0]
    assert pub(day) == "partial"
    a.api("POST", "requests/2/confirm", {}, code=409)
    a.api("POST", "requests/2/confirm", {"force": True})
    assert pub(day) == "full"
    C().api("POST", "public/requests", req(day), code=409)
    e = db.one("SELECT * FROM events WHERE persons=5")
    a.api("PUT", f"events/{e['id']}", {"stand": 1, "title": e["title"], "note": e["note"], "start": e["start"], "end": e["end"], "persons": 2})
    e = db.one("SELECT * FROM events WHERE id=?", e["id"])
    assert (e["persons"], web.split_link(e["note"]), e["signup"]) == (
        2, ("2 Personen", "Anfrage öffnen: https://kalender.example.org/intern#anfragen/2"), 1) and pub(day) == "partial"
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "B", "active": True}]})  # ohne Angabe unverändert
    assert db.one("SELECT capacity c FROM stands")["c"] == 10
    for bad in (-1, "x", 1.5, None):
        a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "B", "active": True, "capacity": bad}]}, code=400)
    a.api("POST", "events", ev(day, "13:00", "14:00", persons=-1), code=400)
    assert "cap" not in str(C().api("GET", f"public/month?stand=1&month={day:%Y-%m}")) and "capacity" not in str(C().api("GET", "public/config"))


def two_stands(a, cap=6):
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "A", "active": True, "capacity": cap}, {"name": "B", "active": True, "capacity": cap}]})


def test_manual_seats():
    a, day = user(), monday()
    two_stands(a)
    put = lambda s, code=200, **kw: a.api("PUT", "day", {"date": str(day), "stands": [1], "status": s} | kw, code=code)
    info = lambda: events.days([1], day, 1)[1][str(day)]
    put("partial", persons=4)
    assert (info()["used"], info()["real"], info()["status"]) == (4, 0, "partial")
    C().api("POST", "public/requests", req(day, persons=2))
    a.api("POST", "requests/1/confirm", {})
    assert (info()["used"], info()["status"]) == (6, "full") and pub(day) == "full"
    put("partial")  # ohne Angabe bleibt die Zahl
    assert info()["extra"] == 4
    put("full")
    assert (info()["used"], info()["real"], info()["extra"]) == (6, 2, 0)
    put(None)
    assert (info()["used"], info()["status"]) == (2, "partial")
    put("partial", persons=-1, code=400)
    C().api("POST", "public/requests", req(day, persons=1))
    put("full")
    assert "Ausgebucht" in a.api("POST", "requests/2/confirm", {}, code=409)["error"]
    a.api("POST", "requests/2/confirm", {"force": True})


def test_public_all_stands():
    a, day = user(), monday()
    two_stands(a)
    d = str(day)
    get = lambda: C().api("GET", f"public/month?stand=all&month={d[:7]}")
    put = lambda sid, s: a.api("PUT", "day", {"date": d, "stands": [sid], "status": s})
    for one, two, want, mixed in (("free", "free", "free", 0), ("full", "free", "partial", 1), ("full", "partial", "partial", 1),
                                  ("full", "full", "full", 0), ("closed", "free", "free", 0), ("closed", "full", "full", 0),
                                  ("closed", "closed", "closed", 0), ("free", "partial", "partial", 0)):
        put(1, one)
        put(2, two)
        r = get()
        assert (r["days"][d], d in r["mixed"]) == (want, bool(mixed)), (one, two)
        assert r["bookable"][d] == {str(i): s for i, s in ((1, one), (2, two)) if s in ("free", "partial")}
    put(1, None)
    put(2, None)
    c = close(a, day, day, public=True, stands=[2])
    r = get()
    assert r["vacation"] == [] and r["closures"][0]["stands"] == ["B"]
    a.api("DELETE", f"closures/{c['id']}")
    close(a, day, day, public=True)
    assert get()["vacation"] == [d] and get()["closures"][0]["stands"] == []
    assert C().api("GET", "public/month?stand=all")["month"]


def test_last_login():
    a = user()
    db.run("UPDATE users SET last_login=''")
    c = C()
    c.api("POST", "login", {"email": "admin@example.org", "password": "falsch-falsch"}, code=401)
    row = lambda: a.api("GET", "admin/users")["users"][0]["last_login"]
    assert row() == ""
    db.run("UPDATE users SET password=?", web.PH.hash("richtig-richtig"))
    c.api("POST", "login", {"email": "admin@example.org", "password": "richtig-richtig"})
    assert row()[:10] == events.now().date().isoformat()


def test_backup_schedule(monkeypatch):
    a, made = user(), []
    at = lambda *x: monkeypatch.setattr(events, "now", lambda: dt.datetime(*x))
    monkeypatch.setattr(jobs.backup, "create", lambda *x, **k: made.append(events.now().isoformat()[:10]))
    run = lambda *x: (made.clear(), at(*x), jobs.daily_backup(), list(made))[-1]
    save = lambda code=200, **kw: a.api("PUT", "admin/backup", {"keep": 14, "time": "07:00"} | kw, code=code)
    at(2027, 1, 6, 12)  # Mittwoch
    save(every="weekly", weekday=0, day=1)
    assert a.api("GET", "admin/system")["backup_next"] == "2027-01-11T07:00"
    assert not run(2027, 1, 6, 13) and not run(2027, 1, 11, 6, 59)
    assert run(2027, 1, 11, 7) and not run(2027, 1, 11, 8) and not run(2027, 1, 17, 8)
    assert run(2027, 1, 20, 8) and not run(2027, 1, 20, 9)  # Server war am Montag aus
    save(every="monthly", weekday=0, day=31)
    assert a.api("GET", "admin/system")["backup_next"] == "2027-01-31T07:00"
    assert run(2027, 1, 31, 7) and not run(2027, 2, 27, 8) and run(2027, 2, 28, 7) and not run(2027, 3, 30, 8)
    save(every="daily")
    assert not run(2027, 3, 30, 9) and run(2027, 3, 31, 7) and run(2027, 4, 1, 7) and not run(2027, 4, 1, 23)
    for bad in ({"every": "x"}, {"weekday": 7}, {"day": 0}):
        save(code=400, **bad)


def test_logo():
    a, png = user(), b"\x89PNG\r\n\x1a\n" + b"x" * 50
    send = lambda c, blob, mode="light": c.open(f"/api/admin/logo/{mode}", method="PUT", data=blob, headers={"X-Standkalender": "1"}).status_code
    logos = lambda: C().api("GET", "public/config")["logos"]
    assert logos() == {} and C().get("/logo/light").status_code == 404
    assert send(C(), png) == 401
    assert send(a, b"<svg onload=alert(1)>") == 400 and send(a, png + b"x" * 2_000_000) == 413 and send(a, png, "x") == 404
    assert send(a, png) == 200 and send(a, png + b"2", "dark") == 200
    r = C().get(f"/logo/light?v={logos()['light']}")
    assert (r.data, r.mimetype) == (png, "image/png") and "immutable" in r.headers["Cache-Control"]
    a.api("DELETE", "admin/logo/light")
    assert list(logos()) == ["dark"] and C().get("/logo/light").status_code == 404


def test_decided_by():
    a, day = user(), monday()
    mail_setup()
    db.run("UPDATE users SET name='Admin Eins'")
    row = lambda i: next(r for r in a.api("GET", "requests")["requests"] if r["id"] == i)
    for i, (rcpt, act, by) in enumerate((("admin@example.org", "confirm", "Admin Eins"), ("extra@example.org", "reject", "extra@example.org")), 1):
        db.run("DELETE FROM outbox")
        C().api("POST", "public/requests", req(day, persons=1))
        t = {k: v[0].removesuffix(".ablehnen") for k, v in tokens().items()}
        assert C().api("POST", "decision", {"token": t[rcpt]})["decided_by"] == ""
        C().api("POST", f"decision/{act}", {"token": t[rcpt]})
        other = next(v for k, v in t.items() if k != rcpt)
        assert "schon bearbeitet" in C().api("POST", "decision/confirm", {"token": other}, code=409)["error"]
        assert row(i)["decided_by"] == by and C().api("POST", "decision", {"token": other})["decided_by"] == by
        assert all(by not in m["body"] for m in db.all("SELECT body FROM outbox WHERE rcpt='max@example.org'"))
    C().api("POST", "public/requests", req(day, persons=1))
    a.api("POST", "requests/3/confirm", {})
    assert row(3)["decided_by"] == "Admin Eins" and row(3)["decided"]
    assert len(db.all("SELECT 1 FROM events")) == 2


def test_confirm_after_rejection():
    a, day = user(), monday()
    mail_setup()
    C().api("POST", "public/requests", req(day))
    tok = tokens()["admin@example.org"][0]
    go = lambda code=200, **kw: a.api("POST", "requests/1/confirm", {"again": True} | kw, code=code)
    go(409)  # noch offen
    a.api("POST", "requests/1/reject", {})
    a.api("POST", "requests/1/confirm", {}, code=409)
    C().api("POST", "decision/confirm", {"token": tok, "again": True, "force": True}, code=409)  # nicht über den Link
    row = lambda: a.api("GET", "requests")["requests"][0]
    assert row()["again"] and not row()["objections"]
    db.run("UPDATE stands SET capacity=2")
    assert row()["objections"] and "Plätzen" in go(409)["error"]
    db.run("DELETE FROM outbox")
    go(force=True)
    m = db.all("SELECT * FROM outbox")
    assert [x["rcpt"] for x in m] == ["max@example.org"] and "früheren Absage" in m[0]["body"]
    assert row()["status"] == "confirmed" and row()["event"] and not row()["again"]
    go(409, force=True)
    assert len(db.all("SELECT * FROM events")) == 1
    db.run("UPDATE stands SET capacity=0")
    C().api("POST", "public/requests", req(day))
    a.api("POST", "requests/2/reject", {})
    db.run("UPDATE requests SET start='2020-01-06T09:00', end='2020-01-06T19:00' WHERE id=2")
    a.api("POST", "requests/2/confirm", {"again": True}, code=400)


def test_guest_cancel(monkeypatch):
    import re
    a, day = user(), monday()
    mail_setup()
    def booked(i):
        db.run("DELETE FROM outbox")
        C().api("POST", "public/requests", req(day))
        first = db.one("SELECT * FROM outbox WHERE rcpt='max@example.org'")
        assert "NICHT bestätigt" in first["body"] and "Max" not in first["body"] and "/absage" not in first["body"]
        db.run("DELETE FROM outbox")
        a.api("POST", f"requests/{i}/confirm", {})
        found = re.findall(r"/absage#(\S+)", db.one("SELECT * FROM outbox WHERE rcpt='max@example.org'")["body"])
        db.run("DELETE FROM outbox")
        return found
    send = lambda path, t, code=200: C().api("POST", path, {"token": t}, code=code)
    assert booked(1) == []  # zunächst aus
    C().api("PUT", "admin/guest-cancel", {"on": True}, code=401)
    a.api("PUT", "admin/guest-cancel", {"on": True})
    [t] = booked(2)
    info = send("cancel", t)
    assert info["persons"] == 4 and not info["done"] and "Max" not in str(info)
    assert len(db.all("SELECT * FROM events")) == 2  # Ansehen ändert nichts
    for bad in ("", "x", t[:-2] + "aa", None, 5):
        send("cancel/confirm", bad, 404)
    a.api("PUT", "admin/guest-cancel", {"on": False})
    assert "direkt bei uns" in send("cancel/confirm", t, 403)["error"]
    a.api("PUT", "admin/guest-cancel", {"on": True})
    start = dt.datetime.combine(day, events.day_hours(day)[1].time())
    with monkeypatch.context() as mp:
        mp.setattr(events, "now", lambda: start)
        send("cancel/confirm", t, 409)
    send("cancel/confirm", t)
    send("cancel/confirm", t)  # zweimal tippen schadet nicht
    assert send("cancel", t)["done"] and len(db.all("SELECT * FROM events")) == 1
    m = db.all("SELECT * FROM outbox")
    assert sorted(x["rcpt"] for x in m) == ["admin@example.org", "extra@example.org"] and "Max" not in m[0]["body"]
    r = next(r for r in a.api("GET", "requests")["requests"] if r["id"] == 2)
    assert r["status"] == "cancelled" and not r["again"]
    a.api("POST", "requests/2/confirm", {"again": True}, code=409)
    [t] = booked(3)
    db.run("DELETE FROM events")
    send("cancel/confirm", t, 404)  # intern schon gelöscht


def test_backup_failure_mail(monkeypatch):
    user()
    user("zwei@example.org", "user")
    mail_setup()
    def broken():
        raise OSError(28, "voll")
    monkeypatch.setattr(jobs.backup, "create", broken)
    monkeypatch.setattr(jobs, "send_mails", lambda: None)
    class Stop(Exception):
        pass
    rounds = []
    def wait(_):
        rounds.append(1)
        if len(rounds) == 3:
            raise Stop
    monkeypatch.setattr(jobs.wake, "wait", wait)
    db.put("last_auto_backup", "")
    with pytest.raises(Stop):
        jobs.loop()
    m = db.all("SELECT * FROM outbox")
    assert [x["rcpt"] for x in m] == ["admin@example.org"] and "fehlgeschlagen" in m[0]["subject"] and "OSError" in db.get("backup_error")


def test_user_colors_and_event_owner():
    a = user()
    b, day = user("zwei@example.org", "user"), monday()
    mail_setup()
    us = a.api("GET", "admin/users")["users"]
    assert len({u["color"] for u in us}) == 2 and all(u["color"].startswith("#") for u in us)
    r = a.api("PUT", "admin/users/2", {"name": "Zoe Zwei", "color": "#ABCDEF"})
    assert r["me"]["id"] == 1
    for bad in ("red", "#12345", None, "#12345g", "#abcdef;x"):
        a.api("PUT", "admin/users/2", {"name": "Z", "color": bad}, code=400)
    b.api("PUT", "admin/users/2", {"name": "Z", "color": "#000000"}, code=403)
    b.api("POST", "events", ev(day))
    for _ in range(2):
        C().api("POST", "public/requests", req(day))
    a.api("POST", "requests/1/confirm", {})
    C().api("POST", "decision/confirm", {"token": tokens()["extra@example.org"][0].removesuffix(".ablehnen"), "force": True})
    cal = lambda: a.api("GET", f"calendar?month={day:%Y-%m}")
    assert {(e["title"], e["by_user"], e["by_name"]) for e in cal()["events"]} == {
        ("Geheim", 2, ""), ("Max Muster", 1, ""), ("Max Muster", None, "extra@example.org")}
    assert next(u for u in cal()["users"] if u["id"] == 2) == {"id": 2, "name": "Zoe Zwei", "color": "#abcdef", "role": "user"}
    a.api("PUT", "events/1", ev(day, title="Neu"))  # Ändern wechselt die zuständige Person nicht
    assert db.one("SELECT by_user FROM events WHERE id=1")["by_user"] == 2
    a.api("DELETE", "admin/users/2")
    assert db.one("SELECT by_user FROM events WHERE id=1")["by_user"] is None
    assert not any(x in str(C().api("GET", f"public/month?stand=1&month={day:%Y-%m}")) for x in ("Zoe", "away", "by_"))


def test_absence():
    a = user()
    b, day = user("zwei@example.org", "user"), monday()
    put = lambda c, code=200, **kw: c.api("PUT", "absence", {"date": str(day), "on": True} | kw, code=code)
    away = lambda: b.api("GET", f"calendar?month={day:%Y-%m}")["away"]
    C().api("PUT", "absence", {"date": str(day), "on": True}, code=401)
    put(b)
    put(b)
    assert away() == [{"user": 2, "first": str(day), "last": str(day)}] and pub(day) == "free"
    put(b, 403, user=1)
    put(a, 404, user=99)
    put(a, 400, on="ja")
    put(a, 400, until=str(day - dt.timedelta(days=1)))
    put(a, 400, until=str(day + dt.timedelta(days=400)))
    put(a, user=2, until=str(day + dt.timedelta(days=3)))
    assert len(db.all("SELECT * FROM absences")) == 4
    put(b, on=False)
    assert away()[0]["first"] == str(day + dt.timedelta(days=1)) and len(db.all("SELECT * FROM absences")) == 3
    put(a, on=True)
    put(b, date=str(day + dt.timedelta(days=6)))
    b.api("PUT", "absence", {"date": str(day + dt.timedelta(days=2)), "on": False, "whole": True})  # nur der Zeitraum um diesen Tag
    assert {(r["user"], r["first"]) for r in web.absence_runs()} == {(1, str(day)), (2, str(day + dt.timedelta(days=6)))}
    long = [day + dt.timedelta(days=i) for i in range(500)]  # länger als ein Eintrag erlaubt
    db.run("DELETE FROM absences WHERE user_id=2")
    put(b, until=str(long[300]))
    put(b, date=str(long[301]), until=str(long[499]))
    assert away()[-1] == {"user": 2, "first": str(day), "last": str(long[499])}
    put(b, on=False, whole=True)
    assert [r["user"] for r in web.absence_runs()] == [1]
    put(b)
    a.api("DELETE", "admin/users/2")
    assert not db.all("SELECT * FROM absences WHERE user_id=2")


def test_guest_booking_switch():
    a, day = user(), monday()
    mail_setup()
    C().api("POST", "public/requests", req(day))
    tok = tokens()["admin@example.org"][0]
    C().api("PUT", "admin/guest-booking", {"on": False}, code=401)
    a.api("PUT", "admin/guest-booking", {"on": False})
    assert a.api("GET", "me")["me"]["open_requests"] == 1  # damit bleibt „Anfragen“ im Menü
    cfg = C().api("GET", "public/config")
    assert cfg["guests"] is False and cfg["stands"] == [] and cfg["hours"] == []
    C().api("GET", "public/month?stand=1", code=403)
    C().api("GET", "public/month?stand=all", code=403)
    C().api("POST", "public/requests", req(day), code=403)
    C().api("POST", "decision/confirm", {"token": tok})  # laufende Anfragen lassen sich weiter bearbeiten
    assert a.api("GET", "me")["me"]["open_requests"] == 0
    assert a.api("GET", f"calendar?month={day:%Y-%m}")["events"]
    a.api("PUT", "admin/guest-booking", {"on": True})
    assert pub(day) == "partial"


def test_own_events_switch():
    a, b, day = user(), user("zwei@example.org", "user"), monday()
    a.api("POST", "events", ev(day, title="Alt"))
    b.api("PUT", "admin/own-events", {"on": False}, code=403)
    assert b.api("GET", f"calendar?month={day:%Y-%m}")["own_events"] is True
    a.api("PUT", "admin/own-events", {"on": False})
    assert b.api("GET", f"calendar?month={day:%Y-%m}")["own_events"] is False and b.api("GET", "devices")["own_events"] is False
    for u in (a, b):
        u.api("POST", "events", ev(day), code=403)
        u.api("POST", "stands/1/ics", {}, code=403)
    b.api("PUT", "events/1", ev(day, title="Geändert"))  # Vorhandenes bleibt änderbar
    assert [e["title"] for e in db.all("SELECT title FROM events")] == ["Geändert"]
    b.api("DELETE", "events/1")
    a.api("PUT", "admin/own-events", {"on": True})
    b.api("POST", "events", ev(day))


def test_migration_removes_views():
    a = user()
    before = [r["name"] for r in db.all("PRAGMA table_info(users)")]
    db.put("views", ["week"])
    for col in ("view_pc", "view_phone"):
        db.run(f"ALTER TABLE users ADD COLUMN {col} TEXT NOT NULL DEFAULT 'month'")
    db.run("ALTER TABLE users DROP COLUMN assign_mail")
    db.run("DROP TABLE training_off")
    db.run("PRAGMA user_version=13")
    db.close()
    assert [r["name"] for r in db.all("PRAGMA table_info(users)")] == before
    assert not db.one("SELECT 1 FROM settings WHERE key='views'") and a.api("GET", "calendar?month=2027-02")


def test_calendar_weeks_switch():
    a = user()
    b = user("zwei@example.org", "user")
    assert C().api("GET", "public/config")["weeks"] is False
    b.api("PUT", "admin/weeks", {"on": True}, code=403)
    a.api("PUT", "admin/weeks", {"on": True})
    assert C().api("GET", "public/config")["weeks"] is True


def test_nobody_available():
    a = user()
    b, day = user("zwei@example.org", "user"), monday()
    x = {"date": str(day), "on": True}
    a.api("PUT", "absence", x)
    assert pub(day) == "free"
    C().api("POST", "public/requests", req(day))
    b.api("PUT", "absence", x)
    assert "keine Zeit" in a.api("POST", "requests/1/confirm", {}, code=409)["error"]
    a.api("POST", "requests/1/reject", {})
    assert pub(day) == "full" and pub(day + dt.timedelta(days=1)) == "free"
    C().api("POST", "public/requests", req(day), code=409)
    info = a.api("GET", f"calendar?month={day:%Y-%m}")["days"]["1"][str(day)]
    assert info["nobody"] and info["auto"] == "full" and info["real"] == 0
    st = lambda s: a.api("PUT", "day", {"date": str(day), "status": s, "stands": [1]})
    st("partial")
    assert pub(day) == "full"
    st("free")  # von Hand auf Frei gilt
    assert pub(day) == "free"
    st("closed")
    assert pub(day) == "closed"
    st(None)
    b.api("PUT", "absence", x | {"on": False})
    assert pub(day) == "free"


def test_absence_only_on_open_days():
    a, day = user(), monday()
    db.put("hours", [h | {"open": i in (4, 5)} for i, h in enumerate(db.get("hours"))])
    put = lambda code=200, **kw: a.api("PUT", "absence", {"on": True} | kw, code=code)
    fri = day + dt.timedelta(days=4)
    put(400, date=str(day))
    put(400, date=str(day), until=str(day + dt.timedelta(days=3)))
    assert put(date=str(day), until=str(day + dt.timedelta(days=13)))["count"] == 4
    assert len(web.absence_runs()) == 1  # der Zeitraum bleibt zusammen
    put(date=str(fri), on=False, whole=True)
    assert not web.absence_runs()


def test_day_notes():
    a = user()
    b, day = user("zwei@example.org", "user"), monday()
    put = lambda c, note, code=200, **kw: c.api("PUT", "note", {"date": str(day), "stand": 1, "note": note} | kw, code=code)
    C().api("PUT", "note", {}, code=401)
    assert put(a, "Schlüssel\nim Büro", old="")["note"]["by_name"] == "A"
    r = put(b, "Anderes", old="")
    assert r["merged"] and r["note"]["note"] == "Schlüssel\nim Büro\nAnderes"
    assert put(b, "Neu", old=r["note"]["note"])["note"]["note"] == "Neu"
    notes = a.api("GET", f"calendar?month={day:%Y-%m}")["notes"]
    assert [n["note"] for n in notes] == ["Neu"]
    put(a, "x" * 10001, code=400)
    put(a, "x", code=404, stand=9)
    assert "Neu" not in str(C().api("GET", f"public/month?stand=1&month={day:%Y-%m}"))
    assert put(a, "", old="Neu")["note"] is None


def test_event_links_to_request():
    a, day = user(), monday()
    a.api("POST", "events", ev(day))
    C().api("POST", "public/requests", req(day))
    a.api("POST", "requests/1/confirm", {"force": True})
    get = lambda: {e["title"]: e for e in a.api("GET", f"calendar?month={day:%Y-%m}")["events"]}
    e = get()["Max Muster"]
    assert e["request"] == 1 and e["note"] == "4 Personen" and get()["Geheim"]["request"] is None
    a.api("PUT", f"events/{e['id']}", {"stand": 1, "title": "Max Muster", "note": "Neu", "persons": 4, "start": e["start"], "end": e["end"]})
    assert get()["Max Muster"]["note"] == "Neu" and "#anfragen/1" in db.one("SELECT ical FROM events WHERE external=1")["ical"].replace("\r\n ", "")
    db.run("UPDATE requests SET event_uid=''")  # ältere Anfragen werden über Stand, Tag und Name zugeordnet
    assert get()["Max Muster"]["request"] == 1
    a.api("DELETE", "requests/1")
    assert get()["Max Muster"]["request"] is None


def test_free_offers_to_drop_notes():
    a, day = user(), monday()
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "A", "active": True}, {"name": "B", "active": True}]})
    a.api("PUT", "note", {"date": str(day), "stand": 1, "note": "Alt"})
    st = lambda s, ids=(1,), **kw: a.api("PUT", "day", {"date": str(day), "status": s, "stands": list(ids)} | kw)["notes"]
    assert st("full") == [] and st("partial") == [] and st("closed") == []
    assert st(None) == st("free") == st("free", (1, 2)) == [{"stand_id": 1, "date": str(day), "note": "Alt"}]
    assert st("free", (2,)) == []
    a.api("POST", "events", ev(day))
    assert st(None) == []  # nicht frei, weil es einen Termin gibt
    assert a.api("PUT", "note", {"date": str(day), "stand": 1, "note": "", "old": "Anders"})["note"]["note"] == "Alt"
    assert a.api("PUT", "note", {"date": str(day), "stand": 1, "note": "", "old": "Alt"})["note"] is None


def test_manual_status_and_event_owner():
    a = user()
    b, day = user("zwei@example.org", "user"), monday()
    info = lambda: a.api("GET", f"calendar?month={day:%Y-%m}")["days"]["1"][str(day)]
    st = lambda c, s, **kw: c.api("PUT", "day", {"date": str(day), "status": s, "stands": [1]} | kw)
    st(b, "partial", persons=3)
    assert (info()["by"], info()["extra"]) == (2, 3)
    st(a, "partial")
    assert (info()["by"], info()["extra"]) == (1, 3)
    st(b, None)
    assert info()["by"] is None and info()["manual"] is None
    st(b, "full")
    a.api("POST", "events", ev(day))
    own = lambda: db.one("SELECT by_user, resp FROM events WHERE id=1")
    assert own() == {"by_user": 1, "resp": 1}
    a.api("PUT", "events/1", ev(day, resp=2))
    a.api("PUT", "events/1", ev(day))  # ohne Angabe unverändert
    assert own() == {"by_user": 1, "resp": 2}
    a.api("PUT", "events/1", ev(day, resp=None))
    assert own()["resp"] is None
    b.api("PUT", "events/1/resp", {"resp": 2})
    assert own()["resp"] == 2
    for bad in (99, "1", True):
        a.api("PUT", "events/1/resp", {"resp": bad}, code=404)
        a.api("PUT", "events/1", ev(day, resp=bad), code=404)
        a.api("POST", "events", ev(day, "15:00", "16:00", resp=bad), code=404)
    C().api("PUT", "events/1/resp", {"resp": 1}, code=401)
    a.api("DELETE", "admin/users/2")
    assert info()["by"] is None and info()["manual"] == "full" and own()["resp"] is None


def test_responsible_without_time():
    a = user()
    user("zwei@example.org", "user")
    day = monday()
    later = day + dt.timedelta(days=7)
    a.api("PUT", "absence", {"date": str(later), "on": True, "user": 2})
    a.api("POST", "events", ev(day, resp=2))
    r = a.api("PUT", "events/1", ev(later, resp=2), code=409)
    assert "keine Zeit" in r["error"] and r["conflicts"] == []
    a.api("PUT", "events/1", ev(later, resp=1))
    a.api("PUT", "events/1/resp", {"resp": 2}, code=409)
    a.api("PUT", "events/1/resp", {"resp": 2, "force": True})
    a.api("PUT", "events/1", ev(later, title="Nur der Titel"))  # keine erneute Rückfrage
    r = a.api("POST", "events", ev(day, repeat=1, until=str(later), resp=2), code=409)  # beides in einem Hinweis
    assert "keine Zeit" in r["error"] or r["conflicts"]
    r = a.api("POST", "events", ev(later, resp=2), code=409)
    assert "schon belegt" in r["error"] and "keine Zeit" in r["error"] and len(r["conflicts"]) == 1
    a.api("POST", "events", ev(day, repeat=1, until=str(later), resp=2, force=True))
    assert db.one("SELECT resp FROM events WHERE recurring=1")["resp"] == 2


def test_reminders(monkeypatch):
    a = user()
    b, day = user("zwei@example.org", "user"), monday()
    at = lambda d, hour=8: monkeypatch.setattr(events, "now", lambda: dt.datetime.combine(d, dt.time(hour)))
    def run():
        jobs.reminders()
        out = {m["rcpt"]: m["subject"] + "\n" + m["body"] for m in db.all("SELECT * FROM outbox ORDER BY id")}
        db.run("DELETE FROM outbox")
        return out
    before = lambda n: day - dt.timedelta(days=n)
    assert a.api("GET", "me")["me"]["remind"] == [1]
    for bad in (None, [0], [8], ["1"], [True], 1):
        b.api("PUT", "me/remind", {"days": bad}, code=400)
    b.api("PUT", "me/remind", {"days": [7, 1, 7]})
    assert b.api("GET", "me")["me"]["remind"] == [1, 7]
    a.api("POST", "events", ev(day, title="Training", note="Schlüssel holen", persons=5, resp=2))
    a.api("POST", "events", ev(day, "13:00", "14:00", title="Zeile\nzwei", resp=1))
    a.api("POST", "events", ev(day, "15:00", "16:00", title="Verwaist", resp=None))
    at(before(7))
    assert run() == {} and db.get("last_reminder") is None  # ohne E-Mail-Versand ist nichts erledigt
    mail_setup()
    C().api("POST", "public/requests", req(day))
    a.api("POST", "requests/1/confirm", {"force": True})
    db.run("DELETE FROM outbox")
    at(before(8), 9)
    assert run() == {}
    at(before(7), 6)
    assert run() == {}
    at(before(7), 7)
    m = run()
    assert set(m) == {"zwei@example.org", "admin@example.org", "extra@example.org"}
    assert all(x in m["zwei@example.org"] for x in ("Training", "Schlüssel holen", "5 Personen", "10:00 bis 12:00 Uhr", "In 7 Tagen"))
    assert "Verwaist" not in m["zwei@example.org"] and "Niemand verantwortlich" in m["extra@example.org"] and "Training" not in m["extra@example.org"]
    assert run() == {}
    at(before(6))
    assert run() == {}
    at(before(1))
    m = run()
    assert set(m) == {"zwei@example.org", "admin@example.org"} and "Morgen" in m["zwei@example.org"]
    text = m["admin@example.org"]  # zwei Termine in einer E-Mail, der Gast ohne Namen
    assert "2 Termine" in text and "Anmeldung eines Gastes" in text and not any(x in text for x in ("Muster", "max@", "5550142", "#anfragen"))
    a.api("PUT", "events/1", ev(day, title="Training", resp=1))  # neue Person wird am Tag selbst noch erinnert
    a.api("PUT", "me/remind", {"days": []})
    at(day)
    assert run() == {}
    a.api("PUT", "me/remind", {"days": [3]})
    db.put("last_reminder", "")
    assert "Heute" in run()["admin@example.org"]


def test_duty_per_stand(monkeypatch):
    a = user()
    b, day = user("zwei@example.org", "user"), monday()
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "A", "active": True, "capacity": 6}, {"name": "B", "active": True}]})
    put = lambda c, uid, ids=(1,), code=200, on=day: c.api("PUT", "duty", {"date": str(on), "stands": list(ids), "user": uid}, code=code)
    duty = lambda: {(x["stand_id"], x["user_id"]) for x in a.api("GET", f"calendar?month={day:%Y-%m}")["duty"]}
    put(C(), 2, code=401)
    put(a, 9, code=404)
    put(a, True, code=404)
    put(a, 1, (1, 2))
    put(b, 2)
    assert duty() == {(1, 2), (2, 1)}
    put(a, None, (2,))
    assert duty() == {(1, 2)} and "duty" not in C().api("GET", f"public/month?stand=1&month={day:%Y-%m}")
    # Anfragen und Termine ohne eigene Angabe gehören zur Person des Standes
    mail_setup()
    C().api("POST", "public/requests", req(day))
    a.api("POST", "requests/1/confirm", {})
    assert db.one("SELECT by_user, resp FROM events") == {"by_user": 1, "resp": None}
    a.api("POST", "events", ev(day, title="Eigener", resp=1))
    a.api("PUT", "note", {"date": str(day), "stand": 1, "note": "Schlüssel"})
    def run(back):
        db.run("DELETE FROM outbox")
        db.put("last_reminder", "")
        monkeypatch.setattr(events, "now", lambda: dt.datetime.combine(day - dt.timedelta(days=back), dt.time(8)))
        jobs.reminders()
        return {m["rcpt"]: m["body"] for m in db.all("SELECT * FROM outbox")}
    assert run(7) == {}  # nicht verwaist
    m = run(1)
    assert set(m) == {"admin@example.org", "zwei@example.org"} and "Eigener" in m["admin@example.org"] and "für den Stand" not in m["admin@example.org"]
    assert all(x in m["zwei@example.org"] for x in ("verantwortlich für den Stand", "4 von 6", "Schlüssel", "Anmeldung eines Gastes")) and "Muster" not in m["zwei@example.org"]
    assert run(1) == {}
    put(a, 1)  # neue Person bekommt ihre eigene Erinnerung
    assert "für den Stand" in run(1)["admin@example.org"]
    put(a, 1)
    a.api("PUT", "day", {"date": str(day), "status": "closed", "stands": [1]})
    assert run(1) == {}
    hours = [dict(h) for h in db.get("hours")]
    hours[day.weekday()]["off"] = [1]
    db.put("hours", hours)
    put(a, 1, code=400)
    assert duty() == set()  # nicht freigegeben, der Eintrag ruht
    db.run("DELETE FROM users WHERE id=1")
    assert not db.all("SELECT * FROM day_resp")


def test_reminder_series_and_migration(monkeypatch):
    a, day = user(), monday()
    mail_setup()
    a.api("POST", "events", ev(day, repeat=1, until=str(day + dt.timedelta(days=14))))
    for n in range(3):
        for back, count in ((2, 0), (1, 1)):
            now = dt.datetime.combine(day + dt.timedelta(days=7 * n - back), dt.time(8))
            monkeypatch.setattr(events, "now", lambda now=now: now)
            jobs.reminders()
            assert db.one("SELECT count(*) n FROM outbox")["n"] == count
            db.run("DELETE FROM outbox")
    # Version 10 kannte nur die Person, die den Termin eingetragen hat
    db.run("DROP TABLE reminded")
    db.run("DROP TABLE training_off")
    db.run("DROP TABLE day_resp")
    db.run("ALTER TABLE events DROP COLUMN resp")
    db.run("ALTER TABLE users DROP COLUMN remind")
    db.run("ALTER TABLE users DROP COLUMN assign_mail")
    db.run("PRAGMA user_version=10")
    db.close()
    assert db.one("SELECT resp FROM events")["resp"] == 1 and db.one("SELECT remind FROM users")["remind"] == "[1]"


def test_only_released_stands():
    a, day = user(), monday()
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "A", "active": True, "capacity": 6}, {"name": "B", "active": True, "capacity": 6}]})
    st = lambda s, ids, code=200, **kw: a.api("PUT", "day", {"date": str(day), "status": s, "stands": ids} | kw, code=code)
    note = lambda n, sid=2, code=200, **kw: a.api("PUT", "note", {"date": str(day), "stand": sid, "note": n} | kw, code=code)
    st("partial", [2], persons=3)
    note("Alt")
    full = db.get("hours")
    db.put("hours", [h | {"off": [2]} if i == 0 else h | {"open": i != 2} for i, h in enumerate(full)])
    info = lambda: a.api("GET", f"calendar?month={day:%Y-%m}")["days"]["2"][str(day)]
    assert (info()["status"], info()["manual"], info()["used"], info()["by"]) == ("closed", None, 0, None) and pub(day, 2) == "closed"
    st("free", [2], 400)
    st("free", [1, 2])
    assert pub(day) == "free" and pub(day, 2) == "closed"
    C().api("POST", "public/requests", req(day, stand=2), code=409)
    note("Geändert", old="Alt")  # vorhandene bleiben änderbar
    note("", old="Geändert")
    note("Neu", code=400)
    a.api("POST", "events", ev(day, stand=2, persons=2))  # der Termindialog darf auch gesperrte Stände belegen
    assert info()["status"] == "closed" and info()["events"] == 1
    db.put("hours", full)
    assert info()["manual"] == "partial" and info()["used"] == 5


def second(name="Mia"):
    b = user("mia@example.org", "user")
    db.run("UPDATE users SET name=? WHERE email='mia@example.org'", name)
    return b, db.one("SELECT id FROM users WHERE email='mia@example.org'")["id"]


def test_duties_mine_open_and_take():
    a, day = user(), monday()
    b, mia = second()
    d = b.api("GET", "duties")
    assert d["mine"] == [] and len(d["open"]) in (55, 56) and {x["event"] for x in d["open"]} == {None}
    free = lambda c: [x for x in c.api("GET", "duties")["open"] if x["date"] == str(day)]
    eid = a.api("POST", "events", ev(day, resp=None))["id"]
    assert [[e["title"] for e in x["events"]] for x in free(b)] == [["Geheim"]]  # gehört zum offenen Stand, keine zweite Zeile
    b.api("POST", "duties/take", {"stand": 1, "date": str(day)})
    assert free(b) == [] and [(x["date"], x["event"], len(x["events"])) for x in b.api("GET", "duties")["mine"]] == [(str(day), None, 1)]
    assert "Mia" in a.api("POST", "duties/take", {"stand": 1, "date": str(day)}, 409)["error"]
    assert "conflicts" not in a.api("POST", "duties/take", {"event": eid}, 409)
    assert db.all("SELECT user_id FROM day_resp") == [{"user_id": mia}]
    # An geschlossenen Tagen erscheint nur der Termin ohne verantwortliche Person, eine Serie nur einmal.
    a.api("PUT", "duty", {"date": str(day), "stands": [1], "user": None})
    a.api("POST", "closures", {"first": str(day), "last": str(day + dt.timedelta(days=30)), "title": "Ferien", "public": False, "stands": None})
    sid = a.api("POST", "events", ev(day, "14:00", "15:00", resp=None, title="Serie", repeat=1, until=str(day + dt.timedelta(days=14)), force=True))["id"]
    assert [(x["title"], x["recurring"]) for x in b.api("GET", "duties")["open"] if x["event"]] == [("Geheim", False), ("Serie", True)]
    db.run("INSERT INTO absences VALUES(?,?)", mia, str(day + dt.timedelta(days=7)))
    assert "keine Zeit" in b.api("POST", "duties/take", {"event": sid}, 409)["error"]
    b.api("POST", "duties/take", {"event": sid, "force": True})
    assert [x["title"] for x in b.api("GET", "duties")["mine"]] == ["Serie"] * 3
    C().api("GET", "duties", code=401)
    b.api("POST", "duties/take", {"stand": 1, "date": "x"}, 400)
    b.api("POST", "duties/take", {"event": True}, 400)


def test_duty_far_ahead_and_past():
    a, far = user(), events.now().date() + dt.timedelta(days=700)
    for d in (far, events.now().date() - dt.timedelta(days=3)):
        a.api("PUT", "duty", {"date": str(d), "stands": [1], "user": 1})
    assert [x["date"] for x in a.api("GET", "duties")["mine"]] == [str(far)]


def test_assignment_mail():
    a, day = user(), monday()
    b, mia = second()
    db.run("UPDATE users SET name='Paula' WHERE id=1")
    mails = lambda: [db.one("SELECT 1"), db.all("SELECT rcpt, subject, body FROM outbox"), db.run("DELETE FROM outbox")][1]
    a.api("PUT", "duty", {"date": str(day), "stands": [1], "user": mia})
    assert mails() == []  # ohne Mailserver
    mail_setup()
    a.api("PUT", "duty", {"date": str(day), "stands": [1], "user": mia})
    assert mails() == []  # unverändert
    db.run("INSERT INTO stands(name, position) VALUES('Stand 2', 2)")
    a.api("PUT", "duty", {"date": str(day), "stands": [1, 2], "user": None})
    a.api("PUT", "duty", {"date": str(day), "stands": [1, 2], "user": mia})
    m, = mails()
    assert m["rcpt"] == "mia@example.org" and "Paula hat dich" in m["body"] and f"{day:%d.%m.%Y}" in m["body"]
    assert "Stand 1\nStand 2" in m["body"] and "09:00 bis 19:00" in m["body"]
    eid = a.api("POST", "events", ev(day, resp=mia))["id"]
    m, = mails()
    assert "Geheim" in m["body"] and "10:00 bis 12:00" in m["body"]
    a.api("PUT", f"events/{eid}", ev(day, "10:00", "13:00", resp=mia))
    assert mails() == []
    a.api("PUT", f"events/{eid}", ev(day, "10:00", "13:00", resp=1))
    assert mails() == []  # sich selbst eingetragen
    a.api("PUT", f"events/{eid}/resp", {"resp": mia})
    assert len(mails()) == 1
    a.api("POST", "events", ev(day, "14:00", "15:00", resp=mia, repeat=1, until=str(day + dt.timedelta(days=28))))
    m, = mails()
    assert "ganze Serie" in m["body"]
    b.api("PUT", "me/assign-mail", {"on": False})
    assert b.api("GET", "me")["me"]["assign_mail"] is False
    a.api("POST", "events", ev(day, "16:00", "17:00", resp=mia))
    past = events.now().date() - dt.timedelta(days=5)
    b.api("PUT", "me/assign-mail", {"on": True})
    a.api("POST", "events", ev(past, resp=mia))
    a.api("PUT", "duty", {"date": str(past), "stands": [1], "user": mia})
    assert mails() == []


def test_holidays():
    from standkalender import holidays
    assert [str(holidays.easter(y)) for y in (2024, 2025, 2026, 2027, 2038)] == ["2024-03-31", "2025-04-20", "2026-04-05", "2027-03-28", "2038-04-25"]
    assert holidays.year("SN", 2026)[dt.date(2026, 11, 18)] == "Buß- und Bettag" and holidays.year("NW", 2027)[dt.date(2027, 5, 27)] == "Fronleichnam"
    assert len(holidays.year("NW", 2027)) == 11 and holidays.year("HE", 2008)[dt.date(2008, 5, 1)] == "Tag der Arbeit, Christi Himmelfahrt"
    a = user()
    b, _ = second()
    y = events.now().year + (events.now().month > 11)
    xmas = f"{y}-12-25"
    get = lambda c, url: c.api("GET", url + f"month={y}-12")
    assert get(a, "calendar?")["holidays"] == {} and get(C(), "public/month?stand=1&")["holidays"] == {}
    b.api("PUT", "admin/holidays", {"state": "NW", "close": True}, 403)
    a.api("PUT", "admin/holidays", {"state": "XX", "close": True}, 400)
    a.api("PUT", "admin/holidays", {"state": "NW", "close": False})
    assert get(a, "calendar?")["holidays"][xmas] == "1. Weihnachtstag" and pub(xmas) == "free"
    assert set(get(C(), "public/month?stand=1&")["holidays"]) == {xmas, f"{y}-12-26"}
    a.api("PUT", "admin/holidays", {"state": "NW", "close": True})
    x = get(a, "calendar?")["days"]["1"][xmas]
    assert pub(xmas) == "closed" and (x["closure"], x["holiday"]) == ("1. Weihnachtstag", True)
    assert xmas not in get(C(), "public/month?stand=1&")["vacation"]
    C().api("POST", "public/requests", req(xmas), 409)
    a.api("PUT", "day", {"date": xmas, "stands": [1], "status": "free"})
    assert pub(xmas) == "free"
    mark = {"shape": "circle", "color": "#AA0000", "size": 120}
    a.api("PUT", "admin/holidays", {"state": "NW", "close": True, "mark": mark})
    for bad in ({"shape": "x"}, {"color": "red;"}, {"size": 500}, {"size": "100"}):
        a.api("PUT", "admin/holidays", {"state": "NW", "close": True, "mark": mark | bad}, 400)
    a.api("PUT", "admin/holidays", {"state": "NW", "close": True, "mark": []}, 400)
    a.api("PUT", "admin/holidays", {"state": "NW", "close": True})  # ohne Angabe bleibt das Zeichen
    assert C().api("GET", "public/config")["holiday_mark"] == mark | {"color": "#aa0000"}
    a.api("PUT", "admin/holidays", {"state": "", "close": True})
    assert db.get("holiday_close") is False


def test_reset_calendar(monkeypatch):
    a, day = user(), monday()
    b, mia = second()
    mail_setup()
    C().api("POST", "public/requests", req(day))
    a.api("POST", "events", ev(day, resp=mia))
    a.api("PUT", "day", {"date": str(day), "stands": [1], "status": "full"})
    a.api("PUT", "note", {"date": str(day), "stand": 1, "note": "Schlüssel", "old": ""})
    a.api("PUT", "duty", {"date": str(day), "stands": [1], "user": 1})
    a.api("PUT", "training-off", {"date": str(day), "kind": "youth", "stands": [1], "on": False})
    a.api("PUT", "absence", {"date": str(day), "on": True})
    a.api("POST", "closures", {"first": str(day), "last": str(day), "title": "Ferien", "public": False, "stands": None})
    tables = list(web.RESET)
    full = lambda: [db.one(f"SELECT count(*) n FROM {t}")["n"] for t in tables]
    assert full() == [1] * len(tables) == [x["count"] for x in a.api("GET", "admin/reset")["counts"]]
    b.api("GET", "admin/reset", code=403)
    b.api("POST", "admin/reset", {"password": PW}, 403)
    a.api("POST", "admin/reset", {"password": "falsch"}, 400)
    with monkeypatch.context() as m:
        m.setattr(backup, "create", lambda tag="": (_ for _ in ()).throw(OSError("voll")))
        assert "nichts gelöscht" in a.api("POST", "admin/reset", {"password": PW}, 500)["error"]
    assert full() == [1] * len(tables)
    secret = pyotp.random_base32()
    db.run("UPDATE users SET totp_on=1, totp_secret=? WHERE id=1", secret)
    a.api("POST", "admin/reset", {"password": PW}, 400)
    a.api("POST", "admin/reset", {"password": PW, "code": "000000"}, 400)
    assert full() == [1] * len(tables)
    name = a.api("POST", "admin/reset", {"password": PW, "code": pyotp.TOTP(secret).now()})["backup"]
    assert full() == [0] * len(tables) and not db.all("SELECT * FROM outbox")
    assert db.one("SELECT count(*) n FROM users")["n"] == 2 and db.one("SELECT count(*) n FROM stands")["n"] == 1 and db.get("notify")
    assert name.endswith("-reset.skb") and backup.listing()[0]["name"] == name
    backup.restore(backup.file(name).read_bytes())
    assert full() == [1] * len(tables)


def test_app_manifest_and_icon():
    import base64
    from PIL import Image
    a, c = user(), C()
    m = c.open("/manifest.webmanifest")
    assert m.mimetype == "application/manifest+json" and m.json["start_url"] == "/intern" and m.json["display"] == "standalone"
    look = lambda url: Image.open(io.BytesIO(c.open(url).data))
    for i in m.json["icons"] + [{"src": "/app-icon/180.png", "sizes": "180x180"}]:
        assert "%dx%d" % look(i["src"]).size == i["sizes"]
    buf = io.BytesIO()
    Image.new("RGBA", (200, 50), (255, 0, 0, 255)).save(buf, "PNG")
    r = a.open("/api/admin/logo/light", method="PUT", data=buf.getvalue(), headers={"X-Standkalender": "1"})
    assert r.status_code == 200 and c.open("/manifest.webmanifest").json["icons"][0]["src"] != m.json["icons"][0]["src"]
    img = look("/app-icon/180.png")
    assert db.DEFAULTS["logos"] == {}
    assert img.mode == "RGB" and img.getpixel((90, 90)) == (255, 0, 0) and img.getpixel((90, 10)) == (255, 255, 255)
    db.put("logo_light", {"type": "image/png", "data": base64.b64encode(b"\x89PNG\r\n\x1a\nkaputt").decode()})
    web.icon_png.cache_clear()
    assert look("/app-icon/192.png").size == (192, 192) and c.open("/app-icon/99.png").status_code == 404


def test_viewer():
    a, day = user(), monday()
    b, c = user("b@example.org", "user"), user("v@example.org", "user")
    x = {"date": str(day), "on": True}
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "Stand 1", "active": True, "capacity": 6}]})
    a.api("POST", "events", ev(day, title="Training", resp=3, note="Schlüssel", persons=4))
    a.api("PUT", "duty", {"date": str(day), "user": 3, "stands": [1]})
    a.api("PUT", "note", {"stand": 1, "date": str(day), "note": "Geheim"})
    later = day + dt.timedelta(days=1)
    a.api("POST", "closures", {"first": str(later), "last": str(later), "title": "Umbau", "public": False, "stands": None})
    c.api("PUT", "absence", x)
    edit = {"name": "V", "color": "#112233"}
    a.api("PUT", "admin/users/3", edit | {"role": "chef"}, 400)
    a.api("PUT", "admin/users/1", edit | {"role": "viewer"}, 400)  # nicht das eigene Konto
    b.api("PUT", "admin/users/3", edit | {"role": "viewer"}, 403)
    a.api("PUT", "admin/users/3", edit | {"role": "viewer"})
    assert db.one("SELECT resp FROM events")["resp"] is None and not db.all("SELECT * FROM day_resp") and not db.all("SELECT * FROM absences")
    C().api("POST", "public/requests", req(day))
    a.api("PUT", "duty", {"date": str(day), "user": 1, "stands": [1]})
    # Belegung, Termine und Verantwortliche, aber keine Notizen, Anfragen, Abwesenheiten und Kontaktdaten
    cal = c.api("GET", f"calendar?month={day:%Y-%m}")
    info = cal["days"]["1"][str(day)]
    assert (info["status"], info["used"], info["cap"]) == ("partial", 4, 6)
    assert not any(cal[k] for k in ("away", "notes", "requests", "open_requests"))
    e = cal["events"][0]
    assert (e["title"], e["note"], e["persons"], e["by_user"]) == ("Training", "", 4, 1) and "request" not in e
    assert cal["duty"] == [{"stand_id": 1, "date": str(day), "user_id": 1}] and len(cal["users"]) == 3
    text = json.dumps([cal, c.api("GET", "me")], ensure_ascii=False)
    for word in ("Schlüssel", "Geheim", "Umbau", "@example.org", "0151"):
        assert word not in text.replace("v@example.org", "")
    # Alle anderen Adressen sind gesperrt, auch künftige.
    allowed = {"/api/me", "/api/calendar", "/api/me/password", "/api/me/totp/start", "/api/me/totp/confirm", "/api/me/totp/off"}
    seen = 0
    for r in web.app.url_map.iter_rules():
        for m in r.methods & {"GET", "POST", "PUT", "DELETE"}:
            if r.rule in allowed or not r.rule.startswith("/api/") or r.rule.startswith(("/api/public", "/api/login", "/api/logout", "/api/decision", "/api/cancel")):
                continue
            url = re.sub(r"<int:\w+>", "1", r.rule).replace("<action>", "confirm").replace("<any(light, dark):mode>", "light").replace("<name>", "x")[5:]
            c.api(m, url, None if m == "GET" else {}, 403)
            seen += 1
    assert seen > 35
    # nicht einteilbar und nicht mitgezählt, wenn alle keine Zeit haben
    a.api("PUT", "duty", {"date": str(day), "user": 3, "stands": [1]}, 400)
    a.api("POST", "events", ev(day, resp=3), 400)
    a.api("PUT", "absence", x | {"user": 3}, 400)
    a.api("PUT", "absence", x)
    b.api("PUT", "absence", x)
    assert pub(day) == "full"


def test_viewer_gets_no_mail(monkeypatch):
    user()
    user("v@example.org", "viewer")
    monkeypatch.setattr(web, "BASE_URL", "https://x.example")
    db.put("smtp", db.get("smtp") | {"host": "h", "sender": "s@example.org"})
    db.put("notify", ["admin@example.org", "v@example.org"])
    C().api("POST", "public/requests", req(monday()))
    mails = {m["rcpt"]: m["body"] for m in db.all("SELECT * FROM outbox")}
    assert "/anfrage#" in mails["admin@example.org"] and "v@example.org" not in mails
    r = db.one("SELECT * FROM requests")
    with web.app.app_context():
        token = web.decision_token(r, "v@example.org")
    C().api("POST", "decision/confirm", {"token": token}, 404)


def test_background_refresh_does_not_extend_the_session():
    a = user()
    head = {"X-Standkalender": "1"}
    url = f"/api/calendar?month={monday():%Y-%m}"
    assert "sk=" in a.get(url, headers=head).headers.get("Set-Cookie", "")
    r = a.get(url, headers=head | {"X-Background": "1"})
    assert r.status_code == 200 and "Set-Cookie" not in r.headers
    assert a.get(url, headers=head).data == a.get(url, headers=head | {"X-Background": "1"}).data


def test_status_names_and_closed_color():
    a = user()
    get = lambda: C().api("GET", "public/config")
    assert get()["labels"] == {}
    assert a.api("PUT", "admin/labels", {"labels": {"free": " Noch  Platz ", "partial": "", "full": "Ausgebucht", "closed": "Ruhetag"}})["labels"] == {"free": "Noch Platz", "closed": "Ruhetag"}
    assert get()["labels"] == {"free": "Noch Platz", "closed": "Ruhetag"}
    for bad in ("x", None, {"vacation": "x"}, {"free": 1}, {"free": "x" * 25}, {"free": "ausgebucht"}, {"free": "Zu", "closed": "zu"}):
        a.api("PUT", "admin/labels", {"labels": bad}, 400)
    user("u@example.org", "user").api("PUT", "admin/labels", {"labels": {}}, 403)
    # Der eigene Text steht auch in Hinweisen vor dem Bestätigen
    a.api("PUT", "admin/labels", {"labels": {"full": "Voll"}})
    day = monday()
    C().api("POST", "public/requests", req(day))
    a.api("PUT", "day", {"date": str(day), "status": "full", "stands": [1]})
    assert "„Voll“" in " ".join(a.api("GET", "requests")["requests"][0]["objections"])
    a.api("PUT", "admin/labels", {"labels": {}})
    assert get()["labels"] == {}
    c = {m: {"free": "#112233", "partial": "#445566", "full": "#778899", "vacation": "#aabbcc", "closed": "#123456"} for m in ("light", "dark")}
    a.api("PUT", "admin/colors", {"colors": c})
    assert get()["colors"] == c
    c["dark"]["closed"] = "red"
    a.api("PUT", "admin/colors", {"colors": c}, 400)


def test_training_days():
    a, day = user(), monday()
    db.run("INSERT INTO stands(name, active) VALUES('Zwei', 1)")
    sid, iso = db.one("SELECT max(id) i FROM stands")["i"], day.isoformat()
    plan = lambda off=(): [{"open": i == 0, "from": "17:00", "to": "20:00", "off": list(off)} for i in range(7)]
    month = lambda c, url: c.api("GET", url + f"month={iso[:7]}")
    assert C().api("GET", "public/month?stand=all")["training"] == {}
    user("u@example.org", "user").api("PUT", "admin/training", {"kind": "youth", "days": plan()}, 403)
    a.api("PUT", "admin/training", {"kind": "hours", "days": plan()}, 400)
    a.api("PUT", "admin/training", {"kind": "youth", "days": [d | {"to": "16:00"} for d in plan()]}, 400)
    a.api("PUT", "admin/training", {"kind": "training", "days": plan([1, 99])})
    a.api("PUT", "admin/training", {"kind": "youth", "days": plan()})
    got = month(a, "calendar?")["training"]
    assert got["training"][iso] == {"from": "17:00", "to": "20:00", "stands": [sid], "off": []} and sorted(got["youth"][iso]["stands"]) == [1, sid]
    assert pub(day) == "free"  # Trainingstage ändern den Status nicht
    g = month(C(), "public/month?stand=1&")
    assert g["training"]["training"] == {} and g["training_week"] == {"training": [], "youth": [{"day": 0, "from": "17:00", "to": "20:00", "stands": [1]}]}
    # Eigene Namen. Ohne Namen in der Anfrage bleibt der bisherige stehen.
    a.api("PUT", "admin/training", {"kind": "youth", "days": plan(), "name": "x" * 41}, 400)
    a.api("PUT", "admin/training", {"kind": "youth", "days": plan(), "name": " Nachwuchs "})
    a.api("PUT", "admin/training", {"kind": "youth", "days": plan()})
    assert month(C(), "public/month?stand=all&")["names"]["youth"] == month(a, "calendar?")["names"]["youth"] == "Nachwuchs"
    assert a.api("GET", "admin/stands")["names"] == a.api("GET", "admin/system")["names"] == {"training": "", "youth": "Nachwuchs"}
    # Nur was freigegeben ist, erreicht die Gäste.
    a.api("PUT", "admin/guest-training", {"kind": "youth", "on": False})
    g = month(C(), "public/month?stand=all&")
    assert set(g["training"]) == set(g["training_week"]) == set(g["names"]) == {"training"}
    a.api("PUT", "admin/guest-booking", {"on": False})
    cfg, g = C().api("GET", "public/config"), month(C(), "public/month?stand=all&")
    assert cfg["guests"] is True and cfg["booking"] is False and len(cfg["stands"]) == 2 and cfg["hours"] == []
    assert set(g["days"].values()) == {"closed"} and g["bookable"] == {} and g["training"]["training"][iso]
    C().api("POST", "public/requests", req(day), 403)
    a.api("PUT", "admin/guest-training", {"kind": "training", "on": False})
    assert C().api("GET", "public/config")["guests"] is False
    C().api("GET", "public/month?stand=all", code=403)
    assert month(a, "calendar?")["training"]["youth"][iso]  # intern immer sichtbar
    # Urlaub: Nur die übrigen Stände trainieren.
    a.api("POST", "closures", {"title": "Ferien", "first": iso, "last": iso, "stands": [sid], "public": False})
    got = month(a, "calendar?")["training"]
    assert iso not in got["training"] and got["youth"][iso]["stands"] == [1]
    # Gelöschte Stände verschwinden aus den Einstellungen.
    a.api("PUT", "admin/stands", {"stands": [{"id": sid, "name": "Zwei", "active": True}], "confirm_delete": [1]})
    assert db.get("training")[0]["off"] == []
    # Name und Zeitraum lassen sich einzeln speichern.
    hours = db.get("hours")
    a.api("PUT", "admin/booking", {"org": "Neu", "max_days": 50})
    # Name der buchbaren Wochentage: öffentlich nur, solange Gäste buchen dürfen.
    a.api("PUT", "admin/booking", {"hours_name": "x" * 41}, 400)
    a.api("PUT", "admin/booking", {"hours_name": " Anfängertraining "})
    assert a.api("GET", "admin/stands")["hours_name"] == "Anfängertraining" and C().api("GET", "public/config")["hours_name"] == ""
    a.api("PUT", "admin/guest-booking", {"on": True})
    assert C().api("GET", "public/config")["hours_name"] == "Anfängertraining"
    assert db.get("org") == "Neu" and db.get("hours") == hours


def test_outline():
    a = user()
    assert C().api("GET", "public/config")["outline"] == {"on": [], "width": 3, "vacation": 5, "hatch": [], "join": True, "phone": True, "line": 2, "gap": 7, "bar": 5, "radius": 12, "pill": 9, "split": "v"}
    good = {"on": ["youth", "free"], "width": 6, "vacation": 10, "hatch": ["training", "full"], "join": False, "phone": False, "line": 4, "gap": 14, "bar": 12, "radius": 0, "pill": 12, "split": "d"}
    user("u@example.org", "user").api("PUT", "admin/outline", good, 403)
    for bad in ({"on": ["vacation"]}, {"on": "free"}, {"on": [[]]}, {"width": 0}, {"width": 7}, {"vacation": 1}, {"vacation": 11}, {"width": "3"},
                {"hatch": ["vacation"]}, {"hatch": None}, {"hatch": ["free"]}, {"join": 1}, {"join": None}, {"phone": 1},
                {"line": 0}, {"line": 5}, {"gap": 2}, {"gap": 15}, {"gap": "7"},
                {"bar": 1}, {"bar": 13}, {"radius": -1}, {"radius": 25}, {"pill": 13}, {"pill": None}, {"split": "x"}, {"split": None}):
        a.api("PUT", "admin/outline", good | bad, 400)
    a.api("PUT", "admin/outline", good)
    assert C().api("GET", "public/config")["outline"] == {"on": ["free", "youth"], "width": 6, "vacation": 10, "hatch": ["full", "training"], "join": False, "phone": False, "line": 4, "gap": 14, "bar": 12, "radius": 0, "pill": 12, "split": "d"}
    db.put("outline", {"on": ["free"], "width": 2, "vacation": 4})  # Stand vor 1.38, etwa aus einem alten Backup
    assert C().api("GET", "public/config")["outline"] == {"on": ["free"], "width": 2, "vacation": 4, "hatch": [], "join": True, "phone": True, "line": 2, "gap": 7, "bar": 5, "radius": 12, "pill": 9, "split": "v"}


def test_training_off():
    a, b, v, day = user(), user("b@example.org", "user"), user("v@example.org", "viewer"), monday()
    db.run("INSERT INTO stands(name, active) VALUES('Zwei', 1)")
    sid, iso, later = db.one("SELECT max(id) i FROM stands")["i"], day.isoformat(), (day + dt.timedelta(days=7)).isoformat()
    a.api("PUT", "admin/training", {"kind": "training", "days": [{"open": i == 0, "from": "17:00", "to": "20:00", "off": []} for i in range(7)]})
    a.api("PUT", "admin/training", {"kind": "youth", "days": [{"open": i == 0, "from": "16:00", "to": "18:00", "off": []} for i in range(7)]})
    got = lambda c, d=iso, kind="training", url="calendar?": (lambda x: (sorted(x["stands"]), sorted(x["off"])))(c.api("GET", url + f"month={d[:7]}")["training"][kind][d])
    off = {"date": iso, "kind": "training", "stands": [1], "on": False}
    v.api("PUT", "training-off", off, 403)
    C().api("PUT", "training-off", off, 401)
    for bad in ({"kind": "hours"}, {"on": 0}, {"stands": []}, {"date": "x"}):
        b.api("PUT", "training-off", off | bad, 400)
    b.api("PUT", "training-off", off)
    b.api("PUT", "training-off", off)  # doppelt ist erlaubt
    for c in (a, v):  # nur dieser Tag, dieser Stand und diese Art
        assert got(c) == ([sid], [1]) and got(c, later) == ([1, sid], []) and got(c, kind="youth") == ([1, sid], [])
    assert got(C(), url="public/month?stand=all&") == ([sid], [1]) and got(C(), url="public/month?stand=1&") == ([], [1])
    assert pub(day) == "free"
    a.api("PUT", "training-off", off | {"stands": [1, sid]})
    assert got(a) == ([], [1, sid])
    a.api("PUT", "training-off", off | {"stands": [1, sid], "on": True})
    assert got(a) == ([1, sid], []) and not db.all("SELECT * FROM training_off")


def test_training_off_releases_stand():
    """Der Stand ist sonst nur für das Training da. Fällt es aus, ist er an diesem Tag buchbar."""
    a, day = user(), monday()
    db.run("INSERT INTO stands(name, active) VALUES('Zwei', 1)")
    sid, iso, later = db.one("SELECT max(id) i FROM stands")["i"], day.isoformat(), (day + dt.timedelta(days=7)).isoformat()
    week = lambda on, off, **sub: [{"open": on and i == 0, "from": "14:00", "to": "18:00", "off": off} | sub for i in range(7)]
    db.put("hours", week(True, [sid]))
    for kind in ("training", "youth"):
        a.api("PUT", "admin/training", {"kind": kind, "days": week(True, [1])})
    get = lambda d=iso: (lambda x: (x["status"], x["released"]))(a.api("GET", f"calendar?month={d[:7]}")["days"][str(sid)][d])
    ask, off = req(day) | {"stand": sid}, lambda kind, on=False: a.api("PUT", "training-off", {"date": iso, "kind": kind, "stands": [sid], "on": on})
    full = {"date": iso, "stands": [sid], "status": "full"}
    off("training")
    assert get() == ("closed", False)  # das Jugendtraining findet noch statt
    C().api("POST", "public/requests", ask, 409)
    a.api("PUT", "day", full, 400)
    off("youth")
    assert get() == ("closed", False)  # nur mit grauem Haken
    a.api("PUT", "admin/booking", {"hours": week(True, [sid], sub=[sid])})
    assert get() == ("free", True) and get(later) == ("closed", False)
    assert str(sid) in C().api("GET", f"public/month?stand=all&month={iso[:7]}")["bookable"][iso]
    C().api("POST", "public/requests", ask)
    a.api("PUT", "day", full)
    assert get() == ("full", True)
    off("youth", True)
    assert get() == ("closed", False)
    off("youth")
    db.put("hours", week(False, [sid], sub=[sid]))  # Wochentag ganz ohne Buchung
    assert get() == ("closed", False)
    a.api("PUT", "admin/booking", {"hours": week(True, [1, sid], sub=[sid, 1, 99])})  # alle Stände grau, unbekannte fallen weg
    assert db.get("hours")[0]["sub"] == [1, sid] and get() == ("full", True) and pub(day) == "free"  # der Status von Hand gilt wieder, Stand 1 hat kein Training
    a.api("PUT", "admin/booking", {"hours": week(True, [1], sub=[sid])})  # angehakt geht vor
    assert "sub" not in db.get("hours")[0]
    a.api("PUT", "admin/booking", {"hours": week(True, [1, sid], sub=[1, sid])})
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "Eins", "active": True}], "confirm_delete": [sid]})
    assert db.get("hours")[0]["sub"] == db.get("hours")[0]["off"] == [1]


def test_grey_needs_training():
    """Grauer Haken ohne Training an dem Wochentag: Der Stand ist normal buchbar."""
    a, day = user(), monday()
    week = lambda on, **more: [{"open": on and i == 0, "from": "14:00", "to": "18:00", "off": []} | more for i in range(7)]
    grey = lambda: a.api("GET", "admin/stands")["hours"][0].get("sub", [])
    a.api("PUT", "admin/training", {"kind": "youth", "days": week(True)})
    a.api("PUT", "admin/booking", {"hours": week(True, off=[1], sub=[1])})
    assert grey() == [1] and pub(day) == "closed"
    for plan in (week(False), week(True, off=[1])):  # Tag abgewählt oder Stand abgewählt
        a.api("PUT", "admin/training", {"kind": "youth", "days": plan})
        assert grey() == [] and pub(day) == "free" and C().api("GET", "public/config")["hours"][0]["off"] == []
        C().api("POST", "public/requests", req(day))
    a.api("PUT", "admin/training", {"kind": "training", "days": week(True)})  # jetzt läuft dort das öffentliche Schießen
    assert grey() == [1] and pub(day) == "closed"


def test_hide_load():
    """Auslastung ausblenden: Betrachter bekommen keine Zahlen mehr, der Status bleibt."""
    a, day = user(), monday()
    v, u = user("v@example.org", "viewer"), user("u@example.org", "user")
    a.api("PUT", "admin/stands", {"stands": [{"id": 1, "name": "Stand 1", "active": True, "capacity": 4}]})
    a.api("POST", "events", ev(day, persons=4))
    info = lambda c: c.api("GET", f"calendar?month={day:%Y-%m}")["days"]["1"][str(day)]
    assert C().api("GET", "public/config")["load"] is True and info(v)["cap"] == 4
    u.api("PUT", "admin/load", {"on": False}, 403)
    a.api("PUT", "admin/load", {"on": False})
    assert C().api("GET", "public/config")["load"] is False
    assert (info(v)["status"], info(v)["cap"], info(v)["used"]) == ("full", None, 0) and info(u)["cap"] == 4 and pub(day) == "full"
    a.api("PUT", "admin/load", {"on": True})
    assert info(v)["used"] == 4
    c = {m: {k: "#112233" for k in ("free", "partial", "full", "vacation", "closed", "training", "youth", "load", "brim")} for m in ("light", "dark")}
    a.api("PUT", "admin/colors", {"colors": c})
    assert C().api("GET", "public/config")["colors"]["dark"]["brim"] == "#112233" and C().api("GET", "public/config")["version"]


def test_week_fill():
    a, good = user(), {"on": True, "light": "#AABBCC", "dark": "#112233"}
    assert C().api("GET", "public/config")["week_fill"]["on"] is False
    user("u@example.org", "user").api("PUT", "admin/week-fill", good, 403)
    for bad in ({"on": 1}, {"on": None}, {"light": "red"}, {"dark": None}, {"dark": "#1122334"}):
        a.api("PUT", "admin/week-fill", good | bad, 400)
    a.api("PUT", "admin/week-fill", good)
    assert C().api("GET", "public/config")["week_fill"] == {"on": True, "light": "#aabbcc", "dark": "#112233"}
