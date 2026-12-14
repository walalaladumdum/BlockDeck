#!/usr/bin/env python3
"""Configure a user-owned CurseForge key locally, without exposing it to the browser."""
import getpass, json, os, urllib.request, urllib.error
from pathlib import Path
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl): return None
def main():
    if os.geteuid()!=0: raise ValueError('Bitte mit sudo python3 configure-curseforge.py starten.')
    root=Path('/opt/blockdeck')
    if not (root/'token').exists(): raise ValueError('Bitte zuerst BlockDeck installieren.')
    print('Eigenen API-Schlüssel in https://console.curseforge.com/ erstellen.')
    print('Der Schlüssel wird nur auf diesem Mini-PC gespeichert und an api.curseforge.com gesendet.')
    key=getpass.getpass('CurseForge-API-Schlüssel (Eingabe unsichtbar): ').strip()
    if not key or len(key)>512 or any(ord(c)<33 or ord(c)>126 for c in key): raise ValueError('Ungültiges Schlüsselformat.')
    request=urllib.request.Request('https://api.curseforge.com/v1/mods/search?gameId=432&classId=4471&pageSize=1',headers={'x-api-key':key,'Accept':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect).open(request,timeout=20) as r: json.load(r)
    except (urllib.error.URLError,TimeoutError): raise ValueError('Prüfung fehlgeschlagen. Schlüssel und Internetverbindung prüfen. Bisheriger Schlüssel wurde nicht geändert.')
    temporary=root/'curseforge.key.tmp'
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w') as f: f.write(key)
    # The image runs Minecraft with UID/GID 1000. The host directory stays root-only.
    os.chmod(root,0o700)
    os.chown(temporary,0,1000)
    os.chmod(temporary,0o640); temporary.replace(root/'curseforge.key')
    print('Schlüssel geprüft und gespeichert. Kein Dienstneustart nötig. Im Dashboard CurseForge wählen.')
if __name__=='__main__':
    try: main()
    except (ValueError,OSError) as e: print(str(e)); raise SystemExit(1)
