"""Interactive live LittleSkin verification. Credentials never enter files, logs or CLI arguments."""
from pathlib import Path
import json
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import customtkinter as ctk
from aetherloom.diagnostics import close
from aetherloom.game_accounts import GameAccounts, skin_property
from aetherloom.web_desktop import Desktop


class VerifyWindow(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("LittleSkin 实网验证")
        self.geometry("560x500")
        self.minsize(520, 460)
        self.accounts = None
        self.result = None
        self.profiles = []
        self.choice = None
        self.choice_ready = threading.Event()
        self.cancelled = False
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        ctk.CTkLabel(self, text="LittleSkin 实网验证", font=ctk.CTkFont(size=23, weight="bold")).pack(anchor="w", padx=28, pady=(25, 5))
        ctk.CTkLabel(self, text="凭据仅在本进程内使用，不写入命令行、文件或日志。完成后注销本次测试令牌。", wraplength=490, justify="left").pack(anchor="w", padx=28, pady=(0, 18))
        self.username = ctk.CTkEntry(self, placeholder_text="LittleSkin 邮箱或账号", width=490)
        self.username.pack(padx=28, pady=7)
        self.password = ctk.CTkEntry(self, placeholder_text="LittleSkin 密码", show="•", width=490)
        self.password.pack(padx=28, pady=7)
        self.password.bind("<Return>", lambda _event: self.start())
        self.start_button = ctk.CTkButton(self, text="开始验证", command=self.start)
        self.start_button.pack(padx=28, pady=12, anchor="w")
        self.status = ctk.CTkLabel(self, text="等待输入", wraplength=490, justify="left")
        self.status.pack(anchor="w", padx=28, pady=8)
        self.role_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.role_frame.pack(fill="x", padx=28, pady=8)
        self.result_box = ctk.CTkTextbox(self, height=145)
        self.result_box.pack(fill="both", expand=True, padx=28, pady=12)
        self.result_box.configure(state="disabled")

    def start(self):
        username, password = self.username.get().strip(), self.password.get()
        self.password.delete(0, "end")
        if not username or not password:
            self.status.configure(text="请输入账号和密码")
            return
        self.start_button.configure(state="disabled")
        self.status.configure(text="正在连接 LittleSkin，请稍候…")
        threading.Thread(target=self.verify, args=(username, password), daemon=True).start()

    def verify(self, username, password):
        try:
            with tempfile.TemporaryDirectory() as directory:
                self.accounts = GameAccounts(directory)
                self.result, self.profiles = self.accounts.login(username, password)
                if len(self.profiles) == 1:
                    self.choice = self.profiles[0]
                    self.choice_ready.set()
                else:
                    self.after(0, self.show_role_choices)
                self.choice_ready.wait()
                if self.cancelled or not self.choice:
                    return
                key = self.accounts.add(self.result, self.choice)
                try:
                    auth = self.accounts.refresh(key, self.choice["name"], self.choice["id"])
                    signed = skin_property(self.choice["id"])
                    avatar = None
                    if signed:
                        desktop = Desktop.__new__(Desktop)
                        desktop.data = {"desktop_roles": {self.choice["id"]: {"skin": key}}}
                        desktop.skin_accounts = self.accounts
                        desktop.faces = {}
                        desktop.face_sources = {}
                        avatar = desktop._face({"id": self.choice["id"]})
                    summary = {
                        "login": True,
                        "profile_count": len(self.profiles),
                        "selected_profile": self.choice,
                        "refresh": bool(auth.access_token),
                        "signed_skin": bool(signed),
                        "avatar_download": bool(avatar and avatar.startswith("data:image/png;base64,")),
                    }
                    self.after(0, lambda: self.complete(summary))
                finally:
                    self.accounts.remove(key)
        except Exception as error:
            self.after(0, lambda: self.fail(str(error)))
        finally:
            close()

    def show_role_choices(self):
        if self.cancelled:
            return
        self.status.configure(text="登录成功。此账号有多个角色，请选择后完成刷新和皮肤验证。")
        choices = {profile["name"] + " · " + profile["id"][:8]: profile for profile in self.profiles}
        menu = ctk.CTkOptionMenu(self.role_frame, values=list(choices))
        menu.pack(fill="x", pady=5)
        menu.set(next(iter(choices)))
        def choose():
            self.choice = choices[menu.get()]
            self.choice_ready.set()
            self.status.configure(text="正在刷新授权并检查签名皮肤与头像…")
            for child in self.role_frame.winfo_children():
                child.configure(state="disabled")
        ctk.CTkButton(self.role_frame, text="验证所选角色", command=choose).pack(anchor="w", pady=8)

    def complete(self, summary):
        print("LittleSkin live verification: " + json.dumps(summary, ensure_ascii=False), flush=True)
        self.status.configure(text="实网验证完成；本次测试令牌已注销。")
        self.result_box.configure(state="normal")
        self.result_box.insert("1.0", json.dumps(summary, ensure_ascii=False, indent=2))
        self.result_box.configure(state="disabled")
        self.start_button.configure(text="验证完成", state="disabled")

    def fail(self, error):
        print("LittleSkin live verification failed: " + error, flush=True)
        self.status.configure(text="验证失败：" + error)
        self.start_button.configure(text="重新验证", state="normal")

    def cancel(self):
        self.cancelled = True
        self.choice_ready.set()
        self.destroy()


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    VerifyWindow().mainloop()
