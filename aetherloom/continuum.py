"""Continuum endpoints. Only account membership grants access to world data."""
import json
import time
import uuid
import re
import base64
import hashlib
from fastapi import Depends, HTTPException, Header
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, ConfigDict
from . import __version__, timeline as tl
from .management import audit
from .personal import avatar_for_role
from .store import Conflict
from .game_control import validate_host_settings


class Policy(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    count:int=Field(ge=1,le=1000)
    days:int=Field(default=0,ge=0,le=36500)
    mib:int=Field(default=0,ge=0,le=100000000)


def preset(value):
    fields={'difficulty','weather','time','players','view_distance','simulation_distance',
            'game_rules','allowlist','world_border','mode','pvp','cheats','official_auth'}
    options={'difficulty':['和平','简单','普通','困难'],'weather':['晴天','下雨','雷暴'],
             'time':['白天','正午','夜晚','午夜'],'pvp':['允许','禁止'],'mode':['生存','创造','冒险','旁观']}
    if not isinstance(value,dict) or set(value)-fields-{'commands','gamemode'}:
        raise ValueError('无效房间配置')
    cleaned={k:v for k,v in value.items() if k in fields}
    for k,v in cleaned.items():
        if k in ('cheats','official_auth'):
            if not isinstance(v,bool):raise ValueError('配置须为布尔值')
        elif not isinstance(v,str) or len(v)>4096 or (k in options and v and v not in options[k]):
            raise ValueError('无效设置 '+k)
    validate_host_settings(cleaned)
    return cleaned


def rules(c,room):
    row=c.execute("SELECT * FROM room_rules WHERE room=?",(room,)).fetchone()
    return dict(revision=row['revision'],actor=row['actor'],settings=json.loads(row['detail'])) if row else dict(revision=0,settings={})


def set_rules(c,room,actor,value,revision):
    if rules(c,room)['revision']!=revision:
        raise Conflict('预设已更新，请刷新后重新确认')
    data=preset(value)
    c.execute("DELETE FROM room_rules WHERE room=?",(room,))
    c.execute("INSERT INTO room_rules VALUES (?,?,?,?)",(room,revision+1,actor,json.dumps(data,ensure_ascii=False)))
    audit(c,actor,'room_rules',room,{'revision':revision+1})
    tl.event(c,room,actor,'rules',time.time(),revision=revision+1)


def gate(store):
    with store.connect() as c:
        row=c.execute("SELECT * FROM protocol_gate WHERE id=1").fetchone()
    until=row['until_at'] if row else 0
    return dict(version=__version__,until=until,actor=row['actor'] if row else '',enabled=until!=-1 and until<=time.time(),relaxed=until==-1 or until>time.time())


def mismatch(store,version):
    if version==__version__ or gate(store)['relaxed']:return None
    return 'VERSION_MISMATCH · 需要更新 Aetherloom（服务器 '+__version__+' / 本机 '+(version or '旧版')[:32]+'）'


def profile(c,actor):
    row=c.execute("SELECT * FROM player_keys WHERE actor=?",(actor,)).fetchone()
    if not row:
        c.execute("INSERT INTO player_keys VALUES (?,?,0)",(actor,uuid.uuid4().hex))
        row=c.execute("SELECT * FROM player_keys WHERE actor=?",(actor,)).fetchone()
    return dict(uid=row['uid'],lab=bool(row['lab']))


def can_save(c,room,user):
    return user['role']=='root' or bool(c.execute(
        "SELECT 1 FROM rooms r WHERE r.id=? AND (r.owner=? OR EXISTS (SELECT 1 FROM managers m WHERE m.room=r.id AND m.actor=?))",
        (room,user['name'],user['name'])).fetchone())


def require_save(c,room,user):
    if not can_save(c,room,user):raise HTTPException(403,'需要房主或实例管理员权限')


def cover(store,c,vid):
    if not vid:return None
    row=c.execute("SELECT manifest FROM versions WHERE id=?",(vid,)).fetchone()
    if not row:return None
    entry=json.loads(row[0]).get('icon.png')
    if not entry or not 0<entry['size']<=262144:return None
    try:
        parts=[]
        for _,n,h in entry['pieces']:
            b=(store.root/'blobs'/h[:2]/h).read_bytes()
            if len(b)!=n or hashlib.sha256(b).hexdigest()!=h:return None
            parts.append(b)
        b=b''.join(parts)
        if not b.startswith(b'\x89PNG\r\n\x1a\n') or b[12:16]!=b'IHDR':return None
        if not all(0<int.from_bytes(b[i:i+4],'big')<=512 for i in (16,20)):return None
        return 'data:image/png;base64,'+base64.b64encode(b).decode()
    except OSError:return None


def install(app,store,auth,participant,room_role):
    base='/api/rooms/{room}'

    @app.middleware('http')
    async def check_version(request,call_next):
        if re.fullmatch(r'/api/rooms/[^/]+/(launch-reservation|claim|connections|ready)/?',request.url.path):
            from starlette.concurrency import run_in_threadpool
            v=request.headers.get('X-Aetherloom-Version','')
            if v!=__version__:
                error=await run_in_threadpool(mismatch,store,v)
                if error:return JSONResponse(status_code=426,content=dict(detail=error,version=__version__))
        return await call_next(request)

    @app.get('/api/compatibility')
    def compatibility():
        return {k:v for k,v in gate(store).items() if k!='actor'}

    def staff(user=Depends(auth)):
        if not user.get('panel_session') or user['role'] not in ('admin','root'):raise HTTPException(403)
        return user

    @app.get('/api/panel/version-gate')
    def read_gate(user=Depends(staff)):return gate(store)

    @app.put('/api/panel/version-gate')
    def change_gate(body:dict,user=Depends(staff)):
        if type(body.get('allow'))!=bool:raise ValueError('开关值无效')
        until=-1 if body['allow'] else 0
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM protocol_gate')
            c.execute('INSERT INTO protocol_gate VALUES (1,?,?)',(user['name'],until))
            audit(c,user['name'],'version_gate','server',{'until':until})
        return gate(store)

    @app.get('/api/lab')
    @app.put('/api/lab')
    def lab(body:dict|None=None,user=Depends(auth)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            p=profile(c,user['name'])
            if body is not None:
                if type(body.get('enabled'))!=bool:raise ValueError('开关值无效')
                c.execute('UPDATE player_keys SET lab=? WHERE actor=?',(int(body['enabled']),user['name']))
                p['lab']=body['enabled']
            return p

    def member(c,room,user):
        if not room_role(c,room,user):raise HTTPException(403)

    @app.get(base+'/host-settings')
    def settings(room:str,user=Depends(auth)):
        with store.connect() as c:
            member(c,room,user)
            return {**rules(c,room),'can_edit':room_role(c,room,user) in ('server','owner','admin')}

    @app.put(base+'/host-settings')
    def configure(room:str,body:dict,user=Depends(auth)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if room_role(c,room,user) not in ('server','owner','admin'):raise HTTPException(403)
            set_rules(c,room,user['name'],body.get('settings'),body.get('revision'))
            return rules(c,room)

    @app.post(base+'/visit')
    def heartbeat(room:str,body:dict,user=Depends(participant)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute("SELECT epoch,host,state,expires FROM rooms WHERE id=?",(room,)).fetchone()
            if row['state']!='ready' or row['epoch']!=body.get('epoch') or row['expires']<=time.time() or row['host']==user['name']:
                raise Conflict('世界会话已结束')
            tl.visit(c,room,row['epoch'],user['name'],'player',time.time(),body.get('end') is True)
        return {'ok':True}

    @app.get(base+'/activity')
    @app.get(base+'/statistics')
    def activity(room:str,offset:int=0,user=Depends(auth)):
        with store.connect() as c:
            member(c,room,user)
            now=int(time.time())
            r=c.execute("SELECT epoch,expires,host,state FROM rooms WHERE id=?",(room,)).fetchone()
            if r['host'] and r['expires']<=now:
                c.execute("BEGIN IMMEDIATE")
                if c.execute("SELECT 1 FROM rooms WHERE id=? AND epoch=? AND expires<=?",(room,r['epoch'],now)).fetchone():
                    tl.finish(c,room,r['epoch'],now,True)
            stats={}
            visits=c.execute("SELECT * FROM visits WHERE room=? ORDER BY epoch DESC",(room,)).fetchall()
            last_epoch=visits[0]["epoch"] if visits else None
            for v in visits:
                info=stats.setdefault(v['actor'],dict(seconds=0,host=0,count=0,player=0,plays=0,
                                                       last_role=v['kind'],last_epoch=v['epoch'],online=False))
                if v['epoch']==last_epoch==r['epoch'] and r['state']=='ready' and r['expires']>now:
                    info['online']=v['ended'] is None and (v['kind']=='host' or now-v['last_seen']<=60)
                duration=v['seconds']+max(0,(v['ended'] or v['last_seen'])-v['started'])
                info['seconds']+=duration
                if v['kind']=='host':
                    info['host']+=duration
                    info['count']+=1
                else:
                    info['player']+=duration
                    info['plays']+=1
            items=[dict(row) for row in c.execute("""SELECT e.*,p.avatar,p.nickname,a.role AS actor_role FROM room_events e LEFT JOIN accounts a ON a.name=e.actor LEFT JOIN personal_profiles p ON p.actor=e.actor WHERE e.room=?
                ORDER BY e.stamp DESC,e.id LIMIT 50 OFFSET ?""",(room,max(0,offset))).fetchall()]
            for item in items:
                item['avatar']=avatar_for_role(item.pop('actor_role'),item['avatar'])
                item['detail']=json.loads(item['detail'])
            created=c.execute("SELECT MIN(stamp) FROM room_events WHERE room=? AND kind='publish'",(room,)).fetchone()[0]
            return dict(items=items,stats=stats,epoch=last_epoch,created=created,uptime=sum(v['host'] for v in stats.values()))

    @app.get(base+'/cover')
    def image(room:str,user=Depends(auth)):
        with store.connect() as c:
            member(c,room,user)
            vid=c.execute("SELECT head FROM rooms WHERE id=?",(room,)).fetchone()[0]
            return dict(image=cover(store,c,vid))

    @app.get(base+'/versions')
    def editions(room:str,user=Depends(auth)):
        with store.connect() as c:
            member(c,room,user)
            can=can_save(c,room,user)
            row=c.execute("SELECT head,host,expires FROM rooms WHERE id=?",(room,)).fetchone()
            last=c.execute("SELECT actor,last_seen FROM visits WHERE room=? AND kind='host' ORDER BY epoch DESC LIMIT 1",(room,)).fetchone()
            return dict(items=tl.summary(store,c,room,can),policy=tl.policy(c,room),manage=can,
                        head=row['head'],last_host=last['actor'] if last else None,last_seen=last['last_seen'] if last else None)

    @app.put(base+'/retention')
    def retention(room:str,body:Policy,user=Depends(auth)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            require_save(c,room,user)
            c.execute("DELETE FROM retention WHERE room=?",(room,))
            c.execute("INSERT INTO retention VALUES (?,?)",(room,json.dumps(body.model_dump())))
            audit(c,user['name'],'retention',room,body.model_dump())
        return body

    @app.post(base+'/versions/{vid}/pin')
    @app.post(base+'/versions/{vid}/discard')
    def protect(room:str,vid:str,body:dict,user=Depends(auth)):
        with store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            require_save(c,room,user)
            row=tl.history(c,room,time.time()).get(vid)
            if not row or not row['protected']:raise HTTPException(404)
            if body.get('discard') is True and row['candidate']:
                if row['held']:raise Conflict('副本正在下载')
                c.execute("UPDATE versions SET candidate=0 WHERE id=?",(vid,))
                c.execute("UPDATE editions SET kind='discarded' WHERE vid=?",(vid,))
                action='discard'
            elif type(body.get('pin'))==bool and not row['candidate']:
                if body['pin']:store._validate(json.loads(row['manifest']))
                c.execute("UPDATE editions SET pinned=? WHERE vid=?",(int(body['pin']),vid))
                action='pin' if body['pin'] else 'unpin'
            else:raise ValueError('无效操作')
            audit(c,user['name'],action,room,{'version':vid})
            tl.event(c,room,user['name'],action,time.time(),version=vid)
        return {'ok':True}

    @app.post(base+'/versions/{vid}/restore')
    def restore(room:str,vid:str,body:dict,user=Depends(auth)):
        with store.connect() as c:require_save(c,room,user)
        restored=store.restore(room,user['name'],vid,body.get('expected_head'),root=user['role']=='root',protected=True)
        with store.connect() as c:audit(c,user['name'],'restore',room,{'source':vid,'version':restored})
        return {'version':restored}

    @app.get(base+'/versions/{vid}/head')
    def historical(room:str,vid:str,user=Depends(auth)):
        with store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            require_save(c,room,user)
            row=tl.history(c,room,time.time()).get(vid)
            if not row or not row['protected']:raise HTTPException(404)
            manifest=json.loads(row['manifest'])
            store._validate(manifest)
            c.execute('DELETE FROM read_holds WHERE vid=?',(vid,))
            c.execute('INSERT INTO read_holds VALUES (?,?,?)',(vid,room,int(time.time())+3600))
            return dict(version=vid,manifest=manifest)

    @app.get(base+'/versions/{vid}/blobs/{digest}')
    def blob(room:str,vid:str,digest:str,user=Depends(auth)):
        with store.connect() as c:
            require_save(c,room,user)
            row=c.execute("""SELECT v.manifest FROM versions v JOIN read_holds h ON v.id=h.vid
              WHERE v.room=? AND v.id=? AND h.until_at>?""",(room,vid,time.time())).fetchone()
            if not row or digest not in tl.blocks(json.loads(row[0])):raise HTTPException(404)
            c.execute("UPDATE read_holds SET until_at=? WHERE vid=? AND until_at<?",(int(time.time())+3600,vid,int(time.time())+1800))
            return FileResponse(store.root/'blobs'/digest[:2]/digest)

    @app.get(base+'/messages')
    @app.post(base+'/messages')
    def messages(room:str,body:dict|None=None,user=Depends(participant)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            p=profile(c,user['name'])
            if not p['lab']:raise HTTPException(403,'请先开启世界留言簿')
            uid=p['uid']
            if body is not None:
                text=body.get('text','')
                if not isinstance(text,str) or not 1<=len(text.strip())<=500:raise ValueError('留言长度须为 1–500 字')
                pos=body.get('pos','')
                if not isinstance(pos,str) or (pos and not re.fullmatch(r'[\w:.-]{1,64}(?: -?\d{1,9}){3}',pos)):raise ValueError('坐标格式为 维度 X Y Z')
                c.execute("INSERT INTO notes VALUES (?,?,?,?,?)",(uuid.uuid4().hex,room,uid,int(time.time()*1000),json.dumps(dict(text=text.strip(),pos=pos),ensure_ascii=False)))
            rows=c.execute("""SELECT n.*,k.actor,p.avatar,p.nickname,r.note,a.role AS actor_role FROM notes n JOIN player_keys k ON k.uid=n.uid LEFT JOIN accounts a ON a.name=k.actor
                LEFT JOIN personal_profiles p ON p.actor=k.actor LEFT JOIN note_reads r ON r.uid=? AND n.id=r.note
                WHERE n.room=? ORDER BY n.stamp DESC LIMIT 200""",(uid,room)).fetchall()
            return [dict(id=r['id'],stamp=r['stamp'],actor=r['nickname'] or r['actor'],avatar=avatar_for_role(r['actor_role'],r['avatar']),
                         own=uid==r['uid'],unread=uid!=r['uid'] and r['note'] is None,**json.loads(r['detail'])) for r in rows]

    @app.post(base+'/messages/read')
    def mark(room:str,body:dict,user=Depends(participant)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            p=profile(c,user['name'])
            if not p['lab']:raise HTTPException(403)
            ids=body.get("ids")
            if not isinstance(ids,list) or not all(isinstance(key,str) for key in ids) or len(ids)>200:
                raise ValueError("无效留言列表")
            for key in set(ids):
                if c.execute("SELECT 1 FROM notes WHERE id=? AND room=?",(key,room)).fetchone():
                    c.execute("DELETE FROM note_reads WHERE uid=? AND note=?",(p['uid'],key))
                    c.execute("INSERT INTO note_reads VALUES (?,?)",(p['uid'],key))
        return {'ok':True}

    @app.delete(base+'/messages/{key}')
    def remove(room:str,key:str,user=Depends(participant)):
        with store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            p=profile(c,user['name'])
            if not p['lab'] or not c.execute("SELECT 1 FROM notes WHERE room=? AND id=? AND uid=?",(room,key,p['uid'])).fetchone():
                raise HTTPException(404)
            c.execute("DELETE FROM notes WHERE id=?",(key,))
            c.execute("DELETE FROM note_reads WHERE note=?",(key,))
        return {'ok':True}
