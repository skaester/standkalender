"""Verschlüsselte Backups: Kennung, Salz, danach die mit Fernet verschlüsselte Datenbank."""
import base64
import hashlib
import os
import re
import secrets
import sqlite3
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from . import db, events

MAGIC = b"SKB1"
NAME = re.compile(r"standkalender-\d{8}-\d{6}(-[a-z]+)?\.skb")


def folder():
    p = db.DATA / "backups"
    p.mkdir(exist_ok=True)
    return p


def derive(password, salt):
    return base64.urlsafe_b64encode(
        hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=2**26, dklen=32)).decode()


def set_password(password):
    salt = secrets.token_bytes(16)
    db.put("backup_key", {"salt": salt.hex(), "key": derive(password, salt), "user": True})


def key():
    k = db.get("backup_key")
    if not k:  # Bis ein Passwort gesetzt ist, schützt ein zufälliger Schlüssel auf diesem Server.
        k = {"salt": secrets.token_hex(16), "key": Fernet.generate_key().decode(), "user": False}
        db.put("backup_key", k)
    return k


def create(tag=""):
    k = key()
    with tempfile.TemporaryDirectory(dir=db.DATA) as tmp:
        f = Path(tmp) / "b.db"
        with db.lock:
            db.conn().execute("VACUUM INTO ?", (str(f),))
        data = Fernet(k["key"]).encrypt(f.read_bytes())
    name = f"standkalender-{events.now():%Y%m%d-%H%M%S}{'-' + tag if tag else ''}.skb"
    part = folder() / (name + ".part")
    try:
        with open(part, "wb") as out:
            out.write(MAGIC + bytes.fromhex(k["salt"]) + data)
            out.flush()
            os.fsync(out.fileno())
        part.replace(folder() / name)
    except BaseException:
        part.unlink(missing_ok=True)  # sonst belegen halbe Dateien bei voller Festplatte weiter Platz
        raise
    db.put("last_backup", events.now().strftime(events.FMT))
    db.put("backup_error", "")
    for old in listing()[max(1, int(db.get("backup_keep"))):]:
        (folder() / old["name"]).unlink(missing_ok=True)
    return name


def listing():
    files = [f for f in folder().iterdir() if NAME.fullmatch(f.name)]
    return [{"name": f.name, "size": f.stat().st_size} for f in sorted(files, key=lambda f: f.name[14:29], reverse=True)]


def file(name):
    if not NAME.fullmatch(name) or not (folder() / name).is_file():
        raise ValueError("Backup nicht gefunden.")
    return folder() / name


def restore(blob, password=""):
    """Prüft das Backup vollständig, sichert den jetzigen Stand und ersetzt dann die Datenbank."""
    if blob[:4] != MAGIC or len(blob) < 100:
        raise ValueError("Die Datei ist kein Standkalender-Backup.")
    salt, k = blob[4:20], key()
    try:
        fkey = derive(password, salt) if password else k["key"] if k["salt"] == salt.hex() else None
        if not fkey:
            raise ValueError("Für dieses Backup wird das Backup-Passwort benötigt.")
        data = Fernet(fkey).decrypt(blob[20:])
    except InvalidToken:
        raise ValueError("Das Backup-Passwort ist falsch oder die Datei ist beschädigt.") from None
    with tempfile.TemporaryDirectory(dir=db.DATA) as tmp:
        f = Path(tmp) / "r.db"
        f.write_bytes(data)
        src = sqlite3.connect(f)
        try:
            if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Das Backup ist beschädigt.")
            if not 1 <= src.execute("PRAGMA user_version").fetchone()[0] <= db.SCHEMA_VERSION:
                raise ValueError("Das Backup stammt aus einer neueren Version. Bitte zuerst aktualisieren.")
            create("vorher")
            with db.lock:
                src.backup(db.conn())
                db.migrate()
                # Alte Anmeldungen und noch nicht versendete Mails aus dem Backup verwerfen.
                db.put("secret", secrets.token_hex(32))
                db.run("DELETE FROM outbox")
        except sqlite3.DatabaseError as e:
            raise ValueError("Das Backup ist beschädigt.") from e
        finally:
            src.close()
