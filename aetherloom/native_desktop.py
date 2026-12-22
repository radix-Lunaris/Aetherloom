"""Native launcher interface backed by the shared desktop controller."""
import json
from math import ceil
import os
from pathlib import Path
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import customtkinter as ctk
from .web_desktop import Desktop
from .gui import apply_widget_theme
from .diagnostics import close


class Native(Desktop):
    def _dialog(self, kind, **kwargs):
        reply=queue.Queue()
        def choose():
            options={"parent":self.window}
            if kind=="FOLDER":
                value=filedialog.askdirectory(**options)
                reply.put((value,) if value else ())
            elif kind=="SAVE":
                value=filedialog.asksaveasfilename(initialfile=kwargs.get("save_filename",""),**options)
                reply.put((value,) if value else ())
            else:
                value=filedialog.askopenfilenames(**options)
                reply.put(value)
        self.window.dispatch.put(choose)
        return reply.get()


class Button(ctk.CTkButton):
    """Give every action visible press, hover and completion feedback."""
    def __init__(self,parent,**kwargs):
        self.handler=kwargs.pop("command",lambda:None)
        kwargs.setdefault("height",35)
        kwargs.setdefault("corner_radius",7)
        super().__init__(parent,command=self.activate,**kwargs)
        self._held=False
        self.bind("<ButtonPress-1>",self.press,add="+")
        self.bind("<ButtonRelease-1>",self.release,add="+")

    def press(self,_event):
        if self.cget("state")=="disabled":return
        self._held=True
        self.configure(border_width=2)
    def release(self,_event):
        self._held=False
        self.after(140,lambda:self.configure(border_width=0) if self.winfo_exists() else None)
    def activate(self):
        self.configure(border_width=3)
        for delay,width in ((70,2),(130,1),(190,0)):
            self.after(delay,lambda value=width:self.configure(border_width=value) if self.winfo_exists() else None)
        self.handler()


class Window(ctk.CTk):
    def __init__(self,directory=None):
        apply_widget_theme()
        super().__init__()
        self.controller=Native(directory)
        self.controller.window=self
        self.dispatch=queue.Queue()
        self.state_data={}
        self.signatures={}
        self.page="home"
        self.category="mods"
        self.calls=0
        self.title("Aetherloom")
        self.geometry("1220x850")
        self.minsize(1020,700)
        mark=Path(__file__).with_name("panel")/"mark.ico"
        if os.name=="nt":self.iconbitmap(str(mark))
        self.grid_columnconfigure(1,weight=1)
        self.grid_rowconfigure(2,weight=1)
        top=ctk.CTkFrame(self,corner_radius=0)
        top.grid(row=0,column=0,columnspan=2,sticky="ew")
        ctk.CTkLabel(top,text="Aetherloom",font=ctk.CTkFont(size=20,weight="bold")).pack(side="left",padx=20,pady=10)
        self.account=Button(top,text="登录软件账号",command=self.account_menu)
        self.account.pack(side="right",padx=15,pady=8)
        self.progress_panel=ctk.CTkFrame(self,corner_radius=22)
        self.progress_panel.grid(row=3,column=1,padx=12,pady=8)
        self.progress_panel.grid_remove()
        self.progress_panel.grid_columnconfigure(0,weight=1)
        self.progress_text=ctk.CTkLabel(self.progress_panel,text="准备就绪",anchor="w",justify="left",width=500,wraplength=500)
        self.progress_text.grid(row=0,column=0,sticky="ew",padx=12)
        self.percent=ctk.CTkLabel(self.progress_panel,text="0%")
        self.percent.grid(row=0,column=1,padx=15)
        self.progress_bar=ctk.CTkProgressBar(self.progress_panel,height=4)
        self.progress_bar.grid(row=1,column=0,columnspan=2,sticky="ew",padx=16,pady=(3,11))
        self.progress_bar.set(0)
        left=ctk.CTkFrame(self,width=215)
        left.grid(row=2,column=0,sticky="ns",padx=(10,4),pady=8)
        self.navigation={}
        for key,label in (("accounts","游戏账号"),("home","开始游戏"),("instance","实例管理"),("versions","实例列表"),("rooms","共享世界"),("network","联机状态"),("logs","运行记录"),("settings","设置")):
            button=Button(left,text=label,anchor="w",command=lambda p=key:self.show(p))
            button.pack(fill="x",padx=4,pady=4)
            self.navigation[key]=button
        ctk.CTkLabel(left,text="离线角色",anchor="w").pack(fill="x",padx=8,pady=(18,5))
        self.role_value=tk.StringVar()
        self.role_list=ctk.CTkFrame(left,fg_color="transparent")
        self.role_list.pack(fill="x")
        ctk.CTkLabel(left,text="游戏实例",anchor="w").pack(fill="x",padx=8,pady=(15,5))
        self.version_value=tk.StringVar()
        self.version_list=ctk.CTkFrame(left,fg_color="transparent")
        self.version_list.pack(fill="x")
        self.content=ctk.CTkFrame(self,fg_color="transparent")
        self.content.grid(row=2,column=1,sticky="nsew",padx=12,pady=8)
        self.content.grid_columnconfigure(0,weight=1)
        self.content.grid_rowconfigure(0,weight=1)
        self.pages={}
        titles={"accounts":"游戏账号","home":"开始游戏","instance":"实例管理","versions":"实例列表","rooms":"共享世界","network":"联机状态","logs":"运行记录","settings":"设置"}
        for name,title in titles.items():
            page=ctk.CTkScrollableFrame(self.content)
            page.grid(row=0,column=0,sticky="nsew")
            ctk.CTkLabel(page,text=title,font=ctk.CTkFont(size=24,weight="bold"),anchor="w").pack(fill="x",padx=15,pady=15)
            self.pages[name]=page
        self.build()
        self.protocol("WM_DELETE_WINDOW",self.shutdown)
        self.after(50,self.tick)
        self.after(200,lambda:self.call(self.controller._restore))
        if "--smoke-test" not in sys.argv:
            self.after(0,self.controller.start_nat_monitor)
        self.bind("<Destroy>",self._stop_nat_monitor,add="+")
        self.after(5000,self.refresh)
        self.show("home")

    def action(self,parent,text,fn):
        widget=Button(parent,text=text,command=fn)
        widget.pack(side="left",padx=5,pady=7)
        return widget

    def row(self,parent):
        row=ctk.CTkFrame(parent,fg_color="transparent")
        row.pack(fill="x",padx=10,pady=4)
        return row

    def call(self,fn,done=None):
        self.calls+=1
        self.progress_text.configure(text="正在处理…")
        def work():
            try:
                result=fn()
                if done:self.dispatch.put(lambda value=result:done(value))
            except Exception as error:
                text=str(error)
                self.dispatch.put(lambda:self.controller._note(text))
            finally:self.dispatch.put(lambda:setattr(self,"calls",self.calls-1))
        threading.Thread(target=work,daemon=True).start()

    def invoke(self,action,payload=None,done=None):
        def finish(result):
            if result.get("error"):
                messagebox.showerror("操作未完成",result["error"],parent=self)
                return
            value=result.get("value")
            if action=="skin" and isinstance(value,dict) and value.get("requires_role"):
                self.choose_skin_role(value["roles"])
            elif done:done(value)
        self.call(lambda:self.controller.invoke(action,payload or {}),finish)

    def show(self,name):
        self.page=name
        self.pages[name]._parent_frame.tkraise()
        for key,button in self.navigation.items():
            button.configure(border_width=0,fg_color=("#e4ecff","#2b3550") if key==name else "transparent",
                             text_color=("#1b3e82","#c1d8ff") if key==name else ("#344054","#d0d5dd"),
                             hover_color=("#e4ecff","#2b3550"))
        if name=="instance" and self.controller.data.get("version"):self.files()
        if name=="rooms" and self.controller.api:self.invoke("refresh")
        if name=="network" and not self.controller.nat and "--smoke-test" not in __import__("sys").argv:self.invoke("nat")

    def build(self):
        home=self.pages["home"]
        ctk.CTkLabel(home,text="使用左侧单选圈选择离线角色和游戏实例。",anchor="w").pack(fill="x",padx=15,pady=10)
        row=self.row(home)
        self.offline=self.action(row,"离线启动",lambda:self.invoke("offline"))
        self.online=self.action(row,"在线启动",self.online_start)
        self.room_hint=ctk.CTkLabel(home,text="尚未绑定在线房间",anchor="w")
        self.room_hint.pack(fill="x",padx=15,pady=8)
        self.action(self.row(home),"前往共享世界",lambda:self.show("rooms"))
        row=self.row(self.pages["accounts"])
        self.action(row,"添加离线角色",self.add_role)
        self.action(row,"绑定 LittleSkin 皮肤",self.skin)
        self.action(row,"解绑皮肤",lambda:self.invoke("skin",{"unlink":True}))
        self.accounts=ctk.CTkFrame(self.pages["accounts"],fg_color="transparent")
        self.accounts.pack(fill="x")
        row=self.row(self.pages["versions"])
        self.action(row,"添加游戏根目录",lambda:self.invoke("root"))
        self.root_choice=ctk.CTkOptionMenu(self.pages["versions"],values=["尚未选择"],command=lambda root:self.invoke("select_root",{"root":root}))
        self.root_choice.pack(fill="x",padx=15,pady=8)
        self.instances=ctk.CTkFrame(self.pages["versions"],fg_color="transparent")
        self.instances.pack(fill="x")
        row=self.row(self.pages["instance"])
        for key,label in (("mods","模组"),("packs","资源包"),("schematics","原理图")):
            self.action(row,label,lambda c=key:self.select_category(c))
        row=self.row(self.pages["instance"])
        self.action(row,"添加本地文件",lambda:self.invoke("file_action",{"category":self.category,"mode":"add"},lambda _:self.files()))
        self.action(row,"打开目录",lambda:self.invoke("file_action",{"category":self.category,"mode":"open"}))
        self.file_query=ctk.CTkEntry(self.pages["instance"],placeholder_text="搜索本地文件")
        self.file_query.pack(fill="x",padx=15,pady=8)
        self.file_query.bind("<KeyRelease>",lambda _:self.render_files())
        self.file_rows=ctk.CTkFrame(self.pages["instance"],fg_color="transparent")
        self.file_rows.pack(fill="x")
        self.files_data=[]
        self.rooms=ctk.CTkFrame(self.pages["rooms"],fg_color="transparent")
        self.rooms.pack(fill="x")
        self.action(self.row(self.pages["rooms"]),"检测本地存档",self.worlds)
        self.world_rows=ctk.CTkFrame(self.pages["rooms"],fg_color="transparent")
        self.world_rows.pack(fill="x")
        row=self.row(self.pages["network"])
        self.nat_button=self.action(row,"重新检测 NAT",lambda:self.invoke("nat"))
        self.action(row,"停止共享会话",lambda:self.invoke("stop"))
        self.network_box=ctk.CTkTextbox(self.pages["network"],height=510)
        self.network_box.pack(fill="both",expand=True,padx=15,pady=12)
        self.network_box.configure(state="disabled")
        self.action(self.row(self.pages["logs"]),"另存日志",lambda:self.invoke("export"))
        self.logs=ctk.CTkTextbox(self.pages["logs"],height=500)
        self.logs.pack(fill="both",expand=True,padx=15,pady=12)
        self.logs.configure(state="disabled")
        self.fields={}
        ctk.CTkLabel(self.pages["settings"],text="最大内存",anchor="w").pack(fill="x",padx=15,pady=(10,3))
        physical=self.controller.snapshot()["physical_memory"]
        self.memory_slider=ctk.CTkSlider(self.pages["settings"],from_=512,to=max(768,min(65536,physical)),command=self.memory_changed)
        self.memory_slider.pack(fill="x",padx=20,pady=10)
        for key,title in (("memory","最大内存 MiB"),("transfer_workers","传输线程 1–256"),("run","运行目录"),("window_width","窗口宽度"),("window_height","窗口高度")):
            row=self.row(self.pages["settings"])
            ctk.CTkLabel(row,text=title,width=160,anchor="w").pack(side="left")
            entry=ctk.CTkEntry(row)
            entry.pack(side="left",fill="x",expand=True,padx=8)
            self.fields[key]=entry
        row=self.row(self.pages["settings"])
        self.theme=ctk.CTkOptionMenu(row,values=["system","light","dark"],command=lambda value:ctk.set_appearance_mode(value))
        self.theme.pack(side="left",padx=5,pady=8)
        self.action(row,"保存设置",self.save_settings)
        row=self.row(self.pages["settings"])
        self.java_mode=ctk.CTkOptionMenu(row,values=["auto","manual"])
        self.java_mode.pack(side="left",padx=5)
        self.action(row,"选择 Java",lambda:self.invoke("java"))
        self.action(row,"下载推荐 Java",lambda:self.invoke("java_download"))
        self.java_label=ctk.CTkLabel(self.pages["settings"],text="",wraplength=700,anchor="w")
        self.java_label.pack(fill="x",padx=15)
        self.action(self.row(self.pages["settings"]),"Host 局域网预设",self.host_settings)
        extra=self.row(self.pages["settings"])
        self.isolation=ctk.CTkOptionMenu(extra,values=["auto","on","off"])
        self.isolation.pack(side="left",padx=5)
        self.fullscreen=ctk.CTkCheckBox(extra,text="全屏")
        self.fullscreen.pack(side="left",padx=10)
        self.log_level=ctk.CTkOptionMenu(extra,values=["INFO","DEBUG","TRACE","WARNING","ERROR"])
        self.log_level.pack(side="left",padx=5)
        self.instance_icon=ctk.CTkOptionMenu(extra,values=["grass","ore","pumpkin"])
        self.instance_icon.pack(side="left",padx=5)

    def memory_changed(self,value):
        field=self.fields["memory"]
        field.delete(0,"end")
        field.insert(0,str(int(value)//256*256))


    def add_role(self,identity=None):
        old=self.state_data.get("roles",{}).get(identity,{})
        name=simpledialog.askstring("离线角色","玩家名",initialvalue=old.get("name",""),parent=self)
        if not name:return
        value=simpledialog.askstring("离线角色","UUID，可留空自动生成",initialvalue=identity or "",parent=self)
        if value is not None:self.invoke("role",{"id":identity,"name":name,"uuid":value})

    def skin(self):
        username=simpledialog.askstring("LittleSkin","皮肤账号",parent=self)
        if not username:return
        password=simpledialog.askstring("LittleSkin","密码",show="*",parent=self)
        if password:self.invoke("skin",{"username":username,"password":password})

    def choose_skin_role(self,roles):
        """Complete a multi-profile LittleSkin login without exposing its tokens."""
        dialog=ctk.CTkToplevel(self)
        dialog.title("选择 LittleSkin 角色")
        dialog.geometry("460x235")
        dialog.transient(self)
        ctk.CTkLabel(dialog,text="此账号包含多个游戏角色，请选择要绑定的角色：").pack(pady=(22,8),padx=20)
        choices={row["name"]+" · "+row["id"][:8]:row["name"] for row in roles}
        menu=ctk.CTkOptionMenu(dialog,values=list(choices))
        menu.pack(fill="x",padx=24,pady=8)
        menu.set(next(iter(choices)))
        row=ctk.CTkFrame(dialog,fg_color="transparent")
        row.pack(fill="x",padx=20,pady=18)
        def cancel():
            self.controller.pending_skin=None
            dialog.destroy()
        def confirm():
            selected=choices[menu.get()]
            dialog.destroy()
            self.invoke("skin",{"role":selected})
        Button(row,text="取消",command=cancel).pack(side="left",padx=6)
        Button(row,text="绑定所选角色",command=confirm).pack(side="right",padx=6)
        dialog.protocol("WM_DELETE_WINDOW",cancel)
        dialog.grab_set()

    def account_menu(self):
        dialog=ctk.CTkToplevel(self)
        dialog.title("Aetherloom 软件账号")
        dialog.geometry("460x360")
        dialog.transient(self)
        if self.controller.user:
            ctk.CTkLabel(dialog,text=self.controller.user["name"]).pack(pady=15)
            self.action(self.row(dialog),"用户中心",lambda:self.invoke("center"))
            def logout():
                self.invoke("logout",done=lambda _:dialog.destroy())
            self.action(self.row(dialog),"退出 / 更换账号",logout)
            return
        entries={}
        for key,title in (("url","服务器"),("username","软件账号"),("password","密码")):
            ctk.CTkLabel(dialog,text=title).pack()
            entry=ctk.CTkEntry(dialog,width=390,show="*" if key=="password" else "")
            entry.pack(pady=4)
            if key=="url":entry.insert(0,self.controller.data["url"])
            entries[key]=entry
        remember=ctk.CTkCheckBox(dialog,text="记住登录")
        remember.pack(pady=10)
        def login():
            body={k:e.get() for k,e in entries.items()}
            body["remember"]=bool(remember.get())
            self.invoke("login",body,lambda _:dialog.destroy())
        self.action(self.row(dialog),"登录",login)

    def save_settings(self):
        body={key:field.get() for key,field in self.fields.items()}
        body.update(theme=self.theme.get(),java_mode=self.java_mode.get(),isolation=self.isolation.get(),
                    fullscreen="1" if self.fullscreen.get() else "0",log_level=self.log_level.get(),icon=self.instance_icon.get())
        self.invoke("settings",body)
        self.controller._note("已提交设置")

    def host_settings(self):
        popup=ctk.CTkToplevel(self)
        popup.title("Host 局域网预设")
        popup.geometry("620x700")
        popup.transient(self)
        page=ctk.CTkScrollableFrame(popup)
        page.pack(fill="both",expand=True,padx=12,pady=12)
        values=self.controller.data.get("host_presets",{})
        fields={}
        options={"pvp":["允许","禁止"],"mode":["生存","创造","冒险","旁观"],"difficulty":["","和平","简单","普通","困难"],"time":["","白天","正午","夜晚","午夜"],"weather":["","晴天","下雨","雷暴"]}
        names={"pvp":"PVP","mode":"游戏模式","difficulty":"难度","time":"时间","weather":"天气","players":"玩家上限","view_distance":"视距","simulation_distance":"模拟距离","world_border":"世界边界","game_rules":"游戏规则","allowlist":"软件账号允许列表"}
        for key,title in names.items():
            row=self.row(page)
            ctk.CTkLabel(row,text=title,width=120).pack(side="left")
            widget=ctk.CTkOptionMenu(row,values=options[key]) if key in options else ctk.CTkEntry(row)
            widget.pack(side="left",fill="x",expand=True,padx=7)
            if key in options:widget.set(values.get(key,options[key][0]))
            else:widget.insert(0,values.get(key,""))
            fields[key]=widget
        cheats=ctk.CTkCheckBox(page,text="允许作弊")
        cheats.pack(pady=10)
        if values.get("cheats"):cheats.select()
        def save():
            body={key:widget.get() for key,widget in fields.items()}
            body.update(cheats=bool(cheats.get()),official_auth=False)
            self.invoke("settings",{"host_presets":body},lambda _:popup.destroy())
        self.action(self.row(page),"保存 Host 预设",save)

    def select_category(self,key):
        self.category=key
        self.files()
    def files(self):
        self.invoke("files",{"category":self.category},self.files_loaded)
    def files_loaded(self,rows):
        self.files_data=rows or []
        self.render_files()
    def render_files(self):
        self.clear(self.file_rows)
        for item in self.files_data:
            if self.file_query.get().casefold() not in item["name"].casefold():continue
            row=self.row(self.file_rows)
            ctk.CTkLabel(row,text=item.get("title",item["name"])+" "+item.get("version",""),wraplength=400).pack(side="left",padx=8)
            if self.category=="mods":
                self.action(row,"启用" if item["disabled"] else "停用",lambda i=item:self.invoke("file_action",{"category":"mods","mode":"toggle","name":i["name"]},lambda _:self.files()))
                self.action(row,"检查更新",lambda i=item:self.invoke("mod_update",{"name":i["name"]},lambda value,i=i:self.mod_update(i,value)))
    def mod_update(self,item,value):
        if value.get("status")=="update" and messagebox.askyesno("模组更新","下载 "+value["version"]+"？",parent=self):
            self.invoke("mod_update",{"name":item["name"],"install":True})
        else:messagebox.showinfo("模组更新",{"current":"已是最新版","unlisted":"没有匹配版本"}.get(value.get("status"),"正在下载"),parent=self)

    def worlds(self):
        self.invoke("worlds",done=self.draw_worlds)
    def draw_worlds(self,worlds):
        self.clear(self.world_rows)
        for world in worlds or []:
            row=self.row(self.world_rows)
            if world.get("icon"):
                import base64
                from io import BytesIO
                from PIL import Image
                cover=ctk.CTkImage(Image.open(BytesIO(base64.b64decode(world["icon"].split(",",1)[1]))),size=(48,48))
                ctk.CTkLabel(row,text="",image=cover).pack(side="left",padx=8)
            ctk.CTkLabel(row,text=world["world_name"]+" · "+world.get("game_version","")).pack(side="left",padx=8)
            self.action(row,"发布",lambda item=world:self.publish(item))
            self.action(row,"区块清理",lambda item=world:self.prune(item))
    def publish(self,item):
        name=simpledialog.askstring("发布世界","共享房间名称",initialvalue=item["world_name"],parent=self)
        if name and messagebox.askyesno("发布世界","确认该世界属于当前版本和所选离线角色？",parent=self):
            self.invoke("publish",{"world":item["folder"],"name":name,"confirmed":True})
    def prune(self,item):
        threshold=simpledialog.askinteger("区块清理","InhabitedTime 阈值",minvalue=0,parent=self)
        if threshold is None:return
        make=messagebox.askyesno("区块清理","生成清理副本？否表示仅预览。",parent=self)
        self.invoke("prune",{"world":item["folder"],"threshold":threshold,"copy":make})

    def online_start(self,room=None,inspection=False):
        room=room or self.state_data.get("room")
        selected=next((r for r in self.state_data.get("rooms",[]) if r["id"]==room),None)
        if not selected:
            self.show("rooms")
            return
        if inspection:
            self._start_online(room, inspection)
        else:
            self._confirm_online_start(room, selected.get("name") or room)

    def _confirm_online_start(self, room, name):
        existing = getattr(self, "_online_confirmation", None)
        if existing and existing.winfo_exists():
            existing.lift()
            return

        dialog = self._online_confirmation = ctk.CTkToplevel(self)
        dialog.withdraw()
        dialog.title("确认在线启动")
        dialog.transient(self)
        dialog.resizable(False, False)
        dialog.geometry(f"390x218+{self.winfo_rootx() + max(0, (self.winfo_width() - 390) // 2)}"
                        f"+{self.winfo_rooty() + max(0, (self.winfo_height() - 218) // 2)}")
        content = ctk.CTkFrame(dialog, corner_radius=14)
        content.pack(fill="both", expand=True, padx=12, pady=12)
        ctk.CTkLabel(content, text="确认在线启动当前世界？", anchor="w",
                     font=ctk.CTkFont(size=18, weight="bold")).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(content, text=name, anchor="w", wraplength=325,
                     font=ctk.CTkFont(size=14, weight="bold")).pack(fill="x", padx=16)
        note = ctk.CTkLabel(content, text="正在确认 Host 名额…", anchor="w")
        note.pack(fill="x", padx=16)
        progress = ctk.CTkProgressBar(content, height=5)
        progress.configure(width=235)
        progress.pack(anchor="w", padx=16, pady=(12, 6))
        controls = ctk.CTkFrame(content, fg_color="transparent")
        controls.pack(fill="x", padx=11, pady=(0, 7))
        user = (self.state_data.get("user") or {}).get("name")
        timer = None
        ticket = None

        def release():
            if ticket and ticket.get("reservation"):
                self.invoke("release_online", {"room":room, "reservation":ticket["reservation"]})

        def finish(accepted):
            if self._online_confirmation is not dialog:
                return
            self._online_confirmation = None
            if timer is not None:
                dialog.after_cancel(timer)
            dialog.destroy()
            if accepted and ticket and user == (self.state_data.get("user") or {}).get("name"):
                self._start_online(room, False, ticket, release)
            else:
                release()

        start = self.action(controls, "确认启动", lambda: finish(True))
        start.configure(state="disabled")
        progress.set(0)
        start.pack_configure(side="right")
        cancel = self.action(controls, "取消", lambda: finish(False))
        cancel.pack_configure(side="right")
        if accent := getattr(self, "accent_color", None):
            start.configure(fg_color=accent, text_color="#ffffff")
            progress.configure(progress_color=accent)

        dialog.protocol("WM_DELETE_WINDOW", lambda: finish(False))
        dialog.bind("<Escape>", lambda _: finish(False))
        dialog.deiconify()
        dialog.wait_visibility()
        dialog.grab_set()
        cancel.focus_set()
        def reserved(result):
            nonlocal ticket
            ticket = result.get("value")
            if self._online_confirmation is not dialog:
                release()
                return
            if result.get("error"):
                finish(False)
                messagebox.showerror("操作未完成",result["error"],parent=self)
                return
            note.configure(text="倒计时结束后自动启动，可随时取消。")
            start.configure(state="normal")
            deadline = time.monotonic() + 5

            def update():
                nonlocal timer
                timer = None
                remaining = max(0, deadline - time.monotonic())
                if remaining == 0:
                    finish(True)
                    return
                progress.set(remaining / 5)
                start.configure(text=f"确认启动（{ceil(remaining)}s）")
                timer = dialog.after(50, update)

            update()

        self.call(lambda: self.controller.invoke("reserve_online", {"room":room}), reserved)

    def _start_online(self, room, inspection, ticket=None, release=lambda: None):
        body = {"room":room, "inspection":inspection, **(ticket or {})}
        if inspection:
            self.invoke("recovery", body)
            return
        if body.get("recover") and not messagebox.askyesno(
                "恢复会话", "使用最近已确认云版本接管？", parent=self):
            release()
            return
        if not body.get("join_only") and room in self.state_data.get("pending_rooms", ()):
            if not messagebox.askyesno("确认覆盖托管副本",
                    "继续将用云端版本覆盖本机未上传进度，无法撤销。确定继续？取消后可做离线恢复检查。", parent=self):
                release()
                return
            body["restart"] = True
        previous = self.state_data.get("bound_identity", {}).get(room)
        if previous and previous.replace("-", "") != self.state_data.get("role"):
            if not messagebox.askyesno("确认角色", "房间旧 UUID 与当前角色不同，确认使用当前身份？", parent=self):
                release()
                return
            body["identity_confirmed"] = True

        def started(result):
            if result.get("error"):
                release()
                messagebox.showerror("操作未完成", result["error"], parent=self)

        self.call(lambda: self.controller.invoke("online", body), started)

    @staticmethod
    def clear(parent):
        for child in parent.winfo_children():child.destroy()
    @staticmethod
    def write(box,text):
        box.configure(state="normal")
        box.delete("1.0","end")
        box.insert("end",text)
        box.configure(state="disabled")
    def render_rooms(self,items):
        position=self.pages["rooms"]._parent_canvas.yview()[0]
        self.clear(self.rooms)
        labels={"idle":"空闲","preparing":"准备中","ready":"可加入","uploading":"上传中","recovery_required":"等待恢复"}
        for room in items:
            card=ctk.CTkFrame(self.rooms)
            card.pack(fill="x",padx=10,pady=8)
            top=self.row(card)
            ctk.CTkLabel(top,text=room.get("name",room["id"]),font=ctk.CTkFont(size=17,weight="bold")).pack(side="left",padx=8)
            label="游戏中" if room.get("playing") else labels.get(room["state"],room["state"])
            ctk.CTkLabel(top,text="● "+label+"　当前 Host："+(room.get("host") or "—"),text_color="#60b98a" if room["state"]=="ready" else "#d29956").pack(side="right",padx=8)
            binding=self.state_data.get("bindings",{}).get(room["id"],{})
            info=room.get("environment","")
            try:
                value=json.loads(info)
                info=" · ".join(str(value[k]) for k in ("minecraft","loader","loader_version") if value.get(k))
            except (ValueError,TypeError):pass
            ctk.CTkLabel(card,text=info+" · 所有者 "+room["owner"],anchor="w").pack(fill="x",padx=20)
            if binding:ctk.CTkLabel(card,text="本机 "+str(binding.get("version"))+"\n"+str(binding.get("world")),anchor="w",wraplength=700).pack(fill="x",padx=20)
            row=self.row(card)
            if binding:self.action(row,"在线启动",lambda r=room:self.online_start(r["id"]))
            self.action(row,"选中",lambda r=room:self.invoke("select_room",{"room":r["id"]}))
            self.action(row,"绑定目录",lambda r=room:self.invoke("bind",{"room":r["id"]}))
            self.action(row,"成员",lambda r=room:self.invoke("room_admin",{"room":r["id"],"action":"members"},lambda members:messagebox.showinfo("成员","\n".join(m["actor"]+" · "+m["role"] for m in members),parent=self)))
            if binding:
                self.action(row,"恢复检查",lambda r=room:self.online_start(r["id"],True))
                self.action(row,"下载",lambda r=room:self.invoke("download",{"room":r["id"]}))
            if room.get("can_manage"):
                row=self.row(card)
                self.action(row,"改名",lambda r=room:self.rename_room(r))
                self.action(row,"恢复审批",lambda r=room:self.invoke("room_admin",{"room":r["id"],"action":"recoveries"},lambda items,r=r:self.approve(r,items)))
                self.action(row,"删除",lambda r=room:self.delete_room(r))
        self.update_idletasks()
        self.pages["rooms"]._parent_canvas.yview_moveto(position)
    def rename_room(self,room):
        name=simpledialog.askstring("共享房间","新名称",initialvalue=room["name"],parent=self)
        if name:self.invoke("room_admin",{"room":room["id"],"action":"rename","name":name})
    def approve(self,room,items):
        if not items:
            messagebox.showinfo("恢复审批","暂无恢复候选",parent=self)
            return
        popup=ctk.CTkToplevel(self)
        popup.title("恢复审批")
        for item in items:
            self.action(self.row(popup),str(item["id"]),lambda c=item:self.invoke("room_admin",{"room":room["id"],"action":"approve","candidate":c["id"]}))
    def delete_room(self,room):
        if messagebox.askyesno("删除共享房间","删除 "+room["name"]+"？",parent=self):
            self.invoke("room_admin",{"room":room["id"],"action":"delete"})

    def tick(self):
        try:
            while True:self.dispatch.get_nowait()()
        except queue.Empty:pass
        if not self.winfo_exists():return
        state=self.controller.snapshot()
        self.state_data=state
        failure=state.get("login_error")
        if failure and self.signatures.get("login-error")!=failure["attempt"]:
            self.signatures["login-error"]=failure["attempt"]
            lines=[failure["message"]]
            if failure.get("reason"):
                lines.append("封禁原因："+failure["reason"])
            if failure.get("code")=="account_banned":
                expires=failure.get("expires_at")
                lines.append(time.strftime("将于 %Y-%m-%d %H:%M 解封",time.localtime(expires))
                             if expires is not None else "账号已被永久封禁")
            messagebox.showerror("登录失败","\n".join(lines),parent=self)
        self.role_value.set(state.get("role") or "")
        self.version_value.set(state.get("version") or "")
        for key,value,draw in (
            ("roles",state["roles"],self.render_roles),
            ("versions",[state["versions"],state["roots"]],lambda _:self.render_versions(state)),
            ("rooms",[state["rooms"],state["bindings"],state["room"]],lambda _:self.render_rooms(state["rooms"])),
            ("logs",state["logs"],lambda lines:self.write(self.logs,"\n".join(lines))),
            ("network",state["network"],self.render_network)):
            signature=json.dumps(value,sort_keys=True)
            if signature!=self.signatures.get(key):
                self.signatures[key]=signature
                draw(value)
        user=state["user"]
        if hasattr(self,"render_user"):self.render_user(user)
        else:self.account.configure(text=(user.get("nickname") or user["name"]) if user else "登录软件账号")
        room=next((r for r in state["rooms"] if r["id"]==state["room"]),None)
        self.room_hint.configure(text="在线房间："+(room["name"] if room else "未绑定"))
        self.offline.configure(state="disabled" if state["busy"] else "normal")
        self.online.configure(state="disabled" if state["busy"] else "normal")
        nat_busy=state["network"]["nat"].get("measuring",False)
        self.nat_button.configure(text="测量中…" if nat_busy else "重新检测 NAT",
                                  state="disabled" if nat_busy else "normal")
        self.render_task(state["task"])
        selection=(state["root"],state["version"])
        if self.signatures.get("settings")!=selection:
            self.signatures["settings"]=selection
            for entry in self.fields.values():entry.delete(0,"end")
            for key,entry in self.fields.items():entry.insert(0,str(state["settings"].get(key) or ""))
            self.memory_slider.set(float(state["settings"].get("memory") or 4096))
            self.isolation.set(state["settings"].get("isolation") or "auto")
            self.log_level.set(state["settings"].get("log_level") or "INFO")
            self.instance_icon.set(state["settings"].get("icon") or "grass")
            if str(state["settings"].get("fullscreen"))=="1":self.fullscreen.select()
            self.theme.set(state["settings"].get("theme") or "system")
            self.java_mode.set(state["settings"].get("java_mode") or "auto")
            ctk.set_appearance_mode(self.theme.get())
        self.java_label.configure(text=state["settings"].get("java") or "Java 自动发现")
        self.after(120,self.tick)

    def render_roles(self,roles):
        self.clear(self.role_list)
        self.clear(self.accounts)
        for identity,role in roles.items():
            radio=ctk.CTkRadioButton(self.role_list,text=role["name"],variable=self.role_value,value=identity,
                command=lambda key=identity:self.invoke("role",{"id":key,"mode":"select"}))
            radio.pack(fill="x",padx=8,pady=7)
            row=self.row(self.accounts)
            ctk.CTkLabel(row,text=role["name"]+" · "+identity,wraplength=420).pack(side="left",padx=8)
            self.action(row,"编辑",lambda key=identity:self.add_role(key))
            self.action(row,"复制 UUID",lambda key=identity:self.copy_uuid(key))
            self.action(row,"删除",lambda key=identity:self.invoke("role",{"id":key,"mode":"delete"}))
    def copy_uuid(self,key):
        self.clipboard_clear()
        self.clipboard_append(key)
        self.controller._note("UUID 已复制")
    def render_versions(self,state):
        self.clear(self.version_list)
        self.clear(self.instances)
        self.root_choice.configure(values=state["roots"] or ["尚未选择"])
        self.root_choice.set(state["root"] or "尚未选择")
        for version in state["versions"]:
            key=version["id"]
            ctk.CTkRadioButton(self.version_list,text=key,variable=self.version_value,value=key,
                command=lambda key=key:self.invoke("version",{"version":key})).pack(fill="x",padx=8,pady=7)
            ctk.CTkLabel(self.instances,text=key+" · "+version.get("minecraft",""),anchor="w").pack(fill="x",padx=20,pady=8)
    def render_network(self,net):
        from .network_status import human_bytes
        phase=net["phase"]
        metrics=net["metrics"]
        counts=metrics.get("path_bytes",{})
        def flow(direction):
            return human_bytes(metrics.get("bytes_"+direction))+"（中继 "+human_bytes(counts.get("relay",{}).get(direction))+" / 直连 "+human_bytes(counts.get("direct",{}).get(direction))+"）"
        peers=net["peers"]
        lines=[
            "状态　　　　"+str(phase.get("phase","未启动")),
            "身份　　　　"+str(phase.get("role","—")),
            "通路　　　　"+" / ".join(sorted({p for peer in peers for p in peer["paths"]})),
            "网络类型　　"+net["nat"].get("nat","未测量"),
            "入站可达　　"+net["nat"].get("inbound","未测量"),
            f"打洞进度　　已打通 {net['direct']}/{net['targets']} 个对端",
            "房间　　　　"+str(phase.get("room") or self.state_data.get("room") or "—"),
            "房间内在线　"+str(net.get("presence") or "—"),
            "已加入世界　"+str(phase.get("world_players","—")),
            "本地连接　　"+str(metrics.get("local_links","—")),
            "实时速度　　↑ "+human_bytes(metrics.get("speed_up"))+"/s　↓ "+human_bytes(metrics.get("speed_down"))+"/s",
            "累计流量　　↑ "+flow("up")+"\n　　　　　　↓ "+flow("down"),"",
        ]
        for peer in peers:
            paths=[]
            for path in peer["paths"]:
                ms=peer.get(path+"_rtt_ms")
                paths.append(path+(f" · {ms:.1f} ms" if type(ms) in (int,float) else ""))
            lines.append(peer["name"]+"　"+" / ".join(paths)+"　"+str(peer.get("direct_endpoint","")))
        self.write(self.network_box,"\n".join(lines))
        textbox=self.network_box._textbox
        textbox.tag_configure("direct",foreground="#48ba80")
        textbox.tag_configure("relay",foreground="#d69a48")
        textbox.tag_configure("good",foreground="#48ba80")
        textbox.tag_configure("warn",foreground="#d69a48")
        for index,line in enumerate(lines,1):
            tag=None
            if index>13 and "direct" in line:tag="direct"
            elif index>13 and "relay" in line:tag="relay"
            elif line.startswith("网络类型") and net["nat"].get("subtype")=="cone":tag="good"
            elif line.startswith("网络类型") and net["nat"].get("subtype","").startswith("sym"):tag="warn"
            elif line.startswith("入站可达") and net["nat"].get("filtering") in ("eif","adf","adf_or_eif"):tag="good"
            if tag:textbox.tag_add(tag,f"{index}.0",f"{index}.end")
    def render_task(self,task):
        if not task["active"]:
            if self.progress_bar.cget("mode")=="indeterminate":
                self.progress_bar.stop()
                self.progress_bar.configure(mode="determinate")
            self.progress_panel.grid_remove()
            return
        self.progress_panel.grid()
        progress=task["progress"]
        message=task["message"]
        if task["pid"] is not None:
            message+=f"\n游戏进程 {task['pid']} 已启动"
        if progress.get("unit")=="bytes" and (progress["total"] or progress["stage"]=="transfer"):
            message+=f"\n{progress['done']/1e6:.2f} MB / {progress['total']/1e6:.2f} MB"
        elif progress.get("unit") in ("files","blocks") and progress["total"]:
            unit="文件" if progress["unit"]=="files" else "数据块"
            message+=f"\n{progress['done']} / {progress['total']} 个{unit}"
        if progress.get("workers"):
            message+=f" · {progress['workers']} 线程"
        self.progress_text.configure(text=message)
        percent=progress.get("percent")
        self.percent.configure(text="" if percent is None else f"{percent:.1f}%")
        if percent is None:
            if self.progress_bar.cget("mode")!="indeterminate":
                self.progress_bar.configure(mode="indeterminate")
                self.progress_bar.start()
        else:
            if self.progress_bar.cget("mode")!="determinate":
                self.progress_bar.stop()
                self.progress_bar.configure(mode="determinate")
            self.progress_bar.set(percent/100)

    def _stop_nat_monitor(self,event):
        if event.widget is self:
            self.controller.stop_nat_monitor()

    def refresh(self):
        if self.controller.api and not self.calls:self.invoke("refresh")
        self.after(5000,self.refresh)
    def shutdown(self):
        if self.controller.job or self.calls:
            self.controller._note("请先完成当前任务或结束共享会话")
            return
        close()
        self.destroy()


def main():
    import sys
    ctk.set_default_color_theme("blue")
    window=Window()
    if "--smoke-test" in sys.argv:
        window.after(1800,window.destroy)
    window.mainloop()
