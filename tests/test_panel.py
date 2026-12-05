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
                self.assertEqual(set(result.json()[0]),{'name','role','disabled','nickname','avatar','ban_expires_at','ban_reason'})
                player={"Authorization":"Bearer "+p["token"]}
                root={"Authorization":"Bearer "+r["token"]}
                body={"username":"forbidden","password":"a-test-password","role":"player"}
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
