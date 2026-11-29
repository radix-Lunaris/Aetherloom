"""Real-window regression for native materials and account menu, with isolated data."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
sys.argv.append("--smoke-test")

from pathlib import Path
import tempfile,time,json
from unittest.mock import patch
import customtkinter as ctk
from aetherloom.polished_native import PolishedWindow,Tip
from aetherloom.diagnostics import close

with tempfile.TemporaryDirectory() as folder,patch.object(PolishedWindow,"refresh",lambda self:None):
 w=PolishedWindow(Path(folder)/"cfg")
 def settle():
  for _ in range(18):w.update();time.sleep(.02)
 try:
  settle()
  assert isinstance(w.role_list.master,ctk.CTkFrame) and not isinstance(w.role_list.master,ctk.CTkScrollableFrame)
  w.controller.user={"name":"tester","nickname":"Test Avatar","role":"admin","avatar":"fox"}
  w.controller._role({"name":"charrr"});settle()
  assert "管理员" in w.account.cget("text")
  assert w.account.cget("image") is not None
  w.schedule_user_menu();settle()
  assert w.user_menu and w.user_menu.overrideredirect()
  w.close_user_menu()
  hint=Tip(w.account,"用户中心与账号操作");hint.show();settle()
  assert hint.popup.attributes("-transparentcolor")=="#010203"
  hint.hide()
  for theme in ("暗色","亮色"):
   w.theme_changed(theme);settle()
   for name in ("accounts","versions","network","settings"):
    w.show(name);settle()
    page=w.pages[name]
    assert all(not isinstance(child,__import__("tkinter").Label) for child in page.winfo_children())
    actual=page._parent_canvas.cget("bg")
    assert actual==page._apply_appearance_mode(page.cget("fg_color")),(theme,name,actual)
  w.show("accounts");settle()
  signature=repr(w.accounts.winfo_children())
  w.show("accounts");settle()
  assert repr(w.accounts.winfo_children())==signature
  w.controller.user=None;settle()
  assert w.account.cget("image") is None and "登录" in w.account.cget("text")
  print("PASS avatar/role header, hover dropdown, fixed navigation, dark/light continuity, stable current page and logout",flush=True)
 finally:close();w.destroy()
