#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [ "$(id -u)" -ne 0 ]; then echo 'Bitte mit sudo bash update.sh starten.'; exit 1; fi
if [ ! -f /opt/blockdeck/token ]; then echo 'Keine vorhandene BlockDeck-Installation gefunden. Bitte install.sh nutzen.'; exit 1; fi
python3 -c 'import ast,pathlib; [ast.parse(pathlib.Path(name).read_text()) for name in ["agent.py","management.py","mod_catalog.py","player_history.py","profiles.py"]]'
for file in web/index.html web/app.js web/management.js web/style.css configure-web.py profiles.py management.py mod_catalog.py player_history.py; do
  if [ ! -f "$file" ]; then echo "Paket unvollständig: $file fehlt. Bitte alles entpacken."; exit 1; fi
done
install -m 600 /opt/blockdeck/agent.py /opt/blockdeck/agent.py.previous
install -m 600 agent.py /opt/blockdeck/agent.py
install -m 600 profiles.py /opt/blockdeck/profiles.py
install -m 600 management.py /opt/blockdeck/management.py
install -m 600 mod_catalog.py /opt/blockdeck/mod_catalog.py
install -m 600 player_history.py /opt/blockdeck/player_history.py
install -m 600 configure-web.py /opt/blockdeck/configure-web.py
install -d -m 755 /opt/blockdeck/web
install -m 644 web/index.html web/app.js web/management.js web/style.css /opt/blockdeck/web/
python3 /opt/blockdeck/configure-web.py
if [ -f /opt/blockdeck/curseforge.key ] && [ ! -L /opt/blockdeck/curseforge.key ]; then
  chmod 700 /opt/blockdeck
  chown root:1000 /opt/blockdeck/curseforge.key
  chmod 640 /opt/blockdeck/curseforge.key
fi
install -d -m 755 /etc/systemd/system/blockdeck.service.d
if mountpoint -q /data && [ "$(findmnt -n -o FSTYPE --target /data)" = btrfs ] && [ ! -e /data/snapshots ] && [ ! -L /data/snapshots ]; then
  install -d -m 755 /data/snapshots
fi
cat > /etc/systemd/system/blockdeck.service.d/instances.conf <<'UNIT'
[Service]
ReadWritePaths=-/data/minecraft
ReadWritePaths=-/data/snapshots
UNIT
systemctl daemon-reload
systemctl restart blockdeck
systemctl is-active --quiet blockdeck
echo 'Aktualisiert. Modrinth und CurseForge sind eingebaut.'
echo 'Für CurseForge einmalig: sudo python3 configure-curseforge.py'
echo 'Schlüssel, Einstellungen und Minecraft-Daten wurden beibehalten.'
echo 'Die Website läuft jetzt auf dem Mini-PC. Keine Sites-Veröffentlichung nötig.'
