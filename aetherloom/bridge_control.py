"""Per-launch loopback control, isolated by a random capability."""
import json
from pathlib import Path
import secrets
import threading
import uuid
from urllib.parse import unquote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class BridgeControl:
    def __init__(self,world,identity,inspect=False,join=None,config_dir=None,game_name=None,backend='bridge',auth_mode='offline',adapter='1.20.1-forge',name_data=None,skins=False):
        self.world=Path(world).resolve();self.identity=identity
        self.game_name=game_name
        self.name_data=name_data
        self.token=secrets.token_urlsafe(32)
        self.ready=threading.Event();self.saved=threading.Event();self.unopened=threading.Event();self.stop=False;self.port=None
        self.error=None;self.world_players=None
        self.backend=backend;self.capabilities=set();self.component=None
        self.peer_identities={}
        self.skin_properties={}
        self.poll_count=0
        control=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def reply(self,status,data):
                body=json.dumps(data).encode();self.send_response(status)
                self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)))
                self.end_headers();self.wfile.write(body)
            def authorized(self):
                return secrets.compare_digest(self.headers.get('Authorization',''),'Bearer '+control.token)
            def do_GET(self):
                if not self.authorized():self.reply(403,{});return
                if self.path.startswith('/textures/'):
                    value = control.skin_properties.get(self.path.rsplit('/',1)[1])
                    self.reply(200, {'textures':value});return
                if self.path.startswith('/identity/by-uuid/'):
                    try:identity=str(uuid.UUID(self.path[len('/identity/by-uuid/'):]))
                    except ValueError:self.reply(400,{});return
                    match=next((p for p in control.peer_identities.values() if p['uuid']==identity),None)
                    self.reply(200,{'uuid':match['uuid'] if match else None});return
                if self.path.startswith('/identity/'):
                    name=unquote(self.path[len('/identity/'):]).lower()
                    self.reply(200,{'uuid':control.peer_identities.get(name,{}).get('uuid')});return
                control.poll_count+=1
                self.reply(200,{'stop':control.stop})
            def do_POST(self):
                if not self.authorized():self.reply(403,{});return
                try:
                    length=int(self.headers.get('Content-Length','0'))
                    if not 0<length<=16384:raise ValueError('Invalid size')
                    data=json.loads(self.rfile.read(length))
                    if Path(data['world']).resolve()!=control.world or data['uuid'].replace('-','')!=control.identity.replace('-',''):
                        raise ValueError('Wrong world or identity')
                    if control.error and data['event']!='error':raise ValueError('Control session has failed')
                    if data['event']=='capabilities':
                        from .game_control import CAPABILITIES
                        if control.backend!='agent' or data.get('protocol')!=1 or data.get('component')!='agent' or set(data.get('capabilities',[]))!=set(CAPABILITIES):raise ValueError('Unsupported control capabilities')
                        control.capabilities=set(data['capabilities']);control.component='agent'
                    elif data['event']=='ready':
                        if control.backend=='agent' and not control.capabilities:raise ValueError('Missing capabilities handshake')
                        port=int(data['port'])
                        if not ((inspect and port==0) or (not inspect and 1<=port<=65535)):raise ValueError('Invalid port')
                        control.port=port;control.ready.set()
                    elif data['event']=='saved' and not join and (
                            control.ready.is_set() or control.stop and (control.backend!='agent' or control.capabilities)):
                        control.saved.set()
                    elif data['event']=='unopened' and not join and control.stop and control.capabilities and not control.ready.is_set():
                        control.unopened.set()
                    elif data['event']=='joined' and join:
                        if control.backend=='agent' and not control.capabilities:raise ValueError('Missing capabilities handshake')
                        control.ready.set()
                    elif data['event']=='stats' and control.ready.is_set():
                        count=data.get('players')
                        if type(count)!=int or not 0<=count<=10000:raise ValueError('Invalid player count')
                        control.world_players=count
                    elif data['event']=='error':
                        from .diagnostics import safe
                        detail=safe(str(data.get('message','')))[:600]
                        control.error='游戏控制模块报告失败，禁止提交权威存档'+('：'+detail if detail else '；请查看游戏日志')
                    else:raise ValueError('Invalid lifecycle event')
                    self.reply(200,{'ok':True})
                except (ValueError,KeyError,TypeError):self.reply(400,{'ok':False})
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.config=Path(config_dir or self.world/'.aetherloom')/('bridge-'+secrets.token_hex(8)+'.json')
        self.config.parent.mkdir(parents=True,exist_ok=True)
        data={'endpoint':'http://127.0.0.1:'+str(self.server.server_port),
            'token':self.token,'world':str(self.world),'inspect':inspect,'identity':self.identity,'auth_mode':auth_mode,'adapter':adapter}
        if skins:data['skins']=True
        if join:data['join']=join
        if name_data:data['legacy_name']=name_data
        self.config.write_text(json.dumps(data),encoding='utf-8')

    def register_peer(self,identity):
        from .launcher import game_uuid, offline_uuid
        name=identity['name'].lower();value=str(uuid.UUID(game_uuid(identity['name'],identity['uuid'])))
        if self.name_data and (name!=identity['name'] or uuid.UUID(value).hex!=offline_uuid(name)):
            raise ValueError('旧版房间要求固定的小写离线名称及其默认UUID')
        if uuid.UUID(value)==uuid.UUID(self.identity) or self.game_name and name==self.game_name.lower():
            raise ValueError('Player不能使用当前Host的名称或UUID')
        for existing_name,existing in self.peer_identities.items():
            if existing_name!=name and existing['uuid']==value:raise ValueError('不同游戏名称不能共用同一个UUID')
            if existing_name==name and (existing['uuid']!=value or existing['actor']!=identity['actor']):raise ValueError('当前游戏会话不能变更身份归属')
        self.peer_identities[name]={'uuid':value,'actor':identity['actor']}

    def close(self):
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=2)
        self.config.unlink(missing_ok=True)
        self.config.with_suffix('.properties').unlink(missing_ok=True)
