import json
import time
import queue
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from aetherloom.cloud import APIError
from aetherloom.diagnostics import close
from aetherloom.web_desktop import Desktop


class DesktopActivityTests(unittest.TestCase):
    room = "a"*32

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.desktop = Desktop(directory.name)
        self.addCleanup(close)
        self.addCleanup(self.stop_monitor)

    def stop_monitor(self):
        self.desktop.stop_nat_monitor()
        if self.desktop.nat_monitor is not None:
            self.desktop.nat_monitor.join(timeout=2)

    def test_nat_starts_immediately_repeats_and_coalesces_manual_clicks(self):
        calls = queue.Queue()
        finish_first = threading.Event()

        def measure(servers):
            calls.put(servers)
            finish_first.wait(timeout=2)
            return {"nat": "test NAT"}

        with patch("aetherloom.web_desktop.NAT_INTERVAL", 0.1), \
             patch("aetherloom.web_desktop.API") as api, \
             patch("aetherloom.network_status.probe_nat", side_effect=measure):
            api.return_value.return_value = {"stun_ports": [52718, 52719]}
            self.desktop.start_nat_monitor()
            monitor = self.desktop.nat_monitor
            try:
                first = calls.get(timeout=2)
                self.assertEqual([p for _, p in first[:2]], [52718, 52719])
                self.assertTrue(self.desktop.nat["measuring"])
                for _ in range(8):
                    self.desktop._probe({})
                self.assertIs(self.desktop.nat_monitor, monitor)
                self.assertTrue(calls.empty())
                finish_first.set()
                calls.get(timeout=2)
            finally:
                finish_first.set()
                self.stop_monitor()

        self.assertFalse(self.desktop.nat["measuring"])
        self.assertEqual(self.desktop.nat["nat"], "test NAT")
        self.assertGreater(self.desktop.nat["measured_at"], 0)

    def test_manual_probe_wakes_inactive_monitor(self):
        calls = queue.Queue()

        def measure(_):
            calls.put(True)
            return {"nat": "manual"}

        with patch("aetherloom.web_desktop.API") as api, \
             patch("aetherloom.network_status.probe_nat", side_effect=measure):
            api.return_value.return_value = {}
            self.desktop.start_nat_monitor()
            try:
                calls.get(timeout=2)
                self.assertTrue(self.wait_for_result())
                self.desktop._probe({})
                calls.get(timeout=2)
            finally:
                self.stop_monitor()

    def wait_for_result(self):
        import time
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if self.desktop.nat.get("measured_at"):
                return True
            time.sleep(0.005)
        return False

    def login_fixture(self):
        c = self.desktop
        url = "https://launcher.example"
        root = str(c.directory)
        c.data.update(root=root, version="demo", desktop_role="alex",
                      desktop_roles={"alex": {"name": "Alex"}, "luna": {"name": "Luna"}},
                      instance_rooms={root + "|demo": self.room},
                      room_roles={url + "|member|" + self.room: "luna"})
        c.account_file.write_bytes(b"remembered")
        saved = json.dumps({"url": url, "token": "test"}).encode()
        room = dict(id=self.room, name="Cloud Garden", environment="1.21.1", membership_role="member")
        def respond(path, *args, **kwargs):
            return {"/api/me": {"uid": "member", "name": "member"},
                    "/api/login": {"token": "test"}, "/api/rooms": [room],
                    "/api/rooms/"+self.room+"/presence": {"online": 1}}[path]
        api = unittest.mock.Mock(url=url, side_effect=respond)
        for target, options in [("API", dict(return_value=api)), ("dpapi", dict(return_value=saved)),
                                ("describe", dict(return_value={"minecraft": "1.21.1"}))]:
            active = patch("aetherloom.web_desktop." + target, **options)
            active.start()
            self.addCleanup(active.stop)
        return api, room

    def wait_login(self):
        deadline = time.monotonic() + 3
        while self.desktop.job and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertIsNone(self.desktop.job)
        return self.desktop.snapshot()

    def test_remembered_login_recalls_bound_room_before_any_poll(self):
        api, _ = self.login_fixture()
        self.desktop._restore()
        snapshot = self.wait_login()
        self.assertFalse(snapshot["login_pending"])
        self.assertFalse(snapshot["room_restore_pending"])
        self.assertEqual(snapshot["room"], self.room)
        self.assertEqual(snapshot["role"], "luna")
        self.assertEqual(snapshot["bindings"][self.room]["version"], "demo")
        self.assertEqual([c.args[0] for c in api.call_args_list], ["/api/me", "/api/rooms"])

    def test_manual_login_also_restores_without_opening_rooms_page(self):
        api, _ = self.login_fixture()
        self.desktop._login(dict(url=api.url, username="member", password="test"))
        self.assertEqual(self.wait_login()["room"], self.room)

    def test_temporary_room_failure_retries_after_busy_refresh(self):
        api, _ = self.login_fixture()
        original = api.side_effect
        api.side_effect = [original("/api/me"), TimeoutError("busy")]
        c = self.desktop
        c._restore()
        snapshot = self.wait_login()
        self.assertTrue(snapshot["room_restore_pending"])
        self.assertIsNone(snapshot["room"])
        self.assertTrue(c.account_file.exists())
        api.side_effect = original
        c.job = object()
        c._refresh({})
        self.assertTrue(c.room_restore_pending)
        c.job = None
        c._refresh({})
        self.assertEqual(c.snapshot()["room"], self.room)
        self.assertFalse(c.room_restore_pending)

    def test_stale_room_membership_never_activates_old_binding(self):
        _, room = self.login_fixture()
        room["membership_role"] = None
        self.desktop.data["selected_room"] = self.room
        self.desktop._restore()
        snapshot = self.wait_login()
        self.assertFalse(snapshot["room"])
        self.assertFalse(snapshot["room_restore_pending"])
        self.assertEqual(snapshot["role"], "alex")

    def test_revoked_session_clears_account_rooms_and_remembered_token(self):
        controller=self.desktop
        api=unittest.mock.Mock(side_effect=APIError(401,"请先登录 Aetherloom"))
        controller._accept_login((api,{"name":"member"}))
        controller.rooms=[{"id":"private"}]
        controller.account_file.write_bytes(b"remembered")
        controller.data["room_bindings"]={"private":{"world":"saved-locally"}}
        controller._refresh({})
        snapshot=controller.snapshot()
        self.assertIsNone(snapshot["user"])
        self.assertEqual(snapshot["rooms"],[])
        self.assertFalse(controller.account_file.exists())
        self.assertIn("private",controller.data["room_bindings"])

    def test_network_failures_and_old_responses_do_not_clear_new_session(self):
        controller=self.desktop
        api=unittest.mock.Mock(side_effect=OSError("offline"))
        controller._accept_login((api,{"name":"member"}))
        controller.account_file.write_bytes(b"remembered")
        with self.assertRaises(OSError):
            controller._refresh({})
        newer=unittest.mock.Mock()
        controller._accept_login((newer,{"name":"new-user"}))
        api.on_unauthorized()
        self.assertEqual(controller.snapshot()["user"]["name"],"new-user")
        self.assertTrue(controller.account_file.exists())

    def test_process_replaces_stale_transfer_progress(self):
        controller = self.desktop
        controller.job = object()
        controller._notify("session", {"phase": "syncing", "message": "Syncing"})
        controller._notify("progress", {"stage": "transfer", "message": "Downloading",
                                        "percent": 50, "done": 100, "total": 200})
        self.assertEqual(controller._task()["progress"]["done"], 100)
        controller._notify("session", {"phase": "loading", "message": "Loading"})
        controller._notify("process", SimpleNamespace(pid=1234))
        task = controller._task()
        self.assertTrue(task["active"])
        self.assertEqual(task["message"], "Loading")
        self.assertEqual(task["progress"], {})
        self.assertEqual(task["pid"], 1234)
        self.assertIn("1234", controller.logs[-1])
        controller._notify("session", {"phase": "ready", "message": "Ready"})
        controller.task_until = 0
        self.assertFalse(controller._task()["active"])
