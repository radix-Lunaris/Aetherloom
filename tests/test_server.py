import hashlib
from pathlib import Path
import tempfile
import unittest
try:
    from fastapi.testclient import TestClient
    from aetherloom.server import create_app, add_user
    AVAILABLE=True
except ImportError:
    AVAILABLE=False

@unittest.skipUnless(AVAILABLE,"Install server dependencies")
class ServerTests(unittest.TestCase):
    def test_expired_preparing_room_is_recoverable_without_losing_lease_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            app=create_app(d)
            store=app.state.store
            add_user(store,"host","test-password","player")
            with TestClient(app) as client:
                session=client.post("/api/login",json={"username":"host","password":"test-password"}).json()
                headers={"Authorization":"Bearer "+session["token"]}
                room=client.post("/api/rooms",headers=headers,json={"name":"for test"}).json()["id"]
                lease=client.post(f"/api/rooms/{room}/claim",headers=headers,json={}).json()
                self.assertEqual(client.get("/api/rooms",headers=headers).json()[0]["state"],"preparing")
                with store.connect() as connection:
                    connection.execute("UPDATE rooms SET expires=1 WHERE id=?",(room,))
                self.assertEqual(client.get("/api/rooms",headers=headers).json()[0]["state"],"recovery_required")
                self.assertEqual(client.post(f"/api/rooms/{room}/claim",headers=headers,json={}).status_code,409)
                recovered=client.post(f"/api/rooms/{room}/claim",headers=headers,json={"confirm_recovery":True})
                self.assertEqual(recovered.status_code,200)
                self.assertEqual(recovered.json()["epoch"],lease["epoch"]+1)

    def test_room_playing_is_scoped_to_live_game_stream_and_preserves_join_state(self):
        import time
        from aetherloom.relay import Pair

        with tempfile.TemporaryDirectory() as directory:
            app = create_app(directory)
            add_user(app.state.store, "host", "test-password", "player")
            with TestClient(app) as client:
                login = client.post("/api/login", json={"username": "host", "password": "test-password"}).json()
                headers = {"Authorization": "Bearer "+login["token"]}
                room = client.post("/api/rooms", headers=headers, json={}).json()["id"]
                lease = client.post(f"/api/rooms/{room}/claim", headers=headers, json={}).json()
                client.post(f"/api/rooms/{room}/ready", headers=headers,
                            json={key: lease[key] for key in ("token", "epoch")}).raise_for_status()

                def room_status():
                    result = client.get("/api/rooms", headers=headers).json()[0]
                    self.assertEqual(result["state"], "ready")
                    return result["playing"]

                pair = Pair(room, lease["epoch"]-1, "host", "guest", channel="network")
                pair.reports = {actor: {"time": time.time(), "active_path": "direct"} for actor in ("host", "guest")}
                app.state.relay.pairs[pair.sid] = pair
                self.assertFalse(room_status())
                pair.channel = "data"
                self.assertFalse(room_status())
                pair.epoch = lease["epoch"]
                self.assertTrue(room_status())
                pair.reports["guest"]["time"] -= 15
                self.assertFalse(room_status())
                pair.reports["guest"]["time"] = time.time()
                pair.reports["guest"]["active_path"] = "relay"
                pair.reports["host"]["active_path"] = "relay"
                self.assertFalse(room_status())
                pair.ends.update(host=object(), player=object())
                self.assertTrue(room_status())
                pair.ends.clear()
                self.assertFalse(room_status())

    def test_auth_roles_and_lease_upload(self):
        with tempfile.TemporaryDirectory() as d:
            app=create_app(d);s=app.state.store
            add_user(s,"root","a-long-root-password","root")
            with TestClient(app) as c:
                self.assertEqual(c.get("/api/rooms").status_code,401)
                self.assertEqual(c.post("/api/login",json={"username":"root","password":"wrong"}).status_code,401)
                token=c.post("/api/login",json={"username":"root","password":"a-long-root-password"}).json()["token"]
                headers={"Authorization":"Bearer "+token}
                self.assertEqual(c.post("/api/users",headers=headers,json={"username":"friend","password":"another-long-password","role":"player"}).status_code,200)
                f=c.post("/api/login",json={"username":"friend","password":"another-long-password"}).json()["token"]
                self.assertEqual(c.get("/api/status",headers={"Authorization":"Bearer "+f}).status_code,200)
                room=c.post("/api/rooms",headers=headers).json()["id"]
                lease=c.post(f"/api/rooms/{room}/claim",headers=headers,json={}).json()
                data=b"saved world";h=hashlib.sha256(data).hexdigest()
                upload=dict(headers,**{"X-Lease":lease["token"],"X-Epoch":str(lease["epoch"])})
                self.assertEqual(c.put(f"/api/rooms/{room}/blobs/{h}",headers=upload,content=b"bad").status_code,400)
                self.assertEqual(c.put(f"/api/rooms/{room}/blobs/{h}",headers=upload,content=data).status_code,200)
                body=dict(lease,parent=None,manifest={"level.dat":{"size":len(data),"pieces":[[0,len(data),h]]}})
                body.pop("head")
                self.assertEqual(c.post(f"/api/rooms/{room}/commit",headers=headers,json=body).status_code,200)
                self.assertEqual(c.post(f"/api/rooms/{room}/renew",headers=headers,json={"token":lease["token"],"epoch":lease["epoch"]}).status_code,409)
                self.assertEqual(c.post("/api/logout",headers=headers).status_code,200)
                self.assertEqual(c.get("/api/rooms",headers=headers).status_code,401)

