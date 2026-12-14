"""Persistent server profiles. No world files are moved or deleted."""
import copy,json,os,re,secrets,subprocess,math
from pathlib import Path

class Profiles:
    def __init__(self,root):self.root=Path(root);self.path=self.root/'profiles.json'
    def exists(self):return self.path.exists()
    def read(self):
        d=json.loads(self.path.read_text())
        if not isinstance(d.get('items'),list) or not d['items'] or d.get('active') not in [p['id'] for p in d['items']]:raise ValueError('Profilverwaltung beschädigt.')
        for p in d['items']:
            if not re.fullmatch(r'[a-f0-9]{12}',p['id']) or not re.fullmatch(r'blockdeck-(?:minecraft|[a-f0-9]{12})',p['container']):raise ValueError('Ungültige Profilkennung.')
        return d
    def write(self,d):
        temp=self.path.with_suffix('.tmp');temp.write_text(json.dumps(d));temp.replace(self.path)
    def current(self):
        d=self.read();return next(p for p in d['items'] if p['id']==d['active'])
    def initialize(self,settings,pack,folder):
        if self.exists():return self.read()
        identifier=secrets.token_hex(6)
        d={'active':identifier,'items':[{'id':identifier,'name':pack['title'] if pack else 'Mein Minecraft-Server','container':'blockdeck-minecraft','port':25565,'settings':copy.deepcopy(settings),'modpack':copy.deepcopy(pack),'folder':str(folder)}]}
        self.write(d);return d
    def update(self,**values):
        d=self.read();item=next(p for p in d['items'] if p['id']==d['active']);item.update(values);self.write(d);return item
    def select(self,identifier):
        d=self.read()
        if identifier not in [p['id'] for p in d['items']]:raise ValueError('Profil nicht gefunden.')
        d['active']=identifier;self.write(d);return self.current()
    def add(self,name,settings,pack,folder,port=None,select=True):
        if not isinstance(name,str) or not 1<=len(name.strip())<=80 or any(ord(x)<32 for x in name):raise ValueError('Ungültiger Profilname.')
        d=self.read()
        if len(d['items'])>=30:raise ValueError('Maximal 30 Profile möglich.')
        used={int(p['port']) for p in d['items']}
        if port is None:port=next(x for x in range(25565,25665) if x not in used)
        if isinstance(port,bool) or not str(port).isdigit() or not 1024<=int(port)<=65535 or int(port) in used:raise ValueError('Port muss zwischen 1024 und 65535 liegen und darf keinem anderen Profil gehören.')
        identifier=secrets.token_hex(6)
        item={'id':identifier,'name':name.strip(),'container':'blockdeck-'+identifier,'port':int(port),'settings':copy.deepcopy(settings),'modpack':copy.deepcopy(pack),'folder':str(folder)}
        d['items'].append(item)
        if select:d['active']=identifier
        self.write(d);return item

def inspect_container(name):
    p=subprocess.run(['docker','inspect',name],capture_output=True,text=True,timeout=15)
    if p.returncode:
        if 'No such' in p.stderr or 'no such' in p.stderr:return None
        raise ValueError('Docker-Status konnte nicht geprüft werden. Bitte Docker-Dienst prüfen.')
    try:
        d=json.loads(p.stdout);return d[0] if isinstance(d,list) and d else None
    except (ValueError,TypeError):raise ValueError('Ungültige Docker-Statusantwort.')

def ram_capacity_gb():
    try:
        total=os.sysconf('SC_PHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')/(1024**3)
    except (AttributeError,OSError,ValueError):total=16
    # Headless host: reserve 1 GiB; container limits include JVM overhead.
    return math.floor(max(0,total-1)*10)/10

def check_start(items,current,folder,capacity=None,inspect=inspect_container):
    capacity=ram_capacity_gb() if capacity is None else capacity
    needed=int(current['settings']['memory'])+2;used=0
    for item in items:
        if item['id']==current['id']:continue
        state=inspect(item['container'])
        if not state or not (state.get('State',{}).get('Running') or state.get('State',{}).get('Restarting')):continue
        if Path(item['folder']).resolve()==Path(folder).resolve():raise ValueError('Eine andere laufende Instanz verwendet denselben Weltordner. Zuerst diese Instanz stoppen.')
        for mount in state.get('Mounts',[]):
            if mount.get('Destination')=='/data' and Path(mount.get('Source','')).resolve()==Path(folder).resolve():raise ValueError('Eine andere laufende Instanz verwendet denselben Weltordner.')
        if int(item['port'])==int(current['port']):raise ValueError('Ein laufendes Profil verwendet bereits diesen Port.')
        memory=state.get('HostConfig',{}).get('Memory',0)
        used+=(memory/(1024**3)) if memory else int(item['settings']['memory'])+2
    if used+needed>capacity:raise ValueError('Zu wenig reservierbares RAM: laufend '+str(round(used,1))+' GB + dieses Profil '+str(needed)+' GB, Budget '+str(capacity)+' GB. RAM reduzieren oder einen Server stoppen. Pro Server sind 2 GB zusätzlich zum Java-RAM eingerechnet.')
    return {'used_gb':used,'requested_gb':needed,'capacity_gb':capacity}
