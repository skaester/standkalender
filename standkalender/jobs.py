"""Hintergrundaufgaben: E-Mail-Versand, Löschfristen, tägliches Backup."""
import calendar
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
    db.run("DELETE FROM requests WHERE end<? OR (status IN ('rejected','cancelled') AND decided<?)", old, cut("retention_rejected_days"))
    db.run("DELETE FROM day_status WHERE date<?", (events.now() - dt.timedelta(days=800)).strftime("%Y-%m-%d"))
    db.run("DELETE FROM day_notes WHERE date<?", (events.now() - dt.timedelta(days=800)).strftime("%Y-%m-%d"))
    db.run("DELETE FROM absences WHERE date<?", (events.now() - dt.timedelta(days=800)).strftime("%Y-%m-%d"))
    for e in db.all("SELECT * FROM events WHERE external=1 AND recurring=0 AND end<?", old):
        text = events.build("Externe Buchung", "", dt.datetime.fromisoformat(e["start"]),
                            dt.datetime.fromisoformat(e["end"]))
        events.save(e["stand_id"], e["href"], text, external=2)
        db.run("UPDATE events SET by_name='' WHERE id=?", e["id"])


def backup_on(day):
    """Ist an diesem Tag ein Backup vorgesehen? Fehlt der Monatstag, gilt der letzte Tag des Monats."""
    every = db.get("backup_every")
    if every == "weekly":
        return day.weekday() == db.get("backup_weekday")
    if every == "monthly":
        return day.day == min(db.get("backup_day"), calendar.monthrange(day.year, day.month)[1])
    return True


def backup_due(step):
    """Letzter fälliger (step=-1) oder nächster (step=1) Zeitpunkt für das automatische Backup."""
    now, at = events.now(), dt.time.fromisoformat(db.get("backup_time"))
    day = now.date()
    while not backup_on(day) or (dt.datetime.combine(day, at) > now) != (step > 0):
        day += dt.timedelta(days=step)
    return dt.datetime.combine(day, at)


def daily_backup():
    # Der letzte fällige Termin wird nachgeholt, falls der Server zu der Zeit aus war.
    due = backup_due(-1).date().isoformat()
    if (db.get("last_auto_backup") or "") < due:
        db.put("last_auto_backup", due)
        backup.create()


def backup_failed(e):
    """Merkt sich den Fehler und schreibt allen Administratoren. Der nächste Versuch folgt erst beim nächsten Termin."""
    db.put("backup_error", f"{events.now():%d.%m.%Y %H:%M}: {type(e).__name__}")
    last = db.get("last_backup")
    last = f"{dt.datetime.fromisoformat(last):%d.%m.%Y, %H:%M} Uhr" if last else "noch keines"
    for u in db.all("SELECT email FROM users WHERE role='admin'"):
        queue(u["email"], "Backup fehlgeschlagen",
              f"Das automatische Backup vom {events.now():%d.%m.%Y, %H:%M} Uhr ist fehlgeschlagen ({type(e).__name__}).\n\n"
              f"Letztes erfolgreiches Backup: {last}\nNächster Versuch: {backup_due(1):%d.%m.%Y, %H:%M} Uhr\n\n"
              "Häufigste Ursache ist zu wenig freier Speicherplatz. Bitte im internen Bereich unter „System“ auf "
              "„Jetzt sichern“ klicken und prüfen, ob es wieder klappt.\n")


def loop():
    while True:
        for job in (send_mails, cleanup, daily_backup):
            try:
                job()
            except Exception as e:
                log.exception("Aufgabe %s fehlgeschlagen", job.__name__)
                if job is daily_backup:
                    try:
                        backup_failed(e)
                    except Exception:
                        log.exception("Der Backup-Fehler ließ sich nicht melden")
        wake.wait(60)
        wake.clear()


def start():
    threading.Thread(target=loop, daemon=True).start()
