"""Local WebView controller. Only the packaged launcher page receives this API."""
import asyncio
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import urlsplit
import webbrowser

from .checkout import checkout_path
from .cloud import API, APIError, CloudWorld, LeaseGuard
from .diagnostics import close, configure, event, export_log, safe, setup
from .environment import describe, describe_manifest, encode, validate
from .game_accounts import GameAccounts, OfflineSkinProfile, dpapi, skin_metadata, skin_property
from .gui import Settings, physical_memory_mib
from .launcher import game_uuid, inside, launch, manifest
from .runtime import choose_java, find_runtimes, inspect_java, launch_compatibility, required_java
from .shared_session import OfflineInspection, SharedSession, assets, repair

DEFAULT_URL = "https://artherlink.superyk7hero.online:47192"
OPTIONS = ("java", "java_mode", "run", "memory", "window_width", "window_height", "fullscreen", "icon", "isolation")
TERMINAL = {"ended", "closed", "reset"}
NAT_INTERVAL = 5 * 60
TASK_NOTICE_SECONDS = 5


from . import continuum_desktop as cx

class Desktop:
    def __init__(self, directory=None):
        self.settings = Settings(directory)
        self.data = self.settings.data
        self.directory = self.settings.path.parent
        self.directory.mkdir(parents=True, exist_ok=True)
        setup(self.directory / "logs")
        self.account_file = self.directory / "server-login.bin"
        self.skin_accounts = GameAccounts(self.directory)
        self.pending_skin = None
        self.window = None
        self.tray=self.popup=None
        self.quitting=False
        self.failure={}
        self.task_start=0
        self.steps=[]
        self.missing_role=None
        self.lock = threading.RLock()
        self.job = None
        self.cleanup_items = {}
        self.cleanup_api = None
        self.cleanup_progress = {}
        self.session = None
        self.process = None
        self.game_log = None
        self.api = None
        self.user = None
        self.login_error = None
        self.login_attempt = 0
        self.login_pending = False
        self.room_restore_pending = False
        self.session_notice = ""
        self.ban_notice = None
        self.rooms = []
        self.streams = {}
        self.metrics = {}
        self.nat = {}
        self.nat_wake = threading.Event()
        self.nat_stop = threading.Event()
        self.nat_monitor = None
        self.task_until = 0
        self.task_message = ""
        self.presence_device = secrets.token_hex(16)
        self.presence_room = None
        self.presence_count = None
        self.progress = {}
        self.phase = {}
        self.logs = []
        self.message = "准备就绪"
        self.versions = []
        self.mod_updates = {}
        self.faces = {}
        self.face_sources = {}
        if "desktop_roles" not in self.data:
            roles = {key: {"name": name} for key, name in self.data.get("offline_profiles", {}).items()}
            for old in [self.data, *self.data.get("room_bindings", {}).values()]:
                if not old.get("name"):
                    continue
                try:
                    identity = game_uuid(old["name"], old.get("save_uuid") or old.get("uuid"))
                except ValueError:
                    continue
                role = roles.setdefault(identity, {"name": old["name"]})
                if old.get("game_account"):
                    role["skin"] = old["game_account"]
                if old is self.data:
                    self.data["desktop_role"] = identity
            self.data["desktop_roles"] = roles
        self.data.setdefault("game_roots", [self.data["root"]] if self.data.get("root") else [])
        self.data.setdefault("desktop_role", next(iter(self.data["desktop_roles"]), ""))
        self.data.setdefault("url", DEFAULT_URL)
        self.data.setdefault("transfer_workers", 32)
        self.data.setdefault("memory", 4096)
        from .worlds import migrate_publications
        migrate_publications(self.data)
        self._migrate_instance_icons()
        self._scan()
        self._save()

    def _save(self):
        self.settings.save(self.data)

    def _note(self, message):
        self.message = safe(message)
        self.logs = (self.logs + [time.strftime("%H:%M:%S") + "  " + self.message])[-300:]
        event("desktop.status", message=self.message)

    def _notify(self, kind, value):
        with self.lock:
            if kind in ("session","progress","process","status"):
                if kind in ("session", "progress") and not isinstance(value, dict):
                    self._note("忽略格式异常的任务状态事件")
                    return
                key=value.get('phase') if kind=='session' else value.get('stage') if kind=='progress' else kind
                title=value.get('message') if isinstance(value,dict) else str(value) if kind=='status' else ('Minecraft · PID '+str(value.pid) if value else '')
                if title:
                    if not self.steps or self.steps[-1]['key']!=key:
                        self.steps=(self.steps+[dict(key=key,text=safe(title),at=round(time.monotonic()-self.task_start))])[-26:]
                    else:self.steps[-1]['text']=safe(title)
            if kind == "process":
                self.process = value
                if value:self.game_log = getattr(value, "aetherloom_log_path", None)
                if value is not None:
                    self.task_until = time.monotonic() + TASK_NOTICE_SECONDS
                    self._note(f"游戏进程 {value.pid} 已启动")
                    if not self.phase:
                        self.task_message = "Minecraft 已启动"
            elif kind == "session":
                if value.get("phase") != self.phase.get("phase"):
                    if value.get("phase") != "complete":
                        self.progress = {}
                    self.task_message = value.get("message", "")
                self.phase = value
                if value.get("phase") in ("ready","active") and self.session and self.user and not getattr(self.session,"role_saved",False):
                    self.session.role_saved=True
                    room=value['room']
                    identity=self.session.binding['uuid']
                    self.data.setdefault('room_roles',{})[self._identity_key(room)]=identity
                    for binding in (self.data.get('room_bindings',{}).get(room),self.data.get('instance_bindings',{}).get(self._profile_key(),{}).get(room)):
                        if binding:
                            binding.update(save_uuid=identity,uuid=identity,name=self.session.binding['name'])
                    self._save()
            elif kind == "progress":
                self.progress = value
            elif kind == "network":
                if not isinstance(value, dict):
                    self._note("忽略格式异常的联机状态事件")
                    return
                key = value.get("session_id")
                if value.get("channel") == "metrics":
                    self.metrics = value
                elif value.get("switch_phase") in TERMINAL:
                    if key:
                        self.streams.pop(key, None)
                elif key and isinstance(value.get("peer"), str) and value["peer"]:
                    self.streams[key] = value
            else:
                self._note(value)
                if kind == "status" and self.job:
                    self.task_message = self.message
                    if self.progress.get("stage") == "complete" and self.phase.get("phase") != "complete":
                        self.progress = {}

    def _task(self):
        phase = self.phase.get("phase")
        active = bool(self.job and phase not in ("ready", "active")) or time.monotonic() < self.task_until
        progress = self.progress
        return {
            "active": active and not getattr(self, "cleanup_active", False),
            "steps":list(self.steps),"elapsed":round(time.monotonic()-self.task_start) if self.job else 0,
            "phase":phase,"failure":self.failure,
            "message": progress.get("message") or self.task_message or self.message,
            "progress": progress,
            "pid": self.process.pid if self.process and not progress else None,
        }

    def _network(self):
        from .network_status import human_bytes
        from .link_health import overview
        peers = {}
        metrics = dict(self.metrics) if isinstance(self.metrics, dict) else {}
        health = metrics.pop("peer_health", {})
        stages = {}
        for sid, state in self.streams.items():
            if not isinstance(state, dict):
                continue
            peer_id = state.get("peer")
            if not isinstance(peer_id, str) or not peer_id:
                continue
            if state.get("channel") != "data":
                if state.get("stage"):
                    stages[peer_id] = state["stage"]
                continue
            peer = peers.setdefault(peer_id, {"name": peer_id, "paths": [], "target": False, "direct": False})
            reading = health.get(peer_id)
            if reading and sid in reading["sessions"]:
                peer["health"] = reading
            peer["target"] |= state.get("mode", "AUTO") != "RELAY"
            peer["direct"] |= bool(state.get("direct_ready"))
            path = state.get("active_path")
            if path in ("relay", "direct") and state.get(path + "_ready") and path not in peer["paths"]:
                peer["paths"].append(path)
            for key in ("direct_endpoint", "direct_rtt_ms", "relay_rtt_ms", "stage"):
                # A standby estimate on another socket must not mask its active RTT.
                if state.get(key) not in (None, "") and (key not in peer or key.startswith(str(path) + "_")):
                    peer[key] = state[key]
        for name, stage in stages.items():
            if name in peers:
                peers[name].setdefault("stage", stage)
        formatted = {}
        for key in ("speed_up","speed_down","bytes_up","bytes_down"):
            try:formatted[key] = human_bytes(metrics.get(key))
            except (TypeError,ValueError,OverflowError):formatted[key] = "0 B"
        metrics["formatted"] = formatted
        peer_rows = list(peers.values())
        phase = self.phase if isinstance(self.phase, dict) else {}
        return dict(peers=peer_rows, health=overview(peer_rows), direct=sum(p["target"] and p["direct"] for p in peer_rows),
                    targets=sum(p["target"] for p in peer_rows), metrics=metrics,
                    nat=self.nat if isinstance(self.nat, dict) else {}, phase=phase,
                    presence=self.presence_count if self.presence_room == (phase.get("room") or self.data.get("selected_room")) else None)

    def snapshot(self):
        with self.lock:
            if self.process and self.process.poll() is not None:
                if not self.session and self.process.returncode and not self.failure:
                    self.failure=cx.diagnose(self,'Minecraft · '+str(self.process.returncode))
                self._note(f"游戏进程已退出 ({self.process.returncode})")
                self.process = None
            return dict(cleanup_muted=bool(self.data.get("cleanup_muted")),close_mode=self.data.get("close_mode"),tray=bool(self.tray),missing_role=self.missing_role,versions=self.versions, roots=self.data["game_roots"], root=self.data.get("root",""),
                        version=self.data.get("version",""), roles=self.data["desktop_roles"], faces=self.faces,
                        instance_icons={v["id"]:self.data.get("local_profiles",{}).get(self.data.get("root","")+"|"+v["id"],{}).get("icon")
                                        for v in self.versions},
                        role=self.data.get("desktop_role"), rooms=self.rooms,
                        room=self.data.get("selected_room") if self.user and not self.room_restore_pending else None,
                        login_pending=self.login_pending, room_restore_pending=self.room_restore_pending,
                        bound=list(self.data.get("room_bindings",{})), user=self.user, message=self.message,
                        login_error=self.login_error, session_notice=self.session_notice,
                        ban_notice=self.ban_notice if not self.job else None,
                        bindings={room:{key:binding.get(key) for key in ("root","version","name","world","instance_name")}
                                  for room,binding in self.data.get("room_bindings",{}).items()},
                        bound_identity={room: binding.get("save_uuid") or binding.get("uuid")
                                        for room,binding in self.data.get("room_bindings",{}).items()},
                        legacy_pending=[room for room,b in self.data.get("legacy_recovery",{}).items() if (Path(b["world"])/".aetherloom/pending-session.json").is_file()],
                        pending_rooms=[room for room,b in self.data.get("room_bindings",{}).items() if b.get("world") and (Path(b["world"])/".aetherloom/pending-session.json").is_file()],
                        busy=bool(self.job or self.process), task=self._task(), network=self._network(), logs=self.logs,
                        settings={k:self.data.get(k,"") for k in (*OPTIONS,"url","theme","language","accent","background_opacity","transfer_workers","log_level","host_presets")},
                        physical_memory=(physical_memory_mib() or (16384,16384))[0])

    def invoke(self, action, payload):
        handlers = {
            "managed_cleanup":self._cleanup,
            "continuum":lambda body:cx.operation(self,body),
            "root": self._pick_root, "select_root": self._select_root, "version": self._select_version,
            "role": self._role, "settings": self._settings, "login": self._login, "logout": self._logout, "register": self._register,
            "refresh": self._refresh, "center": self._center, "offline": self._offline, "online": self._online,
            "reserve_online": self._reserve_online, "release_online": self._release_online,
            "stop": self._stop, "bind": self._bind, "select_room": self._select_room, "files": self._files, "file_action": self._file_action, "mod_update": self._mod_update,
            "worlds": self._worlds, "publish": self._publish, "room_admin": self._room_admin, "face": self._face, "download": self._download, "prune": self._prune,
            "recovery": self._online, "java": self._pick_java, "java_scan": self._java_scan, "java_download": self._java_download,
            "language": self._language, "export": self._export, "nat": self._probe, "skin": self._skin,
        }
        try:
            return {"value": handlers[action](payload)}
        except (ValueError, OSError, RuntimeError, KeyError) as error:
            with self.lock:
                self._note(str(error))
            return {"error": safe(str(error))}

    def _idle(self):
        if self.job or (self.process and self.process.poll() is None):
            raise ValueError("请先结束当前游戏或任务")

    def _work(self, operation, complete=None, on_failure=None):
        with self.lock:
            self._idle()
            self.job = object()
            self.steps=[]
            self.failure={}
            self.task_start=time.monotonic()
            self.game_log=None
            self.progress = {}
            self.phase = {}
            self.task_until = 0
            self.task_message = "正在准备"
            self._note("正在准备")
        def worker():
            try:
                result = operation()
                with self.lock:
                    if complete:
                        complete(result)
            except Exception as error:
                with self.lock:
                    self._note(str(error))
                    if not on_failure and not self.ban_notice:self.failure=cx.diagnose(self,error)
                    if on_failure:
                        on_failure(error)
                    self.task_message = self.message
                    self.progress = {}
                    self.task_until = time.monotonic() + TASK_NOTICE_SECONDS
            finally:
                with self.lock:
                    self.job = None
                    if self.progress.get("stage") == "complete":
                        self.task_until = time.monotonic() + TASK_NOTICE_SECONDS
                    self.session = None
                    self.streams.clear()
                    self.metrics.pop("peer_health", None)
                    self.metrics.update(speed_up=0, speed_down=0)
        threading.Thread(target=worker, daemon=True).start()

    def _dialog(self, kind, **kwargs):
        import webview
        return self.window.create_file_dialog(getattr(webview.FileDialog, kind), **kwargs) or ()

    def _scan(self):
        self.versions = []
        root = self.data.get("root")
        directory = Path(root) / "versions" if root else None
        if directory and directory.is_dir():
            for item in sorted(directory.iterdir()):
                if item.is_dir() and (item / (item.name + ".json")).is_file():
                    try:
                        metadata = manifest(Path(root), item.name)
                        row = {"id":item.name, **describe_manifest(metadata, item.name)}
                        row["auto_icon"] = self._loader_icon(metadata, row["loader"])
                        row["source_name"] = self._instance_label(Path(root), item)
                        icon = self._instance_icon(Path(root), item)
                        if icon:
                            row["icon_image"] = icon
                        self.versions.append(row)
                    except (ValueError, OSError, KeyError):
                        continue
        ids = [item["id"] for item in self.versions]
        if self.data.get("version") not in ids:
            self.data["version"] = ids[0] if ids else ""

    @staticmethod
    def _loader_icon(metadata, loader):
        # Keep display heuristics separate from the launch and room identity.
        if loader != "vanilla":
            return loader
        main = str(metadata.get("mainClass", "")).lower()
        patches = {str(p.get("id") or p.get("uid")).lower()
                   for p in metadata.get("patches") or [] if isinstance(p, dict)}
        for family, aliases in (
                ("neoforge", {"neoforge", "net.neoforged"}),
                ("quilt", {"quilt", "org.quiltmc.quilt-loader"}),
                ("fabric", {"fabric", "net.fabricmc.fabric-loader"}),
                ("forge", {"forge", "net.minecraftforge"})):
            if patches & aliases or any(main.startswith(a + ".") for a in aliases):
                return family
        if main in ("net.minecraft.client.main.main", "net.minecraft.client.minecraft") and not (
                metadata.get("inheritsFrom") or patches - {"game", "minecraft", "net.minecraft"}):
            return "vanilla"
        return "grass"

    def _migrate_instance_icons(self):
        # Older clients persisted the grass fallback when saving unrelated settings.
        profiles = self.data.get("local_profiles", {})
        current = profiles.get(self._profile_key(), {})
        if self.data.get("icon") == "grass" and not current.get("icon_selected"):
            self.data["icon"] = ""
        for profile in profiles.values():
            if profile.get("icon") == "grass" and not profile.get("icon_selected"):
                profile["icon"] = ""

    @staticmethod
    def _instance_icon(root, version_dir):
        """Only use artwork owned by this version, never a shared root icon."""
        from PIL import Image
        try:
            folder = version_dir.resolve()
            if folder.parent != root.resolve() / "versions":
                return ""
        except (OSError, RuntimeError):
            return ""
        for name in ("icon.png", "PCL/Logo.png", ".hmcl/icon.png", "logo.png",
                     "instance.png", "pack.png", ".minecraft/icon.png"):
            path = folder / name
            try:
                if path.is_symlink() or path.resolve() != path or not path.is_file():
                    continue
                limit = 4 * 1024 * 1024
                with path.open("rb") as stream:
                    payload = stream.read(limit + 1)
                if len(payload) <= limit and payload.startswith(b"\x89PNG\r\n\x1a\n"):
                    return Desktop._image_data(payload, max_pixels=4096**2)
            except (OSError, ValueError, RuntimeError, SyntaxError, Image.DecompressionBombError):
                continue
        return ""

    @staticmethod
    def _instance_label(root, version_dir):
        """Use the selected versions/ directory ID as the stable source label."""
        return version_dir.name[:100]

    def _pick_root(self, _payload):
        chosen = self._dialog("FOLDER")
        if chosen:
            root = str(Path(chosen[0]).resolve())
            if not (Path(root) / "versions").is_dir():
                raise ValueError("请选择包含 versions 文件夹的游戏根目录")
            if root not in self.data["game_roots"]:
                self.data["game_roots"].append(root)
            self._select_root({"root":root})

    def _profile_key(self):
        return self.data.get("root","") + "|" + self.data.get("version","")

    def _switch(self, fields):
        with self.lock:
            self._idle()
            profiles = self.data.setdefault("local_profiles",{})
            profiles.setdefault(self._profile_key(),{}).update({k:self.data.get(k,"") for k in OPTIONS})
            self.data.update(fields)
            self._scan()
            profile = profiles.get(self._profile_key(),{})
            for key in OPTIONS:
                defaults = {"java_mode":"auto","memory":4096,"fullscreen":"0","isolation":"auto"}
                self.data[key] = profile.get(key,defaults.get(key,""))
            if not self.room_restore_pending:
                self._restore_instance_room()
            self._save()

    def _select_root(self, body):
        if body["root"] not in self.data["game_roots"]:
            raise ValueError("未知游戏根目录")
        self._switch({"root":body["root"]})

    def _select_version(self, body):
        if body["version"] not in [v["id"] for v in self.versions]:
            raise ValueError("未知游戏版本")
        self._switch({"version":body["version"]})

    def _role(self, body):
        with self.lock:
            self._idle()
            roles = self.data["desktop_roles"]
            key = body.get("id")
            mode = body.get("mode")
            self.missing_role=None
            if mode == "delete":
                roles.pop(key)
                if self.data["desktop_role"] == key:
                    self.data["desktop_role"] = next(iter(roles), "")
            elif mode == "select":
                if key not in roles:
                    raise ValueError("离线角色不存在")
                self.data["desktop_role"] = key
            else:
                if mode == "create":
                    key = None
                elif mode == "edit" and key not in roles:
                    raise ValueError("离线角色不存在")
                name = body["name"].strip()
                if not re.fullmatch(r"[A-Za-z0-9_]{1,16}",name):
                    raise ValueError("离线名称须为 1–16 个英文字母、数字或下划线")
                new = game_uuid(name, body.get("uuid"))
                if new != key and new in roles:
                    raise ValueError("这个 UUID 已属于现有角色")
                old = roles.get(key, {})
                avatar=body.get("avatar",old.get("avatar","auto"))
                if avatar not in ("auto","steve","alex"):
                    raise ValueError("请选择有效头像")
                roles.pop(key,None)
                roles[new] = {**old,"name":name,"avatar":avatar}
                self.data["desktop_role"] = new
            self._save()
            return {"id": self.data["desktop_role"]}

    def _language(self, body):
        language = body.get("language")
        if language not in ("zh-CN", "en", "ja"):
            raise ValueError("未知界面语言")
        with self.lock:
            self.data["language"] = language
            self._save()
        return language

    def _settings(self, body):
        with self.lock:
            self._idle()
            allowed = {*OPTIONS,"url","theme","language","accent","background_opacity","transfer_workers","log_level","host_presets"}
            if body.keys()-allowed:
                raise ValueError("未知设置")
            if "accent" in body and not __import__("re").fullmatch(r"#[0-9a-fA-F]{6}",str(body["accent"])):
                raise ValueError("主题色必须为六位十六进制颜色")
            if "background_opacity" in body and not 0 <= int(body["background_opacity"]) <= 100:
                raise ValueError("背景图可见度须为 0–100")
            if "icon" in body and body["icon"] not in ("","grass","ore","pumpkin","bee","fox","slime","forge","neoforge","fabric","quilt","vanilla"):
                raise ValueError("未知实例图标")
            if "url" in body and not self._server_url(body["url"]):
                raise ValueError("请输入有效的 HTTPS 服务地址")
            if body.get("java_mode") == "manual" or body.get("java"):
                path = body.get("java",self.data.get("java"))
                if not path:
                    raise ValueError("请先选择 Java 可执行文件")
                if reason := launch_compatibility(inspect_java(path)):
                    raise ValueError(reason)
            if "memory" in body and not 512 <= int(body["memory"]) <= 65536:
                raise ValueError("内存范围为 512–65536 MiB")
            if "transfer_workers" in body and not 1 <= int(body["transfer_workers"]) <= 256:
                raise ValueError("传输线程数范围为 1–256")
            if "host_presets" in body:
                from .game_control import validate_host_settings
                validate_host_settings(body["host_presets"])
            self.data.update(body)
            if "icon" in body and self.data.get("version"):
                profile = self.data.setdefault("local_profiles",{}).setdefault(self._profile_key(),{})
                profile["icon"] = body["icon"]
                profile["icon_selected"] = bool(body["icon"])
            if "log_level" in body:
                configure(body["log_level"])
            self._save()

    def _server_url(self, value):
        parts = urlsplit(value)
        return parts.scheme == "https" and parts.hostname and not (parts.username or parts.password or parts.query or parts.fragment or parts.path.strip("/"))

    @staticmethod
    def _login_state(api):
        # Fetch in the existing login worker, outside the snapshot lock. A
        # temporary directory failure must not invalidate a verified account.
        user = api("/api/me")
        try:
            rooms = api("/api/rooms", timeout=5)
        except (OSError, ValueError) as error:
            if isinstance(error, APIError) and error.status == 401:
                raise
            rooms = None
        return api, user, rooms

    def _accept_login(self, result):
        api, self.user = result[:2]
        rooms = result[2] if len(result) > 2 else None
        self.login_pending = False
        self.room_restore_pending = True
        self.rooms = []
        self.missing_role = None
        self.api = api
        api.on_unauthorized = lambda detail=None: self._revoke_local(api,detail)
        self.session_notice = ""
        self.ban_notice = None
        self.login_error = None
        if len(result) > 2:
            self.data["url"] = api.url
            if rooms is not None:
                self.rooms = rooms
                self._restore_instance_room()
            self._save()

    def _clear_login(self):
        if self.popup:
            self.popup.destroy()
            self.popup=None
        self.cleanup_items={}
        self.cleanup_api=None
        self.api = self.user = None
        self.login_pending = self.room_restore_pending = False
        self.missing_role = None
        self.rooms = []
        self.presence_room = self.presence_count = None
        self.login_error = None
        if self.session:
            self.session.stop = True
        try:
            self.account_file.unlink(missing_ok=True)
        except OSError:
            self._note("无法清除本机保存的登录凭据")

    def _revoke_local(self, api, detail=None):
        with self.lock:
            if self.api is api:
                ban = detail if isinstance(detail,dict) and detail.get("code")=="account_banned" else None
                if self.session:
                    self.session.revoke(ban)
                self._clear_login()
                self.ban_notice = ban
                self.session_notice = "" if ban else "登录已失效，请重新登录 Aetherloom"
                self._note(ban["message"] if ban else self.session_notice)

    def _register(self, body):
        url = body["url"].rstrip("/")
        if not self._server_url(url):
            raise ValueError("请输入有效的 HTTPS 服务地址")
        fields = ("username","password","confirmation","avatar","code")
        return API(url,"")("/api/register", {key:body[key] for key in fields})

    def _login(self, body):
        url = body["url"].rstrip("/")
        if not self._server_url(url):
            raise ValueError("请输入有效的 HTTPS 服务地址")
        with self.lock:
            self._idle()
            self.login_error = None
            self.login_pending = True
            self.login_attempt += 1
            attempt = self.login_attempt
        def login():
            result = API(url,"")("/api/login",{"username":body["username"],"password":body["password"],"remember":bool(body.get("remember"))})
            api = API(url,result["token"])
            return self._login_state(api)
        def done(result):
            self._accept_login(result)
            if body.get("remember"):
                value = dpapi(json.dumps({"url":url,"token":self.api.token}).encode())
                temp = self.account_file.with_suffix(".tmp")
                temp.write_bytes(value)
                os.replace(temp,self.account_file)
            else:
                self.account_file.unlink(missing_ok=True)
            self._note("软件账号已登录")
        def failed(error):
            self.login_pending = False
            self.login_error = dict(message=safe(str(error)), attempt=attempt)
            if isinstance(error,APIError) and isinstance(error.detail,dict) and error.detail.get("code")=="account_banned":
                self.login_error.update(code="account_banned", reason=error.detail.get("reason"),
                                        expires_at=error.detail.get("expires_at"))
        self._work(login,done,on_failure=failed)

    def _restore(self):
        if not self.account_file.is_file():
            return
        self.login_pending = True
        def restore():
            saved = json.loads(dpapi(self.account_file.read_bytes(),True))
            if not self._server_url(saved["url"]):
                raise ValueError("保存的服务器地址无效")
            api = API(saved["url"],saved["token"])
            return self._login_state(api)
        def failed(error):
            self.login_pending = False
            if isinstance(error, APIError) and error.status == 401 and self.api is None:
                self._clear_login()
                detail = error.detail
                if isinstance(detail,dict) and detail.get("code")=="account_banned":
                    self.ban_notice = detail
                    self._note(detail["message"])
                else:
                    self.session_notice = "登录已失效，请重新登录 Aetherloom"
                    self._note(self.session_notice)
        self._work(restore,self._accept_login,on_failure=failed)

    def _logout(self, _body):
        with self.lock:
            if self.job:
                raise ValueError("请先结束当前任务，再退出软件账号")
            api = self.api
            self._clear_login()
            self.session_notice = ""
            self._note("已退出软件账号")
        if api:
            try:
                api("/api/logout",{})
            except APIError as error:
                if error.status != 401:
                    raise

    def _refresh(self, _body):
        api = self.api
        if api:
            try:
                rooms = api("/api/rooms")
                user = api("/api/me")
                if not isinstance(rooms,list) or any(not isinstance(item,dict) for item in rooms):
                    raise ValueError("服务器房间列表格式异常，已保留现有联机状态")
                if not isinstance(user,dict):
                    raise ValueError("服务器账号状态格式异常，已保留现有登录状态")
            except APIError as error:
                if error.status != 401:
                    raise
                self._revoke_local(api,error.detail)
                return
            except (ValueError,TypeError,KeyError,IndexError) as error:
                self._note("服务器状态响应格式异常："+safe(str(error)))
                return
            with self.lock:
                if self.api is not api:
                    return
                self.rooms = rooms
                self.user = user
                if self.room_restore_pending and not self.job and not self.process:
                    self._restore_instance_room()
                    self._save()
                selected=self.data.get("selected_room")
                if selected and not any(room["id"]==selected and room.get("membership_role", True) and not room.get("preremove_until") for room in rooms):
                    self.data["selected_room"]=""
                    self._save()
                room = self.phase.get("room") if self.session else self.data.get("selected_room")
                previous = self.presence_room
                bound = not self.room_restore_pending and room in self.data.get("room_bindings",{})
            if previous and previous != room:
                try:
                    api("/api/rooms/"+previous+"/presence",{"device":self.presence_device,"active":False})
                except (ValueError,OSError):
                    pass
            try:
                presence = api("/api/rooms/"+room+"/presence",{"device":self.presence_device}) if bound else None
                count = presence.get("online") if isinstance(presence,dict) and type(presence.get("online")) is int else None
            except (ValueError,OSError,TypeError,KeyError,IndexError):
                count = None
            with self.lock:
                if self.api is api:
                    self.presence_room = room if count is not None else None
                    self.presence_count = count

    def _center(self, _body):
        result = self._authenticated()("/api/account-center",{})
        if urlsplit(result["url"]).scheme != "https":
            raise ValueError("用户中心入口无效")
        webbrowser.open_new_tab(result["url"])

    def _authenticated(self):
        if not self.api:
            raise ValueError("请先登录 Aetherloom")
        return self.api

    def _run_directory(self, root, version):
        if self.data.get("run"):
            return self.data["run"]
        isolated = inside(Path(root), "versions/" + version)
        isolation = self.data.get("isolation") or "auto"
        if isolation == "on" or (isolation == "auto" and any(
                (isolated / name).is_dir() for name in ("mods", "saves", "config"))):
            return isolated
        return root

    def _binding(self):
        root, version = self.data.get("root"), self.data.get("version")
        if not root or not version:
            raise ValueError("请先选择游戏目录及实例")
        identity = self.data["desktop_role"]
        role = self.data["desktop_roles"].get(identity)
        if not role:
            raise ValueError("请先创建并选择离线角色")
        run = self._run_directory(root, version)
        return {**{key:self.data.get(key,"") for key in OPTIONS},"root":root,"version":version,"run":str(run),
                "name":role["name"],"uuid":identity,"skin_account":role.get("skin"),
                "instance_name":version,
                "control_backend":"agent",
                "memory":int(self.data.get("memory") or 4096),"java_mode":self.data.get("java_mode") or "auto",
                "transfer_workers":int(self.data["transfer_workers"]),"host_presets":self.data.get("host_presets",{})}

    def _java(self,binding):
        java = binding["java"]
        if binding["java_mode"] == "manual":
            runtime = inspect_java(java)
            if reason := launch_compatibility(runtime):
                raise ValueError(reason)
            return runtime.path
        major = required_java(manifest(Path(binding["root"]),binding["version"]))
        selected = choose_java(find_runtimes(binding["root"],self.directory/"java",known=[java]),major)
        if not selected:
            raise ValueError(f"未找到 Java {major}，可在设置下载")
        return selected.path

    def _offline(self, _body):
        binding = self._binding()
        def start():
            self._notify("status","正在检查本地游戏文件与 Java")
            java = self._java(binding)
            options = {}
            source = None
            if key := binding["skin_account"]:
                try:
                    public = self.skin_accounts.public(key)
                    signed = skin_property(public["id"])
                    if not signed:
                        raise ValueError("LittleSkin 没有可用的签名材质")
                    source = OfflineSkinProfile(binding["name"],binding["uuid"],signed,skin_metadata())
                    options = {"skin_service":(source.issuer,source.metadata),"authlib_jar":assets()/"authlib-injector.jar"}
                except (ValueError,OSError,KeyError,TypeError):
                    self._notify("status","LittleSkin 不可用，使用默认皮肤")
            # Modern releases can disable multiplayer when launched without a
            # profile provider. Serve only this local offline UUID via loopback.
            mc = describe(binding["root"], binding["version"])["minecraft"]
            from .vanilla_control import named_runtime
            if source is None and named_runtime(mc):
                source = OfflineSkinProfile(binding["name"], binding["uuid"], None,
                    {"meta":{"serverName":"Aetherloom Offline","feature.no_mojang_namespace":True},"skinDomains":[]})
                options = {"skin_service":(source.issuer,source.metadata),"authlib_jar":assets()/"authlib-injector.jar"}
            self._notify("status","正在启动 Minecraft")
            try:
                game = launch(binding["root"],binding["version"],java,binding["name"],binding["run"],binding["memory"],
                              custom_uuid=binding["uuid"],options=binding,**options)
            except BaseException:
                if source:
                    source.close()
                raise
            if source:
                def keep_profile():
                    try:
                        game.wait()
                    finally:
                        source.close()
                threading.Thread(target=keep_profile,daemon=True).start()
            return game
        self._work(start,lambda process:self._notify("process",process))

    def _room(self, room):
        for value in self.rooms:
            if value["id"] == room:
                if value.get("preremove_until"):
                    raise ValueError("此共享世界正在等待删除，已从客户端隐藏")
                return value
        raise ValueError("请刷新并选择共享房间")

    def _identity_key(self,room):
        user=self.user or {}
        return self.data.get("url","")+"|"+(user.get("uid") or user.get("name",""))+"|"+room

    def _recall(self,room):
        self.missing_role=None
        selected=self.data.get('room_roles',{}).get(self._identity_key(room))
        if selected:
            if selected in self.data['desktop_roles']:self.data['desktop_role']=selected
            else:self.missing_role=room

    def _restore_instance_room(self):
        if not self.api:
            return
        self.room_restore_pending = False
        self.missing_role = None
        room_id = self.data.get("instance_rooms", {}).get(self._profile_key())
        if not room_id:
            room_id = next((room for room, binding in self.data.get("room_bindings", {}).items()
                            if (binding.get("root"),binding.get("version")) ==
                            (self.data.get("root"),self.data.get("version"))), None)
        room = next((item for item in self.rooms if item["id"] == room_id and item.get("membership_role", True) and not item.get("preremove_until")), None)
        self.data["selected_room"] = ""
        if room:
            try:
                self._bind_room(room)
                self._recall(room["id"])
            except (ValueError, OSError, KeyError) as error:
                self._note("未恢复上次的房间绑定 · " + safe(str(error)))

    def _select_room(self, body):
        self._bind(body)

    def _bind_room(self, room):
        if not room.get("membership_role", True):
            raise ValueError("请先加入此共享房间")
        binding = self._binding()
        source_name = str(room.get("instance_name") or "").strip()
        root_name = Path(binding["root"]).name.casefold()
        parent_name = Path(binding["root"]).parent.name.casefold()
        invalid_source = source_name.casefold() in {"new", "minecraft", ".minecraft", "versions", root_name, parent_name}
        if (not source_name or invalid_source) and binding.get("version") and room.get("can_manage") and self.api:
            try:
                self.api("/api/rooms/"+room["id"],{"instance_name":binding["version"]},method="PATCH")
                room["instance_name"]=binding["version"]
            except (ValueError,OSError):
                pass
        validate(describe(binding["root"], binding["version"]), room["environment"], backend="agent")
        room_id = room["id"]
        bindings = self.data.setdefault("room_bindings", {})
        profile_bindings = self.data.setdefault("instance_bindings", {})
        per_instance = profile_bindings.setdefault(self._profile_key(), {})
        latest = bindings.get(room_id, {})
        if latest.get("root") and latest.get("version"):
            previous_key = latest["root"] + "|" + latest["version"]
            profile_bindings.setdefault(previous_key, {})[room_id] = latest
        old = per_instance.get(room_id, latest)
        world = checkout_path(binding["run"], room_id, self.api.url, room["name"])
        binding["room_name"] = room["name"]
        if old.get("world") and Path(old["world"]).resolve()!=world and (Path(old["world"])/".aetherloom/pending-session.json").is_file():
            if not old.get("run") or Path(old["run"])!=Path(binding["run"]):
                raise ValueError("旧绑定有待恢复的进度。请先回旧实例恢复")
            # Retain access for explicit inspection without ever hosting the legacy source.
            self.data.setdefault("legacy_recovery",{})[room_id]=old
        if old.get("run")==binding["run"] and (old.get("uuid") or old.get("save_uuid")):
            binding["save_uuid"] = old.get("save_uuid") or old["uuid"]
            binding["name"] = old.get("name", binding["name"])
        binding["world"] = str(world)
        bindings[room_id] = binding
        per_instance[room_id] = binding
        self.data.setdefault("instance_rooms", {})[self._profile_key()] = room_id
        self.data["selected_room"] = room_id
        self.room_restore_pending = False

    def _bind(self, body):
        self._authenticated()
        with self.lock:
            self._idle()
            self._bind_room(self._room(body["room"]))
            self._recall(body["room"])
            self._save()

    def _reserve_online(self, body):
        with self.lock:
            self._idle()
            room = self._room(body["room"])
            api = self._authenticated()
        return api("/api/rooms/"+room["id"]+"/launch-reservation", {})

    @staticmethod
    def _release_reservation(api, room, reservation):
        if reservation:
            return api("/api/rooms/"+room+"/launch-reservation/release", {"reservation": reservation})

    def _release_online(self, body):
        room = body["room"]
        if len(room) != 32 or any(char not in "0123456789abcdef" for char in room):
            raise ValueError("无效的房间 ID")
        return self._release_reservation(self._authenticated(), room, body.get("reservation"))

    def _online(self, body):
        api = self._authenticated()
        room = self._room(body.get("room") or self.data.get("selected_room"))
        bound = self.data.get("room_bindings",{}).get(room["id"])
        if body.get("inspection") and not body.get("preview"):
            legacy=self.data.get("legacy_recovery",{}).get(room["id"])
            if legacy and bound and not (Path(bound["world"])/".aetherloom/pending-session.json").exists():
                bound=legacy
        if not body.get("inspection"):
            with self.lock:
                self._idle()
                self._bind_room(room)
                self._save()
                bound = self.data["room_bindings"][room["id"]]
        if not bound:
            raise ValueError("请先绑定房间与本地游戏版本")
        role = self.data["desktop_roles"].get(self.data["desktop_role"])
        if not role:
            raise ValueError("请先选择离线角色")
        active = self._binding() if (bound.get("root"),bound.get("version")) == (self.data.get("root"),self.data.get("version")) else {}
        if active and Path(active["run"]).resolve() != Path(bound["run"]).resolve():
            raise ValueError("房间运行目录已变更，请重新绑定")
        binding = {**bound,**active,"name":role["name"],"uuid":self.data["desktop_role"],
                   "skin_account":role.get("skin"),"game_account":"","host_presets":self.data.get("host_presets",{}),
                   "transfer_workers":int(self.data["transfer_workers"]),"restart_from_head":bool(body.get("restart")),
                   "launch_reservation":body.get("reservation"), "join_only":bool(body.get("join_only"))}
        binding.pop("save_uuid",None)
        if body.get("inspection"):
            binding.update(name=bound["name"],uuid=game_uuid(bound["name"],bound.get("save_uuid") or bound.get("uuid")),
                           skin_account=None)
        else:
            old_identity = game_uuid(bound["name"],bound.get("save_uuid") or bound.get("uuid")) if bound.get("name") else binding["uuid"]
            if old_identity != binding["uuid"] and not body.get("identity_confirmed"):
                raise ValueError("房间记录的旧 UUID 与当前角色不同。请核对角色，或从房间确认身份变更")
        if body.get('expected_epoch'):
            binding['expected_epoch']=int(body['expected_epoch'])
            binding['join_only']=True
        if body.get('inspection') and body.get('preview'):
            if not re.fullmatch('[0-9a-f]{32}',body['preview']):raise ValueError("版本无效")
            binding['preview']=body['preview']
        session_type = OfflineInspection if body.get("inspection") else SharedSession
        def run():
            session = session_type(api.url,api.token,self.directory/"cache",room["id"],binding,
                                   self._notify,bool(body.get("recover")),game_accounts=self.skin_accounts)
            def unauthorized(detail=None):
                session.revoke(detail)
                api.on_unauthorized(detail)
            session.api.on_unauthorized = unauthorized
            with self.lock:
                if self.api is not api:
                    return
                self.session = session
            try:
                asyncio.run(session.run())
            finally:
                if binding["launch_reservation"]:
                    try:
                        self._release_reservation(api, room["id"], binding["launch_reservation"])
                    except (OSError, ValueError):
                        self._note("未能立即释放启动租约，服务器将自动释放")
        self._work(run)
        if not body.get("inspection") and (self.user or {}).get('lab'):
            threading.Thread(target=cx.unread,args=(self,api,room["id"]),daemon=True).start()
        return {"started": True}

    def _stop(self, _body):
        if self.session:
            self.session.stop = True

    def _java_scan(self, _body):
        root = self.data.get("root")
        major = required_java(manifest(Path(root), self.data["version"])) if root and self.data.get("version") else 17
        runtimes = find_runtimes(root or self.directory, self.directory/"java", known=[self.data.get("java")])
        recommended = choose_java(runtimes, major)
        return {"major":major, "recommended":recommended.path if recommended else "",
                "runtimes":[dict(path=r.path, version=r.version, bits=r.bits, source=r.source,
                                 supported=not launch_compatibility(r)) for r in runtimes]}

    def _pick_java(self, _body):
        files = self._dialog("OPEN",file_types=("Java (*.exe)",))
        if files:
            self._settings({"java":files[0],"java_mode":"manual"})

    def _java_download(self, _body):
        from .java_download import install_runtime
        binding = self._binding()
        major = required_java(manifest(Path(binding["root"]),binding["version"]))
        self._work(lambda:install_runtime(major,self.directory/"java",on_progress=lambda state:self._notify("progress",state)),
                   lambda _:self._note("Java 下载完成"))

    @staticmethod
    def _image_data(payload, head=False, *, max_pixels=1024**2):
        import base64
        from io import BytesIO
        from PIL import Image
        with Image.open(BytesIO(payload)) as image:
            if image.width*image.height > max_pixels:
                raise ValueError("图片尺寸超出范围")
            image = image.convert("RGBA")
            if head:
                if image.size not in ((64,64),(64,32)):
                    raise ValueError("皮肤尺寸无效")
                face = image.crop((8,8,16,16))
                face.alpha_composite(image.crop((40,8,48,16)))
                image = face.resize((48,48),Image.Resampling.NEAREST)
            else:
                image.thumbnail((96,96))
            output = BytesIO()
            image.save(output,format="PNG")
            return "data:image/png;base64,"+base64.b64encode(output.getvalue()).decode("ascii")

    def _face(self, body):
        import base64
        from urllib.request import build_opener, Request
        from .game_accounts import NoRedirect, skin_property
        key = self.data["desktop_roles"].get(body["id"],{}).get("skin")
        if not key:
            return
        profile = self.skin_accounts.public(key)
        signed = skin_property(profile["id"])
        if not signed:
            self.faces.pop(key,None)
            self.face_sources.pop(key,None)
            return
        if self.face_sources.get(key)!=signed:
            self.faces.pop(key,None)
            texture = json.loads(base64.b64decode(signed.split(".",1)[0]))["textures"]["SKIN"]["url"]
            from .game_accounts import texture_url
            texture = texture_url(texture,skin_metadata()["skinDomains"])
            with build_opener(NoRedirect()).open(Request(texture,headers={"User-Agent":"Aetherloom"}),timeout=8) as source:
                payload = source.read(1024*1024+1)
            if len(payload)>1024*1024:
                raise ValueError("LittleSkin 图片过大")
            self.faces[key] = self._image_data(payload,head=True)
            self.face_sources[key] = signed
        return self.faces[key]

    def _cleanup(self, body):
        from . import managed_cleanup as cleanup
        op=body.get("op")
        if op=="progress":
            with self.lock:
                return dict(self.cleanup_progress)
        if op=="mute":
            with self.lock:
                self.data["cleanup_muted"]=body.get("muted") is True
                self._save()
                return True
        if op=="folder":
            choice=self._dialog("FOLDER")
            return str(choice[0]) if choice else ""
        if op=="clear":
            with self.lock:
                self.cleanup_items={}
                self.cleanup_api=None
            return
        with self.lock:
            api=self._authenticated()
            self._idle()
            if op=="scan":
                from copy import deepcopy
                data=deepcopy(self.data)
            else:
                keys=body.get("keys")
                if (op not in ("delete","export") or self.cleanup_api is not api or not isinstance(keys,list)
                        or not keys or any(not isinstance(k,str) or k not in self.cleanup_items for k in keys)
                        or len(set(keys))!=len(keys) or body.get("confirmed") is not True):
                    raise ValueError("请重新扫描并确认所选存档")
                folder=body.get("folder","") if op=="export" else None
                if op=="export" and (not isinstance(folder,str) or not folder.strip()):
                    raise ValueError("请选择导出目录")
                items=[(k,self.cleanup_items.pop(k)) for k in keys]
                self.job=object()
                self.cleanup_active=True
                self.task_message="正在导出存档" if folder else "正在清理存档"
                self.task_start=time.monotonic()
                self.phase={}
                self.progress={}
                self.cleanup_progress={}
        if op=="scan":
            candidates,rows=cleanup.scan(api,data,self._image_data)
            with self.lock:
                self._idle()
                if api is not self.api:
                    raise ValueError("登录状态已变化")
                self.cleanup_items=candidates
                self.cleanup_api=api
            return rows
        errors=[]
        done=[]
        try:
            for i,(key,item) in enumerate(items):
                def progress(fraction):
                    with self.lock:
                        self.cleanup_progress=dict(name=item.name,index=i+1,total=len(items),
                            percent=round(100*(i+fraction)/len(items),1))
                try:
                    if api is not self.api:
                        raise ValueError("登录状态已变化")
                    progress(0)
                    output=cleanup.process(api,item,folder,progress,
                                           discard_pending=body.get("discard_pending") is True)
                    done.append(dict(key=key,file=output))
                except Exception as error:
                    errors.append(item.name+" · "+safe(str(error)))
            return dict(done=done,errors=errors)
        finally:
            with self.lock:
                self.job=None
                self.cleanup_active=False
                self.cleanup_items={}
                self.cleanup_api=None
                self._note(f"托管存档处理完成 {len(done)}/{len(items)}")

    def _worlds(self, _body):
        from .worlds import discover
        with self.lock:
            root, version = self.data.get("root"), self.data.get("version")
            if not root or not version:
                return []
            run = self._run_directory(root, version)
            excluded = [b["world"] for b in self.data.get("room_bindings", {}).values() if b.get("world")]
            published = dict(self.data.get("published_sources",{}))
        worlds = discover(run, excluded, published)
        for world in worlds:
            path = Path(world["path"]) / "icon.png"
            try:
                if path.is_file() and not path.is_symlink() and path.stat().st_size <= 1024*1024:
                    world["icon"] = self._image_data(path.read_bytes())
            except (OSError,ValueError):
                pass
        return worlds

    def _room_admin(self, body):
        room = self._room(body["room"])
        api = self._authenticated()
        base = "/api/rooms/" + room["id"]
        action = body.get("action")
        if action == "members":
            return api(base+"/members")
        if action == "join":
            return api(base+"/join",{})
        if action == "member":
            return api(base+"/members",{"username":body["username"],"role":body["role"]})
        if action == "transfer":
            return api(base,{"owner":body["username"]},method="PATCH")
        if action == "rename":
            return api(base,{"name":body["name"]},method="PATCH")
        if action == "delete":
            return api(base,method="DELETE")
        if action == "recoveries":
            return api(base+"/recoveries")
        if action == "approve":
            expected = api(base+"/head")["version"]
            return api(base+"/recoveries/"+body["candidate"]+"/approve",{"expected_head":expected})
        raise ValueError("未知房间操作")

    def _world_path(self, body):
        saves = Path(self._binding()["run"]).resolve()/"saves"
        world = inside(saves,body["world"])
        if world.parent != saves or not (world/"level.dat").is_file():
            raise ValueError("请选择该实例下的有效世界")
        from .worlds import managed_world
        if managed_world(world,[b["world"] for b in self.data.get("room_bindings",{}).values() if b.get("world")],self.data.get("published_sources")):
            raise ValueError("共享世界的本地副本须通过房间操作")
        return world

    def _publish(self, body):
        api = self._authenticated()
        binding = self._binding()
        world = self._world_path(body)
        name = body["name"].strip()
        if not name or len(name)>80:
            raise ValueError("请输入房间名称")
        def publish():
            from .worlds import level_info, publication_needs_version_confirmation
            from .vanilla_control import name_data_identity
            environment = describe(binding["root"],binding["version"])
            legacy = publication_needs_version_confirmation(level_info(world/"level.dat"),environment["minecraft"])
            name_data = name_data_identity(binding,environment["minecraft"])
            if (legacy or name_data) and not body.get("confirmed"):
                raise ValueError("请确认存档版本和旧离线身份")
            java = self._java(binding)
            room = api("/api/rooms",dict(name=name,environment=encode(environment),world=world.name,
                                           instance_name=binding["version"])) ["id"]
            base = "/api/rooms/"+room
            guard = LeaseGuard(api,room,api(base+"/claim",{}))
            try:
                def prepare(copy):
                    repair(copy,java,binding["uuid"],name_data=name_data,publishing=True)
                CloudWorld(api,self.directory/"cache",workers=binding["transfer_workers"],
                           on_progress=lambda p:self._notify("progress",p)).upload(room,world,guard.lease,None,prepare=prepare)
            except Exception:
                try:
                    api(base+"/cancel",guard.lease)
                except (OSError,ValueError):
                    pass
                raise
            finally:
                guard.close()
            return room
        def done(room):
            target=checkout_path(binding["run"], room, api.url, name)
            bound=dict(binding,world=str(target),room_name=name)
            self.data.setdefault("room_bindings",{})[room]=bound
            self.data.setdefault("instance_bindings",{}).setdefault(self._profile_key(),{})[room]=bound
            self.data["selected_room"] = room
            self.data.setdefault("instance_rooms", {})[self._profile_key()] = room
            self.room_restore_pending = False
            self._save()
            self._note("共同存档发布成功")
        self._work(publish,done)

    def _download(self, body):
        api = self._authenticated()
        room = self._room(body["room"])
        binding = self.data.get("room_bindings",{}).get(room["id"])
        if not binding:
            raise ValueError("请先绑定共享房间")
        target = checkout_path(binding["run"], room["id"], api.url, room["name"])
        binding.update(world=str(target), room_name=room["name"])
        self._save()
        if target.exists():
            raise ValueError("目标世界已存在。请使用在线启动的存档核验流程")
        api("/api/rooms/"+room["id"]+"/join",{})
        self._work(lambda:CloudWorld(api,self.directory/"cache",workers=int(self.data["transfer_workers"]),
                                    on_progress=lambda p:self._notify("progress",p)).download(room["id"],target,checkout_name=room["name"]),
                   lambda _:self._note("存档下载完成"))

    def _prune(self, body):
        from .world_prune import clean_copy
        world = self._world_path(body)
        threshold = int(body["threshold"])
        if threshold < 0:
            raise ValueError("清理阈值不能为负")
        def prune():
            if not body.get("copy"):
                return clean_copy(world,threshold,report_only=True)
            plan = clean_copy(world,threshold)
            return clean_copy(world,threshold,confirm=plan)
        self._work(prune,lambda result:self._note(str(result)))

    def _file_dir(self, body):
        run = Path(self._binding()["run"])
        category = {"mods":"mods","packs":"resourcepacks","schematics":"schematics"}[body["category"]]
        return inside(run,category)

    def _files(self, body):
        directory = self._file_dir(body)
        if not directory.is_dir():
            return []
        from .mods import metadata
        return [{"name":p.name,"bytes":p.stat().st_size,"disabled":p.name.endswith(".disabled"),
                 **(metadata(p) if body["category"]=="mods" else {})}
                for p in sorted(directory.iterdir()) if p.is_file() and not p.is_symlink()
                and not p.name.endswith(".aetherloom-backup") and not p.name.startswith(".aetherloom-")]

    def _mod_update(self, body):
        from .mods import latest,download
        directory = self._file_dir({"category":"mods"})
        path = inside(directory,body["name"])
        if path.parent != directory or path.is_symlink() or not path.name.endswith((".jar",".jar.disabled")):
            raise ValueError("请选择本地模组文件")
        if body.get("install"):
            data = self.mod_updates.pop(path,None)
            if not data:
                raise ValueError("请重新检查模组更新")
            self._work(lambda:download(path,data),lambda _:self._note("模组已更新，原文件保留在实例目录"))
            return {"status":"installing"}
        instance = self._binding()
        data = latest(path,describe(instance["root"],instance["version"]))
        if data["status"]=="update":
            self.mod_updates[path]=data
        return {k:data[k] for k in ("status","version") if k in data}

    def _file_action(self, body):
        import shutil
        directory = self._file_dir(body)
        with self.lock:
            self._idle()
            directory.mkdir(parents=True,exist_ok=True)
            if body["mode"] == "open":
                os.startfile(directory)
            elif body["mode"] == "add":
                extension = {"mods":".jar","packs":".zip","schematics":".schem;*.litematic;*.schematic"}[body["category"]]
                for value in self._dialog("OPEN",allow_multiple=True,file_types=(f"本地文件 (*{extension})",)):
                    source = Path(value)
                    with (directory/source.name).open("xb") as output, source.open("rb") as input_file:
                        shutil.copyfileobj(input_file,output)
            elif body["mode"] == "toggle" and body["category"] == "mods":
                path = inside(directory,body["name"])
                if path.parent != directory or path.is_symlink() or not path.name.endswith((".jar",".jar.disabled")):
                    raise ValueError("请选择本地模组文件")
                name = path.name.removesuffix(".disabled") if path.name.endswith(".disabled") else path.name+".disabled"
                path.rename(path.with_name(name))

    def _export(self, _body):
        target = self._dialog("SAVE",save_filename="Aetherloom.log")
        if target:
            export_log(target[0],self.directory/"logs",self.game_log)

    def start_nat_monitor(self):
        with self.lock:
            if self.nat_monitor is None:
                self.nat_monitor = threading.Thread(target=self._monitor_nat, daemon=True)
                self.nat_monitor.start()

    def stop_nat_monitor(self):
        self.nat_stop.set()
        self.nat_wake.set()

    def _probe(self, _body):
        self.start_nat_monitor()
        with self.lock:
            if not self.nat.get("measuring"):
                self.nat_wake.set()

    def _monitor_nat(self):
        from .network_status import probe_nat
        from .vendor.craftlink.stun import STUN_SERVERS

        while not self.nat_stop.is_set():
            with self.lock:
                self.nat_wake.clear()
                self.nat = {**self.nat, "measuring": True}
                url = self.api.url if self.api else self.data.get("url")
            servers = list(STUN_SERVERS)
            if url:
                try:
                    host = urlsplit(url).hostname
                    ports = API(url,"")("/health", timeout=3).get("stun_ports", [])
                    own = [(host,port) for port in ports if host and type(port) is int and 0 < port < 65536]
                    servers = list(dict.fromkeys(own + servers))
                except (ValueError, OSError):
                    pass
            try:
                result = probe_nat(servers)
            except (ValueError, OSError, RuntimeError) as error:
                event("nat.failed", message=str(error))
                with self.lock:
                    self.nat = {**self.nat, "measuring": False, "failed": True}
            else:
                with self.lock:
                    self.nat = {**result, "measuring": False, "measured_at": time.time()}
            self.nat_wake.wait(NAT_INTERVAL)

    def _skin(self, body):
        key = self.data["desktop_role"]
        if not key:
            raise ValueError("请先选择离线角色")
        if body.get("unlink"):
            self.pending_skin = None
            previous = self.data["desktop_roles"][key].pop("skin",None)
            if previous:
                self.faces.pop(previous,None)
                self.face_sources.pop(previous,None)
            self._save()
            return
        if body.get("role"):
            if not self.pending_skin:
                raise ValueError("LittleSkin 登录状态已失效，请重新输入账号密码")
            result, roles = self.pending_skin["result"], self.pending_skin["roles"]
            selected = next((row for row in roles if row["name"] == body["role"]), None)
            if not selected:
                raise ValueError("请选择列表中的有效 LittleSkin 角色")
        else:
            username, password = body.get("username"), body.get("password")
            if not isinstance(username,str) or not username.strip() or not isinstance(password,str) or not password:
                raise ValueError("请输入 LittleSkin 账号和密码")
            self.pending_skin = None
            result, roles = self.skin_accounts.login(username.strip(),password)
            if len(roles) > 1:
                self.pending_skin = {"result":result,"roles":roles}
                return {"requires_role":True,"roles":roles}
            selected = roles[0]
        bound = self.skin_accounts.add(result,selected)
        self.data["desktop_roles"][key]["skin"] = bound
        self.faces.pop(bound,None)
        self.face_sources.pop(bound,None)
        self.pending_skin = None
        self._save()


def main():
    import sys
    import webview
    controller = Desktop()
    page = Path(__file__).with_name("desktop_ui") / "index.html"
    webview.settings["ALLOW_FILE_URLS"] = False
    window = webview.create_window("Aetherloom",str(page),width=1180,height=810,min_size=(800,580))
    window.expose(controller.snapshot, controller.invoke)
    controller.window = window
    window.events.closing += lambda:cx.request_close(controller)
    smoke = "--smoke-test" in sys.argv
    result = []
    def start():
        if not smoke:
            try:
                if window.events.loaded.wait(15):cx.tray(controller)
            except Exception as exc:controller._note("系统托盘不可用 "+str(exc))
            controller.start_nat_monitor()
            controller._restore()
            return
        try:
            if not window.events.loaded.wait(60):
                raise RuntimeError("WebView2 did not load the launcher")
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if window.evaluate_js("document.documentElement.dataset.ready === 'true'"):
                    result.append(True)
                    return
                time.sleep(.1)
        finally:
            # Smoke tests own no game or tray. Do not dispatch a second close
            # from FormClosing when WebView2 itself has failed to initialise.
            controller.quitting=True
            window.destroy()
    try:
        webview.start(start,gui="edgechromium",private_mode=True)
    finally:
        if controller.tray:
            controller.tray.Visible=False
            controller.tray.Dispose()
        controller.stop_nat_monitor()
        close()
    if smoke and not result:
        raise RuntimeError("WebView2 did not render a launcher snapshot")
