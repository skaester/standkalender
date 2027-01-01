"""CalDAV über Radicale. Jeder Stand ist ein Kalender, gespeichert wird in der gemeinsamen Datenbank."""
import base64
import binascii
import hashlib
import logging
import re
import time
from email.utils import formatdate

from radicale import config, pathutils
from radicale.app import Application
from radicale.item import Item
from radicale.rights import BaseRights
from radicale.storage import BaseCollection, BaseStorage

from . import db, events


class Collection(BaseCollection):
    def __init__(self, path, stand=None):
        self._path, self.stand, self.moving = path, stand, False

    @property
    def path(self):
        return self._path

    def _item(self, r):
        return Item(collection=self, href=r["href"], text=r["ical"],
                    last_modified=formatdate(r["modified"], usegmt=True))

    def get_all(self):
        if self.stand:
            for r in db.all("SELECT * FROM events WHERE stand_id=?", self.stand["id"]):
                yield self._item(r)

    def get_multi(self, hrefs):
        for h in set(hrefs):
            r = self.stand and db.one("SELECT * FROM events WHERE stand_id=? AND href=?", self.stand["id"], h)
            yield h, self._item(r) if r else None

    def upload(self, href, item):
        if not self.stand:
            raise ValueError("Hier können keine Termine liegen.")
        old = next((i for _, i in self.get_multi([href])), None)
        if not old and not self.moving and not db.get("own_events"):
            raise ValueError("Neue Termine sind ausgeschaltet.")
        u = db.one("SELECT id FROM users WHERE email=?", self._path.split("/")[0])
        events.save(self.stand["id"], href, item.serialize(), by=u and u["id"])
        return next(i for _, i in self.get_multi([href])), old

    def delete(self, href=None):
        if href is None or not self.stand:
            raise ValueError("Stände werden nur in der Weboberfläche verwaltet.")
        db.run("DELETE FROM events WHERE stand_id=? AND href=?", self.stand["id"], href)

    def get_meta(self, key=None):
        meta = {"tag": "VCALENDAR", "D:displayname": self.stand["name"],
                "C:supported-calendar-component-set": "VEVENT"} if self.stand else {}
        return meta if key is None else meta.get(key)

    def set_meta(self, props):
        """Farbe und Reihenfolge speichert jedes Gerät selbst."""

    @property
    def last_modified(self):
        r = self.stand and db.one("SELECT max(modified) m FROM events WHERE stand_id=?", self.stand["id"])
        return formatdate((r and r["m"]) or 0, usegmt=True)


class Storage(BaseStorage):
    def discover(self, path, depth="0", child_context_manager=None, user_groups=frozenset()):
        parts = [p for p in pathutils.strip_path(path).split("/") if p]
        if len(parts) > 3:
            return
        if parts and not db.one("SELECT 1 FROM users WHERE email=?", parts[0]):
            return
        if len(parts) < 2:
            yield Collection("/".join(parts))
            if parts and depth != "0":
                for s in db.all("SELECT * FROM stands WHERE active=1 ORDER BY position, id"):
                    yield Collection(f"{parts[0]}/stand-{s['id']}", s)
            return
        m = re.fullmatch(r"stand-(\d{1,9})", parts[1])
        stand = m and db.one("SELECT * FROM stands WHERE id=? AND active=1", int(m[1]))
        if not stand:
            return
        col = Collection("/".join(parts[:2]), stand)
        if len(parts) == 3:
            item = next(i for _, i in col.get_multi([parts[2]]))
            if item:
                yield item
            return
        yield col
        if depth != "0":
            yield from col.get_all()

    def move(self, item, to_collection, to_href):
        with db.tx():
            row = db.one("SELECT external, signup, persons, by_user, by_name, resp FROM events WHERE stand_id=? AND href=?", item.collection.stand["id"], item.href)
            item.collection.delete(item.href)
            to_collection.moving = True
            to_collection.upload(to_href, item)
            db.run("UPDATE events SET external=?, signup=?, persons=?, by_user=?, by_name=?, resp=? WHERE stand_id=? AND href=?", row["external"],
                   row["signup"], row["persons"], row["by_user"], row["by_name"], row["resp"], to_collection.stand["id"], to_href)

    def create_collection(self, href, items=None, props=None):
        # Den Benutzerbereich legt Radicale beim Anmelden "an"; er besteht hier immer schon.
        path = pathutils.strip_path(href)
        if "/" in path or items is not None or props:
            raise ValueError("Stände werden nur in der Weboberfläche verwaltet.")
        return Collection(path), {}, []

    def acquire_lock(self, mode, user="", *args, **kwargs):
        return db.tx() if mode == "w" else db.lock

    def verify(self):
        return True


class Rights(BaseRights):
    def authorization(self, user, user_groups, path):
        parts = [p for p in pathutils.strip_path(path).split("/") if p]
        if not user or (parts and parts[0] != user):
            return ""
        if db.one("SELECT 1 FROM users WHERE email=? AND role='viewer'", user):
            return ""  # Betrachter verbinden keine Handys, die Termine enthalten Beschreibungen
        return "R" if len(parts) < 2 else "rw" if len(parts) == 2 else ""


def device_hash(password):
    return hashlib.sha256(password.replace("-", "").replace(" ", "").encode()).hexdigest()


def application(throttle):
    """WSGI-Anwendung für /dav. Anmeldung mit E-Mail und Gerätepasswort."""
    logging.getLogger("radicale").setLevel(logging.WARNING)
    cfg = config.load()
    cfg.update({
        "auth": {"type": "remote_user", "delay": "0"},
        "rights": {"type": "standkalender.dav", "permit_delete_collection": "False",
                   "permit_overwrite_collection": "False"},
        "storage": {"type": "standkalender.dav"},
        "web": {"type": "none"},
        "server": {"max_content_length": "1000000"},
    }, "standkalender", privileged=True)
    inner = Application(cfg)

    def app(environ, start_response):
        user = None
        ip = environ.get("REMOTE_ADDR", "")
        blocked = throttle.blocked("dav:" + ip)
        try:
            kind, _, cred = environ.get("HTTP_AUTHORIZATION", "").partition(" ")
            if kind.lower() == "basic" and not blocked:
                email, _, pw = base64.b64decode(cred).decode().partition(":")
                user = db.one("SELECT d.id, u.email, d.last_used FROM devices d JOIN users u ON u.id=d.user_id "
                              "WHERE d.hash=? AND u.email=? AND u.must_change=0", device_hash(pw), email.strip().lower())
                if not user:
                    throttle.fail("dav:" + ip)
        except (ValueError, binascii.Error):
            pass
        if not user:
            code = "429 Too Many Requests" if blocked else "401 Unauthorized"
            start_response(code, [("WWW-Authenticate", 'Basic realm="Standkalender", charset="UTF-8"'),
                                  ("Content-Type", "text/plain"), ("DAV", "1, 2, 3, calendar-access")])
            return [b"Anmeldung erforderlich"]
        stamp = time.strftime("%Y-%m-%dT%H:%M", events.now().timetuple())
        if user["last_used"] != stamp:
            db.run("UPDATE devices SET last_used=? WHERE id=?", stamp, user["id"])
        environ["REMOTE_USER"] = user["email"]
        environ.pop("HTTP_AUTHORIZATION", None)
        return inner(environ, start_response)
    return app
