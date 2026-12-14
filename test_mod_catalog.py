import copy, hashlib, io, json, pathlib, unittest, zipfile
from unittest.mock import patch
from test_management import agent
import test_management as management_tests
import mod_catalog

def jar(identifier):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as archive:archive.writestr('fabric.mod.json',json.dumps({'schemaVersion':1,'id':identifier,'version':'1.0.0'}))
    return stream.getvalue()

class ModCatalogTest(unittest.TestCase):
    def setUp(self):
        management_tests.ManagementTest.setUp(self);mod_catalog.PLANS.clear();self.catalog=mod_catalog.Catalog(vars(agent));agent.registry().update(settings=dict(agent.DEFAULT,version='1.20.1'))
        self.payloads={'Root1234.jar':jar('example_root'),'Lib12345.jar':jar('example_lib')}
        self.versions={}
        for project,version in [('Root1234','RootVer1'),('Lib12345','LibVer01')]:
            data=self.payloads[project+'.jar'];self.versions[project]={'id':version,'project_id':project,'name':project+' v1','version_type':'release','date_published':'2026-01-01','game_versions':['1.20.1'],'loaders':['fabric'],'files':[{'primary':True,'filename':project+'.jar','url':'https://cdn.modrinth.com/data/'+project+'.jar','size':len(data),'hashes':{'sha512':hashlib.sha512(data).hexdigest()}}],'dependencies':[]}
        self.versions['Root1234']['dependencies']=[{'dependency_type':'required','project_id':'Lib12345','version_id':'LibVer01'},{'dependency_type':'optional','project_id':'Ignored1'}]
        self.api_patch=patch.object(agent,'modrinth',side_effect=self.api);self.api_patch.start()
    def tearDown(self):self.api_patch.stop();mod_catalog.PLANS.clear();management_tests.ManagementTest.tearDown(self)
    def api(self,path,params=None):
        if path=='search':return {'hits':[{'project_id':'Root1234','title':'Root','description':'test'}]}
        if path.startswith('project/'):
            project=path.split('/')[1]
            if path.endswith('/version'):return [copy.deepcopy(self.versions[project])]
            return {'id':project,'title':project,'project_type':'mod','server_side':'required'}
        if path.startswith('version/'):return copy.deepcopy(next(v for v in self.versions.values() if v['id']==path.split('/')[1]))
        raise AssertionError(path)
    def plan(self):return self.catalog.plan({'source':'modrinth','project_id':'Root1234'})
    def fetch(self,file,source,path):path.write_bytes(self.payloads[file['filename']])
    def test_required_dependencies_preview_and_install(self):
        plan=self.plan();self.assertEqual(len(plan['files']),2);self.assertEqual({f['project_id'] for f in plan['files']},{'Root1234','Lib12345'})
        with patch.object(self.catalog,'fetch_file',side_effect=self.fetch):result=self.catalog.install({'token':plan['token'],'confirm':True})
        self.assertIn('2 Mod-Dateien',result['message']);self.assertEqual(len(list((self.folder/'mods').glob('*.jar'))),2);self.assertFalse(list((self.folder/'mods').glob('.blockdeck-modstage-*')))
        self.assertEqual(len(self.catalog.record()),2)
    def test_existing_identical_file_is_kept(self):
        mods=self.folder/'mods';mods.mkdir();(mods/'Root1234.jar').write_bytes(self.payloads['Root1234.jar'])
        plan=self.plan();self.assertTrue(plan['files'][0]['present'])
        with patch.object(self.catalog,'fetch_file',side_effect=self.fetch) as fetch:self.catalog.install({'token':plan['token'],'confirm':True});self.assertEqual(fetch.call_count,1)
    def test_existing_different_file_is_never_overwritten(self):
        mods=self.folder/'mods';mods.mkdir();(mods/'Root1234.jar').write_bytes(b'old')
        with self.assertRaisesRegex(ValueError,'anderen Inhalt'):self.plan()
        self.assertEqual((mods/'Root1234.jar').read_bytes(),b'old')
    def test_dependency_cycle_is_deduplicated(self):
        self.versions['Lib12345']['dependencies']=[{'dependency_type':'required','project_id':'Root1234','version_id':'RootVer1'}]
        self.assertEqual(len(self.plan()['files']),2)
    def test_incompatible_dependency_set_aborts(self):
        self.versions['Root1234']['dependencies'].append({'dependency_type':'incompatible','project_id':'Lib12345'})
        with self.assertRaisesRegex(ValueError,'nicht miteinander kompatibel'):self.plan()
    def test_conflicting_pins_abort(self):
        self.versions['Root1234']['dependencies'].append({'dependency_type':'required','project_id':'Lib12345','version_id':'OtherVer'})
        with self.assertRaisesRegex(ValueError,'unterschiedliche Versionen'):self.plan()
    def test_wrong_loader_or_game_or_missing_hash_rejected(self):
        self.versions['Root1234']['loaders']=['forge']
        with self.assertRaises(ValueError):self.plan()
        self.versions['Root1234']['loaders']=['fabric'];self.versions['Root1234']['files'][0]['hashes']={}
        with self.assertRaisesRegex(ValueError,'Prüfsumme'):self.plan()
    def test_untrusted_download_hosts_and_credentials_rejected(self):
        for url in ['http://cdn.modrinth.com/x.jar','https://cdn.modrinth.com.evil.example/x.jar','https://user:secret@cdn.modrinth.com/x.jar','https://cdn.modrinth.com:444/x.jar','file:///etc/passwd']:
            with self.assertRaises(ValueError):self.catalog.download_url(url,'modrinth')
    def test_download_integrity_and_jar_format(self):
        file=self.catalog.metadata('modrinth','Root1234',None,agent.settings());target=self.folder/'test.jar'
        # settings from the registry is the actual target profile.
        with patch.object(mod_catalog.urllib.request,'build_opener') as opener:
            opener.return_value.open.return_value=io.BytesIO(self.payloads[file['filename']]);self.catalog.fetch_file(file,'modrinth',target)
            self.assertEqual(target.read_bytes(),self.payloads[file['filename']]);self.assertNotIn('X-api-key',opener.return_value.open.call_args.args[0].headers)
            target.unlink();opener.return_value.open.return_value=io.BytesIO(b'corrupt')
            with self.assertRaisesRegex(ValueError,'Prüfsumme|Größe'):self.catalog.fetch_file(file,'modrinth',target)
    def test_duplicate_mod_ids_abort_before_committing(self):
        mods=self.folder/'mods';mods.mkdir();(mods/'manual-old.jar').write_bytes(jar('example_root'))
        plan=self.plan()
        with patch.object(self.catalog,'fetch_file',side_effect=self.fetch):
            with self.assertRaisesRegex(ValueError,'Mod-ID'):self.catalog.install({'token':plan['token'],'confirm':True})
        self.assertEqual([f.name for f in mods.glob('*.jar')],['manual-old.jar'])
    def test_record_write_failure_rolls_back_only_new_files(self):
        mods=self.folder/'mods';mods.mkdir();(mods/'unrelated.jar').write_bytes(jar('unrelated'))
        plan=self.plan()
        with patch.object(self.catalog,'fetch_file',side_effect=self.fetch),patch.object(self.catalog,'write_bytes',side_effect=OSError('disk error')):
            with self.assertRaises(OSError):self.catalog.install({'token':plan['token'],'confirm':True})
        self.assertEqual([f.name for f in mods.glob('*.jar')],['unrelated.jar'])
    def test_profile_change_and_expired_plan_cannot_install(self):
        plan=self.plan();mod_catalog.PLANS[plan['token']]['expires']=0
        with self.assertRaises(ValueError):self.catalog.install({'token':plan['token'],'confirm':True})
        plan=self.plan();other=self.root/'other';other.mkdir();agent.registry().add('Other',dict(agent.DEFAULT,version='1.20.1'),None,other)
        with self.assertRaises(ValueError):self.catalog.install({'token':plan['token'],'confirm':True})
    def test_running_shared_folder_and_modpack_block_writes(self):
        plan=self.plan();agent.snapshot_stopped.side_effect=ValueError('running')
        with self.assertRaisesRegex(ValueError,'running'):self.catalog.install({'token':plan['token'],'confirm':True})
        agent.registry().update(modpack={'project_id':'Pack1234'})
        with self.assertRaisesRegex(ValueError,'Modpack'):self.plan()
    def test_curseforge_required_dependencies_and_hashes(self):
        payloads={'100.jar':jar('cfroot'),'200.jar':jar('cflib')}
        def api(path,params=None):
            parts=path.split('/');project=parts[1]
            if len(parts)==2:return {'gameId':432,'classId':6,'name':'CF '+project,'allowModDistribution':True}
            if path.endswith('/files'):
                self.assertEqual(params['modLoaderType'],4)
                data=payloads[project+'.jar'];return [{'id':int(project+'1'),'modId':int(project),'isAvailable':True,'gameVersions':['1.20.1','Fabric'],'releaseType':1,'fileName':project+'.jar','fileLength':len(data),'downloadUrl':'https://edge.forgecdn.net/'+project+'.jar','hashes':[{'algo':1,'value':hashlib.sha1(data).hexdigest()}],'dependencies':[{'relationType':3,'modId':200}] if project=='100' else []}]
            raise AssertionError(path)
        with patch.object(agent,'curseforge',side_effect=api):plan=self.catalog.plan({'source':'curseforge','project_id':'100'})
        self.assertEqual(len(plan['files']),2)
        with patch.object(self.catalog,'fetch_file',side_effect=lambda file,source,path:path.write_bytes(payloads[file['filename']])):self.catalog.install({'token':plan['token'],'confirm':True})
        self.assertEqual(len(list((self.folder/'mods').glob('*.jar'))),2)
    def prepare_plugins(self):
        agent.registry().update(settings=dict(agent.DEFAULT,version='1.20.1',loader='PAPER'))
        for project,version in self.versions.items():
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,'w') as archive:archive.writestr('plugin.yml','name: '+project+'\nversion: 1.0\nmain: example.Main\n')
            data=stream.getvalue();self.payloads[project+'.jar']=data;version['loaders']=['spigot'];version['files'][0].update(size=len(data),hashes={'sha512':hashlib.sha512(data).hexdigest()})
    def test_paper_plugins_install_in_plugins_and_keep_dependencies(self):
        self.prepare_plugins();plan=self.plan();self.assertEqual(len(plan['files']),2)
        with patch.object(self.catalog,'fetch_file',side_effect=self.fetch):result=self.catalog.install({'token':plan['token'],'confirm':True})
        self.assertIn('Plugin-Dateien',result['message']);self.assertEqual(len(list((self.folder/'plugins').glob('*.jar'))),2);self.assertFalse((self.folder/'mods').exists());self.assertTrue((self.folder/'.blockdeck/plugin-installations.json').is_file())
    def test_paper_rejects_proxy_versions_and_jars_without_descriptor(self):
        self.prepare_plugins();self.versions['Root1234']['loaders']=['velocity']
        with self.assertRaises(ValueError):self.plan()
        self.versions['Root1234']['loaders']=['paper'];plan=self.plan();self.payloads['Root1234.jar']=jar('wrong_mod')
        with patch.object(self.catalog,'fetch_file',side_effect=self.fetch):
            with self.assertRaisesRegex(ValueError,'Plugin-Beschreibung'):self.catalog.install({'token':plan['token'],'confirm':True})
        self.assertFalse(list((self.folder/'plugins').glob('*.jar')))
    def test_curseforge_plugin_class_and_version_filter(self):
        self.prepare_plugins();mod_catalog.PLUGIN_CLASS_CACHE.clear()
        def api(path,params=None):
            if path=='categories':return [{'id':5,'slug':'bukkit-plugins'}]
            if path=='mods/100':return {'gameId':432,'classId':5,'name':'Plugin','allowModDistribution':True}
            if path=='mods/100/files':
                self.assertNotIn('modLoaderType',params);data=self.payloads['Root1234.jar'];return [{'id':1001,'modId':100,'isAvailable':True,'gameVersions':['1.20.1'],'releaseType':1,'fileName':'Root1234.jar','fileLength':len(data),'downloadUrl':'https://edge.forgecdn.net/plugin.jar','hashes':[{'algo':1,'value':hashlib.sha1(data).hexdigest()}],'dependencies':[]}]
            if path=='mods/search':self.assertEqual(params['classId'],5);self.assertNotIn('modLoaderType',params);return [{'id':100,'name':'Plugin'}]
            raise AssertionError(path)
        try:
            with patch.object(agent,'curseforge',side_effect=api):
                self.assertEqual(self.catalog.search({'source':'curseforge'})['hits'][0]['id'],'100');self.assertEqual(len(self.catalog.plan({'source':'curseforge','project_id':'100'})['files']),1)
        finally:mod_catalog.PLUGIN_CLASS_CACHE.clear()

if __name__=='__main__':unittest.main()
