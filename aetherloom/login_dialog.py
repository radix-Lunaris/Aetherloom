"""Login-only WebView child. Native application screens remain in Tk."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from .game_accounts import dpapi
from .runtime import hidden_process

def collect_credentials(title,submit,server,url,theme):
    command=[sys.executable,"--login-dialog"] if getattr(sys,"frozen",False) else [sys.executable,str(Path(__file__).resolve().parent.parent/"desktop.py"),"--login-dialog"]
    with tempfile.TemporaryDirectory(prefix="aetherloom-login-") as folder:
        destination=Path(folder)/"result"
        environment=dict(os.environ,AETHERLOOM_LOGIN_CONTEXT=json.dumps(dict(title=title,submit=submit,server=server,url=url,theme=theme)),AETHERLOOM_LOGIN_RESULT=str(destination))
        result=subprocess.run(command,env=environment,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,**hidden_process())
        if result.returncode:
            raise ValueError("登录窗口未能正常加载，请检查 WebView2 运行时")
        if destination.is_file():
            return json.loads(dpapi(destination.read_bytes(),True))
    return None


def main():
    import webview
    destination=os.environ.pop("AETHERLOOM_LOGIN_RESULT","")
    context=json.loads(os.environ.pop("AETHERLOOM_LOGIN_CONTEXT",'{"server":true,"title":"登录 Aetherloom","submit":"登录","theme":"dark"}'))
    body=None
    window=None

    def get_context():
        return context

    def submit(value):
        nonlocal body
        expected={"username","password","remember","url"} if context.get("server") else {"username","password","role"}
        if not isinstance(value,dict) or set(value)!=expected:
            raise ValueError("无效登录表单")
        if not value.get("username") or not value.get("password"):
            raise ValueError("请输入账号与密码")
        body=value
        window.destroy()

    def cancel():
        window.destroy()

    page=Path(__file__).with_name("panel")/"desktop-login.html"
    window=webview.create_window(context.get("title","Aetherloom"),str(page),width=840,height=600,min_size=(740,560))
    window.expose(get_context,submit,cancel)
    webview.settings["ALLOW_FILE_URLS"]=False
    def smoke():
        if "--smoke-test" not in sys.argv:return
        if not window.events.loaded.wait(15):raise RuntimeError("Login did not load")
        import time
        for _ in range(70):
            if window.evaluate_js("document.documentElement.dataset.ready==='true'"):
                window.destroy()
                return
            time.sleep(.1)
        window.destroy()
        raise RuntimeError("Login bridge did not initialize")
    webview.start(smoke,gui="edgechromium",private_mode=True)
    if body is not None:
        if not destination:raise RuntimeError("Missing login response channel")
        Path(destination).write_bytes(dpapi(json.dumps(body).encode()))
