import io, json, pathlib, stat, sys, tarfile, tempfile, unittest, zipfile, os
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path('ubuntu').resolve()))
import agent, management
REAL_PUBLIC_IPV4=management.public_ipv4

class Download:
    def __init__(self):self.wfile=io.BytesIO();self.headers={}
    def send_response(self,status):self.status=status
    def cors(self):pass
    def send_header(self,key,value):self.headers[key]=value
    def end_headers(self):pass

class ManagementTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir='.')
        self.root=pathlib.Path(self.temp.name).resolve();self.assertTrue(self.root.is_relative_to(pathlib.Path.cwd().resolve()))
        self.folder=self.root/'data';self.folder.mkdir()
        self.patches=[patch.object(agent,'ROOT',self.root),patch.object(agent,'running',return_value=False),patch.object(agent,'snapshot_stopped'),patch.object(agent,'snapshot_create',return_value={'name':'backup'}),patch.object(management,'public_ipv4',return_value=None)]
        for p in self.patches:p.start()
        (self.root/'settings.json').write_text(json.dumps(agent.DEFAULT));(self.root/'token').write_text('test-key')
        agent.ensure_profiles();self.manager=management.Manager(vars(agent))
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.temp.cleanup()
    def world(self,name='world'):
        folder=self.folder/name;folder.mkdir();(folder/'level.dat').write_bytes(b'world-data');return folder
    def archive(self,files):
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w') as output:
            for name,content in files:output.writestr(name,content)
        return stream.getvalue()
    def test_new_and_existing_world_backed_up_first(self):
        self.world();self.world('Other')
        (self.folder/'server.properties').write_text('motd=Keep Me\nserver-port=25570\nlevel-name=world\n')
        self.assertEqual(self.manager.worlds()['active'],'world')
        self.manager.change_world({'name':'Other','confirm':True});agent.snapshot_create.assert_called_once()
        self.assertIn('motd=Keep Me',self.manager.properties());self.assertIn('server-port=25570',self.manager.properties())
        self.assertEqual(self.manager.world_name(),'Other')
        self.manager.change_world({'name':'Fresh','create':True,'confirm':True})
        self.assertEqual(self.manager.world_name(),'Fresh');self.assertFalse((self.folder/'Fresh').exists())
        self.assertTrue((self.folder/'world/level.dat').exists())
    def test_backup_failure_aborts_world_change(self):
        self.world();self.world('Other');agent.snapshot_create.side_effect=ValueError('backup failed')
        with self.assertRaisesRegex(ValueError,'backup failed'):self.manager.change_world({'name':'Other','confirm':True})
        self.assertEqual(self.manager.world_name(),'world')
    def test_world_zip_import_and_existing_folder_protected(self):
        raw=self.archive([('Export/level.dat',b'level'),('Export/region/r.0.0.mca',b'chunk')])
        self.manager.upload_world('Imported',raw)
        self.assertEqual((self.folder/'Imported/region/r.0.0.mca').read_bytes(),b'chunk')
        self.assertEqual(self.manager.world_name(),'Imported');agent.snapshot_create.assert_called_once()
        with self.assertRaises(ValueError):self.manager.upload_world('Imported',raw)
        self.assertFalse(list(self.folder.glob('.blockdeck-world-*')))
    def test_zip_traversal_symlink_and_ambiguous_worlds_rejected(self):
        for files in [[('../escape',b'x'),('level.dat',b'x')],[('a/level.dat',b'x'),('b/level.dat',b'x')],[('C:/escape',b'x'),('level.dat',b'x')],[('level.dat',b'x'),('level.dat',b'x')]]:
            with self.assertRaises(ValueError):self.manager.upload_world('Import',self.archive(files))
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w') as output:
            output.writestr('level.dat',b'x');entry=zipfile.ZipInfo('linked');entry.create_system=3;entry.external_attr=(stat.S_IFLNK|0o777)<<16;output.writestr(entry,'/etc/passwd')
        with self.assertRaises(ValueError):self.manager.upload_world('Import',stream.getvalue())
        agent.snapshot_create.assert_not_called()
    def test_zip_expansion_limit(self):
        raw=self.archive([('level.dat',b'world-data')])
        with patch.object(management,'MAX_WORLD',1):
            with self.assertRaisesRegex(ValueError,'zu groß'):self.manager.upload_world('Imported',raw)
    def test_scoped_paths_and_hidden_secrets(self):
        for value in ['../settings.json','/etc/passwd','C:/secret','mods/../../secret','.blockdeck/pack-profile.json','token','rcon.env','a\\b']:
            with self.assertRaises(ValueError):self.manager.safe(value,False)
        (self.folder/'token').write_text('secret');(self.folder/'config').mkdir();(self.folder/'config/test.json').write_text('{}')
        entries=self.manager.files()['entries'];self.assertNotIn('token',[entry['name'] for entry in entries])
        self.assertEqual(self.manager.read_file('config/test.json')['text'],'{}')
    def test_existing_instance_choice_and_import_is_idempotent(self):
        base=self.root/'instances';base.mkdir();folder=base/'FabricWorld';folder.mkdir();(folder/'world').mkdir();(folder/'world/level.dat').write_bytes(b'keep')
        desired=dict(agent.DEFAULT,version='1.20.1',loader='FABRIC',loader_version='0.16.10',memory='5');agent.instance_settings(folder,desired)
        with patch.object(agent,'INSTANCES',base),patch.object(agent.os.path,'ismount',return_value=True):
            self.assertFalse(self.manager.instance_plan({'folder':'not-created'})['exists'])
            plan=self.manager.instance_plan({'folder':'FabricWorld'});self.assertTrue(plan['exists']);self.assertIsNone(plan['existing_profile']);self.assertEqual(plan['alternative'],'fabricworld-2')
            request={'folder':'FabricWorld','name':'My imported world','settings':dict(agent.DEFAULT,loader='PAPER'),'confirm':True}
            result=self.manager.import_one_instance(request);self.assertEqual(agent.registry().current()['id'],result['id']);self.assertEqual(agent.registry().current()['settings'],desired)
            self.assertEqual((folder/'world/level.dat').read_bytes(),b'keep');count=len(agent.registry().read()['items'])
            self.assertEqual(self.manager.import_one_instance(request)['id'],result['id']);self.assertEqual(len(agent.registry().read()['items']),count)
    def test_bad_existing_configuration_still_offers_new_folder(self):
        base=self.root/'instances';base.mkdir();folder=base/'broken';folder.mkdir();(folder/'blockdeck-instance.json').write_text('{broken')
        with patch.object(agent,'INSTANCES',base),patch.object(agent.os.path,'ismount',return_value=True):
            plan=self.manager.instance_plan({'folder':'broken'});self.assertTrue(plan['exists']);self.assertTrue(plan['detection_error']);self.assertEqual(plan['alternative'],'broken-2')
            with self.assertRaisesRegex(ValueError,'Import angehalten'):self.manager.import_one_instance({'folder':'broken','confirm':True,'settings':agent.DEFAULT})
            for value in ['../escape','/absolute','.hidden','dir/other']:
                with self.assertRaises(ValueError):self.manager.instance_plan({'folder':value})
    def test_editor_revision_json_and_previous_copy(self):
        path=self.folder/'config.json';path.write_text('{"value":1}')
        current=self.manager.read_file('config.json');request=dict(current,text='{"value":2}')
        self.manager.save_file(request);self.assertEqual(json.loads(path.read_text()),{'value':2})
        backups=list((self.folder/'.blockdeck/file-backups').glob('*.bak'));self.assertEqual(len(backups),1);self.assertEqual(json.loads(backups[0].read_text()),{'value':1})
        with self.assertRaisesRegex(ValueError,'inzwischen'):self.manager.save_file(request)
        current=self.manager.read_file('config.json')
        with self.assertRaises(ValueError):self.manager.save_file(dict(current,text='{broken'))
    def test_editor_properties_and_portable_configuration_stay_in_sync(self):
        path=self.folder/'server.properties';path.write_text('level-name=world\nmax-players=10\nserver-port=25566\nmotd=Keep\n')
        current=self.manager.read_file('server.properties')
        with self.assertRaisesRegex(ValueError,'Welten'):self.manager.save_file(dict(current,text=current['text'].replace('world','Other')))
        self.manager.save_file(dict(current,text=current['text'].replace('max-players=10','max-players=15')))
        self.assertEqual(agent.settings()['max_players'],'15');self.assertEqual(agent.instance_settings(self.folder)['max_players'],'15')
        portable=self.manager.read_file('blockdeck-instance.json');document=json.loads(portable['text']);document['modpack_updates']=True
        self.manager.save_file(dict(portable,text=json.dumps(document)))
        self.assertIs(agent.pack_update_policy(self.folder),True)
    def test_writes_blocked_when_shared_server_running(self):
        (self.folder/'config.json').write_text('{}');request=self.manager.read_file('config.json')
        agent.snapshot_stopped.side_effect=ValueError('running')
        with self.assertRaisesRegex(ValueError,'running'):self.manager.save_file(dict(request,text='{}'))
        with self.assertRaisesRegex(ValueError,'running'):self.manager.upload_world('New',b'zip')
    def test_file_upload_does_not_overwrite(self):
        self.manager.upload_file('new.json',b'{"ok":true}')
        with self.assertRaises(ValueError):self.manager.upload_file('new.json',b'{}')
        with self.assertRaises(ValueError):self.manager.upload_file('execute.sh',b'code')
        with self.assertRaises(ValueError):self.manager.upload_file('bad.jar',b'not a jar')
    def test_world_export_reimport_round_trip(self):
        self.world();handler=Download();self.manager.export(handler,'world','world')
        self.assertEqual(handler.status,200);self.assertTrue(handler.headers['Content-Disposition'].endswith('.zip"'))
        self.manager.upload_world('Returned',handler.wfile.getvalue())
        self.assertEqual((self.folder/'Returned/level.dat').read_bytes(),b'world-data');self.assertFalse(list(self.root.glob('blockdeck-export-*')))
    def test_snapshot_export_plan_accepts_more_than_two_gib(self):
        snapshots=self.root/'snapshots';snapshots.mkdir();snapshot=snapshots/'data_1810_120000';snapshot.mkdir();file=snapshot/'large.dat';file.write_bytes(b'x');original_stat=pathlib.Path.stat
        def stat_with_large_file(path,*args,**kwargs):
            result=original_stat(path,*args,**kwargs)
            if path==file:
                values=list(result);values[6]=3*1024**3;return os.stat_result(values)
            return result
        with patch.object(agent,'SNAPSHOTS',snapshots),patch.object(agent,'snapshot_context',return_value=self.folder),patch.object(agent,'run',return_value=''),patch.object(management.shutil,'disk_usage',return_value=type('Usage',(),{'free':20*1024**3})()),patch.object(pathlib.Path,'stat',stat_with_large_file):
            _folder,_label,size=self.manager.export_plan('snapshot',snapshot.name);self.assertEqual(size,3*1024**3)
        with patch.object(agent,'SNAPSHOTS',snapshots),patch.object(agent,'snapshot_context',return_value=self.folder),patch.object(agent,'run',return_value=''),patch.object(management.shutil,'disk_usage',return_value=type('Usage',(),{'free':1024})()):
            with self.assertRaisesRegex(ValueError,'Zu wenig Platz'):self.manager.export_plan('snapshot',snapshot.name)
    def test_snapshot_export_streams_without_global_lock_and_protects_source(self):
        snapshots=self.root/'snapshots';snapshots.mkdir();snapshot=snapshots/'data_1810_120000';snapshot.mkdir();(snapshot/'level.dat').write_bytes(b'data')
        handler=Download();original_download=self.manager.download
        def observe_download(handler,path,filename,limit):
            self.assertIsNone(limit);self.assertFalse(agent.LOCK.locked());self.assertTrue(management.export_in_progress(snapshot))
            with agent.LOCK:
                with self.assertRaisesRegex(ValueError,'gerade exportiert'):agent.snapshot_delete(agent.registry().current(),snapshot.name)
            original_download(handler,path,filename,limit=limit)
        with patch.object(agent,'SNAPSHOTS',snapshots),patch.object(agent,'snapshot_context',return_value=self.folder),patch.object(agent,'run',side_effect=lambda *args,**kwargs:'ro=true' if 'property' in args else ''),patch.object(self.manager,'download',side_effect=observe_download):
            with agent.LOCK:
                self.manager.export(handler,'snapshot',snapshot.name,background_read=True)
                self.assertTrue(agent.LOCK.locked())
        self.assertEqual(handler.status,200);self.assertFalse(management.ACTIVE_EXPORTS)
        with tarfile.open(fileobj=io.BytesIO(handler.wfile.getvalue()),mode='r:gz') as archive:self.assertTrue(any(name.endswith('level.dat') for name in archive.getnames()))
    def test_snapshot_export_failure_clears_pin_and_reacquires_lock(self):
        snapshots=self.root/'snapshots';snapshots.mkdir();snapshot=snapshots/'data_1810_120000';snapshot.mkdir()
        with patch.object(agent,'SNAPSHOTS',snapshots),patch.object(agent,'snapshot_context',return_value=self.folder),patch.object(agent,'run',return_value='ro=true'),patch.object(management.tarfile,'open',side_effect=OSError('disk error')):
            with agent.LOCK:
                with self.assertRaisesRegex(OSError,'disk error'):self.manager.export(Download(),'snapshot',snapshot.name,background_read=True)
                self.assertTrue(agent.LOCK.locked())
        self.assertFalse(management.ACTIVE_EXPORTS);self.assertFalse(list(self.root.glob('blockdeck-export-*')))
    def test_player_commands_are_fixed_and_require_confirmation(self):
        with patch.object(agent,'running',return_value=True),patch.object(agent,'run',return_value='Added Alice') as run:
            self.manager.players_action({'name':'Alice','action':'whitelist_add','confirm':True});self.assertEqual(run.call_args.args[-1],'whitelist add Alice')
            for name in ['Alice\nop Bob','Alice;op','../Bob']:
                with self.assertRaises(ValueError):self.manager.players_action({'name':name,'action':'op','confirm':True})
            with self.assertRaises(ValueError):self.manager.players_action({'name':'Bob','action':'op'})
            self.manager.players_action({'action':'whitelist_on','confirm':True});self.assertEqual(run.call_args.args[-1],'whitelist on')
    def test_player_access_lists(self):
        (self.folder/'server.properties').write_text('white-list=true\n')
        (self.folder/'whitelist.json').write_text(json.dumps([{'name':'Alice'},{'name':'../Invalid'}]))
        (self.folder/'ops.json').write_text(json.dumps([{'name':'Bob'}]))
        result=self.manager.player_access();self.assertTrue(result['whitelist_enabled']);self.assertEqual(result['whitelist'],['Alice']);self.assertEqual(result['operators'],['Bob']);self.assertEqual(result['banned'],[])
    def test_status_ready_starting_crashed_and_restart_loop(self):
        with patch.object(agent,'inspect_container',return_value={'State':{'Running':True}}),patch.object(agent,'run',return_value='There are 0 of a max of 10 players online:'):
            self.assertEqual(self.manager.status()['state'],'ready')
        with patch.object(agent,'inspect_container',return_value={'State':{'Running':True}}),patch.object(agent,'run',side_effect=ValueError('starting')):
            self.assertEqual(self.manager.status()['state'],'starting')
        with patch.object(agent,'inspect_container',return_value={'State':{'OOMKilled':True}}):self.assertEqual(self.manager.status()['state'],'crashed')
        with patch.object(agent,'inspect_container',return_value={'State':{'Restarting':True},'RestartCount':15}):self.assertEqual(self.manager.status()['state'],'crash_loop')
    def test_network_addresses_use_external_port(self):
        agent.registry().update(port=25568)
        interfaces=[{'ifname':'eth0','addr_info':[{'local':'192.168.1.4','scope':'global'}]},{'ifname':'docker0','addr_info':[{'local':'172.17.0.1','scope':'global'}]}]
        with patch.object(agent,'run',side_effect=lambda *args,**kwargs:json.dumps(interfaces) if args[0]=='ip' else '100.80.1.2\n'):
            data=self.manager.addresses();self.assertEqual(data['lan'],['192.168.1.4:25568']);self.assertEqual(data['tailscale'],['100.80.1.2:25568'])
    def test_default_port_omitted_and_public_address_included(self):
        interfaces=[{'ifname':'eth0','addr_info':[{'local':'192.168.1.4','scope':'global'}]}]
        with patch.object(agent,'run',side_effect=lambda *args,**kwargs:json.dumps(interfaces) if args[0]=='ip' else '100.80.1.2\n'):
            management.public_ipv4.return_value='8.8.8.8';data=self.manager.addresses()
            self.assertEqual(data['lan'],['192.168.1.4']);self.assertEqual(data['tailscale'],['100.80.1.2']);self.assertEqual(data['public'],['8.8.8.8'])
            agent.registry().update(port=25566);self.assertEqual(self.manager.addresses()['public'],['8.8.8.8:25566'])
    def test_public_ip_cache_validation_and_failure(self):
        management.PUBLIC_IPV4_CACHE.clear()
        try:
            with patch.object(management.urllib.request,'build_opener') as opener:
                opener.return_value.open.return_value.__enter__.return_value.read.return_value=b'8.8.8.8\n'
                self.assertEqual(REAL_PUBLIC_IPV4(),'8.8.8.8');self.assertEqual(REAL_PUBLIC_IPV4(),'8.8.8.8');self.assertEqual(opener.return_value.open.call_count,1)
                self.assertEqual(opener.return_value.open.call_args.args[0].full_url,'https://api.ipify.org')
                for value in [b'192.168.1.1',b'100.80.1.2',b'not-an-ip',b'x'*65]:
                    management.PUBLIC_IPV4_CACHE.clear();opener.return_value.open.return_value.__enter__.return_value.read.return_value=value;self.assertIsNone(REAL_PUBLIC_IPV4())
                management.PUBLIC_IPV4_CACHE.clear();opener.return_value.open.side_effect=OSError('offline');self.assertIsNone(REAL_PUBLIC_IPV4())
        finally:management.PUBLIC_IPV4_CACHE.clear()
    def test_headless_host_reserves_one_gib(self):
        import profiles
        with patch.object(profiles.os,'sysconf',side_effect=[4194304,4096],create=True):self.assertEqual(profiles.ram_capacity_gb(),15)
        with patch.object(profiles.os,'sysconf',side_effect=OSError('unknown'),create=True):self.assertEqual(profiles.ram_capacity_gb(),15)
        with patch.object(profiles.os,'sysconf',side_effect=[131072,4096],create=True):self.assertEqual(profiles.ram_capacity_gb(),0)
    def test_restart_announcement_empty_guard_and_once_per_day(self):
        now=datetime(2026,10,18,5,0,tzinfo=timezone.utc);agent.registry().update(restart_daily_at='04:00',restart_empty_only=True)
        commands=[];online=[1]
        def run(*args,**kwargs):
            commands.append(args)
            return 'There are '+str(online[0])+' of a max of 10 players online:' if args[-1]=='list' else 'ok'
        with patch.object(agent,'running',return_value=True),patch.object(agent,'run',side_effect=run):
            self.manager.restart_tick(now);self.assertFalse(any(command[1]=='restart' for command in commands));self.assertIn('Wartet',agent.registry().current()['restart_error'])
            online[0]=0;self.manager.restart_tick(now+timedelta(seconds=30));self.assertTrue(any('60 Sekunden' in command[-1] for command in commands))
            self.manager.restart_tick(now+timedelta(seconds=60));self.assertFalse(any(command[1]=='restart' for command in commands))
            self.manager.restart_tick(now+timedelta(seconds=90));self.assertEqual(sum(command[1]=='restart' for command in commands),1)
            self.manager.restart_tick(now+timedelta(minutes=5));self.assertEqual(sum(command[1]=='restart' for command in commands),1)
    def test_restart_cancelled_if_player_joins_during_countdown(self):
        now=datetime(2026,10,18,5,0,tzinfo=timezone.utc);agent.registry().update(restart_daily_at='04:00',restart_empty_only=True,restart_pending_at=now.timestamp()-61)
        with patch.object(agent,'running',return_value=True),patch.object(agent,'run',return_value='There are 1 of a max of 10 players online: Alice') as run:
            self.manager.restart_tick(now);self.assertIsNone(agent.registry().current()['restart_pending_at']);self.assertFalse(any(call.args[1]=='restart' for call in run.call_args_list))
    def test_restart_stopped_server_never_started_and_unknown_count_rejected(self):
        now=datetime(2026,10,18,5,0,tzinfo=timezone.utc);agent.registry().update(restart_daily_at='04:00')
        with patch.object(agent,'run') as run:self.manager.restart_tick(now);run.assert_not_called()
        agent.registry().update(restart_daily_done='')
        with patch.object(agent,'running',return_value=True),patch.object(agent,'run',return_value='not ready') as run:
            self.manager.restart_tick(now);self.assertIn('nicht verfügbar',agent.registry().current()['restart_error']);self.assertFalse(any(call.args[1]=='restart' for call in run.call_args_list))

if __name__=='__main__':unittest.main()
