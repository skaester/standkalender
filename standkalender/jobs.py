"""Hintergrundaufgaben: E-Mail-Versand, Löschfristen, tägliches Backup."""
import datetime as dt
import logging
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import backup, db, events

log = logging.getLogger("standkalender")
wake = threading.Event()


def queue(rcpt, subject, body, html=""):
    if db.get("smtp")["host"]:
        db.run("INSERT INTO outbox(rcpt, subject, body, html) VALUES(?,?,?,?)", rcpt, subject, body, html)
        wake.set()


def deliver(rcpt, subject, body, html=""):
    s = db.get("smtp")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = s["sender"], rcpt, subject
    m["Date"], m["Message-ID"] = formatdate(localtime=True), make_msgid(domain=s["sender"].rpartition("@")[2])
    m.set_content(body)
    if html:
        m.add_alternative(html, subtype="html")
    ctx = ssl.create_default_context()
    cls = smtplib.SMTP_SSL if s["security"] == "ssl" else smtplib.SMTP
    kw = {"context": ctx} if s["security"] == "ssl" else {}
    with cls(s["host"], int(s["port"]), timeout=20, **kw) as c:
        if s["security"] == "starttls":
            c.starttls(context=ctx)
        if s["user"]:
            c.login(s["user"], s["password"])
        c.send_message(m)


def send_mails():
    for m in db.all("SELECT * FROM outbox WHERE next<=? ORDER BY id LIMIT 20", time.time()):
        try:
            deliver(m["rcpt"], m["subject"], m["body"], m["html"])
            db.run("DELETE FROM outbox WHERE id=?", m["id"])
            db.put("mail_error", "")
        except Exception as e:
            log.warning("E-Mail-Versand fehlgeschlagen: %s", type(e).__name__)
            db.put("mail_error", f"{events.now():%d.%m.%Y %H:%M}: {type(e).__name__}. Bitte SMTP-Daten prüfen.")
            if m["tries"] >= 8:
                db.run("DELETE FROM outbox WHERE id=?", m["id"])
            else:
                db.run("UPDATE outbox SET tries=tries+1, next=? WHERE id=?", time.time() + 60 * 2 ** m["tries"], m["id"])


def cleanup():
    """Löscht Kontaktdaten nach den eingestellten Fristen und entfernt Namen aus vergangenen Fremdbuchungen."""
    cut = lambda key: (events.now() - dt.timedelta(days=int(db.get(key)))).strftime(events.FMT)
    old = cut("retention_days")
    db.run("DELETE FROM requests WHERE end<? OR (status='rejected' AND decided<?)", old, cut("retention_rejected_days"))
    db.run("DELETE FROM day_status WHERE date<?", (events.now() - dt.timedelta(days=800)).strftime("%Y-%m-%d"))
    for e in db.all("SELECT * FROM events WHERE external=1 AND recurring=0 AND end<?", old):
        text = events.build("Externe Buchung", "", dt.datetime.fromisoformat(e["start"]),
                            dt.datetime.fromisoformat(e["end"]))
        with db.tx():
            db.run("DELETE FROM events WHERE id=?", e["id"])
            events.save(e["stand_id"], e["href"], text, external=2)


def daily_backup():
    now = events.now()
    due = dt.datetime.combine(now.date(), dt.time.fromisoformat(db.get("backup_time")))
    last = db.get("last_auto_backup") or ""
    if now >= due and last < now.date().isoformat():
        db.put("last_auto_backup", now.date().isoformat())
        backup.create()


def loop():
    while True:
        for job in (send_mails, cleanup, daily_backup):
            try:
                job()
            except Exception as e:
                log.exception("Aufgabe %s fehlgeschlagen", job.__name__)
                if job is daily_backup:
                    db.put("backup_error", f"{events.now():%d.%m.%Y %H:%M}: {type(e).__name__}")
        wake.wait(60)
        wake.clear()


def start():
    threading.Thread(target=loop, daemon=True).start()
