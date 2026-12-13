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
            with TestClient(app, headers={"X-Aetherloom-Version":__import__("aetherloom").__version__}) as client:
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
            with TestClient(app, headers={"X-Aetherloom-Version":__import__("aetherloom").__version__}) as client:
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

    def test_account_suspensions_revoke_sessions_and_expire_without_reviving_them(self):
        with tempfile.TemporaryDirectory() as directory:
            app=create_app(directory)
            store=app.state.store
            add_user(store,"root","root-password","root")
            add_user(store,"player","player-password","player")
            with TestClient(app, headers={"X-Aetherloom-Version":__import__("aetherloom").__version__}) as client:
                root={"Authorization":"Bearer "+client.post("/api/login",json={"username":"root","password":"root-password"}).json()["token"]}
                credentials={"username":"player","password":"player-password"}
                old={"Authorization":"Bearer "+client.post("/api/login",json=credentials).json()["token"]}
                endpoint="/api/users/player"
                self.assertEqual(client.patch(endpoint,headers=root,json={"disabled":True,"ban_minutes":0}).status_code,400)
                self.assertEqual(client.get("/api/me",headers=old).status_code,200)
                self.assertEqual(client.patch(endpoint,headers=root,json={"disabled":True,"ban_minutes":65,"ban_reason":"reason <test>"}).status_code,200)
                self.assertEqual(client.get("/api/rooms",headers=old).status_code,401)
                denied=client.post("/api/login",json=credentials)
                self.assertEqual(denied.status_code,403)
                detail=denied.json()["detail"]
                self.assertEqual((detail["code"],detail["reason"]),("account_banned","reason <test>"))
                self.assertIsInstance(detail["expires_at"],int)
                wrong=client.post("/api/login",json={**credentials,"password":"wrong"})
                self.assertEqual(wrong.status_code,401)
                self.assertNotIn("reason <test>",wrong.text)
                with store.connect() as db:
                    db.execute("UPDATE account_bans SET expires=1 WHERE name='player'")
                listing=next(row for row in client.get("/api/users",headers=root).json() if row["name"]=="player")
                self.assertEqual((listing["disabled"],listing["ban_expires_at"]),(0,None))
                self.assertEqual(client.get("/api/me",headers=old).status_code,401)
                self.assertEqual(client.post("/api/login",json=credentials).status_code,200)

                self.assertEqual(client.patch(endpoint,headers=root,json={"disabled":True}).status_code,200)
                permanent=client.post("/api/login",json=credentials).json()["detail"]
                self.assertEqual((permanent["reason"],permanent["expires_at"]),("",None))
                self.assertEqual(client.patch(endpoint,headers=root,json={"disabled":False}).status_code,200)
                self.assertEqual(client.post("/api/login",json=credentials).status_code,200)
                self.assertEqual(client.delete(endpoint,headers=root).status_code,200)
                deleted=client.post("/api/login",json=credentials)
                self.assertEqual((deleted.status_code,deleted.json()["detail"]),(401,"账号不存在"))

    def test_banned_host_can_commit_only_the_existing_lease(self):
        with tempfile.TemporaryDirectory() as directory:
            app = create_app(directory)
            store = app.state.store
            for name, role in (("root", "root"), ("host", "player"), ("peer", "player")):
                add_user(store, name, "pass-1234", role)
            with TestClient(app, headers={"X-Aetherloom-Version":__import__("aetherloom").__version__}) as client:
                def login(name):
                    result = client.post("/api/login", json={"username":name,"password":"pass-1234"})
                    return {"Authorization":"Bearer " + result.json()["token"]}

                root, host, peer = [login(name) for name in ("root", "host", "peer")]
                room = client.post("/api/rooms", headers=host, json={}).json()["id"]
                path = f"/api/rooms/{room}"
                client.post(path+"/join", headers=peer, json={}).raise_for_status()
                lease = client.post(path+"/claim", headers=host, json={}).json()
                client.post(path+"/ready", headers=host, json=lease).raise_for_status()
                scope = {**host, "X-Lease":lease["token"], "X-Epoch":str(lease["epoch"])}
                client.patch("/api/users/host", headers=root,
                             json={"disabled":True, "ban_minutes":30, "ban_reason":"规则测试"}).raise_for_status()

                notice = client.get("/api/me", headers=host)
                self.assertEqual(notice.status_code,401)
                self.assertEqual(notice.json()["detail"]["reason"],"规则测试")
                self.assertEqual(client.get(path+"/head", headers=scope).status_code,401)
                self.assertEqual(client.post(path+"/ready", headers=scope, json=lease).status_code,401)
                self.assertEqual(client.post(path+"/recoveries/start", headers=scope).status_code,401)
                self.assertEqual(client.post(path+"/missing", headers=scope, json={"recovery":"x"}).status_code,401)
                self.assertEqual(client.post(path+"/claim", headers=peer, json={}).status_code,409)

                renewed = client.post(path+"/renew", headers=scope, json=lease)
                self.assertEqual(renewed.json()["ban"],notice.json()["detail"])
                client.post(path+"/uploading", headers=scope, json=lease).raise_for_status()
                data = b"verified world data"
                digest = hashlib.sha256(data).hexdigest()
                missing = client.post(path+"/missing", headers=scope, json={"lease":lease,"hashes":[digest]})
                self.assertEqual(missing.json()["missing"],[digest])
                client.put(path+"/blobs/"+digest, headers=scope, content=data).raise_for_status()
                manifest = {"level.dat":{"size":len(data),"pieces":[[0,len(data),digest]]}}
                body = {**lease, "parent":lease["head"], "manifest":manifest}
                result = client.post(path+"/commit", headers=scope, json=body)
                result.raise_for_status()
                self.assertEqual(client.get(path+"/head", headers=peer).json()["version"],result.json()["version"])
                self.assertIn(client.post(path+"/commit", headers=scope, json=body).status_code,(401,409))
                client.post(path+"/claim", headers=peer, json={}).raise_for_status()

    def test_activity_is_counted_at_password_login_and_root_stays_first(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory,patch.dict("os.environ",{"AETHERLOOM_TRUSTED_PROXY_IPS":"172.18.0.1"}):
            app=create_app(directory)
            store=app.state.store
            add_user(store,"zzzroot","root-password","root")
            def credentials(name):return {"username":name,"password":"root-password"}
            def login(client,name,headers=None):
                token=client.post("/api/login",json=credentials(name),headers=headers).json()["token"]
                return {"Authorization":"Bearer "+token}
            with TestClient(app,client=("172.18.0.1",12345)) as proxy,TestClient(app,client=("198.51.100.7",12345)) as direct:
                root=login(proxy,"zzzroot",{"X-Aetherloom-Client-IP":"203.0.113.9"})
                proxy.post("/api/users",headers=root,json={**credentials("alpha"),"role":"player"}).raise_for_status()
                first=login(proxy,"alpha",{"X-Aetherloom-Client-IP":"2001:db8::9"})
                logged=proxy.get("/api/users",headers=root).json()
                self.assertEqual([item["name"] for item in logged],["zzzroot","alpha"])
                row=logged[1]
                self.assertTrue(row["online"])
                self.assertEqual((row["created_by"],row["login_count"],row["last_ip"]),("zzzroot",1,"2001:db8::9"))
                self.assertIsInstance(row["created_at"],int)
                self.assertIsInstance(row["last_login"],int)
                proxy.post("/api/login",json={**credentials("alpha"),"password":"bad"})
                second=login(direct,"alpha",{"X-Aetherloom-Client-IP":"192.0.2.1"})
                proxy.post("/api/logout",headers=first).raise_for_status()
                row=proxy.get("/api/users",headers=root).json()[1]
                self.assertTrue(row["online"])
                self.assertEqual((row["login_count"],row["last_ip"]),(2,"198.51.100.7"))
                proxy.post("/api/logout",headers=second).raise_for_status()
                self.assertFalse(proxy.get("/api/users",headers=root).json()[1]["online"])
                direct.headers.clear()
                login(direct,"alpha")
                monitor=app.state.session_presence
                mark=monitor.clock()
                monitor.clock=lambda:mark+monitor.ttl+1
                self.assertFalse(proxy.get("/api/users",headers=root).json()[1]["online"])
                proxy.patch("/api/users/alpha",headers=root,json={"username":"beta"}).raise_for_status()
                renamed=proxy.get("/api/users",headers=root).json()[1]
                self.assertEqual((renamed["name"],renamed["login_count"],renamed["created_by"]),("beta",3,"zzzroot"))

    def test_account_creation_backfills_only_supported_audit_history(self):
        from aetherloom.management import audit, backfill_activity
        with tempfile.TemporaryDirectory() as directory:
            store=create_app(directory).state.store
            add_user(store,"legacy","a-password","player")
            add_user(store,"renamed","a-password","player")
            with store.connect() as db:
                db.execute("DELETE FROM account_activity")
                audit(db,"operator","create_user","original")
                audit(db,"operator","edit_user","original",{"new_name":"renamed"})
                db.execute("UPDATE audit SET created=1700000000")
            backfill_activity(store)
            with store.connect() as db:
                rows={r["name"]:r for r in db.execute("SELECT * FROM account_activity").fetchall()}
            self.assertIsNone(rows["legacy"]["created_at"])
            self.assertIsNone(rows["legacy"]["created_by"])
            self.assertEqual(rows["legacy"]["login_count"],0)
            self.assertEqual(rows["renamed"]["created_by"],"operator")
            self.assertIsInstance(rows["renamed"]["created_at"],int)

    def test_root_avatar_is_default_and_exclusive(self):
        with tempfile.TemporaryDirectory() as directory:
            app=create_app(directory)
            add_user(app.state.store,"root","root-password","root")
            add_user(app.state.store,"player","player-password","player")
            with TestClient(app, headers={"X-Aetherloom-Version":__import__("aetherloom").__version__}) as client:
                def auth(name):
                    session=client.post("/api/login",json={"username":name,"password":name+"-password"}).json()
                    return {"Authorization":"Bearer "+session["token"]}
                root,player=auth("root"),auth("player")
                self.assertEqual(client.get("/api/me",headers=root).json()["avatar"],"root")
                preset={"nickname":"","email":"","avatar":"root"}
                self.assertEqual(client.put("/api/me/profile",headers=player,json=preset).status_code,400)
                self.assertEqual(client.put("/api/me/profile",headers=root,json={**preset,"avatar":"grass"}).json()["avatar"],"grass")
                self.assertEqual(client.put("/api/me/profile",headers=root,json=preset).json()["avatar"],"root")

    def test_auth_roles_and_lease_upload(self):
        with tempfile.TemporaryDirectory() as d:
            app=create_app(d);s=app.state.store
            add_user(s,"root","a-long-root-password","root")
            with TestClient(app, headers={"X-Aetherloom-Version":__import__("aetherloom").__version__}) as c:
                self.assertEqual(c.get("/api/rooms").status_code,401)
                self.assertEqual(c.post("/api/login",json={"username":"root","password":"wrong"}).status_code,401)
                token=c.post("/api/login",json={"username":"root","password":"a-long-root-password"}).json()["token"]
                headers={"Authorization":"Bearer "+token}
                self.assertEqual(c.post("/api/users",headers=headers,json={"username":"friend","password":"another-password","role":"player"}).status_code,200)
                f=c.post("/api/login",json={"username":"friend","password":"another-password"}).json()["token"]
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

