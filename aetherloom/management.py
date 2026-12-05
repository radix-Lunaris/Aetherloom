"""CraftLink-compatible account policy adapted for persistent world rooms.

Policy source: CraftLink gatekeeper.py, GPL-3.0, commit 8178a3df.
Software identity changes never modify Minecraft identities or world NBT.
"""
import datetime
import hashlib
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
CREATE TABLE IF NOT EXISTS account_activity(name TEXT PRIMARY KEY, created_at BIGINT, created_by TEXT,
 login_count BIGINT NOT NULL DEFAULT 0, last_login BIGINT, last_ip TEXT);
CREATE TABLE IF NOT EXISTS account_bans(name TEXT PRIMARY KEY, expires BIGINT, reason VARCHAR(240) NOT NULL);
CREATE TABLE IF NOT EXISTS room_settings(room TEXT PRIMARY KEY, name TEXT, environment TEXT,
 world TEXT, mode TEXT DEFAULT 'AUTO');
CREATE TABLE IF NOT EXISTS members(room TEXT, actor TEXT, PRIMARY KEY(room,actor));
CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY, actor TEXT, action TEXT, target TEXT, detail TEXT, created REAL);
CREATE TABLE IF NOT EXISTS recovery_uploads(id TEXT PRIMARY KEY, room TEXT, actor TEXT, expires REAL);
''')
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
            WHERE action IN ('create_user','delete_user','edit_user') ORDER BY created,id""").fetchall()
        for event in history:
            name=event["target"]
            if event["action"]=="create_user":
                created[name]=(int(event["created"]),event["actor"])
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


def valid_name(name,minimum=2):
    if not minimum <= len(name) <= 32 or any(x.isspace() or ord(x) < 32 for x in name):
        raise ValueError(f'账号名称应为{minimum}至32位，不能包含空白或控制字符')


def password_hash(password):
    if not 6 <= len(password) <= 1024:
        raise ValueError('密码应为6至1024位')
    salt = secrets.token_bytes(16)
    return salt.hex(), hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 200000).hex()


def check_change_budget(c,target,edits=1):
    """Apply the shared monthly self-service rename/password budget in one place."""
    current = c.execute('SELECT * FROM account_settings WHERE name=?', (target,)).fetchone()
    month = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m')
    changes = current['changes'] if current and current['month'] == month else 0
    if changes + edits > 3:
        raise HTTPException(429, '每个自然月改名和改密合计最多3次')
    return current,month,changes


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


def edit_account(store, actor, target, body, delete=False):
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM accounts WHERE name=?', (target,)).fetchone()
        if not row:
            raise HTTPException(404, '账号不存在')
        if row['role'] == 'root':
            raise HTTPException(403, 'root受保护，仅允许服务器本地恢复工具修改')
        if actor['role'] == 'admin' and row['role'] == 'admin' and (delete or actor['name'] != target or 'disabled' in body):
            raise HTTPException(403, '服务器管理员只能管理普通玩家')
        privileged = actor['role'] in ('root', 'admin')
        if not privileged and (target != actor['name'] or delete):
            raise HTTPException(403, '无权修改该账号')
        allowed = {'username', 'password', 'role', 'disabled', 'ban_minutes', 'ban_reason', 'directory_access'} if privileged else {'username', 'password'}
        if {'ban_minutes', 'ban_reason'} & body.keys() and 'disabled' not in body:
            raise ValueError('封禁时长和原因须随停用操作提交')
        if set(body) - allowed:
            raise HTTPException(403, '无权执行该操作')
        if 'role' in body and (actor['role'] != 'root' or body['role'] not in ('admin', 'player')):
            raise HTTPException(403, '只有root可以变更admin/player权限组')
        edits = int('username' in body and body['username'] != target) + int('password' in body)
        if privileged:
            current = c.execute('SELECT * FROM account_settings WHERE name=?', (target,)).fetchone()
            month = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m')
            changes = current['changes'] if current and current['month'] == month else 0
        else:
            current,month,changes = check_change_budget(c,target,edits)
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
            for table, column in (('personal_profiles','actor'),('panel_grants','actor'),('sessions','actor'),('members','actor'),('managers','actor'),('recovery_uploads','actor'),('launch_reservations','actor'),('account_bans','name'),('account_activity','name'),('account_directory_permissions','name'),('account_settings','name'),('accounts','name')):
                c.execute(f'DELETE FROM {table} WHERE {column}=?', (target,))
            audit(c,actor['name'],'delete_user',target)
            return {'ok':True}
        if 'password' in body:
            salt,digest=password_hash(body['password'])
            c.execute('UPDATE accounts SET salt=?,digest=? WHERE name=?',(salt,digest,target))
        if 'directory_access' in body:
            set_directory_level(c,target,body.get("role",row["role"]),body["directory_access"])
        if 'role' in body:
            c.execute('UPDATE accounts SET role=? WHERE name=?',(body['role'],target))
        if not current:
            c.execute('INSERT INTO account_settings(name,disabled,month,changes) VALUES (?,0,?,0)',(target,month))
        if 'disabled' in body:
            set_account_ban(c,target,body)
        c.execute('UPDATE account_settings SET month=?,changes=? WHERE name=?',(month,changes+edits,target))
        if 'password' in body or body.get('disabled') or (body.get('role')=='player' and row['role']=='admin'):
            c.execute('DELETE FROM sessions WHERE actor=?',(target,))
        name=body.get('username',target)
        if name != target:
            valid_name(name)
            if c.execute('SELECT 1 FROM accounts WHERE name=?',(name,)).fetchone():
                raise HTTPException(409,'账号名称已存在')
            for table,column in (('personal_profiles','actor'),('panel_grants','actor'),('accounts','name'),('account_settings','name'),('sessions','actor'),('rooms','owner'),('rooms','host'),('managers','actor'),('members','actor'),('versions','actor'),('recovery_uploads','actor'),('launch_reservations','actor'),('account_bans','name'),('account_activity','name'),('account_directory_permissions','name')):
                c.execute(f'UPDATE {table} SET {column}=? WHERE {column}=?',(name,target))
        audit(c,actor['name'],'edit_user',target,{'fields':list(body),'new_name':name})
        return {'ok':True,'username':name}
