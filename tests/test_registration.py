from concurrent.futures import ThreadPoolExecutor
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from aetherloom.server import add_user, create_app


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch.dict(os.environ, {"AETHERLOOM_PANEL":"1"}))
        self.enterContext(patch("aetherloom.panel_settings.agent", return_value={"current":{"session_seconds":300}}))
        app = create_app(directory.name)
        self.store = app.state.store
        self.client = self.enterContext(TestClient(app))
        for name,role in (("root","root"), ("staff","admin"), ("member","player")):
            add_user(self.store,name,"pass123",role,directory_access="hidden" if role=="player" else None)
        self.root = self.login("root")
        self.member = self.login("member")
        self.staff = self.login("staff")
        self.path = "/api/panel/invites"
        self.grants = "/api/panel/invite-grants/"

    def login(self,name,endpoint="/api/panel/login"):
        response = self.client.post(endpoint,json={"username":name,"password":"pass123"})
        response.raise_for_status()
        return {"Authorization":"Bearer "+response.json()["token"]}

    def issue(self,actor=None,**options):
        response = self.client.post(self.path,headers=actor or self.root,json={"uses":1,**options})
        response.raise_for_status()
        return response.json()

    def grant(self,mode,target="member",**options):
        self.client.put(self.grants+target,headers=self.root,json={"mode":mode,**options}).raise_for_status()

    def register(self,invite,name,**options):
        body = dict(username=name,password="pass123",confirmation="pass123",avatar="fox",code=invite["code"])
        return self.client.post("/api/register",json={**body,**options})

    def test_signup_is_atomic_and_profile_is_inherited(self):
        for uses in (0,1000,True,1.5):
            self.assertEqual(self.client.post(self.path,headers=self.root,json={"uses":uses}).status_code,422)
        code = self.issue(uses=2,minutes=10,directory_access="detailed")
        self.assertRegex(code["code"],r"^(?=.*[a-zA-Z])(?=.*[0-9])[a-zA-Z0-9]{10}$")
        for name,overrides in (("bad name",{}),("张三",{}),("ROOT",{}),("a",{"avatar":"root"}),
                               ("a",{"role":"root"}),("a",{"confirmation":"bad"}),
                               ("a",{"code":code["code"].swapcase()})):
            self.assertIn(self.register(code,name,**overrides).status_code,(400,409,422))
        self.assertEqual(self.client.get(self.path,headers=self.root).json()["items"][0]["remaining"],2)
        self.register(code,"A！@#￥%&*").raise_for_status()
        profile = self.client.get("/api/me",headers=self.login("A！@#￥%&*")).json()
        self.assertEqual((profile["role"],profile["avatar"],profile["directory_access"]),("player","fox","detailed"))
        self.assertEqual(self.register(code,"A！@#￥%&*").status_code,409)
        self.register(code,"test2").raise_for_status()
        self.assertEqual(self.client.get(self.path,headers=self.root).json()["items"],[])
        self.assertEqual(self.register(code,"test3").status_code,400)
        directory = self.client.get("/api/users", headers=self.root).json()
        self.assertEqual(next(row["created_by"] for row in directory if row["name"]=="test2"),"由【root】授权")

    def test_last_use_and_last_issue_are_serialized(self):
        self.grant("limited",quota=1)
        with ThreadPoolExecutor(max_workers=4) as pool:
            issued=list(pool.map(lambda _:self.client.post(self.path,headers=self.member,json={"uses":1,"minutes":10}),range(4)))
            self.assertEqual(sorted(r.status_code for r in issued),[201,403,403,403])
            code=next(r.json() for r in issued if r.status_code==201)
            replies=list(pool.map(lambda i:self.register(code,"r"+str(i)),range(4)))
        self.assertEqual(sorted(r.status_code for r in replies),[201,400,400,400])
        self.assertEqual(self.client.get(self.path,headers=self.member).status_code,404)
        with self.store.connect() as c:
            self.assertEqual(len(c.execute("SELECT name FROM accounts").fetchall()),4)

    def test_grant_scopes_and_account_lifecycle(self):
        a=self.issue(note="private")
        b=self.issue()
        for actor in (self.staff,self.member,self.login("root","/api/login")):
            self.assertEqual(self.client.get(self.path,headers=actor).status_code,404)
            self.assertIn(self.client.put(self.grants+"member",headers=actor,json={"mode":"manage"}).status_code,(403,404))
        self.grant("view_selected",selected=[a["id"]])
        c=self.issue()
        listed=self.client.get(self.path,headers=self.member)
        self.assertEqual(len(listed.json()["items"]), 3)
        self.assertEqual([i["id"] for i in listed.json()["items"] if not i.get("redacted")],[a["id"]])
        for row in listed.json()["items"]:
            if row.get("redacted"):
                self.assertEqual(set(row), {"redacted","creator","remaining","expires_at","note","directory_access"})
        for hidden in (b,c):
            self.assertNotIn(hidden["code"],listed.text)
            self.assertNotIn(hidden["id"],listed.text)
            forged = self.client.get(self.path,headers=self.member,params={"mode":"manage","id":hidden["id"]})
            self.assertNotIn(hidden["code"],forged.text)
        self.assertEqual(self.client.delete(self.path+"/"+a["id"],headers=self.member).status_code,404)
        self.assertEqual(self.client.post(self.path,headers=self.member,json={"uses":1}).status_code,403)
        self.assertEqual(self.client.get("/api/account-directory",headers=self.member).status_code,404)
        self.grant("view_all")
        self.assertEqual(len(self.client.get(self.path,headers=self.member).json()["items"]),3)
        self.grant("limited",quota=1)
        own=self.issue(self.member,minutes=10)
        listed=self.client.get(self.path,headers=self.member)
        self.assertEqual(len(listed.json()["items"]),4)
        redacted = [row for row in listed.json()["items"] if row.get("redacted")]
        self.assertEqual(len(redacted),3)
        self.assertTrue(any(row["note"]=="private" and row["creator"]=="root" for row in redacted))
        self.assertIn(own["code"], listed.text)
        for secret in (a["id"],a["code"],b["code"],c["code"]):
            self.assertNotIn(secret,listed.text)
        self.assertEqual(self.client.delete(self.path+"/"+b["id"],headers=self.member).status_code,404)
        self.client.patch("/api/users/member",headers=self.root,json={"username":"renamed"}).raise_for_status()
        rows = self.client.get(self.path,headers=self.member).json()["items"]
        self.assertEqual([i["creator"] for i in rows if not i.get("redacted")],["renamed"])
        self.client.delete(self.path+"/"+own["id"],headers=self.member).raise_for_status()
        self.assertEqual(self.client.get(self.path,headers=self.member).status_code,404)
        self.grant("manage","staff")
        self.client.delete(self.path+"/"+b["id"],headers=self.staff).raise_for_status()
        self.grant("hidden","staff")
        self.assertEqual(self.client.get(self.path,headers=self.staff).status_code,404)

    def test_only_root_can_issue_permanent_codes(self):
        self.issue()
        self.issue(minutes=None)
        listing = self.client.get(self.path, headers=self.root).json()
        self.assertTrue(listing["can_issue_permanent"])
        self.assertEqual([item["expires_at"] for item in listing["items"]], [None, None])
        for name, actor in (("staff", self.staff), ("member", self.member)):
            for mode in ("manage", "limited"):
                with self.subTest(name=name, mode=mode):
                    self.grant(mode, name, quota=int(mode == "limited"))
                    for body in ({"uses":1}, {"uses":1, "minutes":None}):
                        denied = self.client.post(self.path, headers=actor, json=body)
                        self.assertEqual(denied.status_code, 403)
                    before = self.client.get(self.path, headers=actor).json()
                    self.assertFalse(before["can_issue_permanent"])
                    if mode == "limited":
                        self.assertEqual(before["quota"], 1)
                    issued = self.issue(actor, minutes=1)
                    after = self.client.get(self.path, headers=actor).json()
                    item = next(row for row in after["items"] if row.get("id") == issued["id"])
                    self.assertGreater(item["expires_at"], after["server_time"])
        self.assertEqual(len(self.client.get(self.path, headers=self.root).json()["items"]), 6)

    def test_expiration_and_creator_deletion(self):
        self.grant("limited",quota=1)
        code=self.issue(self.member,minutes=1)
        with self.store.connect() as c:
            c.execute("UPDATE registration_codes SET expires_at=1 WHERE id=?",(code["id"],))
        self.assertEqual(self.register(code,"late").status_code,400)
        self.assertEqual(self.client.get(self.path,headers=self.member).status_code,404)
        self.grant("limited",quota=1)
        active=self.issue(self.member,minutes=10)
        self.client.delete("/api/users/member",headers=self.root).raise_for_status()
        self.assertEqual(self.register(active,"late").status_code,400)
        add_user(self.store,"member","pass123","player")
        self.assertEqual(self.client.get(self.path,headers=self.login("member")).status_code,404)
