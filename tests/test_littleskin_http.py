import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import tempfile
import threading
import unittest
from unittest.mock import patch

from aetherloom.game_accounts import GameAccounts, skin_property
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa


PROFILE_ID = "81f14300fbc14a4688f00d90db478198"
OTHER_ID = "12a8e0267dfe4fa89df54bc2e9cae1cb"


class LittleSkinHTTPTests(unittest.TestCase):
    def setUp(self):
        selected = {"name": "Guest", "id": PROFILE_ID}
        other = {"name": "Other", "id": OTHER_ID}
        texture_value = base64.b64encode(json.dumps({"profileId": PROFILE_ID, "textures": {"SKIN": {"url": "https://littleskin.cn/texture/example"}}}).encode()).decode()
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        signature = base64.b64encode(private.sign(texture_value.encode(), padding.PKCS1v15(), hashes.SHA1())).decode()
        public_key = private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass
            def send_json(self, status, data):
                payload = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            def do_GET(self):
                if self.path == "/":
                    self.send_json(200, {"skinDomains": ["littleskin.cn"], "signaturePublickey": public_key})
                elif self.path == "/sessionserver/session/minecraft/profile/"+PROFILE_ID+"?unsigned=false":
                    self.send_json(200, {"id": PROFILE_ID, "name": "Guest", "properties": [{"name": "textures", "value": texture_value, "signature": signature}]})
                else:
                    self.send_json(404, {"error": "NotFound"})
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length) or b"{}")
                if self.path == "/authserver/authenticate":
                    if body.get("password") != "correct-password":
                        self.send_json(403, {"error": "Forbidden", "errorMessage": "provider-secret-must-not-leak"})
                    else:
                        self.send_json(200, {"accessToken": "first-token", "clientToken": body["clientToken"], "availableProfiles": [selected, other]})
                elif self.path == "/authserver/refresh":
                    result = {"accessToken": "rotated-token", "clientToken": body["clientToken"], "selectedProfile": body.get("selectedProfile") or selected}
                    self.send_json(200, result)
                elif self.path == "/authserver/invalidate":
                    self.send_json(200, {})
                else:
                    self.send_json(404, {"error": "NotFound"})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.issuer = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_complete_yggdrasil_http_flow(self):
        with tempfile.TemporaryDirectory() as directory, patch("aetherloom.game_accounts.ISSUER", self.issuer):
            accounts = GameAccounts(directory, protect=lambda data, decrypt=False: data)
            result, profiles = accounts.login("fixture-user", "correct-password")
            self.assertEqual(len(profiles), 2)
            key = accounts.add(result, profiles[0])
            auth = accounts.refresh(key, "Guest", PROFILE_ID)
            self.assertEqual(auth.access_token, "rotated-token")
            signed = skin_property(PROFILE_ID)
            self.assertIsNotNone(signed)
            textures = json.loads(base64.b64decode(signed.split(".", 1)[0]))
            self.assertEqual(textures["profileId"], PROFILE_ID)
            accounts.remove(key)
            self.assertEqual(accounts.rows, {})

    def test_provider_error_is_not_echoed(self):
        with tempfile.TemporaryDirectory() as directory, patch("aetherloom.game_accounts.ISSUER", self.issuer):
            accounts = GameAccounts(directory, protect=lambda data, decrypt=False: data)
            with self.assertRaises(ValueError) as caught:
                accounts.login("fixture-user", "wrong-password")
            self.assertIn("403", str(caught.exception))
            self.assertNotIn("provider-secret-must-not-leak", str(caught.exception))
            self.assertNotIn("wrong-password", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
