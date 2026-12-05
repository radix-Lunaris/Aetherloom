import base64
from io import BytesIO
import json
import time
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from aetherloom.polished_native import PolishedWindow
from aetherloom.web_desktop import Desktop


IDENTITY = "81f14300fbc14a4688f00d90db478198"
KEY = "skin-account-key"


def signed(url):
    value = base64.b64encode(json.dumps({"profileId": IDENTITY, "textures": {"SKIN": {"url": url}}}).encode()).decode()
    return value + ".fixture-signature"


def png(color):
    output = BytesIO()
    Image.new("RGBA", (64, 64), color).save(output, format="PNG")
    return output.getvalue()


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def __enter__(self):
        return self
    def __exit__(self, *_args):
        return False
    def read(self, _limit):
        return self.payload


class LittleSkinCacheTests(unittest.TestCase):
    def test_face_cache_tracks_signed_texture_and_clears_when_missing(self):
        desktop = Desktop.__new__(Desktop)
        desktop.data = {"desktop_roles": {IDENTITY: {"skin": KEY}}}
        desktop.skin_accounts = Mock()
        desktop.skin_accounts.public.return_value = {"id": IDENTITY}
        desktop.faces = {}
        desktop.face_sources = {}
        payloads = {"https://littleskin.cn/texture/a": png((255, 0, 0, 255)), "https://littleskin.cn/texture/b": png((0, 255, 0, 255))}
        opener = Mock()
        opener.open.side_effect = lambda request, timeout: FakeResponse(payloads[request.full_url])
        properties = {"value": signed("https://littleskin.cn/texture/a")}
        with patch("aetherloom.game_accounts.skin_property", side_effect=lambda _identity: properties["value"]), patch("aetherloom.web_desktop.skin_metadata", return_value={"skinDomains": ["littleskin.cn"]}), patch("urllib.request.build_opener", return_value=opener):
            first = desktop._face({"id": IDENTITY})
            self.assertEqual(first, desktop.faces[KEY])
            self.assertEqual(opener.open.call_count, 1)
            properties["value"] = signed("https://littleskin.cn/texture/b")
            second = desktop._face({"id": IDENTITY})
            self.assertNotEqual(first, second)
            self.assertEqual(opener.open.call_count, 2)
            properties["value"] = None
            self.assertIsNone(desktop._face({"id": IDENTITY}))
            self.assertNotIn(KEY, desktop.faces)
            self.assertNotIn(KEY, desktop.face_sources)

    def test_failed_face_request_can_retry_and_loading_is_always_released(self):
        window = PolishedWindow.__new__(PolishedWindow)
        window.controller = type("Controller", (), {})()
        window.controller.faces = {}
        window.controller._face = Mock(side_effect=[ValueError("offline"), "image-data"])
        window.face_loading = set()
        window.face_retry = {}
        window.signatures = {"roles": True}
        window.last_current = object()
        def call(function, done):
            try:
                result = function()
            except ValueError:
                return
            done(result)
        window.call = call
        role = {"skin": KEY}
        window.fetch_face(IDENTITY, role)
        self.assertNotIn(KEY, window.face_loading)
        self.assertGreater(window.face_retry[KEY], time.monotonic())
        window.face_retry[KEY] = 0
        window.fetch_face(IDENTITY, role)
        self.assertEqual(window.controller._face.call_count, 2)
        self.assertNotIn(KEY, window.face_retry)
        self.assertNotIn("roles", window.signatures)
        self.assertIsNone(window.last_current)


if __name__ == "__main__":
    unittest.main()
