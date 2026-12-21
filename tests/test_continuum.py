"""Continuum end-to-end tests use isolated data and real bearer sessions."""
import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from aetherloom import __version__
from aetherloom.server import add_user, create_app
from aetherloom.maintenance import collect


class ContinuumTests(unittest.TestCase):
    def setUp(self):
        panel=patch("aetherloom.panel_settings.agent",return_value={"current":{"session_seconds":300}})
        panel.start()
        self.addCleanup(panel.stop)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.dict(os.environ,AETHERLOOM_PANEL="1"):
            app=create_app(tmp.name)
        self.store=app.state.store
        self.client=TestClient(app)
        self.addCleanup(self.client.close)
        for name,role in [('root','root'),('owner','player'),('guest','player'),('staff','admin')]:
            add_user(self.store,name,"mock-password",role)
        self.owner=self.login("owner")
        self.member=self.login("guest")
        self.room=self.client.post("/api/rooms",headers=self.owner,json={"name":"Aurora"}).json()["id"]
        self.base="/api/rooms/"+self.room
        self.client.post(self.base+"/join",headers=self.member,json={}).raise_for_status()

    def login(self,user,panel=False):
        token=self.client.post("/api/"+("panel/" if panel else "")+"login",
                               json=dict(username=user,password="mock-password")).json()["token"]
        return {"Authorization":"Bearer "+token,"X-Aetherloom-Version":__version__}

    def test_activity_uses_last_session_role_and_separate_totals(self):
        from aetherloom import timeline
        with self.store.connect() as c:
            for epoch,host,player in [(1,'owner','guest'),(2,'guest','owner')]:
                timeline.visit(c,self.room,epoch,host,'host',100*epoch)
                timeline.visit(c,self.room,epoch,player,'player',100*epoch+3)
                timeline.finish(c,self.room,epoch,100*epoch+10)
        result=self.client.get(self.base+'/activity',headers=self.member).json()
        self.assertEqual(result['epoch'],2)
        self.assertEqual(result['stats']['owner']['last_role'],'player')
        self.assertEqual(result['stats']['guest']['last_role'],'host')
        self.assertEqual(result['uptime'],20)
        for row in result['stats'].values():
            self.assertEqual((row['seconds'],row['host'],row['player'],row['count'],row['plays']),(17,10,7,1,1))
        self.assertEqual(self.client.get(self.base+'/versions',headers=self.member).json()['last_host'],'guest')

    def test_gate_scope_and_expiry(self):
        lease=self.store.claim(self.room,"owner")
        h=self.store.put_blob(b"x")
        self.store.commit(self.room,"owner",lease["token"],lease["epoch"],None,{"level.dat":{"pieces":[[0,1,h]],"size":1}})
        url="/api/panel/version-gate"
        old={"Authorization":self.owner["Authorization"]}
        launch=self.base+"/launch-reservation"
        self.assertEqual(self.client.post(launch,headers=old).status_code,426)
        self.client.get(self.base+"/versions",headers=old).raise_for_status()
        for user in (self.login("guest",True),self.login("staff")):
            self.assertEqual(self.client.put(url,headers=user,json=dict(allow=True)).status_code,403)
        staff=self.login("staff",True)
        self.assertTrue(self.client.put(url,headers=staff,json=dict(allow=True)).json()["relaxed"])
        self.client.post(launch,headers=old).raise_for_status()
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT until_at FROM protocol_gate").fetchone()[0],-1)
        self.client.put(url,headers=staff,json=dict(allow=False)).raise_for_status()
        self.assertEqual(self.client.post(launch,headers=old).status_code,426)

    def test_room_defaults_and_wait(self):
        url=self.base+"/host-settings"
        body=dict(settings={"players":"12","pvp":"禁止"},revision=0)
        self.assertEqual(self.client.put(url,headers=self.member,json=body).status_code,403)
        panel=self.login("owner",True)
        self.client.put(url,headers=panel,json=body).raise_for_status()
        self.assertEqual(self.client.put(url,headers=panel,json=body).status_code,409)
        lease=self.client.post(self.base+"/claim",headers=self.owner,json={}).json()
        self.assertEqual(self.client.post(self.base+"/launch-reservation",headers=self.member).json(),
                         dict(wait=True,epoch=lease["epoch"],host="owner"))
        self.client.post(self.base+"/ready",headers=self.owner,json=dict(token=lease["token"],
                         epoch=lease["epoch"],presets={"players":"9"})).raise_for_status()
        self.assertEqual(self.client.get(url,headers=self.member).json()["settings"]["players"],"12")
        self.assertIn("owner",self.client.get(self.base+"/activity",headers=self.member).json()["stats"])

    def test_desktop_host_rule_permissions_and_revocation(self):
        url=self.base+"/host-settings"
        staff=self.login("staff")
        root=self.login("root")
        def save(h,expected):
            current=self.client.get(url,headers=h)
            if expected==200:current.raise_for_status()
            revision=current.json().get("revision",0)
            result=self.client.put(url,headers=h,json={"settings":{"cheats":True},"revision":revision})
            self.assertEqual(result.status_code,expected,result.text)
        for h in (self.member,staff):
            save(h,403)
        for h in (self.owner,root):
            self.assertTrue(self.client.get(url,headers=h).json()["can_edit"])
            save(h,200)
        with self.store.connect() as c:
            c.execute("INSERT INTO managers VALUES (?,?)",(self.room,"guest"))
        self.assertTrue(self.client.get(url,headers=self.member).json()["can_edit"])
        save(self.member,200)
        stale=self.client.get(url,headers=self.member).json()
        with self.store.connect() as c:c.execute("DELETE FROM managers WHERE room=?",(self.room,))
        self.assertFalse(self.client.get(url,headers=self.member).json()["can_edit"])
        self.assertEqual(self.client.put(url,headers=self.member,json={"settings":{},"revision":stale["revision"]}).status_code,403)
        # Web server admins keep their global authority.
        save(self.login("staff",True),200)

    def test_message_opt_in_and_read_receipt(self):
        url=self.base+"/messages"
        self.assertEqual(self.client.get(url,headers=self.owner).status_code,403)
        for h in (self.owner,self.member):
            self.client.put("/api/lab",headers=h,json={"enabled":True}).raise_for_status()
        sent=self.client.post(url,headers=self.owner,json={"text":"<plain>","pos":"overworld 8 75 -9"}).json()[0]
        self.assertTrue(self.client.get(url,headers=self.member).json()[0]["unread"])
        self.client.post(url+"/read",headers=self.member,json={"ids":[sent["id"]]}).raise_for_status()
        self.assertFalse(self.client.get(url,headers=self.member).json()[0]["unread"])
        self.assertEqual(self.client.delete(url+"/"+sent["id"],headers=self.member).status_code,404)
        self.client.delete(url+"/"+sent["id"],headers=self.owner).raise_for_status()

    def test_three_editions_gc_pin_and_restore(self):
        head=None
        url=self.base+"/versions"
        versions=[]
        for i in range(6):
            lease=self.store.claim(self.room,"owner")
            digest=self.store.put_blob(bytes([i]))
            head=self.store.commit(self.room,"owner",lease["token"],lease["epoch"],head,
                                   {"level.dat":{"pieces":[[0,1,digest]],"size":1}})
            versions.append(head)
            if not i:
                self.client.post(url+"/"+head+"/pin",json={"pin":True},headers=self.owner).raise_for_status()
        collect(self.store,grace=0)
        data=self.client.get(url,headers=self.member).json()
        self.assertFalse(data["manage"])
        self.assertEqual({v["vid"] for v in data["items"] if v["available"]},set(versions[-3:]+versions[:1]))
        restore=url+"/"+versions[0]+"/restore"
        for h in (self.member,self.login("staff",True)):
            self.assertEqual(self.client.post(restore,headers=h,json={"expected_head":head}).status_code,403)
        self.assertEqual(self.client.post(restore,headers=self.owner,json={"expected_head":"stale"}).status_code,409)
        new=self.client.post(restore,headers=self.owner,json={"expected_head":head}).json()["version"]
        self.assertNotIn(new,versions)
