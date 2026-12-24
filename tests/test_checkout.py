"""Regression coverage for the separation of local saves and online checkouts."""
import hashlib
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import URLError

from aetherloom.cloud import CloudWorld, retry_transfer
from aetherloom.checkout import checkout_marker, checkout_path
from aetherloom.maintenance import collect
from aetherloom.store import Authority
from aetherloom.timeline import history
from aetherloom.worlds import discover


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.run = self.root / 'Infinite Random III'
        self.world = self.run / 'saves' / 'random_infinity2'
        self.world.mkdir(parents=True)
        (self.world / 'level.dat').write_bytes(b'original')
        (self.world / 'region.mca').write_bytes(b'x' * 262144 + b'y')
        self.store = Authority(self.root / 'server')
        self.room = self.store.create('owner')
        self.target = self.world.parent / ('Aetherloom-' + self.room)
        self.cache = self.root / 'cache'
        self.cloud = CloudWorld(self.api, self.cache, workers=1)
        self.lost_put = self.lost_commit = False
        self.puts = []
        self.gets = []

    def api(self, path, body=None, **kwargs):
        if path.endswith('/head'):
            return self.head
        if path.endswith('/missing'):
            return {'missing':[h for h in body['hashes'] if not self.blob(h).exists()]}
        if '/blobs/' in path:
            digest = path.rsplit('/',1)[1]
            if body is None:
                self.gets.append(digest)
                return self.blob(digest).read_bytes()
            self.puts.append(digest)
            if self.lost_put:
                self.lost_put = False
                raise URLError(ssl.SSLEOFError('EOF occurred in violation of protocol'))
            self.assertEqual(digest, self.store.put_blob(body))
            return {}
        if path.endswith('/commit'):
            vid = self.store.commit(self.room, 'owner', **body)
            self.head = dict(version=vid, manifest=body['manifest'])
            if self.lost_commit:
                self.lost_commit = False
                raise URLError(ssl.SSLEOFError('lost receipt'))
            return self.head
        raise AssertionError(path)

    def blob(self, digest):
        return self.store.root / 'blobs' / digest[:2] / digest

    def upload(self, world, prepare=None):
        lease = self.store.claim(self.room, 'owner')
        credentials = {k:lease[k] for k in ('token','epoch')}
        return self.cloud.upload(self.room,world,credentials,lease['head'],prepare=prepare)

    @patch('aetherloom.cloud.time.sleep')
    def test_publication_is_read_only_even_if_repair_and_transport_change_state(self, _sleep):
        def prepare(scratch):
            self.assertFalse((scratch/'region.mca').exists())
            (scratch/'level.dat').write_bytes(b'repaired')
            (scratch/'playerdata').mkdir()
            (scratch/'playerdata/u.dat').write_bytes(b'inventory')
        self.lost_put = self.lost_commit = True
        version = self.upload(self.world,prepare)
        self.assertEqual(version,self.head['version'])
        self.assertEqual(len(self.puts),5)
        self.assertEqual({p.name for p in self.world.iterdir()},{'level.dat','region.mca'})
        self.assertEqual((self.world/'level.dat').read_bytes(),b'original')
        self.cloud.download(self.room,self.target,expected=version)
        self.assertEqual((self.target/'level.dat').read_bytes(),b'repaired')
        self.assertEqual((self.target/'playerdata/u.dat').read_bytes(),b'inventory')
        self.assertEqual([x['folder'] for x in discover(self.run)],[self.world.name])
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM versions').fetchone()[0],1)

    def test_named_checkout_keeps_existing_paths_and_rejects_unmarked_saves(self):
        server = "https://example.invalid"
        self.cloud.api = Mock(side_effect=self.api, url=server)
        self.upload(self.world)
        title = "极地 / 探险"
        occupied = checkout_path(self.run, self.room, server, title)
        occupied.mkdir()
        (occupied / "level.dat").write_bytes(b"singleplayer")
        with self.assertRaisesRegex(ValueError, "禁止覆盖"):
            self.cloud.download(self.room, occupied, checkout_name=title)
        self.assertEqual((occupied / "level.dat").read_bytes(), b"singleplayer")
        world = checkout_path(self.run, self.room, server, title)
        self.assertEqual(world.name, occupied.name + " (2)")
        self.cloud.download(self.room, world, checkout_name=title)
        self.assertEqual(checkout_marker(world)["room"], self.room)
        self.assertNotIn(self.room, world.name)
        self.assertEqual(checkout_path(self.run, self.room, server, "房间已改名"), world)
        self.assertNotIn(world.name, [row["folder"] for row in discover(self.run)])
        moved = world.with_name("手动修改过的目录")
        world.rename(moved)
        self.assertEqual(checkout_path(self.run, self.room, server, title), moved)
        self.assertNotIn(moved.name, [row["folder"] for row in discover(self.run)])

    def test_legacy_checkout_renames_in_place_after_recovery(self):
        self.upload(self.world)
        self.cloud.download(self.room, self.target)
        server = "https://example.invalid"
        pending = self.target / ".aetherloom/pending-session.json"
        pending.write_text("{}")
        self.assertEqual(checkout_path(self.run, self.room, server, "极地"), self.target)
        pending.unlink()
        modern = checkout_path(self.run, self.room, server, "极地")
        self.assertTrue(modern.name.startswith("Aetherloom - 极地 - "))
        self.assertFalse(self.target.exists())
        self.assertEqual((modern / "level.dat").read_bytes(), b"original")
        self.assertEqual(checkout_marker(modern)["name"], "极地")

    def test_repeated_handoffs_use_one_checkout_and_three_deduplicated_versions(self):
        self.upload(self.world)
        self.cloud.download(self.room,self.target)
        for i in range(5):
            self.puts.clear()
            self.gets.clear()
            (self.target/'level.dat').write_bytes(bytes([i]))
            self.upload(self.target)
            self.assertEqual(len(self.puts),1)
            (self.target/'stale').write_bytes(b'old')
            (self.target/'level.dat').write_bytes(b'unpublished')
            self.cloud.download(self.room,self.target)
            self.assertEqual(len(self.gets),1)
            self.assertEqual((self.target/'level.dat').read_bytes(),bytes([i]))
            self.assertFalse((self.target/'stale').exists())
        self.assertFalse(list((self.target/'.aetherloom/backups').glob('*')))
        self.assertFalse(list((self.target/'.aetherloom/staging').glob('*')))
        self.assertFalse(list((self.cache/'blobs').glob('*/*')))
        self.assertEqual(list(self.world.parent.glob('Aetherloom-*')),[self.target])
        collect(self.store,grace=0)
        with self.store.connect() as c:
            versions=history(c,self.room,self.store.clock())
            self.assertEqual(sum(v['protected'] for v in versions.values()),3)
        self.assertEqual(len(list((self.store.root/'blobs').glob('*/*'))),5)
        self.assertTrue(self.blob(hashlib.sha256(b'x'*262144).hexdigest()).exists())

    @patch('aetherloom.cloud.time.sleep')
    def test_disconnection_exhaustion_and_certificate_failure(self, sleep):
        def broken(*args,**kwargs):
            raise URLError(ssl.SSLEOFError())
        with self.assertRaises(ConnectionError):
            retry_transfer(broken,'/missing')
        self.assertEqual(sleep.call_count,4)
        def certificate(*args,**kwargs):
            raise URLError(ssl.SSLCertVerificationError())
        with self.assertRaises(URLError):
            retry_transfer(certificate,'/missing')
        self.assertEqual(sleep.call_count,4)

    def test_wrong_version_never_replaces_pending_progress(self):
        self.upload(self.world)
        self.cloud.download(self.room,self.target)
        pending=self.target/'.aetherloom/pending-session.json'
        pending.write_text('{}')
        (self.target/'level.dat').write_bytes(b'unsent')
        with self.assertRaises(ValueError):
            self.cloud.download(self.room,self.target,expected='stale')
        self.assertTrue(pending.exists())
        self.assertEqual((self.target/'level.dat').read_bytes(),b'unsent')

    def test_legacy_source_is_visible_only_with_matching_binding(self):
        from aetherloom.worlds import migrate_publications
        import json
        marker=self.world/'.aetherloom'
        marker.mkdir()
        (marker/'cloud-world.json').write_text(json.dumps({'room':self.room}))
        binding=dict(world=str(self.world),run=str(self.run))
        data={'room_bindings':{self.room:binding}}
        self.assertEqual(discover(self.run),[])
        migrate_publications(data)
        self.assertEqual(binding['world'],str(self.target))
        def scan():
            return discover(self.run,[binding['world']],data['published_sources'])
        self.assertEqual(len(scan()),1)
        (marker/'pending-session.json').write_text('{}')
        self.assertEqual(scan(),[])
        self.assertTrue((marker/'cloud-world.json').exists())

    def test_interrupted_replacement_rolls_back_and_retries_in_place(self):
        self.upload(self.world)
        self.cloud.download(self.room,self.target)
        (self.target/'level.dat').write_bytes(b'unsent')
        (self.target/'stale').write_bytes(b'old')
        def interrupt(progress):
            if progress['stage']=='apply' and progress['done']:
                raise OSError('storage interrupted')
        self.cloud.on_progress=interrupt
        with self.assertRaisesRegex(OSError,'storage interrupted'):
            self.cloud.download(self.room,self.target)
        self.assertEqual((self.target/'level.dat').read_bytes(),b'unsent')
        self.assertEqual((self.target/'stale').read_bytes(),b'old')
        self.assertFalse((self.target/'.aetherloom/incomplete').exists())
        self.cloud.on_progress=None
        self.cloud.download(self.room,self.target)
        self.assertEqual((self.target/'level.dat').read_bytes(),b'original')
