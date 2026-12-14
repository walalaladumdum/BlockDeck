import json, unittest, os
from unittest.mock import patch
from test_management import agent
import test_management as base
import player_history

ALICE='12345678-1234-1234-1234-123456789012'
BOB='22345678-1234-1234-1234-123456789012'

class PlayerHistoryTest(unittest.TestCase):
    def setUp(self):base.ManagementTest.setUp(self);self.players=player_history.Players(vars(agent))
    def tearDown(self):base.ManagementTest.tearDown(self)
    def cache(self,values): (self.folder/'usercache.json').write_text(json.dumps([{'uuid':identifier,'name':name} for identifier,name in values]))
    def player(self,world,identifier,modern=True,custom=None):
        folder=self.folder/world;folder.mkdir(parents=True,exist_ok=True);(folder/'level.dat').write_bytes(b'level')
        data=folder/('players/data' if modern else 'playerdata');data.mkdir(parents=True,exist_ok=True);(data/(identifier+'.dat')).write_bytes(b'data')
        if custom is not None:
            stats=folder/('players/stats' if modern else 'stats');stats.mkdir(parents=True,exist_ok=True);(stats/(identifier+'.json')).write_text(json.dumps({'stats':{'minecraft:custom':custom}}))
    def test_modern_player_paths_and_playtime_ticks(self):
        self.cache([(ALICE,'Alice'),(BOB,'NeverJoined')]);self.player('world',ALICE,custom={'minecraft:play_time':72000,'minecraft:deaths':3,'minecraft:mob_kills':12,'minecraft:player_kills':1})
        data=self.players.collect();self.assertEqual(len(data['history']),1);person=data['history'][0]
        self.assertEqual(person['name'],'Alice');self.assertEqual(person['playtime_seconds'],3600);self.assertEqual(person['deaths'],3);self.assertEqual(person['mob_kills'],12);self.assertEqual(person['playtime_world'],'world')
    def test_old_paths_and_legacy_playtime_key(self):
        self.player('world',ALICE,modern=False,custom={'minecraft:play_one_minute':1200,'minecraft:deaths':0})
        person=self.players.collect()['history'][0];self.assertEqual(person['playtime_seconds'],60);self.assertEqual(person['deaths'],0);self.assertIsNone(person['mob_kills'])
    def test_previous_world_visitors_retained_without_summing_playtime(self):
        self.cache([(ALICE,'Alice'),(BOB,'Bob')]);self.player('world',ALICE,custom={'minecraft:play_time':2000});self.player('old-world',ALICE,modern=False,custom={'minecraft:play_time':10000});self.player('old-world',BOB,modern=False)
        data=self.players.collect();self.assertEqual(len(data['history']),2);alice=next(row for row in data['history'] if row['name']=='Alice');self.assertEqual(alice['playtime_seconds'],100);self.assertEqual(len(alice['worlds']),2)
    def test_saved_names_survive_cache_expiry_and_missing_world_files(self):
        self.cache([(ALICE,'Alice')]);self.player('world',ALICE,custom={'minecraft:play_time':100});self.players.collect();self.cache([])
        (self.folder/'world/players/data'/(ALICE+'.dat')).unlink();(self.folder/'world/players/stats'/(ALICE+'.json')).unlink()
        person=self.players.collect()['history'][0];self.assertEqual(person['name'],'Alice');self.assertIsNone(person['playtime_seconds'])
    def test_online_uuid_observation_and_log_name_recovery(self):
        with patch.object(agent,'running',return_value=True),patch.object(agent,'run',side_effect=lambda *args,**kwargs:'There are 1 of a max of 10 players online: Alice' if args[-1]=='list' else 'There are 1 of a max of 10 players online: Alice ('+ALICE+')'):
            person=self.players.collect()['history'][0];self.assertEqual(person['uuid'],ALICE);self.assertTrue(person['online']);self.assertIsNotNone(person['last_observed'])
        self.player('world',BOB,modern=False);logs=self.folder/'logs';logs.mkdir();(logs/'latest.log').write_text('[User Authenticator/INFO]: UUID of player Bob is '+BOB+'\n[Server thread/INFO]: Bob joined the game\n')
        names=[row['name'] for row in self.players.collect()['history']];self.assertIn('Alice',names);self.assertIn('Bob',names)
    def test_corrupt_statistics_are_unknown_not_zero(self):
        self.player('world',ALICE,custom={'minecraft:play_time':0});(self.folder/'world/players/stats'/(ALICE+'.json')).write_text('{partial')
        data=self.players.collect();self.assertEqual(len(data['history']),1);self.assertIsNone(data['history'][0]['playtime_seconds']);self.assertTrue(data['notes'])
    def test_world_container_and_unsafe_paths(self):
        self.player('worlds/world',ALICE,custom={'minecraft:play_time':400});data=self.players.collect();self.assertEqual(data['history'][0]['playtime_world'],'worlds/world')
        (self.folder/'server.properties').write_text('level-name=../../outside\n')
        with self.assertRaisesRegex(ValueError,'Weltpfad'):self.players.collect()
    def test_online_failure_does_not_falsely_mark_players_offline(self):
        self.player('world',ALICE)
        with patch.object(agent,'running',return_value=True),patch.object(agent,'run',return_value='plugin custom list'):
            data=self.players.collect();self.assertIsNone(data['online']);self.assertIsNone(data['history'][0]['online'])
    def test_statistics_format_matrix_1122_through_263(self):
        cases=[('1.12.2',False,True,'stat.playOneMinute'),('1.13.2',False,False,'minecraft:play_one_minute'),('1.14.4',False,False,'minecraft:play_one_minute'),('1.15.2',False,False,'minecraft:play_one_minute'),('1.16.5',False,False,'minecraft:play_one_minute'),('1.17.1',False,False,'minecraft:play_time'),('1.18.2',False,False,'minecraft:play_time'),('1.19.4',False,False,'minecraft:play_time'),('1.20.4',False,False,'minecraft:play_time'),('1.20.6',False,False,'minecraft:play_time'),('1.21.11',False,False,'minecraft:play_time'),('26.1',True,False,'minecraft:play_time'),('26.2',True,False,'minecraft:play_time'),('26.3',True,False,'minecraft:play_time')]
        self.cache([(ALICE,'Alice')])
        for version,modern,legacy,key in cases:
            with self.subTest(version=version):
                world='test-'+version;self.player(world,ALICE,modern=modern)
                directory=self.folder/world/('players/stats' if modern else 'stats');directory.mkdir(parents=True,exist_ok=True)
                values={key:1489200,('stat.deaths' if legacy else 'minecraft:deaths'):4,('stat.mobKills' if legacy else 'minecraft:mob_kills'):27,('stat.playerKills' if legacy else 'minecraft:player_kills'):2}
                document=values if legacy else {'DataVersion':9999,'stats':{'minecraft:custom':values,'minecraft:killed':{'minecraft:zombie':10}}}
                (directory/(ALICE+'.json')).write_text(json.dumps(document))
                (self.folder/'server.properties').write_text('level-name='+world+'\n')
                person=self.players.collect()['history'][0]
                self.assertEqual(person['playtime_seconds'],74460);self.assertEqual(person['deaths'],4);self.assertEqual(person['mob_kills'],27);self.assertEqual(person['player_kills'],2);self.assertEqual(person['playtime_world'],world)
    def test_invalid_stat_shapes_and_values_do_not_break_visitors(self):
        self.player('world',ALICE,custom={});path=self.folder/'world/players/stats'/(ALICE+'.json')
        for document in [[],None,{'stats':[]},{'stats':{'minecraft:custom':[]}}, {'stats':{'minecraft:custom':{'minecraft:play_time':True,'minecraft:deaths':-1,'minecraft:mob_kills':'5','minecraft:player_kills':2**64}}}]:
            with self.subTest(document=document):
                path.write_text(json.dumps(document));person=self.players.collect()['history'][0]
                for key in ['playtime_seconds','deaths','mob_kills','player_kills']:self.assertIsNone(person[key])
    def test_migrated_duplicate_statistics_choose_newest_file_not_sum(self):
        self.player('world',ALICE,modern=False,custom={'minecraft:play_one_minute':1200});self.player('world',ALICE,modern=True,custom={'minecraft:play_time':2400})
        old=self.folder/'world/stats'/(ALICE+'.json');new=self.folder/'world/players/stats'/(ALICE+'.json');os.utime(old,(100,100));os.utime(new,(200,200))
        self.assertEqual(self.players.collect()['history'][0]['playtime_seconds'],120)
        os.utime(old,(300,300));self.assertEqual(self.players.collect()['history'][0]['playtime_seconds'],60)
    def test_empty_and_zero_stats_are_distinct(self):
        self.player('world',ALICE,custom={});self.assertIsNone(self.players.collect()['history'][0]['playtime_seconds'])
        self.player('world',ALICE,custom={'minecraft:play_time':0,'minecraft:deaths':0});person=self.players.collect()['history'][0];self.assertEqual(person['playtime_seconds'],0);self.assertEqual(person['deaths'],0)
    def test_online_reply_formats_including_1122(self):
        for reply in ['There are 1/20 players online:\nAlice','There are 1/20 players online: Alice','There are 1 of a max of 20 players online: Alice','\u00a7aThere are 1 of a max of 20 players online: Alice','There are 0/20 players online:\n']:
            with self.subTest(reply=reply),patch.object(agent,'running',return_value=True),patch.object(agent,'run',return_value=reply):
                online,_,_,_=self.players.online_players();self.assertEqual(online,[] if '0/20' in reply else ['Alice'])
    def test_truncated_online_list_is_unknown(self):
        with patch.object(agent,'running',return_value=True),patch.object(agent,'run',return_value='There are 2/20 players online:\nAlice'):
            self.assertIsNone(self.players.online_players()[0])

if __name__=='__main__':unittest.main()
