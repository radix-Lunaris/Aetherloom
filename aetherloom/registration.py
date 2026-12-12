"""Invitation-only signup and separately delegated panel access."""
import secrets
import string
import threading
import time
from typing import Literal

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from .management import audit, current_actor, insert_account, password_hash, valid_name
from .personal import AVATARS

ALPHABET = string.ascii_letters + string.digits
ACTIVE = "remaining>0 AND (expires_at IS NULL OR expires_at>?)"


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Signup(StrictBody):
    username: str
    password: str
    confirmation: str
    avatar: str = "initial"
    code: str


class Issue(StrictBody):
    uses: int = Field(ge=1, le=999)
    minutes: int | None = Field(default=None, ge=1, le=36500 * 1440)
    note: str = Field(default="", max_length=240)
    directory_access: Literal["hidden", "basic", "detailed"] = "basic"


class Grant(StrictBody):
    mode: Literal["hidden", "view_all", "view_selected", "manage", "limited"]
    quota: int = Field(default=0, ge=0, le=2147483647)
    selected: list[str] = Field(default_factory=list)


def install_tables(store):
    with store.connect() as c:
        c.executescript("""
CREATE TABLE IF NOT EXISTS registration_codes(
 id VARCHAR(32) PRIMARY KEY, code VARCHAR(10) NOT NULL UNIQUE, creator VARCHAR(191) NOT NULL,
 remaining INTEGER NOT NULL, expires_at BIGINT, note VARCHAR(240) NOT NULL,
 directory_access VARCHAR(16) NOT NULL, created_at BIGINT NOT NULL);
CREATE TABLE IF NOT EXISTS registration_grants(
 actor VARCHAR(191) PRIMARY KEY, mode VARCHAR(20) NOT NULL, quota INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS registration_visible(
 actor VARCHAR(191) NOT NULL, code_id VARCHAR(32) NOT NULL, PRIMARY KEY(actor,code_id));
""")


def remove_code(c, code_id):
    c.execute("DELETE FROM registration_visible WHERE code_id=?", (code_id,))
    c.execute("DELETE FROM registration_codes WHERE id=?", (code_id,))


def prune(c, now):
    expired = c.execute("SELECT id FROM registration_codes WHERE NOT ("+ACTIVE+")", (now,)).fetchall()
    for row in expired:
        remove_code(c, row["id"])
    c.execute("""DELETE FROM registration_grants WHERE mode='limited' AND quota=0
                 AND NOT EXISTS (SELECT 1 FROM registration_codes WHERE creator=registration_grants.actor)""")


def permission(c, user, now):
    if user["role"] == "root":
        return {"mode":"manage", "quota":0}
    row = c.execute("SELECT mode,quota FROM registration_grants WHERE actor=?", (user["name"],)).fetchone()
    if row and row["mode"] == "limited" and not row["quota"]:
        if not c.execute("SELECT 1 FROM registration_codes WHERE creator=? AND "+ACTIVE,
                         (user["name"], now)).fetchone():
            row = None
    return dict(row) if row else {"mode":"hidden", "quota":0}


def new_code():
    while True:
        code = "".join(secrets.choice(ALPHABET) for _ in range(10))
        if not code.isalpha() and not code.isdigit():
            return code


def signup(store, body):
    valid_name(body.username)
    if body.password != body.confirmation:
        raise ValueError("两次密码输入不一致")
    if body.avatar not in AVATARS:
        raise ValueError("请选择有效头像")
    invalid = "授权码无效、已过期或次数已用尽"
    if len(body.code) != 10 or not body.code.isascii() or not body.code.isalnum():
        raise ValueError(invalid)
    # Hash outside the shared write lock, then recheck validity under the lock.
    with store.connect() as c:
        if not c.execute("SELECT 1 FROM registration_codes WHERE code=? AND "+ACTIVE,
                         (body.code, time.time())).fetchone():
            raise ValueError(invalid)
    salt, digest = password_hash(body.password)
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        now = time.time()
        row = c.execute("SELECT * FROM registration_codes WHERE code=? AND "+ACTIVE,
                        (body.code, now)).fetchone()
        if not row or not secrets.compare_digest(body.code, row["code"]):
            raise ValueError(invalid)
        insert_account(c, body.username, salt, digest, "player", row["creator"],
                       row["directory_access"], invited=True)
        c.execute("INSERT INTO personal_profiles VALUES (?,?,?,?)", (body.username, "", "", body.avatar))
        c.execute("UPDATE registration_codes SET remaining=remaining-1 WHERE id=?", (row["id"],))
        prune(c, now)
        audit(c, body.username, "signup", row["id"])
    return {"ok":True, "username":body.username}


def install(app, store, authenticate, client_ip):
    install_tables(store)
    attempts = {}
    lock = threading.Lock()

    @app.post("/api/register", status_code=201)
    def register(body: Signup, request: Request):
        address = client_ip(request) or (request.client.host if request.client else "unknown")
        with lock:
            now = time.monotonic()
            for key in [key for key, (start, _) in attempts.items() if now-start >= 60]:
                del attempts[key]
            start, count = attempts.get(address, (now, 0))
            if count >= 20 or len(attempts) >= 10000:
                raise HTTPException(429, "注册尝试过多，请一分钟后重试")
            attempts[address] = start, count+1
        result = signup(store, body)
        with lock:
            attempts.pop(address, None)
        return result

    def panel(user=Depends(authenticate)):
        if not user.get("panel_session"):
            raise HTTPException(404)
        return user

    def require_root(c, user, name):
        if current_actor(c,user)["role"] != "root":
            raise HTTPException(403, "仅 Root 可分配授权码权限")
        target = c.execute("SELECT name,role FROM accounts WHERE name=?", (name,)).fetchone()
        if not target or target["role"] == "root":
            raise HTTPException(404)
        return dict(target)

    @app.get("/api/panel/invites")
    def listing(user=Depends(panel)):
        with store.connect() as c:
            user = current_actor(c, user)
            now = time.time()
            grant = permission(c, user, now)
            mode = grant["mode"]
            if mode == "hidden":
                raise HTTPException(404)
            # Return public metadata for each active code. Only reveal the secret and
            # actionable id to its authorized viewers, even on a direct API request.
            args = []
            allowed = "1"
            if mode == "limited":
                allowed = "creator=?"
                args.append(user["name"])
            elif mode == "view_selected":
                allowed = "id IN (SELECT code_id FROM registration_visible WHERE actor=?)"
                args.append(user["name"])
            query = ("SELECT id, CASE WHEN "+allowed+" THEN code END AS code, "
                     "creator,remaining,expires_at,note,directory_access FROM registration_codes WHERE "
                     +ACTIVE+" ORDER BY created_at DESC,id")
            items = []
            for row in c.execute(query, (*args, now)).fetchall():
                item = dict(row)
                if item["code"] is None:
                    del item["id"], item["code"]
                    item["redacted"] = True
                items.append(item)
            return {**grant, "can_issue_permanent":user["role"] == "root",
                    "items":items, "server_time":now}

    @app.post("/api/panel/invites", status_code=201)
    def issue(body: Issue, user=Depends(panel)):
        with store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            now = time.time()
            prune(c, now)
            user = current_actor(c, user)
            grant = permission(c, user, now)
            if body.minutes is None and user["role"] != "root":
                raise HTTPException(403, "仅 Root 可创建永久授权码")
            if grant["mode"] == "limited" and grant["quota"] > 0:
                c.execute("UPDATE registration_grants SET quota=quota-1 WHERE actor=?", (user["name"],))
            elif grant["mode"] != "manage":
                raise HTTPException(403, "没有创建授权码的权限")
            code = new_code()
            while c.execute("SELECT 1 FROM registration_codes WHERE code=?", (code,)).fetchone():
                code = new_code()
            code_id = secrets.token_hex(16)
            expires = int(now)+body.minutes*60 if body.minutes else None
            c.execute("INSERT INTO registration_codes VALUES (?,?,?,?,?,?,?,?)",
                      (code_id,code,user["name"],body.uses,expires,body.note.strip(),body.directory_access,int(now)))
            audit(c, user["name"], "issue_invite", code_id, {"uses":body.uses,"expires":expires})
            return {"id":code_id, "code":code}

    @app.delete("/api/panel/invites/{code_id}")
    def delete(code_id: str, user=Depends(panel)):
        with store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            now = time.time()
            user = current_actor(c, user)
            grant = permission(c, user, now)
            row = c.execute("SELECT creator FROM registration_codes WHERE id=? AND "+ACTIVE,
                            (code_id,now)).fetchone()
            if not row or not (grant["mode"] == "manage" or
                               grant["mode"] == "limited" and row["creator"] == user["name"]):
                raise HTTPException(404)
            remove_code(c, code_id)
            prune(c, now)
            audit(c, user["name"], "delete_invite", code_id)
            return {"ok":True}

    @app.get("/api/panel/invite-grants/{name}")
    def read_grant(name: str, user=Depends(panel)):
        with store.connect() as c:
            target = require_root(c,user,name)
            now = time.time()
            rows = c.execute("""SELECT code_id FROM registration_visible v JOIN registration_codes r
                                ON r.id=v.code_id WHERE v.actor=? AND """+ACTIVE, (name,now)).fetchall()
            return {**permission(c,target,now), "selected":[r["code_id"] for r in rows]}

    @app.put("/api/panel/invite-grants/{name}")
    def grant_access(name: str, body: Grant, user=Depends(panel)):
        with store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            target = require_root(c,user,name)
            name = target["name"]
            now = time.time()
            prune(c, now)
            if (body.mode=="limited") != (body.quota>0) or (body.selected and body.mode!="view_selected"):
                raise ValueError("授权码权限配置无效")
            selected = set(body.selected)
            if selected:
                active = {row["id"] for row in c.execute("SELECT id FROM registration_codes WHERE "+ACTIVE,(now,)).fetchall()}
                if not selected <= active:
                    raise ValueError("授权码已失效，请刷新后重试")
            c.execute("DELETE FROM registration_visible WHERE actor=?", (name,))
            c.execute("DELETE FROM registration_grants WHERE actor=?", (name,))
            if body.mode != "hidden":
                c.execute("INSERT INTO registration_grants VALUES (?,?,?)", (name,body.mode,body.quota))
            for code_id in selected:
                c.execute("INSERT INTO registration_visible VALUES (?,?)", (name,code_id))
            audit(c,user["name"],"invite_grant",name,{"mode":body.mode,"quota":body.quota,"count":len(selected)})
            return {"ok":True}
