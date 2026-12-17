"""Login child isolation and the shared web/native model contract."""
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from aetherloom import login_dialog


class LoginDialogTests(unittest.TestCase):
    def test_encrypted_result_is_private_and_removed(self):
        destinations=[]
        def run(command, **kwargs):
            env=kwargs["env"]
            context=json.loads(env["AETHERLOOM_LOGIN_CONTEXT"])
            self.assertNotIn("password",context)
            self.assertEqual(context["theme"],"light")
            destination=Path(env["AETHERLOOM_LOGIN_RESULT"])
            destinations.append(destination)
            destination.write_bytes(b"windows-user-encrypted")
            self.assertEqual(kwargs["stdout"],subprocess.DEVNULL)
            return subprocess.CompletedProcess(command,0)
        with patch.object(login_dialog.subprocess,"run",side_effect=run), patch.object(login_dialog,"dpapi",return_value=b'{"username":"test","password":"dummy"}') as decrypt:
            result=login_dialog.collect_credentials("Login","Login",True,"https://example.invalid","light")
            self.assertEqual(result["username"],"test")
            decrypt.assert_called_once_with(b"windows-user-encrypted",True)
        self.assertFalse(destinations[0].exists())

    def test_cancel_and_child_failure(self):
        with patch.object(login_dialog.subprocess,"run",return_value=subprocess.CompletedProcess([],0)):
            self.assertIsNone(login_dialog.collect_credentials("Login","Login",False,"","dark"))
        with patch.object(login_dialog.subprocess,"run",return_value=subprocess.CompletedProcess([],1,stderr=b"PRIVATE-DATA")):
            with self.assertRaisesRegex(ValueError,"WebView2"):
                login_dialog.collect_credentials("Login","Login",False,"","dark")

    def test_web_and_popup_share_one_six_face_model(self):
        panel=Path(__file__).resolve().parents[1]/"aetherloom"/"panel"
        for name in ("index.html","desktop-login.html"):
            self.assertIn('src="particle-block.js"',(panel/name).read_text(encoding="utf8"))
        source=(panel/"particle-block.js").read_text(encoding="utf8")
        self.assertEqual(source.count("origin:["),6)
        self.assertIn("const resolution=96",source)
        self.assertIn("pointermove",source)
        self.assertIn("pointercancel",source)
        self.assertIn("prefers-reduced-motion",source)
        self.assertIn("data-world",(panel/"index.html").read_text(encoding="utf8"))
        self.assertNotIn("data-world",(panel/"desktop-login.html").read_text(encoding="utf8"))
