import json
import os
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from aetherloom.bridge_control import BridgeControl
from aetherloom.game_control import AGENT_PREMAIN,CAPABILITIES,agent_config,check_agent_package,select_backend
from aetherloom.launcher import offline_uuid

class AgentControlTests(unittest.TestCase):
    def test_forge_1201_identity_and_skin_aliases(self):
        root=Path(__file__).resolve().parents[1]
        aliases=dict(line.split('=',1) for line in (root/'agent/resources/forge-1.20.1.properties')
                     .read_text().splitlines() if '=' in line and not line.startswith('#'))
        for name,alias in {
            'world.entity.player.Player.getGameProfile':'m_36316_',
            'world.entity.player.Player.gameProfile':'f_36084_',
            'world.entity.Entity.setUUID':'m_20084_',
            'client.multiplayer.ClientPacketListener.getLocalGameProfile':'m_105144_',
            'client.multiplayer.ClientPacketListener.localGameProfile':'f_104886_',
        }.items():
            self.assertEqual(aliases['net.minecraft.'+name],alias)

    def test_forge_profile_optional_only_after_uuid_check(self):
        jar=Path(__file__).resolve().parents[1]/'assets/aetherloom-agent.jar'
        if not jar.is_file() or not shutil.which('javac'):
            self.skipTest('Build the agent with a JDK to run the identity fixture')
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory)/'ForgeIdentity.java'
            source.write_text("""package online.superyk7hero.aetherloom.agent;
import java.util.UUID;
public class ForgeIdentity {
    static final UUID id=UUID.randomUUID();
    static class Entity { public UUID m_20148_(){return id;} }
    static class Player extends Entity {
        boolean called;
        public Player m_36316_(){called=true;return this;}
        public UUID getId(){return id;}
    }
    static class LocalPlayer extends Player {}
    public static void main(String[] args) throws Exception {
        Agent.names.load(Agent.class.getResourceAsStream("/forge-1.20.1.properties"));
        Agent.names.setProperty(Entity.class.getName()+".getUUID",
            Agent.names.getProperty("net.minecraft.world.entity.Entity.getUUID"));
        Agent.names.setProperty(Player.class.getName()+".getGameProfile",
            Agent.names.getProperty("net.minecraft.world.entity.player.Player.getGameProfile"));
        Agent.config.setProperty("skins","true");
        Agent.config.setProperty("identity",id.toString());
        LocalPlayer player=new LocalPlayer();
        Agent.checkIdentity(player);
        if(!player.called)throw new AssertionError("Forge profile was not resolved");
        Agent.checkIdentity(new Entity());
        Agent.config.setProperty("identity",UUID.randomUUID().toString());
        try {Agent.checkIdentity(new Entity());throw new AssertionError("Wrong UUID accepted");}
        catch(IllegalStateException expected) {
            if(!expected.getMessage().contains("UUID differs"))throw expected;
        }
    }
}""",encoding='ascii')
            subprocess.run(['javac','-classpath',str(jar),'-d',directory,str(source)],check=True)
            subprocess.run(['java','-classpath',os.pathsep.join([str(jar),directory]),
                            AGENT_PREMAIN.rsplit('.',1)[0]+'.ForgeIdentity'],check=True,timeout=15)

    def test_agent_package_preflight_rejects_missing_or_corrupt_resources(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'agent.jar'
            class_entry=AGENT_PREMAIN.replace('.','/')+'.class'
            with self.assertRaisesRegex(ValueError,'缺少'):
                check_agent_package(path)
            path.write_bytes(b'invalid jar')
            with self.assertRaisesRegex(ValueError,'损坏'):
                check_agent_package(path)
            for entrypoint,version in (('other.Class',52),(AGENT_PREMAIN,61),(AGENT_PREMAIN,52)):
                with zipfile.ZipFile(path,'w') as archive:
                    archive.writestr('META-INF/MANIFEST.MF',f'Manifest-Version: 1.0\r\nPremain-Class: {entrypoint}\r\n\r\n')
                    archive.writestr(class_entry,b'\xca\xfe\xba\xbe\x00\x00'+version.to_bytes(2,'big'))
                if entrypoint==AGENT_PREMAIN and version==52:
                    check_agent_package(path)
                else:
                    with self.assertRaisesRegex(ValueError,'损坏'):
                        check_agent_package(path)

    def test_host_presets_do_not_leak_to_join_or_inspection(self):
        from types import SimpleNamespace
        from aetherloom.game_control import validate_host_settings
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'control.json'
            settings={'pvp':'禁止','mode':'创造','cheats':True,'official_auth':False,'players':'8','difficulty':'简单','game_rules':'keepInventory=true','allowlist':'member,owner'}
            self.assertEqual(validate_host_settings(settings)['allowlist'],{'member','owner'})
            with self.assertRaises(ValueError):validate_host_settings({'game_rules':'keepInventory=true;stop'})
            for case in ({},{'join':'127.0.0.1:1'},{'inspect':True}):
                path.write_text(json.dumps(dict(identity=offline_uuid('Host'),**case)))
                properties=agent_config(SimpleNamespace(config=path),host_presets=settings).read_text()
                if not case:
                    for line in ('host_pvp=false','host_mode=creative','host_cheats=true','host_official_auth=false','host_difficulty=easy',r'host_game_rules=keepInventory\ true'):
                        self.assertIn(line,properties)
                else:
                    self.assertNotIn('host_',properties)

    def test_capabilities_identity_and_save_barriers(self):
        with tempfile.TemporaryDirectory() as directory:
            control=BridgeControl(Path(directory)/'世界',offline_uuid('Host'),backend='agent')
            try:
                config=json.loads(control.config.read_text())
                def send(event,**extra):
                    body=dict(event=event,world=str(control.world),uuid=control.identity,port=25565,**extra)
                    request=urllib.request.Request(config['endpoint'],data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+control.token,'Content-Type':'application/json'})
                    with urllib.request.urlopen(request,timeout=3) as response:return response.status
                for event in ('saved','ready'):
                    with self.assertRaises(urllib.error.HTTPError):send(event)
                with self.assertRaises(urllib.error.HTTPError):send('capabilities',protocol=2,component='agent',capabilities=list(CAPABILITIES))
                self.assertFalse(control.ready.is_set())
                self.assertEqual(send('capabilities',protocol=1,component='agent',capabilities=list(CAPABILITIES)),200)
                self.assertEqual(send('ready'),200)
                self.assertEqual(send('stats',players=2),200);self.assertEqual(control.world_players,2)
                for count in (-1,True,'2',10001):
                    with self.assertRaises(urllib.error.HTTPError):send('stats',players=count)
                self.assertEqual(send('saved'),200);self.assertTrue(control.saved.is_set())
                self.assertEqual(send('error'),200)
                for event in ('saved','ready'):
                    with self.assertRaises(urllib.error.HTTPError):send(event)
                path=agent_config(control);text=path.read_text(encoding='ascii')
                self.assertIn('adapter=1.20.1-forge',text);self.assertIn('\\u4e16',text)
            finally:control.close()
            self.assertFalse(path.exists());self.assertFalse(control.config.exists())

    def test_stopping_host_can_confirm_save_before_lan_ready(self):
        with tempfile.TemporaryDirectory() as directory:
            control = BridgeControl(Path(directory)/"world", offline_uuid("Host"), backend="agent")
            try:
                config = json.loads(control.config.read_text())
                def send(event, **fields):
                    body = dict(event=event, world=str(control.world), uuid=control.identity, **fields)
                    request = urllib.request.Request(config["endpoint"], data=json.dumps(body).encode(),
                                                     headers={"Authorization":"Bearer "+control.token})
                    with urllib.request.urlopen(request, timeout=3) as response:
                        self.assertEqual(response.status,200)

                send("capabilities",protocol=1,component="agent",capabilities=list(CAPABILITIES))
                with self.assertRaises(urllib.error.HTTPError):
                    send("saved")
                control.stop=True
                send("saved")
                self.assertTrue(control.saved.is_set())
                self.assertFalse(control.ready.is_set())
            finally:
                control.close()

    def test_stable_backend_is_default_and_invalid_is_rejected(self):
        self.assertEqual(select_backend({}),'bridge')
        self.assertEqual(select_backend({'control_backend':'agent'}),'agent')
        with self.assertRaises(ValueError):select_backend({'control_backend':'guess'})

    def test_existing_default_binding_automatically_selects_installed_loader(self):
        from unittest.mock import patch
        binding = {'root':'installed', 'version':'renamed pack', 'control_backend':'bridge'}
        for loader, version, release, expected in (
            ('forge','47.4.22','1.20.1','bridge'),
            ('forge','43.4.12','1.19.2','agent'),
            ('neoforge','21.1.264','1.21.1','agent'),
            ('fabric','0.20.1','1.21.11','agent'),
            ('quilt','0.30.2','1.21.1','agent'),
        ):
            with self.subTest(loader=loader, release=release), patch('aetherloom.environment.describe',
                return_value={'minecraft':release,'loader':loader,'loader_version':version}):
                self.assertEqual(select_backend(binding),expected)

    def test_vanilla_requires_a_control_mapping_or_named_runtime(self):
        from unittest.mock import patch
        binding = {'root':'installed', 'version':'vanilla', 'control_backend':'auto'}
        for version, supported in (
            ('1.2.5',False), ('1.7.5',True), ('1.7.10',True), ('1.8.5',True), ('1.13.2',True), ('1.14.3',True), ('1.14.4',True),
            ('1.19.2',True), ('1.21.11',True), ('26.3',True),
        ):
            with self.subTest(version=version), patch('aetherloom.environment.describe',
                return_value={'minecraft':version,'loader':'vanilla','loader_version':''}):
                if supported:
                    self.assertEqual(select_backend(binding),'agent')
                else:
                    with self.assertRaisesRegex(ValueError,'仍可离线启动'):
                        select_backend(binding)

    def test_legacy_controller_has_exact_bundled_namespaces(self):
        import hashlib
        from aetherloom.vanilla_control import LEGACY_LAN_RELEASES
        folder=Path(__file__).resolve().parents[1]/'agent/resources'
        source=json.loads((folder/'LEGACY-MAPPINGS-SOURCE.json').read_text(encoding='utf-8'))
        self.assertEqual(set(LEGACY_LAN_RELEASES),{row['version'] for row in source['versions']})
        for row in source['versions']:
            for flavor in ('vanilla','fabric'):
                with self.subTest(version=row['version'], flavor=flavor):
                    file=folder/f"legacy-{flavor}-{row['version']}.properties"
                    data=file.read_text(encoding='ascii').encode('ascii')
                    self.assertEqual(hashlib.sha256(data).hexdigest(),row[flavor+'_sha256'])

    def test_legacy_fabric_requires_matching_intermediary(self):
        from unittest.mock import patch
        binding = {'root':'installed', 'version':'renamed', 'control_backend':'auto'}
        env = {'minecraft':'1.8.5','loader':'fabric','loader_version':'0.19.3'}
        with patch('aetherloom.environment.describe',return_value=env), patch('aetherloom.launcher.manifest') as manifest:
            manifest.return_value={'libraries':[{'name':'net.legacyfabric:intermediary:1.8.5'}]}
            self.assertEqual(select_backend(binding),'agent')
            manifest.return_value={'libraries':[{'name':'net.legacyfabric:intermediary:1.8.6'}]}
            with self.assertRaisesRegex(ValueError,'Intermediary'):
                select_backend(binding)

    def test_historical_aliases_use_exact_raw_client_and_thread_hook(self):
        import hashlib
        from aetherloom.vanilla_control import CALAMUS_VANILLA_RELEASES, FABRIC_114_RELEASES
        folder=Path(__file__).resolve().parents[1]/'agent/resources'
        records=json.loads((folder/'HISTORICAL-MAPPINGS-SOURCE.json').read_text(encoding='utf-8'))['versions']
        self.assertEqual({row['version'] for row in records},CALAMUS_VANILLA_RELEASES|FABRIC_114_RELEASES)
        for row in records:
            version=row['version']
            self.assertEqual('fabric_sha256' in row, version in FABRIC_114_RELEASES)
            for flavor in ('vanilla','fabric'):
                if flavor+'_sha256' not in row:
                    continue
                with self.subTest(version=version, flavor=flavor):
                    file=folder/f'legacy-{flavor}-{version}.properties'
                    data=file.read_text(encoding='ascii')
                    self.assertEqual(hashlib.sha256(data.encode('ascii')).hexdigest(),row[flavor+'_sha256'])
                    properties=dict(line.split('=',1) for line in data.splitlines())
                    client=properties['class.net.minecraft.client.Minecraft']
                    self.assertIn(client+'.legacyClientTick',properties)

    def test_legacy_name_identity_cannot_be_reassigned(self):
        from aetherloom.vanilla_control import name_data_identity
        self.assertEqual(name_data_identity({'name':'host','uuid':offline_uuid('host')},'1.7.5'),'host')
        self.assertIsNone(name_data_identity({'name':'Host'},'1.7.6'))
        for binding in ({'name':'Host'}, {'name':'host','uuid':offline_uuid('other')},
                        {'name':'host','game_account':'test'}):
            with self.assertRaises(ValueError):
                name_data_identity(binding,'1.7.5')
