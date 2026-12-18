import os,tempfile,unittest
from unittest.mock import patch
try:
    from fastapi.testclient import TestClient
    from aetherloom.server import create_app,add_user
    AVAILABLE=True
except ImportError:AVAILABLE=False

@unittest.skipUnless(AVAILABLE,'Install server dependencies')
class PanelTests(unittest.TestCase):
    def test_portrait_assets_and_legacy_keys(self):
        from pathlib import Path
        from hashlib import sha256
        from aetherloom.personal import AVATARS, avatar_for_role
        base=Path(__file__).resolve().parents[1]/"aetherloom"
        self.assertEqual(avatar_for_role("player","initial"),"island")
        self.assertEqual(avatar_for_role("player","root"),"island")
        self.assertEqual(avatar_for_role("root",None),"root")
        self.assertEqual(len(AVATARS[1:]),16)
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"AETHERLOOM_PANEL":"1"}):
            with TestClient(create_app(d)) as client:
                hashes=set()
                for key in (*AVATARS[1:],"root"):
                    name=f"avatar-{key}.png"
                    data=client.get("/"+name).content
                    self.assertEqual(data,(base/"desktop_ui"/name).read_bytes())
                    self.assertEqual(data[:8],bytes.fromhex("89504e470d0a1a0a"))
                    digest=sha256(data).hexdigest()
                    hashes.add(digest)
                    if key=="root":
                        self.assertEqual(digest,"ec5970ff670b687c8dc2e3a0c25b48922998ce72f2ace7c303556c38a2c40029")
                    else:
                        self.assertEqual(avatar_for_role("player",key),key)
                self.assertEqual(len(hashes),17)

    def test_panel_login_and_admin_boundaries(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'AETHERLOOM_PANEL':'1'}):
            app=create_app(d)
            add_user(app.state.store,'root','a-panel-root-password','root')
            add_user(app.state.store,'player','panel-user-pass','player')
            with TestClient(app) as c:
                page=c.get('/')
                self.assertIn('Aetherloom',page.text)
                self.assertIn("frame-ancestors 'none'",page.headers['content-security-policy'])
                self.assertEqual(c.get('/panel.js').status_code,200)
                self.assertEqual(c.get('/panel.css').status_code,200)
                self.assertEqual(c.get('/mark.ico').content[:4],b'\x00\x00\x01\x00')
                self.assertEqual(c.get('/avatar-root.png').status_code,200)
                self.assertEqual(c.get('/docs').status_code,404)
                self.assertEqual(c.get('/openapi.json').status_code,404)
                self.assertEqual(c.get('/api/users').status_code,401)
                p=c.post('/api/login',json={'username':'player','password':'panel-user-pass'}).json()
                self.assertEqual(c.get('/api/users',headers={'Authorization':'Bearer '+p['token']}).status_code,404)
                r=c.post('/api/login',json={'username':'root','password':'a-panel-root-password'}).json()
                result=c.get('/api/users',headers={'Authorization':'Bearer '+r['token']})
                self.assertEqual(result.status_code,200)
                self.assertEqual(result.json()[0]["role"],"root")
                self.assertTrue({"online","login_count","last_login","last_ip","created_at","created_by"}<=set(result.json()[0]))
                player={"Authorization":"Bearer "+p["token"]}
                root={"Authorization":"Bearer "+r["token"]}
                body={"username":"forbidden","password":"a-test-password","role":"player"}
                directory=c.get("/api/account-directory",headers=player).json()
                self.assertEqual([row["name"] for row in directory],["root","player"])
                self.assertEqual(set(directory[0]),{"name","role","nickname","avatar","disabled"})
                self.assertEqual(c.post("/api/users",headers=player,json=body).status_code,404)
                self.assertEqual(c.patch("/api/users/player",headers=player,json={"role":"admin"}).status_code,404)
                self.assertEqual(c.delete("/api/users/player",headers=player).status_code,404)
                self.assertEqual(c.get("/api/panel/settings",headers=player).status_code,403)
                for level in ("view","edit","none"):
                    self.assertEqual(c.put("/api/panel/grants/player",headers=root,json={"access":level}).status_code,200)
                    self.assertEqual(c.get("/api/panel/access",headers=player).json()["access"],None if level=="none" else level)
                    self.assertEqual(c.put("/api/panel/grants/player",headers=player,json={"access":"edit"}).status_code,403)
                    self.assertEqual(c.get("/api/users",headers=player).status_code,404)
                for _ in range(10):self.assertEqual(c.post('/api/login',json={'username':'nobody','password':'wrong'}).status_code,401)
                self.assertEqual(c.post('/api/login',json={'username':'nobody','password':'wrong'}).status_code,429)

    def test_player_directory_scopes_do_not_grant_account_management(self):
        with tempfile.TemporaryDirectory() as directory:
            app=create_app(directory)
            add_user(app.state.store,"zzroot","root-password","root")
            with TestClient(app,client=("198.51.100.3",12345)) as client:
                def login(name,password):
                    token=client.post("/api/login",json={"username":name,"password":password}).json()["token"]
                    return {"Authorization":"Bearer "+token}
                root=login("zzroot","root-password")
                for level in ("hidden","basic","detailed"):
                    client.post("/api/users",headers=root,json={"username":level,"password":"player-password",
                                "role":"player","directory_access":level}).raise_for_status()
                self.assertEqual(client.post("/api/users",headers=root,json={"username":"badadmin","password":"admin-password",
                                "role":"admin","directory_access":"basic"}).status_code,400)
                hidden,basic,detailed=(login(level,"player-password") for level in ("hidden","basic","detailed"))
                self.assertEqual(client.get("/api/me",headers=hidden).json()["directory_access"],"hidden")
                self.assertEqual(client.get("/api/account-directory",headers=hidden).status_code,404)
                public=client.get("/api/account-directory",headers=basic).json()
                self.assertEqual([row["name"] for row in public],["zzroot","basic","detailed","hidden"])
                self.assertEqual(set(public[0]),{"name","role","nickname","avatar","disabled"})
                private=client.get("/api/account-directory",headers=detailed).json()
                self.assertEqual((private[0]["name"],private[0]["last_ip"]),("zzroot","198.51.100.3"))
                self.assertNotIn("directory_access",private[0])
                for headers in (hidden,basic,detailed):
                    self.assertEqual(client.get("/api/users",headers=headers).status_code,404)
                    self.assertEqual(client.delete("/api/users/basic",headers=headers).status_code,404)
                    self.assertEqual(client.patch("/api/me",headers=headers,json={"directory_access":"detailed"}).status_code,403)
                client.patch("/api/users/detailed",headers=root,json={"directory_access":"hidden"}).raise_for_status()
                self.assertEqual(client.get("/api/me",headers=detailed).json()["directory_access"],"hidden")
                self.assertEqual(client.get("/api/account-directory",headers=detailed).status_code,404)

    def test_player_can_delete_only_their_own_account_and_all_sessions(self):
        with tempfile.TemporaryDirectory() as directory:
            app=create_app(directory)
            for name,role in (("root","root"),("player","player"),("friend","player")):
                add_user(app.state.store,name,"test-password",role)
            with TestClient(app) as client:
                def login(name):
                    return {"Authorization":"Bearer "+client.post("/api/login",json={
                        "username":name,"password":"test-password"}).json()["token"]}
                root,first,second,friend=login("root"),login("player"),login("player"),login("friend")
                self.assertEqual(client.delete("/api/me",headers=root).status_code,403)
                self.assertEqual(client.delete("/api/users/friend",headers=first).status_code,404)
                client.delete("/api/me",headers=first).raise_for_status()
                for headers in (first,second):
                    self.assertEqual(client.get("/api/me",headers=headers).status_code,401)
                self.assertEqual(client.get("/api/me",headers=friend).status_code,200)
                self.assertNotIn("player",[item["name"] for item in client.get("/api/users",headers=root).json()])

    def test_separate_monthly_player_quotas_survive_role_changes(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory,patch("aetherloom.management.quota_month",return_value="2030-01") as month:
            app=create_app(directory)
            add_user(app.state.store,"root","root-password","root")
            add_user(app.state.store,"player","initial-pass","player")
            with TestClient(app) as client:
                def login(user,password):
                    return {"Authorization":"Bearer "+client.post("/api/login",json={"username":user,"password":password}).json()["token"]}
                root=login("root","root-password")
                username="player"
                password="initial-pass"
                player=login(username,password)
                for index in range(5):
                    username="player"+str(index)
                    client.patch("/api/me",headers=player,json={"username":username}).raise_for_status()
                self.assertEqual(client.patch("/api/me",headers=player,json={"username":"tooMany"}).status_code,429)
                profile={"nickname":"","email":"","avatar":"initial"}
                for avatar in ("grass","bee","fox","slime","ore"):
                    profile["avatar"]=avatar
                    client.put("/api/me/profile",headers=player,json=profile).raise_for_status()
                self.assertEqual(client.put("/api/me/profile",headers=player,json={**profile,"avatar":"pumpkin"}).status_code,429)
                client.put("/api/me/profile",headers=player,json={**profile,"email":"test@example.com"}).raise_for_status()
                for index in range(5):
                    updated="newpass"+str(index)
                    client.post("/api/me/password",headers=player,json={"current_password":password,"password":updated}).raise_for_status()
                    password=updated
                    player=login(username,password)
                self.assertEqual(client.post("/api/me/password",headers=player,json={"current_password":password,"password":"blocked"}).status_code,429)
                self.assertEqual(client.get("/api/me",headers=player).json()["changes_remaining"],{"name":0,"password":0,"avatar":0})
                admin_path="/api/users/"+username
                client.patch(admin_path,headers=root,json={"role":"admin"}).raise_for_status()
                self.assertIsNone(client.get("/api/me",headers=player).json()["changes_remaining"])
                client.put("/api/me/profile",headers=player,json={**profile,"nickname":"管理员期间","avatar":"fox"}).raise_for_status()
                client.patch("/api/me",headers=player,json={"username":"asAdmin"}).raise_for_status()
                username="asAdmin"
                client.patch("/api/users/"+username,headers=root,json={"role":"player"}).raise_for_status()
                player=login(username,password)
                self.assertEqual(client.get("/api/me",headers=player).json()["changes_remaining"],{"name":0,"password":0,"avatar":0})
                self.assertEqual(client.put("/api/me/profile",headers=player,json={**profile,"nickname":"受限","avatar":"fox"}).status_code,429)
                month.return_value="2030-02"
                self.assertEqual(client.get("/api/me",headers=player).json()["changes_remaining"],{"name":5,"password":5,"avatar":5})
                client.put("/api/me/profile",headers=player,json={**profile,"nickname":"第二月","avatar":"grass"}).raise_for_status()
                self.assertEqual(client.get("/api/me",headers=player).json()["changes_remaining"],{"name":4,"password":5,"avatar":4})

    def test_new_username_and_password_validation_preserves_legacy_credentials_and_root(self):
        from aetherloom.management import password_hash
        with tempfile.TemporaryDirectory() as directory:
            app=create_app(directory)
            store=app.state.store
            root_password="root-passphrase-longer-than-twenty"
            add_user(store,"根账号",root_password,"root")
            legacy_password="legacy-password-longer-than-twenty"
            salt,digest=password_hash(legacy_password,root=True)
            with store.connect() as db:
                db.execute("INSERT INTO accounts VALUES (?,?,?,?)",("旧账号",salt,digest,"player"))
                db.execute("INSERT INTO account_activity(name) VALUES (?)",("旧账号",))
            with TestClient(app) as client:
                root={"Authorization":"Bearer "+client.post("/api/login",json={"username":"根账号","password":root_password}).json()["token"]}
                body={"username":"Legal!！@#￥%&*","password":"Ab!！@#￥%&*","role":"player"}
                client.post("/api/users",headers=root,json=body).raise_for_status()
                for invalid in ("空白","has space","invalid?name"):
                    self.assertEqual(client.post("/api/users",headers=root,json={**body,"username":invalid}).status_code,400)
                for invalid in ("short","x"*21):
                    self.assertEqual(client.post("/api/users",headers=root,json={**body,"username":"lengthtest","password":invalid}).status_code,400)
                legacy=client.post("/api/login",json={"username":"旧账号","password":legacy_password})
                legacy.raise_for_status()
                client.put("/api/me/profile",headers={"Authorization":"Bearer "+legacy.json()["token"]},
                           json={"nickname":"旧昵称","email":"","avatar":"grass"}).raise_for_status()
                client.post("/api/me/password",headers=root,json={
                    "current_password":root_password,"password":"another-root-long-credential"
                }).raise_for_status()

    def test_web_sessions_and_profile(self):
        current=dict(icp="ICP sample",domain="panel.example.org",port=45670,path="abcdefghijklmnop")
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{"AETHERLOOM_PANEL":"1"}), patch("aetherloom.panel_settings.agent",return_value={"current":current}):
            app=create_app(directory)
            for name, role in (("alice","player"),("admin1","admin"),("admin2","admin")):
                add_user(app.state.store,name,"a-test-password",role)
            with TestClient(app) as client:
                self.assertEqual(client.get("/avatar-grass.png").status_code,200)
                self.assertEqual(client.get("/avatar-missing.png").status_code,404)
                self.assertEqual(client.get("/api/panel/branding").json(),{"icp":"ICP sample"})
                login=dict(username="alice",password="a-test-password",remember=True)
                result=client.post("/api/panel/login",json=login).json()
                self.assertEqual(result["expires_in"],300)
                desktop=client.post("/api/login",json=login).json()
                self.assertGreater(desktop["expires_in"],300)
                auth={"Authorization":"Bearer "+desktop["token"]}
                for method,path in (("get","/api/users"),("post","/api/users"),("patch","/api/users/admin1"),("delete","/api/users/admin1")):
                    self.assertEqual(client.request(method,path,headers=auth,json={"username":"jane","role":"player","password":"another-password"}).status_code,404)
                self.assertEqual(client.put("/api/me/profile",headers=auth,json=dict(nickname="Alex",email="bad",avatar="grass")).status_code,400)
                profile=client.put("/api/me/profile",headers=auth,json=dict(nickname="Alex",email="alice@example.org",avatar="grass")).json()
                self.assertEqual((profile["nickname"],profile["name"],profile["avatar"]),("Alex","alice","grass"))
                def issue():
                    return client.post("/api/account-center",headers=auth).json()["url"].split("#handoff=")[1]
                ticket=issue()
                first=client.post("/api/panel/exchange",json={"ticket":ticket}).json()
                self.assertEqual(first["username"],"alice")
                self.assertEqual(first["expires_in"],300)
                self.assertNotEqual(first["token"],desktop["token"])
                self.assertEqual(client.post("/api/panel/exchange",json={"ticket":ticket}).status_code,401)
                expired=issue()
                with app.state.store.connect() as conn:
                    conn.execute("UPDATE panel_handoffs SET expires=0")
                self.assertEqual(client.post("/api/panel/exchange",json={"ticket":expired}).status_code,401)
                ticket=issue()
                self.assertEqual(client.post("/api/logout",headers=auth).status_code,200)
                self.assertEqual(client.post("/api/panel/exchange",json={"ticket":ticket}).status_code,401)
                admin=client.post("/api/login",json=dict(username="admin1",password="a-test-password")).json()
                headers={"Authorization":"Bearer "+admin["token"]}
                body={"username":"created","password":"a-test-password","role":"admin"}
                self.assertEqual(client.post("/api/users",headers=headers,json=body).status_code,403)
                self.assertEqual(client.post("/api/users",headers=headers,json={**body,"role":"player"}).status_code,200)
                self.assertEqual(client.patch("/api/users/alice",headers=headers,json={"role":"admin"}).status_code,403)
                self.assertEqual(client.patch("/api/users/admin2",headers=headers,json={"disabled":True}).status_code,403)
                self.assertEqual(client.delete("/api/users/admin2",headers=headers).status_code,403)
                self.assertEqual(client.patch("/api/users/alice",headers=headers,json={"disabled":True}).status_code,200)
                self.assertEqual(client.get("/api/me",headers={"Authorization":"Bearer "+first["token"]}).status_code,401)
