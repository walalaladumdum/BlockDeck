"""Read old/new Minecraft player storage and retain proven visitor identities."""
import json, re, time, uuid, subprocess
from pathlib import Path
from management import Manager

NAME=r'[A-Za-z0-9_]{1,16}'
UUID=r'[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}'
ONLINE_CACHE={}
ONLINE_CACHE_SECONDS=30

class Players(Manager):
    def read_json(self,path,limit=2*1024**2):
        if path.is_symlink():raise ValueError('Verknüpfung in den Spielerdaten.')
        if not path.is_file():return None
        if path.stat().st_size>limit:raise ValueError('Spielerdatendatei zu groß.')
        return json.loads(path.read_text(encoding='utf-8-sig'))
    def identities(self):
        directory=self.folder()/'.blockdeck';file=directory/'players.json'
        if directory.is_symlink() or file.is_symlink():raise ValueError('Unsicherer Verlaufspfad.')
        document=self.read_json(file,4*1024**2) or {};result={}
        if not isinstance(document,dict):return result
        for key,value in list(document.items())[:20000]:
            if not isinstance(value,dict):continue
            try:identifier=str(uuid.UUID(key))
            except ValueError:
                if not key.startswith('name:') or not re.fullmatch(NAME,key[5:]):continue
                identifier=key
            name=value.get('name');seen=value.get('last_observed')
            result[identifier]={'name':name if isinstance(name,str) and re.fullmatch(NAME,name) else None,'last_observed':seen if type(seen) in [float,int] and 0<seen<=time.time()+60 else None}
        return result
    def world_folders(self,level):
        root=self.folder();selected=self.safe(level,False);result={}
        def add(path,selected=False):
            try:
                relative=path.relative_to(root).as_posix();checked=self.safe(relative)
                if not checked.is_dir():return
                marker=checked/'level.dat'
                if selected or (marker.is_file() and not marker.is_symlink()) or any((checked/name).is_dir() for name in ['playerdata','players','stats']):result[str(checked.resolve())]=checked
            except (OSError,ValueError):return
        if selected.is_dir():add(selected,True)
        excluded={'libraries','mods','plugins','config','logs','cache','versions','assets','backups','snapshots','backup'}
        for index,path in enumerate(root.iterdir()):
            if index>=1000:break
            if path.name.startswith('.') or path.name in excluded or path.is_symlink() or not path.is_dir():continue
            add(path)
            if path.name in ['worlds','saves']:
                for child_index,child in enumerate(path.iterdir()):
                    if child_index>=100:break
                    if not child.name.startswith('.') and child.is_dir() and not child.is_symlink():add(child)
        return list(result.values())[:100]
    def online_players(self,force=False):
        if not self.running():return [],{},'Server gestoppt.',False
        cache_key=self.container_name()
        cached=ONLINE_CACHE.get(cache_key)
        if not force and cached and time.monotonic()-cached[0]<ONLINE_CACHE_SECONDS:
            return cached[1]
        for command in ['list','minecraft:list']:
            try:
                reply=self.run('docker','exec',self.container_name(),'rcon-cli',command,timeout=5);reply=re.sub(r'\x1b\[[0-9;]*m|§.','',reply)
                match=re.search(r'There are (\d+)(?: of a max of \d+|/\d+) players online:[ \t]*([^\r\n]*)',reply)
                if not match:continue
                online=[name.strip() for name in match[2].split(',') if name.strip()]
                # Older servers return the player names on a second line.
                if not online and int(match[1]):
                    tail=reply[match.end():].strip().splitlines()
                    if tail:online=[name.strip() for name in tail[0].split(',') if name.strip()]
                if len(online)!=int(match[1]) or any(not re.fullmatch(NAME,name) for name in online):continue
                pairs={}
                if online:
                    try:
                        raw=self.run('docker','exec',self.container_name(),'rcon-cli','minecraft:list uuids',timeout=5)
                        for name,identifier in re.findall(r'('+NAME+r')\s*\(('+UUID+r')\)',raw):
                            if name in online:pairs[str(uuid.UUID(identifier))]=name
                    except (OSError,ValueError,subprocess.TimeoutExpired):pass
                result=(online,pairs,'',True);ONLINE_CACHE[cache_key]=(time.monotonic(),result);return result
            except (OSError,ValueError,subprocess.TimeoutExpired):pass
        result=(None,{},'Online-Liste noch nicht verfügbar. Serverstart und Konsole prüfen.',True);ONLINE_CACHE[cache_key]=(time.monotonic(),result);return result
    def collect(self,force=False):
        folder=self.folder();online,online_names,message,running=self.online_players(force);notes=[];names={};rows={}
        try:stored=self.identities()
        except (OSError,ValueError):stored={};notes.append('Gespeicherter Besucherverlauf konnte nicht gelesen werden.')
        for identifier,value in stored.items():
            if not identifier.startswith('name:') and value['name']:names[identifier]=value['name']
        try:
            cache=self.read_json(self.safe('usercache.json',False))
            for entry in cache[:20000] if isinstance(cache,list) else []:
                if isinstance(entry,dict) and re.fullmatch(NAME,str(entry.get('name',''))):
                    try:names[str(uuid.UUID(str(entry.get('uuid',''))))]=entry['name']
                    except ValueError:pass
        except (OSError,ValueError):notes.append('Namenscache konnte nicht vollständig gelesen werden.')
        # Recover local names without querying an external player service.
        joined=set()
        try:
            log=self.safe('logs/latest.log',False)
            if log.is_file():
                with log.open('rb') as stream:stream.seek(max(0,log.stat().st_size-4*1024**2));text=stream.read(4*1024**2).decode('utf-8',errors='replace')
                for name,identifier in re.findall(r'UUID of player ('+NAME+r') is ('+UUID+r')',text):names[str(uuid.UUID(identifier))]=name
                for line in text.splitlines():
                    match=re.search(r'\]\s*:\s*('+NAME+r') joined the game\s*$',line)
                    if match:joined.add(match[1])
        except (OSError,ValueError):pass
        names.update(online_names)
        try:level=self.world_name()
        except ValueError:raise ValueError('Unsicherer Weltpfad.')
        active=self.safe(level,False).resolve()
        worlds=self.world_folders(level)
        if not active.is_dir():
            matches=[path for path in worlds if path.name==Path(level).name]
            if len(matches)==1:active=matches[0].resolve()
        def row(identifier,name=None):
            if identifier not in rows:rows[identifier]={'uuid':None if identifier.startswith('name:') else identifier,'name':name or names.get(identifier),'worlds':{},'last_observed':stored.get(identifier,{}).get('last_observed')}
            return rows[identifier]
        for identifier,value in stored.items():row(identifier,value['name'])
        read_count=0;bad_stats=0
        for world in worlds:
            world_name=world.relative_to(folder).as_posix()
            for relative,suffix,is_stats in [('playerdata','.dat',False),('players/data','.dat',False),('stats','.json',True),('players/stats','.json',True)]:
                try:directory=self.safe(world_name+'/'+relative,False)
                except ValueError:notes.append('Ein verknüpfter Spielerdatenordner wurde übersprungen.');continue
                if not directory.is_dir():continue
                for path in directory.iterdir():
                    if read_count>=20000:break
                    if path.suffix!=suffix or path.is_symlink() or not path.is_file():continue
                    try:identifier=str(uuid.UUID(path.stem));name=names.get(identifier)
                    except ValueError:
                        if not re.fullmatch(NAME,path.stem):continue
                        name=path.stem;identifier='name:'+name
                    read_count+=1;player=row(identifier,name)
                    if is_stats:
                        try:
                            data=self.read_json(path)
                            if not isinstance(data,dict):raise ValueError('Ungültige Statistik.')
                            custom=data.get('stats',{}).get('minecraft:custom',{})
                            if not isinstance(custom,dict):raise ValueError('Ungültige Statistik.')
                            def number(key,legacy=None):
                                value=custom.get(key,data.get(legacy) if isinstance(data,dict) and legacy else None)
                                return value if type(value) is int and 0<=value<=2**63-1 else None
                            ticks=number('minecraft:play_time')
                            if ticks is None:ticks=number('minecraft:play_one_minute','stat.playOneMinute')
                            saved=path.stat().st_mtime
                            detail={'name':world_name,'active':world.resolve()==active,'playtime_seconds':ticks/20 if ticks is not None else None,'deaths':number('minecraft:deaths','stat.deaths'),'mob_kills':number('minecraft:mob_kills','stat.mobKills'),'player_kills':number('minecraft:player_kills','stat.playerKills'),'last_saved':saved}
                            previous=player['worlds'].get(world_name)
                            if not previous or saved>=previous['last_saved']:player['worlds'][world_name]=detail
                        except (OSError,ValueError,AttributeError):bad_stats+=1
        if read_count>=20000:notes.append('Anzeige auf 20.000 Spielerdatendateien begrenzt.')
        if bad_stats:notes.append(str(bad_stats)+' Statistikdateien konnten noch nicht gelesen werden.')
        for name in set(online or [])|joined:
            identifier=next((key for key,value in names.items() if value==name),'name:'+name);player=row(identifier,name)
            if name in (online or []):player['last_observed']=time.time()
        # UUID-backed rows take precedence over old name-only observations.
        known_names={names.get(identifier) or value.get('name') for identifier,value in rows.items() if not identifier.startswith('name:')}
        for identifier in list(rows):
            if identifier.startswith('name:') and rows[identifier]['name'] in known_names:rows.pop(identifier)
        history=[];updated={}
        for identifier,player in list(rows.items())[:20000]:
            if not identifier.startswith('name:'):player['name']=names.get(identifier) or player['name']
            details=list(player['worlds'].values());details.sort(key=lambda item:(not item['active'],item['name']))
            primary=next((item for item in details if item['active']),None) or (max(details,key=lambda item:item['playtime_seconds'] if item['playtime_seconds'] is not None else -1) if details else {})
            player.update(online=player['name'] in online if online is not None else None,worlds=details,playtime_world=primary.get('name'),**{key:primary.get(key) for key in ['playtime_seconds','deaths','mob_kills','player_kills','last_saved']})
            history.append(player);old=stored.get(identifier,{})
            seen=player['last_observed']
            if seen and old.get('last_observed') and seen-old['last_observed']<60:seen=old['last_observed']
            updated[identifier]={'name':player['name'],'last_observed':seen}
        if updated!=stored:
            try:
                directory=folder/'.blockdeck'
                if directory.is_symlink():raise ValueError('Unsicherer Verlaufspfad.')
                directory.mkdir(exist_ok=True);self.owned(directory);self.write_bytes(directory/'players.json',json.dumps(updated).encode('utf-8'))
            except (OSError,ValueError):notes.append('Besucherverlauf konnte nicht dauerhaft gespeichert werden.')
        return {'profile_id':self.registry().current()['id'] if self.registry().exists() else None,'online':online,'running':running,'message':message,'history':sorted(history,key=lambda item:(not item['online'],(item['name'] or item['uuid']).casefold())),'notes':notes,'world':level,'history_scope':'instance','stats_note':'Gespeicherte Weltstatistiken; Spielzeit wird nicht über kopierte oder verschiedene Welten addiert.'}

def players(namespace,force=False):return Players(namespace).collect(force)
