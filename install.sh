#!/bin/bash
# Installiert den Standkalender auf einem Proxmox-VE-Host in einem eigenen LXC-Container mit Docker.
set -euo pipefail
REPO=${REPO:-skaester/standkalender}
BRANCH=${BRANCH:-main}
API=${API:-https://api.github.com}
ROOT=/opt/standkalender

die() { echo "Fehler: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "Bitte als root ausführen."
for c in pct pveam pvesh pvesm curl; do command -v "$c" >/dev/null || die "$c fehlt. Dieses Skript läuft auf einem Proxmox-VE-Host."; done

# frage VARIABLE TEXT VORGABE REGEX HINWEIS
frage() {
  local -n ziel=$1
  local ein
  while :; do
    read -rp "$2${3:+ [$3]}: " ein || die "Abgebrochen."
    ein=${ein:-$3}
    if [[ $ein =~ ^($4)$ ]]; then ziel=$ein; return; fi
    echo "  $5"
  done
}

echo; echo "Standkalender: Installation"; echo

while :; do
  frage CTID "Container-ID" "$(pvesh get /cluster/nextid | tr -dc 0-9)" '[1-9][0-9]{2,8}' "Bitte eine Zahl ab 100 eingeben."
  pvesh get /cluster/nextid --vmid "$CTID" >/dev/null 2>&1 && break
  echo "  Die ID $CTID ist schon vergeben."
done
frage HOST "Container-Name" standkalender '[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?' "Nur Buchstaben, Ziffern und Bindestriche."
storages=$(pvesm status --content rootdir --enabled 1 | awk 'NR>1 && $3=="active"{print $1}')
[ -n "$storages" ] || die "Kein Speicher für Container gefunden."
echo "Verfügbare Speicher: $(echo $storages)"
frage STORAGE "Speicher" "$(grep -m1 -x local-lvm <<<"$storages" || head -1 <<<"$storages")" "$(paste -sd'|' <<<"$storages")" "Bitte einen der genannten Speicher wählen."
frage DISK "Festplatte in GB" 8 '[1-9][0-9]{0,3}' "Bitte eine Zahl eingeben."
frage RAM "Arbeitsspeicher in MB" 1024 '[1-9][0-9]{2,5}' "Bitte eine Zahl ab 100 eingeben."
frage BRIDGE "Netzwerk-Bridge" vmbr0 '[a-zA-Z0-9_.-]+' "Ungültiger Name."
frage IP "IP-Adresse (dhcp oder z. B. 192.168.1.50/24)" dhcp 'dhcp|([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]{1,2}' "Bitte dhcp oder Adresse mit Netzmaske, z. B. 192.168.1.50/24."
GW=""
[ "$IP" = dhcp ] || frage GW "Gateway" "${IP%.*}.1" '([0-9]{1,3}\.){3}[0-9]{1,3}' "Bitte eine IP-Adresse eingeben."
frage PORT "Port der Weboberfläche" 8080 '[1-9][0-9]{1,4}' "Bitte einen Port eingeben."
frage TZONE "Zeitzone" Europe/Berlin '[A-Za-z_]+(/[A-Za-z_+-]+)*' "Ungültige Zeitzone."
[ -e "/usr/share/zoneinfo/$TZONE" ] || die "Die Zeitzone $TZONE gibt es nicht."
frage MAIL "E-Mail-Adresse des Administrators" "" '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}' "Bitte eine gültige E-Mail-Adresse eingeben."
echo; echo "Öffentliche Adresse, falls ein Reverse Proxy mit HTTPS davor steht. Ohne Proxy leer lassen."
frage URL "Adresse (z. B. https://kalender.example.org)" "" '(https://[A-Za-z0-9.-]+(:[0-9]+)?)?/?' "Bitte eine https-Adresse ohne Pfad eingeben oder leer lassen."
URL=${URL%/}
TOKEN=${GH_TOKEN:-}
if [ -z "$TOKEN" ]; then
  echo; read -rsp "GitHub-Token (nur bei privatem Repository, Eingabe unsichtbar): " TOKEN; echo
fi
[[ $TOKEN =~ ^[A-Za-z0-9_]*$ ]] || die "Der Token enthält ungültige Zeichen."

cat <<Z

Zusammenfassung
  Container   $CTID ($HOST) auf $STORAGE, $DISK GB, $RAM MB RAM
  Netzwerk    $BRIDGE, $IP${GW:+, Gateway $GW}, Port $PORT
  Admin       $MAIL
  Adresse     ${URL:-ohne HTTPS, nur im eigenen Netz}

Z
read -rp "Installation starten? [J/n] " ok
[[ ${ok:-j} =~ ^[JjYy]$ ]] || die "Abgebrochen. Es wurde nichts verändert."

# mktemp legt den Ordner nur für root lesbar an. Die umask muss 022 bleiben: Proxmox vererbt sie an den Ordner des
# Containers, auf den der unprivilegierte Container sonst nicht zugreifen kann.
umask 022
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
echo "Lade den Standkalender …"
{ [ -n "$TOKEN" ] && printf 'header = "Authorization: Bearer %s"\n' "$TOKEN"; true; } |
  curl -fsSL --retry 3 -K - "$API/repos/$REPO/tarball/$BRANCH" -o "$WORK/src.tgz" ||
  die "Der Download ist fehlgeschlagen. Stimmt der Token und hat er Lesezugriff auf $REPO?"
printf '%s' "$TOKEN" >"$WORK/token"
cat >"$WORK/config.env" <<Z
REPO=$REPO
BRANCH=$BRANCH
API=$API
NAME=$HOST
PORT=$PORT
TZ=$TZONE
BASE_URL=$URL
TRUST_PROXY=$([ -n "$URL" ] && echo 1 || echo 0)
Z

echo "Lade die Debian-Vorlage …"
pveam update >/dev/null || true
TPL=$(pveam available --section system | awk '$2 ~ /^debian-13-standard_.*amd64/{print $2}' | sort -V | tail -1)
[ -n "$TPL" ] || die "Keine Debian-13-Vorlage gefunden. Proxmox VE 8.4 oder neuer ist nötig."
TSTORE=$(pvesm status --content vztmpl --enabled 1 | awk 'NR>1 && $3=="active"{print $1; exit}')
[ -n "$TSTORE" ] || die "Kein Speicher für Container-Vorlagen gefunden."
pveam list "$TSTORE" | grep -F "$TPL" >/dev/null || pveam download "$TSTORE" "$TPL"

# Reste eines abgebrochenen Versuchs (die ID ist frei) können noch zu strenge Rechte haben.
for d in "/var/lib/lxc/$CTID" "/var/lib/lxc/$CTID/rootfs"; do [ ! -d "$d" ] || chmod 755 "$d"; done
chmod a+r /var/lib/pve-manager/apl-info/* 2>/dev/null || true

echo "Erstelle Container $CTID …"
pct create "$CTID" "$TSTORE:vztmpl/$TPL" --hostname "$HOST" --cores 2 --memory "$RAM" --swap 512 \
  --rootfs "$STORAGE:$DISK" --net0 "name=eth0,bridge=$BRIDGE,ip=$IP${GW:+,gw=$GW}" \
  --unprivileged 1 --features nesting=1,keyctl=1 --onboot 1 --timezone "$TZONE" --description "Standkalender"
trap 'rm -rf "$WORK"; echo "Die Einrichtung ist fehlgeschlagen. Container '"$CTID"' bleibt zur Fehlersuche bestehen. Entfernen: pct stop '"$CTID"' && pct destroy '"$CTID"'" >&2' ERR
pct start "$CTID"
echo "Warte auf das Netzwerk …"
for i in $(seq 60); do
  pct exec "$CTID" -- getent hosts deb.debian.org >/dev/null 2>&1 && break
  [ "$i" -lt 60 ] || { echo "Der Container hat keine Internetverbindung." >&2; false; }
  sleep 2
done

echo "Installiere Docker und den Standkalender. Das dauert einige Minuten …"
pct exec "$CTID" -- mkdir -p "$ROOT/src"
for f in src.tgz token config.env; do pct push "$CTID" "$WORK/$f" "$ROOT/$f" --perms 600; done
pct exec "$CTID" -- bash -euc "
  export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
  apt-get update -q; apt-get upgrade -qy
  apt-get install -qy --no-install-recommends ca-certificates curl python3 docker.io docker-cli docker-compose docker-buildx apparmor unattended-upgrades
  systemctl enable -q --now docker
  tar xzf $ROOT/src.tgz -C $ROOT/src --strip-components=1 --no-same-owner
  $ROOT/src/deploy/standkalender.sh setup $ROOT/src
  rm -rf $ROOT/src $ROOT/src.tgz
"
PASS=$(pct exec "$CTID" -- "$ROOT/standkalender" admin "$MAIL" | tail -1)
ADDR=$(pct exec "$CTID" -- hostname -I | awk '{print $1}')
trap 'rm -rf "$WORK"' EXIT; trap - ERR

cat <<Z

Fertig.
  Öffentlich      http://$ADDR:$PORT
  Intern          http://$ADDR:$PORT/intern
  E-Mail          $MAIL
  Startpasswort   $PASS

Das Startpasswort muss beim ersten Anmelden geändert werden.
Z
[ -z "$URL" ] || echo "Leite im Reverse Proxy $URL an http://$ADDR:$PORT weiter."
