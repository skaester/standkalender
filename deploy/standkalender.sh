#!/bin/bash
# Hilfsprogramm auf dem Docker-Host: Einrichtung, Updates, Verwaltung. Läuft als root, außerhalb der Anwendung.
set -euo pipefail
ROOT=${ROOT:-/opt/standkalender}
REPO_DEFAULT=skaester/standkalender
UID_APP=10001
WORK=""
export ROOT

[ -f "$ROOT/config.env" ] && { set -a; . "$ROOT/config.env"; set +a; }
REPO=${REPO:-$REPO_DEFAULT} BRANCH=${BRANCH:-main} PORT=${PORT:-8080}
API=${API:-https://api.github.com}

die() { echo "Fehler: $*" >&2; exit 1; }
compose() { docker compose -f "$ROOT/compose.yaml" "$@"; }
installed() { cat "$ROOT/VERSION" 2>/dev/null || echo 0; }
newer() { [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | tail -1)" = "$1" ]; }
json() { python3 -c 'import json,sys; k=sys.argv[1::2]; v=sys.argv[2::2]; print(json.dumps(dict(zip(k,v))))' "$@"; }

# Der Token geht über die Standardeingabe an curl, damit er nicht in der Prozessliste steht.
gh() { # gh PFAD MEDIENTYP
  { [ -s "$ROOT/token" ] && printf 'header = "Authorization: Bearer %s"\n' "$(tr -d '\r\n' <"$ROOT/token")"; true; } |
    curl -fsSL --retry 3 --max-time 180 -K - -H "Accept: $2" "$API/repos/$REPO/$1"
}

AVAILABLE="" CHANGELOG="" CHECKED=""
status() { # status ZUSTAND MELDUNG
  local tmp="$ROOT/control/status/.neu"
  json state "$1" message "$2" available "$AVAILABLE" changelog "$CHANGELOG" checked "$CHECKED" >"$tmp"
  chmod 644 "$tmp"; mv "$tmp" "$ROOT/control/status/status.json"
}

SHA=""
check() {
  CHECKED=$(TZ=${TZ:-Europe/Berlin} date +%Y-%m-%dT%H:%M)
  local v
  if ! SHA=$(gh "commits/$BRANCH" application/vnd.github.sha) || ! [[ $SHA =~ ^[0-9a-f]{40}$ ]] ||
     ! v=$(gh "contents/VERSION?ref=$SHA" application/vnd.github.raw) || ! [[ $v =~ ^[0-9]+(\.[0-9]+){1,3}$ ]]; then
    status error "GitHub ist nicht erreichbar oder der Zugriffstoken ist abgelaufen."
    return 1
  fi
  if newer "$v" "$(installed)"; then
    AVAILABLE=$v
    CHANGELOG=$(gh "contents/CHANGELOG.md?ref=$SHA" application/vnd.github.raw |
      awk -v old="## $(installed)" 'index($0,old)==1{exit} /^## /{p=1} p' | head -c 6000 || true)
  fi
  status idle ""
}

healthy() { # wartet, bis Version $1 antwortet
  local i
  for i in $(seq 45); do
    [[ $(curl -fs --max-time 3 "http://127.0.0.1:$PORT/healthz" 2>/dev/null || true) == *"\"version\":\"$1\""* ]] && return 0
    sleep 2
  done
  return 1
}

install_files() { # install_files QUELLE
  install -m 755 "$1/deploy/standkalender.sh" "$ROOT/standkalender.neu"
  mv "$ROOT/standkalender.neu" "$ROOT/standkalender"
  install -m 644 "$1/deploy/compose.yaml" "$ROOT/compose.yaml"
  install -m 644 "$1/VERSION" "$ROOT/VERSION"
}

# Kopiert die Datenbank mit den Rechten der Anwendung, nie als root.
copy_db() { # copy_db VON NACH
  docker run --rm --network none -v "$ROOT/data:/data" standkalender:current python -c '
import sqlite3, sys, pathlib
von, nach = ("/data/" + n for n in sys.argv[1:])
for s in ("", "-wal", "-shm"): pathlib.Path(nach + s).unlink(missing_ok=True)
a, b = sqlite3.connect(von), sqlite3.connect(nach)
a.backup(b); b.close(); a.close()' "$1" "$2"
}

fail() { status error "$1"; echo "$1" >&2; return 1; }

# Bricht das Update unerwartet ab, läuft die Anwendung danach trotzdem wieder.
aborted() {
  rm -rf "$WORK"
  if grep -q '"state": "running"' "$ROOT/control/status/status.json"; then
    compose up -d app || true
    status error "Das Update wurde abgebrochen (Details in $ROOT/update.log)."
  fi
}

update() {
  check || return 1
  [ -n "$AVAILABLE" ] || { echo "Version $(installed) ist aktuell."; return 0; }
  local new=$AVAILABLE old
  old=$(installed)
  WORK=$(mktemp -d); trap aborted EXIT
  status running "Version $new wird geladen …"
  gh "tarball/$SHA" application/vnd.github+json >"$WORK/src.tgz" || { fail "Der Download ist fehlgeschlagen. Version $old läuft weiter."; return 1; }
  mkdir "$WORK/src"; tar xzf "$WORK/src.tgz" -C "$WORK/src" --strip-components=1 --no-same-owner
  [ "$(cat "$WORK/src/VERSION")" = "$new" ] || { fail "Der Download ist unvollständig. Version $old läuft weiter."; return 1; }
  status running "Version $new wird gebaut …"
  docker build --pull -t "standkalender:$new" "$WORK/src" >"$ROOT/update.log" 2>&1 ||
    { fail "Der Bau ist fehlgeschlagen (Details in $ROOT/update.log). Version $old läuft weiter."; return 1; }
  status running "Backup wird erstellt …"
  compose exec -T app python -m standkalender backup --tag update >>"$ROOT/update.log" 2>&1 ||
    { fail "Das Backup ist fehlgeschlagen. Version $old läuft weiter."; return 1; }
  status running "Version $new wird gestartet …"
  mkdir "$WORK/old"; cp -p "$ROOT/standkalender" "$ROOT/compose.yaml" "$ROOT/VERSION" "$WORK/old/"
  compose stop app
  if ! copy_db standkalender.db vor-update.db; then
    compose start app; fail "Die Datenbank konnte nicht gesichert werden. Version $old läuft weiter."; return 1
  fi
  docker tag standkalender:current standkalender:previous
  docker tag "standkalender:$new" standkalender:current
  install_files "$WORK/src"
  if compose up -d app >>"$ROOT/update.log" 2>&1 && healthy "$new"; then
    docker run --rm --network none -v "$ROOT/data:/data" standkalender:current rm -f /data/vor-update.db
    docker image rm "standkalender:$old" >/dev/null 2>&1 || true
    docker image prune -f >/dev/null 2>&1 || true
    AVAILABLE="" CHANGELOG=""
    status idle ""
    echo "Aktualisiert auf $new."
  else
    compose logs --tail 50 app >>"$ROOT/update.log" 2>&1 || true
    compose down >>"$ROOT/update.log" 2>&1 || true
    copy_db vor-update.db standkalender.db
    docker tag standkalender:previous standkalender:current
    install -m 755 "$WORK/old/standkalender" "$ROOT/standkalender.neu"; mv "$ROOT/standkalender.neu" "$ROOT/standkalender"
    cp -p "$WORK/old/compose.yaml" "$WORK/old/VERSION" "$ROOT/"
    compose up -d app >>"$ROOT/update.log" 2>&1
    healthy "$old" || true
    fail "Version $new ist nicht gestartet. Version $old wurde wiederhergestellt (Details in $ROOT/update.log)."
    return 1
  fi
}

process() { # von systemd ausgelöst, sobald die Weboberfläche etwas anfordert
  local r="$ROOT/control/request" what=""
  [ -e "$r/check" ] && what=check
  [ -e "$r/update" ] && what=update
  # Zuerst den Zustand setzen, damit die Weboberfläche keine Lücke sieht.
  case $what in check) status running "Es wird nach Updates gesucht …" ;; update) status running "Update wird vorbereitet …" ;; esac
  find "$r" -mindepth 1 -delete
  case $what in check) check ;; update) update ;; esac
}

setup() { # setup QUELLE: einmalig, erwartet config.env
  local src=$1
  [ -f "$ROOT/config.env" ] || die "$ROOT/config.env fehlt."
  mkdir -p "$ROOT"/{data,control/request,control/status}
  chown $UID_APP:$UID_APP "$ROOT/data" "$ROOT/control/request"
  chmod 700 "$ROOT/data" "$ROOT/control/request"; chmod 755 "$ROOT" "$ROOT/control" "$ROOT/control/status"
  docker build --pull -t standkalender:current "$src"
  install_files "$src"
  ln -sfn "$ROOT/config.env" "$ROOT/.env"
  compose up -d
  healthy "$(installed)" || { compose logs --tail 50; die "Die Anwendung antwortet nicht."; }
  if [ -d /run/systemd/system ]; then
    cat >/etc/systemd/system/standkalender.service <<S
[Unit]
Description=Standkalender: Anforderung der Weboberfläche ausführen
After=docker.service
[Service]
Type=oneshot
ExecStart=$ROOT/standkalender process
TimeoutStartSec=45min
S
    cat >/etc/systemd/system/standkalender.path <<S
[Unit]
Description=Standkalender: auf Update-Anforderungen warten
[Path]
PathExistsGlob=$ROOT/control/request/*
[Install]
WantedBy=multi-user.target
S
    cat >/etc/systemd/system/standkalender-check.service <<S
[Unit]
Description=Standkalender: nach Updates suchen
After=network-online.target
[Service]
Type=oneshot
ExecStart=$ROOT/standkalender check
S
    cat >/etc/systemd/system/standkalender-check.timer <<S
[Unit]
Description=Standkalender: täglich nach Updates suchen
[Timer]
OnBootSec=5min
OnCalendar=*-*-* 04:30
RandomizedDelaySec=30min
[Install]
WantedBy=timers.target
S
    systemctl daemon-reload
    systemctl enable -q --now standkalender.path standkalender-check.timer
  fi
  ln -sfn "$ROOT/standkalender" /usr/local/bin/standkalender
}

lock() { exec 9>"$ROOT/.lock"; flock -w 1800 9 || die "Es läuft bereits ein Vorgang."; }

case ${1:-} in
  setup) setup "${2:?Quelle fehlt}" ;;
  check) lock; check; echo "Installiert: $(installed)${AVAILABLE:+, verfügbar: $AVAILABLE}" ;;
  update) lock; update ;;
  process) lock; process ;;
  admin) compose exec -T app python -m standkalender admin "${2:?E-Mail-Adresse fehlt}" ;;
  backup) compose exec -T app python -m standkalender backup ;;
  token) read -rsp "Neuer GitHub-Token: " t; echo; (umask 077; printf '%s' "$t" >"$ROOT/token"); echo "Gespeichert." ;;
  logs) compose logs --tail 200 ;;
  *) echo "Aufruf: standkalender check | update | admin E-MAIL | backup | token | logs"; exit 1 ;;
esac
