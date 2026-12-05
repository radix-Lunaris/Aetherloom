import base64
import json
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from aetherloom.game_accounts import skin_property, texture_url
from aetherloom.launcher import java_proxy_arguments


IDENTITY = "81f14300fbc14a4688f00d90db478198"


class LittleSkinSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.metadata = {
            "skinDomains": ["littleskin.cn"],
            "signaturePublickey": cls.private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode(),
        }

    def signed(self, data, signer=None):
        signer = signer or self.private
        value = base64.b64encode(json.dumps(data).encode()).decode()
        signature = base64.b64encode(signer.sign(value.encode(), padding.PKCS1v15(), hashes.SHA1())).decode()
        return value, signature

    def lookup(self, value, signature):
        def api(path, *, timeout):
            return {"id": IDENTITY, "properties": [{"name": "textures", "value": value, "signature": signature}]}
        return skin_property(IDENTITY, api, self.metadata)

    def test_valid_rsa_signature_is_required(self):
        data = {"profileId": IDENTITY, "textures": {"SKIN": {"url": "https://littleskin.cn/texture/example"}}}
        value, signature = self.signed(data)
        self.assertIsNotNone(self.lookup(value, signature))
        _, wrong_signature = self.signed(data, self.other)
        self.assertIsNone(self.lookup(value, wrong_signature))
        self.assertIsNone(self.lookup(value, base64.b64encode(b"not-an-rsa-signature").decode()))

    def test_tampered_value_is_rejected(self):
        data = {"profileId": IDENTITY, "textures": {"SKIN": {"url": "https://littleskin.cn/texture/example"}}}
        value, signature = self.signed(data)
        tampered = base64.b64encode(json.dumps({**data, "profileId": "12a8e0267dfe4fa89df54bc2e9cae1cb"}).encode()).decode()
        self.assertIsNone(self.lookup(tampered, signature))

    def test_malicious_texture_url_is_rejected_even_with_valid_signature(self):
        for url in ("http://169.254.169.254/latest/meta-data", "https://littleskin.cn.evil.test/texture", "https://user:pass@littleskin.cn/texture", "https://littleskin.cn:8443/texture"):
            data = {"profileId": IDENTITY, "textures": {"SKIN": {"url": url}}}
            value, signature = self.signed(data)
            with self.subTest(url=url):
                self.assertIsNone(self.lookup(value, signature))

    def test_subdomain_policy_does_not_allow_suffix_spoofing(self):
        self.assertEqual(texture_url("https://textures.littleskin.cn/abc", [".littleskin.cn"]), "https://textures.littleskin.cn/abc")
        with self.assertRaises(ValueError):
            texture_url("https://evillittleskin.cn/abc", [".littleskin.cn"])
        with self.assertRaises(ValueError):
            texture_url("https://textures.littleskin.cn/abc", ["littleskin.cn"])

    def test_java_proxy_arguments_cover_authlib_and_minecraft(self):
        proxies = {"http": "http://127.0.0.1:10808", "https": "http://127.0.0.1:10808", "no": "localhost,127.0.0.1"}
        with patch("aetherloom.launcher.getproxies", return_value=proxies):
            arguments = java_proxy_arguments()
        for scheme in ("http", "https"):
            self.assertIn(f"-D{scheme}.proxyHost=127.0.0.1", arguments)
            self.assertIn(f"-D{scheme}.proxyPort=10808", arguments)
        self.assertIn("-Dhttp.nonProxyHosts=localhost|127.0.0.1", arguments)


if __name__ == "__main__":
    unittest.main()
