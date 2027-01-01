"""Gesetzliche Feiertage je Bundesland. Feiertage, die nur in einzelnen Gemeinden gelten, sind nicht enthalten."""
import datetime as dt
import functools

from . import db

STATES = {
    "BW": "Baden-Württemberg", "BY": "Bayern", "BE": "Berlin", "BB": "Brandenburg", "HB": "Bremen", "HH": "Hamburg", "HE": "Hessen",
    "MV": "Mecklenburg-Vorpommern", "NI": "Niedersachsen", "NW": "Nordrhein-Westfalen", "RP": "Rheinland-Pfalz", "SL": "Saarland",
    "SN": "Sachsen", "ST": "Sachsen-Anhalt", "SH": "Schleswig-Holstein", "TH": "Thüringen"}
FIXED = (
    (1, 1, "Neujahr", None), (1, 6, "Heilige Drei Könige", "BW BY ST"), (3, 8, "Internationaler Frauentag", "BE MV"),
    (5, 1, "Tag der Arbeit", None), (8, 15, "Mariä Himmelfahrt", "SL"), (9, 20, "Weltkindertag", "TH"),
    (10, 3, "Tag der Deutschen Einheit", None), (10, 31, "Reformationstag", "BB HB HH MV NI SN ST SH TH"),
    (11, 1, "Allerheiligen", "BW BY NW RP SL"), (12, 25, "1. Weihnachtstag", None), (12, 26, "2. Weihnachtstag", None))
MOVING = (  # Tage nach Ostersonntag
    (-2, "Karfreitag", None), (0, "Ostersonntag", "BB"), (1, "Ostermontag", None), (39, "Christi Himmelfahrt", None),
    (49, "Pfingstsonntag", "BB"), (50, "Pfingstmontag", None), (60, "Fronleichnam", "BW BY HE NW RP SL"))


def easter(y):
    """Ostersonntag nach der gregorianischen Osterformel."""
    a, b, c = y % 19, y // 100, y % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    return dt.date(y, *divmod(h + k - 7 * m + 114, 31)) + dt.timedelta(days=1)


@functools.lru_cache(maxsize=64)
def year(state, y):
    here = lambda only: only is None or state in only.split()
    out = {dt.date(y, m, d): n for m, d, n, only in FIXED if here(only)}
    for n, name, only in MOVING:
        if here(only):
            day = easter(y) + dt.timedelta(days=n)
            out[day] = f"{out[day]}, {name}" if day in out else name
    if state == "SN":  # Mittwoch vor dem 23. November
        d = dt.date(y, 11, 22)
        out[d - dt.timedelta(days=(d.weekday() - 2) % 7)] = "Buß- und Bettag"
    if (state, y) == ("BE", 2028):
        out[dt.date(2028, 6, 17)] = "75. Jahrestag des Volksaufstandes"
    return out


def between(first, last):
    """{Datum: Name} von first bis einschließlich last, leer ohne gewähltes Bundesland."""
    state = db.get("holiday_state")
    if state not in STATES:
        return {}
    return {d.isoformat(): n for y in range(first.year, last.year + 1) for d, n in sorted(year(state, y).items()) if first <= d <= last}
