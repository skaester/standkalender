# Standkalender

Webkalender für Schießstände: Auslastung im Blick, Terminanfragen online. Läuft auf Proxmox VE in einem eigenen LXC-Container mit Docker.

- **Öffentlicher Bereich** zeigt je Stand nur „Frei“, „Teilweise belegt“, „Ausgebucht“ oder „Geschlossen“. Freie und teilweise belegte Tage können angefragt werden. Unter *System* abschaltbar, dann erscheint nur die Anmeldung.
- **Interner Bereich** (`/intern`): Termine und Serien, Auslastung, Anfragen, Tagesstatus, Beschreibungen, Abwesenheiten („Keine Zeit“), Benutzer
- Beliebig viele Stände mit eigener Platzzahl, buchbare Wochentage und Trainingstage je Stand, Schießzeiten, Schließzeiten (Urlaub) und Kalenderfarben einstellbar
- Eine Anfrage gilt für die ganze Schießzeit des Tages, mehrere Gruppen am selben Tag sind möglich
- 2FA je Benutzer, verschlüsselte Backups, Updates in der Weboberfläche
- E-Mail bei neuen Anfragen an beliebig viele Empfänger
- Eine verantwortliche Person je Stand und Tag oder je Termin, mit Erinnerung per E-Mail 1 bis 7 Tage vorher
- Abgleich mit iPhone und Android in beide Richtungen (CalDAV)
- Helles, dunkles und System-Design

## Installation

Voraussetzung: Proxmox VE 8.4 oder neuer (amd64) mit aktuellen Updates.

**1. Auf dem Proxmox-Host als root ausführen:**

```bash
curl -fsSL https://raw.githubusercontent.com/skaester/standkalender/main/install.sh -o install.sh
bash install.sh
```

Das Skript fragt Container-ID, Name, Speicher, Netzwerk, Port, Admin-E-Mail und die öffentliche Adresse ab. Verändert wird erst nach der Zusammenfassung etwas. Die Frage nach dem GitHub-Token mit Enter überspringen, er ist nur für private Kopien des Repositorys nötig (Berechtigung *Contents: Read-only*). Am Ende zeigt das Skript Adresse und Startpasswort.

**2. Danach in der Weboberfläche** unter *Stände* die Stände und Wochentage festlegen und unter *System* E-Mail-Versand, Backup-Passwort, Datenschutzhinweise und Impressum eintragen.

## HTTPS

Für den Zugriff aus dem Internet und für iPhones ist HTTPS nötig. Richte dazu einen Reverse Proxy ein (z. B. Nginx Proxy Manager oder Caddy), der deine Domain an `http://CONTAINER-IP:PORT` weiterleitet und `X-Forwarded-For`, `X-Forwarded-Proto` sowie `X-Forwarded-Host` setzt. Der Port selbst sollte nicht aus dem Internet erreichbar sein. Beispiel für Caddy:

```
kalender.example.org {
    reverse_proxy 192.168.1.50:8080
}
```

Adresse nachträglich ändern: im Container in `/opt/standkalender/config.env` die Werte `BASE_URL=https://…` und `TRUST_PROXY=1` setzen, dann `docker compose -f /opt/standkalender/compose.yaml up -d`.

## Updates

Unter *System* nach Updates suchen und aktualisieren. Vorher wird ein Backup erstellt. Startet die neue Version nicht, werden bisherige Version und Datenbank wiederhergestellt. Die Weboberfläche hat keinen Zugriff auf Docker: Sie legt nur eine Anforderung ab, die ein systemd-Dienst im LXC-Container ausführt.

Eine neue Version veröffentlichst du, indem du auf `main` die Nummer in `VERSION` erhöhst und `CHANGELOG.md` ergänzt.

## Backups

Täglich, wöchentlich oder monatlich automatisch, abgelegt in `/opt/standkalender/data/backups` und in der Weboberfläche ladbar. Lade sie regelmäßig herunter oder sichere den Container zusätzlich mit Proxmox: Ein Backup auf demselben Server hilft nicht bei einem Plattenausfall. Auf einem neuen Server brauchst du das Backup-Passwort.

## Befehle im Container

`pct enter CONTAINER-ID`, dann:

| Befehl | Zweck |
|---|---|
| `standkalender check` / `update` | Updates suchen / installieren |
| `standkalender admin E-MAIL` | Administrator anlegen oder Passwort und 2FA zurücksetzen |
| `standkalender backup` | Backup erstellen |
| `standkalender token` | GitHub-Token hinterlegen (nur bei privatem Repository) |
| `standkalender logs` | Protokoll anzeigen |

## Datenschutz

- Kontaktdaten sind nur intern sichtbar und werden nach einstellbaren Fristen gelöscht. Backups enthalten sie bis zu ihrer eigenen Löschung.
- Benachrichtigungen und Erinnerungen enthalten keine Kontaktdaten. Alle eingetragenen Empfänger können Anfragen über persönliche Knöpfe in der E-Mail ohne Anmeldung bestätigen oder ablehnen. Trage deshalb nur persönliche Adressen ein. Der Link gilt nur für diese eine Anfrage und zeigt keine Kontaktdaten. In den Kalender und auf verbundene Handys gelangen nur Name und Personenzahl.
- Gäste können ihren Termin über einen persönlichen Link selbst absagen, wenn das unter *System* eingeschaltet ist (Standard: aus). Der Link zeigt nur Stand, Zeit und Personenzahl.
- Kein Tracking, keine externen Schriften oder Dienste, keine gespeicherten IP-Adressen in der Anwendung.
- Passwörter sind mit Argon2 gehasht. Jedes Handy hat ein eigenes, sperrbares Passwort.

Die mitgelieferten Datenschutzhinweise sind eine Vorlage und ersetzen keine rechtliche Prüfung.

## Entwicklung

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest caldav
python -m pytest
```

Schriften: Nunito und DM Serif Display, beide unter der SIL Open Font License 1.1.
