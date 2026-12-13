"""Room history, independent of the launcher and HTTP layer."""
from collections import Counter
import json
import uuid

DEFAULT = dict(count=3, days=0, mib=0)


def install(c):
    c.executescript("""
CREATE TABLE IF NOT EXISTS editions(vid VARCHAR(32) PRIMARY KEY, room VARCHAR(32), stamp BIGINT, pinned INTEGER, kind VARCHAR(24));
CREATE TABLE IF NOT EXISTS retention(room TEXT PRIMARY KEY, settings TEXT);
CREATE TABLE IF NOT EXISTS read_holds(vid VARCHAR(32) PRIMARY KEY, room VARCHAR(32), until_at BIGINT);
CREATE TABLE IF NOT EXISTS room_events(id VARCHAR(32) PRIMARY KEY,room VARCHAR(32),stamp BIGINT,actor TEXT,kind VARCHAR(48),detail TEXT);
CREATE TABLE IF NOT EXISTS room_rules(room TEXT PRIMARY KEY, revision INTEGER,actor TEXT,detail TEXT);
CREATE TABLE IF NOT EXISTS visits(room VARCHAR(32),epoch INTEGER,actor VARCHAR(191),kind VARCHAR(12),started BIGINT,last_seen BIGINT,ended BIGINT,seconds BIGINT,PRIMARY KEY(room,epoch,actor));
CREATE TABLE IF NOT EXISTS player_keys(actor TEXT PRIMARY KEY,uid VARCHAR(32),lab INTEGER);
CREATE TABLE IF NOT EXISTS notes(id VARCHAR(32) PRIMARY KEY,room VARCHAR(32),uid VARCHAR(32),stamp BIGINT,detail TEXT);
CREATE TABLE IF NOT EXISTS note_reads(uid VARCHAR(32),note VARCHAR(32),PRIMARY KEY(uid,note));
CREATE TABLE IF NOT EXISTS protocol_gate(id INTEGER PRIMARY KEY,actor TEXT,until_at BIGINT);
""")
    # Old manifests may already have lost their blobs. Only existing GC roots qualify.
    c.execute("""INSERT INTO editions(vid,room,stamp,pinned,kind)
        SELECT v.id,v.room,0,0,CASE WHEN v.candidate=1 THEN 'candidate' ELSE 'legacy' END
        FROM versions v JOIN rooms r ON r.id=v.room LEFT JOIN editions e ON e.vid=v.id
        WHERE e.vid IS NULL AND (r.head=v.id OR v.candidate=1 OR
        EXISTS (SELECT 1 FROM retained_versions t WHERE t.room=v.room AND t.version=v.id))""")


def event(c,room,actor,kind,now,**info):
    c.execute("INSERT INTO room_events VALUES (?,?,?,?,?,?)",
              (uuid.uuid4().hex,room,int(now*1000),actor,kind,json.dumps(info,ensure_ascii=False)))


def record(c,room,vid,actor,kind,now,manifest):
    c.execute("INSERT INTO editions VALUES (?,?,?,0,?)",(vid,room,int(now*1000),kind))
    event(c,room,actor,kind,now,version=vid,size=sum(i['size'] for i in manifest.values()))


def policy(c,room):
    row=c.execute("SELECT settings FROM retention WHERE room=?",(room,)).fetchone()
    return json.loads(row[0]) if row else DEFAULT.copy()


def blocks(manifest):
    return {h:n for entry in manifest.values() for _,n,h in entry['pieces']}


def history(c,room,now):
    head=c.execute("SELECT head FROM rooms WHERE id=?",(room,)).fetchone()[0]
    rows=c.execute("""SELECT e.*,v.parent,v.actor,v.candidate,v.manifest FROM editions e
        JOIN versions v ON v.id=e.vid WHERE e.room=? ORDER BY stamp DESC,vid""",(room,)).fetchall()
    by_id={r['vid']:dict(r) for r in rows}
    roots={r[0] for r in c.execute("SELECT version FROM retained_versions WHERE room=?",(room,)).fetchall()}
    held={r[0] for r in c.execute("SELECT vid FROM read_holds WHERE room=? AND until_at>?",(room,now)).fetchall()}
    cfg=policy(c,room)
    latest=blocks(json.loads(by_id[head]['manifest'])) if head in by_id else {}
    accepted=set()
    cursor=head
    extra={}
    while cursor in by_id and cursor not in accepted:
        row=by_id[cursor]
        if row['kind']=='retired':break
        if cursor!=head:
            if len(accepted)>=cfg['count'] or (cfg['days'] and row['stamp']<(now-86400*cfg['days'])*1000):
                break
            extra.update({k:n for k,n in blocks(json.loads(row['manifest'])).items() if k not in latest})
            if cfg['mib'] and sum(extra.values())>cfg['mib']*1048576:
                break
        accepted.add(cursor)
        cursor=row['parent']
    for vid,row in by_id.items():
        row.update(current=vid==head,rollback=vid in roots,held=vid in held,
                   protected=bool(vid in accepted or row['candidate'] or row['pinned'] or vid in roots or vid in held))
    return by_id


def summary(store,c,room,include_candidates):
    versions=history(c,room,store.clock())
    logical={}
    refs=Counter()
    for vid,r in versions.items():
        if r['protected']:
            logical[vid]=blocks(json.loads(r['manifest']))
            refs.update(logical[vid].keys())
    other=set()
    for row in c.execute("SELECT id FROM rooms WHERE id<>?",(room,)).fetchall():
        for item in history(c,row[0],store.clock()).values():
            if item['protected']:
                other.update(blocks(json.loads(item['manifest'])))
    results=[]
    for vid,row in versions.items():
        if row['candidate'] and not include_candidates:
            continue
        files=json.loads(row.pop('manifest'))
        # Parent manifests are immutable even if the associated blocks were retired.
        parent=c.execute("SELECT manifest FROM versions WHERE room=? AND id=?",(room,row['parent'])).fetchone()
        old=json.loads(parent[0]) if parent else {}
        sizes=logical.get(vid,blocks(files))
        before=blocks(old)
        available=row['protected'] and bool(files)
        if available:
            try:
                available=all((store.root/'blobs'/h[:2]/h).stat().st_size==size for h,size in sizes.items())
            except OSError:
                available=False
        exclusive=sum(size for h,size in sizes.items() if refs[h]==1 and h not in other) if row['protected'] else 0
        row.update(available=available,size=sum(e['size'] for e in files.values()),
                   changes=sum(files.get(k)!=old.get(k) for k in files.keys()|old.keys()),
                   delta=sum(n for h,n in sizes.items() if h not in before),exclusive=exclusive,
                   reclaimable=0 if row['current'] or row['rollback'] or row['held'] else exclusive)
        results.append(row)
    return results


def visit(c,room,epoch,actor,kind,now,end=False):
    row=c.execute("SELECT * FROM visits WHERE room=? AND epoch=? AND actor=?",(room,epoch,actor)).fetchone()
    if row and row['ended'] is None and kind=='player' and row['last_seen']<now-60:
        c.execute("UPDATE visits SET ended=last_seen WHERE room=? AND epoch=? AND actor=?",(room,epoch,actor))
        event(c,room,actor,'interrupted',row['last_seen'],epoch=epoch)
        row=dict(row,ended=row['last_seen'])
    if not end and (not row or row['ended'] is not None):
        prior=0
        if row:
            prior=row['seconds']+max(0,row['ended']-row['started'])
            c.execute("DELETE FROM visits WHERE room=? AND epoch=? AND actor=?",(room,epoch,actor))
        c.execute("INSERT INTO visits VALUES (?,?,?,?,?,?,NULL,?)",(room,epoch,actor,kind,int(now),int(now),prior))
        event(c,room,actor,'host' if kind=='host' else 'join',now,epoch=epoch)
    elif row and row['ended'] is None:
        c.execute("UPDATE visits SET last_seen=?,ended=? WHERE room=? AND epoch=? AND actor=?",
                  (int(now),int(now) if end else None,room,epoch,actor))
        if end:
            event(c,room,actor,'saved_exit' if row['kind']=='host' else 'left',now,epoch=epoch)


def finish(c,room,epoch,now,abnormal=False):
    for r in c.execute("SELECT * FROM visits WHERE room=? AND epoch=? AND ended IS NULL",(room,epoch)).fetchall():
        if abnormal or (r['kind']=='player' and r['last_seen']<now-60):
            c.execute("UPDATE visits SET ended=last_seen WHERE room=? AND epoch=? AND actor=?",(room,epoch,r['actor']))
            event(c,room,r['actor'],'interrupted',r['last_seen'],epoch=epoch)
        else:
            visit(c,room,epoch,r['actor'],r['kind'],now,True)
