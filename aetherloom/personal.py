"""Personal profiles and one-time desktop-to-panel handoff."""
import hashlib
import re
import secrets
import time

from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel, Field
from .management import (
    ACCOUNT_ENABLED, account_directory_level, audit, consume_changes, current_actor,
    password_hash, password_matches, remaining_changes,
)

# Keep the six original wire keys so replacing art never consumes a profile edit.
# "initial" is accepted from older clients but no longer offered by the chooser.
AVATARS = ("initial", "grass", "bee", "fox", "slime", "ore", "sheep", "pumpkin", "raccoon",
           "island", "pickaxe", "portal", "lamp", "pagoda", "book", "redstone", "cabin")


def avatar_for_role(role, avatar):
    if role == "root":
        return avatar if avatar in AVATARS[1:] else "root"
    return avatar if avatar in AVATARS[1:] else "island"


class Profile(BaseModel):
    nickname: str = Field(max_length=32)
    email: str = Field(max_length=254)
    avatar: str


class PasswordChange(BaseModel):
    current_password: str
    password: str


class Exchange(BaseModel):
    ticket: str = Field(min_length=32, max_length=128)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def install_tables(store):
    with store.connect() as c:
        c.executescript("""
CREATE TABLE IF NOT EXISTS personal_profiles(actor TEXT PRIMARY KEY, nickname TEXT, email TEXT, avatar TEXT);
CREATE TABLE IF NOT EXISTS panel_handoffs(ticket TEXT PRIMARY KEY, source TEXT, expires REAL);
""")


def personal(store, user):
    with store.connect() as c:
        row = c.execute("SELECT nickname,email,avatar FROM personal_profiles WHERE actor=?", (user["name"],)).fetchone()
        directory_access=account_directory_level(c,user)
        remaining=remaining_changes(c,user)
    profile = dict(row) if row else dict(nickname="", email="")
    profile["avatar"] = avatar_for_role(user["role"], profile.get("avatar"))
    return {"name":user["name"],"role":user["role"],"directory_access":directory_access,
            "changes_remaining":remaining,**profile}


def install(app, store, authenticated, panel):
    from .panel_settings import agent

    def duration():
        return agent("read")["current"].get("session_seconds", 300)

    @app.put("/api/me/profile")
    def profile(body: Profile, user=Depends(authenticated)):
        name, email = body.nickname.strip(), body.email.strip()
        if any(ord(char)<32 for char in name):
            raise ValueError("昵称或头像无效")
        if email and (not re.fullmatch(r"[^\s@<>]+@[^\s@<>.]+(?:\.[^\s@<>.]+)+", email) or ".." in email):
            raise ValueError("请输入有效的邮箱地址")
        with store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            user=current_actor(c,user)
            allowed=(*AVATARS[1:],"root") if user["role"]=="root" else AVATARS
            if body.avatar not in allowed:
                raise ValueError("昵称或头像无效")
            avatar=avatar_for_role(user["role"],body.avatar)
            before=c.execute("SELECT nickname,avatar FROM personal_profiles WHERE actor=?",(user["name"],)).fetchone()
            old_nickname=(before["nickname"] or "") if before else ""
            old_avatar=avatar_for_role(user["role"],before["avatar"] if before else None)
            kinds=tuple(kind for kind,changed in (("name",name!=old_nickname),("avatar",avatar!=old_avatar)) if changed)
            consume_changes(c,user,*kinds)
            c.execute("DELETE FROM personal_profiles WHERE actor=?", (user["name"],))
            c.execute("INSERT INTO personal_profiles VALUES (?,?,?,?)", (user["name"], name, email, avatar))
            audit(c, user["name"], "profile_updated", user["name"])
        return personal(store, user)

    @app.post("/api/me/password")
    def change_password(body: PasswordChange, user=Depends(authenticated)):
        with store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            user=current_actor(c,user)
            row=c.execute("SELECT salt,digest FROM accounts WHERE name=?",(user["name"],)).fetchone()
            if not password_matches(body.current_password,row):
                raise HTTPException(403,"当前密码不正确")
            if body.password==body.current_password:
                return {"ok":True,"changed":False}
            salt,hashed=password_hash(body.password,root=user["role"]=="root")
            consume_changes(c,user,"password")
            c.execute("UPDATE accounts SET salt=?,digest=? WHERE name=?", (salt, hashed, user["name"]))
            c.execute("DELETE FROM sessions WHERE actor=?", (user["name"],))
            audit(c,user["name"],"change_password",user["name"])
        return {"ok":True,"changed":True}

    if not panel:
        return

    @app.get("/api/panel/branding")
    def branding():
        return {"icp": agent("read")["current"]["icp"]}

    @app.post("/api/account-center")
    def handoff(authorization: str = Header(default=""), user=Depends(authenticated)):
        entry = agent("read")["current"]
        token = secrets.token_urlsafe(32)
        with store.connect() as c:
            c.execute("DELETE FROM panel_handoffs WHERE expires<=?", (time.time(),))
            c.execute("INSERT INTO panel_handoffs VALUES (?,?,?)", (digest(token), digest(authorization.removeprefix("Bearer ")), time.time()+30))
        return {"url": f"https://{entry['domain']}:{entry['port']}/{entry['path']}/#handoff={token}"}

    @app.post("/api/panel/exchange")
    def exchange(body: Exchange):
        ttl = duration()
        with store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            now = time.time()
            row = c.execute(f"""SELECT a.name,a.role FROM panel_handoffs h JOIN sessions s ON h.source=s.token
                JOIN accounts a ON a.name=s.actor LEFT JOIN account_settings p ON p.name=a.name
                LEFT JOIN account_bans b ON b.name=a.name
                WHERE h.ticket=? AND h.expires>? AND s.expires>? AND {ACCOUNT_ENABLED}""",
                            (digest(body.ticket),now,now,now)).fetchone()
            if not row:
                raise HTTPException(401, "免密入口已过期，请从客户端重新打开")
            c.execute("DELETE FROM panel_handoffs WHERE ticket=?", (digest(body.ticket),))
            token = "panel." + secrets.token_urlsafe(32)
            c.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token), row["name"], time.time()+ttl))
        return {"token": token, "username": row["name"], "role": row["role"], "expires_in": ttl}
