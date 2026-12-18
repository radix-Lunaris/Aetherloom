"""CraftLink-compatible account policy adapted for persistent world rooms.

Policy source: CraftLink gatekeeper.py, GPL-3.0, commit 8178a3df.
Software identity changes never modify Minecraft identities or world NBT.
"""
import datetime
import hashlib
import hmac
import os
import re
import json
import secrets
import time
from fastapi import HTTPException


# These predicates use account_settings as p and account_bans as b.
ACCOUNT_ENABLED = "(COALESCE(p.disabled,0)=0 OR b.expires<=?)"
MAX_BAN_MINUTES = 36_500 * 24 * 60
DIRECTORY_LEVELS = ("hidden", "basic", "detailed")


def account_directory_level(c, user):
    if user["role"] in ("root", "admin"):
        return "detailed"
    row=c.execute("SELECT access_level FROM account_directory_permissions WHERE name=?",(user["name"],)).fetchone()
    return row["access_level"] if row else "basic"


def set_directory_level(c, name, role, access):
    if role!="player" or access not in DIRECTORY_LEVELS:
        raise ValueError("只有玩家可设置账号目录可见范围")
    c.execute("DELETE FROM account_directory_permissions WHERE name=?",(name,))
    if access!="basic":
        c.execute("INSERT INTO account_directory_permissions VALUES (?,?)",(name,access))


def install(store):
    with store.connect() as c:
        c.executescript('''
CREATE TABLE IF NOT EXISTS account_settings(name TEXT PRIMARY KEY, disabled INTEGER DEFAULT 0,
 month TEXT, changes INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS account_directory_permissions(name TEXT PRIMARY KEY, access_level TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS account_change_budget(name TEXT PRIMARY KEY, month TEXT NOT NULL,
 name_changes INTEGER NOT NULL, password_changes INTEGER NOT NULL, avatar_changes INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS account_activity(name TEXT PRIMARY KEY, created_at BIGINT, created_by TEXT,
 login_count BIGINT NOT NULL DEFAULT 0, last_login BIGINT, last_ip TEXT);
CREATE TABLE IF NOT EXISTS ban_notices(token VARCHAR(64) PRIMARY KEY, actor VARCHAR(191) NOT NULL, until_at DOUBLE NOT NULL, ban_expires BIGINT, reason VARCHAR(240) NOT NULL);
CREATE TABLE IF NOT EXISTS ban_host_drains(room VARCHAR(191) PRIMARY KEY, actor VARCHAR(191) NOT NULL, epoch BIGINT NOT NULL, until_at DOUBLE NOT NULL);
CREATE TABLE IF NOT EXISTS account_bans(name TEXT PRIMARY KEY, expires BIGINT, reason VARCHAR(240) NOT NULL);
CREATE TABLE IF NOT EXISTS room_settings(room TEXT PRIMARY KEY, name TEXT, environment TEXT,
 world TEXT, mode TEXT DEFAULT 'AUTO', instance_name TEXT);
CREATE TABLE IF NOT EXISTS members(room TEXT, actor TEXT, PRIMARY KEY(room,actor));
CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY, actor TEXT, action TEXT, target TEXT, detail TEXT, created REAL);
CREATE TABLE IF NOT EXISTS recovery_uploads(id TEXT PRIMARY KEY, room TEXT, actor TEXT, expires REAL);
''')
        if os.environ.get("AETHERLOOM_MYSQL_HOST"):
            columns={row["Field"] for row in c.execute("SHOW COLUMNS FROM room_settings").fetchall()}
        else:
            columns={row["name"] for row in c.execute("PRAGMA table_info(room_settings)").fetchall()}
        if "instance_name" not in columns:
            c.execute("ALTER TABLE room_settings ADD COLUMN instance_name " +
                      ("VARCHAR(200)" if os.environ.get("AETHERLOOM_MYSQL_HOST") else "TEXT"))
    backfill_activity(store)


def backfill_activity(store):
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        missing=c.execute("""SELECT a.name FROM accounts a LEFT JOIN account_activity d
            ON d.name=a.name WHERE d.name IS NULL""").fetchall()
        if not missing:
            return
        created={}
        history=c.execute("""SELECT actor,action,target,detail,created FROM audit
            WHERE action IN ('create_user','delete_user','edit_user')
            ORDER BY created,CASE action WHEN 'delete_user' THEN 0 WHEN 'create_user' THEN 1 ELSE 2 END,id""").fetchall()
        for event in history:
            name=event["target"]
            if event["action"]=="create_user":
                actor=event["actor"]
                try:
                    if json.loads(event["detail"] or "{}").get("invited"):
                        actor=f"由【{actor}】授权"
                except (ValueError, TypeError, AttributeError):
                    pass
                created[name]=(int(event["created"]),actor)
            elif event["action"]=="delete_user":
                created.pop(name,None)
            else:
                try:
                    renamed=json.loads(event["detail"] or "{}")["new_name"]
                except (ValueError,TypeError,KeyError):
                    continue
                if isinstance(renamed,str) and renamed!=name:
                    original=created.pop(name,None)
                    created.pop(renamed,None)
                    if original:
                        created[renamed]=original
        for row in missing:
            name=row["name"]
            at,by=created.get(name,(None,None))
            c.execute("INSERT INTO account_activity(name,created_at,created_by) VALUES (?,?,?)",(name,at,by))


def audit(c, actor, action, target, detail=None):
    c.execute('INSERT INTO audit VALUES (?,?,?,?,?,?)',
        (secrets.token_hex(16), actor, action, target, json.dumps(detail or {}, ensure_ascii=False), time.time()))


USERNAME_PATTERN = re.compile(r"[A-Za-z0-9!！@#￥%&*]+")
QUOTA_COLUMNS = {"name":"name_changes", "password":"password_changes", "avatar":"avatar_changes"}
QUOTA_LABELS = {"name":"名字", "password":"密码", "avatar":"头像"}
CHANGE_LIMIT = 5


def valid_name(name, minimum=1, *, root=False):
    if not isinstance(name,str) or not minimum <= len(name) <= 32:
        raise ValueError(f'账号名称应为{minimum}至32位')
    if root:
        if any(char.isspace() or ord(char)<32 for char in name):
            raise ValueError('账号名称不能包含空白或控制字符')
    elif not USERNAME_PATTERN.fullmatch(name):
        raise ValueError('用户名仅允许英文字母、数字和 !！@#￥%&*')


def password_hash(password, *, root=False):
    limit=1024 if root else 20
    if not isinstance(password,str) or not 6 <= len(password) <= limit:
        raise ValueError(f'密码应为6至{limit}位')
    salt=secrets.token_bytes(16)
    return salt.hex(),hashlib.pbkdf2_hmac('sha256',password.encode(),salt,200000).hex()


def insert_account(c, name, salt, digest, role, created_by, directory_access, *, invited=False):
    if c.execute("SELECT 1 FROM accounts WHERE LOWER(name)=LOWER(?)", (name,)).fetchone():
        raise HTTPException(409,"账号名称已存在")
    c.execute("INSERT INTO accounts(name,salt,digest,role) VALUES (?,?,?,?)",(name,salt,digest,role))
    source = f"由【{created_by}】授权" if invited else created_by
    c.execute("INSERT INTO account_activity(name,created_at,created_by) VALUES (?,?,?)",(name,int(time.time()),source))
    if directory_access is not None:
        set_directory_level(c,name,role,directory_access)
    if created_by:
        audit(c,created_by,"create_user",name,{"role":role,"directory_access":directory_access,"invited":invited})


def password_matches(password, account):
    if not isinstance(password,str):
        return False
    hashed=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(account["salt"]),200000).hex()
    return hmac.compare_digest(hashed,account["digest"])


def current_actor(c, user):
    row=c.execute("SELECT name,role FROM accounts WHERE name=?",(user["name"],)).fetchone()
    if row is None:
        raise HTTPException(401,"请先登录 Aetherloom")
    return dict(row)


def quota_month():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m')


def change_counts(c, username, month):
    row=c.execute("SELECT * FROM account_change_budget WHERE name=?",(username,)).fetchone()
    return {key:row[column] if row and row["month"]==month else 0 for key,column in QUOTA_COLUMNS.items()}


def remaining_changes(c, user):
    if user["role"]!="player":
        return None
    return {key:CHANGE_LIMIT-count for key,count in change_counts(c,user["name"],quota_month()).items()}


def consume_changes(c, user, *kinds):
    if user["role"]!="player" or not kinds:
        return
    name,month=user["name"],quota_month()
    counts=change_counts(c,name,month)
    for kind in kinds:
        if counts[kind]>=CHANGE_LIMIT:
            raise HTTPException(429,f'本月{QUOTA_LABELS[kind]}已修改5次')
        counts[kind]+=1
    c.execute("DELETE FROM account_change_budget WHERE name=?",(name,))
    c.execute("INSERT INTO account_change_budget VALUES (?,?,?,?,?)",
              (name,month,counts["name"],counts["password"],counts["avatar"]))


def set_account_ban(c, target, body):
    disabled = body['disabled']
    minutes = body.get('ban_minutes')
    reason = body.get('ban_reason', '')
    if type(disabled) is not bool:
        raise ValueError('disabled应为布尔值')
    if minutes is not None and (type(minutes) is not int or not 1 <= minutes <= MAX_BAN_MINUTES):
        raise ValueError('封禁时长须为 1 分钟至 36500 天')
    if not isinstance(reason, str) or len(reason) > 240:
        raise ValueError('封禁原因最多 240 个字符')
    if not disabled and (minutes is not None or reason):
        raise ValueError('解除封禁时无需提交时长或原因')
    expires = int(time.time()) + minutes * 60 if minutes is not None else None
    c.execute('UPDATE account_settings SET disabled=? WHERE name=?', (int(disabled), target))
    c.execute('DELETE FROM account_bans WHERE name=?', (target,))
    if disabled:
        c.execute('INSERT INTO account_bans VALUES (?,?,?)', (target, expires, reason.strip()))
        c.execute('DELETE FROM launch_reservations WHERE actor=?', (target,))
        now = time.time()
        # Retain only token digests for revocation notices, never active sessions.
        c.execute('DELETE FROM ban_notices WHERE until_at<=?', (now,))
        c.execute('DELETE FROM ban_host_drains WHERE until_at<=?', (now,))
        c.execute('INSERT INTO ban_notices SELECT token,actor,?,?,? FROM sessions WHERE actor=? AND expires>?',
                  (now + 30 * 86400, expires, reason.strip(), target, now))
        # Neither repeated bans nor a later unban can extend an existing drain.
        active = c.execute("SELECT id,epoch FROM rooms WHERE host=? AND expires>? AND token IS NOT NULL",
                           (target, now)).fetchall()
        for room in active:
            if not c.execute("SELECT 1 FROM ban_host_drains WHERE room=? AND epoch=?",
                             (room["id"], room["epoch"])).fetchone():
                c.execute("DELETE FROM ban_host_drains WHERE room=?", (room["id"],))
                c.execute("INSERT INTO ban_host_drains VALUES (?,?,?,?)",
                          (room["id"], target, room["epoch"], now + 1800))
        c.execute("UPDATE rooms SET state='uploading' WHERE host=? AND expires>? AND state='ready'", (target, now))


def edit_account(store, actor, target, body, delete=False, allow_self_delete=False):
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        actor = current_actor(c,actor)
        row = c.execute('SELECT * FROM accounts WHERE name=?', (target,)).fetchone()
        if not row:
            raise HTTPException(404, '账号不存在')
        if row['role'] == 'root':
            raise HTTPException(403, 'root受保护，仅允许服务器本地恢复工具修改')
        if actor['role'] == 'admin' and row['role'] == 'admin' and (delete or actor['name'] != target or 'disabled' in body):
            raise HTTPException(403, '服务器管理员只能管理普通玩家')
        privileged = actor['role'] in ('root', 'admin')
        self_delete = allow_self_delete and delete and actor["role"]=="player" and target==actor["name"]
        if allow_self_delete and not self_delete:
            raise HTTPException(403,"只有普通玩家可注销自己的账号")
        if not privileged and (target != actor['name'] or (delete and not self_delete)):
            raise HTTPException(403, '无权修改该账号')
        allowed = {'username', 'password', 'role', 'disabled', 'ban_minutes', 'ban_reason', 'directory_access'} if privileged else {'username', 'password'}
        if {'ban_minutes', 'ban_reason'} & body.keys() and 'disabled' not in body:
            raise ValueError('封禁时长和原因须随停用操作提交')
        if set(body) - allowed:
            raise HTTPException(403, '无权执行该操作')
        if 'role' in body and (actor['role'] != 'root' or body['role'] not in ('admin', 'player')):
            raise HTTPException(403, '只有root可以变更admin/player权限组')
        if delete:
            if row['role']=='admin':
                admins=c.execute(f"""SELECT a.name FROM accounts a LEFT JOIN account_settings p ON p.name=a.name
                    LEFT JOIN account_bans b ON b.name=a.name WHERE a.role IN ('root','admin') AND {ACCOUNT_ENABLED}""",
                    (time.time(),)).fetchall()
                if any(a['name']==target for a in admins) and len(admins)<=1:
                    raise HTTPException(409,'不能删除最后一个可用admin')
            if c.execute('SELECT 1 FROM rooms WHERE owner=?', (target,)).fetchone():
                raise HTTPException(409, '请先转移或删除该账号拥有的共享房间，避免存档失去所有者')
            if c.execute('SELECT 1 FROM rooms WHERE host=? AND expires>?', (target,time.time())).fetchone():
                raise HTTPException(409, '该账号正在托管，请先保存并结束会话')
            from .registration import remove_code
            for code in c.execute("SELECT id FROM registration_codes WHERE creator=?", (target,)).fetchall():
                remove_code(c, code["id"])
            from uuid import uuid4
            anonymous="deleted-"+uuid4().hex
            c.execute("UPDATE visits SET actor=? WHERE actor=?",(anonymous,target))
            c.execute("UPDATE room_events SET actor=? WHERE actor=?",(anonymous,target))
            for table, column in (('player_keys','actor'),('registration_grants','actor'),('registration_visible','actor'),('personal_profiles','actor'),('panel_grants','actor'),('sessions','actor'),('members','actor'),('managers','actor'),('recovery_uploads','actor'),('launch_reservations','actor'),('account_bans','name'),('ban_notices','actor'),('ban_host_drains','actor'),('account_activity','name'),('account_directory_permissions','name'),('account_change_budget','name'),('account_settings','name'),('accounts','name')):
                c.execute(f'DELETE FROM {table} WHERE {column}=?', (target,))
            audit(c,actor['name'],'delete_user',target)
            return {'ok':True}
        name=body.get("username",target)
        renamed=name!=target
        if renamed:
            valid_name(name)
            if c.execute('SELECT 1 FROM accounts WHERE LOWER(name)=LOWER(?) AND name<>?',(name,target)).fetchone():
                raise HTTPException(409,'账号名称已存在')
        changed_password="password" in body and (privileged or not password_matches(body["password"],row))
        if changed_password:
            salt,digest=password_hash(body["password"])
        kinds=tuple(kind for kind,changed in (("name",renamed),("password",changed_password)) if changed)
        consume_changes(c,actor,*kinds)
        if changed_password:
            c.execute('UPDATE accounts SET salt=?,digest=? WHERE name=?',(salt,digest,target))
        if 'directory_access' in body:
            set_directory_level(c,target,body.get("role",row["role"]),body["directory_access"])
        if 'role' in body:
            c.execute('UPDATE accounts SET role=? WHERE name=?',(body['role'],target))
        if 'disabled' in body:
            if not c.execute('SELECT 1 FROM account_settings WHERE name=?',(target,)).fetchone():
                c.execute('INSERT INTO account_settings(name,disabled) VALUES (?,0)',(target,))
            set_account_ban(c,target,body)
        if changed_password or body.get('disabled') or (body.get('role')=='player' and row['role']=='admin'):
            c.execute('DELETE FROM sessions WHERE actor=?',(target,))
        if renamed:
            for table,column in (('player_keys','actor'),('visits','actor'),('room_events','actor'),('registration_grants','actor'),('registration_visible','actor'),('registration_codes','creator'),('personal_profiles','actor'),('panel_grants','actor'),('accounts','name'),('account_settings','name'),('sessions','actor'),('rooms','owner'),('rooms','host'),('managers','actor'),('members','actor'),('versions','actor'),('recovery_uploads','actor'),('launch_reservations','actor'),('account_bans','name'),('ban_notices','actor'),('ban_host_drains','actor'),('account_activity','name'),('account_directory_permissions','name'),('account_change_budget','name')):
                c.execute(f'UPDATE {table} SET {column}=? WHERE {column}=?',(name,target))
        audit(c,actor['name'],'edit_user',target,{'fields':list(body),'new_name':name})
        return {'ok':True,'username':name}
