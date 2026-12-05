"""Image-backed native launcher surfaces and compact desktop interaction."""
import base64
from io import BytesIO
import math
from pathlib import Path
import time
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageTk
from .native_desktop import Window, Button
from .diagnostics import close

ASSETS=Path(__file__).with_name("ui_assets")
INK=("#213149","#e7edf6")
MUTED=("#64738a","#9aabc2")
PAPER=("#eef2f8","#202a3b")
CARD=("#fbfcff","#29364b")
LINE=("#dbe3ef","#3c4c64")
ACCENT=("#416cbd","#a7c6ff")
SELECTED=("#dce8ff","#314d73")
ACCENTS={"松石绿":"#477c70","暮紫":"#796899","琥珀":"#99713f","玫瑰":"#a3667e","石墨":"#566471","湖蓝":"#416cbd"}
def tint(color,target,amount):
    values=[int(color[i:i+2],16) for i in (1,3,5)]
    return "#"+"".join(f"{round(v+(target-v)*amount):02x}" for v in values)



class Tip:
    def __init__(self,widget,text):
        self.widget,self.text,self.popup=widget,text,None
        self.job=None
        widget.bind("<Enter>",self.schedule,add="+")
        widget.bind("<Leave>",self.hide,add="+")
        widget.bind("<ButtonPress-1>",self.hide,add="+")
        widget.bind("<Destroy>",self.hide,add="+")
    def schedule(self,_=None):
        self.job=self.widget.after(450,self.show)
    def show(self):
        self.job=None
        if not self.widget.winfo_exists():return
        self.popup=ctk.CTkToplevel(self.widget)
        self.popup.overrideredirect(True)
        self.popup.attributes("-topmost",True)
        self.popup.geometry(f"+{self.widget.winfo_rootx()}+{self.widget.winfo_rooty()+self.widget.winfo_height()+5}")
        mask="#010203"
        self.popup.configure(fg_color=mask)
        if __import__("os").name=="nt":self.popup.attributes("-transparentcolor",mask)
        frame=ctk.CTkFrame(self.popup,fg_color=CARD,bg_color=mask,corner_radius=10,border_width=1,border_color=LINE)
        frame.pack(fill="both",expand=True)
        ctk.CTkLabel(frame,text=self.text,fg_color="transparent",text_color=INK,font=ctk.CTkFont(size=12)).pack(padx=12,pady=6)
    def hide(self,_=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job=None
        if self.popup:
            self.popup.destroy()
            self.popup=None


def symbol(name,color="#45618b"):
    image=Image.new("RGBA",(96,96))
    draw=ImageDraw.Draw(image)
    width=7
    if name=="edit":
        draw.line([(25,70),(65,30)],fill=color,width=width)
        draw.polygon([(18,78),(22,59),(36,73)],fill=color)
        draw.line([(59,20),(76,37)],fill=color,width=width)
    elif name=="copy":
        draw.rounded_rectangle((34,30,75,79),radius=6,outline=color,width=width)
        draw.line([(23,65),(23,17),(62,17)],fill=color,width=width)
    elif name=="delete":
        draw.line([(23,28),(73,28)],fill=color,width=width)
        draw.line([(36,16),(60,16)],fill=color,width=width)
        draw.rounded_rectangle((28,29,68,80),radius=6,outline=color,width=width)
        draw.line([(42,42),(42,66)],fill=color,width=5)
        draw.line([(55,42),(55,66)],fill=color,width=5)
    elif name=="refresh":
        draw.arc((18,18,78,78),30,325,fill=color,width=width)
        draw.polygon([(78,20),(81,42),(58,34)],fill=color)
    elif name in ("enabled","disabled"):
        draw.ellipse((18,18,78,78),outline=color,width=width)
        if name=="enabled":draw.line([(30,48),(43,62),(67,34)],fill=color,width=width)
        else:draw.line([(30,48),(66,48)],fill=color,width=width)
    elif name=="arrow":
        draw.line([(26,39),(48,61),(70,39)],fill=color,width=width)
    elif name=="folder":
        draw.polygon([(15,30),(15,20),(43,20),(52,30),(80,30),(80,75),(15,75)],outline=color,width=width)
    elif name=="play":
        draw.polygon([(34,20),(77,48),(34,76)],fill=color)
    else:
        draw.ellipse((20,20,76,76),outline=color,width=width)
        draw.line([(48,30),(48,66)],fill=color,width=width)
        draw.line([(30,48),(66,48)],fill=color,width=width)
    light=Image.new("RGBA",image.size,"#365775")
    dark=Image.new("RGBA",image.size,"#d6e7ff")
    light.putalpha(image.getchannel("A"));dark.putalpha(image.getchannel("A"))
    return ctk.CTkImage(light_image=light,dark_image=dark,size=(24,24))


class MovingTabs(ctk.CTkFrame):
    def __init__(self,parent,items,selected,command):
        super().__init__(parent,fg_color="transparent",width=8+114*len(items),height=44)
        self.items,self.command,self.selected=items,command,selected
        self.canvas=tk.Canvas(self,width=8+114*len(items),height=44,highlightthickness=0,cursor="hand2",takefocus=True)
        self.canvas.pack(fill="both",expand=True)
        self.position=4
        self.timer=None
        self.canvas.bind("<Button-1>",lambda e:self.select(items[min(len(items)-1,max(0,int((e.x-4)/114)))][0]))
        self.canvas.bind("<Left>",lambda _:self.step(-1))
        self.canvas.bind("<Right>",lambda _:self.step(1))
        self.canvas.bind("<FocusIn>",lambda _:self.draw())
        self.canvas.bind("<FocusOut>",lambda _:self.draw())
        self.select(selected,notify=False)
    def color(self,pair):
        return pair[0] if ctk.get_appearance_mode()=="Light" else pair[1]
    def step(self,offset):
        index=next(i for i,(key,_) in enumerate(self.items) if key==self.selected)
        self.select(self.items[(index+offset)%len(self.items)][0])
    def draw(self):
        background=self.color(("#e5ebf5","#182335"))
        self.canvas.configure(bg=background)
        self.canvas.delete("all")
        x=self.position
        self.canvas.create_rectangle(x,5,x+110,39,fill=self.color(SELECTED),outline=self.color(SELECTED),width=1)
        for i,(key,label) in enumerate(self.items):
            self.canvas.create_text(59+i*114,22,text=label,fill=self.color(ACCENT if key==self.selected else MUTED),
                                    font=("Microsoft YaHei UI",12,"bold" if key==self.selected else "normal"))
    def select(self,key,notify=True):
        if notify and key==self.selected:return
        target=4+next(i for i,(name,_) in enumerate(self.items) if name==key)*114
        self.selected=key
        if self.timer:self.after_cancel(self.timer)
        start=self.position
        def move(frame=0):
            t=min(1,frame/11)
            self.position=start+(target-start)*(1-(1-t)**3)
            self.draw()
            self.timer=self.after(16,lambda:move(frame+1)) if t<1 else None
        move()
        if notify:self.command(key)


class SplitLaunch(tk.Canvas):
    """Draw on the real wallpaper crop; no opaque frame between launch actions."""
    def __init__(self,parent,label,command,choices):
        super().__init__(parent,width=204,height=60,highlightthickness=0,bd=0,cursor="hand2",takefocus=True)
        self.title,self.command,self.choices=label,command,choices
        self.main=self
        self.subtitle=""
        self.enabled=True
        self.warning=False
        self.hover=0.
        self.animation=None
        self.pending=None
        self.menu=None
        self.bind("<Configure>",lambda _:self.draw())
        self.bind("<Motion>",self.motion)
        self.bind("<Leave>",lambda _:(self.cancel(),self.animate(0)))
        self.bind("<ButtonPress-1>",lambda _:self.animate(.45))
        self.bind("<ButtonRelease-1>",self.click)
        self.bind("<Return>",lambda _:self.command() if self.enabled else None)
        self.bind("<space>",lambda _:self.command() if self.enabled else None)
        self.bind("<Down>",lambda _:self.open(choices))
    def configure(self,cnf=None,**kwargs):
        changed=False
        if "state" in kwargs:
            value=kwargs.pop("state")!="disabled"
            changed|=value!=self.enabled;self.enabled=value
        if "text_color" in kwargs:
            value=kwargs.pop("text_color")!=INK
            changed|=value!=self.warning;self.warning=value
        if "text" in kwargs:kwargs.pop("text")
        result=super().configure(cnf,**kwargs) if cnf is not None or kwargs else None
        if changed:self.draw()
        return result
    config=configure
    def animate(self,target):
        if self.animation:self.after_cancel(self.animation)
        start=self.hover
        def step(frame=0):
            t=min(1,frame/7)
            self.hover=start+(target-start)*(1-(1-t)**3)
            self.draw()
            self.animation=self.after(16,lambda:step(frame+1)) if t<1 else None
        step()
    def motion(self,event):
        self.animate(1)
        if event.x>169:self.schedule(self.choices)
        else:self.cancel()
    def click(self,event):
        self.animate(1)
        if event.x>169:self.open(self.choices)
        elif self.enabled:self.command()
    def draw(self):
        if not hasattr(self.master,"background"):return
        width,height=204,60
        x,y=self.winfo_x(),self.winfo_y()
        base=self.master.background.crop((x,y,x+width,y+height)).convert("RGBA")
        layer=Image.new("RGBA",(width,height))
        brush=ImageDraw.Draw(layer)
        rgb=tuple(int(ACCENT[0][i:i+2],16) for i in (1,3,5))
        opacity=int((222 if self.enabled else 130)+self.hover*20)
        brush.rounded_rectangle((1,1,202,58),radius=12,fill=(*rgb,min(255,opacity)),outline=(255,255,255,70),width=1)
        brush.line((169,13,169,46),fill=(255,255,255,65))
        self.photo=ImageTk.PhotoImage(Image.alpha_composite(base,layer))
        self.delete("all")
        self.create_image(0,0,image=self.photo,anchor="nw")
        color="#ffffff" if self.enabled else "#d9dfdc"
        self.create_text(84,21 if self.subtitle else 30,text=self.title,fill=color,font=("Microsoft YaHei UI",12,"bold"))
        if self.subtitle:
            subtitle=self.subtitle if len(self.subtitle)<22 else self.subtitle[:20]+"…"
            self.create_text(84,42,text=subtitle,fill="#ffe0ac" if self.warning else "#ecf0ec",font=("Microsoft YaHei UI",9))
        self.create_line(181,27,186,32,191,27,fill="white",width=2)
    def display(self,subtitle,enabled):
        self.subtitle,self.enabled=subtitle,enabled
        self.draw()

    def schedule(self,choices):
        self.cancel()
        self.pending=self.after(250,lambda:self.open(choices))
    def cancel(self,_=None):
        if self.pending:self.after_cancel(self.pending);self.pending=None
    def open(self,choices):
        self.cancel()
        if self.menu and self.menu.winfo_exists():
            self.menu.focus_force()
            return
        self.menu=ctk.CTkToplevel(self)
        self.menu.overrideredirect(True)
        self.menu.attributes("-topmost",True)
        self.menu.configure(fg_color=CARD)
        options=choices()
        scroll=ctk.CTkScrollableFrame(self.menu,width=300,height=min(300,max(65,len(options)*43)),fg_color=CARD)
        scroll.pack(fill="both",expand=True,padx=5,pady=5)
        for title,action in options:
            def select(fn=action):
                self.menu.destroy()
                fn()
            Button(scroll,text=title,anchor="w",width=286,fg_color="transparent",hover_color=SELECTED,
                   text_color=INK,command=select).pack(fill="x",pady=3)
        if not options:ctk.CTkLabel(scroll,text="暂无可选择项",text_color=MUTED).pack(pady=12)
        self.menu.update_idletasks()
        x=max(0,self.winfo_rootx()+self.winfo_width()-self.menu.winfo_reqwidth())
        y=max(0,self.winfo_rooty()-self.menu.winfo_reqheight()-8)
        self.menu.geometry(f"+{x}+{y}")
        self.menu.focus_force()
        self.menu.bind("<Escape>",lambda _:self.menu.destroy())
        self.menu.bind("<FocusOut>",lambda _:self.menu.after(150,self.dismiss))
    def dismiss(self):
        if self.menu.winfo_exists():
            focused=self.menu.focus_get()
            if focused is None or not str(focused).startswith(str(self.menu)+"."):
                self.menu.destroy()


class Landscape(ctk.CTkFrame):
    def __init__(self,parent):
        super().__init__(parent,fg_color="transparent",corner_radius=0)
        self.canvas=tk.Canvas(self,highlightthickness=0,bd=0)
        self.canvas.pack(fill="both",expand=True)
        self.source=Image.open(ASSETS/"landscape.webp").convert("RGB")
        self.photo=None
        self.job=None
        self.canvas.bind("<Configure>",self.schedule)
        self.canvas.create_text(28,28,text="开始游戏",font=("Microsoft YaHei UI",22,"bold"),anchor="sw",fill="white",tags="title")
    def schedule(self,_=None):
        if self.job:self.after_cancel(self.job)
        self.job=self.after(65,self.paint)
    def paint(self):
        self.job=None
        w,h=max(1,self.canvas.winfo_width()),max(1,self.canvas.winfo_height())
        background=ImageOps.fit(self.source,(w,h),method=Image.Resampling.LANCZOS)
        shade=Image.new("RGBA",(w,h))
        draw=ImageDraw.Draw(shade)
        for y in range(max(0,h-190),h):
            alpha=int(115*(y-(h-190))/190)
            draw.line((0,y,w,y),fill=(9,20,32,max(0,alpha)))
        background=Image.alpha_composite(background.convert("RGBA"),shade)
        self.background=background
        self.photo=ImageTk.PhotoImage(background)
        self.canvas.delete("wallpaper")
        self.canvas.create_image(0,0,image=self.photo,anchor="nw",tags="wallpaper")
        self.canvas.tag_lower("wallpaper")
        self.canvas.coords("title",30,h-24)
        for child in self.winfo_children():
            if isinstance(child,SplitLaunch):child.draw()


class PolishedWindow(Window):
    def __init__(self,directory=None):
        self.editor=None
        self.avatar_cache={}
        self.face_loading=set()
        self.face_retry={}
        self.glass_jobs={}
        self.glass_images={}
        self.last_current=None
        self.last_home=None
        ctk.ThemeManager.theme["CTkFont"]["family"]="Microsoft YaHei UI"
        super().__init__(directory)
        self.title("Aetherloom")
        self.geometry("1180x780")
        self.minsize(980,650)
        self.configure(fg_color=PAPER)
        top=self.account.master
        top.grid_configure(column=1,columnspan=1)
        top.configure(fg_color=("#edf2fa","#172337"))
        for child in top.winfo_children():
            if isinstance(child,ctk.CTkLabel):child.destroy()
        brand=ctk.CTkFrame(self,fg_color=PAPER,corner_radius=0,width=227)
        brand.grid(row=0,column=0,sticky="nsew",padx=(12,0))
        ctk.CTkLabel(brand,text="Aetherloom",text_color=INK,font=ctk.CTkFont(family="Georgia",size=25,weight="bold",slant="italic"),anchor="w").pack(fill="x",padx=12,pady=(8,0))
        from . import __version__
        ctk.CTkLabel(brand,text=f"v{__version__}  ·  Powered by Lunaris",text_color=MUTED,font=ctk.CTkFont(size=10),anchor="w").pack(fill="x",padx=13,pady=(0,7))
        self.user_menu=None
        self.user_menu_job=None
        self.user_signature=None
        self.account.configure(height=40,corner_radius=10)
        self.account.bind("<Enter>",lambda _:self.schedule_user_menu(),add="+")
        self.account.bind("<Leave>",lambda _:self.schedule_user_close(),add="+")
        self.account.configure(fg_color=("#e0e9f8","#263b59"),text_color=INK,hover_color=SELECTED)
        left=self.role_list.master
        left.grid_configure(row=1,rowspan=2,padx=(12,0),pady=(10,12))
        left.configure(fg_color=("#e9eff8","#19263b"),corner_radius=12)
        for button in self.navigation.values():button.pack_configure(pady=3)
        self.progress_panel.grid_configure(row=1,column=1,columnspan=1,padx=(22,24),pady=(10,4))
        self.progress_panel.configure(fg_color=("#e5edf8","#202f45"),corner_radius=10)
        self.progress_text.configure(font=ctk.CTkFont(size=12),text_color=MUTED)
        self.percent.configure(text_color=ACCENT,font=ctk.CTkFont(size=12,weight="bold"))
        self.progress_bar.configure(height=4,progress_color=("#557bbf","#95baff"))
        self.content.grid_configure(padx=(18,16),pady=(5,12))
        for child in left.winfo_children():
            if isinstance(child,ctk.CTkLabel):
                if child.cget("text")=="离线角色":child.configure(text="当前游戏账号",text_color=MUTED,font=ctk.CTkFont(size=11))
                elif child.cget("text")=="游戏实例":child.configure(text="当前游戏实例",text_color=MUTED,font=ctk.CTkFont(size=11))
        for name,page in self.pages.items():
            page.configure(fg_color=PAPER,corner_radius=12)
            self.install_glass(name,page)
        old_home=self.pages["home"]
        old_home.destroy()
        self.home=Landscape(self.content)
        self.home.grid(row=0,column=0,sticky="nsew")
        self.pages["home"]=self.home
        self.launch_offline=SplitLaunch(self.home,"离线启动",lambda:self.invoke("offline"),self.offline_choices)
        self.launch_offline.place(relx=1,rely=1,x=-242,y=-24,anchor="se")
        self.launch_online=SplitLaunch(self.home,"在线启动",self.online_start,self.online_choices)
        self.launch_online.place(relx=1,rely=1,x=-24,y=-24,anchor="se")
        self.offline=self.launch_offline.main
        self.online=self.launch_online.main
        self.room_hint=ctk.CTkLabel(self.home,text="")
        self.theme.configure(values=["跟随系统","亮色","暗色"],command=self.theme_changed)
        self.java_mode.configure(values=["自动选择 Java","手动指定 Java"])
        self.isolation.configure(values=["自动判断版本隔离","启用独立运行目录","共用游戏根目录"])
        self.instance_icon.configure(values=["默认加载器图标","草方块","矿石","南瓜"])
        self.decorate_settings()
        self.apply_accent(self.controller.data.get("accent","#477c70"))
        self.show("home")
        self.update_idletasks()

    def action(self,parent,text,fn):
        widget=Button(parent,text=text,command=fn,width=max(62,min(130,len(text)*11+20)),height=29,
                      font=ctk.CTkFont(size=12),corner_radius=7,
                      fg_color="transparent",text_color=INK,hover_color=SELECTED)
        widget.pack(side="right",padx=4,pady=7)
        return widget

    def tiny(self,parent,icon,label,fn):
        widget=Button(parent,text="",image=symbol(icon,ACCENT[0] if ctk.get_appearance_mode()=="Light" else "#c5d8ef"),width=36,height=36,corner_radius=10,fg_color=("#eef2f7","#33445c"),
                      text_color=INK,hover_color=SELECTED,command=fn)
        widget.pack(side="right",padx=3,pady=6)
        Tip(widget,label)
        return widget

    def card(self,parent,selected=False):
        card=ctk.CTkFrame(parent,fg_color=SELECTED if selected else CARD,border_color=ACCENT if selected else LINE,
                         border_width=1,corner_radius=12)
        card.pack(fill="x",padx=14,pady=6)
        return card

    def build(self):
        super().build()
        for child in self.pages["instance"].winfo_children():
            if isinstance(child,ctk.CTkFrame) and not isinstance(child,(ctk.CTkEntry,ctk.CTkScrollableFrame)):
                buttons=[b for b in child.winfo_children() if isinstance(b,Button)]
                if len(buttons)==3 and any(b.cget("text")=="模组" for b in buttons):
                    for b in buttons:b.destroy()
                    self.tabs=MovingTabs(child,[("mods","模组"),("packs","资源包"),("schematics","原理图")],"mods",self.select_category)
                    self.tabs.pack(side="left",pady=7)
        self.file_query.configure(placeholder_text="按名称、模组 ID 或版本搜索")
        self.network_box.pack_forget()
        self.network_panel=ctk.CTkFrame(self.pages["network"],fg_color="transparent")
        self.network_panel.pack(fill="both",expand=True,padx=7,pady=8)
        self.network_values={}
        self.peer_panel=None

    def install_glass(self,name,page):
        # Tk child windows cannot alpha-blend over an image. Keep one continuous
        # precomposited material instead of stacking image labels and canvases.
        self.glass_images[name]=[None,None,None]
        page.bind("<Configure>",lambda _:self.schedule_glass(name,page),add="+")
        self.schedule_glass(name,page)
    def schedule_glass(self,name,page):
        if name in self.glass_jobs:
            try:self.after_cancel(self.glass_jobs[name])
            except tk.TclError:pass
        self.glass_jobs[name]=self.after(80,lambda:self.paint_glass(name,page))
    def paint_glass(self,name,page):
        self.glass_jobs.pop(name,None)
        if not page.winfo_exists():return
        mode=ctk.get_appearance_mode()
        if self.glass_images[name][2]==mode:return
        page.configure(fg_color=PAPER,bg_color=PAPER,corner_radius=12)
        page._parent_frame.configure(fg_color=PAPER,bg_color=PAPER)
        page._parent_canvas.configure(bg=page._apply_appearance_mode(PAPER))
        # Let CTk propagate the common background into transparent descendants.
        for child in page.winfo_children():
            if isinstance(child,ctk.CTkLabel):
                child.configure(fg_color="transparent",bg_color=PAPER)
            elif isinstance(child,ctk.CTkFrame) and child.cget("border_width")==0:
                child.configure(bg_color=PAPER)
        self.glass_images[name][2]=mode

    def show(self,name):
        if getattr(self,"_shown_page",None)==name:return
        self._shown_page=name
        if name=="home" and hasattr(self,"home"):
            self.page=name
            self.home.tkraise()
            for key,b in self.navigation.items():b.configure(fg_color=SELECTED if key==name else "transparent",text_color=INK)
            return
        super().show(name)
        if name in self.glass_images:self.schedule_glass(name,self.pages[name])

    def default_face(self,identity):
        choice="alex" if int(identity.replace("-","")[-2:] or "0",16)%2 else "steve"
        path=ASSETS/(choice+".png")
        if not path.is_file():path=Path(__file__).with_name("panel")/"avatar-grass.png"
        return Image.open(path).convert("RGBA")
    def avatar(self,identity,role,size=42):
        skin=self.controller.faces.get(role.get("skin"))
        key=(identity,skin,role.get("avatar"),size)
        if key not in self.avatar_cache:
            image=Image.open(BytesIO(base64.b64decode(skin.split(",",1)[1]))) if skin else self.default_face(identity)
            if not skin and role.get("avatar") in ("steve","alex"):
                image=Image.open(ASSETS/(role["avatar"]+".png"))
            image=image.resize((size*2,size*2),Image.Resampling.NEAREST)
            self.avatar_cache[key]=ctk.CTkImage(image,size=(size,size))
        return self.avatar_cache[key]
    def fetch_face(self,identity,role):
        skin=role.get("skin")
        if not skin or skin in self.face_loading or time.monotonic()<self.face_retry.get(skin,0):return
        self.face_loading.add(skin)
        def load():
            try:
                return self.controller._face({"id":identity})
            finally:
                self.face_loading.discard(skin)
                self.face_retry[skin]=time.monotonic()+30
        def done(value):
            if value is not None:self.face_retry.pop(skin,None)
            self.signatures.pop("roles",None)
            self.last_current=None
        self.call(load,done)

    def render_roles(self,roles):
        if not hasattr(self,"home"):
            return
        position=self.pages["accounts"]._parent_canvas.yview()[0]
        self.clear(self.accounts)
        for identity,role in roles.items():
            selected=identity==self.controller.data.get("desktop_role")
            card=self.card(self.accounts,selected)
            row=ctk.CTkFrame(card,fg_color="transparent")
            row.pack(fill="x",padx=12,pady=4)
            image=self.avatar(identity,role)
            face=ctk.CTkLabel(row,text="",image=image,width=48)
            face.pack(side="left",padx=(0,12),pady=10)
            text=ctk.CTkFrame(row,fg_color="transparent")
            text.pack(side="left",fill="x",expand=True,pady=9)
            name=ctk.CTkLabel(text,text=role["name"],anchor="w",font=ctk.CTkFont(size=16,weight="bold"),text_color=INK)
            name.pack(fill="x")
            ctk.CTkLabel(text,text=("已选择 · " if selected else "")+("离线身份 · LittleSkin 皮肤" if role.get("skin") else "离线身份"),anchor="w",text_color=MUTED,font=ctk.CTkFont(size=12)).pack(fill="x")
            self.tiny(row,"delete","删除游戏账号",lambda key=identity:self.remove_role(key))
            self.tiny(row,"copy","复制 UUID",lambda key=identity:self.copy_uuid(key))
            self.tiny(row,"edit","展开编辑",lambda key=identity,c=card:self.role_editor(c,key))
            choose=lambda _=None,key=identity:self.invoke("role",{"id":key,"mode":"select"},lambda _:self.identity_changed())
            for widget in (card,row,face,text,name):widget.bind("<Button-1>",choose,add="+")
            self.fetch_face(identity,role)
        self.pages["accounts"]._parent_canvas.yview_moveto(position)
        self.render_current()

    def identity_changed(self):
        self.signatures.pop("roles",None)
        self.last_current=None
    def remove_role(self,identity):
        if messagebox.askyesno("删除游戏账号","删除此角色配置？保留游戏文件和存档。",parent=self):
            self.invoke("role",{"id":identity,"mode":"delete"},lambda _:self.identity_changed())
    def add_role(self,identity=None):
        if identity is None:
            popup=ctk.CTkToplevel(self)
            popup.title("添加离线角色")
            popup.geometry("540x370")
            popup.transient(self)
            self.role_editor(popup,None)
        else:
            role=self.controller.data["desktop_roles"].get(identity)
            if role:self.render_roles(self.controller.data["desktop_roles"])

    def role_editor(self,card,identity):
        existing=getattr(card,"_role_edit",None)
        if existing and existing.winfo_exists():
            existing.destroy()
            return
        role=self.controller.data["desktop_roles"].get(identity,{})
        panel=ctk.CTkFrame(card,fg_color=PAPER,corner_radius=10)
        panel.pack(fill="x",padx=12,pady=(0,12))
        card._role_edit=panel
        name=ctk.CTkEntry(panel,placeholder_text="离线玩家名",height=36)
        name.pack(fill="x",padx=14,pady=(14,7));name.insert(0,role.get("name",""))
        uid=ctk.CTkEntry(panel,placeholder_text="UUID，留空自动生成",height=36)
        uid.pack(fill="x",padx=14,pady=7);uid.insert(0,identity or "")
        row=self.row(panel)
        avatar=tk.StringVar(value=role.get("avatar","auto"))
        for key,title in (("auto","自动皮肤"),("steve","Steve"),("alex","Alex")):
            ctk.CTkRadioButton(row,text=title,variable=avatar,value=key,width=100).pack(side="left",padx=4,pady=6)
        def save():
            self.invoke("role",{"id":identity,"name":name.get(),"uuid":uid.get(),"avatar":avatar.get()},lambda _:(panel.destroy(),self.identity_changed()))
        actions=self.row(panel)
        self.action(actions,"保存角色",save)
        self.action(actions,"取消",panel.destroy)
        panel.update_idletasks()

    def render_current(self):
        if not hasattr(self,"home"):return
        self.clear(self.role_list);self.clear(self.version_list)
        identity=self.controller.data.get("desktop_role")
        role=self.controller.data["desktop_roles"].get(identity)
        if role:
            self.current_role=Button(self.role_list,text=role["name"],image=self.avatar(identity,role,30),compound="left",
                                     anchor="w",fg_color="transparent",text_color=INK,hover_color=SELECTED,command=lambda:self.show("accounts"),width=180)
            self.current_role.pack(fill="x",padx=3,pady=4)
        else:
            Button(self.role_list,text="添加游戏账号",fg_color="transparent",text_color=INK,command=lambda:self.show("accounts")).pack(fill="x",pady=4)
        version=self.controller.data.get("version")
        current=next((v for v in self.controller.versions if v["id"]==version),None)
        image=self.loader_image(current or {},26)
        text=self.shorten(version or "选择游戏实例",21)
        Button(self.version_list,text=text,image=image,compound="left",anchor="w",fg_color="transparent",text_color=INK,
               hover_color=SELECTED,command=lambda:self.show("versions"),width=180).pack(fill="x",padx=3,pady=4)

    def loader_image(self,version,size=42):
        family=version.get("loader") or "vanilla"
        choice=self.controller.data.get("local_profiles",{}).get(self.controller.data.get("root","")+"|"+version.get("id",""),{}).get("icon")
        path=ASSETS/(family+".png")
        if choice in ("grass","ore","pumpkin"):path=Path(__file__).with_name("panel")/("avatar-"+choice+".png")
        if not path.is_file():path=Path(__file__).with_name("panel")/"avatar-grass.png"
        key=(str(path),size)
        if key not in self.avatar_cache:self.avatar_cache[key]=ctk.CTkImage(Image.open(path),size=(size,size))
        return self.avatar_cache[key]
    @staticmethod
    def shorten(text,length):
        return text if len(text)<=length else text[:length-1]+"…"

    def render_versions(self,state):
        if not hasattr(self,"home"):return
        self.clear(self.instances)
        self.root_choice.configure(values=state["roots"] or ["请选择游戏根目录"])
        self.root_choice.set(state["root"] or "请选择游戏根目录")
        for version in state["versions"]:
            key=version["id"]
            card=self.card(self.instances,key==state["version"])
            image=ctk.CTkLabel(card,text="",image=self.loader_image(version),width=55)
            image.pack(side="left",padx=14,pady=16)
            words=ctk.CTkFrame(card,fg_color="transparent")
            words.pack(side="left",fill="x",expand=True,pady=12)
            name=ctk.CTkLabel(words,text=key,anchor="w",font=ctk.CTkFont(size=16,weight="bold"),text_color=INK)
            name.pack(fill="x")
            loader={"neoforge":"NeoForge","forge":"Forge","fabric":"Fabric","quilt":"Quilt","vanilla":"原版"}
            detail=" · ".join(str(v) for v in (version.get("minecraft"),loader.get(version.get("loader")),version.get("loader_version")) if v)
            caption=ctk.CTkLabel(words,text=detail,anchor="w",text_color=MUTED)
            caption.pack(fill="x")
            indicator=ctk.CTkLabel(card,text="已选择" if key==state["version"] else "选择实例",text_color=ACCENT)
            indicator.pack(side="right",padx=20)
            def choose(_=None,value=key):
                self.invoke("version",{"version":value},lambda _:(self.signatures.pop("versions",None),self.render_current()))
            for widget in (card,image,words,name,caption,indicator):widget.bind("<Button-1>",choose,add="+")
        self.render_current()

    def online_start(self,room=None,inspection=False):
        selected=room or self.controller.data.get("selected_room")
        if selected and selected not in self.controller.data.get("room_bindings",{}) and not inspection:
            if messagebox.askyesno("绑定共享房间","将当前游戏实例绑定到选中的共享房间？",parent=self):
                self.invoke("bind",{"room":selected},lambda _:self.show("rooms"))
            return
        super().online_start(room,inspection)

    def offline_choices(self):
        if not self.controller.versions:return [("定位游戏根目录",lambda:self.invoke("root"))]
        return [(v["id"],lambda key=v["id"]:self.invoke("version",{"version":key},lambda _:(self.signatures.pop("versions",None),self.render_current()))) for v in self.controller.versions]
    def online_choices(self):
        if not self.controller.user:return [("登录 Aetherloom",self.account_menu)]
        return [(room.get("name",room["id"]),lambda r=room:self.invoke("select_room",{"room":r["id"]})) for room in self.controller.rooms]

    def tick(self):
        super().tick()
        if not self.winfo_exists() or not hasattr(self,"home"):return
        state=self.state_data
        self.render_user(state.get("user"))
        current=(state.get("role"),state.get("version"),tuple(self.controller.faces))
        if current!=self.last_current:
            self.last_current=current
            self.signatures.pop("roles",None)
            self.signatures.pop("versions",None)
            self.render_current()
        room=next((r for r in state["rooms"] if r["id"]==state["room"]),None)
        bound=bool(room and room["id"] in state["bound"] and state["user"])
        home=(state["version"],state["room"],state["busy"],bound,room.get("name") if room else None)
        if home!=self.last_home:
            self.last_home=home
            self.launch_offline.display(state.get("version") or "",not state["busy"])
            self.launch_online.display(room.get("name","")+(" · 未绑定" if not bound else "") if room else "未绑定",not state["busy"])
            self.launch_online.main.configure(text_color=INK if bound else ("#995321","#ffcc88"))
        self.launch_online.main.configure(state="disabled" if state["busy"] else "normal")
        selection=(state["root"],state["version"])
        if getattr(self,"_translated_settings",None)!=selection:
            self._translated_settings=selection
            settings=state["settings"]
            self.theme.set({"system":"跟随系统","light":"亮色","dark":"暗色"}.get(settings.get("theme"),"跟随系统"))
            self.java_mode.set("手动指定 Java" if settings.get("java_mode")=="manual" else "自动选择 Java")
            self.isolation.set({"auto":"自动判断版本隔离","on":"启用独立运行目录","off":"共用游戏根目录"}.get(settings.get("isolation"),"自动判断版本隔离"))
            self.instance_icon.set({"grass":"草方块","ore":"矿石","pumpkin":"南瓜"}.get(settings.get("icon"),"默认加载器图标"))

    def decorate_settings(self):
        page=self.pages["settings"]
        for widget in (self.isolation,self.fullscreen,self.log_level,self.instance_icon):widget.destroy()
        controls=(
            ("版本隔离","分别设置每个实例的运行目录","isolation",["自动判断版本隔离","启用独立运行目录","共用游戏根目录"]),
            ("窗口模式","控制 Minecraft 是否全屏显示","fullscreen",None),
            ("日志详细程度","记录排查问题所需的信息","log_level",["INFO","DEBUG","TRACE","WARNING","ERROR"]),
            ("实例图标","在实例列表中显示的图标","instance_icon",["默认加载器图标","草方块","矿石","南瓜"]),
        )
        for title,detail,key,values in controls:
            row=self.row(page)
            words=ctk.CTkFrame(row,fg_color="transparent")
            words.pack(side="left",fill="x",expand=True,pady=10)
            ctk.CTkLabel(words,text=title,text_color=INK,anchor="w",font=ctk.CTkFont(size=14,weight="bold")).pack(fill="x")
            ctk.CTkLabel(words,text=detail,text_color=MUTED,anchor="w",font=ctk.CTkFont(size=12)).pack(fill="x")
            control=ctk.CTkOptionMenu(row,values=values,width=210) if values else ctk.CTkCheckBox(row,text="全屏")
            control.pack(side="right",padx=8,pady=10)
            setattr(self,key,control)
        row=self.row(page)
        ctk.CTkLabel(row,text="主题强调色",text_color=INK,font=ctk.CTkFont(size=14,weight="bold")).pack(side="left",padx=5,pady=12)
        self.accent_choice=ctk.CTkOptionMenu(row,values=[*ACCENTS,"自定义…"],width=210,command=self.choose_accent)
        self.accent_choice.pack(side="right",padx=8,pady=10)
        self.memory_slider.configure(command=self.memory_changed)
    def apply_accent(self,color):
        global ACCENT,SELECTED
        if not __import__("re").fullmatch(r"#[0-9a-fA-F]{6}",color):color="#477c70"
        old_accent,old_selected=ACCENT,SELECTED
        ACCENT=(color,tint(color,255,.55))
        SELECTED=(tint(color,255,.83),tint(color,0,.48))
        def visit(widget):
            for attribute in ("fg_color","text_color","border_color","hover_color"):
                try:
                    value=widget.cget(attribute)
                    if value==old_accent:widget.configure(**{attribute:ACCENT})
                    elif value==old_selected:widget.configure(**{attribute:SELECTED})
                except (ValueError,tk.TclError):pass
            if isinstance(widget,ctk.CTkButton):widget.configure(hover_color=SELECTED)
            elif isinstance(widget,ctk.CTkOptionMenu):
                widget.configure(fg_color=color,button_color=tint(color,0,.12),button_hover_color=tint(color,255,.12),dropdown_hover_color=SELECTED)
            elif isinstance(widget,ctk.CTkSlider):
                widget.configure(progress_color=color,button_color=color,button_hover_color=tint(color,255,.15))
            elif isinstance(widget,(ctk.CTkRadioButton,ctk.CTkCheckBox)):
                widget.configure(fg_color=color,hover_color=tint(color,255,.15))
            for child in widget.winfo_children():visit(child)
        visit(self)
        self.progress_bar.configure(progress_color=ACCENT)
        self.percent.configure(text_color=ACCENT)
        self.tabs.draw()
        self.launch_offline.draw();self.launch_online.draw()
        self.accent_choice.set(next((label for label,value in ACCENTS.items() if value==color),"自定义…"))
        self.accent_color=color
        for name in ("CTkButton","CTkOptionMenu","CTkCheckBox","CTkRadioButton"):
            ctk.ThemeManager.theme[name]["fg_color"]=list(ACCENT) if name!="CTkButton" else color
        for key,button in self.navigation.items():
            button.configure(fg_color=SELECTED if key==self.page else "transparent",text_color=INK,hover_color=SELECTED)
    def choose_accent(self,label):
        color=ACCENTS.get(label)
        if not color:
            from tkinter.colorchooser import askcolor
            _,color=askcolor(initialcolor=self.accent_color,parent=self,title="选择主题色")
            if not color:
                self.accent_choice.set(next((key for key,value in ACCENTS.items() if value==self.accent_color),"自定义…"))
                return
        self.apply_accent(color)
        with self.controller.lock:
            self.controller.data["accent"]=color
            self.controller._save()

    def theme_changed(self,value):
        ctk.set_appearance_mode({"跟随系统":"system","亮色":"light","暗色":"dark"}.get(value,value))
        for name,page in self.pages.items():
            if name!="home":self.schedule_glass(name,page)
        self.tabs.draw()
    def save_settings(self):
        body={key:field.get() for key,field in self.fields.items()}
        body.update(accent=self.accent_color,theme={"跟随系统":"system","亮色":"light","暗色":"dark"}.get(self.theme.get(),"system"),
                    java_mode="manual" if self.java_mode.get()=="手动指定 Java" else "auto",
                    isolation={"自动判断版本隔离":"auto","启用独立运行目录":"on","共用游戏根目录":"off"}[self.isolation.get()],
                    fullscreen="1" if self.fullscreen.get() else "0",log_level=self.log_level.get(),
                    icon={"默认加载器图标":"","草方块":"grass","矿石":"ore","南瓜":"pumpkin"}[self.instance_icon.get()])
        self.invoke("settings",body)

    def render_files(self):
        self.clear(self.file_rows)
        for item in self.files_data:
            text=" ".join(str(item.get(k,"")) for k in ("name","title","id","version"))
            if self.file_query.get().casefold() not in text.casefold():continue
            card=self.card(self.file_rows)
            self.tiny(card,"folder","打开当前目录",lambda:self.invoke("file_action",{"category":self.category,"mode":"open"}))
            if self.category=="mods":
                self.tiny(card,"refresh","检查模组更新",lambda i=item:self.invoke("mod_update",{"name":i["name"]},lambda value,i=i:self.mod_update(i,value)))
                self.tiny(card,"disabled" if item["disabled"] else "enabled","启用模组" if item["disabled"] else "停用模组",
                          lambda i=item:self.invoke("file_action",{"category":"mods","mode":"toggle","name":i["name"]},lambda _:self.files()))
            words=ctk.CTkFrame(card,fg_color="transparent")
            words.pack(side="left",fill="x",expand=True,padx=16,pady=12)
            ctk.CTkLabel(words,text=item.get("title",item["name"]),anchor="w",text_color=INK,font=ctk.CTkFont(size=15,weight="bold")).pack(fill="x")
            subtitle=" · ".join(str(item[k]) for k in ("id","version") if item.get(k))
            ctk.CTkLabel(words,text=subtitle or item["name"],text_color=MUTED,anchor="w",font=ctk.CTkFont(size=12)).pack(fill="x")

    def render_rooms(self,items):
        position=self.pages["rooms"]._parent_canvas.yview()[0]
        self.clear(self.rooms)
        labels={"idle":"空闲","preparing":"准备中","ready":"可加入","uploading":"上传中","recovery_required":"等待恢复"}
        for room in items:
            bound=self.state_data.get("bindings",{}).get(room["id"])
            card=self.card(self.rooms,room["id"]==self.state_data.get("room"))
            head=ctk.CTkFrame(card,fg_color="transparent")
            head.pack(fill="x",padx=18,pady=(12,3))
            label="游戏中" if room.get("playing") else labels.get(room["state"],room["state"])
            status_color=("#27734e","#7edda8") if room["state"]=="ready" else ("#9c6429","#f1c17e")
            ctk.CTkLabel(head,text="● "+label,font=ctk.CTkFont(size=13,weight="bold"),text_color=status_color).pack(side="right")
            ctk.CTkLabel(head,text="当前 Host："+(room.get("host") or "—"),text_color=MUTED,font=ctk.CTkFont(size=12)).pack(side="right",padx=(10,18))
            ctk.CTkLabel(head,text=room.get("name",room["id"]),font=ctk.CTkFont(size=19,weight="bold"),text_color=INK).pack(side="left")
            env=room.get("environment","")
            try:
                info=__import__("json").loads(env)
                env=" · ".join(str(info[k]) for k in ("minecraft","loader","loader_version") if info.get(k))
            except (ValueError,TypeError):pass
            ctk.CTkLabel(card,text=env+" · 所有者 "+room["owner"],text_color=MUTED,anchor="w",font=ctk.CTkFont(size=13)).pack(fill="x",padx=19,pady=(2,4))
            if bound:ctk.CTkLabel(card,text="本机 "+str(bound.get("version"))+" · "+str(bound.get("name")),text_color=MUTED,anchor="w",font=ctk.CTkFont(size=12)).pack(fill="x",padx=19)
            row=self.row(card)
            if room.get("can_manage"):
                self.tiny(row,"delete","删除房间",lambda r=room:self.delete_room(r))
                self.tiny(row,"edit","修改房间名称",lambda r=room:self.rename_room(r))
                self.tiny(row,"refresh","查看恢复候选",lambda r=room:self.invoke("room_admin",{"room":r["id"],"action":"recoveries"},lambda result,r=r:self.approve(r,result)))
            self.action(row,"成员",lambda r=room:self.invoke("room_admin",{"room":r["id"],"action":"members"},lambda people:messagebox.showinfo("成员","\n".join(p["actor"]+" · "+p["role"] for p in people),parent=self)))
            self.action(row,"绑定实例",lambda r=room:self.invoke("bind",{"room":r["id"]}))
            if bound:
                self.action(row,"在线启动",lambda r=room:self.online_start(r["id"]))
                self.tiny(row,"folder","离线恢复检查",lambda r=room:self.online_start(r["id"],True))
            self.tiny(row,"enabled","设为当前房间",lambda r=room:self.invoke("select_room",{"room":r["id"]}))
        self.pages["rooms"].update_idletasks()
        self.pages["rooms"]._parent_canvas.yview_moveto(position)

    def render_network(self,net):
        from .network_status import human_bytes
        phase,metrics,nat=net["phase"],net["metrics"],net["nat"]
        names={"active":"游戏中","ready":"等待玩家","preflight":"核验环境","loading":"加载世界","connecting":"连接中","syncing":"同步存档","saving":"保存世界","uploading":"上传存档","complete":"完成","failed":"失败","ended":"已结束"}
        paths={p for peer in net["peers"] for p in peer["paths"]}
        paths_text=" / ".join({"direct":"P2P 直连","relay":"中继"}.get(p,p) for p in paths) or "未连接"
        counts=metrics.get("path_bytes",{})
        def account(direction):
            return human_bytes(metrics.get("bytes_"+direction))+"（中继 "+human_bytes(counts.get("relay",{}).get(direction))+" / 对端 "+human_bytes(counts.get("direct",{}).get(direction))+"）"
        room=next((r for r in self.controller.rooms if r["id"]==(phase.get("room") or self.controller.data.get("selected_room"))),None)
        def latency(key):
            values=[str(round(peer[key]))+" ms" for peer in net["peers"] if peer.get(key) is not None]
            return " / ".join(values) or "—"
        rows=[
            ("状态",names.get(phase.get("phase"),"未启动"),("#258358","#79d6a4")),
            ("身份",{"Host":"主机 Host","Player":"玩家 Player"}.get(phase.get("role"),"—"),ACCENT),
            ("通路",paths_text,("#258358","#79d6a4") if paths=={"direct"} else ("#a56a22","#f2c37b")),
            ("网络类型",nat.get("nat","未测量"),("#318b9f","#8bd8e6") if nat.get("subtype")=="cone" else MUTED),
            ("入站可达",nat.get("inbound","未测量"),("#318b9f","#8bd8e6")),
            ("打洞进度","已打通 "+str(net["direct"])+"/"+str(net["targets"])+" 个对端",INK),
            ("房间",room.get("name") if room else "—",ACCENT),
            ("房间内在线",str(net["presence"])+" 人" if net.get("presence") is not None else "—",ACCENT),
            ("已加入世界",str(phase.get("world_players","—")),INK),
            ("本地连接",str(metrics.get("local_links","—")),INK),
            ("中转延迟",latency("relay_rtt_ms"),INK),
            ("对端延迟",latency("direct_rtt_ms"),INK),
            ("实时速度","↑ "+human_bytes(metrics.get("speed_up"))+"/s    ↓ "+human_bytes(metrics.get("speed_down"))+"/s",INK),
            ("累计流量","↑ "+account("up")+"\n↓ "+account("down"),INK),
        ]
        if not self.network_values:
            card=self.card(self.network_panel)
            ctk.CTkLabel(card,text="运行状态",font=ctk.CTkFont(size=18,weight="bold"),text_color=INK,anchor="w").grid(row=0,column=0,columnspan=2,sticky="ew",padx=20,pady=(18,14))
            card.grid_columnconfigure(1,weight=1)
            for index,(name,value,color) in enumerate(rows,1):
                ctk.CTkLabel(card,text=name,font=ctk.CTkFont(size=14),text_color=MUTED,anchor="nw",width=110).grid(row=index,column=0,sticky="nw",padx=(20,16),pady=7)
                widget=ctk.CTkLabel(card,text=value,font=ctk.CTkFont(size=15,weight="bold"),text_color=color,anchor="w",justify="left",wraplength=650)
                widget.grid(row=index,column=1,sticky="w",padx=(0,20),pady=7)
                self.network_values[name]=widget
            self.peer_panel=ctk.CTkFrame(self.network_panel,fg_color="transparent")
            self.peer_panel.pack(fill="x",pady=10)
        for name,value,color in rows:self.network_values[name].configure(text=value,text_color=color)
        signature=repr(net["peers"])
        if signature!=getattr(self,"_peers_signature",None):
            self._peers_signature=signature
            self.clear(self.peer_panel)
            for peer in net["peers"]:
                card=self.card(self.peer_panel)
                connected="direct" in peer["paths"]
                color=("#258358","#79d6a4") if connected else ("#a56a22","#f2c37b")
                label=("P2P 直连" if connected else "中继")+"  ["+peer["name"]+"]"
                ctk.CTkLabel(card,text=label,font=ctk.CTkFont(size=15,weight="bold"),text_color=color,anchor="w").pack(fill="x",padx=18,pady=(12,4))
                text=" · ".join(str(v) for v in (peer.get("direct_endpoint"),latency("direct_rtt_ms" if connected else "relay_rtt_ms"),peer.get("stage")) if v)
                ctk.CTkLabel(card,text=text,text_color=MUTED,anchor="w",wraplength=690).pack(fill="x",padx=18,pady=(0,12))

    def skin(self):
        self.credentials("LittleSkin 皮肤","绑定皮肤",lambda body:self.invoke("skin",body))
    def render_user(self,user):
        signature=repr(user)
        if signature==self.user_signature:return
        self.user_signature=signature
        self.close_user_menu()
        if not user:
            self.account.configure(text="登录软件账号",image=None,compound="left")
            return
        avatar=user.get("avatar","initial")
        if avatar not in ("grass","bee","fox","slime","ore","pumpkin"):avatar="initial"
        if avatar=="initial":
            image=Image.new("RGBA",(64,64),ACCENT[0])
            draw=ImageDraw.Draw(image)
            from PIL import ImageFont
            font=ImageFont.truetype("arial.ttf",36)
            letter=(user.get("nickname") or user["name"])[:1].upper()
            draw.text((32,31),letter,font=font,fill="white",anchor="mm")
        else:
            image=Image.open(Path(__file__).with_name("panel")/("avatar-"+avatar+".png"))
        self.software_avatar=ctk.CTkImage(image,size=(29,29))
        group={"root":"ROOT","admin":"管理员","player":"普通玩家"}.get(user.get("role"),user.get("role","玩家"))
        self.account.configure(text=(user.get("nickname") or user["name"])+"  ·  "+group+"  ⌄",image=self.software_avatar,compound="left")
    def schedule_user_menu(self):
        if not self.controller.user:return
        if self.user_menu_job:self.after_cancel(self.user_menu_job)
        self.user_menu_job=self.after(170,self.open_user_menu)
    def schedule_user_close(self):
        if self.user_menu_job:self.after_cancel(self.user_menu_job)
        self.user_menu_job=self.after(250,self.close_user_if_outside)
    def close_user_if_outside(self):
        x,y=self.winfo_pointerxy()
        for widget in (self.account,self.user_menu):
            if widget and widget.winfo_exists() and widget.winfo_rootx()<=x<widget.winfo_rootx()+widget.winfo_width() and widget.winfo_rooty()<=y<widget.winfo_rooty()+widget.winfo_height():return
        self.close_user_menu()
    def close_user_menu(self):
        self.user_menu_job=None
        if self.user_menu and self.user_menu.winfo_exists():self.user_menu.destroy()
        self.user_menu=None
    def open_user_menu(self):
        self.user_menu_job=None
        if not self.controller.user:return
        if self.user_menu and self.user_menu.winfo_exists():return
        popup=ctk.CTkToplevel(self)
        self.user_menu=popup
        popup.overrideredirect(True);popup.attributes("-topmost",True)
        mask="#010203";popup.configure(fg_color=mask)
        if __import__("os").name=="nt":popup.attributes("-transparentcolor",mask)
        frame=ctk.CTkFrame(popup,fg_color=CARD,bg_color=mask,corner_radius=12,border_width=1,border_color=LINE)
        frame.pack(fill="both",expand=True)
        def action(text,fn):
            def run():self.close_user_menu();fn()
            Button(frame,text=text,width=178,height=36,anchor="w",fg_color="transparent",hover_color=SELECTED,text_color=INK,command=run).pack(fill="x",padx=6,pady=3)
        action("用户中心  ↗",lambda:self.invoke("center"))
        action("切换软件账号",lambda:self.invoke("logout",done=lambda _:self.account_menu()))
        action("退出登录",lambda:self.invoke("logout"))
        popup.update_idletasks()
        popup.geometry(f"+{self.account.winfo_rootx()+self.account.winfo_width()-popup.winfo_reqwidth()}+{self.account.winfo_rooty()+self.account.winfo_height()+5}")
        popup.bind("<Leave>",lambda _:self.schedule_user_close())
        popup.bind("<Escape>",lambda _:self.close_user_menu())
    def account_menu(self):
        if self.controller.user:
            self.open_user_menu()
            return
        self.credentials("登录 Aetherloom","登录",lambda body:self.invoke("login",body),server=True)
    def credentials(self,title,submit,action,server=False):
        from .login_dialog import collect_credentials
        def done(body):
            if body:action(body)
        url=self.controller.data.get("url","")
        theme=ctk.get_appearance_mode().lower()
        self.call(lambda:collect_credentials(title,submit,server,url,theme),done)


def main():
    import sys
    ctk.set_default_color_theme("blue")
    window=PolishedWindow()
    if "--smoke-test" in sys.argv:window.after(2000,window.destroy)
    try:window.mainloop()
    finally:close()
