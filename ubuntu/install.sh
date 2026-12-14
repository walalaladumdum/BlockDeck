#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [ "$(id -u)" -ne 0 ]; then echo 'Bitte mit sudo bash install.sh starten.'; exit 1; fi
if [ -e /opt/blockdeck/token ]; then echo 'BlockDeck ist bereits eingerichtet. Keine Dateien wurden überschrieben.'; exit 1; fi
for file in web/index.html web/app.js web/management.js web/style.css configure-web.py profiles.py management.py mod_catalog.py player_history.py; do
  if [ ! -f "$file" ]; then echo "Paket unvollständig: $file fehlt. Bitte alles entpacken."; exit 1; fi
done
echo 'BlockDeck installiert Docker und einen lokalen Verwaltungsdienst.'
echo 'Minecraft-Daten werden unter /opt/blockdeck/data gespeichert.'
echo 'Der Minecraft-Spielport 25565 wird beim Start im Netzwerk veröffentlicht.'
echo 'Minecraft-EULA: https://aka.ms/MinecraftEULA'
read -r -p 'Akzeptierst du die Minecraft-EULA und möchtest installieren? Tippe JA: ' accepted
if [ "$accepted" != JA ]; then echo 'Abgebrochen.'; exit 1; fi
apt-get update
apt-get install -y docker.io python3 btrfs-progs util-linux
if mountpoint -q /data && [ "$(findmnt -n -o FSTYPE --target /data)" = btrfs ] && [ ! -e /data/snapshots ] && [ ! -L /data/snapshots ]; then
  install -d -m 755 /data/snapshots
fi
systemctl enable --now docker
install -d -m 700 /opt/blockdeck
install -d -m 755 /opt/blockdeck/data /opt/blockdeck/data/mods
install -m 600 agent.py /opt/blockdeck/agent.py
install -m 600 profiles.py /opt/blockdeck/profiles.py
install -m 600 management.py /opt/blockdeck/management.py
install -m 600 mod_catalog.py /opt/blockdeck/mod_catalog.py
install -m 600 player_history.py /opt/blockdeck/player_history.py
install -m 600 configure-web.py /opt/blockdeck/configure-web.py
install -d -m 755 /opt/blockdeck/web
install -m 644 web/index.html web/app.js web/management.js web/style.css /opt/blockdeck/web/
python3 - <<'PY'
import json,secrets,os
from pathlib import Path
p=Path('/opt/blockdeck')
(p/'token').write_text(secrets.token_urlsafe(32))
(p/'rcon.env').write_text('RCON_PASSWORD='+secrets.token_urlsafe(32)+'\n')
(p/'settings.json').write_text(json.dumps({'motd':'Meine BlockDeck-Welt','version':'1.21.1','loader':'FABRIC','memory':'6','gamemode':'survival','difficulty':'normal','max_players':'10','view_distance':'8'}))
for f in ['token','rcon.env','settings.json']: os.chmod(p/f,0o600)
PY
cat > /etc/systemd/system/blockdeck.service <<'UNIT'
[Unit]
Description=BlockDeck Minecraft bridge
After=docker.service network.target
Requires=docker.service
[Service]
ExecStart=/usr/bin/python3 /opt/blockdeck/agent.py
Restart=on-failure
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/opt/blockdeck
ReadWritePaths=-/data/minecraft
ReadWritePaths=-/data/snapshots
ProtectHome=true
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now blockdeck
python3 /opt/blockdeck/configure-web.py
echo
echo 'Installiert. Minecraft ist noch nicht gestartet.'
echo 'Dein Verbindungsschlüssel (nur im Dashboard eingeben):'
cat /opt/blockdeck/token
echo
echo 'Nächster Schritt: Tailscale einrichten und sudo tailscale serve --bg 8787 ausführen.'
echo 'Danach HTTPS-Adresse und Schlüssel im Dashboard unter Verbindung eingeben.'
