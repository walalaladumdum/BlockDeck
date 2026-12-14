#!/usr/bin/env python3
"""BlockDeck bridge. Binds loopback; expose using private Tailscale Serve."""
import hmac, json, os, re, secrets, subprocess, threading, zipfile, io, base64, struct, zlib, shutil, hashlib, unicodedata, time, uuid, socket, socketserver
import urllib.request, urllib.error
import ipaddress
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from profiles import Profiles,check_start,ram_capacity_gb,inspect_container
import management
import mod_catalog
import player_history
from urllib.parse import urlsplit, unquote, parse_qs, urlencode

ROOT=Path(os.environ.get('BLOCKDECK_ROOT','/opt/blockdeck'))
INSTANCES=Path(os.environ.get('BLOCKDECK_INSTANCES','/data/minecraft'))
SNAPSHOTS=Path(os.environ.get('BLOCKDECK_SNAPSHOTS','/data/snapshots'))
ORIGIN='https://blockdeck-mini-pc.jovialtrail3.chatgpt.site'
ALLOWED_ORIGINS={ORIGIN,'http://127.0.0.1:4174','http://localhost:4174'}
NAME='blockdeck-minecraft'
LOCK=threading.Lock()
DEFAULT={'motd':'Meine BlockDeck-Welt','version':'1.21.1','loader':'FABRIC','memory':'6','gamemode':'survival','difficulty':'normal','max_players':'10','view_distance':'8','autopause':False,'playit_address':'','voicechat_address':''}
LATEST_RELEASE_CACHE={}
BACKUP_LAST_CACHE={}
PLAYIT_TUNNEL_CACHE={'expires':0,'by_port':{},'udp_by_port':{}}
PLAYIT_TUNNEL_LOCK=threading.Lock()
CPU_POWER_LOCK=threading.Lock()
CPU_POWER_STATUS={'available':False,'supported':False,'mode':'','managed':False,'previous':'','servers_active':False,'error':''}
OFFLINE_PING_LOCK=threading.Lock()
OFFLINE_PING_SERVERS={}

def minecraft_varint(value):
    value &= 0xffffffff;result=bytearray()
    while True:
        part=value&0x7f;value>>=7
        if value:part|=0x80
        result.append(part)
        if not value:return bytes(result)

def minecraft_read_varint(stream):
    value=0
    for index in range(5):
        raw=stream.read(1)
        if not raw:raise EOFError()
        part=raw[0];value|=(part&0x7f)<<(7*index)
        if not part&0x80:return value
    raise ValueError('Minecraft-Paket ist ungültig.')

def minecraft_read_exact(stream,size):
    if size<0 or size>1024*1024:raise ValueError('Minecraft-Paket ist zu groß.')
    data=stream.read(size)
    if len(data)!=size:raise EOFError()
    return data

def minecraft_write_packet(stream,payload):
    stream.write(minecraft_varint(len(payload))+payload);stream.flush()

class OfflinePingHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(4)
        try:
            length=minecraft_read_varint(self.rfile)
            if length<1 or length>1024*1024:return
            packet=io.BytesIO(minecraft_read_exact(self.rfile,length))
            if minecraft_read_varint(packet)!=0:return
            protocol=minecraft_read_varint(packet)
            host_length=minecraft_read_varint(packet)
            minecraft_read_exact(packet,host_length+2)
            next_state=minecraft_read_varint(packet)
            if next_state==1:
                # Advertise a reachable status endpoint, but make its offline state explicit.
                status=json.dumps({'version':{'name':'BlockDeck · Server offline','protocol':protocol},'players':{'max':0,'online':0,'sample':[]},'description':{'text':'§cServer offline'},'enforcesSecureChat':False},ensure_ascii=False,separators=(',',':')).encode()
                payload=minecraft_varint(0)+minecraft_varint(len(status))+status
                request=io.BytesIO(minecraft_read_exact(self.rfile,minecraft_read_varint(self.rfile)))
                if minecraft_read_varint(request)!=0:return
                minecraft_write_packet(self.wfile,payload)
                try:
                    ping=io.BytesIO(minecraft_read_exact(self.rfile,minecraft_read_varint(self.rfile)))
                    if minecraft_read_varint(ping)==1:minecraft_write_packet(self.wfile,minecraft_varint(1)+minecraft_read_exact(ping,8))
                except (EOFError,TimeoutError,OSError,ValueError):pass
            elif next_state==2:
                reason=json.dumps({'text':'Dieser Minecraft-Server ist gerade offline.'},ensure_ascii=False,separators=(',',':')).encode()
                minecraft_write_packet(self.wfile,minecraft_varint(0)+minecraft_varint(len(reason))+reason)
        except (EOFError,TimeoutError,OSError,ValueError):pass

class OfflinePingServer(socketserver.ThreadingTCPServer):
    allow_reuse_address=True
    daemon_threads=True
    request_queue_size=32
    def __init__(self,address,handler):
        self.request_limit=threading.BoundedSemaphore(32)
        super().__init__(address,handler)
    def process_request(self,request,client_address):
        if not self.request_limit.acquire(False):request.close();return
        try:super().process_request(request,client_address)
        except Exception:self.request_limit.release();raise
    def process_request_thread(self,request,client_address):
        try:super().process_request_thread(request,client_address)
        finally:self.request_limit.release()

def stop_offline_ping(port):
    with OFFLINE_PING_LOCK:server=OFFLINE_PING_SERVERS.pop(int(port),None)
    if server:
        server.shutdown();server.server_close()

def offline_ping_worker():
    while True:
        try:
            desired={}
            with OFFLINE_PING_LOCK:existing=set(OFFLINE_PING_SERVERS)
            if registry().exists():
                profiles=registry().read();item=next((x for x in profiles['items'] if x['id']==profiles['active']),None)
                p=subprocess.run(['docker','ps','-a','--format','{{.Names}}|{{.State}}|{{.Ports}}'],capture_output=True,text=True,timeout=15)
                states={};published=set()
                if p.returncode==0:
                    for line in p.stdout.splitlines():
                        parts=line.split('|',2)
                        if len(parts)!=3:continue
                        name,status,ports=parts[0],parts[1].strip(),parts[2]
                        states[name]=status
                        if status in ('running','restarting','paused'):
                            for match in re.finditer(r':(\d+)(?:-(\d+))?->',ports):
                                low=int(match[1]);high=int(match[2] or low);published.update(range(low,min(high,65535)+1))
                    if item and states.get(item['container'],'exited') not in ('running','restarting','paused'):
                        try:port=next_game_port(available_offline=existing,published_ports=published)
                        except ValueError:port=None
                        if port:
                            if int(item.get('port',25565))!=port and registry().read().get('active')==item['id']:registry().update(port=port)
                            desired[port]=item['container']
            for port in existing-desired.keys():stop_offline_ping(port)
            with OFFLINE_PING_LOCK:existing=set(OFFLINE_PING_SERVERS)
            for port in desired.keys()-existing:
                try:
                    server=OfflinePingServer(('0.0.0.0',port),OfflinePingHandler)
                    with OFFLINE_PING_LOCK:
                        threading.Thread(target=server.serve_forever,daemon=True).start()
                        OFFLINE_PING_SERVERS[port]=server
                except OSError:continue
        except (OSError,ValueError,subprocess.SubprocessError):pass
        time.sleep(3)

def tcp_port_listening(port):
    for host in ('127.0.0.1','::1'):
        family=socket.AF_INET6 if ':' in host else socket.AF_INET
        try:
            with socket.socket(family,socket.SOCK_STREAM) as probe:
                probe.settimeout(0.25)
                if probe.connect_ex((host,int(port)))==0:return True
        except OSError:continue
    return False

def session_id(headers):
    try:
        cookies=SimpleCookie();cookies.load(headers.get('Cookie',''));value=cookies.get('blockdeck_session')
        return value.value if value and re.fullmatch(r'[a-f0-9]{64}',value.value) else ''
    except Exception:return ''

def session_valid(headers):
    value=session_id(headers)
    if not value:return False
    try:
        data=json.loads((ROOT/'sessions.json').read_text());item=data.get(hashlib.sha256(value.encode()).hexdigest(),{})
        key_hash=hashlib.sha256((ROOT/'token').read_text().strip().encode()).hexdigest()
        return item.get('expires',0)>time.time() and hmac.compare_digest(item.get('key_hash',''),key_hash)
    except (OSError,ValueError,TypeError):return False

def new_session():
    path=ROOT/'sessions.json';data=json.loads(path.read_text()) if path.exists() else {};now=time.time()
    data={k:v for k,v in data.items() if v.get('expires',0)>now}
    while len(data)>=64:data.pop(min(data,key=lambda k:data[k]['expires']))
    value=secrets.token_hex(32)
    data[hashlib.sha256(value.encode()).hexdigest()]={'expires':now+30*86400,'key_hash':hashlib.sha256((ROOT/'token').read_text().strip().encode()).hexdigest()}
    atomic_json('sessions.json',data);os.chmod(path,0o600);return value

def allowed_origins():
    origins=ALLOWED_ORIGINS|{'http://127.0.0.1:8787','http://localhost:8787'}
    path=ROOT/'web-origins.json'
    if path.exists():
        for origin in json.loads(path.read_text()):
            u=urlsplit(origin)
            if u.scheme=='https' and u.hostname and re.fullmatch(r'[a-zA-Z0-9.-]+\.ts\.net',u.hostname) and not u.username and not u.password and not u.port and not u.query and not u.fragment and u.path=='': origins.add(origin)
    return origins

def run(*args, timeout=120):
    p=subprocess.run(list(args),capture_output=True,text=True,timeout=timeout,env={**os.environ,'LC_ALL':'C'})
    if p.returncode: raise ValueError((p.stderr or p.stdout or 'Docker-Befehl fehlgeschlagen')[-1800:])
    return p.stdout

def registry():return Profiles(ROOT)
def container_name():return registry().current()['container'] if registry().exists() else NAME
def settings():
    value=dict(registry().current()['settings'] if registry().exists() else json.loads((ROOT/'settings.json').read_text()))
    value.pop('playit_address',None)
    return value
def modpack():
    p=ROOT/'modpack.json'
    if registry().exists():d=registry().current().get('modpack')
    else:d=json.loads(p.read_text()) if p.exists() else None
    if not d:return None
    if not all(re.fullmatch(r'[A-Za-z0-9]{1,32}',str(d.get(k,''))) for k in ['project_id','version_id']): raise ValueError('Ungültiges Modpack-Profil.')
    if d.get('source')=='curseforge':
        cf_id(d['project_id']); cf_id(d['version_id'])
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,200}',d.get('slug','')): raise ValueError('Ungültiges CurseForge-Profil.')
    return d
def data_dir():
    if registry().exists():
        folder=Path(registry().current()['folder'])
        if folder.parent.resolve()==INSTANCES.resolve():return instance_dir(folder.name)
        if folder.resolve()==(ROOT/'data').resolve() or folder.resolve().is_relative_to((ROOT/'packs').resolve()):return folder
        raise ValueError('Ungültiger Profil-Datenordner.')
    p=modpack()
    mapping=ROOT/'instances.json'
    if mapping.exists():
        name=json.loads(mapping.read_text()).get(profile_key(p))
        if name: return instance_dir(name)
    if p and p.get('source')=='curseforge': return ROOT/'packs/curseforge'/p['project_id']/p['version_id']
    return ROOT/'packs'/p['project_id']/p['version_id'] if p else ROOT/'data'

def profile_key(pack):
    return (pack.get('source','modrinth')+'/'+pack['project_id']+'/'+pack['version_id']) if pack else 'original'
def instance_dir(name):
    if not isinstance(name,str) or name in ['.','..'] or name.startswith('.') or any(c in name for c in '/\\:') or len(name)>180 or any(ord(c)<32 for c in name): raise ValueError('Ungültiger Instanzname.')
    if not INSTANCES.is_dir() or not os.path.ismount(INSTANCES.parent): raise ValueError('/data ist nicht eingehängt oder /data/minecraft fehlt. Instanzzugriff wurde angehalten.')
    folder=INSTANCES/name
    if folder.is_symlink() or not folder.is_dir() or folder.resolve().parent!=INSTANCES.resolve(): raise ValueError('Instanz muss ein vorhandener Ordner direkt unter /data/minecraft sein, ohne symbolische Verknüpfung.')
    return folder
def create_instance(request,pack=None):
    name=request.get('name');slug=request.get('folder')
    if not isinstance(name,str) or not 1<=len(name.strip())<=80 or any(ord(c)<32 for c in name):raise ValueError('Profilname muss 1 bis 80 Zeichen enthalten.')
    if not isinstance(slug,str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}',slug):raise ValueError('Ordnername: 1 bis 80 kleine Buchstaben, Ziffern, Bindestrich oder Unterstrich.')
    values=validate(request.get('settings',{}))
    if not INSTANCES.is_dir() or INSTANCES.is_symlink() or not os.path.ismount(INSTANCES.parent):raise ValueError('/data muss eingehängt und /data/minecraft vorhanden sein.')
    folder=INSTANCES/slug
    if folder.resolve().parent!=INSTANCES.resolve() or folder.exists() or folder.is_symlink():raise ValueError('Dieser Instanzordner existiert bereits. Bitte einen anderen Namen wählen.')
    if not shutil.which('btrfs') or not shutil.which('findmnt'):raise ValueError('Btrfs-Werkzeuge fehlen. Auf dem Mini-PC einmal sudo apt install btrfs-progs util-linux ausführen.')
    if run('findmnt','-n','-o','FSTYPE','--target',str(INSTANCES),timeout=15).strip()!='btrfs':raise ValueError('/data/minecraft liegt nicht auf Btrfs. Es wurde nichts angelegt.')
    ensure_profiles();saved=registry().read()
    if len(saved['items'])>=30:raise ValueError('Maximal 30 Profile möglich.')
    used={int(p['port']) for p in saved['items']}
    if not any(p not in used for p in range(25565,25665)):raise ValueError('Keine freie Profil-Portzuordnung verfügbar.')
    if any(Path(p['folder']).resolve()==folder.resolve() for p in saved['items']):raise ValueError('Für diesen Ordner gibt es bereits ein Profil.')
    run('btrfs','subvolume','create',str(folder),timeout=30)
    try:
        # Inherit the instances owner's IDs; use the established Docker user
        # for a root-owned parent, so the new instance remains user-editable.
        owner=INSTANCES.stat();uid=owner.st_uid if owner.st_uid>0 else 1000;gid=owner.st_gid if owner.st_uid>0 else 1000
        if hasattr(os,'chown'):os.chown(folder,uid,gid)
        os.chmod(folder,0o755);instance_settings(folder,values)
        if pack:instance_pack_record(folder,pack)
        item=registry().add(name.strip(),values,pack,folder,select=False)
        update_profile_fields(item['id'],backup_interval_hours=3)
    except (OSError,ValueError) as error:
        raise ValueError('Subvolume '+str(folder)+' wurde angelegt, aber die Einrichtung blieb unvollständig: '+str(error)+'. Es wurde nicht gelöscht; bitte den Ordner prüfen und gegebenenfalls als vorhandene Instanz importieren.')
    return {'message':'Instanz und Profil angelegt. Zum Starten die neue Profilkarte auswählen.','id':item['id'],'folder':str(folder)}

def select_instance(name):
    stopped();folder=instance_dir(name)
    loaded=load_folder_settings(folder,modpack())
    mapping=ROOT/'instances.json';d=json.loads(mapping.read_text()) if mapping.exists() else {}
    d[profile_key(modpack())]=name;atomic_json('instances.json',d)
    if registry().exists():registry().update(folder=str(folder))
    if loaded is not None:atomic_json('settings.json',loaded)
    return str(folder)

def ensure_profiles():
    if not registry().exists():registry().initialize(settings(),modpack(),data_dir())
def activate_profile(identifier):
    ensure_profiles()
    item=next((p for p in registry().read()['items'] if p['id']==identifier),None)
    if item is None:raise ValueError('Profil nicht gefunden.')
    loaded=None
    if not running(item['container']):
        folder=Path(item['folder'])
        if folder.parent.resolve()==INSTANCES.resolve():folder=instance_dir(folder.name)
        elif folder.resolve()!=(ROOT/'data').resolve() and not folder.resolve().is_relative_to((ROOT/'packs').resolve()):raise ValueError('Ungültiger Profil-Datenordner.')
        loaded=load_folder_settings(folder,item.get('modpack'),item['settings'])
    item=registry().select(identifier)
    if loaded is not None:item=registry().update(settings=loaded)
    atomic_json('settings.json',item['settings'])
    if item.get('modpack'):atomic_json('modpack.json',item['modpack'])
    elif (ROOT/'modpack.json').exists():(ROOT/'modpack.json').unlink()
    return item
def save_pack_profile(pack):
    raw=pack.pop('_raw',{})
    ensure_profiles()
    backup_before_pack(pack)
    saved=registry().read()
    for item in saved['items']:
        if item.get('modpack') and profile_key(item['modpack'])==profile_key(pack):activate_profile(item['id']);return
    mapping=ROOT/'instances.json';links=json.loads(mapping.read_text()) if mapping.exists() else {}
    name=links.get(profile_key(pack))
    legacy=ROOT/'packs/curseforge'/pack['project_id']/pack['version_id'] if pack.get('source')=='curseforge' else ROOT/'packs'/pack['project_id']/pack['version_id']
    values=apply_pack_memory(pack,dict(settings(),version=pack['game_version'],loader=pack['loader'],loader_version=''),remote_memory(raw,pack.get('source','modrinth')))
    if name or legacy.is_dir():
        folder=instance_dir(name) if name else legacy
        item=registry().add(pack['title'][:80],values,pack,folder);activate_profile(item['id']);return
    title=unicodedata.normalize('NFKD',pack['title']).encode('ascii','ignore').decode().lower()
    title=re.sub(r'[^a-z0-9]+','-',title).strip('-')[:45] or 'modpack'
    suffix=pack.get('source','modrinth')+'-'+hashlib.sha256(profile_key(pack).encode()).hexdigest()[:12]
    slug=title+'-'+suffix
    if (INSTANCES/slug).exists() or (INSTANCES/slug).is_symlink():raise ValueError('Der vorgesehene Modpack-Ordner existiert bereits: '+str(INSTANCES/slug)+'. Bitte als vorhandene Instanz prüfen; er wird nicht überschrieben.')
    result=create_instance({'name':pack['title'][:80],'folder':slug,'settings':values},pack=pack)
    activate_profile(result['id'])
def profiles_list():
    ensure_profiles();d=registry().read();items=[]
    playit_by_port=playit_tunnel_addresses()
    playit_udp_by_port=playit_tunnel_addresses('udp')
    for item in d['items']:
        pack=item.get('modpack');s=item['settings']
        loader=pack['loader'] if pack else s['loader']
        folder=profile_folder(item)
        voicechat=detect_simple_voicechat(folder,loader)
        items.append({'id':item['id'],'name':item['name'],'port':item['port'],'running':running(item['container']),'memory':s['memory'],'version':pack['game_version'] if pack else s['version'],'loader':loader,'loader_version':s.get('loader_version','') if not pack else '', 'folder':item['folder'],'playit_detected_address':playit_by_port.get(int(item['port']),''),'voicechat_detected':voicechat['installed'],'playit_voicechat_address':playit_udp_by_port.get(int(item['port']),''),'voicechat_address':s.get('voicechat_address','')})
        try:items[-1]['icon']=profile_icon(item)
        except (ValueError,OSError):items[-1]['icon']=None
        items[-1].update(backup_info(item,is_running=items[-1]['running']))
        items[-1]['managed_pack']=bool(pack)
        try:items[-1]['has_pack_manifest']=bool(manifest_settings(profile_folder(item)))
        except (OSError,ValueError,TypeError,AttributeError):items[-1]['has_pack_manifest']=False
        try:
            policy=pack_update_policy(profile_folder(item))
            items[-1]['pack_updates_enabled']=policy if type(policy) is bool else bool(pack or items[-1]['has_pack_manifest'])
        except (OSError,ValueError,TypeError) as error:
            items[-1]['pack_updates_enabled']=False;items[-1]['pack_updates_error']=str(error)
        if pack and pack.get('recommended_memory_mb'):items[-1]['memory_recommendation']=str(pack['recommended_memory_mb'])+' MB · '+pack.get('memory_source','Pack')+(' · übernommen' if pack.get('memory_applied') else ' · bitte RAM manuell prüfen (max. 10 GB)')
    return {'active':d['active'],'profiles':items,'ram_budget_gb':ram_capacity_gb()}

def tailscale_game_address(port):
    """Return the Mini-PC's private Tailscale address, if its client is ready."""
    executable=shutil.which('tailscale')
    if not executable:return ''
    try:
        result=subprocess.run([executable,'ip','-4'],capture_output=True,text=True,timeout=4)
        address=result.stdout.strip().splitlines()[0]
        if result.returncode or ipaddress.ip_address(address).version!=4:return ''
        return address+(':'+str(port) if int(port)!=25565 else '')
    except (OSError,subprocess.TimeoutExpired,IndexError,ValueError):return ''

def playit_tunnel_addresses(protocol='tcp'):
    """Return Playit addresses indexed by local port for TCP or UDP tunnels."""
    if protocol not in ('tcp','udp'):return {}
    now=time.time()
    cache_key='udp_by_port' if protocol=='udp' else 'by_port'
    if PLAYIT_TUNNEL_CACHE['expires']>now:return dict(PLAYIT_TUNNEL_CACHE.get(cache_key,{}))
    with PLAYIT_TUNNEL_LOCK:
        now=time.time()
        if PLAYIT_TUNNEL_CACHE['expires']>now:return dict(PLAYIT_TUNNEL_CACHE.get(cache_key,{}))
        addresses={'tcp':{},'udp':{}}
        try:
            secret_path=Path(os.environ.get('PLAYIT_SECRET_FILE','/etc/playit/playit.toml'))
            raw=secret_path.read_text().strip()
            match=re.search(r'''(?im)^\s*(?:secret_key|agent_key|secret)\s*=\s*["']?([^"'\s#]+)''',raw)
            secret=match.group(1) if match else raw
            if not secret or len(secret)>512 or any(c.isspace() for c in secret):raise ValueError('Playit-Schlüsseldatei ist ungültig.')
            def request_json(endpoint):
                request=urllib.request.Request('https://api.playit.gg'+endpoint,data=b'{}',headers={'Authorization':'Agent-Key '+secret,'Content-Type':'application/json'},method='POST')
                with urllib.request.urlopen(request,timeout=4) as response:return json.loads(response.read(2_000_000))
            def response_data(value):
                return value.get('data',{}) if isinstance(value,dict) and value.get('status','success')=='success' else {}
            run_data=response_data(request_json('/v1/agents/rundata'))
            tunnels=run_data.get('tunnels',[]) if isinstance(run_data,dict) else []
            if isinstance(tunnels,list):
                for tunnel in tunnels:
                    if not isinstance(tunnel,dict):continue
                    # Playit's rundata schema has appeared in several shapes:
                    # current agent_config.fields, nested config_data, and older
                    # origin/config objects. Normalize them so UDP tunnels are
                    # not silently lost when their local port is still present.
                    configs=[tunnel.get('agent_config'),tunnel.get('config_data')]
                    origin=tunnel.get('origin')
                    if isinstance(origin,dict):
                        configs.extend([origin.get('agent_config'),origin.get('config_data')])
                        details=origin.get('details')
                        if isinstance(details,dict):configs.extend([details.get('agent_config'),details.get('config_data')])
                    fields=[]
                    for config in configs:
                        if not isinstance(config,dict):continue
                        fields.extend(config.get('fields',[]) if isinstance(config.get('fields'),list) else [])
                        data=config.get('config_data')
                        if isinstance(data,dict) and isinstance(data.get('fields'),list):fields.extend(data['fields'])
                    local_port=None
                    for field in fields:
                        if not isinstance(field,dict):continue
                        name=str(field.get('name','')).lower()
                        if name in ('local_port','port','local_port_tcp','local_port_udp','port_tcp','port_udp'):
                            try:
                                candidate=int(field.get('value'))
                                if 1<=candidate<=65535:local_port=candidate;break
                            except (TypeError,ValueError):pass
                    if local_port is None:
                        for key in ('local_port','local_port_tcp','local_port_udp'):
                            try:
                                candidate=int(tunnel.get(key))
                                if 1<=candidate<=65535:local_port=candidate;break
                            except (TypeError,ValueError):pass
                    if local_port is None:continue
                    public=tunnel.get('display_address','')
                    if not public:
                        public=tunnel.get('assigned_domain') or tunnel.get('custom_domain') or ''
                        public_port=tunnel.get('port')
                        if isinstance(public_port,dict):public_port=public_port.get('from')
                        if public_port and ':' not in str(public):public=f'{public}:{public_port}'
                    public=str(public).strip()
                    if not public or not re.fullmatch(r'[A-Za-z0-9.:-]+',public):continue
                    tunnel_type=str(tunnel.get('port_type') or tunnel.get('protocol') or '').lower().strip()
                    if tunnel_type not in ('tcp','udp','both'):
                        legacy_type=str(tunnel.get('tunnel_type') or '').lower()
                        if 'udp' in legacy_type and 'tcp' in legacy_type:tunnel_type='both'
                        elif 'udp' in legacy_type:tunnel_type='udp'
                        elif 'tcp' in legacy_type:tunnel_type='tcp'
                    if tunnel_type in ('tcp','both'):addresses['tcp'][local_port]=public
                    if tunnel_type in ('udp','both'):addresses['udp'][local_port]=public
        except (OSError,ValueError,KeyError,TypeError,urllib.error.URLError):
            pass
        PLAYIT_TUNNEL_CACHE.update({'expires':time.time()+30,'by_port':addresses['tcp'],'udp_by_port':addresses['udp']})
        return dict(addresses[protocol])

def profile_folder(item):
    folder=Path(item['folder'])
    if folder.parent.resolve()==INSTANCES.resolve():return instance_dir(folder.name)
    if folder.resolve()==(ROOT/'data').resolve() or folder.resolve().is_relative_to((ROOT/'packs').resolve()):return folder
    raise ValueError('Ungültiger Profil-Datenordner.')

def snapshot_context(item):
    folder=profile_folder(item)
    if folder.parent.resolve()!=INSTANCES.resolve():raise ValueError('Sicherungen sind nur für Instanzen unter /data/minecraft verfügbar.')
    if not SNAPSHOTS.is_dir() or SNAPSHOTS.is_symlink() or SNAPSHOTS.resolve().parent!=INSTANCES.parent.resolve():raise ValueError('/data/snapshots muss ein vorhandener Ordner direkt auf /data sein, ohne symbolische Verknüpfung.')
    if not shutil.which('btrfs') or not shutil.which('findmnt'):raise ValueError('Btrfs-Werkzeuge fehlen. Bitte btrfs-progs und util-linux installieren.')
    for path in [folder,SNAPSHOTS]:
        if run('findmnt','-n','-o','FSTYPE','--target',str(path),timeout=15).strip()!='btrfs':raise ValueError('Instanz und Sicherungen müssen auf Btrfs liegen.')
    # Btrfs subvolumes can report different st_dev values on the same filesystem.
    uuids=[run('findmnt','-n','-o','UUID','--target',str(path),timeout=15).strip() for path in [folder,SNAPSHOTS]]
    if not uuids[0] or uuids[0]!=uuids[1]:raise ValueError('Instanz und Sicherungen müssen auf demselben Btrfs-Dateisystem liegen.')
    run('btrfs','subvolume','show',str(folder),timeout=15)
    return folder

def snapshot_name_allowed(item,name):
    if not isinstance(name,str) or len(name)>250 or Path(name).name!=name or any(c in name for c in '/\\') or any(ord(c)<32 for c in name):return False
    prefixes={Path(item['folder']).name,item['name']}
    return any(re.fullmatch(re.escape(prefix)+r'_\d{4}_[0-9][0-9:_.-]*(?:_[A-Za-z0-9_-]+)?',name) for prefix in prefixes)

def snapshot_list(item):
    snapshot_context(item)
    entries=[]
    for path in SNAPSHOTS.iterdir():
        if snapshot_name_allowed(item,path.name) and path.is_dir() and not path.is_symlink():
            created=None
            try:
                details=run('btrfs','subvolume','show',str(path),timeout=15)
                match=re.search(r'^\s*Creation time:\s*(.+)$',details,re.M)
                if match:created=datetime.fromisoformat(match.group(1).strip()).timestamp()
            except (ValueError,OSError,subprocess.TimeoutExpired):pass
            entries.append({'name':path.name,'modified':path.stat().st_mtime,'created':created,'protected':any(suffix in path.name for suffix in ['_vor-wiederherstellung','_vor-modpack-update','_vor-weltwechsel','_vor-weltimport'])})
        if len(entries)>1000:raise ValueError('Zu viele Sicherungen. Bitte das Sicherung-Verzeichnis außerhalb von BlockDeck ordnen.')
    return sorted(entries,key=lambda p:p['created'] if p['created'] is not None else p['modified'],reverse=True)

def snapshot_delete(item,name):
    folder=snapshot_context(item);snapshot_stopped(item,folder,allow_own=True)
    if not snapshot_name_allowed(item,name):raise ValueError('Ungültiger Sicherung für dieses Profil.')
    for other in registry().read()['items']:
        if other['id']!=item['id'] and Path(other['folder']).resolve()!=folder.resolve() and snapshot_name_allowed(other,name):raise ValueError('Sicherung-Name ist mehreren Profilen zugeordnet. Bitte außerhalb von BlockDeck prüfen.')
    target=SNAPSHOTS/name
    if management.export_in_progress(target):raise ValueError('Diese Sicherung wird gerade exportiert. Bitte den Download zuerst abschließen.')
    if target.is_symlink() or not target.is_dir() or target.resolve().parent!=SNAPSHOTS.resolve():raise ValueError('Sicherung nicht gefunden oder ungültiger Pfad.')
    snapshot_stopped(item,target,allow_own=True)
    run('btrfs','subvolume','show',str(target),timeout=15)
    if run('btrfs','subvolume','list','-o',str(target),timeout=20).strip():raise ValueError('Sicherung enthält weitere Subvolumes; automatische Löschung wurde abgebrochen.')
    run('btrfs','subvolume','delete',str(target),timeout=45)
    return {'message':'Sicherung gelöscht.'}

def profile_data_plan(item):
    folder=snapshot_context(item);snapshot_stopped(item,folder)
    saved=registry().read()
    for other in saved['items']:
        if other['id']!=item['id'] and Path(other['folder']).resolve()==folder.resolve():raise ValueError('Ein weiteres Profil verwendet denselben Instanzordner. Zuerst die doppelten Profile ohne Daten löschen.')
    paths=[]
    for entry in snapshot_list(item):
        if any(other['id']!=item['id'] and Path(other['folder']).resolve()!=folder.resolve() and snapshot_name_allowed(other,entry['name']) for other in saved['items']):raise ValueError('Ein Sicherung-Name ist mehreren Profilen zugeordnet. Bitte die Zuordnung zuerst prüfen.')
        paths.append((SNAPSHOTS/entry['name'],SNAPSHOTS))
    for value in item.get('retired_subvolumes',[]):
        path=Path(value)
        if path.parent.resolve()!=INSTANCES.resolve() or not re.fullmatch(r'\.blockdeck-(?:before-restore|restore)-[a-f0-9]{20}',path.name):raise ValueError('Ungültige Zuordnung eines Wiederherstellungsrests.')
        if path.exists() or path.is_symlink():paths.append((path,INSTANCES))
    paths.append((folder,INSTANCES))
    targets=[]
    for path,parent in paths:
        if path.is_symlink() or not path.is_dir() or path.resolve().parent!=parent.resolve():raise ValueError('Unsicherer Löschpfad: '+str(path))
        if any(other['id']!=item['id'] and Path(other['folder']).resolve()==path.resolve() for other in saved['items']):raise ValueError('Ein anderes Profil verwendet einen der Löschpfade.')
        snapshot_stopped(item,path)
        details=run('btrfs','subvolume','show',str(path),timeout=15)
        identity=re.search(r'^\s*UUID:\s*([0-9a-fA-F-]{36})\s*$',details,re.M)
        if not identity:raise ValueError('Subvolume-Kennung nicht lesbar: '+str(path))
        if run('btrfs','subvolume','list','-o',str(path),timeout=20).strip():raise ValueError('Verschachtelte Subvolumes werden nicht gelöscht: '+str(path))
        entry={'path':str(path),'uuid':identity.group(1),'kind':'snapshot' if parent==SNAPSHOTS else 'instance'}
        if parent==SNAPSHOTS:
            entry.update(snapshot_name=path.name,created=None,protected='_vor-wiederherstellung' in path.name)
            match=re.search(r'^\s*Creation time:\s*(.+)$',details,re.M)
            if match:
                try:entry['created']=datetime.fromisoformat(match.group(1).strip()).timestamp()
                except ValueError:pass
        targets.append(entry)
    token=hashlib.sha256(json.dumps({'id':item['id'],'targets':targets},sort_keys=True).encode()).hexdigest()
    return {'targets':targets,'token':token}

def delete_profile_data(item,token):
    plan=profile_data_plan(item)
    if any(management.export_in_progress(entry['path']) for entry in plan['targets']):raise ValueError('Zugehörige Sicherung wird gerade exportiert. Bitte den Download zuerst abschließen.')
    if not isinstance(token,str) or not hmac.compare_digest(token,plan['token']):raise ValueError('Die Datenliste hat sich geändert. Bitte erneut prüfen und bestätigen.')
    deleted=[]
    try:
        for entry in plan['targets']:
            path=Path(entry['path'])
            if path.is_symlink() or path.resolve().parent not in [SNAPSHOTS.resolve(),INSTANCES.resolve()]:raise ValueError('Löschpfad hat sich geändert.')
            details=run('btrfs','subvolume','show',str(path),timeout=15)
            if not re.search(r'^\s*UUID:\s*'+re.escape(entry['uuid'])+r'\s*$',details,re.M):raise ValueError('Subvolume-Kennung hat sich geändert.')
            run('btrfs','subvolume','delete',str(path),timeout=45);deleted.append(str(path))
    except (ValueError,OSError,subprocess.TimeoutExpired) as error:
        raise ValueError(str(len(deleted))+' Subvolumes bereits gelöscht. Vorgang angehalten: '+str(error)+'. Das Profil bleibt zur Prüfung erhalten.')
    return len(deleted)

def snapshot_prune(item):
    keep=item.get('snapshot_keep',0)
    if type(keep) is not int or keep not in [0,5,10,20,50]:raise ValueError('Ungültige gespeicherte Aufbewahrungsregel. Keine Bereinigung ausgeführt.')
    if not keep:return 'Automatische Bereinigung ist ausgeschaltet.'
    eligible=[p for p in snapshot_list(item) if not p['protected'] and p['created'] is not None]
    stale=list(reversed(eligible[keep:]));deleted=0
    for entry in stale[:20]:
        try:snapshot_delete(item,entry['name']);deleted+=1
        except (ValueError,OSError,subprocess.TimeoutExpired) as error:return str(deleted)+' alte Sicherungen gelöscht. Bereinigung angehalten: '+str(error)
    return str(deleted)+' alte Sicherungen gelöscht.'+(' Weitere alte Stände werden beim nächsten Durchlauf bereinigt.' if len(stale)>20 else '')

def snapshot_stopped(item,folder,allow_own=False):
    # Check all Docker containers so an imported instance cannot be snapshotted
    # while another managed or unmanaged Docker server writes into it.
    names=run('docker','ps','-q',timeout=15).split()
    for name in names:
        container=inspect_container(name)
        if not container:continue
        state=container.get('State',{})
        if not (state.get('Running') or state.get('Restarting')):continue
        if name==item['container'] or container.get('Name','').lstrip('/')==item['container']:
            if allow_own and state.get('Running') and not state.get('Restarting'):
                if folder.resolve()!=Path(item['folder']).resolve():
                    for mount in container.get('Mounts',[]):
                        source=Path(mount.get('Source','')).resolve()
                        if source==folder.resolve() or source.is_relative_to(folder.resolve()) or folder.resolve().is_relative_to(source):raise ValueError('Diese Sicherung wird von einem laufenden Container verwendet.')
                continue
            raise ValueError('Zuerst den Server dieses Profils stoppen.')
        for mount in container.get('Mounts',[]):
            source=Path(mount.get('Source','')).resolve();target=folder.resolve()
            if source==target or source.is_relative_to(target) or target.is_relative_to(source):raise ValueError('Ein laufender Docker-Container verwendet den Instanzordner. Bitte zuerst stoppen.')
    if not allow_own and running(item['container']):raise ValueError('Zuerst den Server dieses Profils stoppen.')

def new_snapshot_path(folder,suffix=''):
    name=folder.name+'_'+datetime.now().strftime('%d%m_%H%M%S')+suffix
    path=SNAPSHOTS/name
    if path.exists() or path.is_symlink():path=SNAPSHOTS/(name+'_'+secrets.token_hex(3))
    if path.exists() or path.is_symlink():raise ValueError('Sicherung-Name bereits vorhanden. Bitte erneut versuchen.')
    return path

BACKUP_CHAT_DEFAULTS={'start_enabled':True,'end_enabled':True,'start_text':'[BlockDeck] Sicherung wird erstellt.','end_text':'[BlockDeck] Sicherung erfolgreich erstellt.'}
def backup_chat_options(value=None):
    if value is None:value={}
    if not isinstance(value,dict):raise ValueError('Ungueltige Chat-Einstellungen.')
    result=dict(BACKUP_CHAT_DEFAULTS,**value)
    if set(result)!=set(BACKUP_CHAT_DEFAULTS):raise ValueError('Unbekannte Chat-Einstellung.')
    for phase in ['start','end']:
        if type(result[phase+'_enabled']) is not bool:raise ValueError('Ungueltiger Chat-Schalter.')
        text=result[phase+'_text']
        if not isinstance(text,str) or len(text)>300 or any(ord(c)<32 or ord(c)==127 for c in text):raise ValueError('Chat-Text: maximal 300 Zeichen, ohne Zeilenumbrueche.')
        result[phase+'_text']=text.strip()
        if result[phase+'_enabled'] and not text.strip():raise ValueError('Bitte einen Text fuer die aktivierte Nachricht eingeben.')
    return result

def backup_chat(item,phase):
    if not item.get('backup_announce_chat',False):return
    try:
        options=backup_chat_options(item.get('backup_chat_options'))
        if not options.get(phase+'_enabled'):return
        run('docker','exec',item['container'],'rcon-cli','tellraw @a '+json.dumps({'text':options[phase+'_text'],'color':'gold'},ensure_ascii=True),timeout=5)
    except (ValueError,OSError,subprocess.TimeoutExpired):pass

def snapshot_create(item,suffix=''):
    folder=snapshot_context(item);snapshot_stopped(item,folder,allow_own=True)
    if run('btrfs','subvolume','list','-o',str(folder),timeout=20).strip():raise ValueError('Die Instanz enthält weitere Subvolumes. Diese können nicht gemeinsam gesichert werden; bitte außerhalb von BlockDeck sichern.')
    paused_marker=folder/'.paused'
    if paused_marker.is_symlink():raise ValueError('Unsicherer Auto-Pause-Marker.')
    paused=paused_marker.is_file() and running(item['container'])
    target=new_snapshot_path(folder,suffix);live=running(item['container']);resume=False
    try:
        if live and not paused:
            backup_chat(item,'start')
            resume=True;update_profile_fields(item['id'],backup_resume_pending=True)
            result=run('docker','exec',item['container'],'rcon-cli','save-off',timeout=20).lower()
            if 'already' in result and ('off' in result or 'disabled' in result):resume=False;update_profile_fields(item['id'],backup_resume_pending=False)
            if 'saving' not in result or not any(word in result for word in ['off','disabled']):raise ValueError('Speicherpause konnte nicht bestätigt werden. Sicherung abgebrochen.')
            result=run('docker','exec',item['container'],'rcon-cli','save-all flush',timeout=60).lower()
            if not re.search(r'saved the (game|world)',result):raise ValueError('Welt-Speicherung konnte nicht bestätigt werden. Sicherung abgebrochen.')
        run('btrfs','subvolume','snapshot','-r',str(folder),str(target),timeout=45)
    finally:
        if resume:
            result=run('docker','exec',item['container'],'rcon-cli','save-on',timeout=20).lower()
            if 'saving' not in result or not any(word in result for word in ['on','enabled']):raise ValueError('Automatisches Speichern konnte nicht wieder aktiviert werden. Bitte Konsole prüfen; der Dienst versucht es erneut.')
            update_profile_fields(item['id'],backup_resume_pending=False)
    update_profile_fields(item['id'],backup_last_success=time.time(),backup_error='')
    if live and not paused:backup_chat(item,'end')
    try:cleanup=snapshot_prune(item)
    except (ValueError,OSError,subprocess.TimeoutExpired) as error:cleanup='Bereinigung nicht ausgeführt: '+str(error)
    return {'message':'Sicherung erstellt. '+cleanup,'name':target.name}

def update_profile_fields(identifier,**values):
    saved=registry().read();item=next((p for p in saved['items'] if p['id']==identifier),None)
    if item is not None:item.update(values);registry().write(saved)

def autopause_paused(item):
    marker=Path(item['folder'])/'.paused'
    if marker.is_symlink():raise ValueError('Unsicherer Auto-Pause-Marker.')
    return marker.is_file()

def runtime_backup_due(item):
    hours=item.get('backup_interval_hours',0)
    if hours not in [2,3,6,12] or not running(item['container']):return None
    if autopause_paused(item):return None
    container=inspect_container(item['container'])
    if not container or not container.get('State',{}).get('Running') or container.get('State',{}).get('Restarting'):return None
    started=container['State'].get('StartedAt','')
    try:stamp=datetime.fromisoformat(started.replace('Z','+00:00')).timestamp()
    except (ValueError,TypeError):raise ValueError('Serverstartzeit ist nicht verfügbar.')
    return max(stamp,item.get('backup_last_success',0),item.get('backup_runtime_resume_at',0))+hours*3600

def backup_info(item,now=None,is_running=False):
    now=now or datetime.now().astimezone();last=item.get('backup_last_success');candidates=[]
    if last is None and Path(item['folder']).parent.resolve()==INSTANCES.resolve():
        cached=BACKUP_LAST_CACHE.get(item['id'])
        if not cached or time.time()-cached[0]>300:
            try:last=max((p['created'] for p in snapshot_list(item) if p['created'] is not None),default=None)
            except (ValueError,OSError,subprocess.TimeoutExpired):last=None
            BACKUP_LAST_CACHE[item['id']]=(time.time(),last)
        else:last=cached[1]
    at=item.get('backup_daily_at','')
    if re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',at):
        hour,minute=map(int,at.split(':'));due=now.replace(hour=hour,minute=minute,second=0,microsecond=0)
        if item.get('backup_daily_done')==now.date().isoformat():due+=timedelta(days=1)
        candidates.append((due.timestamp(),'daily'))
    if is_running:
        try:
            due=runtime_backup_due(item)
            if due is not None:candidates.append((due,'runtime'))
        except (ValueError,OSError,subprocess.TimeoutExpired):pass
    try:paused=autopause_paused(item) and is_running
    except (OSError,ValueError):paused=False
    due,reason=min(candidates) if candidates else (None,'paused' if paused and item.get('backup_interval_hours') else 'stopped' if item.get('backup_interval_hours') and not is_running else 'before_update' if item.get('backup_before_update') else 'off')
    if due is not None and item.get('backup_last_attempt',0)>=(last or 0):due=max(due,item.get('backup_last_attempt',0)+3600)
    return {'backup_last':last,'backup_next':due,'backup_next_reason':reason,'backup_interval_hours':item.get('backup_interval_hours',0),'backup_error':item.get('backup_error','')}

def latest_minecraft_release():
    if time.time()-LATEST_RELEASE_CACHE.get('at',0)<900 and LATEST_RELEASE_CACHE.get('version'):return LATEST_RELEASE_CACHE['version']
    request=urllib.request.Request('https://piston-meta.mojang.com/mc/game/version_manifest_v2.json',headers={'User-Agent':'BlockDeck/2.0','Accept':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect).open(request,timeout=15) as response:
            raw=response.read(4*1024*1024+1)
            if len(raw)>4*1024*1024:raise ValueError('Versionsliste ist zu groß.')
            data=json.loads(raw);version=data['latest']['release']
            if not isinstance(version,str) or not re.fullmatch(r'\d+\.\d+(?:\.\d+)?',version) or not any(v.get('id')==version and v.get('type')=='release' for v in data['versions']):raise ValueError('Keine gültige stabile Version gefunden.')
    except (OSError,ValueError,KeyError,TypeError) as error:raise ValueError('Neueste Minecraft-Version konnte nicht geladen werden. Bitte Version manuell eintragen.') from error
    LATEST_RELEASE_CACHE.update(at=time.time(),version=version);return version

def backup_before_pack(pack):
    saved=registry().read();current=registry().current()
    same=[p for p in saved['items'] if p.get('modpack') and p['modpack'].get('source','modrinth')==pack.get('source','modrinth') and p['modpack']['project_id']==pack['project_id']]
    source=next((p for p in same if profile_key(p['modpack'])==profile_key(pack)),None) or (current if current in same or not same else same[-1])
    if source.get('backup_before_update',False):snapshot_create(source,'_vor-modpack-update')

def backup_tick(now=None):
    if not registry().exists():return
    now=now or datetime.now().astimezone();stamp=now.timestamp()
    for item in registry().read()['items']:
        try:
            is_running=running(item['container']);paused=autopause_paused(item);was_paused=bool(item.get('backup_paused_state'));resumed=False
            if paused and not was_paused:update_profile_fields(item['id'],backup_paused_state=True)
            elif not paused and was_paused and is_running:
                update_profile_fields(item['id'],backup_paused_state=False,backup_runtime_resume_at=stamp);resumed=True
        except Exception:continue
        if resumed:continue
        if item.get('backup_resume_pending'):
            try:
                if running(item['container']):
                    result=run('docker','exec',item['container'],'rcon-cli','save-on',timeout=20).lower()
                    if 'saving' not in result or not any(word in result for word in ['on','enabled']):continue
                update_profile_fields(item['id'],backup_resume_pending=False)
            except Exception:continue
        at=item.get('backup_daily_at','')
        daily=bool(re.fullmatch(r'\d{2}:\d{2}',at) and now.strftime('%H:%M')>=at and item.get('backup_daily_done')!=now.date().isoformat())
        try:runtime=runtime_backup_due(item)
        except Exception as error:
            update_profile_fields(item['id'],backup_error=str(error)[:500]);continue
        if not daily and (runtime is None or runtime>stamp):continue
        if stamp-item.get('backup_last_attempt',0)<3600:continue
        update_profile_fields(item['id'],backup_last_attempt=stamp)
        try:
            snapshot_create(item);values={'backup_error':''}
            if daily:values['backup_daily_done']=now.date().isoformat()
            update_profile_fields(item['id'],**values)
        except Exception as error:update_profile_fields(item['id'],backup_error=str(error)[:500])

def backup_worker():
    while True:
        try:
            with LOCK:
                backup_tick()
                management.Manager(globals()).restart_tick()
        except Exception:pass
        time.sleep(30)

def snapshot_restore(item,name):
    folder=snapshot_context(item);snapshot_stopped(item,folder)
    if not snapshot_name_allowed(item,name):raise ValueError('Ungültiger Sicherung für dieses Profil.')
    source=SNAPSHOTS/name
    if source.is_symlink() or not source.is_dir() or source.resolve().parent!=SNAPSHOTS.resolve():raise ValueError('Sicherung nicht gefunden oder ungültiger Pfad.')
    run('btrfs','subvolume','show',str(source),timeout=15)
    for path in [folder,source]:
        if run('btrfs','subvolume','list','-o',str(path),timeout=20).strip():raise ValueError('Verschachtelte Subvolumes werden nicht automatisch wiederhergestellt.')
    config=source/'blockdeck-instance.json';values=instance_settings(source) if config.exists() or config.is_symlink() else None
    pack=item.get('modpack');restored_pack=instance_pack_record(source) if pack else None
    if restored_pack:
        if restored_pack['project_id']!=pack['project_id'] or restored_pack.get('source','modrinth')!=pack.get('source','modrinth'):raise ValueError('Diese Pack-Sicherung gehört zu einem anderen Modpack.')
        pack=restored_pack
        if values is None:values=validate(dict(item['settings'],version=pack['game_version'],loader=pack['loader'],loader_version=''))
    if values and pack and (values['version']!=pack['game_version'] or values['loader']!=pack['loader']):raise ValueError('Sicherung-Einstellungen passen nicht zur ausgewählten Pack-Version.')
    staging=INSTANCES/('.blockdeck-restore-'+secrets.token_hex(10))
    previous=INSTANCES/('.blockdeck-before-restore-'+secrets.token_hex(10))
    backup=new_snapshot_path(folder,'_vor-wiederherstellung')
    run('btrfs','subvolume','snapshot','-r',str(folder),str(backup),timeout=45)
    update_profile_fields(item['id'],backup_last_success=time.time(),backup_error='')
    run('btrfs','subvolume','snapshot',str(source),str(staging),timeout=45)
    try:
        # Keep both renames inside the same directory/mount. systemd may bind
        # /data/minecraft and /data/snapshots as separate writable mounts.
        folder.rename(previous)
        try:staging.rename(folder)
        except OSError:
            previous.rename(folder);raise
    except OSError as error:
        raise ValueError('Wiederherstellung konnte nicht abgeschlossen werden: '+str(error)+'. Wiederherstellungskopie: '+str(staging)+', vorherige Instanz: '+str(previous)+', Sicherungsstand: '+str(backup)+'. Es wurden keine Subvolumes gelöscht.')
    if values:
        saved=registry().read();target=next(p for p in saved['items'] if p['id']==item['id']);target['settings']=values
        if restored_pack:target.update(modpack=restored_pack,pack_update_pending=False)
        registry().write(saved)
        if saved['active']==item['id']:atomic_json('settings.json',values)
        if restored_pack and saved['active']==item['id']:atomic_json('modpack.json',restored_pack)
        if restored_pack and (ROOT/'instances.json').exists():
            links=json.loads((ROOT/'instances.json').read_text())
            if links.get(profile_key(item['modpack']))==folder.name:links.pop(profile_key(item['modpack']))
            links[profile_key(restored_pack)]=folder.name;atomic_json('instances.json',links)
    saved=registry().read();target=next(p for p in saved['items'] if p['id']==item['id'])
    target.setdefault('retired_subvolumes',[]).append(str(previous));registry().write(saved)
    return {'message':'Sicherung wiederhergestellt. Server bleibt gestoppt. Der vorherige Stand wurde als Sicherung behalten.','backup':backup.name}

def validate_icon(raw):
    if len(raw)>131072 or not raw.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Icon muss ein PNG mit 64 × 64 Pixeln sein.')
    offset=8;chunks=[]
    while offset+12<=len(raw):
        size=struct.unpack('>I',raw[offset:offset+4])[0];kind=raw[offset+4:offset+8];end=offset+8+size
        if end+4>len(raw) or zlib.crc32(raw[offset+4:end])&0xffffffff!=struct.unpack('>I',raw[end:end+4])[0]:raise ValueError('Beschädigtes PNG-Icon.')
        if not chunks and (kind!=b'IHDR' or size!=13 or struct.unpack('>II',raw[offset+8:offset+16])!=(64,64)):raise ValueError('Icon muss 64 × 64 Pixel groß sein.')
        chunks.append(kind);offset=end+4
        if kind==b'IEND':break
    if offset!=len(raw) or not chunks or chunks[-1]!=b'IEND' or b'IDAT' not in chunks:raise ValueError('Unvollständiges PNG-Icon.')
    return raw

def profile_icon(item):
    path=profile_folder(item)/'server-icon.png'
    if not path.is_file() or path.is_symlink() or path.stat().st_size>131072:return None
    return 'data:image/png;base64,'+base64.b64encode(validate_icon(path.read_bytes())).decode('ascii')

def save_profile_icon(item,raw):
    raw=validate_icon(raw);folder=profile_folder(item);folder.mkdir(parents=True,exist_ok=True);path=folder/'server-icon.png'
    if path.is_symlink():raise ValueError('Symbolische Verknüpfung für das Icon nicht erlaubt.')
    temp=folder/('.blockdeck-icon-'+secrets.token_hex(8)+'.tmp')
    try:
        with temp.open('xb') as stream:stream.write(raw)
        os.chmod(temp,0o644)
        if hasattr(os,'chown'):
            owner=folder.stat();os.chown(temp,owner.st_uid,owner.st_gid)
        temp.replace(path)
    finally:temp.unlink(missing_ok=True)

def instance_pack_record(folder,pack=None):
    directory=Path(folder)/'.blockdeck';path=directory/'pack-profile.json'
    if directory.is_symlink() or path.is_symlink():raise ValueError('Unsicherer Pfad der Pack-Sicherung.')
    if pack is None:
        if not path.exists():return None
        if path.stat().st_size>16384:raise ValueError('Pack-Sicherungsdatei zu groß.')
        value=json.loads(path.read_text())
        if not isinstance(value,dict):raise ValueError('Ungültige Pack-Sicherungsdatei.')
        for key in ['project_id','version_id']:
            if value.get('source')=='curseforge':cf_id(value.get(key))
            else:valid_id(value.get(key))
        if value.get('source','modrinth') not in ['modrinth','curseforge'] or value.get('loader') not in ['FABRIC','FORGE','NEOFORGE'] or not re.fullmatch(r'\d+\.\d+(?:\.\d+)?',str(value.get('game_version',''))):raise ValueError('Ungültige Pack-Sicherung.')
        if value.get('source')=='curseforge' and not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,200}',str(value.get('slug',''))):raise ValueError('Ungültige Pack-Sicherung.')
        if any(not isinstance(value.get(key),str) or len(value[key])>300 for key in ['title','version_name']):raise ValueError('Ungültige Pack-Sicherung.')
        return value
    if not directory.exists():
        directory.mkdir();os.chmod(directory,0o755)
        if hasattr(os,'chown'):
            owner=Path(folder).stat();os.chown(directory,owner.st_uid,owner.st_gid)
    temp=directory/('pack-'+secrets.token_hex(8)+'.tmp')
    try:
        with temp.open('x') as stream:json.dump(pack,stream)
        os.chmod(temp,0o644)
        if hasattr(os,'chown'):
            owner=Path(folder).stat();os.chown(temp,owner.st_uid,owner.st_gid)
        temp.replace(path)
    finally:temp.unlink(missing_ok=True)

def local_json(folder,name):
    path=Path(folder)/name
    if path.is_symlink():raise ValueError('Symbolische Verknüpfung für Manifest nicht erlaubt.')
    if not path.is_file():return None
    if path.stat().st_size>2*1024*1024:raise ValueError('Manifest zu groß.')
    value=json.loads(path.read_text(encoding='utf-8-sig'))
    return value if isinstance(value,dict) else None

def manifest_settings(folder):
    modrinth=local_json(folder,'modrinth.index.json');cf=local_json(folder,'manifest.json');settings={}
    if modrinth and modrinth.get('game')=='minecraft' and isinstance(modrinth.get('dependencies'),dict):
        dependencies=modrinth['dependencies'];settings['version']=dependencies.get('minecraft','')
        loaders=[(key,label) for key,label in [('forge','FORGE'),('neoforge','NEOFORGE'),('fabric-loader','FABRIC')] if key in dependencies]
        if len(loaders)==1:settings.update(loader=loaders[0][1],loader_version=str(dependencies[loaders[0][0]]))
    elif cf and cf.get('manifestType')=='minecraftModpack':
        minecraft=cf.get('minecraft',{})
        if not isinstance(minecraft,dict):raise ValueError('Ungültiges Minecraft-Manifest.')
        settings['version']=minecraft.get('version','')
        loaders=minecraft.get('modLoaders',[])
        if not isinstance(loaders,list) or not all(isinstance(v,dict) for v in loaders):raise ValueError('Ungültige Modloader im Manifest.')
        primary=[v for v in loaders if v.get('primary')] or loaders
        if len(primary)==1:
            match=re.fullmatch(r'(forge|neoforge|fabric)-([0-9][A-Za-z0-9.\-]*)',str(primary[0].get('id','')))
            if match:settings.update(loader={'forge':'FORGE','neoforge':'NEOFORGE','fabric':'FABRIC'}[match.group(1)],loader_version=match.group(2))
    if settings.get('loader') and settings.get('version'):
        validate(dict(DEFAULT,**settings));return settings
    return {}

def memory_recommendation(folder):
    for name in ['user_jvm_args.txt','run.sh','start.sh']:
        path=Path(folder)/name
        if path.is_file() and not path.is_symlink() and path.stat().st_size<=131072:
            text='\n'.join(line.split(' #',1)[0] for line in path.read_text(errors='replace').splitlines() if not line.lstrip().startswith('#'))
            matches=re.findall(r'(?<!\S)-Xmx([0-9]+)([gGmM])(?:\s|$)',text)
            values={int(n)*(1024 if unit.lower()=='g' else 1) for n,unit in matches}
            if len(values)==1:return {'mb':values.pop(),'source':name+' (Server-RAM)'}
    manifest=local_json(folder,'manifest.json')
    minecraft=manifest.get('minecraft',{}) if manifest else {}
    value=minecraft.get('recommendedRam') if isinstance(minecraft,dict) else None
    if type(value) is int and 128<=value<=262144:return {'mb':value,'source':'Pack-Manifest (Launcher-Empfehlung)'}
    return None

def apply_pack_memory(pack,values,recommendation):
    result=dict(values)
    if recommendation and type(recommendation.get('mb')) is int and 128<=recommendation['mb']<=262144:
        pack['recommended_memory_mb']=recommendation['mb'];pack['memory_source']=recommendation['source']
        gb=(recommendation['mb']+1023)//1024
        if 1<=gb<=10:result['memory']=str(gb);pack['memory_applied']=True
        else:pack['memory_applied']=False
    return validate(result)

def archive_memory(raw,source):
    if len(raw)>16*1024*1024:return None
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        def read(name,limit=131072):
            try:
                entry=archive.getinfo(name)
                if entry.file_size>limit:return None
                with archive.open(entry) as stream:return stream.read(limit+1)
            except KeyError:return None
        for name in ['server-overrides/user_jvm_args.txt','overrides/user_jvm_args.txt','user_jvm_args.txt']:
            content=read(name)
            if content:
                text='\n'.join(line for line in content.decode('utf-8',errors='replace').splitlines() if not line.lstrip().startswith('#'))
                matches=re.findall(r'(?<!\S)-Xmx([0-9]+)([gGmM])(?:\s|$)',text);values={int(n)*(1024 if unit.lower()=='g' else 1) for n,unit in matches}
                if len(values)==1:return {'mb':values.pop(),'source':'Pack-Serverdatei'}
        content=read('manifest.json',2*1024*1024)
        if source=='curseforge' and content:
            manifest=json.loads(content.decode('utf-8-sig'))
            minecraft=manifest.get('minecraft',{}) if isinstance(manifest,dict) else {}
            value=minecraft.get('recommendedRam') if isinstance(minecraft,dict) else None
            if type(value) is int:return {'mb':value,'source':'Pack-Manifest (Launcher-Empfehlung)'}
    return None

def remote_memory(raw,source):
    if source=='curseforge':url=raw.get('downloadUrl');size=raw.get('fileLength',0)
    else:
        files=[f for f in raw.get('files',[]) if str(f.get('filename','')).endswith('.mrpack')];file=next((f for f in files if f.get('primary')),files[0] if files else {})
        url=file.get('url');size=file.get('size',0)
    if not isinstance(url,str) or type(size) is not int or size>16*1024*1024:return None
    parsed=urlsplit(url);host=parsed.hostname or ''
    if parsed.scheme!='https' or parsed.username or parsed.password or parsed.port or not (host=='cdn.modrinth.com' if source=='modrinth' else host.endswith('.forgecdn.net')):return None
    try:
        with urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url,headers={'User-Agent':'BlockDeck/2.0'}),timeout=15) as response:content=response.read(16*1024*1024+1)
        return archive_memory(content,source)
    except (OSError,ValueError,zipfile.BadZipFile,KeyError):return None

def cf_key():
    p=ROOT/'curseforge.key'
    if not p.exists(): raise ValueError('CurseForge fehlt noch der API-Schlüssel. Auf dem Mini-PC sudo python3 configure-curseforge.py aus dem aktuellen Paket ausführen.')
    return p.read_text().strip()
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl): return None
def curseforge(path,params=None):
    url='https://api.curseforge.com/v1/'+path
    if params: url+='?'+urlencode(params)
    req=urllib.request.Request(url,headers={'x-api-key':cf_key(),'Accept':'application/json','User-Agent':'BlockDeck/1.2'})
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=20) as r:
            raw=r.read(8*1024*1024+1)
            if len(raw)>8*1024*1024: raise ValueError('CurseForge-Antwort zu groß.')
            return json.loads(raw)['data']
    except urllib.error.HTTPError as e:
        if e.code in [401,403]: raise ValueError('CurseForge lehnt den API-Schlüssel ab. Bitte auf dem Mini-PC erneut einrichten.')
        if e.code==429: raise ValueError('CurseForge-Anfragelimit erreicht. Bitte später erneut versuchen.')
        raise ValueError('CurseForge-Anfrage fehlgeschlagen (HTTP '+str(e.code)+').')
    except (urllib.error.URLError,TimeoutError): raise ValueError('CurseForge ist gerade nicht erreichbar.')
def cf_id(value):
    if not isinstance(value,(str,int)) or isinstance(value,bool) or not re.fullmatch(r'[1-9][0-9]{0,12}',str(value)): raise ValueError('Ungültige CurseForge-ID.')
    return str(value)
def cf_version(v):
    if v.get('isServerPack') or not v.get('isAvailable') or not v.get('serverPackFileId'): return None
    names=v.get('gameVersions',[])
    loader=next((label for name,label in [('NeoForge','NEOFORGE'),('Fabric','FABRIC'),('Forge','FORGE')] if name in names),None)
    game=next((x for x in names if re.fullmatch(r'\d+\.\d+(?:\.\d+)?',x)),None)
    if not loader or not game: return None
    return {'id':cf_id(v['id']),'name':v.get('displayName',str(v['id'])),'number':str(v['id']),'game_version':game,'loader':loader,'release_type':{1:'release',2:'beta',3:'alpha'}.get(v.get('releaseType'),'release')}
def select_cf_pack(project_id,version_id):
    if not registry().exists():stopped()
    project_id=cf_id(project_id); version_id=cf_id(version_id)
    project=curseforge('mods/'+project_id)
    if project.get('gameId')!=432 or project.get('classId')!=4471 or project.get('allowModDistribution') is False: raise ValueError('Kein für automatische Downloads freigegebenes Minecraft-Modpack.')
    v=curseforge('mods/'+project_id+'/files/'+version_id)
    if str(v.get('modId'))!=project_id: raise ValueError('Version gehört nicht zum ausgewählten Modpack.')
    info=cf_version(v)
    if not info: raise ValueError('Keine unterstützte Version mit zugehörigem Serverpack verfügbar.')
    slug=project.get('slug','')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,200}',slug): raise ValueError('Ungültiger CurseForge-Projektname.')
    profile={'source':'curseforge','project_id':project_id,'version_id':version_id,'slug':slug,'title':project['name'],'version_name':info['name'],'game_version':info['game_version'],'loader':info['loader']}
    profile['_raw']=v;save_pack_profile(profile); start(); return profile
def atomic_json(name,data):
    p=ROOT/(name+'.tmp'); p.write_text(json.dumps(data)); p.replace(ROOT/name)
    if name in ['settings.json','modpack.json'] and registry().exists():registry().update(**{'settings' if name=='settings.json' else 'modpack':data})
def pack_fixes(pack):
    path=ROOT/'compatibility/curseforge'/pack['project_id']/(pack['version_id']+'.json')
    local=data_dir()/'.blockdeck/curseforge-exclusions.json'
    if not path.exists() and not local.exists(): return {}
    d=json.loads(path.read_text()) if path.exists() else {}
    if local.exists():
        if local.is_symlink() or not local.resolve().is_relative_to(data_dir().resolve()): raise ValueError('Unsicherer Instanz-Konfigurationspfad.')
        extra=json.loads(local.read_text())
        for key in ['exclude_mods','exclude_overrides']:d[key]=d.get(key,[])+extra.get(key,[])
    exclusions=d.get('exclude_mods',[]); overrides=d.get('exclude_overrides',[])
    if not isinstance(exclusions,list) or len(exclusions)>50 or not all(isinstance(x,str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,200}',x) for x in exclusions): raise ValueError('Ungültige Mod-Ausschlussliste.')
    if not isinstance(overrides,list) or len(overrides)>50 or not all(isinstance(x,str) and re.fullmatch(r'mods/[A-Za-z0-9_.+*\-]{1,200}\.jar',x) for x in overrides): raise ValueError('Ungültige Datei-Ausschlussliste.')
    return {'CF_EXCLUDE_MODS':','.join(exclusions),'CF_OVERRIDES_EXCLUSIONS':','.join(overrides),'CF_FORCE_SYNCHRONIZE':'true'}
def modrinth(path,params=None):
    url='https://api.modrinth.com/v2/'+path
    if params: url+='?'+urlencode(params)
    req=urllib.request.Request(url,headers={'User-Agent':'BlockDeck/1.1 (Minecraft server dashboard)','Accept':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=20) as r:
            raw=r.read(8*1024*1024+1)
            if len(raw)>8*1024*1024: raise ValueError('Modrinth-Antwort zu groß.')
            return json.loads(raw)
    except (urllib.error.URLError,TimeoutError): raise ValueError('Modrinth ist gerade nicht erreichbar oder begrenzt Anfragen. Bitte später erneut versuchen.')

def modrinth_fixes():
    folder=data_dir().resolve();path=folder/'.blockdeck/modrinth-exclusions.json'
    if not path.exists():return {}
    if path.is_symlink() or not path.resolve().is_relative_to(folder):raise ValueError('Unsicherer Modrinth-Konfigurationspfad.')
    d=json.loads(path.read_text());files=d.get('exclude_files',[]);overrides=d.get('exclude_overrides',[])
    if not isinstance(files,list) or len(files)>50 or not all(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9_.+\-]{1,200}\.jar',x) for x in files):raise ValueError('Ungültige Modrinth-Datei-Ausschlussliste.')
    if not isinstance(overrides,list) or len(overrides)>50 or not all(isinstance(x,str) and re.fullmatch(r'mods/[A-Za-z0-9_.+\-]{1,200}\.jar',x) for x in overrides):raise ValueError('Ungültige Modrinth-Override-Liste.')
    return {'MODRINTH_EXCLUDE_FILES':','.join(files),'MODRINTH_OVERRIDES_EXCLUSIONS':','.join(overrides),'MODRINTH_FORCE_SYNCHRONIZE':'true'}
def valid_id(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9]{1,32}',value): raise ValueError('Ungültige Modrinth-ID.')
    return value
def version_info(v):
    loaders=[x for x in v.get('loaders',[]) if x in ['fabric','forge','neoforge']]
    games=[x for x in v.get('game_versions',[]) if re.fullmatch(r'\d+\.\d+(?:\.\d+)?',x)]
    if not loaders or not games or not any(f.get('filename','').endswith('.mrpack') for f in v.get('files',[])): return None
    return {'id':v['id'],'name':v.get('name',v['id']),'number':v.get('version_number',''),'game_version':games[-1],'loader':loaders[0].upper(),'release_type':v.get('version_type','release')}
def select_pack(project_id,version_id):
    if not registry().exists():stopped()
    project_id=valid_id(project_id); version_id=valid_id(version_id)
    project=modrinth('project/'+project_id)
    if project.get('project_type')!='modpack' or project.get('server_side')=='unsupported': raise ValueError('Dieses Projekt ist kein serverfähiges Modpack.')
    v=modrinth('version/'+version_id)
    if v.get('project_id')!=project_id: raise ValueError('Version gehört nicht zum ausgewählten Modpack.')
    info=version_info(v)
    if not info: raise ValueError('Diese Version wird noch nicht unterstützt (Fabric, Forge oder NeoForge mit .mrpack nötig).')
    profile={'project_id':project_id,'version_id':version_id,'title':project['title'],'version_name':info['name'],'game_version':info['game_version'],'loader':info['loader']}
    profile['_raw']=v;save_pack_profile(profile)
    start()
    return profile
def running(name=None):
    p=subprocess.run(['docker','inspect','-f','{{.State.Running}}',name or container_name()],capture_output=True,text=True,timeout=15)
    return p.returncode==0 and p.stdout.strip()=='true'

def cpu_power_status():
    with CPU_POWER_LOCK:return dict(CPU_POWER_STATUS)

def cpu_governor_policies():
    policies=[];root=Path('/sys/devices/system/cpu/cpufreq')
    for governor_file in sorted(root.glob('policy*/scaling_governor')):
        policy=governor_file.parent
        try:
            governor=governor_file.read_text().strip()
            available=(policy/'scaling_available_governors').read_text().split()
            cpus=(policy/'related_cpus').read_text().split()
            if not cpus:cpus=(policy/'affected_cpus').read_text().split()
            if governor and cpus:policies.append({'cpus':','.join(cpus),'governor':governor,'available':available})
        except OSError:continue
    return policies

def sync_cpu_governor():
    """Use cpupower's performance governor only while a BlockDeck server runs."""
    global CPU_POWER_STATUS
    with CPU_POWER_LOCK:
        executable=shutil.which('cpupower')
        if not executable:
            CPU_POWER_STATUS={'available':False,'supported':False,'mode':'','managed':False,'previous':'','servers_active':False,'error':'cpupower fehlt'}
            return
        try:
            policies=cpu_governor_policies()
            if not policies:raise OSError('Keine cpufreq-Governor-Einstellungen unter /sys gefunden')
            supported=all('performance' in policy['available'] for policy in policies)
            powersave_supported=all('powersave' in policy['available'] for policy in policies)
            current=', '.join(sorted(set(policy['governor'] for policy in policies)))
            ps=subprocess.run(['docker','ps','-q','--filter','label=blockdeck.managed=true'],capture_output=True,text=True,timeout=5)
            if ps.returncode:raise OSError((ps.stderr or 'Docker-Status konnte nicht abgefragt werden').strip()[:300])
            servers_active=bool(ps.stdout.strip())
            state_path=ROOT/'cpu-governors.json'
            try:
                saved=json.loads(state_path.read_text()) if state_path.is_file() and not state_path.is_symlink() else {}
                previous=saved.get('policies',[]) if isinstance(saved,dict) else []
                if not isinstance(previous,list):previous=[]
            except (OSError,ValueError,TypeError):previous=[]
            managed=bool(previous)
            error=''
            if servers_active and supported and current!='performance':
                if not managed:
                    previous=[{'cpus':policy['cpus'],'governor':policy['governor']} for policy in policies]
                    if previous:
                        atomic_json('cpu-governors.json',{'policies':previous,'changed_at':time.time()})
                        managed=True
                if managed:
                    changed=subprocess.run([executable,'frequency-set','-g','performance'],capture_output=True,text=True,timeout=8)
                    if changed.returncode:error=(changed.stderr or changed.stdout or 'Governor performance konnte nicht aktiviert werden').strip()[:300]
                    else:current='performance'
            elif not servers_active and managed:
                current_by_cpu={cpu:policy['governor'] for policy in policies for cpu in policy['cpus'].split(',')}
                available_by_cpu={cpu:policy['available'] for policy in policies for cpu in policy['cpus'].split(',')}
                for saved_policy in previous:
                    if not isinstance(saved_policy,dict):continue
                    governor=str(saved_policy.get('governor',''))
                    cpus=str(saved_policy.get('cpus',''))
                    if not re.fullmatch(r'[0-9,]+',cpus) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',governor):continue
                    # Preserve any governor a user changed manually while servers ran.
                    if any(current_by_cpu.get(cpu)!='performance' for cpu in cpus.split(',')):continue
                    target='powersave' if governor=='performance' and all('powersave' in available_by_cpu.get(cpu,[]) for cpu in cpus.split(',')) else governor
                    changed=subprocess.run([executable,'-c',cpus,'frequency-set','-g',target],capture_output=True,text=True,timeout=8)
                    if changed.returncode:error=(changed.stderr or changed.stdout or 'Vorheriger CPU-Governor konnte nicht wiederhergestellt werden').strip()[:300];break
                if not error:
                    try:state_path.unlink(missing_ok=True)
                    except OSError as exc:error=str(exc)[:300]
                    if not error:managed=False;previous=[]
            elif not servers_active and current=='performance' and powersave_supported:
                changed=subprocess.run([executable,'frequency-set','-g','powersave'],capture_output=True,text=True,timeout=8)
                if changed.returncode:error=(changed.stderr or changed.stdout or 'Governor powersave konnte nicht aktiviert werden').strip()[:300]
            if servers_active and not supported:error='Governor performance wird von diesem Kernel/CPU nicht angeboten'
            policies=cpu_governor_policies()
            current=', '.join(sorted(set(policy['governor'] for policy in policies)))
            CPU_POWER_STATUS={'available':True,'supported':supported,'mode':current,'managed':managed,'previous':', '.join(sorted(set(item.get('governor','') for item in previous if isinstance(item,dict)))),'servers_active':servers_active,'error':error}
        except (OSError,subprocess.TimeoutExpired) as exc:
            CPU_POWER_STATUS={'available':True,'supported':False,'mode':'','managed':False,'previous':'','servers_active':False,'error':str(exc)[:300]}

def cpu_power_worker():
    while True:
        try:sync_cpu_governor()
        except Exception:pass
        time.sleep(20)

def modpack_updates(item):
    pack=item.get('modpack')
    if not pack:raise ValueError('Dieses Profil verwendet kein verwaltetes Modpack.')
    cf=pack.get('source')=='curseforge'
    if cf:
        current=curseforge('mods/'+cf_id(pack['project_id'])+'/files/'+cf_id(pack['version_id']))
        versions=curseforge('mods/'+pack['project_id']+'/files',{'pageSize':50})
        baseline=current.get('fileDate','');pairs=[(v.get('fileDate',''),cf_version(v)) for v in versions if str(v.get('modId'))==pack['project_id']]
    else:
        current=modrinth('version/'+valid_id(pack['version_id']))
        versions=modrinth('project/'+valid_id(pack['project_id'])+'/version')
        baseline=current.get('date_published','');pairs=[(v.get('date_published',''),version_info(v)) for v in versions if v.get('project_id')==pack['project_id']]
    result=[info for date,info in sorted(pairs,key=lambda pair:pair[0],reverse=True) if info and info['id']!=pack['version_id'] and info['release_type']=='release' and date and baseline and date>baseline]
    return {'title':pack['title'],'current':pack['version_name'],'current_version':pack['version_id'],'versions':result}

def update_modpack(item,request):
    if pack_update_policy(profile_folder(item)) is False:raise ValueError('Modpack-Updates sind in blockdeck-instance.json deaktiviert.')
    pack=item.get('modpack')
    if not pack:raise ValueError('Dieses Profil verwendet kein verwaltetes Modpack.')
    if request.get('confirm') is not True or request.get('current_version')!=pack['version_id']:raise ValueError('Pack-Version hat sich geändert oder Bestätigung fehlt. Bitte erneut prüfen.')
    folder=snapshot_context(item);snapshot_stopped(item,folder)
    cf=pack.get('source')=='curseforge';version=cf_id(request.get('version_id')) if cf else valid_id(request.get('version_id'))
    if version==pack['version_id']:raise ValueError('Diese Pack-Version ist bereits installiert.')
    if cf:
        raw=curseforge('mods/'+cf_id(pack['project_id'])+'/files/'+version)
        if str(raw.get('modId'))!=pack['project_id']:raise ValueError('Version gehört nicht zu diesem Modpack.')
        info=cf_version(raw)
    else:
        raw=modrinth('version/'+version)
        if raw.get('project_id')!=pack['project_id']:raise ValueError('Version gehört nicht zu diesem Modpack.')
        info=version_info(raw)
    if not info or info['release_type']!='release':raise ValueError('Keine unterstützte stabile Pack-Version.')
    updated=dict(pack,version_id=version,version_name=info['name'],game_version=info['game_version'],loader=info['loader'])
    instance_pack_record(folder,pack)
    instance_settings(folder,validate(dict(item['settings'],version=pack['game_version'],loader=pack['loader'],loader_version='')))
    backup=snapshot_create(item,'_vor-modpack-update')
    for key in ['recommended_memory_mb','memory_source','memory_applied']:updated.pop(key,None)
    values=apply_pack_memory(updated,dict(item['settings'],version=info['game_version'],loader=info['loader'],loader_version=''),remote_memory(raw,'curseforge' if cf else 'modrinth'))
    instance_settings(folder,values)
    instance_pack_record(folder,updated)
    saved=registry().read();target=next(p for p in saved['items'] if p['id']==item['id'])
    target.update(modpack=updated,settings=values,pack_update_pending=True,last_pack_update_backup=backup['name']);registry().write(saved)
    mapping=ROOT/'instances.json'
    if mapping.exists():
        links=json.loads(mapping.read_text())
        if links.get(profile_key(pack))==folder.name:links.pop(profile_key(pack))
        links[profile_key(updated)]=folder.name;atomic_json('instances.json',links)
    activate_profile(item['id']);start()
    return {'message':'Sicherung erstellt. Modpack-Update und Serverstart angefordert. Fortschritt und Bereitschaft in der Konsole prüfen.'}
def stopped():
    if running(): raise ValueError('Bitte zuerst den Minecraft-Server stoppen.')

def link_pack(request):
    ensure_profiles();saved=registry().read()
    item=next((p for p in saved['items'] if p['id']==request.get('id')),None)
    if item is None:raise ValueError('Profil nicht gefunden.')
    if running(item['container']):raise ValueError('Bitte dieses Profil zuerst stoppen.')
    folder=profile_folder(item)
    if pack_update_policy(folder) is False:raise ValueError('Modpack-Updates sind in blockdeck-instance.json deaktiviert.')
    source=request.get('source');reference=str(request.get('project','')).strip()
    if source not in ['modrinth','curseforge']:raise ValueError('Bitte Plattform auswählen.')
    if reference.startswith('https://'):
        url=urlsplit(reference)
        host='www.curseforge.com' if source=='curseforge' else 'modrinth.com'
        prefix='/minecraft/modpacks/' if source=='curseforge' else '/modpack/'
        if url.hostname!=host or not url.path.startswith(prefix):raise ValueError('Bitte einen passenden Modpack-Link verwenden.')
        reference=url.path[len(prefix):].split('/')[0]
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,200}',reference):raise ValueError('Bitte Pack-Link, Projekt-ID oder Kurzname eingeben.')
    cf=source=='curseforge'
    if cf:
        if not reference.isdigit():
            matches=[p for p in curseforge('mods/search',{'gameId':432,'classId':4471,'searchFilter':reference,'pageSize':50}) if p.get('slug')==reference]
            if len(matches)!=1:raise ValueError('Pack nicht eindeutig gefunden. Bitte die numerische CurseForge-Projekt-ID eingeben.')
            reference=str(matches[0]['id'])
        project=curseforge('mods/'+cf_id(reference));identifier=cf_id(project['id'])
        if project.get('gameId')!=432 or project.get('classId')!=4471:raise ValueError('Kein Minecraft-Modpack.')
        raws=curseforge('mods/'+identifier+'/files',{'pageSize':50});title=project['name']
        pairs=[(v,cf_version(v)) for v in raws if str(v.get('modId'))==identifier]
    else:
        project=modrinth('project/'+reference);identifier=valid_id(project['id'])
        if project.get('project_type')!='modpack' or project.get('server_side')=='unsupported':raise ValueError('Kein serverfähiges Modpack.')
        raws=modrinth('project/'+identifier+'/version');title=project['title']
        pairs=[(v,version_info(v)) for v in raws if v.get('project_id')==identifier]
    manifest=manifest_settings(folder)
    compatible=[(raw,info) for raw,info in pairs if info and (not manifest or (info['game_version']==manifest['version'] and info['loader']==manifest['loader']))]
    if request.get('apply') is not True:return {'title':title,'project_id':identifier,'versions':[info for raw,info in compatible]}
    if request.get('confirm') is not True:raise ValueError('Installierte Pack-Version bitte bestätigen.')
    selected=next(((raw,info) for raw,info in compatible if info['id']==str(request.get('version_id'))),None)
    if not selected:raise ValueError('Version passt nicht zum Pack oder zum vorhandenen Manifest. Bitte neu laden.')
    raw,info=selected
    pack={'source':source,'project_id':identifier,'version_id':info['id'],'title':title,'version_name':info['name'],'game_version':info['game_version'],'loader':info['loader']}
    if cf:pack['slug']=project['slug']
    values=dict(item['settings'],version=info['game_version'],loader=info['loader'],loader_version=manifest.get('loader_version',''))
    values=apply_pack_memory(pack,values,memory_recommendation(folder) or remote_memory(raw,source))
    instance_pack_record(folder,pack);instance_settings(folder,values)
    item.update(modpack=pack,settings=values);registry().write(saved)
    if saved['active']==item['id']:atomic_json('settings.json',values);atomic_json('modpack.json',pack)
    return {'message':'Updates eingerichtet. Es wurde nichts installiert oder gestartet.'}
def validate(d):
    if not isinstance(d,dict) or set(d)-{'loader_version'}-set(DEFAULT): raise ValueError('Ungültige Einstellungsfelder.')
    d=dict(DEFAULT,**d)
    if type(d['autopause']) is not bool:raise ValueError('Ungültige Einstellung: autopause')
    d={k:(v if k=='autopause' else str(v)) for k,v in d.items()}
    if d.get('loader_version') and not re.fullmatch(r'\d+(?:\.\d+){1,4}(?:-[A-Za-z0-9.]+)?',d['loader_version']):raise ValueError('Ungültige Modloader-Version.')
    for k,values in {'loader':['FABRIC','FORGE','NEOFORGE','VANILLA','PAPER'],'memory':[str(n) for n in range(1,11)],'gamemode':['survival','creative','adventure','spectator'],'difficulty':['peaceful','easy','normal','hard']}.items():
        if d[k] not in values: raise ValueError('Ungültige Einstellung: '+k)
    if not re.fullmatch(r'\d+\.\d+(?:\.\d+)?',d['version']): raise ValueError('Ungültige Minecraft-Version.')
    for k,lo,hi in [('max_players',1,100),('view_distance',2,16)]:
        if not d[k].isdigit() or not lo<=int(d[k])<=hi: raise ValueError('Ungültige Einstellung: '+k)
    if not 1<=len(d['motd'])<=100 or any(ord(c)<32 for c in d['motd']): raise ValueError('Ungültiger Servername.')
    for key in ['playit_address','voicechat_address']:
        value=d.get(key,'').strip()
        if len(value)>253 or (value and not re.fullmatch(r'(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?):[0-9]{1,5}',value)):
            raise ValueError('Bitte eine Adresse im Format hostname:Port eingeben.')
        if value and not 1<=int(value.rsplit(':',1)[1])<=65535:raise ValueError('Der Playit-Port muss zwischen 1 und 65535 liegen.')
        d[key]=value
    return d
def load_folder_settings(folder,pack,baseline=None):
    path=Path(folder)/'blockdeck-instance.json'
    manifest=manifest_settings(folder)
    if not path.exists() and not path.is_symlink():
        if not manifest:return None
        d=dict(baseline or settings());before=None
    else:d=instance_settings(folder);before=dict(d)
    d.update(manifest)
    if pack and (d['version']!=pack['game_version'] or d['loader']!=pack['loader']):raise ValueError('Instanzeinstellungen passen nicht zum Modpack. Version und Loader in blockdeck-instance.json prüfen.')
    if d!=before:instance_settings(folder,d)
    return d

def detect_instance(folder,ignore_saved=False,hint=None):
    folder=Path(folder);settings_path=folder/'blockdeck-instance.json'
    manifest=manifest_settings(folder)
    if manifest:
        values=instance_settings(folder) if settings_path.exists() and not ignore_saved else {}
        values.update(manifest)
        return {'name':folder.name[:80],'settings':values,'source':'Pack-Manifest','message':'Minecraft und genaue Loader-Version aus dem Pack-Manifest übernommen.'}
    if not ignore_saved and (settings_path.exists() or settings_path.is_symlink()):
        saved=instance_settings(folder)
        if not saved.get('loader_version'):
            found=detect_instance(folder,True,saved)['settings']
            if all(found.get(k)==saved[k] for k in ['version','loader']) and found.get('loader_version'):saved['loader_version']=found['loader_version']
        return {'name':folder.name[:80],'settings':saved,'source':'blockdeck-instance.json'}
    candidates={(hint['loader'],hint['version'])} if hint else set();sources=[]
    # Read text and filenames only. Never execute scripts or source shell variables.
    files=[folder/'run.sh',folder/'start.sh',folder/'server.sh',folder/'fabric-server-launcher.properties']
    texts=[]
    for path in files:
        if path.is_file() and not path.is_symlink() and path.stat().st_size<=131072:
            content=path.read_text(encoding='utf-8',errors='replace')
            texts.append('\n'.join(line.split(' #',1)[0] for line in content.splitlines() if not line.lstrip().startswith(('#','!'))));sources.append(path.name)
    names=[p.name for p in list(folder.iterdir())[:500] if p.is_file() and not p.is_symlink() and p.name.endswith('.jar') and 'installer' not in p.name.lower()]
    text='\n'.join(texts+names)
    version=r'(\d+\.\d+(?:\.\d+)?)'
    def installed_forge(game,build=None):
        jar_pattern=r'forge-'+re.escape(game)+r'-(\d+(?:\.\d+){1,4})(?:-universal)?\.jar'
        if any((m:=re.fullmatch(jar_pattern,name)) and (not build or m.group(1)==build) for name in names):return True
        base=folder/'libraries/net/minecraftforge/forge'
        if not base.is_dir() or any(p.is_symlink() for p in [folder/'libraries',folder/'libraries/net',folder/'libraries/net/minecraftforge',base]):return False
        for p in list(base.iterdir())[:100]:
            m=re.fullmatch(re.escape(game)+r'-(\d+(?:\.\d+){1,4})',p.name)
            args=p/'unix_args.txt'
            if m and (not build or m.group(1)==build) and not p.is_symlink() and args.is_file() and not args.is_symlink():return True
        return False
    for match in re.finditer(r'--fml\.mcVersion[ =]+[\"\x27]?'+version,text):
        loader='NEOFORGE' if 'neoforge' in text.lower() else ('FORGE' if 'forge' in text.lower() else None)
        if loader and (loader!='FORGE' or installed_forge(match.group(1))):candidates.add((loader,match.group(1)))
    for pattern,loader in [(r'(?:net/minecraftforge/forge/|(?<![A-Za-z])forge-)'+version+r'-','FORGE'),(r'fabric-server-mc\.'+version+r'-','FABRIC'),(r'(?:minecraft|game)[_-]?version\s*=\s*[\"\x27]?'+version,'FABRIC')]:
        for match in re.finditer(pattern,text,re.I):
            if loader=='FORGE' and not installed_forge(match.group(1)):continue
            if loader!='FABRIC' or 'fabric' in text.lower():candidates.add((loader,match.group(1)))
    library=folder/'libraries/net/minecraftforge/forge'
    if library.is_dir() and not any(p.is_symlink() for p in [folder/'libraries',folder/'libraries/net',folder/'libraries/net/minecraftforge',library]):
        for p in list(library.iterdir())[:100]:
            match=re.fullmatch(version+r'-.+',p.name)
            if match and not p.is_symlink() and installed_forge(match.group(1)):candidates.add(('FORGE',match.group(1)))
    result={'name':folder.name[:80],'settings':{},'source':', '.join(sources) or 'Dateinamen','message':'Version und Loader bitte prüfen und bei Bedarf selbst eintragen.'}
    if len(candidates)==1:
        loader,game=candidates.pop();result['settings']={'loader':loader,'version':game};result['message']='Version und Loader erkannt. Vor dem Speichern prüfen.'
        exact=set()
        number=r'(\d+(?:\.\d+){1,4}(?:-[A-Za-z0-9.]+)?)'
        if loader=='FORGE':
            for m in re.finditer(r'(?:net/minecraftforge/forge/|(?<![A-Za-z])forge-)'+re.escape(game)+r'-(\d+(?:\.\d+){1,4})',text):
                if installed_forge(game,m.group(1)):exact.add(m.group(1))
            if library.is_dir() and not any(p.is_symlink() for p in [folder/'libraries',folder/'libraries/net',folder/'libraries/net/minecraftforge',library]):
                for p in list(library.iterdir())[:100]:
                    m=re.fullmatch(re.escape(game)+r'-(\d+(?:\.\d+){1,4})',p.name)
                    if m and not p.is_symlink() and installed_forge(game,m.group(1)):exact.add(m.group(1))
            for m in re.finditer(r'--fml\.forgeVersion[ =]+'+number,text):
                if installed_forge(game,m.group(1)):exact.add(m.group(1))
        if loader=='FABRIC':
            for m in re.finditer(r'fabric-server-mc\.'+re.escape(game)+r'-loader\.(\d+(?:\.\d+){1,4})-launcher',text):exact.add(m.group(1))
            for m in re.finditer(r'(?:fabric-loader-version|fabric\.loader\.version|loaderVersion)\s*=\s*'+number,text):exact.add(m.group(1))
            fabric_library=folder/'libraries/net/fabricmc/fabric-loader'
            if fabric_library.is_dir() and not any(p.is_symlink() for p in [folder/'libraries',folder/'libraries/net',folder/'libraries/net/fabricmc',fabric_library]):
                for p in list(fabric_library.iterdir())[:100]:
                    if not p.is_symlink() and re.fullmatch(number,p.name):exact.add(p.name)
        if len(exact)==1:result['settings']['loader_version']=exact.pop()
        elif len(exact)>1:result['message']='Minecraft und Loader erkannt; mehrere Loader-Versionen gefunden. Genaue Loader-Version selbst auswählen.'
    elif len(candidates)>1:result['message']='Mehrere Versionen gefunden. Version und Loader bitte selbst auswählen.'
    return result

def import_instances():
    if not INSTANCES.is_dir() or not os.path.ismount(INSTANCES.parent):raise ValueError('/data muss eingehängt und /data/minecraft vorhanden sein.')
    ensure_profiles();known={Path(p['folder']).resolve() for p in registry().read()['items']}
    results=[]
    for entry in sorted(INSTANCES.iterdir(),key=lambda p:p.name.casefold()):
        if entry.name.startswith('.') or entry.is_symlink() or not entry.is_dir():continue
        try:
            folder=instance_dir(entry.name)
            if folder.resolve() in known:
                results.append({'name':entry.name,'status':'existing','detail':'Profil bereits vorhanden.'});continue
            detected=detect_instance(folder);d=detected['settings']
            if not d.get('version') or not d.get('loader'):
                results.append({'name':entry.name,'status':'needs_settings','detail':detected['message']});continue
            values=dict(DEFAULT,memory='4',motd=entry.name[:80]);values.update(d)
            pack=instance_pack_record(folder)
            if pack:values.update(version=pack['game_version'],loader=pack['loader'])
            values=apply_pack_memory(pack if pack is not None else {},values,memory_recommendation(folder))
            item=registry().add(entry.name[:80],values,pack,folder,select=False)
            instance_settings(folder,values)
            known.add(folder.resolve());results.append({'name':entry.name,'status':'added','id':item['id'],'detail':values['loader']+' · '+values['version']+' · '+values['memory']+' GB · Port automatisch beim Start'})
        except (ValueError,OSError,TypeError,KeyError) as error:
            results.append({'name':entry.name,'status':'error','detail':str(error)[:300]})
    count=sum(r['status']=='added' for r in results)
    return {'message':str(count)+' Profile hinzugefügt. Kein Server wurde gestartet.','results':results}

def pack_update_policy(folder):
    document=local_json(folder,'blockdeck-instance.json')
    policy=document.get('modpack_updates','auto') if document else 'auto'
    if type(policy) is not bool and policy!='auto':raise ValueError('modpack_updates muss true, false oder "auto" sein (außerhalb von settings).')
    return policy

def instance_settings(folder, values=None):
    """Portable settings only; no credentials, absolute paths or container IDs."""
    folder=Path(folder); path=folder/'blockdeck-instance.json'
    if path.is_symlink():raise ValueError('Symbolische Verknüpfung für Instanzeinstellungen nicht erlaubt.')
    if values is None:
        if not path.exists():raise ValueError('Noch keine blockdeck-instance.json in diesem Instanzordner. Einstellungen zuerst speichern.')
        if path.stat().st_size>16384:raise ValueError('Instanzeinstellungen sind zu groß.')
        document=json.loads(path.read_text(encoding='utf-8'))
        if document.get('schema')!=1:raise ValueError('Unbekanntes Format der Instanzeinstellungen.')
        return validate(document.get('settings',{}))
    values=validate(values)
    document={'schema':1,'settings':values}
    if path.exists():
        if path.stat().st_size>16384:raise ValueError('Instanzeinstellungen sind zu groß.')
        previous=local_json(folder,'blockdeck-instance.json')
        if not previous or previous.get('schema')!=1:raise ValueError('Unbekanntes Format der Instanzeinstellungen.')
        pack_update_policy(folder)
        document=dict(previous,settings=values)
    folder.mkdir(parents=True,exist_ok=True)
    temp=folder/('.blockdeck-settings-'+secrets.token_hex(8)+'.tmp')
    try:
        with temp.open('x',encoding='utf-8') as stream:json.dump(document,stream,indent=2)
        os.chmod(temp,0o644)
        if hasattr(os,'chown'):
            owner=folder.stat();os.chown(temp,owner.st_uid,owner.st_gid)
        temp.replace(path)
    finally:
        if temp.exists():temp.unlink()

def autopause_restore_path(folder):
    folder=Path(folder);directory=folder/'.blockdeck';path=directory/'autopause.json'
    if directory.is_symlink() or path.is_symlink():raise ValueError('Unsicherer Auto-Pause-Einstellungspfad.')
    return directory,path

def original_max_tick_time(folder):
    path=Path(folder)/'server.properties'
    if path.is_symlink():raise ValueError('server.properties darf keine symbolische Verknüpfung sein.')
    if not path.exists():return '60000'
    if not path.is_file() or path.stat().st_size>1024*1024:raise ValueError('server.properties ist ungültig oder zu groß.')
    value='60000'
    for line in path.read_text(encoding='iso-8859-1').splitlines():
        stripped=line.lstrip()
        if not stripped or stripped.startswith(('#','!')):continue
        match=re.fullmatch(r'max-tick-time\s*[=:]\s*(-?[0-9]+)\s*',stripped)
        if match:value=match.group(1)
    if value!='-1' and not 1<=int(value)<=2147483647:raise ValueError('Ungültiger max-tick-time in server.properties.')
    return value

def write_autopause_restore(folder,value=None):
    directory,path=autopause_restore_path(folder)
    if value is None:
        if path.exists():path.unlink()
        return
    if value!='-1' and (not str(value).isdigit() or not 1<=int(value)<=2147483647):raise ValueError('Ungültiger gespeicherter Watchdog-Wert.')
    directory.mkdir(mode=0o755,parents=True,exist_ok=True)
    owner=Path(folder).stat()
    if hasattr(os,'chown'):os.chown(directory,owner.st_uid,owner.st_gid)
    temp=directory/('.autopause-'+secrets.token_hex(8)+'.tmp')
    try:
        with temp.open('x',encoding='utf-8') as stream:json.dump({'max_tick_time':str(value)},stream)
        os.chmod(temp,0o644)
        if hasattr(os,'chown'):os.chown(temp,owner.st_uid,owner.st_gid)
        temp.replace(path)
    finally:
        if temp.exists():temp.unlink()

def saved_autopause_restore(folder):
    directory,path=autopause_restore_path(folder)
    if not path.exists():return None
    if not path.is_file() or path.stat().st_size>1024:raise ValueError('Auto-Pause-Watchdog-Sicherung ist ungültig.')
    value=json.loads(path.read_text(encoding='utf-8')).get('max_tick_time')
    if not isinstance(value,str) or (value!='-1' and (not value.isdigit() or not 1<=int(value)<=2147483647)):raise ValueError('Auto-Pause-Watchdog-Sicherung ist ungültig.')
    return value

def restore_max_tick_time(folder,value):
    path=Path(folder)/'server.properties'
    if path.is_symlink():raise ValueError('server.properties darf keine symbolische Verknüpfung sein.')
    if not path.exists():return
    if not path.is_file() or path.stat().st_size>1024*1024:raise ValueError('server.properties ist ungültig oder zu groß.')
    text=path.read_text(encoding='iso-8859-1');lines=text.splitlines(keepends=True);result=[];found=False
    for line in lines:
        stripped=line.lstrip()
        if not found and stripped and not stripped.startswith(('#','!')) and re.match(r'max-tick-time\s*[=:]',stripped):
            ending='\r\n' if line.endswith('\r\n') else '\n' if line.endswith('\n') else ''
            indent=line[:len(line)-len(stripped)];result.append(indent+'max-tick-time='+value+ending);found=True
        else:result.append(line)
    if not found:result.append(('\r\n' if '\r\n' in text else '\n')+'max-tick-time='+value+'\n')
    temp=path.with_name('.server-properties-'+secrets.token_hex(8)+'.tmp');owner=path.stat()
    try:
        with temp.open('x',encoding='iso-8859-1',newline='') as stream:stream.write(''.join(result))
        os.chmod(temp,owner.st_mode&0o777)
        if hasattr(os,'chown'):os.chown(temp,owner.st_uid,owner.st_gid)
        temp.replace(path)
    finally:
        if temp.exists():temp.unlink()
    return values

def server_image(version,loader=None):
    if not re.fullmatch(r'\d+\.\d+(?:\.\d+)?',version): raise ValueError('Java-Version für diese Minecraft-Version nicht bestimmbar.')
    parts=tuple(int(x) for x in version.split('.'))
    version_tuple=(parts+(0,0,0))[:3]
    # Paper's supported Java releases differ from vanilla and older Forge packs.
    if loader=='PAPER':
        if version_tuple >= (26,0,0): java=25
        elif version_tuple >= (1,20,0): java=21
        elif version_tuple >= (1,17,0): java=17
        elif version_tuple >= (1,16,5): java=16
        elif version_tuple >= (1,12,0): java=11
        else: java=8
    elif version_tuple >= (26,0,0): java=25
    elif version_tuple >= (1,20,5): java=21
    elif version_tuple >= (1,18,0): java=17
    elif version_tuple >= (1,17,0): java=16
    else: java=8
    return 'itzg/minecraft-server:java'+str(java)

def internal_game_port(folder):
    path=Path(folder)/'server.properties'
    if path.is_symlink():raise ValueError('server.properties darf keine symbolische Verknüpfung sein.')
    if not path.exists():return 25565
    if not path.is_file() or path.stat().st_size>1024*1024:raise ValueError('server.properties ist ungültig oder zu groß.')
    value=None
    for line in path.read_text(encoding='iso-8859-1').splitlines():
        stripped=line.lstrip()
        if not stripped or stripped.startswith(('#','!')):continue
        match=re.fullmatch(r'server-port(?:\s*[:=]\s*|\s+)(.*?)\s*',stripped)
        if match:value=match.group(1)
        elif stripped=='server-port':value=''
    if value is None:return 25565
    if not re.fullmatch(r'[0-9]{1,5}',value) or not 1<=int(value)<=65535:raise ValueError('Ungültiger server-port in server.properties. Erwartet wird ein Port von 1 bis 65535.')
    return int(value)

def server_players(force=False):
    return player_history.players(globals(),force)

def container_metrics():
    sampled=time.time()
    if not running():return {'running':False,'cpu_percent':0,'memory_usage':'0 B','memory_percent':0,'memory_bytes':0,'memory_limit_bytes':0,'sampled_at':sampled}
    raw=run('docker','stats','--no-stream','--format','{{json .}}',container_name(),timeout=15)
    try:
        data=json.loads(raw.strip());cpu=float(data['CPUPerc'].strip('%'));memory=float(data['MemPerc'].strip('%'))
        usage=data['MemUsage']
        if not isinstance(usage,str) or len(usage)>100 or not 0<=cpu<100000 or not 0<=memory<=100:raise ValueError()
        def byte_value(value):
            match=re.fullmatch(r'\s*([0-9]+(?:\.[0-9]+)?)\s*([KMGT]?i?B)\s*',value,re.I)
            if not match:return None
            unit=match[2].upper();power={'B':0,'KB':1,'KIB':1,'MB':2,'MIB':2,'GB':3,'GIB':3,'TB':4,'TIB':4}[unit]
            return float(match[1])*(1024 if 'I' in unit else 1000)**power
        parts=usage.split('/')
        return {'running':True,'cpu_percent':cpu,'memory_usage':usage,'memory_percent':memory,'memory_bytes':byte_value(parts[0]),'memory_limit_bytes':byte_value(parts[1]) if len(parts)>1 else None,'sampled_at':sampled}
    except (ValueError,KeyError,TypeError):raise ValueError('Verbrauchsdaten momentan nicht verfügbar.')

def next_game_port(preferred=None,available_offline=(),published_ports=None):
    if published_ports is None:
        published=run('docker','ps','--format','{{.Ports}}',timeout=20);used=set()
        for match in re.finditer(r':(\d+)(?:-(\d+))?->',published):
            low=int(match[1]);high=int(match[2] or low)
            used.update(range(low,min(high,65535)+1))
    else:used=set(published_ports)
    offline=set(available_offline)
    if preferred is not None and 1024<=int(preferred)<=65535 and int(preferred) not in used and (int(preferred) in offline or not tcp_port_listening(int(preferred))):return int(preferred)
    for port in range(25565,25665):
        if port not in used and (port in offline or not tcp_port_listening(port)):return port
    raise ValueError('Alle Spielports von 25565 bis 25664 sind bereits belegt.')

def detect_simple_voicechat(folder,loader):
    """Detect Simple Voice Chat from installed jars or its server-side configuration."""
    folder=Path(folder);candidates=[folder/'plugins/voicechat/voicechat-server.properties',folder/'config/voicechat/voicechat-server.properties',folder/'config/voicechat-server.toml',folder/'defaultconfigs/voicechat-server.toml']
    try:candidates.extend(folder.glob('*/serverconfig/voicechat-server.toml'))
    except OSError:pass
    config=next((path for path in candidates if path.is_file() and not path.is_symlink()),None)
    installed=bool(config)
    for dirname in ('plugins','mods'):
        directory=folder/dirname
        if directory.is_dir() and not directory.is_symlink():
            try:
                if any(path.is_file() and not path.is_symlink() and re.search(r'(?:simple[._-]?)?voice[._-]?chat',path.name,re.I) for path in directory.glob('*.jar')):installed=True
            except OSError:pass
    return {'installed':installed,'config':config}

def configure_voicechat(folder,loader,public_address):
    """Configure Simple Voice Chat's public UDP endpoint, preserving unrelated entries."""
    folder=Path(folder);detected=detect_simple_voicechat(folder,loader)
    path=detected['config'] or folder/('plugins/voicechat/voicechat-server.properties' if loader=='PAPER' else 'config/voicechat/voicechat-server.properties')
    if path.is_symlink():raise ValueError('Die Simple-Voice-Chat-Konfiguration darf keine symbolische Verknüpfung sein.')
    exists=path.is_file()
    if exists and path.stat().st_size>256*1024:raise ValueError('Simple-Voice-Chat-Konfiguration ist ungültig oder zu groß.')
    if exists and path.suffix.lower()=='.toml':
        text=path.read_text(encoding='utf-8');updates={'port':'24454','voice_host':public_address};found=set();result=[]
        for line in text.splitlines():
            match=re.match(r'^(\s*)(port|voice_host)(\s*=\s*)(.*)$',line) if not line.lstrip().startswith('#') else None
            if match and match[2] in updates:
                key=match[2]
                if key not in found:result.append(match[1]+key+match[3]+(json.dumps(updates[key]) if key=='voice_host' else updates[key]));found.add(key)
                else:result.append(line)
            else:result.append(line)
        for key,value in updates.items():
            if key not in found:result.append(key+' = '+(json.dumps(value) if key=='voice_host' else value))
        content='\n'.join(result)+'\n'
    else:
        if not exists and not public_address:return
        lines=path.read_text(encoding='utf-8').splitlines() if exists else []
        updates={'port':'24454','voice_host':public_address};found=set();result=[]
        for line in lines:
            key=line.split('=',1)[0].strip() if '=' in line and not line.lstrip().startswith('#') else ''
            if key in updates:
                if key not in found:result.append(key+'='+updates[key]);found.add(key)
            else:result.append(line)
        for key,value in updates.items():
            if key not in found:result.append(key+'='+value)
        content='\n'.join(result)+'\n'
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name('.'+path.name+'.blockdeck-'+secrets.token_hex(6))
    temporary.write_text(content,encoding='utf-8')
    owner=path.stat() if exists else folder.stat()
    if hasattr(os,'chown'):os.chown(temporary,owner.st_uid,owner.st_gid)
    os.chmod(temporary,(owner.st_mode & 0o777) if exists else 0o664)
    temporary.replace(path)

def start():
    stopped()
    d=settings()
    pack=modpack()
    if pack and pack.get('source')=='curseforge': cf_key()
    folder=data_dir()
    paused_marker=folder/'.paused'
    if paused_marker.is_symlink():raise ValueError('Unsicherer Auto-Pause-Marker im Instanzordner.')
    if paused_marker.is_file():paused_marker.unlink()
    internal_port=internal_game_port(folder)
    if not pack and d['loader'] in ['FORGE','FABRIC'] and not d.get('loader_version') and folder.is_dir():
        detected=detect_instance(folder,True,d)['settings']
        if all(detected.get(k)==d[k] for k in ['loader','version']) and detected.get('loader_version'):
            d=dict(d,loader_version=detected['loader_version']);instance_settings(folder,d);atomic_json('settings.json',d)
    active=registry().current() if registry().exists() else None
    if active:stop_offline_ping(active.get('port',25565))
    port=next_game_port()
    if active and port!=int(active['port']) and d.get('voicechat_address'):
        raise ValueError('Der lokale Profil-Port '+str(active['port'])+' ist belegt. Gib ihn frei, damit die Playit-Tunnel weiterhin auf den richtigen Port zeigen.')
    if active:registry().update(port=port)
    if registry().exists():check_start(registry().read()['items'],registry().current(),folder)
    owner=folder.stat() if folder.is_dir() else None
    external=folder.parent.resolve()==INSTANCES.resolve()
    container_uid=str(owner.st_uid) if external and owner and owner.st_uid>0 else '1000'
    container_gid=str(owner.st_gid) if external and owner and owner.st_gid>0 else '1000'
    name=container_name()
    p=subprocess.run(['docker','inspect','-f','{{.Id}}',name],capture_output=True,text=True,timeout=15)
    if p.returncode==0: run('docker','rm',name)
    voicechat=detect_simple_voicechat(folder,d['loader'])
    voice_address=playit_tunnel_addresses('udp').get(int(port)) or d.get('voicechat_address','').strip()
    if voicechat['installed'] and voice_address:configure_voicechat(folder,d['loader'],voice_address)
    args=['docker','run','-d','--name',name,'--label','blockdeck.managed=true','--restart','unless-stopped','--memory',str(int(d['memory'])+2)+'g','-p',str(port)+':'+str(internal_port)]
    if voicechat['installed']:args+=['-p',str(port)+':24454/udp']
    args+=['-v',str(folder)+':/data','--env-file',str(ROOT/'rcon.env')]
    env={'EULA':'TRUE','TYPE':d['loader'],'VERSION':d['version'],'MEMORY':d['memory']+'G','MOTD':d['motd'],'MODE':d['gamemode'],'DIFFICULTY':d['difficulty'],'MAX_PLAYERS':d['max_players'],'VIEW_DISTANCE':d['view_distance'],'ONLINE_MODE':'TRUE','ENABLE_RCON':'true','OVERRIDE_SERVER_PROPERTIES':'TRUE'}
    if d.get('autopause',False):
        env.update({'ENABLE_AUTOPAUSE':'true','AUTOPAUSE_TIMEOUT_EST':'600','MAX_TICK_TIME':'-1'})
        args+=['--cap-add=NET_RAW']
        if d['loader']=='PAPER':env['JVM_DD_OPTS']='disable.watchdog:true'
    # Unset properties are preserved by the image. Existing MOTDs may contain
    # escaped colors, unicode or line breaks; do not decode/rewrite them.
    if (folder/'server.properties').exists():env.pop('MOTD',None)
    env.update({'UID':container_uid,'GID':container_gid})
    # External Btrfs subvolumes already belong to the selected host UID/GID.
    # The image otherwise recursively chowns all of /data before dropping
    # privileges, which can take minutes on existing instance trees.
    if external:
        env['SKIP_CHOWN_DATA']='true'
        # Run as the subvolume owner from the outset. This avoids the image's
        # root-to-user gosu handoff, which can hang on this host, while keeping
        # the Minecraft process unprivileged.
        args+=['--user',f'{container_uid}:{container_gid}']
    # Match the existing internal port, including for the image's health check.
    env['SERVER_PORT']=str(internal_port)
    env['LEVEL']=management.Manager(globals()).world_name()
    if not pack and d.get('loader_version'):
        key={'FORGE':'FORGE_VERSION','FABRIC':'FABRIC_LOADER_VERSION','NEOFORGE':'NEOFORGE_VERSION'}.get(d['loader'])
        if key:env[key]=d['loader_version']
    pack=modpack()
    if pack and pack.get('source')=='curseforge':
        cf_key()
        secret=ROOT/'curseforge.key'
        if registry().exists():
            secret=ROOT/'runtime-secrets'/(registry().current()['id']+'.key');secret.parent.mkdir(mode=0o700,exist_ok=True);secret.write_text(cf_key());os.chmod(secret,0o640)
        if hasattr(os,'chown') and (external or registry().exists()):os.chown(secret,0,int(container_gid))
        args+=['-v',str(secret)+':/run/secrets/cf_api_key:ro']
        env.update({'TYPE':'AUTO_CURSEFORGE','CF_SLUG':pack['slug'],'CF_FILE_ID':pack['version_id'],'CF_API_KEY_FILE':'/run/secrets/cf_api_key','VERSION':pack['game_version']})
        env.update(pack_fixes(pack))
    elif pack:
        env.update({'TYPE':'MODRINTH','MODRINTH_MODPACK':pack['project_id'],'MODRINTH_VERSION':pack['version_id'],'VERSION':pack['game_version']})
        env.update(modrinth_fixes())
    updating=bool(registry().exists() and registry().current().get('pack_update_pending'))
    if pack and updating:
        env['CF_FORCE_SYNCHRONIZE' if pack.get('source')=='curseforge' else 'MODRINTH_FORCE_SYNCHRONIZE']='true'
        key='CF_OVERRIDES_EXCLUSIONS' if pack.get('source')=='curseforge' else 'MODRINTH_OVERRIDES_EXCLUSIONS'
        env[key]=','.join(filter(None,[env.get(key,''),'.blockdeck/pack-profile.json']))
    if registry().exists() and registry().current().get('custom_icon'):
        env['OVERRIDE_ICON']='FALSE'
        if pack:
            key='CF_OVERRIDES_EXCLUSIONS' if pack.get('source')=='curseforge' else 'MODRINTH_OVERRIDES_EXCLUSIONS'
            env[key]=','.join(filter(None,[env.get(key,''),'server-icon.png']))
    for k,v in env.items(): args+=['-e',k+'='+v]
    stop_offline_ping(port)
    run(*(args+[server_image(pack['game_version'] if pack else d['version'],pack.get('loader',d['loader']) if pack else d['loader'])]),timeout=110)
    sync_cpu_governor()
    if updating:registry().update(pack_update_pending=False)

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def cors(self):
        origin=self.headers.get('Origin')
        if origin in allowed_origins():
            self.send_header('Access-Control-Allow-Origin',origin)
            self.send_header('Vary','Origin')
            self.send_header('Access-Control-Allow-Private-Network','true')
    def answer(self,status,data,cookie=None):
        text=json.dumps(data)
        keyfile=ROOT/'curseforge.key'
        if keyfile.is_file():
            key=keyfile.read_text().strip()
            if key: text=text.replace(key,'[REDACTED]')
        body=text.encode(); self.send_response(status); self.cors()
        self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Content-Length',str(len(body)))
        if cookie:self.send_header('Set-Cookie',cookie)
        self.end_headers(); self.wfile.write(body)
    def do_OPTIONS(self):
        if self.headers.get('Origin') not in allowed_origins(): return self.answer(403,{'error':'Origin nicht erlaubt.'})
        self.send_response(204); self.cors(); self.send_header('Access-Control-Allow-Methods','GET, POST, PUT, DELETE, OPTIONS'); self.send_header('Access-Control-Allow-Headers','Authorization, Content-Type, X-BlockDeck-Profile, X-BlockDeck-Request'); self.end_headers()
    def body(self,limit=8192):
        size=int(self.headers.get('Content-Length','0'))
        if size<1 or size>limit: raise ValueError('Ungültige Dateigröße.')
        data=self.rfile.read(size)
        if len(data)!=size: raise ValueError('Upload unvollständig.')
        return data
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/blockdeck-info.json': return self.answer(200,{'self_hosted':True,'version':'2.0'})
        if not path.startswith('/api/'):return self.serve_web(path)
        self.handle_api()
    def serve_web(self,path):
        files={'/':('index.html','text/html; charset=utf-8'),'/index.html':('index.html','text/html; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/management.js':('management.js','text/javascript; charset=utf-8')}
        if path not in files:return self.answer(404,{'error':'Datei nicht gefunden.'})
        name,mime=files[path];base=ROOT/'web';file=base/name
        if not file.is_file() or file.is_symlink() or file.resolve().parent!=base.resolve():return self.answer(404,{'error':'Website-Dateien fehlen. Bitte das vollständige Mini-PC-Paket mit update.sh installieren.'})
        body=file.read_bytes();self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' https:; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");self.end_headers();self.wfile.write(body)
    def do_POST(self): self.handle_api()
    def do_PUT(self): self.handle_api()
    def do_DELETE(self): self.handle_api()
    def handle_api(self):
        origin=self.headers.get('Origin')
        if origin and origin not in allowed_origins(): return self.answer(403,{'error':'Origin nicht erlaubt.'})
        expected='Bearer '+(ROOT/'token').read_text().strip()
        bearer=hmac.compare_digest(self.headers.get('Authorization',''),expected)
        if not bearer and not session_valid(self.headers): return self.answer(401,{'error':'Bitte erneut anmelden.'})
        path=unquote(urlsplit(self.path).path); method=self.command
        if not bearer and method!='GET' and self.headers.get('X-BlockDeck-Request')!='1':return self.answer(403,{'error':'Ungültige Sitzungsanfrage.'})
        try:
            with LOCK:
                secure='' if origin in ['http://127.0.0.1:8787','http://localhost:8787'] else '; Secure'
                if method=='POST' and path=='/api/auth/login':
                    if not bearer:return self.answer(401,{'error':'Verbindungsschlüssel erforderlich.'})
                    value=new_session()
                    return self.answer(200,{'message':'Auf diesem Gerät angemeldet.','logged_in':True},'blockdeck_session='+value+'; Path=/; Max-Age=2592000; HttpOnly; SameSite=Strict'+secure)
                if method=='POST' and path=='/api/auth/logout':
                    value=session_id(self.headers);file=ROOT/'sessions.json'
                    if value and file.exists():
                        sessions=json.loads(file.read_text());sessions.pop(hashlib.sha256(value.encode()).hexdigest(),None);atomic_json('sessions.json',sessions)
                    return self.answer(200,{'message':'Abgemeldet.'},'blockdeck_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict'+secure)
                requested_profile=self.headers.get('X-BlockDeck-Profile')
                if method!='GET' and path!='/api/profiles/select' and requested_profile and registry().exists() and requested_profile!=registry().current()['id']:return self.answer(409,{'error':'Das aktive Profil wurde in einem anderen Tab geändert. Bitte aktualisieren und das Zielprofil erneut prüfen.'})
                if path.startswith('/api/manage/') and requested_profile and registry().exists() and requested_profile!=registry().current()['id']:return self.answer(409,{'error':'Profil inzwischen gewechselt. Bitte neu laden.'})
                if management.dispatch(self,globals(),path,method):return
                if mod_catalog.dispatch(self,globals(),path,method):return
                if method=='GET' and path=='/api/profiles':return self.answer(200,profiles_list())
                if method=='GET' and path=='/api/metrics':return self.answer(200,container_metrics())
                if method=='GET' and path=='/api/players':return self.answer(200,server_players(parse_qs(urlsplit(self.path).query).get('fresh',[''])[0]=='1'))
                if method=='GET' and path=='/api/minecraft/latest':return self.answer(200,{'version':latest_minecraft_release()})
                if (method=='GET' and path=='/api/modpacks/updates') or (method=='POST' and path=='/api/modpacks/update'):
                    ensure_profiles();request=json.loads(self.body()) if method=='POST' else {}
                    identifier=request.get('id') if method=='POST' else parse_qs(urlsplit(self.path).query).get('id',[''])[0]
                    item=next((p for p in registry().read()['items'] if p['id']==identifier),None)
                    if item is None:raise ValueError('Profil nicht gefunden.')
                    if method=='GET':return self.answer(200,modpack_updates(item))
                    return self.answer(200,update_modpack(item,request))
                if (method=='GET' and path=='/api/snapshots') or (method=='POST' and path in ['/api/snapshots/create','/api/snapshots/restore','/api/snapshots/delete','/api/snapshots/retention','/api/snapshots/schedule']):
                    ensure_profiles();request=json.loads(self.body()) if method=='POST' else {}
                    identifier=request.get('id') if method=='POST' else parse_qs(urlsplit(self.path).query).get('id',[''])[0]
                    item=next((p for p in registry().read()['items'] if p['id']==identifier),None)
                    if item is None:raise ValueError('Profil nicht gefunden.')
                    if method=='GET':return self.answer(200,{'snapshots':snapshot_list(item),'keep':item.get('snapshot_keep',0),'daily_at':item.get('backup_daily_at',''),'interval_hours':item.get('backup_interval_hours',0),'before_update':item.get('backup_before_update',False),'announce_chat':item.get('backup_announce_chat',False),'chat_options':backup_chat_options(item.get('backup_chat_options')),'last_success':item.get('backup_last_success'),'backup_error':('Speichern noch pausiert; Wiederaktivierung wird versucht. Bitte Serverkonsole prüfen.' if item.get('backup_resume_pending') else item.get('backup_error','')),'timezone':str(datetime.now().astimezone().tzinfo),'running':running(item['container'])})
                    if path.endswith('/schedule'):
                        announce=request.get('announce_chat',item.get('backup_announce_chat',False));at=request.get('daily_at','');before=request.get('before_update',False);hours=request.get('interval_hours',item.get('backup_interval_hours',0))
                        if type(announce) is not bool or not isinstance(at,str) or (at and not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',at)) or type(before) is not bool or type(hours) is not int or hours not in [0,2,3,6,12]:raise ValueError('Ungültige Sicherungseinstellung.')
                        chat=backup_chat_options(request.get('chat_options',item.get('backup_chat_options')))
                        snapshot_context(item);update_profile_fields(item['id'],backup_daily_at=at,backup_before_update=before,backup_interval_hours=hours,backup_announce_chat=announce,backup_chat_options=chat)
                        return self.answer(200,{'message':'Automatische Sicherungen gespeichert. Uhrzeit gilt auf dem Mini-PC.'})
                    if path.endswith('/retention'):
                        keep=request.get('keep')
                        if type(keep) is not int or keep not in [0,5,10,20,50]:raise ValueError('Ungültige Aufbewahrung: 0, 5, 10, 20 oder 50 wählen.')
                        if request.get('confirm') is not True:raise ValueError('Aufbewahrungsregel bitte bestätigen.')
                        folder=snapshot_context(item);snapshot_stopped(item,folder,allow_own=True)
                        saved=registry().read();target=next(p for p in saved['items'] if p['id']==item['id']);target['snapshot_keep']=keep;registry().write(saved)
                        return self.answer(200,{'message':'Aufbewahrung gespeichert. '+snapshot_prune(target)})
                    if path.endswith('/delete'):
                        if request.get('confirm') is not True:raise ValueError('Endgültige Sicherung-Löschung bitte bestätigen.')
                        return self.answer(200,snapshot_delete(item,request.get('name')))
                    if path.endswith('/create'):return self.answer(200,snapshot_create(item))
                    if request.get('confirm') is not True:raise ValueError('Wiederherstellung bitte bestätigen.')
                    return self.answer(200,snapshot_restore(item,request.get('name')))
                if method=='POST' and path=='/api/instances/create':return self.answer(200,create_instance(json.loads(self.body())))
                if method=='POST' and path=='/api/profiles/link-pack':return self.answer(200,link_pack(json.loads(self.body())))
                if (method=='PUT' and re.fullmatch(r'/api/profiles/[a-f0-9]{12}/icon',path)) or (method=='POST' and path=='/api/profiles/detect'):
                    ensure_profiles();request=json.loads(self.body()) if method=='POST' else {}
                    identifier=request.get('id') if method=='POST' else path.split('/')[3]
                    saved=registry().read();item=next((p for p in saved['items'] if p['id']==identifier),None)
                    if item is None:raise ValueError('Profil nicht gefunden.')
                    if method=='PUT':
                        save_profile_icon(item,self.body(131072))
                        item['custom_icon']=True;registry().write(saved)
                        return self.answer(200,{'message':'Server-Icon ersetzt. Minecraft zeigt es nach dem nächsten Serverstart.'})
                    if running(item['container']):raise ValueError('Zum Neu-Erkennen und Übernehmen zuerst dieses Profil stoppen.')
                    detected=detect_instance(profile_folder(item),ignore_saved=True)
                    found=detected['settings']
                    if not found.get('version') or not found.get('loader'):raise ValueError(detected['message'])
                    pack=item.get('modpack')
                    if pack and (pack['game_version']!=found['version'] or pack['loader']!=found['loader']):raise ValueError('Erkannte Dateien passen nicht zum verwalteten Modpack. Die Pack-Vorgaben bleiben erhalten.')
                    if request.get('apply') is not True:return self.answer(200,detected)
                    if request.get('detected')!=found:raise ValueError('Die erkannten Dateien haben sich geändert. Bitte erneut erkennen lassen.')
                    values=dict(item['settings']);values.update(version=found['version'],loader=found['loader'],loader_version=found.get('loader_version',''));values=validate(values)
                    instance_settings(profile_folder(item),values);item['settings']=values;registry().write(saved)
                    if saved['active']==item['id']:atomic_json('settings.json',values)
                    return self.answer(200,{'message':'Version und Loader neu erkannt und im Profil sowie Instanzordner gespeichert. RAM, Name und MOTD bleiben unverändert.'})
                if method=='GET' and path=='/api/instance-settings':
                    name=parse_qs(urlsplit(self.path).query).get('instance',[''])[0]
                    return self.answer(200,{'settings':instance_settings(instance_dir(name))})
                if method=='GET' and path=='/api/instances/detect':
                    name=parse_qs(urlsplit(self.path).query).get('instance',[''])[0]
                    return self.answer(200,detect_instance(instance_dir(name)))
                if method=='POST' and path=='/api/instances/import':
                    return self.answer(200,import_instances())
                if method=='POST' and path=='/api/profiles/delete':
                    request=json.loads(self.body());ensure_profiles();saved=registry().read()
                    if request.get('confirm') is not True:raise ValueError('Profil-Löschung bitte bestätigen.')
                    target=next((p for p in saved['items'] if p['id']==request.get('id')),None)
                    if target is None:raise ValueError('Profil nicht gefunden.')
                    if len(saved['items'])<=1:raise ValueError('Das letzte Profil muss erhalten bleiben.')
                    container=inspect_container(target['container'])
                    if container and (container.get('State',{}).get('Running') or container.get('State',{}).get('Restarting')):raise ValueError('Dieses Profil läuft noch. Zuerst stoppen.')
                    all_data=request.get('all_data',False)
                    if type(all_data) is not bool:raise ValueError('Ungültige Löschoption.')
                    count=delete_profile_data(target,request.get('plan_token')) if all_data else 0
                    if container:run('docker','rm',target['container'])
                    if all_data and (ROOT/'instances.json').exists():
                        mapping=json.loads((ROOT/'instances.json').read_text());name=Path(target['folder']).name
                        atomic_json('instances.json',{k:v for k,v in mapping.items() if v!=name})
                    saved['items']=[p for p in saved['items'] if p['id']!=target['id']]
                    if saved['active']==target['id']:saved['active']=saved['items'][0]['id']
                    registry().write(saved)
                    item=registry().current();atomic_json('settings.json',item['settings'])
                    if item.get('modpack'):atomic_json('modpack.json',item['modpack'])
                    elif (ROOT/'modpack.json').exists():(ROOT/'modpack.json').unlink()
                    return self.answer(200,{'message':('Profil und '+str(count)+' zugehörige Subvolumes/Sicherungen gelöscht.') if all_data else 'Profil entfernt. Instanzordner, Mods und Welten bleiben erhalten.'})
                if method=='POST' and path=='/api/profiles/delete-plan':
                    request=json.loads(self.body());ensure_profiles();saved=registry().read()
                    if len(saved['items'])<=1:raise ValueError('Das letzte Profil muss erhalten bleiben.')
                    target=next((p for p in saved['items'] if p['id']==request.get('id')),None)
                    if target is None:raise ValueError('Profil nicht gefunden.')
                    return self.answer(200,profile_data_plan(target))
                if method=='POST' and path=='/api/profiles/rename':
                    request=json.loads(self.body());ensure_profiles();name=request.get('name')
                    if not isinstance(name,str) or not 1<=len(name.strip())<=80 or any(ord(c)<32 for c in name):raise ValueError('Profilname muss 1 bis 80 Zeichen ohne Steuerzeichen enthalten.')
                    saved=registry().read();item=next((p for p in saved['items'] if p['id']==request.get('id')),None)
                    if item is None:raise ValueError('Profil nicht gefunden.')
                    item['name']=name.strip();registry().write(saved)
                    return self.answer(200,{'message':'Profil umbenannt. Ordner und MOTD bleiben unverändert.'})
                if method=='POST' and path=='/api/settings/load-instance':
                    stopped();d=instance_settings(data_dir());pack=modpack()
                    if pack and (d['version']!=pack['game_version'] or d['loader']!=pack['loader']):raise ValueError('Gespeicherte Version und Loader passen nicht zum ausgewählten Modpack.')
                    atomic_json('settings.json',d)
                    return self.answer(200,{'message':'Einstellungen aus dem Instanzordner geladen. Sie gelten beim nächsten Start.'})
                if method=='POST' and path=='/api/profiles/select':
                    request=json.loads(self.body());item=activate_profile(request.get('id'));return self.answer(200,{'message':'Profil ausgewählt: '+item['name']+'. Andere Server laufen weiter.'})
                if method=='POST' and path=='/api/profiles/create':
                    request=json.loads(self.body())
                    if request.get('confirm') is not True:raise ValueError('Bitte die Zuordnung der vorhandenen Instanz bestätigen.')
                    folder=instance_dir(request.get('instance'));s=validate(request.get('settings',{}));ensure_profiles()
                    if any(Path(p['folder']).resolve()==folder.resolve() for p in registry().read()['items']):raise ValueError('Für diesen Instanzordner gibt es bereits ein Profil. Bitte das vorhandene auswählen.')
                    pack=instance_pack_record(folder)
                    s.update(manifest_settings(folder))
                    if pack:s.update(version=pack['game_version'],loader=pack['loader'])
                    s=apply_pack_memory(pack if pack is not None else {},s,memory_recommendation(folder))
                    instance_settings(folder,s)
                    item=registry().add(request.get('name') or folder.name[:80],s,pack,folder,request.get('port'));activate_profile(item['id'])
                    return self.answer(200,{'message':'Profil gespeichert. Es ist noch nicht gestartet.','id':item['id']})
                if method=='GET' and path=='/api/status':
                    d=settings(); pack=modpack()
                    if pack: d.update({'version':pack['game_version'],'loader':pack['loader']})
                    active=registry().current() if registry().exists() else None
                    content='plugins' if d['loader']=='PAPER' else 'mods'
                    content_dir=management.Manager(globals()).safe(content,False)
                    port=active['port'] if active else 25565
                    voicechat=detect_simple_voicechat(data_dir(),d['loader'])
                    return self.answer(200,{'running':running(),'settings':d,'modpack':pack,'profile_id':active['id'] if active else None,'profile_name':active['name'] if active else None,'port':port,'playit_detected_address':playit_tunnel_addresses().get(int(port),''),'playit_voicechat_address':playit_tunnel_addresses('udp').get(int(port),''),'voicechat_detected':voicechat['installed'],'cpu_power':cpu_power_status(),'tailscale_address':tailscale_game_address(port),'capabilities':['modpacks-v1','curseforge-v1','instances-v1','profiles-v1','tailscale-address-v1','playit-auto-address-v1'],'data_directory':str(data_dir()),'curseforge_configured':(ROOT/'curseforge.key').is_file(),'content_kind':content,'mods':sorted(p.name for p in content_dir.glob('*.jar') if p.is_file() and not p.is_symlink())})
                if method=='GET' and path=='/api/instances':
                    if not INSTANCES.is_dir() or not os.path.ismount(INSTANCES.parent): raise ValueError('/data muss eingehängt und /data/minecraft vorhanden sein.')
                    return self.answer(200,{'instances':sorted(p.name for p in INSTANCES.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith('.'))})
                if method=='GET' and path=='/api/curseforge/search':
                    q=parse_qs(urlsplit(self.path).query).get('q',[''])[0][:100]
                    hits=curseforge('mods/search',{'gameId':432,'classId':4471,'searchFilter':q,'pageSize':20,'sortField':2 if q else 6,'sortOrder':'desc'})
                    return self.answer(200,{'hits':[{'source':'curseforge','id':str(h['id']),'title':h['name'],'description':h.get('summary',''),'author':', '.join(a['name'] for a in h.get('authors',[])),'downloads':h.get('downloadCount',0),'slug':h.get('slug','')} for h in hits if h.get('allowModDistribution') is not False]})
                if method=='GET' and re.fullmatch(r'/api/curseforge/[1-9][0-9]{0,12}/versions',path):
                    files=curseforge('mods/'+path.split('/')[3]+'/files',{'pageSize':50})
                    return self.answer(200,{'versions':[info for v in files if (info:=cf_version(v))]})
                if method=='GET' and path=='/api/modpacks/search':
                    q=parse_qs(urlsplit(self.path).query).get('q',[''])[0][:100]
                    data=modrinth('search',{'query':q,'facets':json.dumps([['project_type:modpack'],['server_side:required','server_side:optional']]),'limit':'20','index':'relevance' if q else 'downloads'})
                    return self.answer(200,{'hits':[{'id':h['project_id'],'title':h['title'],'description':h['description'],'author':h['author'],'downloads':h['downloads']} for h in data.get('hits',[])]})
                if method=='GET' and re.fullmatch(r'/api/modpacks/[A-Za-z0-9]{1,32}/versions',path):
                    project_id=path.split('/')[3]; versions=modrinth('project/'+project_id+'/version')
                    return self.answer(200,{'versions':[info for v in versions if (info:=version_info(v))][:100]})
                if method=='GET' and path=='/api/logs':
                    p=subprocess.run(['docker','logs','--tail','150',container_name()],capture_output=True,text=True,timeout=15)
                    return self.answer(200,{'logs':(p.stdout+p.stderr)[-40000:] if p.returncode==0 else 'Noch kein Server gestartet.'})
                if method=='POST' and path=='/api/start': start(); message='Start angefordert. Fortschritt in der Konsole prüfen.'
                elif method=='POST' and path=='/api/stop':
                    if registry().exists():management.Manager(globals()).cancel_pending_restart()
                    run('docker','stop','-t','60',container_name(),timeout=80);sync_cpu_governor();message='Server gestoppt.'
                elif method=='POST' and path=='/api/restart':
                    if registry().exists():management.Manager(globals()).cancel_pending_restart()
                    if registry().exists():stop_offline_ping(registry().current().get('port',25565))
                    run('docker','restart','-t','60',container_name(),timeout=80); message='Server wird neu gestartet.'
                elif method=='POST' and path=='/api/settings':
                    stopped(); d=validate(json.loads(self.body())); pack=modpack()
                    if pack:
                        if d['version']!=pack['game_version'] or d['loader']!=pack['loader']: raise ValueError('Version und Loader werden vom Modpack vorgegeben.')
                        original=settings(); d.update({'version':original['version'],'loader':original['loader']})
                    previous=settings();folder=data_dir()
                    if not previous.get('autopause',False) and d['autopause']:
                        write_autopause_restore(folder,original_max_tick_time(folder))
                    elif previous.get('autopause',False) and not d['autopause']:
                        restore=saved_autopause_restore(folder)
                        if restore is not None:restore_max_tick_time(folder,restore)
                        write_autopause_restore(folder)
                    portable=dict(d)
                    if pack:portable.update(version=pack['game_version'],loader=pack['loader'])
                    instance_settings(folder,portable)
                    atomic_json('settings.json',d); message='Im Profil und in blockdeck-instance.json gespeichert. Änderungen gelten beim nächsten Start.'
                elif method=='POST' and path=='/api/instances/select':
                    request=json.loads(self.body())
                    if request.get('confirm') is not True: raise ValueError('Bitte die Instanz-Zuordnung bestätigen.')
                    folder=select_instance(request.get('name'));message='Instanz zugeordnet: '+folder+'. Daten wurden nicht verschoben. Version und Pack vor dem Start prüfen.'
                elif method=='POST' and path=='/api/modpacks/install':
                    request=json.loads(self.body())
                    if request.get('confirm') is not True: raise ValueError('Bitte den Modpack-Wechsel bestätigen.')
                    source=request.get('source','modrinth')
                    if source not in ['modrinth','curseforge']: raise ValueError('Unbekannter Modpack-Anbieter.')
                    pack=(select_cf_pack if source=='curseforge' else select_pack)(request.get('project_id'),request.get('version_id'))
                    message='Installation gestartet: '+pack['title']+'. Fortschritt in der Konsole prüfen. Spiele erst nach Done.'
                elif method=='POST' and path=='/api/modpacks/reset':
                    stopped()
                    if registry().exists():
                        original=next((p for p in registry().read()['items'] if not p.get('modpack') and Path(p['folder'])==ROOT/'data'),None)
                        if not original:original=registry().add('Ursprünglicher Server',settings(),None,ROOT/'data')
                        activate_profile(original['id'])
                    elif (ROOT/'modpack.json').exists(): (ROOT/'modpack.json').unlink()
                    message='Ursprünglicher Server ausgewählt. Pack-Welten bleiben gespeichert. Jetzt Starten wählen.'
                elif method=='POST' and path=='/api/command':
                    command=json.loads(self.body()).get('command','')
                    if not isinstance(command,str) or not 1<=len(command)<=500 or any(ord(c)<32 for c in command): raise ValueError('Ungültiger Minecraft-Befehl.')
                    if not running(): raise ValueError('Der Server läuft nicht.')
                    result=run('docker','exec',container_name(),'rcon-cli',command,timeout=20); message=result.strip() or 'Befehl gesendet.'
                elif method in ('PUT','DELETE') and path.startswith(('/api/mods/','/api/plugins/')):
                    stopped()
                    if modpack(): raise ValueError('Einzelne Mods eines Modpacks werden vom Pack verwaltet. Zum eigenen Server zurückwechseln, um Einzelmods zu ändern.')
                    content='plugins' if path.startswith('/api/plugins/') else 'mods'
                    if content=='plugins' and settings()['loader']!='PAPER':raise ValueError('Plugins sind für Paper-Profile vorgesehen.')
                    if content=='mods' and settings()['loader']=='PAPER':raise ValueError('Für Paper bitte die Plugin-Verwaltung verwenden.')
                    name=path.split('/',3)[3]
                    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.+\-]{0,180}\.jar',name): raise ValueError('Dateiname darf nur Buchstaben, Zahlen, Punkt, +, - und _ enthalten.')
                    target=management.Manager(globals()).safe(content+'/'+name,False)
                    if target.is_symlink(): raise ValueError('Symbolische Verknüpfung nicht erlaubt.')
                    if method=='DELETE': target.unlink(); message='Plugin entfernt.' if content=='plugins' else 'Mod entfernt.'
                    else:
                        if settings()['loader']=='VANILLA': raise ValueError('Wähle zuerst einen Mod-Loader.')
                        if target.exists(): raise ValueError('Diese Datei existiert bereits. Entferne sie zuerst.')
                        data=self.body(50*1024*1024)
                        if not zipfile.is_zipfile(io.BytesIO(data)): raise ValueError('Keine gültige JAR-Datei.')
                        with target.open('xb') as f: f.write(data)
                        os.chmod(target,0o644); message='Mod hochgeladen. Kompatibilität wird beim Serverstart sichtbar.'
                else: return self.answer(404,{'error':'Unbekannter API-Aufruf.'})
                return self.answer(200,{'message':message})
        except subprocess.TimeoutExpired: self.answer(504,{'error':'Zeitlimit erreicht. Prüfe die Konsole und den Serverstatus, bevor du erneut startest.'})
        except (ValueError,OSError) as e: self.answer(400,{'error':str(e)})
        except Exception: self.answer(500,{'error':'Interner Dienstfehler. Prüfe sudo journalctl -u blockdeck.'})

if __name__=='__main__':
    threading.Thread(target=backup_worker,daemon=True).start()
    threading.Thread(target=cpu_power_worker,daemon=True).start()
    threading.Thread(target=offline_ping_worker,daemon=True).start()
    ThreadingHTTPServer(('127.0.0.1',8787),Handler).serve_forever()
