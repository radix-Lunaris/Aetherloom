"""Explicit closed-world cloud transfers, never a periodic world scanner."""
import hashlib
import json
from pathlib import Path
import threading
import http.client
import random
import shutil
import ssl
from tempfile import TemporaryDirectory
import time
import urllib.error
import urllib.request
from .store import Authority
from .checkout import mark_checkout, validate_checkout
from .launcher import inside
from .sync import snapshot, materialize, assert_no_reparse_points
from .world_lock import closed_world
from .diagnostics import event
from .transfer import TransferProgress
from .parallel import DEFAULT_TRANSFER_WORKERS,transfer,transfer_workers


class APIError(ValueError):
    def __init__(self,status,detail):
        self.status,self.detail=status,detail
        message=detail.get("message") if isinstance(detail,dict) else detail
        super().__init__(message if isinstance(message,str) else f"HTTP {status}")


def lease_headers(lease):
    return {'X-Lease': lease['token'], 'X-Epoch': str(lease['epoch'])}


class API:
    def __init__(self,url,token):
        self.url,self.token=url.rstrip('/'),token
        self.on_unauthorized=None

    def __call__(self,path,body=None,method=None,headers=None,raw=False,timeout=60):
        h={'X-Aetherloom-Version':__import__('aetherloom').__version__,'Authorization':'Bearer '+self.token,**(headers or {})}
        if isinstance(body,bytes):data=body
        elif body is not None:data=json.dumps(body).encode();h['Content-Type']='application/json'
        else:data=None
        request=urllib.request.Request(self.url+path,data=data,headers=h,method=method)
        started=time.monotonic()
        event('api.request',trace='/blobs/' in path,method=request.get_method(),path=path,bytes=len(data or b''))
        try:
            with urllib.request.urlopen(request,timeout=timeout) as response:
                result=response.read(4*1024*1024+1) if raw else json.load(response)
                if raw and len(result)>4*1024*1024:raise ValueError('下载数据块超过4MiB')
                event('api.response',trace='/blobs/' in path,method=request.get_method(),path=path,status=response.status,elapsed_ms=round((time.monotonic()-started)*1000))
                return result
        except urllib.error.HTTPError as e:
            event('api.error',method=request.get_method(),path=path,status=e.code)
            try:detail=json.load(e).get('detail',str(e))
            except (ValueError,TypeError,AttributeError):detail=str(e)
            if e.code==401 and self.on_unauthorized:
                self.on_unauthorized(detail)
            raise APIError(e.code,detail) from None


def transient(error):
    if isinstance(error,APIError):
        return error.status in {408,429,500,502,503,504}
    reason=getattr(error,"reason",error)
    if isinstance(reason,ssl.SSLCertVerificationError):
        return False
    if isinstance(reason,ssl.SSLError):
        return isinstance(reason,ssl.SSLEOFError) or reason.errno==ssl.SSL_ERROR_EOF
    return isinstance(reason,(ConnectionError,TimeoutError,
                               http.client.IncompleteRead,EOFError)) or (
        isinstance(error,urllib.error.URLError) and not isinstance(reason,ssl.SSLError))


def retry_transfer(api,path,*args,**kwargs):
    """Only for reads, digest-addressed PUTs and repeatable lease operations."""
    for attempt in range(5):
        try:
            return api(path,*args,**kwargs)
        except (OSError,APIError,http.client.IncompleteRead,EOFError) as error:
            if not transient(error):
                raise
            event("transfer.retry",path=path,attempt=attempt+1,error=type(getattr(error,"reason",error)).__name__)
            if attempt==4:
                raise ConnectionError("云存档传输中断，已重试 4 次。本地数据已保留，请检查网络后重试。") from error
            time.sleep((.45+.35*random.random())*2**attempt)


def read_part(source):
    path,offset,size=source
    with path.open("rb") as stream:
        stream.seek(offset)
        return stream.read(size)


class LeaseGuard:
    def __init__(self,api,room,lease):
        self.api,self.room=api,room
        self.lease={'token':lease['token'],'epoch':lease['epoch']}
        self.stopped=threading.Event();self.error=None
        self.last_renewed=time.monotonic()
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()

    def run(self):
        while not self.stopped.wait(5):
            try:
                result = retry_transfer(self.api,'/api/rooms/'+self.room+'/renew',self.lease,headers=lease_headers(self.lease),timeout=6)
                self.last_renewed=time.monotonic()
                if result.get('ban') and self.api.on_unauthorized:
                    self.api.on_unauthorized(result['ban'])
            except Exception as e:self.error=e;self.stopped.set();break

    def check(self):
        if time.monotonic()-self.last_renewed>45:
            raise ValueError('Host续租已超过保护时限，提前停止共享，保留本地数据')
        if self.error:raise ValueError('Host续租失败，保留本地数据并停止共享：'+str(self.error))

    def close(self):self.stopped.set();self.thread.join(timeout=2)


class CloudWorld:
    def __init__(self,api,cache,progress=None,on_progress=None,workers=DEFAULT_TRANSFER_WORKERS):
        self.api=api;self.cache=Authority(Path(cache));self.progress=progress or (lambda text:None);self.on_progress=on_progress
        self.workers=transfer_workers(workers)

    def upload(self,room,world,lease,parent,*,prepare=None):
        return self._upload(room,world,parent,lease=lease,prepare=prepare)

    def _upload(self,room,world,parent,lease=None,recovery=None,prepare=None):
        operation='recovery' if recovery else 'upload'
        report=TransferProgress(operation,self.on_progress)
        report.emit('hash',message='正在计算存档 SHA-256')
        world=Path(world).resolve()
        assert_no_reparse_points(world)
        had_lock=(world/'session.lock').exists()
        with TemporaryDirectory(dir=self.cache.root) as tmp, closed_world(world,read_only=True):
            # Only the repair helper's inputs need a private writable overlay.
            overlay=Path(tmp) if prepare else None
            if prepare:
                shutil.copy2(world/"level.dat",overlay/"level.dat")
                for folder in ("players","playerdata"):
                    if (world/folder).is_dir():
                        shutil.copytree(world/folder,overlay/folder)
                prepare(overlay)
            manifest=snapshot(world,None,overlay=overlay,progress=lambda stage,done,total:report.emit(stage,done,total,0,35,message='计算存档 SHA-256'))
            sources={}
            for rel,entry in manifest.items():
                path=overlay/rel if overlay and (overlay/rel).is_file() else world/rel
                for offset,size,h in entry["pieces"]:
                    sources.setdefault(h,(path,offset,size))
            sizes={piece[2]:piece[1] for entry in manifest.values() for piece in entry['pieces']}
            hashes=sorted(sizes);missing=[];base='/api/rooms/'+room
            for offset in range(0,len(hashes),4096):
                scope={'recovery':recovery} if recovery else {'lease':lease}
                batch=hashes[offset:offset+4096]
                result=retry_transfer(self.api,base+'/missing',dict(scope,hashes=batch),headers=lease_headers(lease) if lease else None)['missing']
                if not set(result).issubset(batch):raise ValueError('服务器缺失块响应无效')
                missing.extend(result)
                report.emit('compare',min(offset+4096,len(hashes)),len(hashes),35,40,'blocks','比对云端缺失块')
            total=sum(sizes[h] for h in missing);sent=0
            report.emit('transfer',0,total,40,95,message='增量上传',workers=self.workers if total else None)
            def upload_block(h):
                data=read_part(sources[h])
                if hashlib.sha256(data).hexdigest()!=h:
                    raise ValueError("上传期间本地存档发生变化，已中止提交")
                headers={'X-Recovery':recovery} if recovery else lease_headers(lease)
                retry_transfer(self.api,base+'/blobs/'+h,data,method='PUT',headers=headers)
                return len(data)
            for size in transfer(missing,upload_block,self.workers):
                sent+=size;report.emit('transfer',sent,total,40,95,message='增量上传',workers=self.workers)
            if not had_lock and (world/"session.lock").exists():
                raise ValueError("发布时原世界被打开，请关闭游戏后重试")
            report.emit('commit',1,1,95,99,'steps','正在验证并提交云端版本')
            if recovery:version=self.api(base+'/recoveries',dict(ticket=recovery,parent=parent,manifest=manifest))['candidate']
            else:
                # Commit consumes the lease. If its reply is lost, check the
                # authoritative manifest before retrying the same guarded write.
                for attempt in range(3):
                    try:
                        version=self.api(base+'/commit',dict(lease,parent=parent,manifest=manifest),headers=lease_headers(lease))['version']
                        break
                    except (OSError,APIError,http.client.IncompleteRead,EOFError) as error:
                        if not transient(error) and not (attempt and getattr(error,'status',0)==409):
                            raise
                        head=retry_transfer(self.api,base+'/head')
                        if head['version']!=parent and head['manifest']==manifest:
                            version=head['version']
                            break
                        if head['version']!=parent or attempt==2:
                            raise ValueError("云端提交未确认，本地进度已保留，请检查世界时间线") from error
                        time.sleep(1+attempt)
            report.finish('恢复候选上传完成' if recovery else '权威存档提交成功')
            return version

    def download(self,room,world,version=None,*,expected=None,checkout_name=None):
        with TemporaryDirectory(dir=self.cache.root) as tmp:
            return self._download(room,world,version,expected,Path(tmp),checkout_name)

    def _download(self,room,world,version,expected,tmp,checkout_name):
        report=TransferProgress('download',self.on_progress)
        report.emit('metadata',message='正在获取权威版本清单')
        base='/api/rooms/'+room+('/versions/'+version if version else '')
        result=retry_transfer(self.api,base+'/head')
        if expected is not None and result['version']!=expected:
            raise ValueError('云端版本与租约基准不一致')
        if result['version'] is None:raise ValueError('此房间尚未发布共同存档，请由所有者先发布')
        if 'level.dat' not in result['manifest']:
            raise ValueError('云存档清单缺少 level.dat，拒绝替换本地存档')
        self.cache._validate(result['manifest'],check_blobs=False)
        sizes={p[2]:p[1] for e in result['manifest'].values() for p in e['pieces']}
        world=Path(world)
        server = getattr(self.api, "url", None)
        if checkout_name is not None:
            validate_checkout(world, room, server)
        assert_no_reparse_points(world)
        total=sum(sizes.values());checked=0;missing=[]
        # Reuse matching pieces from an existing checkout even after its cache
        # was cleared. No local bytes are trusted without the manifest hash.
        local_sources={}
        for rel,entry in result['manifest'].items():
            target=inside(world,rel)
            if not target.is_file():continue
            for offset,size,digest in entry['pieces']:
                local_sources.setdefault(digest,(target,offset,size))
        for h in sorted(sizes):
            valid=False
            if h in local_sources:
                try:
                    valid=hashlib.sha256(read_part(local_sources[h])).hexdigest()==h
                except OSError:
                    pass
            if not valid:missing.append(h)
            checked+=sizes[h];report.emit('verify',checked,total,5,20,message='校验本地数据块 SHA-256')
        transfer_total=sum(sizes[h] for h in missing);received=0
        report.emit('transfer',0,transfer_total,20,70,message='增量下载',workers=self.workers if transfer_total else None)
        def download_block(h):
            data=retry_transfer(self.api,base+'/blobs/'+h,raw=True)
            if len(data)!=sizes[h] or hashlib.sha256(data).hexdigest()!=h:raise ValueError('云端数据块校验失败')
            (tmp/h).write_bytes(data)
            return len(data)
        for size in transfer(missing,download_block,self.workers):
            received+=size
            report.emit('transfer',received,transfer_total,20,70,message='增量下载',workers=self.workers)
        def progress(stage,done,total):
            report.emit(stage,done,total,70 if stage=='assemble' else 90,90 if stage=='assemble' else 99,
                        'bytes' if stage=='assemble' else 'files','重建并验证文件' if stage=='assemble' else '安全替换世界文件')
        if checkout_name is not None and not world.exists():
            world.mkdir(parents=True)
            mark_checkout(world, room, server, checkout_name)
        else:
            if checkout_name is not None:
                validate_checkout(world, room, server)
            world.mkdir(parents=True,exist_ok=True)
        has_level=(world/'level.dat').is_file()
        if not has_level and any(p.name not in ('.aetherloom','session.lock') for p in world.iterdir()):
            raise ValueError('目标目录非空且不是Minecraft世界，拒绝覆盖')
        from collections import Counter
        downloaded=set(missing)
        uses=Counter(h for entry in result['manifest'].values() for _,_,h in entry['pieces'] if h in downloaded)
        def piece(h):
            if h not in downloaded:
                return read_part(local_sources[h])
            data=(tmp/h).read_bytes()
            uses[h]-=1
            if not uses[h]:
                (tmp/h).unlink()
            return data
        with closed_world(world,require_level=has_level):
            materialize(world,result['manifest'],self.cache,progress=progress,read_piece=piece)
            if checkout_name is not None:
                mark_checkout(world, room, server, checkout_name)
            else:
                control=world/".aetherloom"
                control.mkdir(exist_ok=True)
                marker={"room":room}
                if server:
                    marker["server"]=server
                (control/"cloud-world.json").write_text(json.dumps(marker),encoding="utf8")
        report.finish('权威存档校验与下载完成')
        return result['version']

    def candidate(self,room,world,parent):
        ticket=self.api('/api/rooms/'+room+'/recoveries/start',{})['ticket']
        return self._upload(room,world,parent,recovery=ticket)
