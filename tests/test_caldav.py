"""Prüft CalDAV mit einem echten Client gegen den laufenden Server."""
import base64
import datetime as dt
import threading

import caldav
import pytest
import waitress

from test_app import WSGI, C, ev, fresh, monday, pub, user  # noqa: F401

from standkalender import db


@pytest.fixture
def client(fresh):  # noqa: F811
    a = user()
    pw = a.api("POST", "devices", {"name": "iPhone"})["password"]
    srv = waitress.create_server(WSGI, host="127.0.0.1", port=0)
    threading.Thread(target=srv.run, daemon=True).start()
    url = f"http://127.0.0.1:{srv.effective_port}/dav/"
    yield a, caldav.DAVClient(url=url, username="admin@example.org", password=pw), url
    srv.close()


def test_two_way(client):
    a, c, _ = client
    cals = c.principal().calendars()
    assert [k.get_display_name() for k in cals] == ["Stand 1"]
    cal, day = cals[0], monday()
    a.api("POST", "events", ev(day, title="Aus dem Web"))
    e = cal.events()[0]
    assert "Aus dem Web" in e.data
    # Handy ändert, Web sieht es
    e.data = e.data.replace("Aus dem Web", "Vom Handy")
    e.save()
    assert db.one("SELECT title FROM events")["title"] == "Vom Handy"
    # Handy legt an (UTC), Web zeigt Ortszeit
    cal.save_event(f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nBEGIN:VEVENT\r\nUID:u1\r\nDTSTAMP:20260101T000000Z\r\n"
                   f"DTSTART:20270715T100000Z\r\nDTEND:20270715T110000Z\r\nSUMMARY:Sommer\r\nBEGIN:VALARM\r\n"
                   f"ACTION:DISPLAY\r\nDESCRIPTION:x\r\nTRIGGER:-PT15M\r\nEND:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
    r = db.one("SELECT * FROM events WHERE uid='u1'")
    assert r["start"] == "2027-07-15T12:00" and r["by_user"] == r["resp"] == 1
    # Web ändert, Erinnerung bleibt
    a.api("PUT", f"events/{r['id']}", {"stand": 1, "title": "Neu", "start": "2027-07-15T13:00", "end": "2027-07-15T14:00"})
    data = [x.data for x in cal.events() if "UID:u1" in x.data][0]
    assert "TZID=Europe/Berlin:20270715T130000" in data and "VALARM" in data
    assert len(cal.search(start=dt.datetime(2027, 7, 15), end=dt.datetime(2027, 7, 16), event=True)) == 1
    for x in cal.events():
        x.delete()
    assert pub(day) == "free" and not db.all("SELECT * FROM events")


def test_own_events_off(client):
    a, c, _ = client
    cal = c.principal().calendars()[0]
    a.api("POST", "events", ev(monday(), title="Alt"))
    a.api("PUT", "admin/own-events", {"on": False})
    new = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nBEGIN:VEVENT\r\nUID:u1\r\nDTSTAMP:20260101T000000Z\r\n"
           "DTSTART:20270715T100000Z\r\nDTEND:20270715T110000Z\r\nSUMMARY:Neu\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
    with pytest.raises(Exception):
        cal.save_event(new)
    e = cal.events()[0]
    e.data = e.data.replace("Alt", "Vom Handy")
    e.save()
    assert [x["title"] for x in db.all("SELECT title FROM events")] == ["Vom Handy"]
    a.api("PUT", "admin/own-events", {"on": True})
    cal.save_event(new)
    assert len(db.all("SELECT * FROM events")) == 2


def test_protection(client):
    a, c, url = client
    cal = c.principal().calendars()[0]
    for bad in (lambda: cal.delete(), lambda: c.principal().make_calendar(name="x"),
                lambda: cal.save_todo("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:x\r\nBEGIN:VTODO\r\nUID:t\r\nSUMMARY:t\r\nEND:VTODO\r\nEND:VCALENDAR")):
        with pytest.raises(Exception):
            bad()
    assert db.one("SELECT count(*) n FROM stands")["n"] == 1 and not db.all("SELECT * FROM events")
    assert C().open("/dav/", method="PROPFIND").status_code == 401
    user("zwei@example.org", "user")
    # Das Kontopasswort gilt nicht für Geräte, und fremde Bereiche sind gesperrt.
    h = {"Authorization": "Basic " + base64.b64encode(b"admin@example.org:ein-langes-passwort").decode()}
    assert C().open("/dav/", method="PROPFIND", headers=h).status_code == 401
    with pytest.raises(caldav.lib.error.AuthorizationError):
        c.request(url + "zwei@example.org/stand-1/", "PROPFIND")
    a.api("DELETE", "devices/1")
    with pytest.raises(Exception):
        c.principal().calendars()


def test_viewer_has_no_access(client):
    a, c, _ = client
    a.api("POST", "events", ev(monday(), title="Intern", note="Geheim"))
    cal = c.principal().calendars()[0]
    e = cal.events()[0]
    db.run("UPDATE users SET role='viewer'")
    e.data = e.data.replace("Intern", "Geändert")
    for bad in (cal.events, e.load, e.save, e.delete):
        with pytest.raises(Exception):
            bad()
    assert [x["title"] for x in db.all("SELECT title FROM events")] == ["Intern"]
    db.run("UPDATE users SET role='user'")
    assert len(cal.events()) == 1
