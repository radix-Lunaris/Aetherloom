import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aetherloom.environment import describe, game_release
from aetherloom.game_control import select_backend
from aetherloom.launcher import empty_native_artifact
from aetherloom.runtime import required_java
from aetherloom.vanilla_control import named_runtime, supports_vanilla_control

ROOT = Path(__file__).resolve().parents[1]


class ReleaseCoverage(unittest.TestCase):
    def test_control_candidates_have_bundled_mappings_or_named_classes(self):
        with (ROOT/'COMPATIBILITY.csv').open(encoding='utf8') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r['minecraft_release'] for r in rows}), len(rows))
        for row in rows:
            version = row['minecraft_release']
            with self.subTest(version=version):
                expected = row['vanilla_control'] != 'dedicated-server-pending'
                self.assertEqual(supports_vanilla_control(version), expected)
                if expected and not named_runtime(version):
                    self.assertTrue(any((ROOT/'agent/resources'/f'{prefix}{version}.properties').is_file()
                                        for prefix in ('vanilla-', 'legacy-vanilla-')))
                if row['fabric_quilt_exact_aliases'] == 'yes':
                    self.assertTrue((ROOT/'agent/resources'/f'fabric-{version}.properties').is_file())

    def test_merged_and_inherited_launcher_profiles(self):
        with tempfile.TemporaryDirectory() as folder:
            def write(name, data):
                sub = Path(folder)/'versions'/name
                sub.mkdir(parents=True)
                (sub/(name+'.json')).write_text(json.dumps(data),encoding='utf8')
            write('27.1', {'javaVersion': {'majorVersion': 27}})
            write('Renamed', {'inheritsFrom':'27.1','libraries':[{'name':'net.fabricmc:fabric-loader:0.20.1'}]})
            self.assertEqual(describe(folder,'Renamed'),dict(minecraft='27.1',loader='fabric',loader_version='0.20.1'))
            write('Merged', {'patches':[{'id':'fabric','version':'0.20.1'},{'id':'game','version':'26.4.1'}],
                             'libraries':[{'name':'org.quiltmc:quilt-loader:0.30.2'}]})
            self.assertEqual(describe(folder,'Merged')['minecraft'],'26.4.1')
            self.assertEqual(describe(folder,'Merged')['loader'],'quilt')
            write('Neo', {'arguments':{'game':['--fml.mcVersion=1.21.1','--fml.neoForgeVersion=21.1.264']}})
            self.assertEqual(describe(folder,'Neo')['minecraft'],'1.21.1')
            self.assertEqual(describe(folder,'Neo')['loader'],'neoforge')
            self.assertEqual(game_release({'libraries':[{'name':'net.legacyfabric:intermediary:1.8.5'}]}),'1.8.5')
            self.assertNotEqual(game_release({'libraries':[{'name':'net.fabricmc:intermediary:0.0.0'}]}),'0.0.0')

    def test_auto_uses_agent_for_forge_and_future_candidates(self):
        binding = dict(root='example',version='custom',control_backend='auto')
        for version in ['26.4.1','27.1','30.2.5']:
            self.assertTrue(named_runtime(version))
            self.assertEqual(required_java(dict(id=version,javaVersion=dict(majorVersion=27))),27)
            for loader in ('vanilla','forge','fabric','quilt','neoforge'):
                with patch('aetherloom.environment.describe',return_value=dict(minecraft=version,loader=loader,loader_version='1')):
                    self.assertEqual(select_backend(binding),'agent')
        with patch('aetherloom.environment.describe',return_value=dict(minecraft='1.20.1',loader='forge',loader_version='47.4.22')):
            self.assertEqual(select_backend(binding),'agent')
        with patch('aetherloom.environment.describe',return_value=dict(minecraft='1.2.5',loader='forge',loader_version='3')):
            with self.assertRaises(ValueError):
                select_backend(binding)

    def test_only_verified_empty_native_carrier_can_be_omitted(self):
        digest=hashlib.sha1(b'PK\x05\x06'+bytes(18)).hexdigest()
        self.assertTrue(empty_native_artifact(dict(size=22,sha1=digest),'natives-windows'))
        self.assertFalse(empty_native_artifact(dict(size=22,sha1=digest),None))
        self.assertFalse(empty_native_artifact(dict(size=22,sha1='0'*40),'natives-windows'))
        self.assertFalse(empty_native_artifact(dict(size=122,sha1=digest),'natives-windows'))
