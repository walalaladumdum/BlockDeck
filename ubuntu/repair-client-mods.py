#!/usr/bin/env python3
"""Exclude the three client mods named by the supplied Claws of Berk crash report."""
import json,os,re,subprocess
from pathlib import Path
ROOT=Path('/opt/blockdeck')
FILES=['torohealth-1.18-forge-2.jar','Fastquit-3.0.2+1.18.2forge.jar','EnhancedBlockEntities-Reforged-1.18.2-0.8.0.jar']
SLUGS=['torohealth-damage-indicators','fastquit-forge','enhanced-block-entities-reforged-unofficial']
def repair(root):
    pack=json.loads((root/'modpack.json').read_text())
    if pack.get('source')!='curseforge' or pack.get('game_version')!='1.18.2' or 'berk' not in pack.get('title','').lower(): raise ValueError('Diese gezielte Korrektur ist nur für dein CurseForge-Pack Isle/Claws of Berk 1.18.2 gedacht.')
    for key in ['project_id','version_id']:
        if not re.fullmatch(r'[1-9][0-9]{0,12}',str(pack.get(key,''))): raise ValueError('Ungültige Pack-ID.')
    base=root.resolve(); folder=root/'packs/curseforge'/pack['project_id']/pack['version_id']
    if not folder.resolve().is_relative_to(base): raise ValueError('Profil liegt außerhalb von BlockDeck.')
    target=root/'disabled-client-mods'/pack['project_id']/pack['version_id']
    if not target.resolve().is_relative_to(base): raise ValueError('Sicherungspfad liegt außerhalb von BlockDeck.')
    config=root/'compatibility/curseforge'/pack['project_id']/(pack['version_id']+'.json')
    if not config.resolve().is_relative_to(base): raise ValueError('Konfigurationspfad liegt außerhalb von BlockDeck.')
    previous=json.loads(config.read_text()) if config.exists() else {}
    previous['exclude_mods']=sorted(set(previous.get('exclude_mods',[])+SLUGS))
    previous['exclude_overrides']=sorted(set(previous.get('exclude_overrides',[])+['mods/'+name for name in FILES]))
    config.parent.mkdir(parents=True,exist_ok=True)
    temp=config.with_suffix('.tmp');temp.write_text(json.dumps(previous));temp.replace(config)
    target.mkdir(parents=True,exist_ok=True)
    moved=[]
    for name in FILES:
        source=folder/'mods'/name
        if not source.exists(): continue
        if source.is_symlink() or not source.resolve().is_relative_to(folder.resolve()): raise ValueError('Unsicherer Mod-Dateipfad.')
        destination=target/name
        index=1
        while destination.exists(): destination=target/(name+'.'+str(index));index+=1
        source.rename(destination); moved.append(name)
    return moved
def main():
    if os.geteuid()!=0: raise ValueError('Bitte mit sudo python3 repair-client-mods.py ausführen.')
    result=subprocess.run(['docker','inspect','-f','{{.State.Running}}','blockdeck-minecraft'],capture_output=True,text=True,timeout=15)
    if result.returncode==0 and result.stdout.strip()=='true': raise ValueError('Bitte den Minecraft-Server zuerst stoppen.')
    moved=repair(ROOT)
    print('Ausschlüsse für das aktuelle Pack gespeichert. Gesicherte Mod-Dateien: '+str(len(moved)))
    print('Dateien liegen unter /opt/blockdeck/disabled-client-mods. Welt und Spielgerät bleiben unverändert.')
    print('Im Dashboard jetzt Starten wählen. Nicht nur Neustart.')
if __name__=='__main__':
    try:main()
    except (ValueError,OSError) as e:print(str(e));raise SystemExit(1)
