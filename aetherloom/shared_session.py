"""Managed Host/Player lifecycle; only Bridge-confirmed closed saves may commit."""
import asyncio
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid
from .bridge_control import BridgeControl
from .cloud import API,APIError,CloudWorld,LeaseGuard, lease_headers, retry_transfer
from .parallel import DEFAULT_TRANSFER_WORKERS
from .diagnostics import event
from .launcher import launch,offline_uuid,game_uuid
from .network import Network,verify_host_listener
from .world_lock import closed_world
from .runtime import hidden_process
from .environment import describe,validate
from .game_control import select_backend,agent_config,check_agent_package,validate_host_settings
from .vanilla_control import CALAMUS_VANILLA_RELEASES,FABRIC_114_RELEASES,name_data_identity


def assets():
    base=Path(getattr(sys,'_MEIPASS',Path(sys.executable).parent)) if getattr(sys,'frozen',False) else Path(__file__).resolve().parent.parent
    return base/'assets'


def repair(world,java,identity,saved=False,*,name_data=None,publishing=False):
    helper=assets()/'aetherloom-playerdata.jar'
    if not helper.is_file():raise ValueError('交付包缺少玩家数据辅助模块，禁止共享开服')
    operation='saved' if saved else 'prepare'
    if name_data:
        operation='publish-name' if publishing else operation+'-name'
    arguments=[java,'-Xmx128M','-jar',str(helper),operation,str(world),str(uuid.UUID(identity))]
    if name_data:
        arguments.append(name_data)
    with closed_world(world):
        result=subprocess.run(arguments,
            capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90,**hidden_process())
        if result.returncode:raise ValueError('玩家数据检查失败：'+(result.stderr or result.stdout).strip())


class SharedSession:
    def __init__(self,url,token,cache,room,binding,notify,confirm_recovery=False,game_accounts=None):
        self.api=API(url,token)
        self.cache=cache
        self.cloud=None
        self.room,self.binding,self.notify=room,binding,notify
        self.backend=None;self.name_data=None
        self.game_accounts=game_accounts;self.game_auth=None
        self.skin_service=None;self.local_skin=None;self.local_skin_profile=None;self.skin_enabled=False
        self.skin_metadata=None;self.peer_skins={};self.skin_role_uuid=None
        self.confirm_recovery=confirm_recovery;self.process=None;self.stop=False
        self.path_states={};self.data_states={}
        self.session_info={'room':room,'role':'待确认','phase':'created','mode':'AUTO','host':None,'epoch':None,'lan_port':None,'players':0,'message':'尚未开始连接'}
        self.start_timeout=max(120,min(1800,int(binding.get('launch_timeout',900))))
        def status(state):
            if not isinstance(state, dict):
                self.notify('network', {'channel':'network','stage':'忽略格式异常的连接事件'})
                return
            self.notify('network',state)
            session_id=state.get('session_id')
            if state.get('channel')!='data' or not isinstance(session_id,str):return
            self.data_states[session_id]=state
            peers={entry.get('peer') for entry in self.data_states.values()
                   if isinstance(entry,dict) and entry.get('switch_phase')!='ended'
                   and (entry.get('relay_ready') or entry.get('direct_ready')) and isinstance(entry.get('peer'),str)}
            if self.session_info['phase'] in ('ready','active'):
                phase='active' if peers or self.session_info['role']=='Player' else 'ready'
                self.state(phase,players=len(peers))
            path=state.get('active_path')
            if self.path_states.get(session_id)!=path:
                self.path_states[session_id]=path
                self.notify('status','联机路径：'+{'relay':'中继','direct':'已验证P2P直连','reconnecting':'正在重连','none':'通道已关闭'}.get(path,str(path)))
        self.network=Network(url,token,self.api,on_status=status)
        self.bridge=None;self.guard=None
        self.ban=None
        self.api.on_unauthorized=self.revoke

    def revoke(self, detail=None):
        if isinstance(detail,dict) and detail.get('code')=='account_banned':
            self.ban=detail
        self.stop=True

    def before_game(self):
        if self.stop:
            raise ValueError('已取消在线启动')
        if self.guard:
            self.guard.check()

    async def stop_banned_host(self):
        self.state('saving',message='账号已停用，正在安全保存世界')
        self.bridge.stop=True
        await self.network.close()
        deadline=time.monotonic()+90
        while not (self.bridge.saved.is_set() or self.bridge.unopened.is_set()):
            if self.bridge.error or self.process.poll() is not None or time.monotonic()>=deadline:
                raise ValueError('未确认游戏正常保存，本地进度已保留为待恢复')
            self.guard.check()
            await asyncio.sleep(.25)


    async def open_cache(self):
        self.cloud=await asyncio.to_thread(
            CloudWorld,self.api,self.cache,progress=lambda text:self.notify('status',text),
            on_progress=lambda state:self.notify('progress',state),
            workers=self.binding.get('transfer_workers',DEFAULT_TRANSFER_WORKERS))

    def state(self,phase,**fields):
        if phase=='complete':fields['world_players']=0
        self.session_info.update(fields,phase=phase)
        self.notify('session',dict(self.session_info))

    def report_game_stats(self):
        if self.bridge and self.bridge.world_players is not None and self.bridge.world_players!=self.session_info.get('world_players'):
            self.state(self.session_info['phase'],world_players=self.bridge.world_players)

    def game(self,**kwargs):
        b=self.binding
        if self.backend=='agent':
            kwargs.pop('bridge_file',None)
            open_world = False
            if kwargs.get('quick_play'):
                from .launcher import manifest, supports_quick_play
                environment = describe(b['root'], b['version'])
                # Open modded saves after the title screen is ready. Quick Play can
                # enter Forge's world flow while a large pack still reloads resources.
                modded = environment["loader"] != "vanilla"
                if modded or not supports_quick_play(manifest(Path(b['root']), b['version'])):
                    kwargs.pop('quick_play')
                    open_world = True
            kwargs.update(agent_jar=assets()/'aetherloom-agent.jar',agent_config=agent_config(self.bridge, open_world=open_world, host_presets=b.get("host_presets")))
        if self.skin_service:
            kwargs.update(skin_service=self.skin_service,authlib_jar=assets()/'authlib-injector.jar',
                          skin_identity=self.game_auth is not None)
        elif self.backend=='bridge' and self.game_auth and self.save_uuid()==self.game_auth.uuid:
            kwargs.update(game_auth=self.game_auth,authlib_jar=assets()/'authlib-injector.jar')
        process=launch(b['root'],b['version'],b['java'],b['name'],b['run'],int(b['memory']),options=b,custom_uuid=self.save_uuid(),before_start=self.before_game,managed=True,**kwargs)
        self.process=process;self.notify('process',process)
        return process

    def control(self,*args,**kwargs):
        environment=describe(self.binding['root'],self.binding['version'])
        control = BridgeControl(*args,backend=self.backend,adapter=environment['minecraft']+'-'+environment['loader'],name_data=self.name_data,skins=self.skin_enabled or bool(self.skin_service),**kwargs)
        if self.local_skin:
            control.skin_properties[str(uuid.UUID(self.save_uuid()))] = self.local_skin
        return control

    def save_uuid(self):
        return game_uuid(self.binding['name'], self.binding.get('save_uuid') or self.binding.get('uuid'))

    async def register_peer(self, identity):
        self.bridge.register_peer(identity)
        if not (self.skin_enabled or self.skin_service):
            return
        key = str(uuid.UUID(identity['uuid']))
        skin = identity.get('skin_uuid')
        if skin:
            if self.peer_skins.get(skin) is None:
                self.peer_skins[skin] = await asyncio.to_thread(self.load_skin, skin)
            self.bridge.skin_properties[key] = self.peer_skins[skin]
        else:
            self.bridge.skin_properties.pop(key,None)

    def load_skin(self, identity):
        from .game_accounts import skin_property
        try:
            value = skin_property(identity, metadata=self.skin_metadata)
        except (OSError, ValueError, KeyError, TypeError):
            self.notify('status', 'LittleSkin 皮肤查询失败，游戏继续使用默认皮肤')
            return None
        if not value:
            self.notify('status', 'LittleSkin 角色未返回已签名的皮肤')
        return value

    async def wait_for_historical_game_exit(self,version):
        if version not in CALAMUS_VANILLA_RELEASES | FABRIC_114_RELEASES:
            return
        deadline=time.monotonic()+30
        while self.process.poll() is None:
            if time.monotonic()>deadline:
                raise ValueError('游戏已报告保存，但旧版游戏进程仍未退出；保留存档以供恢复')
            if self.guard:
                self.guard.check()
            await asyncio.sleep(.25)

    async def prepare_account(self):
        if self.binding.get('game_account'):
            if not self.game_accounts:raise ValueError('缺少LittleSkin账号，请重新登录')
            b=self.binding
            self.game_auth=await asyncio.to_thread(self.game_accounts.refresh,b['game_account'],b.get('skin_name',b['name']),b.get('skin_role_uuid',b['uuid']))

    async def prepare_skins(self, *, host=False):
        from .game_accounts import skin_metadata
        if self.backend != 'agent' or self.name_data or (host and self.binding.get('host_presets',{}).get('official_auth')):
            return
        self.skin_enabled=True
        if key := self.binding.get("skin_account"):
            try:
                self.skin_role_uuid = self.game_accounts.public(key)["id"]
            except (ValueError, KeyError, AttributeError):
                self.notify("status", "LittleSkin 绑定不可用，继续使用离线角色")
        if self.game_auth:
            try:
                self.skin_metadata=self.game_auth.metadata
                self.skin_service=(self.game_auth.issuer,self.skin_metadata)
                self.local_skin=await asyncio.to_thread(self.load_skin,self.game_auth.uuid)
            except (OSError,ValueError,TypeError):
                self.notify('status','LittleSkin皮肤服务不可用，本次联机继续使用默认皮肤')
                self.skin_service=None
        elif self.skin_role_uuid:
            try:
                self.skin_metadata=await asyncio.to_thread(skin_metadata)
                # Skin profile UUID is only a texture lookup key. Agent maps
                # its signed property onto the selected offline game UUID.
                self.local_skin=await asyncio.to_thread(self.load_skin,self.skin_role_uuid)
            except (OSError,ValueError,TypeError):
                self.notify('status','LittleSkin皮肤服务不可用，本次联机继续使用默认皮肤')
                self.skin_metadata=None

    def install_control(self,run):
        if self.backend=='agent':
            check_agent_package(assets()/'aetherloom-agent.jar')
            return
        jar=assets()/'aetherloom-bridge-0.1.1.jar'
        if not jar.is_file():raise ValueError('交付包缺少Bridge')
        from .launcher import inside
        import zipfile,tomllib
        run=Path(run).resolve();mods=inside(run,'mods');mods.mkdir(exist_ok=True)
        old=inside(run,'mods/aetherloom-bridge-0.1.0.jar')
        if old.exists():
            # Preserve the previously installed managed Mod outside Forge's
            # active directory; two versions with the same Mod ID cannot load.
            try:
                with zipfile.ZipFile(old) as archive:
                    info=archive.getinfo('META-INF/mods.toml')
                    if info.file_size>65536:raise ValueError('Old Bridge metadata too large')
                    metadata=tomllib.loads(archive.read(info).decode('utf-8'))
                if not any(m.get('modId')=='aetherloom_bridge' for m in metadata.get('mods',[])):raise ValueError('Unrecognized old Bridge')
            except (OSError,ValueError,KeyError,zipfile.BadZipFile) as error:
                raise ValueError('旧版Bridge无法识别，请手动移出mods后重试') from error
            backup=inside(run,'.aetherloom/disabled-mods');backup.mkdir(parents=True,exist_ok=True)
            old.rename(backup/(old.name+'.'+uuid.uuid4().hex+'.disabled'))
        target=inside(run,'mods/'+jar.name)
        if not target.is_file() or target.read_bytes()!=jar.read_bytes():shutil.copy2(jar,target)

    async def prepare_java(self):
        if self.binding.get('java_mode')=='auto':
            from .runtime import find_runtimes,required_java,choose_java
            from .launcher import manifest
            b=self.binding
            self.notify('status','正在为共享实例自动选择 Java')
            required=required_java(manifest(Path(b['root']),b['version']))
            runtimes=await asyncio.to_thread(find_runtimes,b['root'],Path(self.cache).parent/'java',known=[b.get('java')])
            best=choose_java(runtimes,required)
            if not best:raise ValueError(f'共享实例需要 Java {required} x64，请先在本地游戏中下载推荐运行时')
            b['java']=best.path

    async def run(self):
        base='/api/rooms/'+self.room
        try:
            await self.open_cache()
            self.state('preflight',message='正在检查本地环境、账号权限和云端权威版本')
            self.backend=await asyncio.to_thread(select_backend,self.binding)
            self.notify('status','游戏控制：'+('Agent' if self.backend=='agent' else 'Bridge'))
            await self.prepare_java()
            environment=await asyncio.to_thread(describe,self.binding['root'],self.binding['version'])
            self.name_data=name_data_identity(self.binding,environment['minecraft'])
            await self.prepare_account()
            self.notify('status','正在核验房间权限和权威版本信息')
            items=await asyncio.to_thread(self.api,'/api/rooms')
            if not isinstance(items,list) or any(not isinstance(item,dict) for item in items):
                raise ValueError('服务器房间列表格式异常，请刷新客户端后重试')
            room=next((r for r in items if r['id']==self.room),None)
            if not room:raise ValueError('共享房间不存在')
            self.state('preflight',host=room.get('host'),mode=room.get('mode','AUTO'),epoch=room.get('epoch'))
            validate(environment,room.get('environment'),backend=self.backend)
            self.install_control(self.binding['run'])
            await asyncio.to_thread(self.api,base+'/join',{})
            head_info=await asyncio.to_thread(self.api,base+'/head')
            if not head_info.get('version'):raise ValueError('此房间尚未发布权威存档')
            self.notify('status','权威版本已确认 '+head_info['version'][:10]+'，正在确认 Host 身份')
            if room['host'] and room['expires']>time.time():
                if room['state']!='ready':raise ValueError('Host正在准备或上传，列表会自动更新，请稍后再在线启动')
                if self.binding.get('expected_epoch') and self.binding['expected_epoch']!=room['epoch']:
                    raise ValueError('原托管会话已结束，已取消等待')
                self.state('connecting',role='Player',message='发现现有Host，正在建立本地代理')
                await self.prepare_skins()
                identity=self.save_uuid()
                peer={'name':self.binding['name'],'uuid':identity}
                skin_uuid = self.game_auth.uuid if self.game_auth else self.skin_role_uuid
                # LittleSkin is only a texture lookup identity for this offline
                # game account. The Host fetches the signed texture and serves
                # it through Agent under the player's persistent save UUID.
                if skin_uuid:
                    peer['skin_uuid'] = skin_uuid
                port=await self.network.listen(self.room,peer)
                self.notify('status','已建立本地联机代理，正在启动加入游戏')
                b=self.binding
                jar=assets()/'aetherloom-bridge-0.1.1.jar'
                if self.backend=='bridge' and not jar.is_file():raise ValueError('交付包缺少Forge联机Bridge')
                self.bridge=self.control(b['world'],identity,join='127.0.0.1:'+str(port),config_dir=Path(b['run'])/'.aetherloom/control')
                self.state('loading',message='正在启动游戏；等待连接与身份确认')
                await asyncio.to_thread(self.game,bridge_file=self.bridge.config)
                deadline=time.monotonic()+self.start_timeout
                while not self.bridge.ready.is_set():
                    if self.bridge.error:raise ValueError(self.bridge.error)
                    if self.stop:return
                    if self.process.poll() is not None or time.monotonic()>deadline:raise ValueError('玩家未能自动加入，请查看游戏连接与身份握手日志')
                    await asyncio.sleep(.25)
                self._visit_epoch=room['epoch']
                self.state('active',message='已自动加入Host共享世界')
                self.notify('status','已自动加入共享世界')
                checked=0
                while self.process.poll() is None and not self.stop:
                    self.report_game_stats()
                    if self.bridge.error:raise ValueError(self.bridge.error)
                    if time.monotonic()-checked>5:
                        try:
                            await asyncio.to_thread(self.api,base+'/membership',timeout=5)
                            try:await asyncio.to_thread(self.api,base+'/visit',dict(epoch=self._visit_epoch),timeout=4)
                            except (ValueError,OSError):pass
                            current_rows=await asyncio.to_thread(self.api,'/api/rooms',timeout=5)
                            if not isinstance(current_rows,list) or any(not isinstance(item,dict) for item in current_rows):
                                raise TypeError('房间状态响应不是对象列表')
                            current=next((r for r in current_rows if r.get('id')==self.room),None)
                            if not current or current.get('epoch')!=room['epoch'] or current.get('expires',0)<=time.time() or current.get('state')!='ready':
                                self.state('ended',message='Host已结束，正在关闭当前Player游戏')
                                self.notify('status','Host会话已结束，联机通道已关闭；请等待保存后重新开始')
                                return
                        except APIError as error:
                            if error.status in (401,403,410):
                                raise ValueError('服务器已撤销本次联机会话：'+str(error)) from None
                            self.notify('status','游戏连接仍在运行，暂时无法刷新房间状态：'+str(error))
                        except (OSError,RuntimeError,TypeError,KeyError,IndexError) as error:
                            self.notify('status','游戏连接仍在运行，状态探测稍后重试：'+str(error))
                        checked=time.monotonic()
                    await asyncio.sleep(.5)
                self.state('complete',message='Player已退出，不上传共同世界')
                return
            if self.binding.get("join_only"):
                raise ValueError("原 Host 已离开，请重新点击在线启动")
            presets=self.binding.get("host_presets",{})
            b=self.binding
            run=Path(b['run']).resolve()
            world=run/'saves'/('Aetherloom-'+self.room)
            if world.resolve()!=world or world.parent!=run/'saves' or Path(b['world']).resolve()!=world:
                raise ValueError('共享世界必须使用专属托管目录，请重新绑定')
            marker=world/'.aetherloom/cloud-world.json'
            if marker.is_file():
                if json.loads(marker.read_text(encoding='utf8')).get('room')!=self.room:
                    raise ValueError('目标目录属于其他房间，禁止覆盖')
            elif (world/'level.dat').exists():
                raise ValueError('目标目录已有未标记世界，禁止覆盖')
            if (world/'.aetherloom/pending-session.json').exists() and not b.get("restart_from_head"):
                raise ValueError('此设备保留未处理的Host会话，请先检查恢复候选或确认使用云端版本')
            bridge_jar=assets()/'aetherloom-bridge-0.1.1.jar'
            if self.backend=='bridge' and not bridge_jar.is_file():raise ValueError('交付包缺少Forge游戏Bridge，禁止把空房间标记为就绪')
            if world.parent!=(Path(b['run']).resolve()/'saves'):
                raise ValueError('共享世界必须位于所选运行目录的saves下，请重新绑定')
            if self.stop:raise ValueError("已取消在线启动")
            self.notify('status','正在申请唯一 Host 租约')
            self.state('claiming',role='Host候选',message='正在原子申请唯一Host租约')
            claim = {'confirm_recovery': self.confirm_recovery}
            if reservation := self.binding.get('launch_reservation'):
                claim['reservation'] = reservation
            lease=await asyncio.to_thread(self.api,base+'/claim',claim)
            self.state('syncing',role='Host',epoch=lease['epoch'],message='租约已取得，正在同步权威世界')
            self.guard=LeaseGuard(self.api,self.room,lease)
            credentials=self.guard.lease
            headers=lease_headers(credentials)
            pending=world/'.aetherloom/pending-session.json'
            promoted=False
            created_pending=False
            try:
                presets=b['host_presets']=lease.get('host_presets',presets)
                host_limits=validate_host_settings(presets)
                if self.game_auth and presets.get('official_auth'):
                    raise ValueError('房间要求正版验证，当前离线身份无法托管')
                self.notify('status','正在校验并同步云端权威存档')
                head=await asyncio.to_thread(self.cloud.download,self.room,world,expected=lease['head'])
                if b.get("restart_from_head"):
                    pending.unlink(missing_ok=True)
                if self.stop:raise ValueError('已取消在线启动')
                if head!=lease['head']:raise ValueError('云端版本与租约基准不一致')
                identity=self.save_uuid()
                await self.prepare_skins(host=True)
                self.notify('status','权威存档同步完成，正在校验玩家数据并启动世界')
                await asyncio.to_thread(repair,world,b['java'],identity,name_data=self.name_data)
                if not self.name_data:
                    player_record = str(uuid.UUID(identity))+'.dat'
                    directories = (world/'playerdata', world/'players/data')
                    if not any((folder/player_record).is_file() for folder in directories):
                        self.notify('status','当前存档 UUID '+str(uuid.UUID(identity))+' 没有历史玩家记录，将使用新背包')
                if self.stop and not self.ban:
                    raise ValueError('已取消在线启动')
                self.bridge=self.control(world,identity,game_name=b['name'])
                pending.parent.mkdir(parents=True,exist_ok=True)
                pending.write_text(json.dumps({'room':self.room,'parent':head,'epoch':lease['epoch'],'identity':identity,'state':'loading'}),encoding='utf-8')
                created_pending=True
                self.guard.check()
                event('host.launch',room=self.room,epoch=lease['epoch'],version=environment['minecraft'],loader=environment['loader'],loader_version=environment['loader_version'],world=world)
                self.state('loading',message='正在加载指定世界，等待 Agent 与 LAN 就绪')
                if not self.ban:
                    try:
                        await asyncio.to_thread(self.game,quick_play=('Singleplayer',world.name),bridge_file=self.bridge.config)
                    except ValueError:
                        if not self.ban or self.process is not None:
                            raise
                deadline=time.monotonic()+self.start_timeout
                next_log_check=0
                while self.process and not self.ban and not self.bridge.ready.is_set():
                    if self.bridge.error:raise ValueError(self.bridge.error)
                    self.guard.check()
                    if environment["loader"] in ("forge","neoforge") and time.monotonic()>=next_log_check:
                        from .process_log import forge_startup_failure
                        next_log_check=time.monotonic()+2
                        failure=await asyncio.to_thread(forge_startup_failure,self.process)
                        if failure:raise ValueError(failure)
                    if self.stop:self.bridge.stop=True
                    code=self.process.poll()
                    if code is not None or time.monotonic()>deadline:
                        log_path=getattr(self.process,"aetherloom_log_path",None)
                        event("host.launch.failed",room=self.room,epoch=lease["epoch"],returncode=code,game_log=log_path,
                              component=self.bridge.component,polls=self.bridge.poll_count)
                        detail=f"游戏提前退出，返回码 {code:#010x}" if code is not None else "等待游戏报告 LAN 就绪超时"
                        raise ValueError(detail+"。本地数据已保留，请另存运行日志。"+(f" 游戏日志：{log_path}" if log_path else ""))
                    await asyncio.sleep(.25)
                host_task=None
                if self.process and not self.ban:
                    try:
                        self.notify('status','游戏已开放 LAN，正在验证本机联机端口')
                        await asyncio.to_thread(verify_host_listener,self.bridge.port)
                        if self.bridge.error:raise ValueError(self.bridge.error)
                        if self.bridge.saved.is_set() or self.process.poll() is not None:
                            raise ValueError('世界在联机就绪前已退出，本地存档保留')
                        self.guard.check()
                        await asyncio.to_thread(self.api,base+'/ready',dict(credentials,presets=presets,revision=lease.get('revision',0)))
                        promoted=True
                        if not self.ban:
                            host_task=self.network.spawn(self.network.host(self.room,self.bridge.port,on_identity=self.register_peer,
                                max_players=host_limits.get("players"),allowed_players=host_limits["allowlist"]))
                            self.state('ready',lan_port=self.bridge.port,message='Host世界与LAN已就绪，等待其他玩家连接；尚无隧道流时不会显示已中继或已直连')
                            self.notify('status','Host已就绪，正在等待其他玩家连接')
                        while not self.ban and not self.bridge.saved.is_set():
                            self.report_game_stats()
                            if self.bridge.error:raise ValueError(self.bridge.error)
                            self.guard.check()
                            if self.stop:self.bridge.stop=True
                            if self.process.poll() is not None:raise ValueError('Host未报告正常保存，保留本地待恢复数据，云端版本未改变')
                            await asyncio.sleep(.25)
                    except (ValueError,OSError):
                        if not self.ban:
                            raise
                if self.ban and self.process:
                    await self.stop_banned_host()
                if self.bridge.error:raise ValueError(self.bridge.error)
                self.state('saving',message='正在结束联机通道并归档存档')
                if host_task:
                    host_task.cancel()
                await self.network.close()
                await asyncio.to_thread(retry_transfer,self.api,base+'/uploading',credentials,headers=headers)
                self.state('uploading',message='等待文件锁释放并增量上传最终存档')
                self.notify('status','游戏已保存，正在等待存档关闭并上传')
                if self.process and not self.bridge.unopened.is_set():
                    await self.wait_for_historical_game_exit(environment['minecraft'])
                deadline=time.monotonic()+30
                while True:
                    try:
                        if self.process and not self.bridge.unopened.is_set():
                            await asyncio.to_thread(repair,world,b['java'],identity,True,name_data=self.name_data)
                        break
                    except ValueError as e:
                        if '仍被游戏占用' not in str(e) or time.monotonic()>deadline:raise
                        await asyncio.sleep(.25)
                self.guard.check()
                version=await asyncio.to_thread(self.cloud.upload,self.room,world,credentials,head)
                pending.unlink(missing_ok=True)
                self.state('complete',players=0,message='最终存档已确认上传，Host租约已释放')
                self.notify('status','最终存档上传成功，下一位玩家现在可以接管 · '+version[:10])
            except BaseException:
                if self.guard:await asyncio.to_thread(self.guard.close)
                if self.bridge:
                    self.bridge.stop=True
                    deadline=time.monotonic()+10
                    while self.process and self.process.poll() is None and not self.bridge.saved.is_set() and time.monotonic()<deadline:
                        await asyncio.sleep(.25)
                    if self.process and self.process.poll() is None and not self.bridge.saved.is_set():
                        self.notify('status','游戏尚未退出。请在游戏内关闭世界，本地进度已保留。')
                if not promoted and (self.process is None or not self.ban and self.process.poll() is not None):
                    try:
                        await asyncio.to_thread(self.api,base+'/cancel',credentials,headers=headers)
                        if self.process is None and created_pending:
                            pending.unlink(missing_ok=True)
                        self.notify('status','未就绪的 Host 租约已释放，可重试或检查本地存档')
                    except (OSError,ValueError) as cancel_error:
                        self.notify('status','启动未完成，租约将自动过期：'+str(cancel_error))
                raise
        except BaseException as error:
            self.state('failed',message=str(error) or '会话已取消；保留本地数据')
            raise
        finally:
            if getattr(self,'_visit_epoch',None):
                try:await asyncio.to_thread(self.api,base+'/visit',dict(epoch=self._visit_epoch,end=True),timeout=3)
                except (ValueError,OSError):pass
            if self.bridge and self.process and self.process.poll() is None:
                # Bridge performs normal disconnect/save, then exits Minecraft.
                self.bridge.stop=True
                deadline=time.monotonic()+(4 if self.ban and self.session_info['role']=='Player' else 15)
                while self.process.poll() is None and time.monotonic()<deadline:
                    await asyncio.sleep(.25)
                if self.process.poll() is None:
                    if self.ban:
                        self.notify('status','游戏未响应退出指令，正在结束进程；未确认的 Host 数据保留待恢复')
                        try:
                            self.process.terminate()
                            await asyncio.to_thread(self.process.wait,5)
                        except (OSError, subprocess.TimeoutExpired):
                            if self.process.poll() is None:
                                self.notify('status','无法结束游戏进程，请手动关闭；本地存档已保留')
                    else:
                        self.notify('status','游戏仍在结束，请等待；不会强杀可能正在保存的进程')
            await self.network.close()
            if self.guard:self.guard.close()
            if self.bridge:await asyncio.to_thread(self.bridge.close)
            if self.local_skin_profile:
                await asyncio.to_thread(self.local_skin_profile.close)
            if self.session_info['phase'] not in ('failed','complete','ended'):
                self.state('ended',players=0,message='共享会话已结束')


class OfflineInspection(SharedSession):
    """Keep the interrupted original; inspect a copy without publishing LAN."""
    async def run(self):
        await self.open_cache()
        self.backend=await asyncio.to_thread(select_backend,self.binding)
        environment=await asyncio.to_thread(describe,self.binding['root'],self.binding['version'])
        self.name_data=name_data_identity(self.binding,environment['minecraft'])
        self.state('inspection',role='离线恢复检查',message='不占Host、不建立LAN或隧道')
        await self.prepare_java()
        await self.prepare_account()
        source=Path(self.binding['world']).resolve()
        pending=source/'.aetherloom/pending-session.json'
        identity=self.save_uuid()
        import tempfile
        world=Path(tempfile.mkdtemp(prefix='Aetherloom-Recovery-',dir=source.parent))
        try:
            await self._inspect(source,world,pending,identity,environment)
        finally:
            # Only remove our private scratch world after the game has closed.
            if self.process and self.process.poll() is None and self.bridge and self.bridge.saved.is_set():
                try:
                    await asyncio.to_thread(self.process.wait,15)
                except subprocess.TimeoutExpired:
                    self.notify("status","游戏仍在使用检查目录，已保留检查副本")
            if world.exists() and (not self.process or self.process.poll() is not None):
                from .sync import assert_no_reparse_points
                if world.resolve()!=world or world.parent!=source.parent:
                    raise ValueError("检查副本目录异常，已保留")
                assert_no_reparse_points(world)
                await asyncio.to_thread(shutil.rmtree,world)

    async def _inspect(self,source,world,pending,identity,environment):
        preview=self.binding.get('preview')
        if preview:
            await asyncio.to_thread(self.cloud.download,self.room,world,preview)
            self.notify('status','正在预览版本副本，退出后不会上传')
        else:
            if not pending.is_file():raise ValueError('此绑定目录没有待恢复的Host会话')
            original=json.loads(pending.read_text(encoding='utf-8'))
            if original['identity']!=identity:raise ValueError('离线检查需要使用原Host的离线游戏身份')
            if original.get('candidate'):raise ValueError('恢复候选已上传，请等待审批')
            def copy():
                with closed_world(source):
                    if any(p.is_symlink() for p in source.rglob('*')):raise ValueError('恢复存档包含符号链接，拒绝复制')
                    shutil.copytree(source,world,dirs_exist_ok=True,ignore=shutil.ignore_patterns('session.lock','.aetherloom'))
            await asyncio.to_thread(copy)
        if preview:await asyncio.to_thread(repair,world,self.binding['java'],identity,name_data=self.name_data)
        self.notify('status','正在打开独立离线副本，不开 LAN、不占 Host')
        jar=assets()/'aetherloom-bridge-0.1.1.jar'
        if self.backend=='bridge' and not jar.is_file():raise ValueError('缺少游戏Bridge')
        self.install_control(self.binding['run'])
        self.bridge=self.control(world,identity,inspect=True)
        try:
            await asyncio.to_thread(self.game,quick_play=('Singleplayer',world.name),bridge_file=self.bridge.config)
            deadline=time.monotonic()+self.start_timeout
            while not self.bridge.ready.is_set():
                if self.bridge.error:raise ValueError(self.bridge.error)
                if self.process.poll() is not None or time.monotonic()>deadline:raise ValueError('离线检查未加载，原始数据已保留')
                await asyncio.sleep(.25)
            if not preview:self.notify('status','请检查恢复世界；正常保存退出后只上传恢复候选，等待管理员审批')
            while not self.bridge.saved.is_set():
                if self.bridge.error:raise ValueError(self.bridge.error)
                if self.stop:self.bridge.stop=True
                if self.process.poll() is not None:raise ValueError('检查副本未正常保存，不能上传候选')
                await asyncio.sleep(.25)
            if self.bridge.error:raise ValueError(self.bridge.error)
            await self.wait_for_historical_game_exit(environment['minecraft'])
            deadline=time.monotonic()+30
            while True:
                try:await asyncio.to_thread(repair,world,self.binding['java'],identity,True,name_data=self.name_data);break
                except ValueError as e:
                    if '仍被游戏占用' not in str(e) or time.monotonic()>deadline:raise
                    await asyncio.sleep(.25)
            if preview:
                self.state('complete',message='已结束历史预览，未改变云端版本')
                return
            candidate=await asyncio.to_thread(self.cloud.candidate,self.room,world,original.get('parent'))
            original['candidate']=candidate
            pending.write_text(json.dumps(original),encoding='utf-8')
            self.state('complete',message='恢复候选已上传，等待管理员审批')
            self.notify('status','恢复候选已上传，权威存档未改变；请Owner或实例管理员审批 · '+candidate[:12])
        finally:
            await asyncio.to_thread(self.bridge.close)
