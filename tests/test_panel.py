import os,tempfile,unittest
from unittest.mock import patch
try:
    from fastapi.testclient import TestClient
    from aetherloom.server import create_app,add_user
    AVAILABLE=True
except ImportError:AVAILABLE=False

@unittest.skipUnless(AVAILABLE,'Install server dependencies')
class PanelTests(unittest.TestCase):
    def test_panel_login_and_admin_boundaries(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'AETHERLOOM_PANEL':'1'}):
            app=create_app(d)
            add_user(app.state.store,'root','a-panel-root-password','root')
            add_user(app.state.store,'player','a-panel-user-password','player')
            with TestClient(app) as c:
                page=c.get('/')
                self.assertIn('Aetherloom',page.text)
                self.assertIn("frame-ancestors 'none'",page.headers['content-security-policy'])
                self.assertEqual(c.get('/panel.js').status_code,200)
                self.assertEqual(c.get('/panel.css').status_code,200)
                self.assertEqual(c.get('/avatar-root.png').status_code,200)
                self.assertEqual(c.get('/docs').status_code,404)
                self.assertEqual(c.get('/openapi.json').status_code,404)
                self.assertEqual(c.get('/api/users').status_code,401)
                p=c.post('/api/login',json={'username':'player','password':'a-panel-user-password'}).json()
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
