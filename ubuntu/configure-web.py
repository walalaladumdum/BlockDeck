#!/usr/bin/env python3
"""Register the Mini-PC's private Tailscale HTTPS origin without secrets."""
import json,os,re,subprocess
from pathlib import Path
def origins_from_status(status):
    name=(status.get('Self') or {}).get('DNSName','').rstrip('.').lower()
    if name and re.fullmatch(r'[a-z0-9.-]+\.ts\.net',name):return ['https://'+name]
    return []
def main():
    if os.geteuid()!=0:raise ValueError('Bitte mit sudo python3 configure-web.py starten.')
    root=Path('/opt/blockdeck');origins=[]
    try:
        result=subprocess.run(['tailscale','status','--json'],capture_output=True,text=True,timeout=15)
        if result.returncode==0:origins=origins_from_status(json.loads(result.stdout))
    except (OSError,ValueError,subprocess.TimeoutExpired):pass
    path=root/'web-origins.json'
    if origins:
        temporary=root/'web-origins.tmp';temporary.write_text(json.dumps(origins));temporary.chmod(0o600);temporary.replace(path)
        print('Website-Adresse: '+origins[0])
        print('Falls noch nicht aktiv: sudo tailscale serve --bg 8787')
    else:
        print('Tailscale-Adresse konnte noch nicht ermittelt werden.')
        print('Auf dem Mini-PC lokal öffnen: http://127.0.0.1:8787')
        print('Nach Tailscale-Anmeldung ausführen: sudo python3 /opt/blockdeck/configure-web.py')
    print('Im Website-Bereich Verbindung nur deinen bisherigen BlockDeck-Schlüssel eingeben.')
if __name__=='__main__':
    try:main()
    except (OSError,ValueError) as e:print(str(e));raise SystemExit(1)
