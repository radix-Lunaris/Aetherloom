"""Unified control API. Production metadata is persisted in private MySQL."""
import argparse
import asyncio
import errno
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import time
import threading
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Header, Request, Depends, WebSocket
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from .store import Authority, Conflict
from .management import (
    ACCOUNT_ENABLED, account_directory_level, audit, current_actor, edit_account, install, password_hash,
    insert_account, valid_name,
)
from . import __version__
from .presence import Presence, SessionPresence

def request_ip(request, trusted_proxies):
    try:
        peer=ipaddress.ip_address(request.client.host) if request.client else None
        if peer is None:
            return None
        if peer not in trusted_proxies:
            return str(peer)
        return str(ipaddress.ip_address(request.headers.get("X-Aetherloom-Client-IP","")))
    except ValueError:
        return None


class Login(BaseModel):
    username: str
    password: str

class SessionLogin(Login):
    remember: bool = False


class UserInput(Login):
    role: str = "player"
    directory_access: str | None = None

class Claim(BaseModel):
    confirm_recovery: bool = False
    reservation: str | None = Field(default=None, max_length=128)


class LaunchReservation(BaseModel):
    reservation: str = Field(min_length=1, max_length=128)


class Lease(BaseModel):
    token: str
    epoch: int

class Ready(Lease):
    presets: dict | None = None
    revision: int = 0

class Commit(Lease):
    parent: str | None = None
    manifest: dict

class RoomInput(BaseModel):
    name: str = Field(default='共享世界', min_length=1, max_length=80)
    environment: str = Field(default='1.20.1 Forge 47.4.22', max_length=200)
    world: str = Field(default='', max_length=200)
    instance_name: str = Field(default='', max_length=200)

class MemberInput(BaseModel):
    username: str
    role: str = 'member'

def create_app(data_dir=None):
    store = Authority(Path(data_dir or os.environ.get("AETHERLOOM_DATA", "./data")))
    with store.connect() as c:
        if os.environ.get("AETHERLOOM_MYSQL_HOST"):
            columns={row["Field"] for row in c.execute("SHOW COLUMNS FROM rooms").fetchall()}
        else:
            columns={row["name"] for row in c.execute("PRAGMA table_info(rooms)").fetchall()}
        for column in ("preremove_at", "preremove_by", "preremove_until"):
            if column not in columns:
                if column == "preremove_by":
                    kind = "VARCHAR(191)" if os.environ.get("AETHERLOOM_MYSQL_HOST") else "TEXT"
                else:
                    kind = "DOUBLE" if os.environ.get("AETHERLOOM_MYSQL_HOST") else "REAL"
                c.execute(f"ALTER TABLE rooms ADD COLUMN {column} {kind}")
    with store.connect() as c:
        c.executescript("""
CREATE TABLE IF NOT EXISTS panel_grants(actor TEXT PRIMARY KEY,access_level TEXT);
CREATE TABLE IF NOT EXISTS accounts(name TEXT PRIMARY KEY, salt TEXT, digest TEXT, role TEXT);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, actor TEXT, expires REAL);
""")
    install(store)
    session_presence=SessionPresence()
    app_proxy_addresses=os.environ.get("AETHERLOOM_TRUSTED_PROXY_IPS","127.0.0.1,::1")
    trusted_proxies={ipaddress.ip_address(value.strip()) for value in app_proxy_addresses.split(",") if value.strip()}
    from . import personal
    personal.install_tables(store)
    @asynccontextmanager
    async def lifespan(app):
        bind=os.environ.get('AETHERLOOM_P2P_BIND')
        if bind:
            from .rendezvous import Rendezvous
            relay.rendezvous=Rendezvous(bind)
        udp_transport=None
        udp_bind=os.environ.get("AETHERLOOM_DATAGRAM_BIND")
        if udp_bind:
            from .datagram_relay import DatagramRelay
            host,port=udp_bind.rsplit(":",1)
            udp_transport,relay.datagrams=await asyncio.get_running_loop().create_datagram_endpoint(DatagramRelay,local_addr=(host,int(port)))
        from .maintenance import worker
        maintenance=asyncio.create_task(worker(store))
        try:yield
        finally:
            maintenance.cancel()
            from contextlib import suppress
            with suppress(asyncio.CancelledError):await maintenance
            if udp_transport:udp_transport.close()
            if relay.rendezvous:relay.rendezvous.close()
    app = FastAPI(title="Aetherloom", version=__version__, docs_url=None, redoc_url=None, openapi_url=None,lifespan=lifespan)
    app.state.store = store
    app.state.session_presence = session_presence
    upload_slots=asyncio.Semaphore(max(1,min(64,int(os.environ.get("AETHERLOOM_TRANSFER_CONCURRENCY","32")))))
    attempts = {}
    attempts_lock = threading.Lock()

    @app.middleware('http')
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        return response

    if os.environ.get('AETHERLOOM_PANEL') == '1':
        static = Path(__file__).with_name('panel')
        @app.get('/')
        def panel():
            return FileResponse(static/'index.html')
        @app.get('/i18n.js')
        def locale_catalog():
            return FileResponse(static.parent/'desktop_ui'/'i18n.js', media_type='application/javascript')

        @app.get('/signup.js')
        def signup_script():
            return FileResponse(static.parent/'desktop_ui'/'signup.js', media_type='application/javascript')
        @app.get('/signup.css')
        def signup_styles():
            return FileResponse(static.parent/'desktop_ui'/'signup.css', media_type='text/css')
        @app.get('/continuum.js')
        def continuum_script():
            return FileResponse(static.parent/'desktop_ui'/'continuum.js',media_type='application/javascript')
        @app.get('/continuum.css')
        def continuum_style():
            return FileResponse(static.parent/'desktop_ui'/'continuum.css',media_type='text/css')
        @app.get('/invites.js')
        def invite_script():
            return FileResponse(static/'invites.js', media_type='application/javascript')
        @app.get('/panel.js')
        def panel_js():
            return FileResponse(static/'panel.js', media_type='application/javascript')
        @app.get('/mark.ico')
        def panel_favicon():
            return FileResponse(static/'mark.ico',media_type='image/x-icon')
        @app.get('/mark.png')
        def panel_mark():
            return FileResponse(static/'mark.png',media_type='image/png')
        @app.get('/avatar-{name}.png')
        def panel_avatar(name: str):
            if name not in ("root", *personal.AVATARS[1:]):
                raise HTTPException(404, "资源不存在")
            return FileResponse(static / f"avatar-{name}.png", media_type="image/png")

        @app.get('/particle-block.js')
        def particle_block():
            return FileResponse(static/'particle-block.js',media_type='application/javascript')

        @app.get('/panel.css')
        def panel_css():
            return FileResponse(static/'panel.css', media_type='text/css')

    def ban_detail(notice):
        return {"code":"account_banned", "message":"账号已被管理员封禁",
                "reason":notice["reason"], "expires_at":notice["ban_expires"]}

    def revoked_ban(c, hashed, now):
        return c.execute("SELECT * FROM ban_notices WHERE token=? AND until_at>?", (hashed,now)).fetchone()

    def authenticate(authorization: str = Header(default="")):
        token = authorization.removeprefix("Bearer ")
        hashed = hashlib.sha256(token.encode()).hexdigest()
        with store.connect() as c:
            now=time.time()
            row = c.execute(f"""SELECT a.name,a.role FROM sessions s JOIN accounts a ON a.name=s.actor
                LEFT JOIN account_settings p ON p.name=a.name LEFT JOIN account_bans b ON b.name=a.name
                WHERE s.token=? AND s.expires>? AND {ACCOUNT_ENABLED}""",(hashed,now,now)).fetchone()
            if not row:
                notice = revoked_ban(c, hashed, now)
                raise HTTPException(401,ban_detail(notice) if notice else "请先登录 Aetherloom")
        session_presence.heartbeat(hashed)
        return {**dict(row), "panel_session": token.startswith("panel.")}

    if os.environ.get("AETHERLOOM_PANEL")=="1":
        from . import panel_settings
        panel_settings.install(app,store,authenticate,audit)

    from . import registration
    registration.install(app, store, authenticate, lambda request: request_ip(request, trusted_proxies))
    personal.install(app, store, authenticate, os.environ.get('AETHERLOOM_PANEL') == '1')

    def room_role(c, room, user, row=None):
        row = row or c.execute("SELECT owner FROM rooms WHERE id=?", (room,)).fetchone()
        if not row:
            raise HTTPException(404, "房间不存在")
        if user["role"] == "root" or user["role"] == "admin" and user.get("panel_session"):
            return "server"
        if row["owner"] == user["name"]:
            return "owner"
        if c.execute("SELECT 1 FROM managers WHERE room=? AND actor=?", (room,user["name"])).fetchone():
            return "admin"
        if c.execute("SELECT 1 FROM members WHERE room=? AND actor=?", (room,user["name"])).fetchone():
            return "member"
        return None

    def manager(room, user):
        with store.connect() as c:
            row=c.execute("SELECT * FROM rooms WHERE id=?",(room,)).fetchone()
            if not row:
                raise HTTPException(404,"房间不存在")
            if row["preremove_until"]:
                raise HTTPException(410,"此房间正在等待删除，在线操作已关闭")
            if room_role(c, room, user,row) not in ("server", "owner", "admin"):
                raise HTTPException(403, "需要实例管理权限")

    def participant(room:str,user=Depends(authenticate)):
        with store.connect() as c:
            r=c.execute('SELECT * FROM rooms WHERE id=?',(room,)).fetchone()
            joined=c.execute('SELECT 1 FROM members WHERE room=? AND actor=?',(room,user['name'])).fetchone()
        if not r:raise HTTPException(404,'房间不存在')
        if r["preremove_until"]:raise HTTPException(410,'此房间正在等待删除，在线操作已关闭')
        if user['role']!='root' and r['owner']!=user['name'] and not joined:raise HTTPException(403,'请先加入此共享房间')
        return user

    def host_write(room: str, authorization: str = Header(default=""),
                   x_lease: str = Header(default=""), x_epoch: int = Header(default=0),
                   x_recovery: str = Header(default="")):
        try:
            return participant(room, authenticate(authorization))
        except HTTPException as error:
            token = authorization.removeprefix("Bearer ")
            if error.status_code != 401 or not x_lease or x_recovery or token.startswith("panel."):
                raise
            hashed = hashlib.sha256(token.encode()).hexdigest()
            with store.connect() as c:
                now = time.time()
                notice = revoked_ban(c, hashed, now)
                if not notice:
                    raise error
                grant = c.execute("SELECT until_at FROM ban_host_drains WHERE room=? AND actor=? AND epoch=? AND until_at>?",
                                  (room,notice["actor"],x_epoch,now)).fetchone()
                if not grant:
                    raise error
                store._lease(c, room, notice["actor"], x_lease, x_epoch)
                return {"name":notice["actor"], "drain_until":grant["until_at"],
                        "ban":ban_detail(notice)}

    from . import continuum, timeline
    continuum.install(app,store,authenticate,participant,room_role)
    from .relay import Relay
    relay=Relay(store,authenticate,participant)
    app.state.relay=relay

    @app.get('/api/connections/{sid}/punch')
    async def punch_info(sid:str,user=Depends(authenticate)):
        pair=relay.pairs.get(sid)
        if not pair:raise HTTPException(404,'通道不存在')
        participant(pair.room,user)
        return relay.punch(sid,user['name'])

    @app.websocket('/api/relay')
    async def relay_socket(ws:WebSocket):
        error=await asyncio.to_thread(continuum.mismatch,store,ws.headers.get("X-Aetherloom-Version",""))
        if error:
            await ws.close(code=1008,reason="VERSION_MISMATCH")
            return
        await relay.websocket(ws)

    @app.post('/api/rooms/{room}/connections')
    async def connect_room(room:str,body:dict={},user=Depends(participant)):
        return relay.create(room,user['name'],body.get('identity'))

    @app.get('/api/rooms/{room}/connections')
    async def pending_connections(room:str,user=Depends(participant)):
        return relay.pending(room,user['name'])

    @app.post('/api/rooms/{room}/ready')
    def ready(room:str,body:Ready,authorization:str=Header(default=""),user=Depends(participant)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            store._lease(c,room,user['name'],body.token,body.epoch)
            if c.execute("SELECT 1 FROM ban_host_drains WHERE room=? AND epoch=?", (room,body.epoch)).fetchone():
                hashed=hashlib.sha256(authorization.removeprefix("Bearer ").encode()).hexdigest()
                notice=revoked_ban(c,hashed,time.time())
                if notice:
                    raise HTTPException(401,ban_detail(notice))
                raise Conflict("Host正在结束，不能公布房间")
            current=continuum.rules(c,room)
            if body.presets is not None and not current['revision']:
                continuum.set_rules(c,room,user['name'],body.presets,0)
            elif current['revision'] and body.presets is None:
                raise Conflict('当前客户端版本不支持房间预设，请更新')
            timeline.visit(c,room,body.epoch,user['name'],'host',time.time())
            c.execute("UPDATE rooms SET state='ready' WHERE id=?",(room,))
        return {'ok':True}

    @app.exception_handler(Conflict)
    async def conflict(request,exc):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=409,content={"detail":str(exc)})

    @app.exception_handler(ValueError)
    async def invalid(request,exc):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=400,content={"detail":str(exc)})

    @app.exception_handler(OSError)
    async def storage_error(request,exc):
        from fastapi.responses import JSONResponse
        full=exc.errno==errno.ENOSPC
        return JSONResponse(status_code=507 if full else 503,content={'detail':'存储空间不足，权威版本未更改' if full else '存储暂不可用，请保留本地数据后重试'})

    @app.exception_handler(sqlite3.IntegrityError)
    async def duplicate(request,exc):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=409,content={"detail":"记录已存在"})

    @app.get("/health")
    def health():
        ports=[int(os.environ.get('AETHERLOOM_STUN_PORT','52718')),int(os.environ.get('AETHERLOOM_STUN_PORT2','52719'))] if os.environ.get('AETHERLOOM_STUN_ENABLED')=='1' else []
        return {"status":"ok","version":__version__,"stun_ports":ports}

    @app.post("/api/login")
    def login(body:SessionLogin, request:Request):
        return create_session(body,request)

    if os.environ.get('AETHERLOOM_PANEL') == '1':
        @app.post('/api/panel/login')
        def panel_login(body:SessionLogin, request:Request):
            return create_session(body, request, panel=True)

    def create_session(body, request, panel=False):
        ip=request_ip(request,trusted_proxies)
        key=(ip or (request.client.host if request.client else 'unknown'),body.username)
        now=time.monotonic()
        with attempts_lock:
            stale=[k for k,v in attempts.items() if now-v[0]>60]
            for k in stale:del attempts[k]
            if key in attempts and attempts[key][1]>=10:
                raise HTTPException(429,'登录尝试过多，请一分钟后重试')
            if len(attempts)>10000:
                raise HTTPException(429,'登录繁忙，请稍后重试')
            first,count=attempts.get(key,(now,0))
            attempts[key]=(first,count+1)
        with store.connect() as c:
            row=c.execute("SELECT * FROM accounts WHERE name=?",(body.username,)).fetchone()
        # Compute a hash even for missing usernames.
        digest=hashlib.pbkdf2_hmac("sha256",body.password.encode(),
            bytes.fromhex(row["salt"]) if row else b"0"*16,200000).hex()
        if not row:
            raise HTTPException(401,"账号不存在")
        if not hmac.compare_digest(digest,row["digest"]):
            raise HTTPException(401,"账号或密码错误")
        ttl = (panel_settings.agent("read")["current"].get("session_seconds",300) if panel else 30*86400 if body.remember else 43200)
        token=("panel." if panel else "")+secrets.token_urlsafe(32)
        with store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            current=c.execute("""SELECT a.name,a.role,a.salt,a.digest,p.disabled,b.expires,b.reason
                FROM accounts a LEFT JOIN account_settings p ON p.name=a.name LEFT JOIN account_bans b ON b.name=a.name
                WHERE a.name=?""",(row["name"],)).fetchone()
            if not current:
                raise HTTPException(401,"账号不存在")
            if current["salt"]!=row["salt"] or current["digest"]!=row["digest"]:
                raise HTTPException(401,"账号或密码错误")
            now=time.time()
            if current["disabled"] and (current["expires"] is None or current["expires"]>now):
                reason=current["reason"] or ""
                raise HTTPException(403,{"code":"account_banned","message":"账号已被管理员封禁" if reason else "账号已被封禁",
                                         "reason":reason,"expires_at":current["expires"]})
            digest_token=hashlib.sha256(token.encode()).hexdigest()
            c.execute("INSERT INTO sessions VALUES (?,?,?)",(digest_token,current["name"],now+ttl))
            c.execute("""UPDATE account_activity SET login_count=login_count+1,last_login=?,last_ip=?
                WHERE name=?""",(int(now),ip,current["name"]))
        session_presence.heartbeat(digest_token)
        with attempts_lock:attempts.pop(key,None)
        return {"token":token,"username":current["name"],"role":current["role"],"expires_in":ttl}

    @app.post("/api/logout")
    def logout(authorization: str=Header(default=""),user=Depends(authenticate)):
        with store.connect() as c:
            c.execute("DELETE FROM sessions WHERE token=?",
                (hashlib.sha256(authorization.removeprefix("Bearer ").encode()).hexdigest(),))
        return {"ok":True}

    @app.get("/api/status")
    def status(user=Depends(authenticate)):
        disk=shutil.disk_usage(store.root)
        with store.connect() as c:
            rooms=c.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
            accounts=c.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        result={"disk_total":disk.total,"disk_free":disk.free,"rooms":rooms,"accounts":accounts,
                "cpu_count":os.cpu_count(),"server_time":time.time(),"version":__version__}
        if hasattr(os,'getloadavg'):result['load_average']=os.getloadavg()
        meminfo=Path('/proc/meminfo')
        if meminfo.exists():
            memory={line.split(':')[0]:int(line.split()[1])*1024 for line in meminfo.read_text().splitlines() if len(line.split())>=2 and line.split()[1].isdigit()}
            result['memory_total']=memory.get('MemTotal')
            result['memory_available']=memory.get('MemAvailable')
        return result

    def account_manager(user=Depends(authenticate)):
        if user['role'] not in ('admin','root'):
            raise HTTPException(404, '资源不存在')
        return user

    def directory_records(c, level, manageable=False):
        now=time.time()
        joins="""FROM accounts a LEFT JOIN account_settings p ON p.name=a.name
            LEFT JOIN account_bans b ON b.name=a.name
            LEFT JOIN personal_profiles u ON u.actor=a.name"""
        order="ORDER BY CASE WHEN a.role='root' THEN 0 ELSE 1 END,a.name"
        columns=f"""a.name,a.role,u.nickname,u.avatar,
            CASE WHEN {ACCOUNT_ENABLED} THEN 0 ELSE 1 END AS disabled"""
        if level=="basic":
            rows=c.execute(f"SELECT {columns} {joins} {order}",(now,)).fetchall()
            return [dict(row,avatar=personal.avatar_for_role(row["role"],row["avatar"])) for row in rows]
        active=session_presence.active_accounts(c,now)
        rows=c.execute(f"""SELECT {columns},b.expires AS ban_expires_at,b.reason AS ban_reason,
            d.created_at,d.created_by,d.last_login,d.last_ip,COALESCE(d.login_count,0) AS login_count,
            CASE WHEN a.role='player' THEN COALESCE(v.access_level,'basic') ELSE 'detailed' END AS directory_access
            {joins} LEFT JOIN account_activity d ON d.name=a.name
            LEFT JOIN account_directory_permissions v ON v.name=a.name {order}""",(now,)).fetchall()
        result=[]
        for row in rows:
            item=dict(row,avatar=personal.avatar_for_role(row["role"],row["avatar"]),
                      online=row["name"] in active and not row["disabled"],
                      ban_expires_at=row["ban_expires_at"] if row["disabled"] else None,
                      ban_reason=(row["ban_reason"] or "") if row["disabled"] else "")
            if not manageable:
                item.pop("directory_access")
            result.append(item)
        return result

    @app.get('/api/users')
    def list_users(user=Depends(account_manager)):
        with store.connect() as c:
            return directory_records(c,"detailed",manageable=True)

    @app.get('/api/account-directory')
    def public_account_directory(user=Depends(authenticate)):
        with store.connect() as c:
            level=account_directory_level(c,user)
            if level=="hidden":
                raise HTTPException(404,"资源不存在")
            return directory_records(c,level)

    @app.patch('/api/users/{name}')
    def edit_user(name:str,body:dict,user=Depends(account_manager)):
        result=edit_account(store,user,name,body)
        if result.get('username')!=name:relay.rename(name,result['username'])
        return result

    @app.delete('/api/users/{name}')
    def delete_user(name:str,user=Depends(account_manager)):
        return edit_account(store,user,name,{},delete=True)

    @app.patch('/api/me')
    def edit_self(body:dict,user=Depends(authenticate)):
        result=edit_account(store,user,user['name'],body)
        if result.get('username')!=user['name']:relay.rename(user['name'],result['username'])
        return result

    @app.delete('/api/me')
    def delete_own_account(user=Depends(authenticate)):
        if user["role"]!="player":
            raise HTTPException(403,"只有普通玩家可注销自己的账号")
        return edit_account(store,user,user["name"],{},delete=True,allow_self_delete=True)

    @app.get('/api/me')
    def get_self(user=Depends(authenticate)):
        profile = personal.personal(store,user)
        with store.connect() as c:
            p=c.execute('SELECT uid,lab FROM player_keys WHERE actor=?',(user['name'],)).fetchone()
            if not p:
                c.execute('BEGIN IMMEDIATE')
                profile.update(continuum.profile(c,user['name']))
            else:
                profile.update(uid=p['uid'],lab=bool(p['lab']))
        if user.get("panel_session"):
            with store.connect() as c:
                profile["invite_access"] = registration.permission(c,user,time.time())["mode"]
        return profile

    @app.get('/api/audit')
    def get_audit(user=Depends(authenticate)):
        if user['role'] not in ('root','admin'):raise HTTPException(403,'需要服务器管理权限')
        with store.connect() as c:
            return [dict(r) for r in c.execute('SELECT * FROM audit ORDER BY created DESC LIMIT 200').fetchall()]

    @app.post("/api/users")
    def users(body:UserInput,user=Depends(account_manager)):
        if user["role"] not in ("root","admin") or body.role not in ("admin","player") or (body.role=="admin" and user["role"]!="root"):
            raise HTTPException(403,"无权创建该角色")
        add_user(store,body.username,body.password,body.role,created_by=user["name"],
                 directory_access=body.directory_access)
        return {"ok":True}

    @app.post("/api/managed-worlds/retired")
    def retired_worlds(body:dict,user=Depends(authenticate)):
        # Membership, pending deletion and missing list entries are not deletion evidence.
        ids=body.get("rooms")
        if not isinstance(ids,list) or not 1<=len(ids)<=128 or not all(
                isinstance(key,str) and re.fullmatch("[a-f0-9]{32}",key) for key in ids):
            raise HTTPException(400,"Invalid room identifiers")
        slots=",".join("?" for _ in ids)
        with store.connect() as c:
            rows=c.execute(f"""SELECT DISTINCT a.target FROM audit a
                WHERE a.action='create_room' AND a.target IN ({slots})
                AND NOT EXISTS (SELECT 1 FROM rooms r WHERE r.id=a.target)""",tuple(ids)).fetchall()
        return {"retired":[row["target"] for row in rows]}

    @app.get("/api/rooms")
    def rooms(user=Depends(authenticate)):
        with store.connect() as c:
            rows=c.execute("SELECT r.id,r.owner,r.epoch,r.head,r.host,r.expires,r.state,COALESCE(s.name,r.id) AS name,s.environment,s.world,s.mode,s.instance_name,r.preremove_at,r.preremove_by,r.preremove_until FROM rooms r LEFT JOIN room_settings s ON s.room=r.id").fetchall()
            roles={row['id']:room_role(c,row['id'],user,row) for row in rows}
            held={row[0] for row in c.execute('SELECT room FROM launch_reservations WHERE expires>?',(time.time(),)).fetchall()}
            saved={row[0]:row[1] for row in c.execute("SELECT r.id,e.stamp FROM rooms r JOIN editions e ON e.vid=r.head").fetchall()}
            sizes={}
            for saved_row in c.execute("""SELECT r.id,x.detail FROM rooms r JOIN editions e ON r.head=e.vid
                JOIN room_events x ON x.room=r.id AND x.stamp=e.stamp AND x.kind=e.kind""").fetchall():
                key,detail=saved_row[0],saved_row[1]
                data=json.loads(detail)
                if "size" in data:sizes[key]=data["size"]
            unread={}
            reader=c.execute("SELECT uid FROM player_keys WHERE actor=? AND lab=1",(user['name'],)).fetchone()
            if reader:
                unread=dict((item[0],item[1]) for item in c.execute("""SELECT n.room,COUNT(*) FROM notes n JOIN player_keys k ON n.uid=k.uid
                    LEFT JOIN note_reads t ON t.note=n.id AND t.uid=? WHERE n.uid<>? AND t.note IS NULL GROUP BY n.room""",
                    (reader[0],reader[0])).fetchall())
            players={}
            for v in c.execute("SELECT v.room,v.actor,p.avatar,a.role FROM visits v LEFT JOIN accounts a ON a.name=v.actor JOIN rooms r ON v.room=r.id AND v.epoch=r.epoch LEFT JOIN personal_profiles p ON v.actor=p.actor WHERE v.ended IS NULL AND v.last_seen>? AND r.expires>?",(time.time()-60,time.time())).fetchall():
                players.setdefault(v[0],[]).append(dict(name=v[1],avatar=personal.avatar_for_role(v[3],v[2])))
        result=[dict(r) for r in rows]
        for r in result:
            r.update(unread=unread.get(r['id'],0) if roles[r['id']] else 0,reserved=r['id'] in held,saved=saved.get(r['id']),size=sizes.get(r['id']),players=players.get(r['id'],[]) if roles[r['id']] else [])
        now=time.time()
        occupied = relay.occupied_rooms(now)
        for room in result:
            if room.get("preremove_until"):
                room["state"]="preremove"
                room["preremove_remaining"]=max(0,int(room["preremove_until"]-now))
            elif room.get("host") and room["expires"]<=now:
                room["state"]="recovery_required"
            room['playing'] = room['state'] == 'ready' and (room['id'], room['epoch']) in occupied
            room['membership_role'] = roles[room['id']]
            room['can_manage'] = roles[room['id']] in ('server','owner','admin')
            room['can_preremove'] = user['role'] in ('root','admin')
        return result

    @app.get('/api/rooms/{room}/membership')
    def membership(room:str,user=Depends(participant)):
        return {'ok':True,'username':user['name']}

    @app.get('/api/rooms/{room}/account-options')
    def account_options(room:str,user=Depends(authenticate)):
        # Only ownership/member managers may enumerate eligible target names.
        with store.connect() as c:
            r=c.execute('SELECT owner FROM rooms WHERE id=?',(room,)).fetchone()
            if not r:raise HTTPException(404,'房间不存在')
            if room_role(c,room,user,r) not in ('server','owner'):
                raise HTTPException(403,'需要房主或服务器管理权限')
            return [dict(row) for row in c.execute(f"""SELECT a.name FROM accounts a LEFT JOIN account_settings p ON p.name=a.name
                LEFT JOIN account_bans b ON b.name=a.name WHERE {ACCOUNT_ENABLED} ORDER BY a.name""",(time.time(),)).fetchall()]

    @app.post('/api/connections/{sid}/report')
    async def report_stream(sid:str,body:dict,user=Depends(authenticate)):
        pair=relay.pairs.get(sid)
        if not pair:return {"closed":True}
        participant(pair.room,user)
        if user["name"] not in (pair.host,pair.player):
            raise HTTPException(403,"不是此连接的成员")
        room=relay.room(pair.room)
        if body.get("epoch")!=pair.epoch or room["epoch"]!=pair.epoch or pair.revoked:return {"closed":True}
        state={k:v for k,v in body.items() if k in ("active_path","switch_phase","direct_rtt_ms","relay_rtt_ms") and type(v) in (str,int,float) and len(str(v))<=64}
        pair.reports[user["name"]]={**state,"time":time.time()}
        pair.touched=time.monotonic()
        return {"closed":False}

    @app.delete('/api/rooms/{room}/streams/{epoch}/{sid}')
    async def disconnect_stream(room:str,epoch:int,sid:str,user=Depends(authenticate)):
        manager(room,user)
        pair=relay.pairs.get(sid)
        if not pair or pair.room!=room or pair.channel!="data" or pair.epoch!=epoch or relay.room(room)["epoch"]!=epoch:
            raise HTTPException(409,"流已结束或代次已变化")
        pair.revoked=True
        for ws in list(pair.ends.values()):
            try:await ws.close(code=1000)
            except RuntimeError:pass
        with store.connect() as c:audit(c,user["name"],"disconnect_stream",room,{"sid":sid,"epoch":epoch})
        return {"ok":True}

    @app.get('/api/connections/{sid}/datagrams')
    async def udp_grant(sid:str,user=Depends(authenticate)):
        pair=relay.pairs.get(sid)
        if not pair or pair.channel!="network" or not getattr(relay,"datagrams",None):
            raise HTTPException(404,"UDP 服务不可用")
        participant(pair.room,user)
        room=relay.room(pair.room)
        if room["epoch"]!=pair.epoch or room["host"]!=pair.host:
            raise HTTPException(409,"Host 已变更")
        if user["name"] not in (pair.host,pair.player):
            raise HTTPException(403,"没有此连接的权限")
        return relay.datagrams.grant(sid,0 if user["name"]==pair.host else 1)

    @app.get('/api/rooms/{room}/diagnostics')
    async def connection_diagnostics(room:str,user=Depends(authenticate)):
        with store.connect() as c:
            r=c.execute('SELECT owner,epoch,host,expires,state FROM rooms WHERE id=?',(room,)).fetchone()
            authority=room_role(c,room,user,r)
        if not authority:raise HTTPException(403,'请先加入此共享房间')
        can_manage=authority in ('server','owner','admin')
        # Server can observe relay attachments, not whether clients use P2P.
        return {'room':room,'host':r['host'],'epoch':r['epoch'],'state':r['state'],'can_manage':can_manage,
                'streams':[{'id':p.sid,'player':p.player,'channel':p.channel,'mode':p.mode,
                            'reports':{actor:state for actor,state in p.reports.items() if time.time()-state['time']<15},'closed':p.revoked,'host_attached':'host' in p.ends,'player_attached':'player' in p.ends,
                            'path':'服务器仅观测中继承载；P2P 状态见客户端'}
                           for p in relay.pairs.values() if p.room==room and p.epoch==r['epoch']
                           and (can_manage or user['name'] in (p.host,p.player))]}

    @app.post("/api/rooms")
    def create(body:RoomInput=RoomInput(),user=Depends(authenticate)):
        disk=shutil.disk_usage(store.root)
        if disk.free/disk.total < .1:
            raise HTTPException(507,"磁盘剩余空间低于10%")
        room=store.create(user['name'])
        with store.connect() as c:
            c.execute('INSERT INTO room_settings(room,name,environment,world,mode,instance_name) VALUES (?,?,?,?,?,?)',(room,body.name,body.environment,body.world,'AUTO',body.instance_name.strip()))
            c.execute('INSERT INTO members VALUES (?,?)',(room,user['name']))
            audit(c,user['name'],'create_room',room,body.model_dump())
        return {"id":room}

    @app.patch('/api/rooms/{room}')
    def edit_room(room:str,body:dict,user=Depends(authenticate)):
        manager(room,user)
        if set(body)-{'name','environment','world','mode','owner','instance_name'}:raise ValueError('未知房间属性')
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM rooms WHERE id=?',(room,)).fetchone()
            if not r:raise HTTPException(404,'房间不存在')
            if room_role(c,room,user,r) not in ('server','owner','admin'):raise HTTPException(403,'实例管理权限已变化')
            if r['token'] and r['expires']>time.time():raise Conflict('请先正常保存并结束托管')
            settings=c.execute('SELECT * FROM room_settings WHERE room=?',(room,)).fetchone()
            if not settings:c.execute('INSERT INTO room_settings(room,name) VALUES (?,?)',(room,room))
            for key,value in body.items():
                if not isinstance(value,str) or (not value and key!='instance_name') or len(value)>200:raise ValueError('房间属性无效')
                if key=='mode' and value not in ('AUTO','RELAY','DIRECT'):raise ValueError('未知连接策略')
                if key=='owner':
                    if room_role(c,room,user,r) not in ('server','owner'):raise HTTPException(403,'需要房主或服务器管理权限')
                    if not user.get('panel_session') and user['role']!='root' and not c.execute('SELECT 1 FROM members WHERE room=? AND actor=?',(room,value)).fetchone():raise HTTPException(403,'只能转让给房间内成员')
                    if not c.execute('SELECT 1 FROM accounts WHERE name=?',(value,)).fetchone():raise ValueError('新所有者账号不存在')
                    c.execute('UPDATE rooms SET owner=? WHERE id=?',(value,room))
                    c.execute('DELETE FROM managers WHERE room=? AND actor=?',(room,value))
                    if not c.execute('SELECT 1 FROM members WHERE room=? AND actor=?',(room,r['owner'])).fetchone():
                        c.execute('INSERT INTO members VALUES (?,?)',(room,r['owner']))
                    if not c.execute('SELECT 1 FROM members WHERE room=? AND actor=?',(room,value)).fetchone():
                        c.execute('INSERT INTO members VALUES (?,?)',(room,value))
                else:c.execute(f'UPDATE room_settings SET {key}=? WHERE room=?',(value,room))
            audit(c,user['name'],'edit_room',room,body)
        return {'ok':True}

    @app.delete('/api/rooms/{room}')
    def delete_room(room:str,user=Depends(authenticate)):
        if user['role'] not in ('root','admin'):
            raise HTTPException(403,'只有服务器管理员或 root 可以将共享世界放入待删除区')
        now=time.time()
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM rooms WHERE id=?',(room,)).fetchone()
            if not r:raise HTTPException(404,'房间不存在')
            if r['token'] and r['expires']>time.time():raise Conflict('房间正在托管，需先正常保存退出')
            if c.execute('SELECT 1 FROM launch_reservations WHERE room=? AND expires>?',(room,now)).fetchone():raise Conflict('有人正在确认启动，请稍后重试')
            if c.execute('SELECT 1 FROM recovery_uploads WHERE room=? AND expires>?',(room,now)).fetchone():raise Conflict('房间正在提交恢复候选，请稍后重试')
            if r['preremove_until']:
                return {'ok':True,'preremove_until':r['preremove_until']}
            until=now+12*60*60
            c.execute('UPDATE rooms SET state=\'preremove\',preremove_at=?,preremove_by=?,preremove_until=? WHERE id=?',(now,user['name'],until,room))
            audit(c,user['name'],'room_preremove',room,{'head':r['head'],'state':r['state'],'epoch':r['epoch'],'until':until})
        return {'ok':True,'preremove_until':until}

    @app.post('/api/rooms/{room}/restore-preremove')
    def restore_preremove(room:str,user=Depends(authenticate)):
        if user['role'] not in ('root','admin'):
            raise HTTPException(403,'只有服务器管理员或 root 可以恢复共享世界')
        now=time.time()
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM rooms WHERE id=?',(room,)).fetchone()
            if not r:raise HTTPException(404,'房间不存在')
            if not r['preremove_until']:return {'ok':True,'restored':False}
            if r['preremove_until']<=now:raise Conflict('待删除期限已结束，请使用立即彻底删除')
            if r['token'] and r['expires']>now:raise Conflict('房间存在活动 Host，无法恢复修改')
            restored_state='recovery_required' if r['host'] and r['expires']<=now else 'idle'
            c.execute("UPDATE rooms SET state=?,preremove_at=NULL,preremove_by=NULL,preremove_until=NULL WHERE id=?",(restored_state,room))
            audit(c,user['name'],'room_preremove_restore',room,{'previous_until':r['preremove_until']})
        return {'ok':True,'restored':True}

    @app.post('/api/rooms/{room}/purge')
    def purge_room(room:str,user=Depends(authenticate)):
        if user['role'] not in ('root','admin'):
            raise HTTPException(403,'只有服务器管理员或 root 可以彻底删除共享世界')
        from .maintenance import _delete_room_rows,collect
        now=time.time()
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM rooms WHERE id=?',(room,)).fetchone()
            if not r:raise HTTPException(404,'房间不存在')
            if not r['preremove_until']:raise Conflict('请先将共享世界移入待删除区')
            if r['token'] and r['expires']>now:raise Conflict('房间正在托管，禁止彻底删除')
            if c.execute('SELECT 1 FROM launch_reservations WHERE room=? AND expires>?',(room,now)).fetchone():raise Conflict('仍有启动确认占用此房间')
            if c.execute('SELECT 1 FROM recovery_uploads WHERE room=? AND expires>?',(room,now)).fetchone():raise Conflict('恢复候选仍在上传，禁止彻底删除')
            audit(c,user['name'],'room_purge',room,{'head':r['head'],'epoch':r['epoch'],'preremove_until':r['preremove_until']})
            _delete_room_rows(c,room)
        reclaimed=collect(store,grace=0,batch=100000)
        return {'ok':True,'blocks':reclaimed['deleted'],'bytes_freed':reclaimed['bytes_freed'],
                'gc_skipped':reclaimed['skipped']}

    @app.post('/api/rooms/{room}/join')
    def join_room(room:str,user=Depends(authenticate)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            current=c.execute('SELECT preremove_until FROM rooms WHERE id=?',(room,)).fetchone()
            if not current:raise HTTPException(404,'房间不存在')
            if current['preremove_until']:raise HTTPException(410,'此房间正在等待删除，不能加入')
            if not c.execute('SELECT 1 FROM members WHERE room=? AND actor=?',(room,user['name'])).fetchone():
                c.execute('INSERT INTO members VALUES (?,?)',(room,user['name']))
        return {'ok':True}

    @app.get('/api/rooms/{room}/members')
    def room_members(room:str,user=Depends(authenticate)):
        with store.connect() as c:
            row=c.execute("SELECT owner FROM rooms WHERE id=?",(room,)).fetchone()
            role=room_role(c,room,user,row)
            if not role:
                raise HTTPException(403,"请先加入此共享房间")
            people=c.execute("""SELECT m.actor, CASE WHEN a.actor IS NULL THEN 'member' ELSE 'admin' END AS role,
                p.nickname,p.avatar,u.role AS server_role FROM members m LEFT JOIN managers a ON a.room=m.room AND a.actor=m.actor
                LEFT JOIN accounts u ON u.name=m.actor LEFT JOIN personal_profiles p ON p.actor=m.actor
                WHERE m.room=? ORDER BY m.actor""",(room,)).fetchall()
            result={person["actor"]:dict(person) for person in people}
            owner=row["owner"]
            if owner not in result:
                profile=c.execute("""SELECT p.nickname,p.avatar,a.role AS server_role FROM accounts a
                    LEFT JOIN personal_profiles p ON p.actor=a.name WHERE a.name=?""",(owner,)).fetchone()
                result[owner]={"actor":owner, **(dict(profile) if profile else {})}
            result[owner]["role"]="owner"
            for person in result.values():
                person["avatar"]=personal.avatar_for_role(person.pop("server_role",None),person.get("avatar"))
            return list(result.values())

    @app.post('/api/rooms/{room}/members')
    def set_member(room:str,body:MemberInput,user=Depends(authenticate)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM rooms WHERE id=?',(room,)).fetchone()
            if not r:raise HTTPException(404,'房间不存在')
            if r['preremove_until']:raise HTTPException(410,'此房间正在等待删除，不能修改成员')
            role=room_role(c,room,user,r)
            if body.role not in ('member','admin','remove'):
                raise ValueError('无效的实例权限')
            if body.username==r['owner']:
                raise HTTPException(403,'房主不能退出或被移出，请先转让房间')
            target=c.execute('SELECT 1 FROM members WHERE room=? AND actor=?',(room,body.username)).fetchone()
            target_admin=c.execute('SELECT 1 FROM managers WHERE room=? AND actor=?',(room,body.username)).fetchone()
            permitted=role in ('server','owner') or body.role=='remove' and target and (
                user['name']==body.username or role=='admin' and not target_admin
            )
            if not permitted:
                raise HTTPException(403,'无权修改该成员')
            if r['host']==body.username and r['expires']>time.time():
                raise Conflict('请先结束该成员的托管')
            if not c.execute('SELECT 1 FROM accounts WHERE name=?',(body.username,)).fetchone():
                raise ValueError('账号不存在')
            c.execute('DELETE FROM managers WHERE room=? AND actor=?',(room,body.username))
            c.execute('DELETE FROM members WHERE room=? AND actor=?',(room,body.username))
            if body.role!='remove':
                c.execute('INSERT INTO members VALUES (?,?)',(room,body.username))
            if body.role=='admin':
                c.execute('INSERT INTO managers VALUES (?,?)',(room,body.username))
            audit(c,user['name'],'member_role',room,body.model_dump())
        return {'ok':True}

    presence=Presence()
    @app.post('/api/rooms/{room}/presence')
    def room_presence(room:str,body:dict,user=Depends(participant)):
        device=body.get('device','');active=body.get('active',True)
        if not isinstance(device,str) or not re.fullmatch('[a-f0-9]{32}',device) or type(active)!=bool:raise HTTPException(400,'Invalid presence heartbeat')
        return {'online':presence.heartbeat(user['name'],device,room,active),'ttl':presence.ttl}

    @app.post("/api/rooms/{room}/launch-reservation")
    def reserve_launch(room:str,user=Depends(participant)):
        with store.connect() as c:
            r=c.execute('SELECT state,host,epoch,expires FROM rooms WHERE id=?',(room,)).fetchone()
            if r and r['state']=='preparing' and r['host'] and r['host']!=user['name'] and r['expires']>time.time():
                return dict(wait=True,host=r['host'],epoch=r['epoch'])
        try:
            return store.reserve_launch(room,user["name"])
        except KeyError:
            raise HTTPException(404, "房间不存在")

    @app.post("/api/rooms/{room}/launch-reservation/release")
    def release_launch(room:str,body:LaunchReservation,user=Depends(authenticate)):
        store.release_launch(room,user["name"],body.reservation)
        return {"ok":True}

    @app.post("/api/rooms/{room}/claim")
    def claim(room:str,body:Claim,x_application:str=Header(default="",alias="X-Aetherloom-Version"),authorization:str=Header(default=""),user=Depends(participant)):
        def authorize(connection):
            if x_application!=__version__ and continuum.rules(connection,room)['revision']:
                raise Conflict("当前客户端版本不支持房间统一预设，请更新")
            hashed=hashlib.sha256(authorization.removeprefix("Bearer ").encode()).hexdigest()
            now=time.time()
            if not connection.execute("SELECT 1 FROM sessions WHERE token=? AND actor=? AND expires>?",
                                      (hashed,user["name"],now)).fetchone():
                notice=revoked_ban(connection,hashed,now)
                raise HTTPException(401,ban_detail(notice) if notice else "请先登录 Aetherloom")
        try:
            return store.claim(room,user["name"],body.confirm_recovery,body.reservation,authorize=authorize)
        except KeyError:
            raise HTTPException(404,"实例不存在")

    @app.post("/api/rooms/{room}/renew")
    def renew(room:str,body:Lease,user=Depends(host_write)):
        store.renew(room,user["name"],body.token,body.epoch,until=user.get("drain_until"))
        return {"ok":True, **({"ban":user["ban"]} if user.get("ban") else {})}

    @app.post('/api/rooms/{room}/cancel')
    def cancel_unloaded(room:str,body:Lease,user=Depends(host_write)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            r=store._lease(c,room,user['name'],body.token,body.epoch)
            if r['state']!='preparing':raise Conflict('已就绪的世界必须正常保存上传后结束')
            c.execute("UPDATE rooms SET token=NULL,host=NULL,expires=0,state='idle' WHERE id=?",(room,))
            audit(c,user['name'],'cancel_preparing',room)
        return {'ok':True}

    @app.post('/api/rooms/{room}/uploading')
    def begin_upload(room:str,body:Lease,user=Depends(host_write)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            store._lease(c,room,user['name'],body.token,body.epoch)
            timeline.finish(c,room,body.epoch,time.time())
            c.execute("UPDATE rooms SET state='uploading' WHERE id=?",(room,))
        return {'ok':True}

    @app.post("/api/rooms/{room}/commit")
    def commit(room:str,body:Commit,user=Depends(host_write)):
        return {"version":store.commit(room,user["name"],body.token,body.epoch,body.parent,body.manifest)}

    def recovery_permission(c,room,actor,ticket):
        current=c.execute('SELECT preremove_until FROM rooms WHERE id=?',(room,)).fetchone()
        if not current or current['preremove_until']:
            raise HTTPException(410,'此房间正在等待删除，不能提交恢复候选')
        token=hashlib.sha256(ticket.encode()).hexdigest()
        if not c.execute('SELECT 1 FROM recovery_uploads WHERE id=? AND room=? AND actor=? AND expires>?',(token,room,actor,time.time())).fetchone():
            raise HTTPException(403,'恢复上传凭据已失效')

    @app.post('/api/rooms/{room}/recoveries/start')
    def recovery_start(room:str,user=Depends(participant)):
        ticket=secrets.token_urlsafe(32)
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            current=c.execute('SELECT preremove_until FROM rooms WHERE id=?',(room,)).fetchone()
            if not current:raise HTTPException(404,'房间不存在')
            if current['preremove_until']:raise HTTPException(410,'此房间正在等待删除，不能提交恢复候选')
            c.execute('DELETE FROM recovery_uploads WHERE expires<? OR (room=? AND actor=?)',(time.time(),room,user['name']))
            c.execute('INSERT INTO recovery_uploads VALUES (?,?,?,?)',(hashlib.sha256(ticket.encode()).hexdigest(),room,user['name'],time.time()+3600))
        return {'ticket':ticket}

    @app.post('/api/rooms/{room}/recoveries')
    def recovery_submit(room:str,body:dict,user=Depends(participant)):
        with store.connect() as c:recovery_permission(c,room,user['name'],body['ticket'])
        candidate=store.candidate(room,user['name'],body.get('parent'),body['manifest'])
        with store.connect() as c:
            c.execute('DELETE FROM recovery_uploads WHERE id=?',(hashlib.sha256(body['ticket'].encode()).hexdigest(),))
            audit(c,user['name'],'recovery_candidate',room,{'candidate':candidate,'parent':body.get('parent')})
        return {'candidate':candidate}

    @app.get('/api/rooms/{room}/recoveries')
    def recoveries(room:str,user=Depends(authenticate)):
        with store.connect() as c:
            continuum.require_save(c,room,user)
            return [dict(r) for r in c.execute('SELECT id,parent,actor FROM versions WHERE room=? AND candidate=1',(room,)).fetchall()]

    @app.post('/api/rooms/{room}/recoveries/{candidate}/approve')
    def approve_recovery(room:str,candidate:str,body:dict,user=Depends(authenticate)):
        manager(room,user)
        with store.connect() as c:
            continuum.require_save(c,room,user)
            source=c.execute('SELECT candidate FROM versions WHERE id=? AND room=?',(candidate,room)).fetchone()
            if not source or source['candidate']!=1:raise HTTPException(404,'候选不存在')
        version=store.restore(room,user['name'],candidate,body.get('expected_head'),root=user['role']=='root',protected=True)
        with store.connect() as c:audit(c,user['name'],'approve_recovery',room,{'candidate':candidate,'version':version})
        return {'version':version}

    # Uploads are lease-scoped; a regular login cannot fill arbitrary worlds.
    @app.put("/api/rooms/{room}/blobs/{digest}")
    async def put_blob(room:str,digest:str,request:Request,
                       x_lease:str=Header(default=''),x_epoch:int=Header(default=0),x_recovery:str=Header(default=''),user=Depends(host_write)):
        if not re.fullmatch("[0-9a-f]{64}",digest):
            raise HTTPException(400,"非法哈希")
        def verify_upload():
            with store.connect() as c:
                if x_recovery:recovery_permission(c,room,user['name'],x_recovery)
                else:store._lease(c,room,user["name"],x_lease,x_epoch)
        def persist_upload(data):
            if hashlib.sha256(data).hexdigest()!=digest:
                raise HTTPException(400,"SHA256校验失败")
            disk=shutil.disk_usage(store.root)
            if disk.free/disk.total < .1 or disk.free < len(data)*2:
                raise HTTPException(507,"存储空间不足")
            store.put_blob(data)
        async with upload_slots:
            await asyncio.to_thread(verify_upload)
            data=bytearray()
            async for chunk in request.stream():
                data.extend(chunk)
                if len(data)>4*1024*1024:
                    raise HTTPException(413,"数据块超过4MiB")
            await asyncio.to_thread(persist_upload,data)
        return {"ok":True}

    @app.get("/api/rooms/{room}/head")
    def head(room:str,user=Depends(participant)):
        with store.connect() as c:
            r=c.execute("SELECT v.id,v.manifest FROM rooms r LEFT JOIN versions v ON v.id=r.head WHERE r.id=?",(room,)).fetchone()
        if not r:
            raise HTTPException(404,"实例不存在")
        return {"version":r["id"],"manifest":json.loads(r["manifest"]) if r["manifest"] else {}}

    @app.post('/api/rooms/{room}/missing')
    def missing(room:str,body:dict,user=Depends(host_write)):
        with store.connect() as c:
            if body.get('recovery'):
                if user.get('ban'):
                    raise HTTPException(401,user['ban'])
                recovery_permission(c,room,user['name'],body['recovery'])
            else:
                lease=Lease(**body['lease'])
                store._lease(c,room,user['name'],lease.token,lease.epoch)
        hashes=body.get('hashes',[])
        if len(hashes)>4096 or any(not isinstance(h,str) or not re.fullmatch('[0-9a-f]{64}',h) for h in hashes):raise ValueError('非法数据块清单')
        return {'missing':[h for h in hashes if not (store.root/'blobs'/h[:2]/h).is_file()]}

    @app.get('/api/rooms/{room}/blobs/{digest}')
    def download_blob(room:str,digest:str,user=Depends(participant)):
        if not re.fullmatch('[0-9a-f]{64}',digest):raise HTTPException(400,'非法哈希')
        with store.connect() as c:
            row=c.execute('SELECT v.manifest FROM rooms r JOIN versions v ON v.id=r.head WHERE r.id=?',(room,)).fetchone()
        if not row or not any(piece[2]==digest for entry in json.loads(row['manifest']).values() for piece in entry['pieces']):raise HTTPException(404,'该房间没有此数据块')
        path=store.root/'blobs'/digest[:2]/digest
        if not path.is_file():raise HTTPException(409,'云端缺少数据块，禁止开服')
        return FileResponse(path,media_type='application/octet-stream')

    return app

def add_user(store,name,password,role,created_by=None,directory_access=None):
    if role not in ('root','admin','player'):raise ValueError('未知权限组')
    valid_name(name,root=role=="root")
    salt,digest=password_hash(password,root=role=="root")
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        if created_by:
            creator=current_actor(c,{"name":created_by})
            if creator["role"] not in ("root","admin") or (role=="admin" and creator["role"]!="root"):
                raise HTTPException(403,"无权创建该角色")
        if role=="root" and c.execute("SELECT 1 FROM accounts WHERE role='root'").fetchone():
            raise ValueError("root已存在")
        insert_account(c,name,salt,digest,role,created_by,directory_access)

def main():
    import getpass
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["init-root","create-user","reset-root"])
    p.add_argument("--data",default=os.environ.get("AETHERLOOM_DATA","./data"))
    p.add_argument("--username",default="root")
    p.add_argument("--role",choices=["admin","player"],default="player")
    a=p.parse_args()
    password=getpass.getpass("Password (6+ characters): ")
    if password!=getpass.getpass("Confirm password: "):
        p.error("Passwords differ")
    app=create_app(a.data)
    if a.action=='reset-root':
        salt,digest=password_hash(password,root=True)
        with app.state.store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute("SELECT name FROM accounts WHERE role='root'").fetchone()
            if not row:p.error('root does not exist')
            c.execute('UPDATE accounts SET salt=?,digest=? WHERE name=?',(salt,digest,row['name']))
            c.execute('DELETE FROM sessions WHERE actor=?',(row['name'],))
            audit(c,'local-root-recovery','reset_root',row['name'])
        print('Root password changed; previous sessions revoked')
    else:
        add_user(app.state.store,a.username,password,"root" if a.action=="init-root" else a.role)
        print("Account created")

if __name__=="__main__":
    main()

