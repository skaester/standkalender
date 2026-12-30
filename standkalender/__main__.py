"""Start des Servers und Verwaltungsbefehle."""
import argparse
import logging
import os
import sys

from . import backup, db, jobs, web


def main():
    p = argparse.ArgumentParser(prog="standkalender")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("serve")
    b = sub.add_parser("backup", help="Backup erstellen")
    b.add_argument("--tag", default="")
    a = sub.add_parser("admin", help="Administrator anlegen oder dessen Zugang zurücksetzen")
    a.add_argument("email")
    args = p.parse_args()
    if args.cmd == "backup":
        print(backup.create(args.tag))
    elif args.cmd == "admin":
        email = args.email.strip().lower()
        if not web.EMAIL.fullmatch(email):
            sys.exit("Ungültige E-Mail-Adresse.")
        pw = web.new_password()
        with db.tx():
            db.run("INSERT OR IGNORE INTO users(email, name, password) VALUES(?,?,'')", email, "Administrator")
            db.run("UPDATE users SET role='admin', password=?, must_change=1, totp_on=0, totp_secret=NULL, "
                   "version=version+1 WHERE email=?", web.PH.hash(pw), email)
        print(pw)
    else:
        import waitress
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
        db.conn()
        jobs.start()
        waitress.serve(web.wsgi(), host="0.0.0.0", port=int(os.environ.get("LISTEN", 8080)), threads=8,
                       max_request_body_size=70_000_000, ident=None)


main()
