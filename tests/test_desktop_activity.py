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
