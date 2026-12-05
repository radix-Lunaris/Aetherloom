import json
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from aetherloom.game_accounts import GameAccounts
from aetherloom.native_desktop import Window
from aetherloom.web_desktop import Desktop


FIRST = "81f14300fbc14a4688f00d90db478198"
SECOND = "12a8e0267dfe4fa89df54bc2e9cae1cb"


class LittleSkinDesktopFlowTests(unittest.TestCase):
    def desktop(self, roles):
        desktop = Desktop.__new__(Desktop)
        desktop.data = {"desktop_role": "offline-player", "desktop_roles": {"offline-player": {"name": "Player"}}}
        desktop.pending_skin = None
        desktop.faces = {}
        desktop.face_sources = {}
        desktop.skin_accounts = Mock()
        result = {"accessToken": "private-access-token", "clientToken": "private-client-token"}
        desktop.skin_accounts.login.return_value = (result, roles)
        desktop.skin_accounts.add.return_value = "bound-skin-key"
        desktop._save = Mock()
        return desktop, result

    def test_multi_role_login_defers_binding_until_user_selects(self):
        roles = [{"name": "First", "id": FIRST}, {"name": "Second", "id": SECOND}]
        desktop, result = self.desktop(roles)
        pending = desktop._skin({"username": "user@example.org", "password": "never-in-response"})
        self.assertTrue(pending["requires_role"])
        self.assertEqual(pending["roles"], roles)
        self.assertNotIn("private-access-token", json.dumps(pending))
        self.assertNotIn("never-in-response", json.dumps(pending))
        self.assertNotIn("skin", desktop.data["desktop_roles"]["offline-player"])
        desktop._skin({"role": "Second"})
        desktop.skin_accounts.add.assert_called_once_with(result, roles[1])
        self.assertEqual(desktop.data["desktop_roles"]["offline-player"]["skin"], "bound-skin-key")
        self.assertIsNone(desktop.pending_skin)

    def test_single_role_login_binds_without_an_extra_prompt(self):
        role = {"name": "Only", "id": FIRST}
        desktop, result = self.desktop([role])
        self.assertIsNone(desktop._skin({"username": "user", "password": "secret"}))
        desktop.skin_accounts.add.assert_called_once_with(result, role)
        self.assertIsNone(desktop.pending_skin)
        desktop._skin({"unlink": True})
        self.assertNotIn("skin", desktop.data["desktop_roles"]["offline-player"])

    def test_native_window_opens_role_chooser(self):
        roles = [{"name": "First", "id": FIRST}, {"name": "Second", "id": SECOND}]
        window = Window.__new__(Window)
        window.controller = SimpleNamespace(invoke=Mock(return_value={"value": {"requires_role": True, "roles": roles}}))
        window.choose_skin_role = Mock()
        window.call = lambda function, done=None: done(function())
        Window.invoke(window, "skin", {"username": "user", "password": "secret"})
        window.choose_skin_role.assert_called_once_with(roles)


class LittleSkinRefreshTests(unittest.TestCase):
    def accounts(self, directory, refresh_result):
        selected = {"name": "Guest", "id": FIRST}
        def api(path, body=None):
            if path == "":
                return {"skinDomains": ["littleskin.cn"], "signaturePublickey": "key"}
            if path.endswith("authenticate"):
                return {"accessToken": "first", "clientToken": "client", "selectedProfile": selected, "availableProfiles": [selected]}
            if path.endswith("refresh"):
                return refresh_result
            raise AssertionError(path)
        codec = lambda data, decrypt=False: data
        accounts = GameAccounts(directory, api, codec)
        result, profiles = accounts.login("user", "password")
        key = accounts.add(result, profiles[0])
        return accounts, key

    def test_refresh_may_omit_selected_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            accounts, key = self.accounts(directory, {"accessToken": "rotated", "clientToken": "client"})
            auth = accounts.refresh(key, "Guest", FIRST)
            self.assertEqual((auth.name, auth.uuid, auth.access_token), ("Guest", FIRST, "rotated"))

    def test_refresh_rejects_mismatched_client_token(self):
        with tempfile.TemporaryDirectory() as directory:
            accounts, key = self.accounts(directory, {"accessToken": "rotated", "clientToken": "other"})
            with self.assertRaisesRegex(ValueError, "重新登录"):
                accounts.refresh(key, "Guest", FIRST)
            self.assertEqual(accounts.rows[key]["accessToken"], "first")

    def test_add_uses_requested_profile_when_refresh_omits_it(self):
        selected = {"name": "Guest", "id": FIRST}
        calls = []
        def api(path, body=None):
            calls.append((path, body))
            if path.endswith("authenticate"):
                return {"accessToken": "first", "clientToken": "client", "availableProfiles": [selected]}
            if path.endswith("refresh"):
                return {"accessToken": "rotated", "clientToken": "client"}
            raise AssertionError(path)
        with tempfile.TemporaryDirectory() as directory:
            accounts = GameAccounts(directory, api, lambda data, decrypt=False: data)
            result, profiles = accounts.login("user", "password")
            key = accounts.add(result, selected)
            self.assertEqual(accounts.public(key), selected)
            self.assertEqual(accounts.rows[key]["accessToken"], "rotated")

    def test_selected_profile_can_be_changed_to_another_available_role(self):
        first, second = {"name": "First", "id": FIRST}, {"name": "Second", "id": SECOND}
        calls = []
        def api(path, body=None):
            calls.append((path, body))
            if path.endswith("authenticate"):
                return {"accessToken": "first", "clientToken": "client", "selectedProfile": first, "availableProfiles": [first, second]}
            if path.endswith("refresh"):
                self.assertEqual(body["selectedProfile"], second)
                return {"accessToken": "rotated", "clientToken": "client"}
            raise AssertionError(path)
        with tempfile.TemporaryDirectory() as directory:
            accounts = GameAccounts(directory, api, lambda data, decrypt=False: data)
            result, profiles = accounts.login("user", "password")
            key = accounts.add(result, second)
            self.assertEqual(accounts.public(key), second)
            self.assertEqual(len([call for call in calls if call[0].endswith("refresh")]), 1)

    def test_keeping_selected_profile_does_not_refresh_again(self):
        selected = {"name": "Guest", "id": FIRST}
        calls = []
        def api(path, body=None):
            calls.append(path)
            return {"accessToken": "first", "clientToken": "client", "selectedProfile": selected, "availableProfiles": [selected]}
        with tempfile.TemporaryDirectory() as directory:
            accounts = GameAccounts(directory, api, lambda data, decrypt=False: data)
            result, profiles = accounts.login("user", "password")
            accounts.add(result, selected)
            self.assertNotIn("/authserver/refresh", calls)


if __name__ == "__main__":
    unittest.main()
