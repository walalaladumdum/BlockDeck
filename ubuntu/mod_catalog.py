"""Resolve provider-declared required mod dependencies and install new files."""
import hashlib, json, os, re, secrets, shutil, tempfile, time, urllib.request, zipfile
from pathlib import Path
from urllib.parse import urlsplit
from management import Manager

PLANS={}
MAX_FILE=200*1024**2
MAX_TOTAL=750*1024**2
PLUGIN_CLASS_CACHE={}

class Catalog(Manager):
    def context(self,write=False):
        item=self.current();settings=item['settings']
        if item.get('modpack') and settings['loader']!='PAPER':raise ValueError('Dieses Modpack verwaltet seine Mods selbst. Einzelmods sind für eigene Fabric-, Forge- oder NeoForge-Profile verfügbar.')
        if settings['loader'] not in ['FABRIC','FORGE','NEOFORGE','PAPER']:raise ValueError('Für Mods Fabric/Forge/NeoForge oder für Plugins Paper auswählen.')
        if write:self.stopped_folder()
        return item,settings
    def source(self,value):
        if value not in ['modrinth','curseforge']:raise ValueError('Unbekannte Mod-Plattform.')
        return value
    def content_dir(self,settings=None):return 'plugins' if (settings or self.current()['settings'])['loader']=='PAPER' else 'mods'
    def loaders(self,settings):return ['paper','spigot','bukkit'] if settings['loader']=='PAPER' else [settings['loader'].lower()]
    def plugin_class(self):
        if PLUGIN_CLASS_CACHE.get('expires',0)>time.time():return PLUGIN_CLASS_CACHE['id']
        classes=self.curseforge('categories',{'gameId':432,'classesOnly':'true'})
        matches=[value for value in classes if value.get('slug')=='bukkit-plugins' or value.get('name')=='Bukkit Plugins']
        if len(matches)!=1:raise ValueError('CurseForge liefert keine eindeutige Bukkit-Plugin-Kategorie. Bitte Modrinth verwenden.')
        value=int(self.cf_id(matches[0]['id']));PLUGIN_CLASS_CACHE.update(id=value,expires=time.time()+900);return value
    def search(self,request):
        _item,settings=self.context();source=self.source(request.get('source'));query=str(request.get('q',''))[:100];loader=settings['loader'].lower();game=settings['version']
        if source=='modrinth':
            types=['project_type:plugin','project_type:mod'] if loader=='paper' else ['project_type:mod']
            result=self.modrinth('search',{'query':query,'limit':20,'facets':json.dumps([types,['versions:'+game],['categories:'+value for value in self.loaders(settings)],['server_side:required','server_side:optional']])})
            hits=[{'id':hit['project_id'],'name':hit['title'],'description':hit.get('description','')} for hit in result.get('hits',[])]
        else:
            filters={'gameId':432,'classId':self.plugin_class() if loader=='paper' else 6,'gameVersion':game,'searchFilter':query,'pageSize':20}
            if loader!='paper':filters['modLoaderType']={'forge':1,'fabric':4,'neoforge':6}[loader]
            result=self.curseforge('mods/search',filters)
            hits=[{'id':str(hit['id']),'name':hit['name'],'description':hit.get('summary','')} for hit in result if hit.get('allowModDistribution') is not False]
        return {'hits':hits,'game_version':game,'loader':settings['loader']}
    def compatible(self,raw,source,settings):
        if source=='modrinth':return settings['version'] in raw.get('game_versions',[]) and bool(set(self.loaders(settings))&set(raw.get('loaders',[]))) and raw.get('environment') not in ['client_only','singleplayer_only'] and any(str(f.get('filename','')).endswith('.jar') for f in raw.get('files',[]))
        tags=raw.get('gameVersions',[])
        return raw.get('isAvailable') is True and settings['version'] in tags and (settings['loader']=='PAPER' or {'FABRIC':'Fabric','FORGE':'Forge','NEOFORGE':'NeoForge'}[settings['loader']] in tags) and str(raw.get('fileName','')).endswith('.jar')
    def metadata(self,source,project_id,version_id,settings):
        if source=='modrinth':
            if version_id:
                raw=self.modrinth('version/'+self.valid_id(version_id));actual=self.valid_id(raw['project_id'])
                if project_id and actual!=project_id:raise ValueError('Abhängigkeit gehört zu einem anderen Projekt.')
                project_id=actual
            project_id=self.valid_id(project_id);project=self.modrinth('project/'+project_id)
            types=['plugin','mod'] if settings['loader']=='PAPER' else ['mod']
            if project.get('project_type') not in types or project.get('server_side')=='unsupported':raise ValueError('Kein serverfähiges Projekt: '+project.get('title',project_id))
            if not version_id:
                versions=self.modrinth('project/'+project_id+'/version',{'game_versions':json.dumps([settings['version']]),'loaders':json.dumps(self.loaders(settings))})
                candidates=[v for v in versions if v.get('project_id')==project_id and self.compatible(v,source,settings)]
                candidates.sort(key=lambda v:(v.get('version_type')=='release',v.get('date_published','')),reverse=True)
                if not candidates:raise ValueError('Keine passende Mod-Version: '+project.get('title',project_id))
                raw=candidates[0]
            if not self.compatible(raw,source,settings):raise ValueError('Mod-Version passt nicht zu Minecraft/Loader oder ist nur für den Client.')
            files=[file for file in raw['files'] if file.get('filename','').endswith('.jar')];file=next((f for f in files if f.get('primary')),files[0])
            hashes=file.get('hashes',{});algorithm=next((key for key in ['sha512','sha1'] if hashes.get(key)),None)
            result={'project_id':project_id,'version_id':self.valid_id(raw['id']),'name':project['title'],'version':raw.get('name',raw['id']),'filename':file['filename'],'url':file['url'],'size':file.get('size'),'algorithm':algorithm,'hash':hashes.get(algorithm),'dependencies':raw.get('dependencies',[]),'channel':raw.get('version_type','release')}
        else:
            project_id=self.cf_id(project_id);project=self.curseforge('mods/'+project_id)
            expected_class=self.plugin_class() if settings['loader']=='PAPER' else 6
            if project.get('gameId')!=432 or project.get('classId')!=expected_class or project.get('allowModDistribution') is False:raise ValueError('Projekt ist keine passende Mod/Plugin-Kategorie oder nicht für automatische Downloads freigegeben.')
            if version_id:raw=self.curseforge('mods/'+project_id+'/files/'+self.cf_id(version_id))
            else:
                filters={'gameVersion':settings['version'],'pageSize':50}
                if settings['loader']!='PAPER':filters['modLoaderType']={'FORGE':1,'FABRIC':4,'NEOFORGE':6}[settings['loader']]
                versions=self.curseforge('mods/'+project_id+'/files',filters)
                candidates=[v for v in versions if str(v.get('modId'))==project_id and self.compatible(v,source,settings)]
                candidates.sort(key=lambda v:(v.get('releaseType')==1,v.get('fileDate','')),reverse=True)
                if not candidates:raise ValueError('Keine passende Mod-Version: '+project.get('name',project_id))
                raw=candidates[0]
            if str(raw.get('modId'))!=project_id or not self.compatible(raw,source,settings):raise ValueError('CurseForge-Datei passt nicht zum Projekt oder zu Minecraft/Loader.')
            url=raw.get('downloadUrl') or self.curseforge('mods/'+project_id+'/files/'+self.cf_id(raw['id'])+'/download-url')
            hashes={v.get('algo'):v.get('value') for v in raw.get('hashes',[])};code=1 if hashes.get(1) else 2 if hashes.get(2) else None
            result={'project_id':project_id,'version_id':self.cf_id(raw['id']),'name':project['name'],'version':raw.get('displayName',str(raw['id'])),'filename':raw['fileName'],'url':url,'size':raw.get('fileLength'),'algorithm':{1:'sha1',2:'md5'}.get(code),'hash':hashes.get(code),'dependencies':raw.get('dependencies',[]),'channel':{1:'release',2:'beta',3:'alpha'}.get(raw.get('releaseType'),'unknown')}
        if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.+\-]{0,180}\.jar',result['filename']):raise ValueError('Unsicherer Mod-Dateiname.')
        if type(result['size']) is not int or not 0<result['size']<=MAX_FILE:raise ValueError('Mod-Datei ist zu groß oder ohne verlässliche Größenangabe (maximal 200 MiB).')
        length={'sha512':128,'sha1':40,'md5':32}.get(result['algorithm'])
        if not length or not isinstance(result['hash'],str) or not re.fullmatch(r'[a-fA-F0-9]{'+str(length)+'}',result['hash']):raise ValueError('Für die Mod-Datei fehlt eine prüfbare Prüfsumme.')
        self.download_url(result['url'],source)
        return result
    def download_url(self,value,source):
        if not isinstance(value,str):raise ValueError('Für diese Mod ist kein automatischer Download verfügbar.')
        parsed=urlsplit(value);host=parsed.hostname or ''
        if parsed.scheme!='https' or parsed.username or parsed.password or parsed.port or parsed.fragment or not (host=='cdn.modrinth.com' if source=='modrinth' else host.endswith('.forgecdn.net')):raise ValueError('Die Plattform liefert keinen freigegebenen Download-Link.')
        return value
    def digest(self,path,algorithm):
        hasher=hashlib.new(algorithm)
        with path.open('rb') as stream:
            for block in iter(lambda:stream.read(1024*1024),b''):hasher.update(block)
        return hasher.hexdigest()
    def record(self):
        directory=self.folder()/'.blockdeck';path=directory/('plugin-installations.json' if self.content_dir()=='plugins' else 'mod-installations.json')
        if directory.is_symlink() or path.is_symlink():raise ValueError('Unsicherer Mod-Verwaltungspfad.')
        if not path.exists():return {}
        if path.stat().st_size>1024*1024:raise ValueError('Mod-Verwaltungsdatei zu groß.')
        result=json.loads(path.read_text())
        if not isinstance(result,dict):raise ValueError('Ungültige Mod-Verwaltung.')
        return result
    def plan(self,request):
        item,settings=self.context();source=self.source(request.get('source'));selected={};incompatible=[]
        def visit(project,version=None,depth=0):
            project=str(project) if project is not None else None
            if depth>12 or len(selected)>=50:raise ValueError('Zu viele oder zu tief verschachtelte Abhängigkeiten (maximal 50 Mods).')
            if project in selected:
                if version and selected[project]['version_id']!=str(version):raise ValueError('Abhängigkeiten verlangen unterschiedliche Versionen derselben Mod.')
                return
            file=self.metadata(source,project,str(version) if version else None,settings);project=file['project_id']
            if project in selected:
                if selected[project]['version_id']!=file['version_id']:raise ValueError('Widersprüchliche Mod-Versionen in den Abhängigkeiten.')
                return
            selected[project]=file
            for dependency in file['dependencies']:
                required=dependency.get('dependency_type')=='required' if source=='modrinth' else dependency.get('relationType')==3
                conflict=dependency.get('dependency_type')=='incompatible' if source=='modrinth' else dependency.get('relationType')==5
                dep_project=dependency.get('project_id') if source=='modrinth' else dependency.get('modId');dep_version=dependency.get('version_id') if source=='modrinth' else None
                if conflict:incompatible.append((str(dep_project) if dep_project else None,str(dep_version) if dep_version else None))
                if required:
                    if not dep_project and not dep_version:raise ValueError('Eine erforderliche externe Abhängigkeit kann nicht automatisch aufgelöst werden.')
                    visit(dep_project,dep_version,depth+1)
        visit(request.get('project_id'),request.get('version_id'))
        record=self.record();content=self.content_dir(settings)
        for project,version in incompatible:
            present=selected.get(project) if project else next((f for f in selected.values() if f['version_id']==version),None)
            if present and (not version or present['version_id']==version):raise ValueError('Die ausgewählten Mods sind laut Plattform nicht miteinander kompatibel.')
            old=record.get(source+'/'+str(project),{})
            if old and (not version or old.get('version_id')==version) and self.safe(content+'/'+old.get('filename','missing.jar'),False).exists():raise ValueError('Ein laut Plattform inkompatibles Projekt ist bereits installiert.')
        files=list(selected.values());filenames=set();mods=self.safe(content,False)
        if mods.exists() and not mods.is_dir():raise ValueError('mods ist kein Ordner.')
        for file in files:
            if file['filename'] in filenames:raise ValueError('Mehrere Projekte liefern denselben Dateinamen.')
            filenames.add(file['filename']);target=self.safe(content+'/'+file['filename'],False);file['present']=False
            old=record.get(source+'/'+file['project_id'],{})
            if old and old.get('version_id')!=file['version_id'] and self.safe(content+'/'+old.get('filename','missing.jar'),False).exists():raise ValueError('Andere Version bereits installiert: '+file['name']+'. Diese zuerst bewusst entfernen.')
            if target.exists():
                if not target.is_file() or target.stat().st_size>MAX_FILE or self.digest(target,file['algorithm']).lower()!=file['hash'].lower():raise ValueError('Vorhandene Datei hat einen anderen Inhalt: '+file['filename'])
                file['present']=True
        total=sum(f['size'] for f in files if not f['present'])
        if total>MAX_TOTAL:raise ValueError('Download insgesamt zu groß (maximal 750 MiB pro Installation).')
        now=time.time()
        for token in list(PLANS):
            if PLANS[token]['expires']<now:PLANS.pop(token,None)
        while len(PLANS)>=16:PLANS.pop(next(iter(PLANS)))
        token=secrets.token_hex(24);PLANS[token]={'expires':now+600,'profile':item['id'],'folder':str(self.folder()),'source':source,'settings':{k:settings.get(k,'') for k in ['version','loader','loader_version']},'files':files}
        return {'token':token,'files':[{k:f[k] for k in ['project_id','version_id','name','version','filename','size','present','channel']} for f in files],'download_bytes':total,'message':'Erforderliche Plattform-Abhängigkeiten sind enthalten. Optionale und bereits eingebettete Bibliotheken werden nicht zusätzlich installiert.'}
    def mod_ids(self,path):
        result=set()
        try:
            with zipfile.ZipFile(path) as archive:
                plugin=self.content_dir()=='plugins'
                for name in (['plugin.yml','paper-plugin.yml'] if plugin else ['fabric.mod.json','META-INF/mods.toml','META-INF/neoforge.mods.toml']):
                    try:info=archive.getinfo(name)
                    except KeyError:continue
                    if info.file_size>1024*1024:continue
                    text=archive.read(info).decode('utf-8',errors='replace')
                    if plugin:
                        match=re.search(r'(?m)^name\s*:\s*(.*?)\s*$',text)
                        if match:
                            value=match[1].split(' #',1)[0].strip().strip('"\x27')
                            if re.fullmatch(r'[A-Za-z0-9_. -]{1,100}',value):result.add(value.casefold())
                    elif name.endswith('.json'):
                        document=json.loads(text);value=document.get('id') if isinstance(document,dict) else None
                        if isinstance(value,str):result.add(value)
                    else:
                        # Only IDs from [[mods]] sections, never dependency modId fields.
                        for section in re.split(r'(?m)^\s*\[\[',text)[1:]:
                            if section.startswith('mods]]'):
                                match=re.search(r'(?m)^\s*modId\s*=\s*["\x27]([A-Za-z0-9_-]+)["\x27]',section)
                                if match:result.add(match[1])
        except (OSError,ValueError,zipfile.BadZipFile):pass
        return result
    def fetch_file(self,file,source,path):
        url=self.download_url(file['url'],source)
        request=urllib.request.Request(url,headers={'User-Agent':'BlockDeck/2.0'})
        size=0;hasher=hashlib.new(file['algorithm'])
        with urllib.request.build_opener(self.NoRedirect).open(request,timeout=40) as response,path.open('xb') as output:
            while True:
                block=response.read(1024*1024)
                if not block:break
                size+=len(block)
                if size>file['size'] or size>MAX_FILE:raise ValueError('Mod-Download größer als angekündigt.')
                hasher.update(block);output.write(block)
        if size!=file['size'] or hasher.hexdigest().lower()!=file['hash'].lower():raise ValueError('Prüfsumme oder Größe des Mod-Downloads stimmt nicht: '+file['name'])
        if not zipfile.is_zipfile(path):raise ValueError('Mod-Download ist keine gültige JAR-Datei.')
        os.chmod(path,0o644);self.owned(path)
    def install(self,request):
        item,settings=self.context(write=True);token=request.get('token');plan=PLANS.get(token) if isinstance(token,str) else None
        if not plan or plan['expires']<time.time() or plan['profile']!=item['id'] or plan['folder']!=str(self.folder()):raise ValueError('Installationsvorschau abgelaufen oder Profil geändert. Bitte erneut prüfen.')
        if plan['settings']!={k:settings.get(k,'') for k in ['version','loader','loader_version']} or request.get('confirm') is not True:raise ValueError('Version/Loader geändert oder Bestätigung fehlt. Bitte erneut prüfen.')
        content=self.content_dir(settings);files=plan['files'];mods=self.safe(content,False);mods.mkdir(exist_ok=True);self.owned(mods)
        if shutil.disk_usage(mods).free<2*sum(f['size'] for f in files if not f['present'])+128*1024**2:raise ValueError('Zu wenig Platz für Download und Installation der Mods.')
        stage=Path(tempfile.mkdtemp(prefix='.blockdeck-modstage-',dir=mods));self.owned(stage);created=[]
        try:
            for file in files:
                target=self.safe(content+'/'+file['filename'],False)
                if file['present']:
                    if not target.is_file() or target.stat().st_size!=file['size'] or self.digest(target,file['algorithm']).lower()!=file['hash'].lower():raise ValueError('Eine vorhandene Mod wurde inzwischen geändert. Bitte erneut prüfen.')
                else:
                    if target.exists():raise ValueError('Zieldatei existiert inzwischen. Bitte erneut prüfen.')
                    self.fetch_file(file,plan['source'],stage/file['filename'])
            ids={}
            for path in mods.glob('*.jar'):
                if path.is_symlink():raise ValueError('Verknüpfungen im Mods-Ordner bitte zuerst prüfen.')
                for identifier in self.mod_ids(path):ids.setdefault(identifier,set()).add(path.name)
            for file in files:
                path=mods/file['filename'] if file['present'] else stage/file['filename']
                identifiers=self.mod_ids(path)
                if content=='plugins' and not identifiers:raise ValueError('Keine gültige Plugin-Beschreibung (plugin.yml oder paper-plugin.yml): '+file['filename'])
                for identifier in identifiers:
                    others=ids.get(identifier,set())-{file['filename']}
                    if others:raise ValueError('Mod-ID '+identifier+' ist bereits in einer anderen Datei vorhanden: '+', '.join(sorted(others)))
                    ids.setdefault(identifier,set()).add(file['filename'])
            for file in files:
                if not file['present']:
                    target=mods/file['filename']
                    with target.open('xb') as output:
                        created.append(target)
                        with (stage/file['filename']).open('rb') as source:shutil.copyfileobj(source,output,1024*1024)
                    os.chmod(target,0o644);self.owned(target)
            record=self.record();directory=self.folder()/'.blockdeck';directory.mkdir(exist_ok=True);self.owned(directory)
            for file in files:record[plan['source']+'/'+file['project_id']]={k:file[k] for k in ['version_id','filename','name','hash','algorithm']}
            self.write_bytes(directory/('plugin-installations.json' if content=='plugins' else 'mod-installations.json'),json.dumps(record,indent=2).encode('utf-8'));PLANS.pop(token,None)
        except Exception:
            for path in created:path.unlink(missing_ok=True)
            raise
        finally:
            if stage.exists():
                if stage.is_symlink() or stage.resolve().parent!=mods.resolve() or not stage.name.startswith('.blockdeck-modstage-'):raise ValueError('Unsicherer temporärer Mod-Pfad.')
                shutil.rmtree(stage)
        return {'message':str(len(created))+(' Plugin-Dateien' if content=='plugins' else ' Mod-Dateien')+' installiert. Bereits vorhandene passende Dateien wurden beibehalten. Serverstart bitte anschließend in der Konsole prüfen.'}

def dispatch(handler,namespace,path,method):
    if not path.startswith('/api/catalog/'):return False
    if method!='POST':handler.answer(405,{'error':'POST erforderlich.'});return True
    catalog=Catalog(namespace);request=json.loads(handler.body());route=path[len('/api/catalog/'):]
    if route=='search':result=catalog.search(request)
    elif route=='plan':result=catalog.plan(request)
    elif route=='install':result=catalog.install(request)
    else:handler.answer(404,{'error':'Unbekannte Mod-Funktion.'});return True
    handler.answer(200,result);return True
