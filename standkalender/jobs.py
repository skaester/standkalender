"""Hintergrundaufgaben: E-Mail-Versand, Erinnerungen, Löschfristen, automatisches Backup."""
import calendar
import datetime as dt
import json
import logging
import os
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


REMIND_HOUR = 7  # Erinnerungen gehen morgens raus
SOON = {0: "Heute", 1: "Morgen"}
NOBODY_DAYS = [7]  # so früh werden die Empfänger angeschrieben, wenn niemand verantwortlich ist


def describe(e, stand, left):
    """Angaben zu einem Termin. Bei Gästen steht statt des Namens nur, dass es eine Anmeldung ist."""
    start, end = (dt.datetime.fromisoformat(e[k]) for k in ("start", "end"))
    day = lambda d: f"{events.WEEKDAYS[d.weekday()]}, {d:%d.%m.%Y}"
    if e["all_day"]:
        at = "ganztägig"
    elif end.date() > start.date():
        at = f"{start:%H:%M} Uhr bis {day(end)}, {end:%H:%M} Uhr"
    else:
        at = f"{start:%H:%M} bis {end:%H:%M} Uhr"
    count, note = events.people(e["persons"]), events.split_link(e["note"])[0].strip()
    soon = SOON.get(left, f"In {left} Tagen")
    lines = [f"{soon}: {day(start)}, {at}", "Anmeldung eines Gastes" if e["external"] else e["title"], stand, count,
             note and note != count and f"Beschreibung: {note}"]
    return "\n".join(x for x in lines if x)


def recipients():
    """Eingetragene Empfänger ohne Betrachter, denn die E-Mails enthalten Einzelheiten zu Terminen."""
    lookers = {u["email"].lower() for u in db.all("SELECT email FROM users WHERE role='viewer'")}
    return [x for x in db.get("notify") if x.lower() not in lookers]


def assigned(uid, by, info, series=False):
    """Meldet einer Person, dass jemand anderes sie als verantwortlich eingetragen hat."""
    u = db.one("SELECT * FROM users WHERE id=?", uid or 0)
    if not u or u["id"] == by["id"] or not u["assign_mail"] or not info:
        return
    base = os.environ.get("BASE_URL", "").rstrip("/")
    queue(u["email"], "Du bist für einen Termin verantwortlich" if not series else "Du bist für eine Terminserie verantwortlich",
          f"Hallo {u['name']},\n\n{by['name']} hat dich als verantwortlich eingetragen"
          + (". Das gilt für die ganze Serie, hier der nächste Termin" if series else "") + f":\n\n{info}"
          + (f"\n\nDeine Dienste: {base}/intern#dienste" if base else "")
          + "\n\nDiese E-Mails kannst du im internen Bereich unter „Mein Konto“ ausschalten.\n")


def reminders():
    """Einmal am Morgen: jede verantwortliche Person bekommt ihre anstehenden Termine in einer E-Mail."""
    now = events.now()
    today = now.date()
    if now.hour < REMIND_HOUR or db.get("last_reminder") == today.isoformat() or not db.get("smtp")["host"]:
        return
    begin, found = dt.datetime.combine(today, dt.time()), {}
    with db.tx():
        db.put("last_reminder", today.isoformat())
        db.run("DELETE FROM reminded WHERE date<?", today.isoformat())
        stands = {s["id"]: s["name"] for s in db.all("SELECT id, name FROM stands WHERE active=1")}
        users = {u["id"]: u for u in db.all("SELECT id, name, email, remind FROM users")}
        duty = events.duties(today, today + dt.timedelta(days=7))
        shown = events.days(list(stands), today, 8) if duty else {}
        for (sid, day), uid in duty.items():
            d = dt.date.fromisoformat(day)
            left, x, (_, opens, closes) = (d - today).days, shown.get(sid, {}).get(day), events.day_hours(d)
            due = min((n for n in json.loads(users[uid]["remind"]) if n >= left), default=None)
            row = db.one("SELECT reminded FROM day_resp WHERE stand_id=? AND date=?", sid, day)
            if not x or x["status"] == "closed" or closes <= now or due is None or 0 < row["reminded"] <= due:
                continue
            db.run("UPDATE day_resp SET reminded=? WHERE stand_id=? AND date=?", due, sid, day)
            note = db.one("SELECT note FROM day_notes WHERE stand_id=? AND date=?", sid, day)
            found.setdefault(uid, []).append((day, "\n".join(t for t in (
                f"{SOON.get(left, f'In {left} Tagen')}: {events.WEEKDAYS[d.weekday()]}, {d:%d.%m.%Y}, Schießzeit {opens:%H:%M} bis {closes:%H:%M} Uhr",
                f"{stands[sid]}, verantwortlich für den Stand",
                x["cap"] and f"Belegung: {x['used']} von {x['cap']} Personen", note and f"Beschreibung: {note['note']}") if t)))
        for e in events.between(list(stands), begin, begin + dt.timedelta(days=8)):
            u, day = users.get(e["resp"]) or users.get(duty.get((e["stand_id"], e["start"][:10]))), e["start"][:10]
            left = (dt.date.fromisoformat(day) - today).days
            if left < 0 or e["end"] <= now.strftime(events.FMT) or not (u or recipients()):
                continue
            # Ein verpasster Zeitpunkt wird nachgeholt, aber nur der letzte.
            due = min((d for d in (json.loads(u["remind"]) if u else NOBODY_DAYS) if d >= left), default=None)
            key = (e["id"], u["id"] if u else 0, day, due)
            if due is None or db.one("SELECT 1 FROM reminded WHERE event_id=? AND user_id=? AND date=? AND days=?", *key):
                continue
            db.run("INSERT INTO reminded VALUES(?,?,?,?)", *key)
            found.setdefault(key[1], []).append((day, describe(e, stands[e["stand_id"]], left)))
        base = os.environ.get("BASE_URL", "").rstrip("/")
        for uid, items in found.items():
            many, info = len(items) > 1, "\n\n".join(t for _, t in sorted(items, key=lambda i: i[0]))
            link = f"\n\nKalender öffnen: {base}/intern#kalender" if base else ""
            if uid:
                u = users[uid]
                queue(u["email"], f"Erinnerung: {len(items)} Termine" if many else "Erinnerung an deinen Termin",
                      f"Hallo {u['name']},\n\ndu bist für {'diese Termine' if many else 'diesen Termin'} verantwortlich:\n\n{info}{link}\n\n"
                      "Wann du erinnert wirst, stellst du im internen Bereich unter „Mein Konto“ ein.\n")
            else:
                for rcpt in recipients():
                    queue(rcpt, f"Niemand verantwortlich: {len(items)} Termine" if many else "Niemand verantwortlich für einen Termin",
                          f"Für {'diese Termine' if many else 'diesen Termin'} ist noch niemand verantwortlich:\n\n{info}{link}\n\n"
                          "Öffne den Termin im Kalender und wähle dort eine verantwortliche Person aus.\n")


def cleanup():
    """Löscht Kontaktdaten nach den eingestellten Fristen und entfernt Namen aus vergangenen Fremdbuchungen."""
    cut = lambda key: (events.now() - dt.timedelta(days=int(db.get(key)))).strftime(events.FMT)
    old = cut("retention_days")
    db.run("DELETE FROM requests WHERE end<? OR (status IN ('rejected','cancelled') AND decided<?)", old, cut("retention_rejected_days"))
    db.run("DELETE FROM day_status WHERE date<?", (events.now() - dt.timedelta(days=800)).strftime("%Y-%m-%d"))
    db.run("DELETE FROM day_notes WHERE date<?", (events.now() - dt.timedelta(days=800)).strftime("%Y-%m-%d"))
    db.run("DELETE FROM day_resp WHERE date<?", (events.now() - dt.timedelta(days=800)).strftime("%Y-%m-%d"))
    db.run("DELETE FROM training_off WHERE date<?", (events.now() - dt.timedelta(days=800)).strftime("%Y-%m-%d"))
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
        for job in (reminders, send_mails, cleanup, daily_backup):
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
