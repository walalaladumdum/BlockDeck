"""Profile-scoped world, file, player and maintenance tools for BlockDeck."""
import hashlib, io, ipaddress, json, os, re, secrets, shutil, stat, subprocess, tarfile, tempfile, time, zipfile
import urllib.request, urllib.error
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, urlsplit, quote

TEXT_SUFFIXES={'.json','.properties','.toml','.cfg','.conf','.txt','.yml','.yaml','.ini','.xml','.snbt','.mcmeta'}
BLOCKED={'token','rcon.env','curseforge.key','sessions.json','runtime-secrets'}
MAX_UPLOAD=256*1024*1024
MAX_WORLD=2*1024**3
ACTIVE_EXPORTS=set()
def minecraft_address(address,port):
    return address if int(port)==25565 else address+':'+str(port)

def export_in_progress(path):
    target=Path(path).resolve()
    return any(target==source or source.is_relative_to(target) for source in ACTIVE_EXPORTS)

class Manager:
    def __init__(self,namespace):self.a=namespace
    def __getattr__(self,name):return self.a[name]
    def current(self):
        self.ensure_profiles();return self.registry().current()
    def folder(self):return self.data_dir().resolve()
    def owned(self,path):
        owner=self.folder().stat()
        if hasattr(os,'chown'):os.chown(path,owner.st_uid,owner.st_gid)
    def safe(self,value='',must_exist=True):
        if not isinstance(value,str) or len(value)>600 or '\\' in value or any(ord(c)<32 for c in value):raise ValueError('Ungültiger Pfad.')
        parts=PurePosixPath(value).parts
        if PurePosixPath(value).is_absolute() or ':' in value or any(p in ['.','..'] or p.startswith('.') or p in BLOCKED for p in parts):raise ValueError('Dieser Pfad ist nicht freigegeben.')
        folder=self.folder();target=folder
        for part in parts:
            target=target/part
            if target.is_symlink():raise ValueError('Symbolische Verknüpfungen werden nicht geöffnet.')
        if not target.resolve().is_relative_to(folder):raise ValueError('Pfad außerhalb der Instanz.')
        if must_exist and not target.exists():raise ValueError('Datei oder Ordner nicht gefunden.')
        return target
    def stopped_folder(self):
        item=self.current();folder=self.folder()
        self.snapshot_stopped(item,folder)
        return folder
    def write_bytes(self,path,raw):
        temp=path.parent/('.blockdeck-edit-'+secrets.token_hex(8))
        try:
            with temp.open('xb') as stream:stream.write(raw)
            os.chmod(temp,0o644);self.owned(temp);temp.replace(path)
        finally:temp.unlink(missing_ok=True)
    def properties(self):
        path=self.safe('server.properties',False)
        if path.exists() and (not path.is_file() or path.stat().st_size>1024*1024):raise ValueError('server.properties ist zu groß.')
        return path.read_text(encoding='iso-8859-1') if path.exists() else ''
    def world_name(self):
        value='world'
        for line in self.properties().splitlines():
            match=re.match(r'^\s*level-name(?:\s*[=:]\s*|\s+)(.*?)\s*$',line)
            if match:value=match[1]
        self.safe(value,False)
        if not value:raise ValueError('Ungültiger Weltname.')
        return value
    def set_world(self,name):
        text=self.properties();lines=[]
        for line in text.splitlines():
            if not re.match(r'^\s*level-name(?:\s*[=:]|\s+)',line):lines.append(line)
        lines.append('level-name='+name)
        self.write_bytes(self.safe('server.properties',False),('\n'.join(lines)+'\n').encode('iso-8859-1'))
    def world_slug(self,name):
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}',name):raise ValueError('Weltname: 1 bis 80 Buchstaben, Ziffern, - oder _.')
        return name
    def instance_plan(self,request):
        name=request.get('folder')
        if not isinstance(name,str) or not name or len(name)>180 or name.startswith('.') or any(c in name for c in '/\\:') or any(ord(c)<32 for c in name):raise ValueError('Ungültiger Instanzordner.')
        if not self.INSTANCES.is_dir() or self.INSTANCES.is_symlink() or not os.path.ismount(self.INSTANCES.parent):raise ValueError('/data muss eingehängt und /data/minecraft vorhanden sein.')
        target=self.INSTANCES/name
        if target.is_symlink() or (target.exists() and not target.is_dir()):raise ValueError('Der Pfad ist keine sichere Instanz.')
        if not target.exists():return {'exists':False}
        folder=self.instance_dir(name);self.ensure_profiles()
        item=next((p for p in self.registry().read()['items'] if Path(p['folder']).resolve()==folder.resolve()),None)
        detection_error=''
        try:detected=self.detect_instance(folder)
        except (OSError,ValueError,TypeError,AttributeError) as error:
            detection_error=str(error);detected={'settings':{},'message':'Instanzdateien konnten nicht gelesen werden: '+str(error)}
        slug=re.sub(r'[^a-z0-9_-]+','-',name.lower()).strip('-_')[:70] or 'instanz'
        alternative=next((slug+'-'+str(index) for index in range(2,1000) if not (self.INSTANCES/(slug+'-'+str(index))).exists() and not (self.INSTANCES/(slug+'-'+str(index))).is_symlink()),None)
        return {'exists':True,'folder':name,'alternative':alternative,'existing_profile':{'id':item['id'],'name':item['name']} if item else None,'detected':detected,'detection_error':detection_error}
    def import_one_instance(self,request):
        if request.get('confirm') is not True:raise ValueError('Import bitte bestätigen.')
        plan=self.instance_plan(request)
        if not plan['exists']:raise ValueError('Der Ordner existiert nicht mehr. Bitte neu prüfen.')
        if plan['existing_profile']:
            item=self.activate_profile(plan['existing_profile']['id']);return {'message':'Vorhandenes Profil ausgewählt: '+item['name'],'id':item['id']}
        if plan.get('detection_error'):raise ValueError('Import angehalten: '+plan['detection_error']+'. Eine neue Instanz in einem anderen Ordner kann trotzdem angelegt werden.')
        folder=self.instance_dir(request['folder'])
        self.snapshot_stopped({'container':'blockdeck-'+secrets.token_hex(6)},folder)
        values=dict(self.validate(request.get('settings',{})));values.update(plan['detected']['settings'])
        pack=self.instance_pack_record(folder)
        if pack:values.update(version=pack['game_version'],loader=pack['loader'])
        values=self.apply_pack_memory(pack if pack is not None else {},values,self.memory_recommendation(folder))
        name=request.get('name') or folder.name[:80]
        if not isinstance(name,str) or not 1<=len(name.strip())<=80 or any(ord(c)<32 for c in name):raise ValueError('Ungültiger Profilname.')
        if len(self.registry().read()['items'])>=30:raise ValueError('Maximal 30 Profile möglich.')
        self.instance_settings(folder,values)
        item=self.registry().add(name,values,pack,folder,select=False);self.update_profile_fields(item['id'],backup_interval_hours=3);self.activate_profile(item['id'])
        return {'message':'Vorhandene Instanz importiert. Mods und Welten wurden nicht verändert.','id':item['id']}
    def worlds(self):
        current=self.world_name();items=[]
        for path in sorted(self.folder().iterdir(),key=lambda p:p.name.casefold()):
            if path.name.startswith('.') or path.is_symlink() or not path.is_dir():continue
            marker=path/'level.dat'
            if marker.is_file() and not marker.is_symlink():items.append({'name':path.name,'active':path.name==current})
        return {'active':current,'worlds':items,'running':self.running(self.current()['container'])}
    def change_world(self,request):
        self.stopped_folder()
        if request.get('confirm') is not True:raise ValueError('Weltwechsel bitte bestätigen.')
        name=self.world_slug(request.get('name'));target=self.safe(name,False)
        if request.get('create'):
            if target.exists():raise ValueError('Dieser Weltordner existiert bereits.')
        elif not target.is_dir() or not (target/'level.dat').is_file() or (target/'level.dat').is_symlink():raise ValueError('Keine Minecraft-Welt mit level.dat gefunden.')
        self.snapshot_create(self.current(),'_vor-weltwechsel')
        self.set_world(name)
        return {'message':'Gesichert und Welt ausgewählt. Beim nächsten Start wird '+name+(' neu erstellt.' if request.get('create') else ' geladen.')}
    def upload_world(self,name,raw):
        folder=self.stopped_folder();name=self.world_slug(name);target=self.safe(name,False)
        if target.exists():raise ValueError('Dieser Weltordner existiert bereits. Bitte einen neuen Namen wählen.')
        try:archive=zipfile.ZipFile(io.BytesIO(raw))
        except zipfile.BadZipFile:raise ValueError('Bitte eine gültige ZIP-Datei mit der Welt hochladen.')
        with archive:
            entries=archive.infolist()
            if len(entries)>50000:raise ValueError('ZIP enthält zu viele Dateien (maximal 50.000).')
            size=sum(entry.file_size for entry in entries)
            if size>MAX_WORLD:raise ValueError('Entpackte Welt ist zu groß (maximal 2 GiB).')
            if shutil.disk_usage(folder).free<size+512*1024**2:raise ValueError('Zu wenig freier Speicher zum Entpacken.')
            names=set()
            for entry in entries:
                path=PurePosixPath(entry.filename);mode=entry.external_attr>>16
                if not entry.filename or '\\' in entry.filename or ':' in entry.filename or path.is_absolute() or any(p in ['.','..'] or p.startswith('.') for p in path.parts) or any(ord(c)<32 for c in entry.filename):raise ValueError('ZIP enthält einen unsicheren Dateipfad.')
                if stat.S_IFMT(mode) not in [0,stat.S_IFREG,stat.S_IFDIR] or entry.flag_bits&1:raise ValueError('Verknüpfungen, Spezialdateien und verschlüsselte ZIPs werden nicht importiert.')
                if entry.filename.rstrip('/') in names:raise ValueError('Doppelte Pfade im ZIP.')
                names.add(entry.filename.rstrip('/'))
            roots=[PurePosixPath(e.filename).parent for e in entries if not e.is_dir() and PurePosixPath(e.filename).name=='level.dat']
            if len(roots)!=1:raise ValueError('ZIP muss genau eine Welt mit level.dat enthalten.')
            prefix=roots[0]
            if any(not PurePosixPath(e.filename).is_relative_to(prefix) for e in entries if not e.is_dir()):raise ValueError('ZIP enthält zusätzliche Dateien außerhalb der Welt.')
            self.snapshot_create(self.current(),'_vor-weltimport')
            stage=folder/('.blockdeck-world-'+secrets.token_hex(8));stage.mkdir();self.owned(stage)
            try:
                for entry in entries:
                    path=PurePosixPath(entry.filename)
                    if not path.is_relative_to(prefix):continue
                    relative=path.relative_to(prefix)
                    if not relative.parts:continue
                    dest=stage.joinpath(*relative.parts)
                    if entry.is_dir():dest.mkdir(parents=True,exist_ok=True)
                    else:
                        dest.parent.mkdir(parents=True,exist_ok=True)
                        with archive.open(entry) as source,dest.open('xb') as output:shutil.copyfileobj(source,output,1024*1024)
                for parent,dirs,files in os.walk(stage):
                    self.owned(parent);os.chmod(parent,0o755)
                    for filename in files:self.owned(Path(parent)/filename);os.chmod(Path(parent)/filename,0o644)
                stage.rename(target);self.set_world(name)
            finally:
                # Only the random staging directory created above is removed.
                if stage.exists():
                    if stage.is_symlink() or stage.resolve().parent!=folder or not stage.name.startswith('.blockdeck-world-'):raise ValueError('Unsicherer temporärer Importpfad.')
                    shutil.rmtree(stage)
        return {'message':'Welt importiert und ausgewählt. Vorherige Welt bleibt erhalten. Jetzt den Server starten.'}
    def files(self,value=''):
        folder=self.safe(value)
        if not folder.is_dir():raise ValueError('Kein Ordner.')
        entries=[];limited=False
        for index,path in enumerate(folder.iterdir()):
            if index>=3000:limited=True;break
            if path.name.startswith('.') or path.name in BLOCKED or path.is_symlink():continue
            entries.append({'name':path.name,'directory':path.is_dir(),'size':path.stat().st_size if path.is_file() else None,'editable':path.is_file() and path.suffix.lower() in TEXT_SUFFIXES and path.stat().st_size<=1024*1024})
        return {'path':value,'entries':sorted(entries,key=lambda p:(not p['directory'],p['name'].casefold())),'limited':limited}
    def read_file(self,value):
        path=self.safe(value)
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES or path.stat().st_size>1024*1024:raise ValueError('Nur Konfigurations- und Textdateien bis 1 MiB können bearbeitet werden.')
        raw=path.read_bytes();encoding='iso-8859-1' if path.name=='server.properties' else 'utf-8'
        try:text=raw.decode(encoding)
        except UnicodeDecodeError:raise ValueError('Keine unterstützte Textdatei.')
        return {'path':value,'text':text,'revision':hashlib.sha256(raw).hexdigest()}
    def save_file(self,request):
        folder=self.stopped_folder();value=request.get('path');path=self.safe(value);current=self.read_file(value)
        if current['revision']!=request.get('revision'):raise ValueError('Datei wurde inzwischen geändert. Bitte neu öffnen.')
        text=request.get('text')
        if not isinstance(text,str) or len(text.encode('utf-8'))>1024*1024 or '\x00' in text:raise ValueError('Ungültiger Text oder Datei zu groß.')
        settings_update=None
        if path==folder/'server.properties':
            # World changes must use the dedicated backed-up operation.
            def level(content):
                result='world'
                for line in content.splitlines():
                    match=re.match(r'^\s*level-name(?:\s*[=:]\s*|\s+)(.*?)\s*$',line)
                    if match:result=match[1]
                return result
            if level(text)!=level(current['text']):raise ValueError('Die Welt bitte unter Welten wechseln; dort wird vorher gesichert.')
            try:raw=text.encode('iso-8859-1')
            except UnicodeEncodeError:raise ValueError('In server.properties besondere Zeichen als Unicode-Escape (\\uXXXX) eintragen.')
            # These properties are also represented by the ordinary settings form.
            settings_update=dict(self.settings())
            mappings={'gamemode':'gamemode','difficulty':'difficulty','max-players':'max_players','view-distance':'view_distance'}
            for line in text.splitlines():
                match=re.match(r'^\s*([A-Za-z-]+)(?:\s*[=:]\s*|\s+)(.*?)\s*$',line)
                if match and match[1] in mappings:settings_update[mappings[match[1]]]=match[2]
            self.validate(settings_update)
        else:
            raw=text.encode('utf-8')
            if path.suffix.lower()=='.json':json.loads(text)
            if path==folder/'blockdeck-instance.json':
                document=json.loads(text)
                if not isinstance(document,dict) or document.get('schema')!=1:raise ValueError('Ungültige Instanzkonfiguration.')
                self.validate(document.get('settings',{}))
                policy=document.get('modpack_updates','auto')
                if type(policy) is not bool and policy!='auto':raise ValueError('Ungültige Einstellung modpack_updates.')
                settings_update=self.validate(document['settings'])
                pack=self.modpack()
                if pack and (settings_update['version']!=pack['game_version'] or settings_update['loader']!=pack['loader']):raise ValueError('Minecraft und Loader müssen zum verwalteten Modpack passen.')
        backups=folder/'.blockdeck/file-backups'
        if (folder/'.blockdeck').is_symlink() or backups.is_symlink():raise ValueError('Unsicherer Pfad für die Dateisicherung.')
        backups.mkdir(parents=True,exist_ok=True);self.owned(backups);self.owned(backups.parent)
        backup=backups/(str(time.time_ns())+'-'+secrets.token_hex(4)+'.bak');backup.write_bytes(path.read_bytes());os.chmod(backup,0o600);self.owned(backup)
        # Keep the last 30 small editor copies, independently of world backups.
        for old in sorted(backups.glob('*.bak'))[:-30]:
            if old.is_file() and not old.is_symlink():old.unlink()
        self.write_bytes(path,raw)
        if settings_update is not None:
            self.atomic_json('settings.json',settings_update)
            if path==folder/'server.properties':self.instance_settings(folder,settings_update)
        return {'message':'Datei gespeichert. Die vorherige Fassung liegt als Dateisicherung vor. Änderungen gelten beim nächsten Start.'}
    def upload_file(self,value,raw):
        self.stopped_folder();path=self.safe(value,False)
        if path.exists() or not path.parent.is_dir() or path.name=='server.properties' or path.suffix.lower() not in TEXT_SUFFIXES|{'.jar','.png'}:raise ValueError('Nur neue Konfigurationsdateien, JARs und PNGs in vorhandene Ordner hochladen.')
        if len(raw)>50*1024**2:raise ValueError('Datei zu groß (maximal 50 MiB).')
        if path.suffix.lower()=='.jar' and self.modpack() and 'mods' in path.relative_to(self.folder()).parts:raise ValueError('Die Mods eines verwalteten Modpacks werden vom Pack verwaltet.')
        if path.suffix.lower()=='.jar' and not zipfile.is_zipfile(io.BytesIO(raw)):raise ValueError('Keine gültige JAR-Datei.')
        if path.suffix.lower()=='.json':json.loads(raw.decode('utf-8'))
        self.write_bytes(path,raw);return {'message':'Datei hochgeladen.'}
    def players_action(self,request):
        name=request.get('name');action=request.get('action')
        if action in ['whitelist_on','whitelist_off']:
            if request.get('confirm') is not True:raise ValueError('Whitelist-Änderung bitte bestätigen.')
            if not self.running(self.current()['container']):raise ValueError('Der Server muss für diese Aktion laufen.')
            reply=self.run('docker','exec',self.current()['container'],'rcon-cli','whitelist '+('on' if action=='whitelist_on' else 'off'),timeout=15)
            return {'message':reply.strip() or 'Befehl gesendet.'}
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_]{1,16}',name):raise ValueError('Ungültiger Spielername.')
        actions={'whitelist_add':'whitelist add','whitelist_remove':'whitelist remove','op':'op','deop':'deop','kick':'kick','ban':'ban','pardon':'pardon'}
        if action not in actions or request.get('confirm') is not True:raise ValueError('Spieleraktion bitte bestätigen.')
        if not self.running(self.current()['container']):raise ValueError('Für Spieleraktionen muss der Server laufen und bereit sein.')
        result=self.run('docker','exec',self.current()['container'],'rcon-cli',actions[action]+' '+name,timeout=15)
        return {'message':result.strip() or 'Befehl gesendet.'}
    def player_access(self):
        enabled=False
        for line in self.properties().splitlines():
            match=re.match(r'^\s*white-list(?:\s*[=:]\s*|\s+)(.*?)\s*$',line)
            if match:enabled=match[1].lower()=='true'
        result={'whitelist_enabled':enabled}
        for key,filename in [('whitelist','whitelist.json'),('operators','ops.json'),('banned','banned-players.json')]:
            path=self.safe(filename,False);names=[]
            if path.is_file() and path.stat().st_size<=2*1024**2:
                try:
                    values=json.loads(path.read_text(encoding='utf-8'))
                    for entry in values[:20000] if isinstance(values,list) else []:
                        if isinstance(entry,dict) and re.fullmatch(r'[A-Za-z0-9_]{1,16}',str(entry.get('name',''))):names.append(entry['name'])
                except (OSError,ValueError):pass
            result[key]=sorted(set(names),key=str.casefold)
        return result
    def addresses(self):
        lan=[];tailscale=[]
        try:
            raw=self.run('ip','-j','-4','addr','show','up',timeout=5)
            for interface in json.loads(raw):
                name=interface.get('ifname','')
                if name.startswith(('lo','docker','br-','veth','virbr','tailscale')):continue
                for info in interface.get('addr_info',[]):
                    address=info.get('local','');ip=ipaddress.ip_address(address)
                    if info.get('scope')=='global' and ip.version==4 and ip.is_private and not ip.is_loopback and not ip.is_link_local:lan.append(address)
        except (ValueError,OSError,subprocess.TimeoutExpired):pass
        try:
            for line in self.run('tailscale','ip','-4',timeout=5).splitlines():
                ip=ipaddress.ip_address(line.strip())
                if ip.version==4:tailscale.append(str(ip))
        except (ValueError,OSError,subprocess.TimeoutExpired):pass
        port=self.current()['port']
        playit=self.playit_tunnel_addresses().get(int(port))
        item=self.current();pack=item.get('modpack');loader=pack['loader'] if pack else item['settings']['loader']
        voicechat=self.detect_simple_voicechat(self.folder(),loader)
        playit_voicechat=self.playit_tunnel_addresses('udp').get(int(port))
        return {'lan':[minecraft_address(address,port) for address in sorted(set(lan))],'tailscale':[minecraft_address(address,port) for address in sorted(set(tailscale))],'playit':[playit] if playit else [],'voicechat_detected':voicechat['installed'],'voicechat':[playit_voicechat] if voicechat['installed'] and playit_voicechat else []}
    def playit_external_test(self):
        item=self.current()
        if not self.running(item['container']):raise ValueError('Starte den Server zuerst, bevor du den Zugang von außen prüfst.')
        address=self.playit_tunnel_addresses().get(int(item['port']))
        host_pattern=r'(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(?:\.(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?))*'
        match=re.fullmatch('('+host_pattern+r')(?:\:([0-9]{1,5}))?',address) if isinstance(address,str) else None
        if not match or (match.group(2) and not 1<=int(match.group(2))<=65535):raise ValueError('Für dieses Profil wurde keine gültige Playit-Adresse gefunden.')
        url='https://api.mcsrvstat.us/3/'+quote(address,safe=':')
        request=urllib.request.Request(url,headers={'User-Agent':'BlockDeck/2.1 (Minecraft server manager)'})
        try:
            with urllib.request.urlopen(request,timeout=10) as response:data=json.loads(response.read(1_000_000))
        except (OSError,ValueError,urllib.error.URLError) as error:
            raise ValueError('Der externe Prüfdienst ist momentan nicht erreichbar. Bitte später erneut versuchen.') from error
        if not isinstance(data,dict) or data.get('online') is not True:raise ValueError('Der externe Prüfdienst erreicht den Server über Playit nicht. Prüfe, ob der Server läuft und der Tunnel auf Port '+str(item['port'])+' zeigt.')
        players=data.get('players',{}) if isinstance(data.get('players'),dict) else {}
        return {'online':True,'address':address,'players_online':players.get('online'),'players_max':players.get('max'),'version':str(data.get('version',''))[:80]}
    def status(self):
        item=self.current();container=self.inspect_container(item['container']);result={'state':'stopped','label':'Gestoppt','restarts':0,'detail':'Server ist gestoppt.'}
        if not container:return result
        state=container.get('State',{});count=container.get('RestartCount',0);result['restarts']=count
        if state.get('OOMKilled'):result.update(state='crashed',label='Abgestürzt',detail='Docker meldet Speichermangel.')
        elif state.get('Restarting'):result.update(state='crash_loop',label='Neustartschleife' if count>=3 else 'Neustart',detail='Docker versucht den Server erneut zu starten.')
        elif state.get('Running'):
            result.update(state='starting',label='Startet',detail='Minecraft ist noch nicht als spielbereit bestätigt.')
            try:
                started=datetime.fromisoformat(state.get('StartedAt','').replace('Z','+00:00')).timestamp()
                if time.time()-started>300:result.update(state='unknown',label='Bereitschaft unbekannt',detail='Container läuft, aber Minecraft antwortet noch nicht auf die Abfrage. Konsole prüfen.')
                if count>=3 and time.time()-started<120:result.update(state='crash_loop',label='Mögliche Neustartschleife',detail='Mehrere Neustarts und erst kurz laufend. Konsole prüfen.')
            except ValueError:pass
            health=state.get('Health',{}).get('Status')
            if health=='healthy':result.update(state='ready',label='Spielbereit',detail='Docker bestätigt, dass Minecraft erreichbar ist.')
            elif health=='unhealthy':result.update(state='unknown',label='Bereitschaft unbekannt',detail='Docker-Gesundheitsprüfung meldet Minecraft noch nicht als erreichbar.')
            paused=Path(item.get('folder',''))/'.paused'
            if not paused.is_symlink() and paused.is_file():result.update(state='paused',label='Pausiert bei Leerlauf',detail='Wird bei einem Verbindungsversuch wieder aufgeweckt.')
        elif state.get('Status')=='exited' and state.get('ExitCode',0)!=0:result.update(state='crashed',label='Abgestürzt',detail='Prozess mit Fehlercode '+str(state['ExitCode'])+' beendet.')
        return result
    def overview(self):
        item=self.current();usage=shutil.disk_usage(self.folder());result={'profile_id':item['id'],'storage':{'total':usage.total,'used':usage.used,'free':usage.free},'restart':self.restart_info(item),'errors':[]}
        try:result['status']=self.status()
        except (ValueError,OSError,subprocess.TimeoutExpired):result['status']={'state':'unknown','label':'Status unbekannt','detail':'Docker-Status konnte nicht abgefragt werden.'}
        result['addresses']=self.addresses()
        try:result['player_access']=self.player_access()
        except (ValueError,OSError):result['player_access']=None
        return result
    def restart_info(self,item):
        return {'daily_at':item.get('restart_daily_at',''),'empty_only':item.get('restart_empty_only',True),'pending':bool(item.get('restart_pending_at')),'error':item.get('restart_error',''),'last':item.get('restart_last',None),'timezone':datetime.now().astimezone().tzname()}
    def cancel_pending_restart(self):
        item=self.current()
        if item.get('restart_pending_at'):self.update_profile_fields(item['id'],restart_pending_at=None,restart_daily_done=datetime.now().astimezone().date().isoformat(),restart_error='')
    def schedule(self,request):
        at=request.get('daily_at','');empty=request.get('empty_only',True)
        if not isinstance(at,str) or (at and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',at)) or type(empty) is not bool:raise ValueError('Ungültiger Neustart-Zeitplan.')
        item=self.current()
        if item.get('restart_pending_at') and self.running(item['container']):
            try:self.run('docker','exec',item['container'],'rcon-cli','say Geplanter Neustart wurde abgebrochen.',timeout=5)
            except (ValueError,OSError,subprocess.TimeoutExpired):pass
        self.update_profile_fields(item['id'],restart_daily_at=at,restart_empty_only=empty,restart_pending_at=None,restart_error='',restart_last_attempt=0,restart_daily_done=datetime.now().astimezone().date().isoformat())
        return {'message':'Neustart-Zeitplan gespeichert. Er gilt ab dem nächsten Tag.'}
    def restart_tick(self,now=None):
        if not self.registry().exists():return
        now=now or datetime.now().astimezone();stamp=now.timestamp()
        for item in self.registry().read()['items']:
            at=item.get('restart_daily_at','')
            if not at or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',at):continue
            if item.get('restart_daily_done')==now.date().isoformat() or now.strftime('%H:%M')<at:continue
            try:is_running=self.running(item['container'])
            except (OSError,ValueError,subprocess.TimeoutExpired):continue
            if not is_running:
                self.update_profile_fields(item['id'],restart_pending_at=None,restart_daily_done=now.date().isoformat());continue
            if stamp-item.get('restart_last_attempt',0)<60:continue
            try:
                # RCON availability and an exact list are prerequisites; never assume empty.
                reply=self.run('docker','exec',item['container'],'rcon-cli','list',timeout=5)
                match=re.search(r'There are (\d+) of a max of \d+ players online:',reply)
                if not match:raise ValueError('Spielerzahl für den Neustart nicht verfügbar.')
                pending=item.get('restart_pending_at')
                if item.get('restart_empty_only',True) and int(match[1])>0:
                    if pending:self.run('docker','exec',item['container'],'rcon-cli','say Neustart verschoben: Spieler sind online.',timeout=5)
                    self.update_profile_fields(item['id'],restart_pending_at=None,restart_error='Wartet, bis niemand online ist.');continue
                if not pending:
                    self.run('docker','exec',item['container'],'rcon-cli','say Geplanter Neustart in 60 Sekunden.',timeout=5)
                    self.update_profile_fields(item['id'],restart_pending_at=stamp,restart_error='');continue
                if stamp-pending<60:continue
                self.update_profile_fields(item['id'],restart_last_attempt=stamp)
                # Existing persistent container configuration remains unchanged.
                self.run('docker','restart','-t','60',item['container'],timeout=90)
                self.update_profile_fields(item['id'],restart_pending_at=None,restart_daily_done=now.date().isoformat(),restart_last=stamp,restart_error='')
            except (ValueError,OSError,subprocess.TimeoutExpired) as error:self.update_profile_fields(item['id'],restart_last_attempt=stamp,restart_error=str(error)[:300])
    def download(self,handler,path,filename,limit=MAX_WORLD):
        if limit is not None and path.stat().st_size>limit:raise ValueError('Datei ist für den Browserdownload zu groß (maximal 2 GiB).')
        handler.send_response(200);handler.cors();handler.send_header('Content-Type','application/octet-stream');handler.send_header('Cache-Control','no-store');handler.send_header('X-Content-Type-Options','nosniff');handler.send_header('Content-Disposition','attachment; filename="'+filename+'"');handler.send_header('Content-Length',str(path.stat().st_size));handler.end_headers()
        with path.open('rb') as stream:shutil.copyfileobj(stream,handler.wfile,1024*1024)
    def export_plan(self,kind,name):
        if ACTIVE_EXPORTS:raise ValueError('Es läuft bereits ein Export. Bitte den Download zuerst abschließen.')
        self.stopped_folder();item=self.current()
        if kind=='world':
            name=self.world_slug(name);folder=self.safe(name)
            if not (folder/'level.dat').is_file() or (folder/'level.dat').is_symlink():raise ValueError('Keine Welt mit level.dat.')
            label='welt-'+name
        else:
            self.snapshot_context(item)
            if not self.snapshot_name_allowed(item,name):raise ValueError('Ungültige Sicherung.')
            folder=self.SNAPSHOTS/name
            if folder.is_symlink() or not folder.is_dir():raise ValueError('Sicherung nicht gefunden.')
            self.run('btrfs','subvolume','show',str(folder),timeout=15);label='sicherung-'+item['id']
        # Build a portable archive outside /data, then stream it to the browser.
        free=shutil.disk_usage(self.ROOT).free;size=0;entries=0
        for parent,dirs,files in os.walk(folder,followlinks=False):
            dirs[:]=[d for d in dirs if not (Path(parent)/d).is_symlink()]
            for file in files:
                path=Path(parent)/file
                if path.is_symlink():continue
                if not path.is_file():raise ValueError('Spezialdateien können nicht exportiert werden.')
                size+=path.stat().st_size;entries+=1
                if kind=='world' and (size>MAX_WORLD or entries>100000):raise ValueError('Weltexport zu groß: maximal 2 GiB bzw. 100.000 Dateien.')
        if size+512*1024**2>free:raise ValueError('Zu wenig Platz für das Exportarchiv auf dem Systemlaufwerk.')
        return folder,label,size
    def export(self,handler,kind,name,background_read=False):
        folder,label,_size=self.export_plan(kind,name)
        if background_read and kind=='snapshot':
            if self.run('btrfs','property','get','-ts',str(folder),'ro',timeout=15).strip()!='ro=true':raise ValueError('Sicherung ist nicht schreibgeschützt. Export wurde abgebrochen.')
        suffix='.zip' if kind=='world' else '.tar.gz'
        temp=None;released=False;source=folder.resolve();ACTIVE_EXPORTS.add(source)
        try:
            # The handler holds LOCK on entry. A pinned read-only Btrfs snapshot
            # cannot change or be deleted through BlockDeck during this export.
            if background_read and kind=='snapshot':self.LOCK.release();released=True
            fd,tempfile_name=tempfile.mkstemp(prefix='blockdeck-export-',suffix=suffix,dir=self.ROOT);os.close(fd);temp=Path(tempfile_name)
            def safe_entry(entry):
                if not (entry.isfile() or entry.isdir()):return None
                if PurePosixPath(entry.name).name in BLOCKED:return None
                entry.uid=entry.gid=0;entry.uname=entry.gname='';return entry
            if kind=='world':
                with zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as archive:
                    for parent,dirs,files in os.walk(folder,followlinks=False):
                        dirs[:]=[d for d in dirs if not (Path(parent)/d).is_symlink()]
                        for filename in files:
                            file=Path(parent)/filename
                            if file.is_symlink() or filename in BLOCKED:continue
                            archive.write(file,arcname=label+'/'+file.relative_to(folder).as_posix())
            else:
                with tarfile.open(temp,'w:gz',dereference=False,compresslevel=3) as archive:archive.add(folder,arcname=label,filter=safe_entry)
            self.download(handler,temp,label+suffix,limit=MAX_WORLD if kind=='world' else None)
        finally:
            try:
                if temp is not None:temp.unlink(missing_ok=True)
            finally:
                if released:self.LOCK.acquire()
                ACTIVE_EXPORTS.discard(source)

def dispatch(handler,namespace,path,method):
    if not path.startswith('/api/manage/'):return False
    manager=Manager(namespace);query=parse_qs(urlsplit(handler.path).query);value=lambda key,default='':query.get(key,[default])[0]
    if value('profile') and value('profile')!=manager.current()['id']:raise ValueError('Profil inzwischen gewechselt. Bitte den Export erneut öffnen.')
    route=path[len('/api/manage/'):]
    if method=='GET' and route=='overview':result=manager.overview()
    elif method=='POST' and route=='playit-test':result=manager.playit_external_test()
    elif method=='POST' and route=='instance-plan':result=manager.instance_plan(json.loads(handler.body()))
    elif method=='POST' and route=='instance-import':result=manager.import_one_instance(json.loads(handler.body()))
    elif method=='GET' and route=='worlds':result=manager.worlds()
    elif method=='POST' and route=='worlds':result=manager.change_world(json.loads(handler.body()))
    elif method=='PUT' and route=='worlds':result=manager.upload_world(value('name'),handler.body(MAX_UPLOAD))
    elif method=='GET' and route=='files':result=manager.files(value('path'))
    elif method=='GET' and route=='file':result=manager.read_file(value('path'))
    elif method=='POST' and route=='file':result=manager.save_file(json.loads(handler.body(2*1024**2)))
    elif method=='PUT' and route=='file':result=manager.upload_file(value('path'),handler.body(50*1024**2))
    elif method=='GET' and route=='download-file':
        file=manager.safe(value('path'))
        if not file.is_file():raise ValueError('Keine Datei.')
        manager.download(handler,file,'blockdeck-datei'+file.suffix if re.fullmatch(r'\.[A-Za-z0-9]{1,12}',file.suffix) else 'blockdeck-datei');return True
    elif method=='POST' and route=='players':result=manager.players_action(json.loads(handler.body()))
    elif method=='POST' and route=='restart-schedule':result=manager.schedule(json.loads(handler.body()))
    elif method=='GET' and route=='export-check':
        kind=value('kind')
        if kind not in ['world','snapshot']:raise ValueError('Ungültiger Exporttyp.')
        _folder,label,size=manager.export_plan(kind,value('name'));result={'size_bytes':size,'filename':label+('.zip' if kind=='world' else '.tar.gz')}
    elif method=='GET' and route in ['export-world','export-snapshot']:
        manager.export(handler,'world' if route=='export-world' else 'snapshot',value('name'),background_read=True);return True
    else:handler.answer(404,{'error':'Unbekannte Verwaltungsfunktion.'});return True
    handler.answer(200,result);return True
