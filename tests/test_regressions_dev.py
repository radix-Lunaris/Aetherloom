import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from aetherloom.server import add_user, create_app
from aetherloom.store import Authority
from aetherloom.sync import materialize, snapshot
from aetherloom.web_desktop import Desktop


class WorldSafetyRegressionTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "Windows directory junction regression")
    def test_materialize_rejects_junction_without_overwriting_target(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            (source / "a").mkdir(parents=True)
            (source / "b").mkdir()
            (source / "a/file.txt").write_bytes(b"A")
            (source / "b/file.txt").write_bytes(b"B")
            store = Authority(root / "store")
            manifest = snapshot(source, store)
            destination = root / "destination"
            (destination / "b").mkdir(parents=True)
            (destination / "b/file.txt").write_bytes(b"B")
            linked = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(destination / "a"), str(destination / "b")], capture_output=True)
            if linked.returncode:
                self.skipTest("Cannot create a directory junction in this environment")
            with self.assertRaisesRegex(ValueError, "链接|重解析"):
                materialize(destination, manifest, store)
            self.assertEqual((destination / "b/file.txt").read_bytes(), b"B")
            self.assertFalse((destination / ".aetherloom/incomplete").exists())

    def test_desktop_prune_action_really_creates_copy(self):
        from aetherloom.vendor.mcsync.chunk_prune import ChunkVerdict, PruneReport, RegionReport
        with tempfile.TemporaryDirectory() as directory:
            world = Path(directory) / "source"
            (world / "region").mkdir(parents=True)
            (world / "level.dat").write_bytes(b"world")
            region = world / "region/r.0.0.mca"
            region.write_bytes(b"terrain")
            report = PruneReport(regions=[RegionReport(str(region), kind="region", prune=1, verdicts={1: ChunkVerdict(1, reason="prune")})])
            desktop = Desktop.__new__(Desktop)
            desktop._world_path = lambda _body: world
            desktop._note = Mock()
            desktop._work = lambda function, done: (lambda result: (done(result), result)[1])(function())
            with patch("aetherloom.world_prune.chunk_prune.scan", return_value=report), patch("aetherloom.world_prune.chunk_prune.parse_region", return_value=RegionReport("", verdicts={1: ChunkVerdict(1, data=b"data")})):
                desktop._prune({"threshold": 1, "copy": True})
            copies = list(world.parent.glob("Aetherloom-Pruned-*"))
            self.assertEqual(len(copies), 1)
            self.assertTrue(copies[0].is_dir())
            self.assertEqual(region.read_bytes(), b"terrain")
            self.assertFalse((copies[0] / "region/r.0.0.mca").exists())


class PasswordBudgetRegressionTests(unittest.TestCase):
    def test_personal_password_endpoint_shares_monthly_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(directory)
            add_user(app.state.store, "player", "password-0", "player")
            statuses = []
            with TestClient(app) as client:
                current = "password-0"
                for index in range(1, 7):
                    token = client.post("/api/login", json={"username": "player", "password": current}).json()["token"]
                    following = f"password-{index}"
                    response = client.post("/api/me/password", headers={"Authorization": "Bearer " + token}, json={"current_password": current, "password": following})
                    statuses.append(response.status_code)
                    current = following
            self.assertEqual(statuses, [200, 200, 200, 200, 200, 429])

    def test_budget_is_shared_in_both_directions(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(directory)
            add_user(app.state.store, "player", "password-0", "player")
            with TestClient(app) as client:
                current = "password-0"
                for index in (1, 2, 3, 4):
                    token = client.post("/api/login", json={"username": "player", "password": current}).json()["token"]
                    following = f"password-{index}"
                    response = client.patch("/api/me", headers={"Authorization": "Bearer " + token}, json={"password": following})
                    self.assertEqual(response.status_code, 200)
                    current = following
                token = client.post("/api/login", json={"username": "player", "password": current}).json()["token"]
                response = client.post("/api/me/password", headers={"Authorization": "Bearer " + token}, json={"current_password": current, "password": "password-5"})
                self.assertEqual(response.status_code, 200)
                token = client.post("/api/login", json={"username": "player", "password": "password-5"}).json()["token"]
                response = client.patch("/api/me", headers={"Authorization": "Bearer " + token}, json={"password": "password-6"})
                self.assertEqual(response.status_code, 429)


if __name__ == "__main__":
    unittest.main()
