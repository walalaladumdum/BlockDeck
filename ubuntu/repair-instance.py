#!/usr/bin/env python3
"""User-level repair for the three client mods found in the Claws of Berk crash."""
import argparse,json
from pathlib import Path
FILES=['torohealth-1.18-forge-2.jar','Fastquit-3.0.2+1.18.2forge.jar','EnhancedBlockEntities-Reforged-1.18.2-0.8.0.jar']
SLUGS=['torohealth-damage-indicators','fastquit-forge','enhanced-block-entities-reforged-unofficial']
def repair(folder,base=Path('/data/minecraft'),provider='curseforge'):
    if provider not in ['curseforge','modrinth']:raise ValueError('Unbekannter Modpack-Anbieter.')
    folder=Path(folder)
    if folder.is_symlink() or not folder.is_dir() or folder.resolve().parent!=base.resolve():raise ValueError('Bitte einen vorhandenen Instanzordner direkt unter /data/minecraft angeben, keine symbolische Verknüpfung.')
    folder=folder.resolve();mods=folder/'mods';config=folder/('.blockdeck/'+provider+'-exclusions.json');backup=folder/'.blockdeck/disabled-client-mods'
    for p in [mods,config,backup]:
        if p.is_symlink() or not p.resolve().is_relative_to(folder):raise ValueError('Unsicherer Instanzpfad.')
    previously_repaired=all((backup/name).is_file() for name in FILES)
    if not any((mods/name).is_file() for name in FILES) and not config.exists() and not previously_repaired:raise ValueError('Keine der drei betroffenen Mod-Dateien gefunden. Bitte den richtigen Instanzordner auswählen.')
    d=json.loads(config.read_text()) if config.exists() else {}
    key,values=('exclude_mods',SLUGS) if provider=='curseforge' else ('exclude_files',FILES)
    d[key]=sorted(set(d.get(key,[])+values));d['exclude_overrides']=sorted(set(d.get('exclude_overrides',[])+['mods/'+name for name in FILES]))
    backup.mkdir(parents=True,exist_ok=True);temp=config.with_suffix('.tmp')
    if temp.is_symlink():raise ValueError('Unsichere temporäre Datei.')
    temp.write_text(json.dumps(d));temp.replace(config)
    for name in FILES:
        source=mods/name
        if not source.exists():continue
        if source.is_symlink():raise ValueError('Symbolische Mod-Datei nicht erlaubt.')
        target=backup/name;i=1
        while target.exists():target=backup/(name+'.'+str(i));i+=1
        source.rename(target)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--instance',required=True);parser.add_argument('--provider',choices=['curseforge','modrinth'],default='curseforge');args=parser.parse_args()
    print('Nur für die drei Client-Mods aus deinem Claws-of-Berk-1.18.2-Protokoll verwenden.')
    if input('Ist jeder Server für diese Instanz gestoppt? Tippe JA: ')!='JA':raise ValueError('Abgebrochen.')
    repair(Path(args.instance),provider=args.provider);print('Client-Mods innerhalb der Instanz gesichert und Ausschlüsse für '+args.provider+' gespeichert. Welt bleibt erhalten.')
    print('BlockDeck muss diese Instanz verwenden. Dann im Dashboard Starten wählen.')
if __name__=='__main__':
    try:main()
    except (ValueError,OSError) as e:print(str(e));raise SystemExit(1)
