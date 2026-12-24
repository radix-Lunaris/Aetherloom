import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from aetherloom.managed_cleanup import scan, process
from aetherloom.checkout import mark_checkout
from aetherloom.server import add_user, create_app


class Authority:
    url = "https://example.invalid"
    def __init__(self):
        self.deleted = set()

    def __call__(self, path, body, **kwargs):
        assert path == "/api/managed-worlds/retired"
        return {"retired": [r for r in body["rooms"] if r in self.deleted]}


class CleanupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.root = self.home / "game"
        self.run = self.root / "versions" / "Infinite Random III"
        self.api = Authority()
        self.room = "a"*32
        self.api.deleted.add(self.room)
        self.data = {"game_roots":[str(self.root)]}

    def make(self, run, room, server=None):
        world = run / "saves" / ("Aetherloom-"+room)
        mark = world / ".aetherloom"
        mark.mkdir(parents=True)
        (world/"level.dat").write_bytes(b"\x0a\x00\x00\x08\x00\x09LevelName\x00\x04Test\x00")
        (world/"icon.png").write_bytes(b"test")
        (mark/"cloud-world.json").write_text(json.dumps({"room":room, **({"server":server} if server else {})}))
        return world

    def scan(self):
        return scan(self.api, self.data, lambda value:"cover")

    def test_exact_id_and_registered_instances_only(self):
        self.make(self.root, self.room)
        self.make(self.run, self.room)
        self.make(self.home/"unknown", self.room)
        self.make(self.root/"versions"/"wrong", self.room, "https://another.invalid")
        self.make(self.run, "b"*32)
        self.make(self.run, "c"*32).rename(self.run/"saves"/"local source")
        broken = self.make(self.run, "d"*32)
        (broken/".aetherloom/cloud-world.json").write_text(json.dumps({"room":self.room}))
        self.assertEqual({v["instance"] for v in self.scan()[1]}, {"Infinite Random III","game"})
        self.assertEqual(len(self.scan()[1]),2)

    def test_named_checkout_is_found_via_marker(self):
        world = self.make(self.run, self.room)
        renamed = world.with_name("北方世界 - 2026-12-20")
        mark_checkout(world, self.room, self.api.url, "北方世界")
        world.rename(renamed)
        _, rows = self.scan()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "北方世界")
        self.assertEqual(rows[0]["path"], str(renamed))
        self.assertGreater(rows[0]["last_played"], 0)

    def test_crc_export_then_remove_only_selected(self):
        world=self.make(self.run,self.room)
        keep=self.make(self.root,self.room)
        items, rows=self.scan()
        row=next(x for x in rows if x["instance"]==self.run.name)
        self.assertEqual(row["cover"],"cover")
        updates=[]
        target=Path(process(self.api,items[row["key"]],self.home,updates.append))
        self.assertFalse(world.exists())
        self.assertTrue(keep.is_dir())
        self.assertIn(self.run.name,target.name)
        self.assertNotIn(self.room,target.name)
        self.assertEqual(updates[-1],1)
        with zipfile.ZipFile(target) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()),{"level.dat","icon.png"})

    def test_pending_failure_and_stale_selection_keep_source(self):
        world=self.make(self.run,self.room)
        (world/".aetherloom/pending-session.json").write_text("{}")
        item=next(iter(self.scan()[0].values()))
        with self.assertRaises(ValueError):
            process(self.api,item,None,lambda x:None)
        with self.assertRaises(ValueError):
            process(self.api,item,world,lambda x:None)
        with patch.object(zipfile.ZipFile,"testzip",return_value="level.dat"), self.assertRaises(ValueError):
            process(self.api,item,self.home,lambda x:None)
        self.assertEqual(list(self.home.glob("*.zip")),[])
        (world/"changed").touch()
        with self.assertRaises(ValueError):
            process(self.api,item,self.home,lambda x:None)
        self.assertTrue((world/"level.dat").is_file())

    def test_recheck_before_delete(self):
        world=self.make(self.run,self.room)
        item=next(iter(self.scan()[0].values()))
        self.api.deleted.clear()
        with self.assertRaises(ValueError):
            process(self.api,item,None,lambda x:None)
        self.assertTrue(world.is_dir())
        self.api.deleted.add(self.room)
        process(self.api,item,None,lambda x:None)
        self.assertFalse(world.exists())

    def test_only_purged_known_ids_returned(self):
        app=create_app(self.home/"server")
        add_user(app.state.store,"master","password","root")
        add_user(app.state.store,"guest","password","player")
        with TestClient(app) as c:
            def login(name):
                token=c.post("/api/login",json={"username":name,"password":"password"}).json()["token"]
                return {"Authorization":"Bearer "+token}
            root=login("master")
            guest=login("guest")
            room=c.post("/api/rooms",headers=root,json={"name":"Original"}).json()["id"]
            url="/api/rooms/"+room
            endpoint="/api/managed-worlds/retired"
            def lookup():
                return c.post(endpoint,headers=guest,json={"rooms":[room,self.room]}).json()["retired"]
            self.assertNotEqual(c.post(endpoint,json={"rooms":[room]}).status_code,200)
            self.assertEqual(c.post(endpoint,headers=guest,json={"rooms":["../saves"]}).status_code,400)
            self.assertEqual(c.patch(url,headers=root,json={"name":"Renamed"}).status_code,200)
            self.assertEqual(lookup(),[])
            self.assertEqual(c.delete(url,headers=root).status_code,200)
            self.assertEqual(lookup(),[])
            self.assertEqual(c.post(url+"/purge",headers=root,json={}).status_code,200)
            self.assertEqual(lookup(),[room])
