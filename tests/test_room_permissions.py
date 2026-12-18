import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from aetherloom.server import add_user, create_app


class RoomPermissionsTests(unittest.TestCase):
    def test_panel_and_desktop_room_authority(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, {"AETHERLOOM_PANEL":"1"}), patch(
            "aetherloom.panel_settings.agent", return_value={"current":{}}
        ):
            app = create_app(root)
            accounts = {"owner":"player", "admin":"admin", "staff":"player", "peer":"player", "member":"player", "root":"root"}
            for name, role in accounts.items():
                add_user(app.state.store, name, "password-fixture", role)
            passwords = {name:{"username":name, "password":"password-fixture"} for name in accounts}
            with TestClient(app) as client:
                def auth(name, panel=False):
                    response = client.post("/api/panel/login" if panel else "/api/login", json=passwords[name])
                    self.assertEqual(response.status_code, 200, response.text)
                    return {"Authorization":"Bearer "+response.json()["token"]}
                owner, admin, staff, peer, member, root = (auth(name) for name in accounts)
                web_admin = auth("admin", True)
                room = client.post("/api/rooms", headers=owner, json={"name":"Room"}).json()["id"]
                base = "/api/rooms/"+room
                def update(headers, username, role):
                    return client.post(base+"/members", headers=headers, json={"username":username,"role":role}).status_code
                self.assertEqual(client.get(base+"/members", headers=admin).status_code, 403)
                self.assertEqual(client.get(base+"/members", headers=web_admin).status_code, 200)
                self.assertEqual(client.get(base+"/members", headers=root).status_code, 200)
                self.assertEqual(update(owner,"staff","admin"),200)
                self.assertEqual(update(owner,"peer","admin"),200)
                self.assertEqual(update(web_admin,"admin","member"),200)
                self.assertEqual(update(web_admin,"member","member"),200)
                self.assertEqual(update(admin,"member","admin"),403)
                self.assertEqual(update(staff,"peer","remove"),403)
                self.assertEqual(update(staff,"member","admin"),403)
                self.assertEqual(update(staff,"member","remove"),200)
                self.assertEqual(update(admin,"admin","remove"),200)
                self.assertEqual(update(owner,"owner","remove"),403)
                self.assertEqual(client.patch(base,headers=admin,json={"mode":"DIRECT"}).status_code,403)
                self.assertEqual(client.patch(base,headers=web_admin,json={"mode":"DIRECT"}).status_code,200)
                self.assertEqual(client.patch(base,headers=owner,json={"owner":"member"}).status_code,403)
                self.assertEqual(client.patch(base,headers=owner,json={"owner":"peer"}).status_code,200)
                self.assertEqual(client.delete(base,headers=staff).status_code,403)
                self.assertEqual(client.delete(base,headers=admin).status_code,200)
