"""Transactional world authority. No Minecraft files are scanned by this service."""
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import time
import uuid
import os
from contextlib import contextmanager
from .launcher import inside
from . import timeline as tl
from .database import connect

class Conflict(ValueError):
    pass

class Authority:
    def __init__(self, root, clock=time.time, ttl=60):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.clock, self.ttl = clock, ttl
        self.db = self.root / "authority.db"
        with self.connect() as c:
            c.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS rooms(id TEXT PRIMARY KEY, owner TEXT, epoch INTEGER DEFAULT 0,
 head TEXT, token TEXT, host TEXT, expires REAL DEFAULT 0, state TEXT DEFAULT 'idle',
 preremove_at REAL, preremove_by TEXT, preremove_until REAL);
CREATE TABLE IF NOT EXISTS launch_reservations(room TEXT PRIMARY KEY, actor TEXT, token TEXT, expires REAL);
CREATE TABLE IF NOT EXISTS managers(room TEXT, actor TEXT, PRIMARY KEY(room,actor));
CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY, room TEXT, parent TEXT, manifest TEXT,
 candidate INTEGER, actor TEXT);
CREATE TABLE IF NOT EXISTS retained_versions(room TEXT PRIMARY KEY, version TEXT);
CREATE TABLE IF NOT EXISTS gc_pending(digest TEXT PRIMARY KEY, first_seen REAL);
CREATE TABLE IF NOT EXISTS recovery_uploads(id TEXT PRIMARY KEY, room TEXT, actor TEXT, expires REAL);
""")
            tl.install(c)

    @contextmanager
    def connect(self):
        with connect(self.db) as c:
            yield c

    def create(self, owner):
        room = uuid.uuid4().hex
        with self.connect() as c:
            c.execute("INSERT INTO rooms(id,owner) VALUES (?,?)", (room, owner))
        return room

    def reserve_launch(self, room, actor):
        """Hold the next Host slot without changing the world or interrupted lease."""
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            r = c.execute("SELECT head,token,expires,state,preremove_until FROM rooms WHERE id=?", (room,)).fetchone()
            if not r:
                raise KeyError(room)
            if r["preremove_until"]:
                raise Conflict("World is pending permanent deletion")
            if not r["head"]:
                raise Conflict("此房间尚未发布权威存档")
            now = self.clock()
            if r["token"] and r["expires"] > now:
                if r["state"] == "ready":
                    return {"join_only": True}
                raise Conflict("Host 正在准备或上传，请稍后重试")
            reservation = c.execute("SELECT expires FROM launch_reservations WHERE room=?", (room,)).fetchone()
            if reservation and reservation["expires"] > now:
                raise Conflict("另一位成员正在确认启动，请稍后重试")
            token = secrets.token_urlsafe(32)
            c.execute("DELETE FROM launch_reservations WHERE room=?", (room,))
            c.execute("INSERT INTO launch_reservations VALUES (?,?,?,?)", (room, actor, token, now + 90))
            return {"reservation": token, "recover": bool(r["token"])}

    def release_launch(self, room, actor, token):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM launch_reservations WHERE room=? AND actor=? AND token=?", (room, actor, token))

    def claim(self, room, actor, confirm_recovery=False, reservation=None, *, authorize=None):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if authorize:
                authorize(c)
            r = c.execute("SELECT * FROM rooms WHERE id=?", (room,)).fetchone()
            if not r:
                raise KeyError(room)
            if r["preremove_until"]:
                raise Conflict("World is pending permanent deletion")
            if r["token"] and r["expires"] > self.clock():
                raise Conflict("World is occupied")
            hold = c.execute("SELECT actor,token,expires FROM launch_reservations WHERE room=?", (room,)).fetchone()
            active_hold = hold and hold["expires"] > self.clock()
            if reservation and (not active_hold or hold["actor"] != actor or not secrets.compare_digest(hold["token"], reservation)):
                raise Conflict("启动租约已失效，请重新点击在线启动")
            if active_hold and not reservation:
                raise Conflict("另一位成员正在确认启动，请稍后重试")
            if r["token"] and not confirm_recovery:
                raise Conflict("Previous host lost: explicit recovery confirmation required")
            c.execute("DELETE FROM launch_reservations WHERE room=?", (room,))
            token = secrets.token_urlsafe(32)
            tl.finish(c,room,r["epoch"],self.clock(),True)
            epoch = r["epoch"] + 1
            c.execute("UPDATE rooms SET token=?,host=?,epoch=?,expires=?,state='preparing' WHERE id=?",
                      (token, actor, epoch, self.clock()+self.ttl, room))
            result=dict(token=token, epoch=epoch, head=r["head"])
            rule=c.execute("SELECT revision,detail FROM room_rules WHERE room=?",(room,)).fetchone()
            if rule:
                result.update(host_presets=json.loads(rule["detail"]),revision=rule["revision"])
            return result

    def _lease(self, c, room, actor, token, epoch):
        r = c.execute("SELECT * FROM rooms WHERE id=?", (room,)).fetchone()
        if not r or r["host"] != actor or not secrets.compare_digest(r["token"] or "", token) or r["epoch"] != epoch or r["expires"] <= self.clock():
            raise Conflict("Expired or superseded host lease")
        if r["preremove_until"]:
            raise Conflict("World is pending permanent deletion")
        return r

    def renew(self, room, actor, token, epoch, *, until=None):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            self._lease(c,room,actor,token,epoch)
            deadline = self.clock()+self.ttl
            c.execute("UPDATE visits SET last_seen=? WHERE room=? AND epoch=? AND kind='host' AND ended IS NULL",(int(self.clock()),room,epoch))
            c.execute("UPDATE rooms SET expires=? WHERE id=?", (min(deadline,until) if until else deadline,room))

    def put_blob(self, data):
        h = hashlib.sha256(data).hexdigest()
        # The authority root already exists. A first parallel write may
        # create blobs/ while Windows is resolving the destination.
        dest = inside(self.root, f"blobs/{h[:2]}/{h}")
        dest.parent.mkdir(parents=True,exist_ok=True)
        temp = dest.with_name(dest.name + '.' + uuid.uuid4().hex + '.tmp')
        with temp.open('xb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        try:
            if dest.exists():
                if hashlib.sha256(dest.read_bytes()).hexdigest() != h:
                    raise Conflict("Corrupt existing blob")
            else:
                os.replace(temp, dest)
        finally:
            temp.unlink(missing_ok=True)
        return h

    def _validate(self, manifest, check_blobs=True):
        for rel, entry in manifest.items():
            if not rel or rel in (".", "..") or "\\" in rel or ":" in rel or rel.startswith("/") or any(p in ('..', '.', '.aetherloom') or not p for p in rel.split('/')):
                raise ValueError("Unsafe world path")
            pos = 0
            for piece in entry["pieces"]:
                off, size, h = piece
                if off != pos or size <= 0 or len(h) != 64 or any(x not in "0123456789abcdef" for x in h):
                    raise ValueError("Invalid piece coverage")
                blob = inside(self.root / "blobs", h[:2]+"/"+h)
                if check_blobs and (not blob.is_file() or blob.stat().st_size != size or hashlib.sha256(blob.read_bytes()).hexdigest() != h):
                    raise ValueError("Missing or corrupt blob")
                pos += size
            if pos != entry["size"]:
                raise ValueError("Incomplete file coverage")

    def commit(self, room, actor, token, epoch, parent, manifest):
        self._validate(manifest)
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            r = self._lease(c,room,actor,token,epoch)
            if parent != r["head"]:
                raise Conflict("Parent version changed")
            vid = uuid.uuid4().hex
            c.execute("INSERT INTO versions VALUES (?,?,?,?,0,?)",
                      (vid,room,parent,json.dumps(manifest),actor))
            c.execute("UPDATE rooms SET head=?,token=NULL,host=NULL,expires=0,state='idle' WHERE id=?",
                      (vid,room))
            tl.finish(c,room,epoch,self.clock())
            tl.record(c,room,vid,actor,'commit' if parent else 'publish',self.clock(),manifest)
            return vid

    def candidate(self, room, actor, parent, manifest):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            self._validate(manifest)
            if not c.execute("SELECT 1 FROM rooms WHERE id=?", (room,)).fetchone():
                raise KeyError(room)
            if parent and not c.execute('SELECT 1 FROM versions WHERE id=? AND room=?',(parent,room)).fetchone():
                raise ValueError('Recovery parent does not belong to this world')
            vid = uuid.uuid4().hex
            c.execute("INSERT INTO versions VALUES (?,?,?,?,1,?)",
                      (vid,room,parent,json.dumps(manifest),actor))
            tl.record(c,room,vid,actor,'candidate',self.clock(),manifest)
            return vid

    def restore(self, room, actor, candidate, expected_head, root=False, protected=False):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            r = c.execute("SELECT * FROM rooms WHERE id=?", (room,)).fetchone()
            if not r:
                raise KeyError(room)
            manager = c.execute("SELECT 1 FROM managers WHERE room=? AND actor=?", (room,actor)).fetchone()
            if r["owner"] != actor and not manager and not root:
                raise PermissionError("Instance management permission required")
            if r["token"] and r["expires"] > self.clock():
                raise Conflict("Stop current session before restoring")
            now=self.clock()
            for table in ("launch_reservations","recovery_uploads"):
                if c.execute(f"SELECT 1 FROM {table} WHERE room=? AND expires>?",(room,now)).fetchone():
                    raise Conflict("启动确认或恢复上传正在进行")
            if r["head"] != expected_head:
                raise Conflict("Head changed after review")
            if protected and not tl.history(c,room,now).get(candidate,{}).get('protected'):
                raise Conflict("该版本已回收")
            source = c.execute("SELECT * FROM versions WHERE id=? AND room=?", (candidate,room)).fetchone()
            if not source:
                raise KeyError(candidate)
            self._validate(json.loads(source["manifest"]))
            if source["candidate"]:
                c.execute("UPDATE versions SET candidate=0 WHERE id=?",(candidate,))
            c.execute("DELETE FROM retained_versions WHERE room=?",(room,))
            if r["head"]:
                c.execute("INSERT INTO retained_versions VALUES (?,?)",(room,r["head"]))
            vid = uuid.uuid4().hex
            c.execute("INSERT INTO versions VALUES (?,?,?,?,0,?)",
                      (vid,room,r["head"],source["manifest"],actor))
            c.execute("UPDATE rooms SET head=?,epoch=epoch+1,token=NULL,host=NULL,expires=0,state='idle' WHERE id=?", (vid,room))
            tl.finish(c,room,r["epoch"],self.clock(),True)
            tl.record(c,room,vid,actor,'restore',now,json.loads(source['manifest']))
            return vid

