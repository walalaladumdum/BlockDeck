import importlib.util, tempfile, pathlib, json, threading, urllib.request, urllib.error, unittest, io, zipfile
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('agent','ubuntu/agent.py'); agent=importlib.util.module_from_spec(spec); spec.loader.exec_module(agent)
class BridgeTest(unittest.TestCase):
    def setUp(self):
        (agent.ROOT/'settings.json').write_text(json.dumps(agent.DEFAULT))
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir='.'); agent.ROOT=pathlib.Path(cls.temp.name).resolve()
        assert agent.ROOT.is_relative_to(pathlib.Path.cwd().resolve())
        (agent.ROOT/'data/mods').mkdir(parents=True); (agent.ROOT/'token').write_text('test-only-key'); (agent.ROOT/'settings.json').write_text(json.dumps(agent.DEFAULT))
        cls.server=agent.ThreadingHTTPServer(('127.0.0.1',0),agent.Handler); threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.url='http://127.0.0.1:'+str(cls.server.server_port)
    @classmethod
    def tearDownClass(cls): cls.server.shutdown(); cls.server.server_close(); cls.temp.cleanup()
    def tearDown(self):
        if (agent.ROOT/'modpack.json').exists(): (agent.ROOT/'modpack.json').unlink()
        if (agent.ROOT/'curseforge.key').exists(): (agent.ROOT/'curseforge.key').unlink()
        if (agent.ROOT/'instances.json').exists(): (agent.ROOT/'instances.json').unlink()
        if (agent.ROOT/'web-origins.json').exists(): (agent.ROOT/'web-origins.json').unlink()
        if (agent.ROOT/'profiles.json').exists(): (agent.ROOT/'profiles.json').unlink()
    def call(self,path,method='GET',data=None,token='test-only-key',origin=agent.ORIGIN):
        req=urllib.request.Request(self.url+'/api/'+path,data=data,method=method,headers={'Authorization':'Bearer '+token,'Origin':origin})
        try:
            with urllib.request.urlopen(req) as r:return r.status,json.load(r),r.headers
        except urllib.error.HTTPError as e:return e.code,json.load(e),e.headers
    def test_unauthorized_and_origin(self):
        self.assertEqual(self.call('status',token='wrong')[0],401)
        self.assertEqual(self.call('status',origin='https://evil.example')[0],403)
    @patch.object(agent,'running',return_value=False)
    def test_preview_origins(self,_):
        for origin in ['http://127.0.0.1:4174','http://localhost:4174']:
            code,data,headers=self.call('status',origin=origin)
            self.assertEqual(code,200)
            self.assertEqual(headers['Access-Control-Allow-Origin'],origin)
            self.assertEqual(self.call('status',origin=origin,token='wrong')[0],401)
            req=urllib.request.Request(self.url+'/api/status',method='OPTIONS',headers={'Origin':origin,'Access-Control-Request-Method':'GET','Access-Control-Request-Headers':'authorization'})
            with urllib.request.urlopen(req) as r:
                self.assertEqual(r.status,204)
                self.assertEqual(r.headers['Access-Control-Allow-Origin'],origin)
        for origin in ['http://127.0.0.1:9999','http://127.0.0.1:4174.evil.example','null']:
            self.assertEqual(self.call('status',origin=origin)[0],403)
    @patch.object(agent,'running',return_value=False)
    def test_status(self,_):
        code,data,headers=self.call('status'); self.assertEqual(code,200); self.assertEqual(data['settings']['memory'],'6'); self.assertEqual(data['mods'],[]); self.assertEqual(headers['Access-Control-Allow-Origin'],agent.ORIGIN)
    @patch.object(agent,'running',return_value=True)
    def test_settings_blocked_while_running(self,_): self.assertEqual(self.call('settings','POST',json.dumps(agent.DEFAULT).encode())[0],400)
    @patch.object(agent,'running',return_value=False)
    def test_validation(self,_):
        d=dict(agent.DEFAULT,memory='99'); self.assertEqual(self.call('settings','POST',json.dumps(d).encode())[0],400)
        self.assertEqual(self.call('mods/..%2Fescape.jar','PUT',b'bad')[0],400)
        self.assertEqual(self.call('mods/broken.jar','PUT',b'bad')[0],400)
    @patch.object(agent,'running',return_value=False)
    def test_portable_instance_settings(self,_):
        folder=agent.ROOT/'data';path=folder/'blockdeck-instance.json'
        try:
            desired=dict(agent.DEFAULT,version='1.18.2',loader='FORGE',memory='4')
            self.assertEqual(self.call('settings','POST',json.dumps(desired).encode())[0],200)
            self.assertEqual(agent.instance_settings(folder),desired)
            (agent.ROOT/'settings.json').write_text(json.dumps(agent.DEFAULT))
            self.assertEqual(self.call('settings/load-instance','POST')[0],200)
            self.assertEqual(agent.settings(),desired)
            path.write_text(json.dumps({'schema':1,'settings':dict(desired,memory='999')}))
            self.assertEqual(self.call('settings/load-instance','POST')[0],400)
            self.assertEqual(agent.settings(),desired)
        finally:
            if path.exists():path.unlink()
    @patch.object(agent,'running',return_value=False)
    def test_mod_round_trip(self,_):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('META-INF/MANIFEST.MF','Manifest-Version: 1.0')
        self.assertEqual(self.call('mods/example.jar','PUT',b.getvalue())[0],200)
        self.assertEqual(self.call('mods/example.jar','PUT',b.getvalue())[0],400)
        self.assertEqual(self.call('status')[1]['mods'],['example.jar'])
        self.assertEqual(self.call('mods/example.jar','DELETE')[0],200)
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    @patch.object(agent,'running',return_value=False)
    def test_start_arguments(self,_,docker,run):
        docker.return_value.returncode=1
        self.assertEqual(self.call('start','POST')[0],200)
        args=run.call_args.args; self.assertIn('25565:25565',args); self.assertIn('ONLINE_MODE=TRUE',args); self.assertNotIn('25575:25575',args)
    @patch.object(agent,'running',return_value=True)
    def test_modpack_requires_stop(self,_):
        self.assertEqual(self.call('modpacks/install','POST',json.dumps({'project_id':'Pack1234','version_id':'Vers1234','confirm':True}).encode())[0],400)
    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'start')
    @patch.object(agent,'modrinth')
    def test_modpack_install_and_reset(self,remote,start,_):
        (agent.ROOT/'packs/Pack1234/Vers1234').mkdir(parents=True,exist_ok=True)
        remote.side_effect=[{'project_type':'modpack','server_side':'required','title':'Testpack'}, {'id':'Vers1234','project_id':'Pack1234','name':'Pack 1','game_versions':['1.21.1'],'loaders':['fabric'],'files':[{'filename':'test.mrpack'}]}]
        original=agent.ROOT/'data/world'; original.mkdir(exist_ok=True); (original/'marker').write_text('keep')
        code,data,_=self.call('modpacks/install','POST',json.dumps({'project_id':'Pack1234','version_id':'Vers1234','confirm':True}).encode())
        self.assertEqual(code,200,data); start.assert_called_once()
        self.assertEqual(agent.data_dir(),agent.ROOT/'packs/Pack1234/Vers1234')
        self.assertEqual((original/'marker').read_text(),'keep')
        self.assertEqual(self.call('status')[1]['modpack']['title'],'Testpack')
        self.assertEqual(self.call('mods/manual.jar','PUT',b'bad')[0],400)
        self.assertEqual(self.call('modpacks/reset','POST')[0],200)
        self.assertEqual(agent.data_dir(),agent.ROOT/'data')
        self.assertTrue((agent.ROOT/'packs/Pack1234/Vers1234').exists())
    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'modrinth')
    def test_modpack_rejects_client_and_wrong_version(self,remote,_):
        remote.return_value={'project_type':'modpack','server_side':'unsupported','title':'Client only'}
        payload=json.dumps({'project_id':'Pack1234','version_id':'Vers1234','confirm':True}).encode()
        self.assertEqual(self.call('modpacks/install','POST',payload)[0],400)
        remote.side_effect=[{'project_type':'modpack','server_side':'required'}, {'project_id':'Other123'}]
        self.assertEqual(self.call('modpacks/install','POST',payload)[0],400)
        self.assertFalse((agent.ROOT/'modpack.json').exists())
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    @patch.object(agent,'running',return_value=False)
    def test_modpack_pins_docker_version(self,_,docker,run):
        docker.return_value.returncode=1
        agent.atomic_json('modpack.json',{'project_id':'Pack1234','version_id':'Vers1234','game_version':'1.21.1','loader':'FABRIC'})
        agent.start(); args=run.call_args.args
        for value in ['TYPE=MODRINTH','MODRINTH_MODPACK=Pack1234','MODRINTH_VERSION=Vers1234']:self.assertIn(value,args)
        self.assertIn(str(agent.ROOT/'packs/Pack1234/Vers1234')+':/data',args)
    @patch.object(agent,'running',return_value=False)
    def test_curseforge_missing_key(self,_):
        code,data,_=self.call('curseforge/search?q=test')
        self.assertEqual(code,400); self.assertIn('API-Schlüssel',data['error'])
        self.assertFalse(self.call('status')[1]['curseforge_configured'])
    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'start')
    @patch.object(agent,'curseforge')
    def test_curseforge_install_isolated(self,remote,start,_):
        (agent.ROOT/'packs/curseforge/123/456').mkdir(parents=True,exist_ok=True)
        remote.side_effect=[{'gameId':432,'classId':4471,'name':'Test CF','slug':'test-cf','allowModDistribution':True},{'id':456,'modId':123,'isAvailable':True,'isServerPack':False,'serverPackFileId':789,'gameVersions':['1.21.1','NeoForge'],'displayName':'Test v1','releaseType':1}]
        code,data,_=self.call('modpacks/install','POST',json.dumps({'source':'curseforge','project_id':'123','version_id':'456','confirm':True}).encode())
        self.assertEqual(code,200,data);start.assert_called_once()
        self.assertEqual(agent.data_dir(),agent.ROOT/'packs/curseforge/123/456')
        self.assertEqual(self.call('status')[1]['modpack']['source'],'curseforge')
        self.assertTrue((agent.ROOT/'data').is_dir())
    def test_curseforge_version_filter(self):
        base={'id':456,'isAvailable':True,'gameVersions':['1.21.1','Forge'],'serverPackFileId':789}
        self.assertIsNotNone(agent.cf_version(base))
        self.assertIsNone(agent.cf_version(dict(base,isServerPack=True)))
        self.assertIsNone(agent.cf_version(dict(base,serverPackFileId=None)))
        self.assertIsNone(agent.cf_version(dict(base,isAvailable=False)))
        for value in ['../secret','-1',True,0]:
            with self.assertRaises(ValueError):agent.cf_id(value)
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    @patch.object(agent,'running',return_value=False)
    def test_curseforge_docker_secret_file(self,_,docker,run):
        docker.return_value.returncode=1
        (agent.ROOT/'curseforge.key').write_text('fake-test-key')
        agent.atomic_json('modpack.json',{'source':'curseforge','project_id':'123','version_id':'456','slug':'test-cf','game_version':'1.21.1','loader':'FORGE'})
        agent.start(); args=run.call_args.args
        for v in ['TYPE=AUTO_CURSEFORGE','CF_SLUG=test-cf','CF_FILE_ID=456','CF_API_KEY_FILE=/run/secrets/cf_api_key','UID=1000','GID=1000']:self.assertIn(v,args)
        self.assertNotIn('fake-test-key',' '.join(args))
        self.assertIn(str(agent.ROOT/'curseforge.key')+':/run/secrets/cf_api_key:ro',args)
    @patch.object(agent,'running',return_value=False)
    def test_curseforge_key_never_returned(self,_):
        (agent.ROOT/'curseforge.key').write_text('fake-test-key')
        code,data,_=self.call('status')
        self.assertTrue(data['curseforge_configured']);self.assertNotIn('fake-test-key',json.dumps(data))
    def test_java_compatibility_boundaries(self):
        groups=[(['1.12.2','1.13','1.13.2','1.14.4','1.15.2','1.16','1.16.4','1.16.5'],8),(['1.17','1.17.1'],16),(['1.18','1.18.2','1.19','1.19.4','1.20','1.20.1','1.20.4'],17),(['1.20.5','1.20.6','1.21','1.21.1','1.21.11'],21),(['26.1','26.1.1','26.2','26.3'],25)]
        for versions,java in groups:
            for mc in versions:
                for loader in [None,'VANILLA','FABRIC','FORGE','NEOFORGE']:
                    with self.subTest(mc=mc,loader=loader):self.assertEqual(agent.server_image(mc,loader),'itzg/minecraft-server:java'+str(java))
        for invalid in ['LATEST','26.3-snapshot-1','1.20.5;echo bad','',None,'1.20.5.1']:
            with self.subTest(invalid=invalid),self.assertRaises((ValueError,TypeError)):agent.server_image(invalid)
    def test_paper_java_compatibility_boundaries(self):
        for mc,java in [('1.12.2',11),('1.13.2',11),('1.14.4',11),('1.15.2',11),('1.16.4',11),('1.16.5',16),('1.17',17),('1.17.1',17),('1.18.2',17),('1.19.4',17),('1.20',21),('1.20.4',21),('1.20.5',21),('1.21.11',21),('26.1',25),('26.2',25),('26.3',25)]:
            with self.subTest(mc=mc):self.assertEqual(agent.server_image(mc,'PAPER'),'itzg/minecraft-server:java'+str(java))
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    @patch.object(agent,'running',return_value=False)
    def test_paper_start_uses_loader_specific_java(self,_,docker,run):
        docker.return_value.returncode=1
        for mc,java in [('1.12.2',11),('1.16.5',16),('1.17.1',17),('1.20.1',21),('26.3',25)]:
            with self.subTest(mc=mc):
                (agent.ROOT/'settings.json').write_text(json.dumps(dict(agent.DEFAULT,loader='PAPER',version=mc)))
                agent.start();args=run.call_args.args
                self.assertEqual(args[-1],'itzg/minecraft-server:java'+str(java));self.assertIn('TYPE=PAPER',args);self.assertIn('VERSION='+mc,args)
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    @patch.object(agent,'running',return_value=False)
    def test_curseforge_1182_uses_java17(self,_,docker,run):
        docker.return_value.returncode=1
        (agent.ROOT/'curseforge.key').write_text('fake-test-key')
        agent.atomic_json('modpack.json',{'source':'curseforge','project_id':'123','version_id':'456','slug':'test-cf','game_version':'1.18.2','loader':'FORGE'})
        agent.start(); args=run.call_args.args
        self.assertEqual(args[-1],'itzg/minecraft-server:java17')
        self.assertIn('CF_FILE_ID=456',args)
        self.assertIn(str(agent.ROOT/'packs/curseforge/123/456')+':/data',args)
    def test_client_mod_repair_preserves_world_and_other_mods(self):
        spec=importlib.util.spec_from_file_location('repair','ubuntu/repair-client-mods.py'); repair=importlib.util.module_from_spec(spec);spec.loader.exec_module(repair)
        with tempfile.TemporaryDirectory(dir='.') as temp:
            root=pathlib.Path(temp).resolve(); self.assertTrue(root.is_relative_to(pathlib.Path.cwd().resolve()))
            (root/'modpack.json').write_text(json.dumps({'source':'curseforge','project_id':'123','version_id':'456','game_version':'1.18.2','title':'Claws of Berk'}))
            folder=root/'packs/curseforge/123/456';(folder/'mods').mkdir(parents=True);(folder/'world').mkdir();(folder/'world/level.dat').write_text('world')
            for name in repair.FILES:(folder/'mods'/name).write_text('client mod')
            (folder/'mods/server-mod.jar').write_text('keep')
            self.assertEqual(len(repair.repair(root)),3)
            self.assertEqual((folder/'world/level.dat').read_text(),'world')
            self.assertTrue((folder/'mods/server-mod.jar').exists())
            for name in repair.FILES:self.assertTrue((root/'disabled-client-mods/123/456'/name).exists())
            self.assertEqual(repair.repair(root),[])
            config=json.loads((root/'compatibility/curseforge/123/456.json').read_text()); self.assertEqual(len(config['exclude_mods']),3)
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    @patch.object(agent,'running',return_value=False)
    def test_exclusions_passed_to_docker(self,_,docker,run):
        docker.return_value.returncode=1;(agent.ROOT/'curseforge.key').write_text('fake-test-key')
        pack={'source':'curseforge','project_id':'321','version_id':'654','slug':'claws-of-berk','game_version':'1.18.2','loader':'FORGE'}
        agent.atomic_json('modpack.json',pack)
        file=agent.ROOT/'compatibility/curseforge/321/654.json';file.parent.mkdir(parents=True,exist_ok=True);file.write_text(json.dumps({'exclude_mods':['fastquit-forge'],'exclude_overrides':['mods/Fastquit-3.0.2+1.18.2forge.jar']}))
        agent.start(); args=run.call_args.args
        self.assertIn('CF_EXCLUDE_MODS=fastquit-forge',args);self.assertIn('CF_FORCE_SYNCHRONIZE=true',args);self.assertIn('CF_OVERRIDES_EXCLUSIONS=mods/Fastquit-3.0.2+1.18.2forge.jar',args)
    @patch.object(agent,'running',return_value=False)
    @patch.object(agent.os.path,'ismount',return_value=True)
    def test_existing_instance_selection_preserves_files(self,_,__):
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve();self.assertTrue(base.is_relative_to(pathlib.Path.cwd().resolve()))
            folder=base/'Claws of Berk';(folder/'mods').mkdir(parents=True);(folder/'config').mkdir();(folder/'world').mkdir();(folder/'world/level.dat').write_text('existing world')
            with patch.object(agent,'INSTANCES',base):
                code,data,_=self.call('instances/select','POST',json.dumps({'name':'Claws of Berk','confirm':True}).encode());self.assertEqual(code,200,data)
                self.assertEqual(agent.data_dir(),folder)
                self.assertEqual((folder/'world/level.dat').read_text(),'existing world')
                self.assertIn('Claws of Berk',self.call('instances')[1]['instances'])
                for name in ['../outside','/etc','a/b','.hidden']:
                    with self.assertRaises(ValueError):agent.instance_dir(name)
    @patch.object(agent.os.path,'ismount',return_value=False)
    def test_missing_data_mount_blocks_access(self,_):
        with self.assertRaises(ValueError):agent.instance_dir('pack')
    def test_user_level_repair_stays_in_instance(self):
        spec=importlib.util.spec_from_file_location('userrepair','ubuntu/repair-instance.py');repair=importlib.util.module_from_spec(spec);spec.loader.exec_module(repair)
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve();self.assertTrue(base.is_relative_to(pathlib.Path.cwd().resolve()))
            folder=base/'Berk';(folder/'mods').mkdir(parents=True);(folder/'world').mkdir();(folder/'world/level.dat').write_text('keep')
            for name in repair.FILES:(folder/'mods'/name).write_text('client mod')
            repair.repair(folder,base)
            self.assertEqual((folder/'world/level.dat').read_text(),'keep')
            self.assertTrue((folder/'.blockdeck/curseforge-exclusions.json').exists())
            for name in repair.FILES:self.assertTrue((folder/'.blockdeck/disabled-client-mods'/name).exists())
            with self.assertRaises(ValueError):repair.repair(base,base)
    def test_modrinth_instance_repair_and_repeat(self):
        spec=importlib.util.spec_from_file_location('mrrepair','ubuntu/repair-instance.py');repair=importlib.util.module_from_spec(spec);spec.loader.exec_module(repair)
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve();self.assertTrue(base.is_relative_to(pathlib.Path.cwd().resolve()))
            folder=base/'claws-of-berk';(folder/'mods').mkdir(parents=True);(folder/'config').mkdir();(folder/'world').mkdir();(folder/'world/level.dat').write_text('world');(folder/'config/custom.cfg').write_text('config')
            for name in repair.FILES:(folder/'mods'/name).write_text('client mod')
            (folder/'mods/server-mod.jar').write_text('server mod')
            repair.repair(folder,base,provider='modrinth');repair.repair(folder,base,provider='modrinth')
            d=json.loads((folder/'.blockdeck/modrinth-exclusions.json').read_text());self.assertEqual(sorted(d['exclude_files']),sorted(repair.FILES))
            self.assertFalse((folder/'.blockdeck/curseforge-exclusions.json').exists())
            self.assertEqual((folder/'world/level.dat').read_text(),'world');self.assertEqual((folder/'config/custom.cfg').read_text(),'config');self.assertTrue((folder/'mods/server-mod.jar').exists())
            with patch.object(agent,'data_dir',return_value=folder):
                env=agent.modrinth_fixes();self.assertEqual(env['MODRINTH_FORCE_SYNCHRONIZE'],'true');self.assertIn(repair.FILES[0],env['MODRINTH_EXCLUDE_FILES'])
                d['exclude_files']=['../../secret.jar'];(folder/'.blockdeck/modrinth-exclusions.json').write_text(json.dumps(d))
                with self.assertRaises(ValueError):agent.modrinth_fixes()
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    @patch.object(agent,'running',return_value=False)
    def test_modrinth_repair_reaches_container(self,_,docker,run):
        docker.return_value.returncode=1
        agent.atomic_json('modpack.json',{'project_id':'MQkboJhx','version_id':'RJlU2nN4','game_version':'1.18.2','loader':'FORGE'})
        folder=agent.ROOT/'mr-repair-test';(folder/'.blockdeck').mkdir(parents=True,exist_ok=True)
        (folder/'.blockdeck/modrinth-exclusions.json').write_text(json.dumps({'exclude_files':['torohealth-1.18-forge-2.jar'],'exclude_overrides':['mods/torohealth-1.18-forge-2.jar']}))
        with patch.object(agent,'data_dir',return_value=folder):agent.start()
        args=run.call_args.args
        for value in ['MODRINTH_EXCLUDE_FILES=torohealth-1.18-forge-2.jar','MODRINTH_OVERRIDES_EXCLUSIONS=mods/torohealth-1.18-forge-2.jar','MODRINTH_FORCE_SYNCHRONIZE=true','MODRINTH_VERSION=RJlU2nN4','itzg/minecraft-server:java17']:self.assertIn(value,args)
        self.assertFalse(any(x.startswith('CF_EXCLUDE_MODS=') for x in args))
    def test_local_website_only_serves_public_assets(self):
        web=agent.ROOT/'web';web.mkdir(exist_ok=True)
        for name in ['index.html','style.css','app.js']:(web/name).write_bytes(pathlib.Path('dist',name).read_bytes())
        for path,mime in [('/','text/html'),('/app.js','text/javascript'),('/style.css','text/css')]:
            with urllib.request.urlopen(self.url+path) as r:
                self.assertEqual(r.status,200);self.assertIn(mime,r.headers['Content-Type']);self.assertEqual(r.headers['Cache-Control'],'no-store');self.assertIn("frame-ancestors 'none'",r.headers['Content-Security-Policy']);self.assertNotIn(b'test-only-key',r.read())
        for path in ['/token','/agent.py','/../token','/%2e%2e/token','/curseforge.key','/web-origins.json']:
            with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(self.url+path)
            self.assertEqual(e.exception.code,404)
        with urllib.request.urlopen(self.url+'/blockdeck-info.json') as r:self.assertTrue(json.load(r)['self_hosted'])
    @patch.object(agent,'running',return_value=False)
    def test_tailscale_same_origin_still_requires_key(self,_):
        origin='https://mini-pc.example.ts.net';(agent.ROOT/'web-origins.json').write_text(json.dumps([origin]))
        self.assertEqual(self.call('status',origin=origin)[0],200)
        self.assertEqual(self.call('status',origin=origin,token='wrong')[0],401)
        self.assertEqual(self.call('status',origin='https://mini-pc.example.ts.net.evil.example')[0],403)
        self.assertEqual(self.call('settings','POST',json.dumps(agent.DEFAULT).encode(),origin=origin)[0],200)
        self.assertEqual(self.call('status',origin='http://127.0.0.1:8787')[0],200)
    def test_private_website_origin_discovery(self):
        spec=importlib.util.spec_from_file_location('configureweb','ubuntu/configure-web.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        self.assertEqual(module.origins_from_status({'Self':{'DNSName':'Mini-Pc.example.ts.net.'}}),['https://mini-pc.example.ts.net'])
        for name in ['evil.example','mini.ts.net.evil.example','mini.ts.net/path','mini.ts.net:443']:
            self.assertEqual(module.origins_from_status({'Self':{'DNSName':name}}),[])
        self.assertEqual(module.origins_from_status({}),[])
    @patch.object(agent,'running',return_value=False)
    @patch.object(agent.os.path,'ismount',return_value=True)
    def test_profile_import_and_settings_are_isolated(self,_,__):
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve();self.assertTrue(base.is_relative_to(pathlib.Path.cwd().resolve()));(base/'Fabric').mkdir()
            with patch.object(agent,'INSTANCES',base):
                code,d,_=self.call('profiles');self.assertEqual(code,200);first=d['active']
                payload={'name':'Fabric world','instance':'Fabric','settings':dict(agent.DEFAULT,loader='FABRIC',version='1.20.1',memory='4'),'confirm':True}
                code,d,_=self.call('profiles/create','POST',json.dumps(payload).encode());self.assertEqual(code,200,d);second=d['id'];self.assertNotEqual(first,second)
                self.assertEqual(agent.data_dir(),base/'Fabric');self.assertEqual(agent.settings()['version'],'1.20.1')
                profiles=self.call('profiles')[1]['profiles'];self.assertEqual([p['port'] for p in profiles],[25565,25566])
                self.assertEqual(self.call('profiles/select','POST',json.dumps({'id':first}).encode())[0],200)
                self.assertEqual(agent.settings()['version'],'1.21.1');self.assertEqual(agent.container_name(),'blockdeck-minecraft')
                self.assertEqual(self.call('profiles/select','POST',json.dumps({'id':second}).encode())[0],200)
                self.assertEqual(agent.settings()['memory'],'4');self.assertEqual(agent.container_name(),'blockdeck-'+second)
                payload['port']=25565;self.assertEqual(self.call('profiles/create','POST',json.dumps(payload).encode())[0],400)
    @patch.object(agent,'running',return_value=False)
    def test_switch_loads_folder_settings_and_rejects_invalid_file(self,_):
        agent.ensure_profiles();first=agent.registry().current()['id']
        folder=agent.ROOT/'packs'/'portable-test';folder.mkdir(parents=True,exist_ok=True)
        second=agent.registry().add('Portable',dict(agent.DEFAULT),None,folder)['id']
        agent.activate_profile(first)
        desired=dict(agent.DEFAULT,version='1.18.2',loader='FORGE',memory='4')
        agent.instance_settings(folder,desired)
        agent.activate_profile(second);self.assertEqual(agent.settings(),desired)
        agent.activate_profile(first)
        (folder/'blockdeck-instance.json').write_text('{broken')
        with self.assertRaises(ValueError):agent.activate_profile(second)
        self.assertEqual(agent.registry().current()['id'],first)
        with patch.object(agent,'running',return_value=True):
            agent.activate_profile(second)
            self.assertEqual(agent.settings(),desired)
        (folder/'blockdeck-instance.json').unlink()

    @patch.object(agent,'running',return_value=True)
    @patch.object(agent,'run')
    def test_switch_does_not_stop_running_profiles(self,run,_):
        agent.ensure_profiles();first=agent.registry().current();second=agent.registry().add('Second',dict(agent.DEFAULT,memory='4'),None,agent.ROOT/'data',25566)
        code,d,_=self.call('profiles/select','POST',json.dumps({'id':first['id']}).encode());self.assertEqual(code,200,d);run.assert_not_called()
        self.assertEqual(agent.registry().current()['id'],first['id']);self.assertEqual(len(agent.registry().read()['items']),2)
        req=urllib.request.Request(self.url+'/api/stop',method='POST',headers={'Authorization':'Bearer test-only-key','Origin':agent.ORIGIN,'X-BlockDeck-Profile':second['id']})
        with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(req)
        self.assertEqual(e.exception.code,409);run.assert_not_called()
    @patch.object(agent.os.path,'ismount',return_value=True)
    def test_bulk_import_is_idempotent_and_preserves_active(self,_):
        agent.ensure_profiles();original=agent.registry().current()['id']
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve()
            for name in ['Forge','Fabric','Unknown','Broken','.hidden']:(base/name).mkdir()
            (base/'Forge/forge-1.18.2-40.2.0.jar').write_bytes(b'test artifact')
            (base/'Forge/run.sh').write_text('java @libraries/net/minecraftforge/forge/1.18.2-40.2.0/unix_args.txt')
            (base/'Fabric/run.sh').write_text('java -jar fabric-server-mc.1.20.1-loader.0.15.0-launcher.1.0.jar')
            (base/'Broken/blockdeck-instance.json').write_text('{bad')
            with patch.object(agent,'INSTANCES',base),patch.object(agent,'run') as run:
                code,data,_=self.call('instances/import','POST');self.assertEqual(code,200,data)
                counts={kind:sum(r['status']==kind for r in data['results']) for kind in ['added','needs_settings','error']}
                self.assertEqual(counts,{'added':2,'needs_settings':1,'error':1})
                profiles=agent.registry().read();self.assertEqual(profiles['active'],original)
                self.assertEqual([p['port'] for p in profiles['items']],[25565,25566,25567])
                self.assertTrue(all(p['settings']['memory']=='4' for p in profiles['items'][1:]))
                self.assertEqual(self.call('instances/import','POST')[0],200)
                self.assertEqual(len(agent.registry().read()['items']),3)
                run.assert_not_called()
            self.assertEqual(agent.instance_settings(base/'Forge')['loader'],'FORGE')

    @patch.object(agent,'running',return_value=False)
    def test_redetect_ignores_saved_settings_and_preserves_others(self,_):
        agent.ensure_profiles();item=agent.registry().current();folder=agent.ROOT/'data'
        jar=folder/'fabric-server-mc.1.20.1-loader.0.15.11-launcher.1.0.jar';jar.write_bytes(b'test artifact')
        try:
            old=dict(agent.DEFAULT,loader='FORGE',version='1.18.2');agent.instance_settings(folder,old)
            payload={'id':item['id']}
            code,data,_=self.call('profiles/detect','POST',json.dumps(payload).encode());self.assertEqual(code,200,data)
            self.assertEqual(data['settings']['loader'],'FABRIC');self.assertEqual(agent.settings(),item['settings'])
            payload.update(apply=True,detected=data['settings'])
            self.assertEqual(self.call('profiles/detect','POST',json.dumps(payload).encode())[0],200)
            self.assertEqual(agent.settings()['loader_version'],'0.15.11');self.assertEqual(agent.settings()['memory'],item['settings']['memory'])
            self.assertEqual(agent.instance_settings(folder)['loader'],'FABRIC')
            with patch.object(agent,'running',return_value=True):self.assertEqual(self.call('profiles/detect','POST',json.dumps(payload).encode())[0],400)
        finally:
            jar.unlink();(folder/'blockdeck-instance.json').unlink(missing_ok=True)

    def test_profile_icons_read_replace_and_validate(self):
        import struct,zlib,base64
        def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
        raw=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',64,64,8,6,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\x50\xc0\x90\xff'*64)*64))+chunk(b'IEND',b'')
        agent.ensure_profiles();item=agent.registry().current();path=agent.ROOT/'data/server-icon.png'
        try:
            route='profiles/'+item['id']+'/icon'
            self.assertEqual(self.call(route,'PUT',raw)[0],200)
            self.assertEqual(path.read_bytes(),raw);self.assertTrue(agent.registry().current()['custom_icon'])
            self.assertEqual(agent.profile_icon(item),'data:image/png;base64,'+base64.b64encode(raw).decode())
            self.assertEqual(self.call(route,'PUT',b'bad png')[0],400);self.assertEqual(path.read_bytes(),raw)
        finally:path.unlink(missing_ok=True)

    @patch.object(agent.shutil,'which',return_value='/usr/bin/tool')
    @patch.object(agent.os.path,'ismount',return_value=True)
    def test_create_btrfs_instance(self,_,__):
        agent.ensure_profiles();original=agent.registry().current()['id']
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve()
            def command(*args,**kwargs):
                if args[0]=='findmnt':return 'btrfs\n'
                if args[:3]==('btrfs','subvolume','create'):
                    pathlib.Path(args[3]).mkdir();return 'created'
                raise AssertionError(args)
            payload={'name':'Neue Welt','folder':'neue-welt','settings':dict(agent.DEFAULT,loader='PAPER',memory='4')}
            with patch.object(agent,'INSTANCES',base),patch.object(agent,'run',side_effect=command) as run:
                code,data,_=self.call('instances/create','POST',json.dumps(payload).encode());self.assertEqual(code,200,data)
                self.assertEqual(agent.registry().current()['id'],original)
                created=next(p for p in agent.registry().read()['items'] if p['id']==data['id'])
                self.assertEqual(created['folder'],str(base/'neue-welt'));self.assertEqual(agent.instance_settings(base/'neue-welt')['loader'],'PAPER')
                self.assertTrue((base/'neue-welt').is_dir());self.assertEqual(run.call_count,2)
                self.assertEqual(self.call('instances/create','POST',json.dumps(payload).encode())[0],400)
                self.assertEqual(run.call_count,2)
                payload['folder']='../escape'
                self.assertEqual(self.call('instances/create','POST',json.dumps(payload).encode())[0],400)
                payload['folder']='another'
                with patch.object(agent,'run',return_value='ext4'):
                    self.assertEqual(self.call('instances/create','POST',json.dumps(payload).encode())[0],400)
                self.assertFalse((base/'another').exists())
                with patch.object(agent.os.path,'ismount',return_value=False):
                    self.assertEqual(self.call('instances/create','POST',json.dumps(payload).encode())[0],400)

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent.shutil,'which',return_value='/usr/bin/tool')
    @patch.object(agent.os.path,'ismount',return_value=True)
    def test_snapshot_create_restore_and_preserve_current(self,_,__,___):
        import shutil
        agent.ensure_profiles()
        with tempfile.TemporaryDirectory(dir='.') as temp:
            root=pathlib.Path(temp).resolve();instances=root/'minecraft';snapshots=root/'snapshots';instances.mkdir();snapshots.mkdir();folder=instances/'world';folder.mkdir()
            item=agent.registry().add('My world',dict(agent.DEFAULT),None,folder,select=False)
            def command(*args,**kwargs):
                if args[0]=='findmnt':return 'btrfs' if args[3]=='FSTYPE' else 'uuid-1'
                if args[:3]==('docker','ps','-q'):return ''
                if args[:3] in [('btrfs','subvolume','show'),('btrfs','subvolume','list')]:return ''
                if args[:3]==('btrfs','subvolume','snapshot'):
                    shutil.copytree(args[-2],args[-1]);return 'snapshot created'
                raise AssertionError(args)
            with patch.object(agent,'INSTANCES',instances),patch.object(agent,'SNAPSHOTS',snapshots),patch.object(agent,'run',side_effect=command):
                (folder/'world-marker').write_text('old');agent.instance_settings(folder,dict(agent.DEFAULT,memory='4'))
                payload={'id':item['id']};code,result,_=self.call('snapshots/create','POST',json.dumps(payload).encode());self.assertEqual(code,200,result)
                name=result['name'];self.assertRegex(name,r'^world_\d{4}_\d{6}')
                self.assertEqual(len(self.call('snapshots?id='+item['id'])[1]['snapshots']),1)
                (folder/'world-marker').write_text('current')
                restore=dict(payload,name=name,confirm=True)
                code,result,_=self.call('snapshots/restore','POST',json.dumps(restore).encode());self.assertEqual(code,200,result)
                self.assertEqual((folder/'world-marker').read_text(),'old');self.assertEqual((snapshots/result['backup']/'world-marker').read_text(),'current')
                self.assertEqual(next(p for p in agent.registry().read()['items'] if p['id']==item['id'])['settings']['memory'],'4')
                self.assertTrue((snapshots/name).exists())
                (folder/'world-marker').write_text('latest')
                original_rename=pathlib.Path.rename
                def fail_swap(path,target):
                    if path.name.startswith('.blockdeck-restore-'):raise OSError('simulated swap failure')
                    return original_rename(path,target)
                with patch.object(pathlib.Path,'rename',new=fail_swap):
                    self.assertEqual(self.call('snapshots/restore','POST',json.dumps(restore).encode())[0],400)
                self.assertEqual((folder/'world-marker').read_text(),'latest')
                for bad in ['../escape','other_1710_123000',name+'/../x']:
                    self.assertEqual(self.call('snapshots/restore','POST',json.dumps(dict(restore,name=bad)).encode())[0],400)
                with patch.object(agent,'running',return_value=True):self.assertEqual(self.call('snapshots/restore','POST',json.dumps(restore).encode())[0],400)
                with patch.object(agent,'run',side_effect=lambda *a,**kw: 'nested' if a[:3]==('btrfs','subvolume','list') else command(*a,**kw)):
                    self.assertEqual(self.call('snapshots/create','POST',json.dumps(payload).encode())[0],400)

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'inspect_container')
    @patch.object(agent,'run',return_value='container123')
    def test_snapshot_blocks_other_container_writing_instance(self,run,inspect,_):
        folder=agent.ROOT/'data';item={'container':'blockdeck-other'}
        inspect.return_value={'Name':'/unmanaged','State':{'Running':True},'Mounts':[{'Source':str(folder),'Destination':'/data'}]}
        with self.assertRaisesRegex(ValueError,'laufender Docker'):agent.snapshot_stopped(item,folder)

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent.shutil,'which',return_value='/usr/bin/tool')
    @patch.object(agent.os.path,'ismount',return_value=True)
    def test_snapshot_delete_and_retention(self,_,__,___):
        agent.ensure_profiles()
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve();instances=base/'minecraft';snapshots=base/'snapshots';instances.mkdir();snapshots.mkdir();folder=instances/'world';folder.mkdir();(folder/'marker').write_text('active')
            item=agent.registry().add('World',dict(agent.DEFAULT),None,folder,select=False);created={};deleted=[]
            for i in range(8):
                name='world_1710_1200'+str(i).zfill(2);(snapshots/name).mkdir();created[name]='2026-10-17 12:00:'+str(i).zfill(2)+' +0000'
            protected='world_1710_130000_vor-wiederherstellung';(snapshots/protected).mkdir();created[protected]='2026-10-17 13:00:00 +0000'
            unknown='world_1710_140000';(snapshots/unknown).mkdir()
            def command(*args,**kwargs):
                if args[0]=='findmnt':return 'btrfs' if args[3]=='FSTYPE' else 'uuid-1'
                if args[:3]==('docker','ps','-q'):return ''
                if args[:3]==('btrfs','subvolume','show'):
                    value=created.get(pathlib.Path(args[-1]).name);return 'Creation time: '+value if value else ''
                if args[:3]==('btrfs','subvolume','list'):return ''
                if args[:3]==('btrfs','subvolume','delete'):
                    target=pathlib.Path(args[-1]);self.assertEqual(target.parent,snapshots);deleted.append(target.name);target.rmdir();return ''
                if args[:3]==('btrfs','subvolume','snapshot'):
                    target=pathlib.Path(args[-1]);target.mkdir();created[target.name]='2026-10-17 23:59:59 +0000';return ''
                raise AssertionError(args)
            with patch.object(agent,'INSTANCES',instances),patch.object(agent,'SNAPSHOTS',snapshots),patch.object(agent,'run',side_effect=command):
                payload={'id':item['id'],'keep':5,'confirm':True}
                self.assertEqual(agent.snapshot_prune(item),'Automatische Bereinigung ist ausgeschaltet.');self.assertFalse(deleted)
                self.assertEqual(self.call('snapshots/retention','POST',json.dumps(dict(payload,confirm=False)).encode())[0],400)
                code,data,_=self.call('snapshots/retention','POST',json.dumps(payload).encode());self.assertEqual(code,200,data)
                self.assertEqual(deleted,['world_1710_120000','world_1710_120001','world_1710_120002'])
                self.assertTrue((snapshots/protected).exists());self.assertTrue((snapshots/unknown).exists())
                self.assertEqual(self.call('snapshots/create','POST',json.dumps({'id':item['id']}).encode())[0],200)
                self.assertEqual(deleted[-1],'world_1710_120003');self.assertEqual((folder/'marker').read_text(),'active')
                for bad in ['../world','other_1710_120000']:
                    self.assertEqual(self.call('snapshots/delete','POST',json.dumps({'id':item['id'],'name':bad,'confirm':True}).encode())[0],400)
                self.assertEqual(self.call('snapshots/delete','POST',json.dumps({'id':item['id'],'name':unknown,'confirm':True}).encode())[0],200)
                self.assertFalse((snapshots/unknown).exists())

    @patch.object(agent,'inspect_container',return_value=None)
    @patch.object(agent,'running',return_value=False)
    @patch.object(agent.shutil,'which',return_value='/usr/bin/tool')
    @patch.object(agent.os.path,'ismount',return_value=True)
    def test_profile_delete_all_previews_and_removes_only_owned_data(self,_,__,___,____):
        import shutil,uuid
        agent.ensure_profiles()
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve();instances=base/'minecraft';snapshots=base/'snapshots';instances.mkdir();snapshots.mkdir();folder=instances/'world';folder.mkdir();(folder/'marker').write_text('data')
            old=instances/('.blockdeck-before-restore-'+'a'*20);old.mkdir()
            item=agent.registry().add('World',dict(agent.DEFAULT),None,folder)
            agent.registry().update(retired_subvolumes=[str(old)])
            for name in ['world_1710_120000','world_1710_130000_vor-wiederherstellung','foreign_1710_120000']:(snapshots/name).mkdir()
            deleted=[]
            def command(*args,**kwargs):
                if args[0]=='findmnt':return 'btrfs' if args[3]=='FSTYPE' else 'uuid-1'
                if args[:3]==('docker','ps','-q'):return ''
                if args[:3]==('btrfs','subvolume','show'):return 'UUID: '+str(uuid.uuid5(uuid.NAMESPACE_URL,args[-1]))+'\nCreation time: 2026-10-17 12:00:00 +0000'
                if args[:3]==('btrfs','subvolume','list'):return ''
                if args[:3]==('btrfs','subvolume','delete'):
                    path=pathlib.Path(args[-1]);self.assertTrue(path.is_relative_to(base));self.assertIn(path.parent,[instances,snapshots]);deleted.append(path);shutil.rmtree(path);return ''
                raise AssertionError(args)
            with patch.object(agent,'INSTANCES',instances),patch.object(agent,'SNAPSHOTS',snapshots),patch.object(agent,'run',side_effect=command):
                payload={'id':item['id'],'confirm':True,'all_data':True}
                self.assertEqual(self.call('profiles/delete','POST',json.dumps(payload).encode())[0],400);self.assertFalse(deleted)
                code,plan,_=self.call('profiles/delete-plan','POST',json.dumps({'id':item['id']}).encode());self.assertEqual(code,200,plan);self.assertEqual(len(plan['targets']),4)
                (snapshots/'world_1710_140000').mkdir();payload['plan_token']=plan['token']
                self.assertEqual(self.call('profiles/delete','POST',json.dumps(payload).encode())[0],400);self.assertFalse(deleted)
                with patch.object(agent,'running',return_value=True):self.assertEqual(self.call('profiles/delete-plan','POST',json.dumps({'id':item['id']}).encode())[0],400)
                duplicate=agent.registry().add('Duplicate',dict(agent.DEFAULT),None,folder,select=False)
                self.assertEqual(self.call('profiles/delete-plan','POST',json.dumps({'id':item['id']}).encode())[0],400)
                saved=agent.registry().read();saved['items']=[p for p in saved['items'] if p['id']!=duplicate['id']];agent.registry().write(saved)
                plan=self.call('profiles/delete-plan','POST',json.dumps({'id':item['id']}).encode())[1];payload['plan_token']=plan['token']
                attempts=[0]
                def fail_second_delete(*args,**kwargs):
                    if args[:3]==('btrfs','subvolume','delete'):
                        attempts[0]+=1
                        if attempts[0]==2:raise ValueError('simulated deletion failure')
                    return command(*args,**kwargs)
                with patch.object(agent,'run',side_effect=fail_second_delete):
                    code,result,_=self.call('profiles/delete','POST',json.dumps(payload).encode());self.assertEqual(code,400,result)
                self.assertTrue(folder.exists());self.assertEqual(len(deleted),1)
                self.assertTrue(any(p['id']==item['id'] for p in agent.registry().read()['items']))
                plan=self.call('profiles/delete-plan','POST',json.dumps({'id':item['id']}).encode())[1];payload['plan_token']=plan['token']
                code,result,_=self.call('profiles/delete','POST',json.dumps(payload).encode());self.assertEqual(code,200,result)
                self.assertFalse(folder.exists());self.assertFalse(old.exists());self.assertEqual(deleted[-1],folder)
                self.assertTrue((snapshots/'foreign_1710_120000').exists());self.assertEqual(len(deleted),5)
                self.assertFalse(any(p['id']==item['id'] for p in agent.registry().read()['items']))

    def test_backup_chat_custom_text_and_independent_switches(self):
        for start,end in [(True,False),(False,True),(True,True),(False,False)]:
            with self.subTest(start=start,end=end):
                item={'container':'test','backup_announce_chat':True,'backup_chat_options':{'start_enabled':start,'end_enabled':end,'start_text':'Start "Hallo" \u00e4','end_text':'Fertig /stop'}}
                with patch.object(agent,'run') as run:
                    agent.backup_chat(item,'start');agent.backup_chat(item,'end')
                texts=[json.loads(call.args[-1][11:])['text'] for call in run.call_args_list]
                self.assertEqual(texts,(['Start "Hallo" \u00e4'] if start else [])+(['Fertig /stop'] if end else []))
        for invalid in [{'start_enabled':'yes'},{'end_text':'bad\ncommand'},{'start_text':'x'*301},{'start_text':''},[]]:
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):agent.backup_chat_options(invalid)
        self.assertEqual(agent.backup_chat_options({'start_enabled':False,'start_text':''})['start_text'],'')

    @patch.object(agent,'snapshot_stopped')
    @patch.object(agent,'running',return_value=True)
    def test_backup_chat_announcements_are_optional_and_do_not_break_backup(self,_,__):
        agent.ensure_profiles();item=dict(agent.registry().current(),backup_announce_chat=True);calls=[]
        def command(*args,**kwargs):
            calls.append(args)
            return {'save-off':'Automatic saving is now disabled','save-all flush':'Saved the game','save-on':'Automatic saving is now enabled'}.get(args[-1],'')
        with patch.object(agent,'snapshot_context',return_value=agent.ROOT/'data'),patch.object(agent,'run',side_effect=command):
            agent.snapshot_create(item)
        chats=[json.loads(a[-1][11:])['text'] for a in calls if a[-1].startswith('tellraw @a ')]
        self.assertEqual(len(chats),2);self.assertIn('erfolgreich',chats[1])
        def failure(*args,**kwargs):
            if args[-1].startswith('tellraw @a '):raise ValueError('RCON chat unavailable')
            return command(*args,**kwargs)
        with patch.object(agent,'snapshot_context',return_value=agent.ROOT/'data'),patch.object(agent,'run',side_effect=failure):agent.snapshot_create(item)
        with patch.object(agent,'run') as run:
            agent.backup_chat(dict(item,backup_announce_chat=False),'test');run.assert_not_called()

    @patch.object(agent,'snapshot_stopped')
    @patch.object(agent,'running',return_value=True)
    def test_live_backup_resumes_saving_on_success_and_failure(self,_,__):
        agent.ensure_profiles();item=agent.registry().current();folder=agent.ROOT/'data';calls=[]
        def command(*args,**kwargs):
            calls.append(args)
            if args[-1]=='save-off':return 'Automatic saving is now disabled'
            if args[-1]=='save-all flush':return 'Saved the game'
            if args[-1]=='save-on':return 'Automatic saving is now enabled'
            return ''
        with patch.object(agent,'snapshot_context',return_value=folder),patch.object(agent,'run',side_effect=command):
            agent.snapshot_create(item)
            commands=[a[-1] for a in calls if a[0]=='docker'];self.assertEqual(commands,['save-off','save-all flush','save-on'])
            self.assertFalse(agent.registry().current()['backup_resume_pending'])
            self.assertTrue(agent.registry().current()['backup_last_success'])
            calls.clear()
            def fail_snapshot(*args,**kwargs):
                if args[:3]==('btrfs','subvolume','snapshot'):raise ValueError('disk full')
                return command(*args,**kwargs)
            with patch.object(agent,'run',side_effect=fail_snapshot):
                with self.assertRaisesRegex(ValueError,'disk full'):agent.snapshot_create(item)
            self.assertEqual(calls[-1][-1],'save-on');self.assertFalse(agent.registry().current()['backup_resume_pending'])
            calls.clear()
            def fail_flush(*args,**kwargs):
                if args[-1]=='save-all flush':return 'Unknown command'
                return command(*args,**kwargs)
            with patch.object(agent,'run',side_effect=fail_flush):
                with self.assertRaises(ValueError):agent.snapshot_create(item)
            self.assertFalse(any(a[:3]==('btrfs','subvolume','snapshot') for a in calls));self.assertEqual(calls[-1][-1],'save-on')

    @patch.object(agent,'snapshot_create')
    def test_daily_backup_runs_without_browser_and_retries(self,create):
        from datetime import datetime,timezone
        agent.ensure_profiles();item=agent.registry().current();agent.registry().update(backup_daily_at='03:00')
        agent.backup_tick(datetime(2026,10,17,2,0,tzinfo=timezone.utc));create.assert_not_called()
        agent.backup_tick(datetime(2026,10,17,3,5,tzinfo=timezone.utc));self.assertEqual(create.call_count,1)
        agent.backup_tick(datetime(2026,10,17,15,0,tzinfo=timezone.utc));self.assertEqual(create.call_count,1)
        create.side_effect=ValueError('backup failed')
        agent.backup_tick(datetime(2026,10,18,3,5,tzinfo=timezone.utc));self.assertEqual(create.call_count,2)
        self.assertIn('backup failed',agent.registry().current()['backup_error'])
        agent.backup_tick(datetime(2026,10,18,3,20,tzinfo=timezone.utc));self.assertEqual(create.call_count,2)
        create.side_effect=None
        agent.backup_tick(datetime(2026,10,18,4,10,tzinfo=timezone.utc));self.assertEqual(create.call_count,3)
        self.assertEqual(agent.registry().current()['backup_daily_done'],'2026-10-18')

    @patch.object(agent,'snapshot_create')
    def test_backup_before_modpack_update(self,create):
        agent.ensure_profiles();pack={'project_id':'Pack333','version_id':'Version1','title':'Pack','game_version':'1.18.2','loader':'FORGE'}
        agent.registry().update(modpack=pack,backup_before_update=True)
        updated=dict(pack,version_id='Version2');agent.backup_before_pack(updated)
        self.assertEqual(create.call_args.args[1],'_vor-modpack-update')
        self.assertEqual(create.call_args.args[0]['modpack'],pack)
        create.side_effect=ValueError('backup failed')
        with self.assertRaisesRegex(ValueError,'backup failed'):agent.save_pack_profile(updated)
        self.assertEqual(len(agent.registry().read()['items']),1)

    @patch.object(agent,'snapshot_context')
    @patch.object(agent,'snapshot_list',return_value=[])
    @patch.object(agent,'running',return_value=True)
    def test_backup_schedule_settings(self,_,__,___):
        agent.ensure_profiles();item=agent.registry().current();payload={'id':item['id'],'daily_at':'03:15','before_update':True,'interval_hours':2,'announce_chat':True,'chat_options':{'start_enabled':False,'end_enabled':True,'start_text':'Beginnt','end_text':'Fertig!'}}
        self.assertEqual(self.call('snapshots/schedule','POST',json.dumps(payload).encode())[0],200)
        data=self.call('snapshots?id='+item['id'])[1]
        self.assertEqual(data['daily_at'],'03:15');self.assertEqual(data['interval_hours'],2);self.assertTrue(data['before_update']);self.assertTrue(data['running']);self.assertTrue(data['announce_chat']);self.assertEqual(data['chat_options'],payload['chat_options'])
        payload['announce_chat']='yes';self.assertEqual(self.call('snapshots/schedule','POST',json.dumps(payload).encode())[0],400);payload['announce_chat']=True
        payload['daily_at']='24:99';self.assertEqual(self.call('snapshots/schedule','POST',json.dumps(payload).encode())[0],400)

    @patch.object(agent,'snapshot_stopped')
    @patch.object(agent,'running',return_value=True)
    def test_backup_recovers_failed_save_on(self,_,__):
        agent.ensure_profiles();item=agent.registry().current()
        def command(*args,**kwargs):
            if args[-1]=='save-off':return 'Automatic saving is now disabled'
            if args[-1]=='save-all flush':return 'Saved the game'
            if args[-1]=='save-on':raise ValueError('RCON unavailable')
            return ''
        with patch.object(agent,'snapshot_context',return_value=agent.ROOT/'data'),patch.object(agent,'run',side_effect=command):
            with self.assertRaises(ValueError):agent.snapshot_create(item)
        self.assertTrue(agent.registry().current()['backup_resume_pending'])
        with patch.object(agent,'run',return_value='Automatic saving is now enabled'):
            agent.backup_tick()
        self.assertFalse(agent.registry().current()['backup_resume_pending'])

    @patch.object(agent,'running',return_value=True)
    @patch.object(agent,'inspect_container')
    def test_runtime_interval_uses_process_start_and_last_backup(self,inspect,_):
        from datetime import datetime,timezone,timedelta
        start=datetime(2026,10,17,0,0,tzinfo=timezone.utc)
        inspect.return_value={'State':{'Running':True,'StartedAt':start.isoformat()}}
        agent.ensure_profiles();agent.registry().update(backup_interval_hours=3)
        clock=[start+timedelta(hours=2,minutes=59)]
        def created(item):agent.update_profile_fields(item['id'],backup_last_success=clock[0].timestamp())
        with patch.object(agent,'snapshot_create',side_effect=created) as create:
            agent.backup_tick(clock[0]);create.assert_not_called()
            clock[0]=start+timedelta(hours=3);agent.backup_tick(clock[0]);self.assertEqual(create.call_count,1)
            current=agent.registry().current();info=agent.backup_info(current,now=clock[0],is_running=True)
            self.assertEqual(info['backup_last'],clock[0].timestamp());self.assertEqual(info['backup_next'],(start+timedelta(hours=6)).timestamp())
            clock[0]=start+timedelta(hours=5);agent.backup_tick(clock[0]);self.assertEqual(create.call_count,1)
            inspect.return_value={'State':{'Running':True,'StartedAt':clock[0].isoformat()}}
            self.assertEqual(agent.runtime_backup_due(agent.registry().current()),(start+timedelta(hours=8)).timestamp())
            with patch.object(agent,'running',return_value=False):
                agent.backup_tick(start+timedelta(hours=10));self.assertEqual(create.call_count,1)
                self.assertEqual(agent.backup_info(agent.registry().current(),is_running=False)['backup_next_reason'],'stopped')

    @patch.object(agent.urllib.request,'build_opener')
    def test_latest_minecraft_release_is_fetched_and_cached(self,opener):
        agent.LATEST_RELEASE_CACHE.clear()
        opener.return_value.open.return_value.__enter__.return_value.read.return_value=json.dumps({'latest':{'release':'26.3','snapshot':'26.4-snapshot-1'},'versions':[{'id':'26.3','type':'release'}]}).encode()
        try:
            self.assertEqual(self.call('minecraft/latest')[1]['version'],'26.3')
            self.assertEqual(agent.latest_minecraft_release(),'26.3');self.assertEqual(opener.return_value.open.call_count,1)
            request=opener.return_value.open.call_args.args[0];self.assertEqual(request.full_url,'https://piston-meta.mojang.com/mc/game/version_manifest_v2.json')
            agent.LATEST_RELEASE_CACHE.clear()
            opener.return_value.open.return_value.__enter__.return_value.read.return_value=b'{"latest":{"release":"snapshot"},"versions":[]}'
            with self.assertRaises(ValueError):agent.latest_minecraft_release()
        finally:agent.LATEST_RELEASE_CACHE.clear()

    @patch.object(agent,'running',return_value=False)
    def test_persistent_cookie_login_csrf_and_logout(self,_):
        code,data,headers=self.call('auth/login','POST');self.assertEqual(code,200,data)
        cookie=headers['Set-Cookie'];self.assertIn('HttpOnly',cookie);self.assertIn('SameSite=Strict',cookie);self.assertIn('Secure',cookie);self.assertIn('Max-Age=2592000',cookie)
        value=cookie.split(';')[0]
        def session_call(path,method='GET',csrf=True):
            headers={'Cookie':value,'Origin':agent.ORIGIN}
            if csrf:headers['X-BlockDeck-Request']='1'
            req=urllib.request.Request(self.url+'/api/'+path,method=method,headers=headers)
            try:
                with urllib.request.urlopen(req) as response:return response.status,json.load(response),response.headers
            except urllib.error.HTTPError as error:return error.code,json.load(error),error.headers
        self.assertEqual(session_call('status')[0],200)
        self.assertEqual(session_call('auth/logout','POST',csrf=False)[0],403)
        key=(agent.ROOT/'token').read_text()
        try:
            (agent.ROOT/'token').write_text('different-key');self.assertEqual(session_call('status')[0],401)
        finally:(agent.ROOT/'token').write_text(key)
        self.assertEqual(session_call('status')[0],200)
        code,data,headers=session_call('auth/logout','POST');self.assertEqual(code,200,data);self.assertIn('Max-Age=0',headers['Set-Cookie'])
        self.assertEqual(session_call('status')[0],401)

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'snapshot_stopped')
    @patch.object(agent,'start')
    @patch.object(agent,'modrinth')
    def test_modpack_update_requires_backup_and_keeps_profile_world(self,remote,start,_,__):
        import shutil
        agent.ensure_profiles()
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve();folder=base/'pack';folder.mkdir();(folder/'world-marker').write_text('world')
            pack={'project_id':'UpdatePack','version_id':'OldVersion','title':'Pack','version_name':'Old','game_version':'1.18.2','loader':'FORGE'}
            item=agent.registry().add('My name',dict(agent.DEFAULT,memory='4'),pack,folder)
            raw={'project_id':'UpdatePack','id':'NewVersion','name':'New','game_versions':['1.20.1'],'loaders':['fabric'],'version_type':'release','files':[{'filename':'pack.mrpack'}]};remote.return_value=raw
            payload={'id':item['id'],'current_version':'OldVersion','version_id':'NewVersion','confirm':True}
            snapshot=base/'old-backup'
            def backup(profile,suffix):
                self.assertEqual(suffix,'_vor-modpack-update');shutil.copytree(folder,snapshot);return {'name':'pack_1710_120000_vor-modpack-update'}
            with patch.object(agent,'INSTANCES',base),patch.object(agent.os.path,'ismount',return_value=True),patch.object(agent,'snapshot_context',return_value=folder):
                with patch.object(agent,'snapshot_create',side_effect=ValueError('backup failed')):
                    self.assertEqual(self.call('modpacks/update','POST',json.dumps(payload).encode())[0],400)
                self.assertEqual(agent.registry().current()['modpack']['version_id'],'OldVersion');start.assert_not_called()
                with patch.object(agent,'snapshot_create',side_effect=backup):
                    code,data,_=self.call('modpacks/update','POST',json.dumps(payload).encode());self.assertEqual(code,200,data)
                start.assert_called_once();updated=agent.registry().current();self.assertEqual(updated['id'],item['id']);self.assertEqual(updated['name'],'My name');self.assertEqual(updated['folder'],str(folder))
                self.assertEqual(updated['settings']['memory'],'4');self.assertEqual(updated['modpack']['version_id'],'NewVersion');self.assertEqual((folder/'world-marker').read_text(),'world')
                self.assertEqual(agent.instance_pack_record(snapshot)['version_id'],'OldVersion');self.assertEqual(agent.instance_settings(snapshot)['version'],'1.18.2')
                self.assertEqual(agent.instance_pack_record(folder)['version_id'],'NewVersion')
                self.assertEqual(self.call('modpacks/update','POST',json.dumps(payload).encode())[0],400)

    @patch.object(agent,'modrinth')
    def test_modpack_update_preview_filters_newer_releases(self,remote):
        pack={'project_id':'PreviewPack','version_id':'Installed','title':'Pack','version_name':'Installed'}
        def version(id,date,type='release'):
            return {'id':id,'project_id':'PreviewPack','name':id,'date_published':date,'version_type':type,'game_versions':['1.20.1'],'loaders':['fabric'],'files':[{'filename':'pack.mrpack'}]}
        remote.side_effect=[version('Installed','2026-01-01'),[version('Older','2025-01-01'),version('Newer','2026-02-01'),version('Beta','2026-03-01','beta')]]
        self.assertEqual([p['id'] for p in agent.modpack_updates({'modpack':pack})['versions']],['Newer'])

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent.shutil,'which',return_value='/usr/bin/tool')
    @patch.object(agent.os.path,'ismount',return_value=True)
    def test_restore_pre_update_backup_restores_pack_version(self,_,__,___):
        import shutil
        agent.ensure_profiles()
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve();instances=base/'minecraft';snapshots=base/'snapshots';instances.mkdir();snapshots.mkdir();folder=instances/'pack';folder.mkdir()
            new={'project_id':'RestorePack','version_id':'NewVersion','title':'Pack','version_name':'New','game_version':'1.20.1','loader':'FABRIC'}
            old=dict(new,version_id='OldVersion',version_name='Old',game_version='1.18.2',loader='FORGE')
            item=agent.registry().add('Pack',dict(agent.DEFAULT,version='1.20.1'),new,folder)
            source=snapshots/'pack_1710_120000_vor-modpack-update';source.mkdir();agent.instance_pack_record(source,old);agent.instance_settings(source,dict(agent.DEFAULT,version='1.18.2',loader='FORGE'))
            def command(*args,**kwargs):
                if args[0]=='findmnt':return 'btrfs' if args[3]=='FSTYPE' else 'uuid-1'
                if args[:3]==('docker','ps','-q'):return ''
                if args[:3] in [('btrfs','subvolume','show'),('btrfs','subvolume','list')]:return ''
                if args[:3]==('btrfs','subvolume','snapshot'):shutil.copytree(args[-2],args[-1]);return ''
                raise AssertionError(args)
            with patch.object(agent,'INSTANCES',instances),patch.object(agent,'SNAPSHOTS',snapshots),patch.object(agent,'run',side_effect=command):
                code,result,_=self.call('snapshots/restore','POST',json.dumps({'id':item['id'],'name':source.name,'confirm':True}).encode());self.assertEqual(code,200,result)
                self.assertEqual(agent.registry().current()['modpack']['version_id'],'OldVersion');self.assertEqual(agent.settings()['version'],'1.18.2');self.assertEqual(agent.modpack()['loader'],'FORGE')

    @patch.object(agent,'curseforge')
    def test_curseforge_update_preview(self,remote):
        pack={'source':'curseforge','project_id':'123','version_id':'456','title':'Pack','version_name':'Old'}
        base={'modId':123,'isAvailable':True,'isServerPack':False,'serverPackFileId':999,'gameVersions':['1.20.1','Forge'],'releaseType':1}
        remote.side_effect=[dict(base,id=456,fileDate='2026-01-01'),[dict(base,id=457,fileDate='2026-02-01'),dict(base,id=455,fileDate='2025-01-01')]]
        self.assertEqual([v['id'] for v in agent.modpack_updates({'modpack':pack})['versions']],['457'])

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'check_start')
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    def test_pack_update_start_forces_sync_and_clears_pending(self,docker,run,_,__):
        docker.return_value.returncode=1;agent.ensure_profiles()
        agent.registry().update(modpack={'project_id':'ForcePack','version_id':'ForceVersion','title':'Pack','version_name':'v1','game_version':'1.20.1','loader':'FABRIC'},pack_update_pending=True)
        agent.start();args=run.call_args.args
        self.assertIn('MODRINTH_FORCE_SYNCHRONIZE=true',args)
        self.assertIn('MODRINTH_OVERRIDES_EXCLUSIONS=.blockdeck/pack-profile.json',args)
        self.assertFalse(agent.registry().current()['pack_update_pending'])

    def test_forge_requires_installed_artifacts(self):
        with tempfile.TemporaryDirectory(dir='.') as temp:
            folder=pathlib.Path(temp)
            (folder/'forge-1.18.2-40.2.0-installer.jar').write_bytes(b'installer')
            (folder/'run.sh').write_text('# java -jar forge-1.18.2-40.2.0.jar\njava @libraries/net/minecraftforge/forge/1.18.2-40.2.0/unix_args.txt')
            library=folder/'libraries/net/minecraftforge/forge/1.18.2-40.2.0';library.mkdir(parents=True)
            self.assertEqual(agent.detect_instance(folder)['settings'],{})
            (library/'unix_args.txt').write_text('forge server arguments')
            self.assertEqual(agent.detect_instance(folder)['settings']['loader'],'FORGE')
            (library/'unix_args.txt').unlink()
            (folder/'neoforge-1.21.1-21.1.1.jar').write_bytes(b'neo')
            self.assertEqual(agent.detect_instance(folder)['settings'],{})

    def test_rename_profile_keeps_folder_settings_and_motd(self):
        agent.ensure_profiles();before=agent.registry().current()
        payload={'id':before['id'],'name':'  Mein Abenteuer  '}
        self.assertEqual(self.call('profiles/rename','POST',json.dumps(payload).encode())[0],200)
        after=agent.registry().current();self.assertEqual(after['name'],'Mein Abenteuer')
        self.assertEqual(after['folder'],before['folder']);self.assertEqual(after['settings'],before['settings'])
        for name in ['', 'a'*81, 'bad\nname']:
            payload['name']=name;self.assertEqual(self.call('profiles/rename','POST',json.dumps(payload).encode())[0],400)

    def test_detect_start_files_without_execution(self):
        with tempfile.TemporaryDirectory(dir='.') as temp:
            folder=pathlib.Path(temp)
            (folder/'forge-1.18.2-40.2.0.jar').write_bytes(b'test artifact')
            (folder/'run.sh').write_text('java @libraries/net/minecraftforge/forge/1.18.2-40.2.0/unix_args.txt; touch SHOULD_NOT_EXIST')
            detected=agent.detect_instance(folder)
            self.assertEqual(detected['settings'],{'loader':'FORGE','version':'1.18.2','loader_version':'40.2.0'})
            self.assertFalse((folder/'SHOULD_NOT_EXIST').exists())
            (folder/'forge-1.18.2-40.2.0.jar').unlink()
            (folder/'run.sh').write_text('java -jar fabric-server-mc.1.20.1-loader.0.15.0-launcher.1.0.jar')
            self.assertEqual(agent.detect_instance(folder)['settings'],{'loader':'FABRIC','version':'1.20.1','loader_version':'0.15.0'})
            (folder/'forge-1.18.2-40.2.0.jar').write_bytes(b'test artifact')
            (folder/'forge-1.19.2-43.0.0.jar').write_bytes(b'test artifact')
            (folder/'run.sh').write_text('forge-1.18.2-40.2.0.jar forge-1.19.2-43.0.0.jar')
            self.assertEqual(agent.detect_instance(folder)['settings'],{})
            desired=dict(agent.DEFAULT,memory='4')
            agent.instance_settings(folder,desired)
            self.assertEqual(agent.detect_instance(folder)['settings'],desired)

    @patch.object(agent,'inspect_container',return_value=None)
    @patch.object(agent,'running',return_value=False)
    def test_delete_profile_keeps_world_and_last_profile(self,_,inspect):
        agent.ensure_profiles();first=agent.registry().current()['id']
        folder=agent.ROOT/'packs'/'delete-test';folder.mkdir(parents=True,exist_ok=True)
        (folder/'world-marker').write_text('keep')
        second=agent.registry().add('Duplicate',dict(agent.DEFAULT),None,folder)['id']
        payload=json.dumps({'id':second,'confirm':True}).encode()
        with patch.object(agent,'inspect_container',return_value={'State':{'Running':True}}):
            self.assertEqual(self.call('profiles/delete','POST',payload)[0],400)
        self.assertEqual(self.call('profiles/delete','POST',payload)[0],200)
        self.assertTrue((folder/'world-marker').exists())
        self.assertEqual(agent.registry().current()['id'],first)
        self.assertEqual(self.call('profiles/delete','POST',json.dumps({'id':first,'confirm':True}).encode())[0],400)

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent.shutil,'which',return_value='/usr/bin/tool')
    @patch.object(agent.os.path,'ismount',return_value=True)
    def test_new_modpacks_get_btrfs_profiles_and_reuse(self,_,__,___):
        agent.ensure_profiles();original=agent.registry().current()['id']
        with tempfile.TemporaryDirectory(dir='.') as temp:
            base=pathlib.Path(temp).resolve()
            def command(*args,**kwargs):
                if args[0]=='findmnt':return 'btrfs'
                if args[:3]==('btrfs','subvolume','create'):pathlib.Path(args[3]).mkdir();return 'created'
                raise AssertionError(args)
            with patch.object(agent,'INSTANCES',base),patch.object(agent,'run',side_effect=command) as run:
                packs=[{'project_id':'NewPack123','version_id':'NewVers123','title':'My Pack!','version_name':'v1','game_version':'1.18.2','loader':'FORGE'}, {'source':'curseforge','slug':'new-cf','project_id':'98765','version_id':'43210','title':'My Pack!','version_name':'v2','game_version':'1.20.1','loader':'FABRIC'}]
                folders=[]
                for pack in packs:
                    agent.save_pack_profile(pack);folder=agent.data_dir();folders.append(folder)
                    self.assertEqual(folder.parent,base);self.assertTrue(folder.is_dir())
                    self.assertEqual(agent.registry().current()['modpack'],pack)
                    self.assertEqual(agent.instance_settings(folder)['version'],pack['game_version'])
                    self.assertFalse((agent.ROOT/'packs'/pack['project_id']/pack['version_id']).exists())
                    calls=run.call_count;agent.save_pack_profile(pack);self.assertEqual(run.call_count,calls)
                self.assertNotEqual(folders[0],folders[1]);self.assertEqual(len(agent.registry().read()['items']),3)
                agent.activate_profile(original);self.assertEqual(agent.data_dir(),agent.ROOT/'data')
                with patch.object(agent,'run',return_value='ext4'):
                    with self.assertRaisesRegex(ValueError,'Btrfs'):agent.save_pack_profile(dict(packs[0],version_id='OtherVersion'))
                self.assertEqual(len(agent.registry().read()['items']),3)

    @patch.object(agent,'running',return_value=False)
    def test_pack_install_keeps_previous_profiles(self,_):
        agent.ensure_profiles();original=agent.registry().current()['id']
        for project,version in [('Pack1111','Vers1111'),('Pack2222','Vers2222')]:
            (agent.ROOT/'packs'/project/version).mkdir(parents=True,exist_ok=True)
            agent.save_pack_profile({'project_id':project,'version_id':version,'title':project,'version_name':'v1','game_version':'1.18.2','loader':'FORGE'})
        self.assertEqual(len(agent.registry().read()['items']),3)
        agent.activate_profile(original);self.assertIsNone(agent.modpack())
        agent.save_pack_profile({'project_id':'Pack1111','version_id':'Vers1111','title':'Pack1111','version_name':'v1','game_version':'1.18.2','loader':'FORGE'})
        self.assertEqual(len(agent.registry().read()['items']),3);self.assertEqual(agent.modpack()['project_id'],'Pack1111')
    def test_parallel_ram_and_world_guards(self):
        import profiles
        first={'id':'first','container':'first','port':25565,'folder':str(agent.ROOT/'a'),'settings':{'memory':'4'}}
        second={'id':'second','container':'second','port':25566,'folder':str(agent.ROOT/'b'),'settings':{'memory':'4'}}
        running={'State':{'Running':True},'HostConfig':{'Memory':6*1024**3},'Mounts':[]}
        result=profiles.check_start([first,second],second,second['folder'],capacity=12,inspect=lambda n:running)
        self.assertEqual(result['used_gb']+result['requested_gb'],12)
        first['settings']['memory']='6';running['HostConfig']['Memory']=8*1024**3
        with self.assertRaisesRegex(ValueError,'RAM'):profiles.check_start([first,second],second,second['folder'],capacity=12,inspect=lambda n:running)
        running['HostConfig']['Memory']=6*1024**3;first['folder']=second['folder']
        with self.assertRaisesRegex(ValueError,'Weltordner'):profiles.check_start([first,second],second,second['folder'],capacity=12,inspect=lambda n:running)
        first['folder']=str(agent.ROOT/'a');running['Mounts']=[{'Destination':'/data','Source':second['folder']}]
        with self.assertRaisesRegex(ValueError,'Weltordner'):profiles.check_start([first,second],second,second['folder'],capacity=12,inspect=lambda n:running)
    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    def test_exact_loader_versions_and_paper_start(self,docker,run,_):
        docker.return_value.returncode=1
        for loader,version,key in [('FORGE','40.2.21','FORGE_VERSION'),('FABRIC','0.15.11','FABRIC_LOADER_VERSION'),('PAPER','','')]:
            d=dict(agent.DEFAULT,loader=loader,loader_version=version)
            agent.atomic_json('settings.json',agent.validate(d));agent.start();args=run.call_args.args
            self.assertIn('TYPE='+loader,args)
            if key:self.assertIn(key+'='+version,args)
            else:self.assertFalse(any(x.startswith(('FORGE_VERSION=','FABRIC_LOADER_VERSION=')) for x in args))
        with self.assertRaises(ValueError):agent.validate(dict(agent.DEFAULT,loader_version='bad;command'))

    def test_internal_port_reads_properties_without_changes(self):
        with tempfile.TemporaryDirectory(dir='.') as temp:
            folder=pathlib.Path(temp);path=folder/'server.properties'
            self.assertEqual(agent.internal_game_port(folder),25565)
            for raw,expected in [(b'# server-port=1\nserver-port=24444\n',24444),(b'! comment\r\nserver-port : 25570\r\n',25570),(b'server-port=25580\nserver-port 25581\n',25581),(b'motd=Hello\n',25565)]:
                path.write_bytes(raw);self.assertEqual(agent.internal_game_port(folder),expected);self.assertEqual(path.read_bytes(),raw)
            for value in ['0','65536','oops','25565 #comment','']:
                path.write_text('server-port='+value)
                with self.assertRaises(ValueError):agent.internal_game_port(folder)

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    def test_start_preserves_internal_port(self,docker,run,_):
        docker.return_value.returncode=1;path=agent.ROOT/'data/server.properties'
        raw=b'# custom port\nserver-port=24444\nmotd=My world\n'
        try:
            path.write_bytes(raw);agent.start();args=run.call_args.args
            self.assertIn('25565:24444',args);self.assertIn('SERVER_PORT=24444',args)
            self.assertNotIn('SERVER_PORT=25565',args);self.assertFalse(any(a.startswith('MOTD=') for a in args));self.assertEqual(path.read_bytes(),raw)
        finally:path.unlink(missing_ok=True)

    @patch.object(agent,'running',return_value=True)
    @patch.object(agent,'run')
    def test_container_metrics(self,run,_):
        run.return_value=json.dumps({'CPUPerc':'145.20%','MemPerc':'25.00%','MemUsage':'1.5GiB / 6GiB'})
        code,data,_=self.call('metrics');self.assertEqual(code,200,data)
        self.assertEqual(data['cpu_percent'],145.2);self.assertEqual(data['memory_usage'],'1.5GiB / 6GiB')
        self.assertEqual(data['memory_bytes'],1.5*1024**3);self.assertEqual(data['memory_limit_bytes'],6*1024**3);self.assertGreater(data['sampled_at'],0)
        self.assertEqual(run.call_args.args[-1],agent.container_name())
        run.return_value='not-json';self.assertEqual(self.call('metrics')[0],400)
        self.assertEqual(self.call('metrics',token='bad')[0],401)
        with patch.object(agent,'running',return_value=False):
            self.assertEqual(self.call('metrics')[1]['memory_usage'],'0 B')

    @patch.object(agent,'run')
    def test_ports_follow_running_servers(self,run):
        run.return_value=''
        self.assertEqual(agent.next_game_port(),25565)
        run.return_value='0.0.0.0:25565->25565/tcp, [::]:25565->25565/tcp'
        self.assertEqual(agent.next_game_port(),25566)
        run.return_value='0.0.0.0:25565->25565/tcp\n0.0.0.0:25566->25565/tcp'
        self.assertEqual(agent.next_game_port(),25567)
        run.return_value='0.0.0.0:25566->25565/tcp'
        self.assertEqual(agent.next_game_port(),25565)
        run.return_value='0.0.0.0:25565-25567->25565-25567/tcp'
        self.assertEqual(agent.next_game_port(),25568)

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'check_start')
    @patch.object(agent,'run',return_value='container-id')
    @patch.object(agent.subprocess,'run')
    def test_new_profile_start_uses_own_container_and_port(self,docker,run,budget,_):
        docker.return_value.returncode=1;agent.ensure_profiles()
        folder=agent.ROOT/'packs/custom-test';folder.mkdir(parents=True,exist_ok=True)
        item=agent.registry().add('Fabric custom',dict(agent.DEFAULT,memory='4'),None,folder,25566)
        agent.start();args=run.call_args.args
        self.assertIn('blockdeck-'+item['id'],args);self.assertIn('25565:25565',args);self.assertIn(str(folder)+':/data',args);self.assertIn('MEMORY=4G',args);budget.assert_called_once()
    def test_manifest_loader_and_memory(self):
        with tempfile.TemporaryDirectory(dir=agent.ROOT) as temp:
            folder=pathlib.Path(temp)
            agent.instance_settings(folder,dict(agent.DEFAULT,loader='FORGE'))
            (folder/'modrinth.index.json').write_text(json.dumps({'game':'minecraft','versionId':'author-version-not-api-id','dependencies':{'minecraft':'1.20.1','fabric-loader':'0.16.10'}}))
            found=agent.detect_instance(folder)['settings']
            self.assertEqual((found['loader'],found['version'],found['loader_version']),('FABRIC','1.20.1','0.16.10'))
            self.assertIsNone(agent.instance_pack_record(folder))
            (folder/'manifest.json').write_text(json.dumps({'manifestType':'minecraftModpack','minecraft':{'version':'1.20.1','recommendedRam':5120,'modLoaders':[{'id':'forge-47.3.0','primary':True}]}}))
            pack={};values=agent.apply_pack_memory(pack,agent.DEFAULT,agent.memory_recommendation(folder))
            self.assertEqual(values['memory'],'5');self.assertIn('Launcher',pack['memory_source'])
            (folder/'user_jvm_args.txt').write_text('# -Xmx10G\n-Xmx7G\n')
            self.assertEqual(agent.memory_recommendation(folder)['mb'],7168)
            self.assertEqual(agent.apply_pack_memory({},agent.DEFAULT,agent.memory_recommendation(folder))['memory'],'7')
            pack={};self.assertEqual(agent.apply_pack_memory(pack,agent.DEFAULT,{'mb':16384,'source':'Pack'})['memory'],'6')
            self.assertFalse(pack['memory_applied'])
            (folder/'modrinth.index.json').unlink()
            self.assertEqual(agent.manifest_settings(folder)['loader_version'],'47.3.0')

    def test_archive_memory_and_trusted_download_only(self):
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,'w') as output:output.writestr('server-overrides/user_jvm_args.txt','-Xmx5120M\n')
        self.assertEqual(agent.archive_memory(archive.getvalue(),'modrinth')['mb'],5120)
        with patch.object(agent.urllib.request,'build_opener') as opener:
            self.assertIsNone(agent.remote_memory({'files':[{'filename':'x.mrpack','url':'https://example.com/file','size':20}]},'modrinth'))
            opener.assert_not_called()

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'start')
    def test_link_imported_pack_without_installing(self,start,_):
        agent.ensure_profiles();item=agent.registry().current();folder=agent.ROOT/'data'
        (folder/'modrinth.index.json').write_text(json.dumps({'game':'minecraft','dependencies':{'minecraft':'1.20.1','fabric-loader':'0.16.10'}}))
        (folder/'user_jvm_args.txt').write_text('-Xmx5G\n')
        version={'id':'Version1','project_id':'Project1','name':'Pack v1','version_number':'v1','loaders':['fabric'],'game_versions':['1.20.1'],'files':[{'filename':'pack.mrpack'}]}
        def api(path):return {'id':'Project1','title':'Test pack','project_type':'modpack','server_side':'required'} if path.startswith('project/') and not path.endswith('/version') else [version]
        request={'id':item['id'],'source':'modrinth','project':'https://modrinth.com/modpack/test-pack'}
        try:
            with patch.object(agent,'modrinth',side_effect=api):
                preview=agent.link_pack(request);self.assertEqual(preview['versions'][0]['id'],'Version1')
                self.assertIsNone(agent.registry().current().get('modpack'))
                result=agent.link_pack(dict(request,apply=True,confirm=True,version_id='Version1'))
                self.assertIn('nichts installiert',result['message']);start.assert_not_called()
                current=agent.registry().current();self.assertEqual(current['folder'],item['folder']);self.assertEqual(current['name'],item['name'])
                self.assertEqual(current['settings']['memory'],'5');self.assertEqual(agent.instance_pack_record(folder)['version_id'],'Version1')
                self.assertEqual(agent.instance_settings(folder)['loader_version'],'0.16.10')
                with self.assertRaises(ValueError):agent.link_pack(dict(request,apply=True,confirm=True,version_id='Wrong'))
        finally:
            for path in [folder/'modrinth.index.json',folder/'user_jvm_args.txt',folder/'blockdeck-instance.json',folder/'.blockdeck/pack-profile.json']:path.unlink(missing_ok=True)

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'backup_info',return_value={})
    def test_modpack_update_config_override(self,*_):
        agent.ensure_profiles();item=agent.registry().current();folder=agent.ROOT/'data';path=folder/'blockdeck-instance.json'
        manifest=folder/'modrinth.index.json'
        try:
            self.assertEqual(agent.pack_update_policy(folder),'auto')
            self.assertFalse(agent.profiles_list()['profiles'][0]['pack_updates_enabled'])
            path.write_text(json.dumps({'schema':1,'settings':agent.DEFAULT,'modpack_updates':True}))
            self.assertTrue(agent.profiles_list()['profiles'][0]['pack_updates_enabled'])
            agent.instance_settings(folder,dict(agent.DEFAULT,memory='5'))
            self.assertIs(json.loads(path.read_text())['modpack_updates'],True)
            self.assertEqual(agent.instance_settings(folder)['memory'],'5')
            manifest.write_text(json.dumps({'game':'minecraft','dependencies':{'minecraft':'1.20.1','fabric-loader':'0.16.10'}}))
            document=json.loads(path.read_text());document['modpack_updates']=False;path.write_text(json.dumps(document))
            self.assertFalse(agent.profiles_list()['profiles'][0]['pack_updates_enabled'])
            with self.assertRaisesRegex(ValueError,'deaktiviert'):agent.link_pack({'id':item['id'],'source':'modrinth','project':'Project1'})
            with self.assertRaisesRegex(ValueError,'deaktiviert'):agent.update_modpack(item,{})
            document['modpack_updates']='auto';path.write_text(json.dumps(document))
            self.assertTrue(agent.profiles_list()['profiles'][0]['pack_updates_enabled'])
            document['modpack_updates']='true';path.write_text(json.dumps(document))
            self.assertIn('modpack_updates',agent.profiles_list()['profiles'][0]['pack_updates_error'])
        finally:path.unlink(missing_ok=True);manifest.unlink(missing_ok=True)

    @patch.object(agent,'running',return_value=False)
    @patch.object(agent,'start')
    def test_link_modpack_without_manifest(self,start,_):
        agent.ensure_profiles();item=agent.registry().current();folder=agent.ROOT/'data';path=folder/'blockdeck-instance.json'
        path.write_text(json.dumps({'schema':1,'settings':agent.DEFAULT,'modpack_updates':True}))
        version={'id':'Version1','project_id':'Project1','name':'v1','loaders':['fabric'],'game_versions':['1.20.1'],'files':[{'filename':'pack.mrpack'}]}
        project={'id':'Project1','title':'Pack','project_type':'modpack','server_side':'required'}
        request={'id':item['id'],'source':'modrinth','project':'Project1'}
        try:
            with patch.object(agent,'modrinth',side_effect=lambda path:[version] if path.endswith('/version') else project):
                self.assertEqual(agent.link_pack(request)['versions'][0]['id'],'Version1')
                agent.link_pack(dict(request,apply=True,confirm=True,version_id='Version1'))
            self.assertEqual(agent.registry().current()['modpack']['version_id'],'Version1')
            self.assertIs(json.loads(path.read_text())['modpack_updates'],True)
            start.assert_not_called()
        finally:path.unlink(missing_ok=True);(folder/'.blockdeck/pack-profile.json').unlink(missing_ok=True)

    @patch.object(agent,'running',return_value=True)
    def test_players_online_and_world_history(self,_):
        with tempfile.TemporaryDirectory(dir=agent.ROOT) as temp:
            folder=pathlib.Path(temp);world=folder/'Friends/playerdata';world.mkdir(parents=True)
            alice='12345678-1234-1234-1234-123456789012';bob='22345678-1234-1234-1234-123456789012';unknown='32345678-1234-1234-1234-123456789012'
            for identifier in [alice,bob,unknown]:(world/(identifier+'.dat')).write_bytes(b'player')
            (folder/'server.properties').write_text('level-name=Friends\n')
            (folder/'usercache.json').write_text(json.dumps([{'uuid':alice,'name':'Alice'},{'uuid':bob,'name':'Bob'},{'uuid':'42345678-1234-1234-1234-123456789012','name':'NeverJoined'}]))
            with patch.object(agent,'data_dir',return_value=folder),patch.object(agent,'run',return_value='There are 1 of a max of 10 players online: Alice'):
                code,data,_headers=self.call('players');self.assertEqual(code,200)
                self.assertEqual(data['online'],['Alice']);self.assertEqual(len(data['history']),3)
                self.assertTrue(data['history'][0]['online']);self.assertEqual(data['world'],'Friends')
                self.assertNotIn('NeverJoined',[p['name'] for p in data['history']])
            with patch.object(agent,'data_dir',return_value=folder),patch.object(agent,'run',side_effect=ValueError('RCON not ready')):
                data=agent.server_players();self.assertIsNone(data['online']);self.assertEqual(len(data['history']),3)
            (folder/'server.properties').write_text('level-name=../../outside\n')
            with patch.object(agent,'data_dir',return_value=folder),patch.object(agent,'run',return_value='There are 0 of a max of 10 players online:'):
                with self.assertRaisesRegex(ValueError,'Weltpfad'):agent.server_players()

    @patch.object(agent,'running',return_value=False)
    def test_players_stopped_does_not_call_rcon(self,_):
        with tempfile.TemporaryDirectory(dir=agent.ROOT) as temp:
            with patch.object(agent,'data_dir',return_value=pathlib.Path(temp)),patch.object(agent,'run') as run:
                data=agent.server_players();self.assertEqual(data['online'],[]);self.assertEqual(data['history'],[]);run.assert_not_called()

    @patch.object(agent,'snapshot_stopped')
    def test_management_routes_auth_revision_and_profile_scope(self,_):
        agent.ensure_profiles();folder=agent.ROOT/'data';path=folder/'dashboard-test.json';path.write_text('{"ok":true}')
        try:
            self.assertEqual(self.call('manage/files',token='wrong')[0],401)
            code,data,_headers=self.call('manage/file?path=dashboard-test.json');self.assertEqual(code,200);self.assertEqual(data['text'],'{"ok":true}')
            request=dict(data,text='{"ok":false}')
            self.assertEqual(self.call('manage/file','POST',json.dumps(request).encode())[0],200)
            self.assertEqual(self.call('manage/file','POST',json.dumps(request).encode())[0],400)
            self.assertEqual(self.call('manage/files?path=..%2F')[0],400)
            req=urllib.request.Request(self.url+'/api/manage/files',headers={'Authorization':'Bearer test-only-key','Origin':agent.ORIGIN,'X-BlockDeck-Profile':'000000000000'})
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(req)
            self.assertEqual(error.exception.code,409)
        finally:
            path.unlink(missing_ok=True)
            backups=folder/'.blockdeck/file-backups'
            if backups.exists():
                for backup in backups.glob('*.bak'):backup.unlink()

    @patch.object(agent.mod_catalog.Catalog,'search',return_value={'hits':[]})
    def test_mod_catalog_api_auth_and_dispatch(self,search):
        payload=json.dumps({'source':'modrinth','q':'fabric api'}).encode()
        self.assertEqual(self.call('catalog/search','POST',payload,token='wrong')[0],401)
        self.assertEqual(self.call('catalog/search','POST',payload)[0],200)
        search.assert_called_once_with({'source':'modrinth','q':'fabric api'})

if __name__=='__main__':unittest.main()
