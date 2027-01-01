"""Termine. Der iCalendar-Text ist maßgeblich, die übrigen Spalten sind ein Index in Ortszeit."""
import datetime as dt
import json
import os
import re
import time
import uuid
from zoneinfo import ZoneInfo

import icalendar
import recurring_ical_events

from . import db, holidays

TZ = ZoneInfo(os.environ.get("TZ") or "Europe/Berlin")
FMT = "%Y-%m-%dT%H:%M"
WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def now():
    return dt.datetime.now(TZ).replace(tzinfo=None)


def people(n):
    return "" if not n else "1 Person" if n == 1 else f"{n} Personen"


def split_link(note):
    """Trennt den Link zur Anfrage ab. Er steht nur für die Handys in der Beschreibung."""
    m = re.search(r"\n*Anfrage öffnen: \S+/intern#anfragen/\d+\s*$", note)
    return (note[:m.start()], m[0].strip()) if m else (note, "")


def local(value):
    """Datum oder Zeitpunkt aus iCalendar als naive Ortszeit."""
    if isinstance(value, dt.datetime):
        return value.astimezone(TZ).replace(tzinfo=None) if value.tzinfo else value
    return dt.datetime.combine(value, dt.time())


def span(comp):
    raw = comp.decoded("DTSTART")
    all_day = not isinstance(raw, dt.datetime)
    start = local(raw)
    if "DTEND" in comp:
        end = local(comp.decoded("DTEND"))
    elif "DURATION" in comp:
        end = start + comp.decoded("DURATION")
    else:
        end = start + (dt.timedelta(days=1) if all_day else dt.timedelta())
    return start, max(start, end), all_day


def rules(comp):
    r = comp.get("RRULE")
    return r if isinstance(r, list) else [r] if r else []


def parse(text):
    """Prüft einen iCalendar-Text mit genau einem Termin (samt Ausnahmen) und liefert die Indexspalten."""
    try:
        cal = icalendar.Calendar.from_ical(text)
        comps = [c for c in cal.subcomponents if c.name == "VEVENT"]
        if not comps or any(c.name not in ("VEVENT", "VTIMEZONE") for c in cal.subcomponents):
            raise ValueError("Nur Termine werden unterstützt.")
        if len({str(c.get("UID")) for c in comps}) != 1 or not comps[0].get("UID"):
            raise ValueError("Termin ohne eindeutige UID.")
        for c in comps:
            for r in rules(c):
                if str((r.get("FREQ") or [""])[0]).upper() not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
                    raise ValueError("Diese Wiederholung wird nicht unterstützt.")
        main = next((c for c in comps if "RECURRENCE-ID" not in c), comps[0])
        start, end, all_day = span(main)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError("Ungültiger Kalendereintrag.") from e
    return {
        "uid": str(main["UID"]), "title": str(main.get("SUMMARY", "")) or "Ohne Titel",
        "note": str(main.get("DESCRIPTION", "")), "start": start.strftime(FMT), "end": end.strftime(FMT),
        "all_day": int(all_day), "recurring": int(len(comps) > 1 or "RRULE" in main or "RDATE" in main),
    }


def build(title, note, start, end, old=None, repeat=None, until=None):
    """Erzeugt iCalendar-Text. Bei Änderungen bleiben fremde Angaben wie Erinnerungen erhalten."""
    if old:
        cal = icalendar.Calendar.from_ical(old)
        ev = next(c for c in cal.subcomponents if c.name == "VEVENT")
        ev["SEQUENCE"] = int(ev.get("SEQUENCE", 0)) + 1
    else:
        cal = icalendar.Calendar()
        cal.add("PRODID", "-//Standkalender//DE")
        cal.add("VERSION", "2.0")
        ev = icalendar.Event()
        ev.add("UID", str(uuid.uuid4()))
        cal.add_component(ev)
    for k in ("SUMMARY", "DESCRIPTION", "DTSTART", "DTEND", "DURATION", "DTSTAMP", "LAST-MODIFIED"):
        ev.pop(k, None)
    stamp = dt.datetime.now(dt.timezone.utc)
    ev.add("SUMMARY", title)
    if note:
        ev.add("DESCRIPTION", note)
    ev.add("DTSTART", start.replace(tzinfo=TZ))
    ev.add("DTEND", end.replace(tzinfo=TZ))
    ev.add("DTSTAMP", stamp)
    ev.add("LAST-MODIFIED", stamp)
    if repeat:
        last = dt.datetime.combine(until, dt.time(23, 59, 59), TZ).astimezone(dt.timezone.utc)
        ev.add("RRULE", {"FREQ": "WEEKLY", "INTERVAL": repeat, "UNTIL": last})
    if not old:
        cal.add_missing_timezones()
    return cal.to_ical().decode()


def save(stand_id, href, text, external=None, by=None):
    """Legt einen Termin an oder ersetzt ihn. by: Benutzer, der ihn neu einträgt und zunächst verantwortlich ist."""
    f = parse(text)
    with db.tx() as c:
        dup = db.one("SELECT href FROM events WHERE stand_id=? AND uid=? AND href<>?", stand_id, f["uid"], href)
        if dup:
            raise ValueError("Dieser Termin ist bereits vorhanden.")
        old = db.one("SELECT id, external FROM events WHERE stand_id=? AND href=?", stand_id, href)
        ext = external if external is not None else old["external"] if old else 0
        vals = (f["uid"], f["title"], f["note"], f["start"], f["end"], f["all_day"], f["recurring"], text,
                int(time.time()), ext)
        if old:
            c.execute("UPDATE events SET uid=?,title=?,note=?,start=?,end=?,all_day=?,recurring=?,ical=?,modified=?,"
                      "external=? WHERE id=?", vals + (old["id"],))
            return old["id"]
        return c.execute("INSERT INTO events(uid,title,note,start,end,all_day,recurring,ical,modified,external,"
                         "stand_id,href,by_user,resp) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", vals + (stand_id, href, by, by)).lastrowid


def create(stand_id, *args, external=0, signup=0, persons=0, by=None, by_name="", **kw):
    with db.tx():
        eid = save(stand_id, uuid.uuid4().hex + ".ics", build(*args, **kw), external, by)
        db.run("UPDATE events SET signup=?, persons=?, by_name=? WHERE id=?", signup, persons, by_name, eid)
    return eid


def import_ics(stand_id, data, by=None):
    """Übernimmt alle Termine einer ICS-Datei. Vorhandene mit gleicher UID werden aktualisiert."""
    try:
        cal = icalendar.Calendar.from_ical(data)
    except Exception as e:
        raise ValueError("Die Datei ist kein gültiger Kalender.") from e
    groups = {}
    for c in cal.walk("VEVENT"):
        if "UID" not in c:
            c.add("UID", str(uuid.uuid4()))
        groups.setdefault(str(c["UID"]), []).append(c)
    if not groups:
        raise ValueError("Die Datei enthält keine Termine.")
    zones = [c for c in cal.subcomponents if c.name == "VTIMEZONE"]
    done, skipped = 0, 0
    with db.tx():
        for uid, comps in groups.items():
            one = icalendar.Calendar()
            one.add("PRODID", "-//Standkalender//DE")
            one.add("VERSION", "2.0")
            for c in zones + comps:
                one.add_component(c)
            old = db.one("SELECT href FROM events WHERE stand_id=? AND uid=?", stand_id, uid)
            try:
                save(stand_id, old["href"] if old else uuid.uuid4().hex + ".ics", one.to_ical().decode(), by=by)
                done += 1
            except ValueError:
                skipped += 1
    return done, skipped


def export_ics(stand_id):
    out = icalendar.Calendar()
    out.add("PRODID", "-//Standkalender//DE")
    out.add("VERSION", "2.0")
    zones = set()
    for e in db.all("SELECT ical FROM events WHERE stand_id=?", stand_id):
        for c in icalendar.Calendar.from_ical(e["ical"]).subcomponents:
            if c.name == "VTIMEZONE":
                if str(c.get("TZID")) in zones:
                    continue
                zones.add(str(c.get("TZID")))
            out.add_component(c)
    return out.to_ical()


def between(stand_ids, first, last, skip=None):
    """Alle Termine (Serien aufgelöst), die [first, last) berühren, sortiert nach Beginn."""
    if not stand_ids:
        return []
    marks = ",".join("?" * len(stand_ids))
    rows = db.all(f"SELECT * FROM events WHERE stand_id IN ({marks}) AND start<? AND (recurring=1 OR end>?)",
                  *stand_ids, last.strftime(FMT), first.strftime(FMT))
    out = []
    for e in rows:
        if e["id"] == skip:
            continue
        base = {k: e[k] for k in ("id", "stand_id", "title", "note", "all_day", "recurring", "external", "signup", "persons", "by_user", "by_name", "resp")}
        if not e["recurring"]:
            out.append(base | {"start": e["start"], "end": e["end"]})
            continue
        try:
            found = recurring_ical_events.of(icalendar.Calendar.from_ical(e["ical"])).between(
                first.replace(tzinfo=TZ), last.replace(tzinfo=TZ))
            for c in found:
                s, t, a = span(c)
                if s < last and t > first:
                    out.append(base | {"title": str(c.get("SUMMARY", "")) or e["title"],
                                       "note": str(c.get("DESCRIPTION", "")), "all_day": int(a),
                                       "start": s.strftime(FMT), "end": t.strftime(FMT)})
        except Exception:  # Eine defekte Serie darf den Kalender nicht lahmlegen.
            out.append(base | {"start": e["start"], "end": e["end"]})
    return sorted(out, key=lambda e: (e["start"], e["stand_id"]))


def hours():
    """Buchbare Wochentage. Ein Stand ist nur dann bedingt buchbar (sub), wenn dort an dem Wochentag Training geplant ist. Sonst
    könnte nie etwas ausfallen, deshalb gilt er als normal buchbar."""
    plans, out = [db.get(k) for k in TRAINING], []
    for n, h in enumerate(db.get("hours")):
        loose = {i for i in h.get("sub", ()) if not any(p[n]["open"] and i not in p[n]["off"] for p in plans)}
        h = h | {x: [i for i in h[x] if i not in loose] for x in ("off", "sub") if x in h}
        out.append(h if h.get("sub") else {k: v for k, v in h.items() if k != "sub"})
    return out


def day_hours(day):
    h = hours()[day.weekday()]
    at = lambda s: dt.datetime.combine(day, dt.time.fromisoformat(s))
    return h["open"], at(h["from"]), at(h["to"])


def released(sid, day):
    """Ob der Stand an diesem Tag freigegeben ist: laut Wochentag oder weil sein Training ausfällt."""
    h = hours()[day.weekday()]
    return h["open"] and (sid not in h.get("off", ()) or (sid, day.isoformat()) in freed(day, day))


def freed(first, last):
    """Stände, die an dem Wochentag nur ohne Training buchbar sind (sub) und deren Trainings an dem Tag alle abgesagt sind:
    {(stand_id, datum)}"""
    gone, plans, week = {}, {k: db.get(k) for k in TRAINING}, hours()
    for r in db.all("SELECT * FROM training_off WHERE date>=? AND date<=?", first.isoformat(), last.isoformat()):
        gone.setdefault((r["stand_id"], r["date"]), set()).add(r["kind"])
    out = set()
    for (sid, d), kinds in gone.items():
        n = dt.date.fromisoformat(d).weekday()
        planned = {k for k, p in plans.items() if p[n]["open"] and sid not in p[n]["off"]}
        if sid in week[n].get("sub", ()) and planned and planned <= kinds:
            out.add((sid, d))
    return out


def duties(first, last):
    """Verantwortliche je Stand und Tag: {(Stand, Datum): Benutzer}. Sie gelten für alle Termine ohne eigene Angabe."""
    rows = db.all("SELECT * FROM day_resp WHERE date>=? AND date<=?", first.isoformat(), last.isoformat())
    return {(r["stand_id"], r["date"]): r["user_id"] for r in rows if released(r["stand_id"], dt.date.fromisoformat(r["date"]))}


def closures(first, last):
    """Schließzeiten, die [first, last] berühren. stands ist None (alle) oder eine Liste."""
    rows = db.all("SELECT * FROM closures WHERE first<=? AND last>=? ORDER BY first, id", last.isoformat(), first.isoformat())
    return [r | {"stands": json.loads(r["stands"]) if r["stands"] else None} for r in rows]


def days(stand_ids, first, count):
    """Belegung je Stand und Tag: {stand_id: {datum: {...}}}"""
    begin = dt.datetime.combine(first, dt.time())
    evs = between(stand_ids, begin, begin + dt.timedelta(days=count))
    manual = {(r["stand_id"], r["date"]): (r["status"], r["persons"], r["by_user"]) for r in db.all("SELECT * FROM day_status")}
    parsed, signups = {}, {}
    for e in evs:
        if e["signup"]:
            key = (e["stand_id"], e["start"][:10])
            g, p = signups.get(key, (0, 0))
            signups[key] = (g + 1, p + e["persons"])
            continue
        parsed.setdefault(e["stand_id"], []).append(
            (dt.datetime.fromisoformat(e["start"]), dt.datetime.fromisoformat(e["end"]), e["persons"]))
    caps = {s["id"]: s["capacity"] for s in db.all("SELECT id, capacity FROM stands")}
    grid = [(first + dt.timedelta(days=i)) for i in range(count)]
    times = {d: day_hours(d) for d in grid}
    off = [set(h.get("off", ())) for h in hours()]  # an diesem Wochentag nicht buchbare Stände
    shut, free = closures(grid[0], grid[-1]), freed(grid[0], grid[-1])
    feast = holidays.between(grid[0], grid[-1]) if db.get("holiday_close") else {}
    # Haben alle Benutzer "Keine Zeit" eingetragen, kann niemand den Stand betreuen.
    alone = {r["date"] for r in db.all("SELECT date FROM absences JOIN users u ON u.id=user_id AND u.role<>'viewer' WHERE date>=? AND date<=? "
                                       "GROUP BY date HAVING count(*)=(SELECT count(*) FROM users WHERE role<>'viewer')", grid[0].isoformat(), grid[-1].isoformat())}
    out = {}
    for sid in stand_ids:
        out[sid] = {}
        for d in grid:
            is_open = times[d][0] and (sid not in off[d.weekday()] or (sid, d.isoformat()) in free)
            midnight = dt.datetime.combine(d, dt.time())
            groups, persons = signups.get((sid, d.isoformat()), (0, 0))
            touched, used, cap = 0, persons, caps.get(sid, 0)
            for s, t, n in parsed.get(sid, []):
                if s < midnight + dt.timedelta(days=1) and t > midnight:
                    touched += 1
                    used += n
            closure = next((c["title"] for c in shut if c["first"] <= d.isoformat() <= c["last"]
                            and (c["stands"] is None or sid in c["stands"])), None)
            holiday = not closure and d.isoformat() in feast
            closure = closure or feast.get(d.isoformat())
            # Die Belegung richtet sich nach Personen. Ohne vorgegebene Plätze wird ein Tag nie von selbst "Ausgebucht".
            nobody = d.isoformat() in alone
            auto = ("closed" if closure or not is_open else "full" if nobody or cap and used >= cap
                    else "partial" if touched or groups else "free")
            man, extra, by = manual.get((sid, d.isoformat()), (None, 0, None))
            if not is_open:  # nicht freigegebene Stände lassen sich nicht von Hand öffnen, der Eintrag ruht nur
                man, extra, by = None, 0, None
            status, real = man or auto, used
            if man == "partial":  # von Hand eingetragene Personen kommen dazu und können den Tag füllen
                used += extra
                status = "full" if nobody or cap and used >= cap else man
            nobody = nobody and status == "full" and man != "full"
            if man == "full" or nobody:  # ausgebucht heißt, dass alle Plätze vergeben sind
                used = max(used, cap)
            out[sid][d.isoformat()] = {"status": status, "released": is_open, "auto": auto, "manual": man, "extra": extra, "real": real, "used": used, "cap": cap,
                                       "events": touched, "groups": groups, "persons": persons, "closure": closure, "holiday": holiday, "nobody": nobody, "by": by}
    return out


TRAINING = ("training", "youth")


def training(kinds, days):
    """Trainingstage zu einer Belegung aus days(): {art: {datum: {from, to, stands, off}}}. Im Urlaub und an freien Feiertagen entfallen sie.
    off sind Stände, auf denen das Training nur an diesem Tag abgesagt ist."""
    out, span = {}, sorted(next(iter(days.values()), {}))
    gone = {(r["kind"], r["date"], r["stand_id"]) for r in db.all("SELECT * FROM training_off WHERE date>=? AND date<=?", span[0], span[-1])} if span else set()
    for k in kinds:
        plan, out[k] = db.get(k), {}
        for d in next(iter(days.values()), {}):
            t = plan[dt.date.fromisoformat(d).weekday()]
            on = [i for i, x in days.items() if i not in t["off"] and not (x[d]["closure"] and x[d]["status"] == "closed")] if t["open"] else []
            if on:
                out[k][d] = {"from": t["from"], "to": t["to"], "stands": [i for i in on if (k, d, i) not in gone], "off": [i for i in on if (k, d, i) in gone]}
    return out
