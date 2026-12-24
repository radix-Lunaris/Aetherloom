"""Bounded, read-only discovery in the selected instance's saves directory.

MCsaves-sync scanner/level_info informed the layout and metadata fields.
This reader is original, bounded code; never walks region files or disks.
"""
import gzip,io,json,struct,zlib
from pathlib import Path

from .checkout import PREFIX, checkout_marker

MAX_LEVEL=16*1024*1024
MAX_NODES=2_000_000
MAX_DEPTH=64

class Reader:
    def __init__(self,data):self.data=data;self.pos=0;self.nodes=0
    def take(self,n):
        if n<0 or self.pos+n>len(self.data):raise ValueError('NBT数据不完整')
        value=self.data[self.pos:self.pos+n];self.pos+=n;return value
    def number(self,fmt):return struct.unpack('>'+fmt,self.take(struct.calcsize('>'+fmt)))[0]
    def text(self):
        data=self.take(self.number('H')).replace(b'\xc0\x80',b'\0')
        return data.decode('utf-8','surrogatepass').encode('utf-16-le','surrogatepass').decode('utf-16-le','replace')
    def payload(self,tag,depth=0,capture=True):
        self.nodes+=1
        if depth>MAX_DEPTH or self.nodes>MAX_NODES:raise ValueError('NBT结构过大或过深')
        if tag in (1,2,3,4,5,6):return self.number({1:'b',2:'h',3:'i',4:'q',5:'f',6:'d'}[tag])
        if tag==8:return self.text()
        if tag in (7,11,12):
            count=self.number('i');self.take(count*{7:1,11:4,12:8}[tag]);return None
        if tag==9:
            subtype=self.number('B');count=self.number('i')
            if count<0 or count>MAX_NODES:raise ValueError('NBT列表长度无效')
            if subtype==0 and count:raise ValueError('NBT列表标签无效')
            for _ in range(count):self.payload(subtype,depth+1,False)
            return None
        if tag==10:
            result={} if capture else None
            while True:
                subtype=self.number('B')
                if subtype==0:return result
                key=self.text()
                child_capture=(capture.get(key,False) if isinstance(capture,dict) else capture)
                value=self.payload(subtype,depth+1,child_capture)
                if result is not None and (not isinstance(capture,dict) or key in capture):
                    result[key]=value
        raise ValueError('未知NBT标签')

def level_info(path):
    path=Path(path)
    if path.is_symlink() or path.stat().st_size>4*1024*1024:raise ValueError('level.dat过大或是链接')
    raw=path.read_bytes()
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as source:data=source.read(MAX_LEVEL+1)
    elif raw[:2] in (b'x\x01',b'x\x9c',b'x\xda'):
        decoder=zlib.decompressobj();data=decoder.decompress(raw,MAX_LEVEL+1)
        if len(data)<=MAX_LEVEL and not decoder.eof:raise ValueError('level.dat压缩数据不完整')
    else:data=raw
    if len(data)>MAX_LEVEL:raise ValueError('level.dat解压后过大')
    reader=Reader(data)
    if reader.number('B')!=10:raise ValueError('世界元数据不是NBT复合根')
    reader.text()
    fields={"LevelName":True,"LastPlayed":True,"Version":{"Name":True},"version":True,
            "GameType":True,"Difficulty":True,"hardcore":True}
    root=reader.payload(10,capture={"Data":fields,**fields})
    value=root.get('Data',root)
    if not isinstance(value,dict):raise ValueError('世界Data字段无效')
    version=value.get('Version',{})
    if type(value.get('LastPlayed',0))!=int:raise ValueError('LastPlayed不是整数')
    return {'world_name':str(value.get('LevelName','')),'game_version':str(version.get('Name','')) if isinstance(version,dict) else str(version),
            'storage_version':value.get('version'),
            'gametype':{0:'生存',1:'创造',2:'冒险',3:'旁观'}.get(value.get('GameType'),'未知'),
            'difficulty':{0:'和平',1:'简单',2:'普通',3:'困难'}.get(value.get('Difficulty'),'未知'),
            'hardcore':bool(value.get('hardcore',False)),'last_played':int(value.get('LastPlayed',0))/1000}

def publication_needs_version_confirmation(metadata, expected):
    """Old Anvil saves may omit the Minecraft release name."""
    version=metadata['game_version']
    if version==expected:
        return False
    if not version:
        from .vanilla_control import supports_vanilla_control
        parts=expected.split('.')
        if (supports_vanilla_control(expected) and len(parts)>=2 and
            parts[0]=='1' and int(parts[1])<=8 and metadata.get('storage_version')==19133):
            return True
    raise ValueError(f'存档版本 {version or "未知"} 与游戏 {expected} 不同，请先在个人模式核对并保存为目标版本')

def migrate_publications(data):
    """Old publishers bound the original save. Migrate settings only."""
    groups=[data.get("room_bindings",{}),*data.get("instance_bindings",{}).values()]
    for group in groups:
        for room,binding in group.items():
            if not binding.get("world") or not binding.get("run") or not room.isalnum():
                continue
            old=Path(binding["world"])
            saves=Path(binding["run"])/"saves"
            if old.parent!=saves or old.name.casefold().startswith(("aetherloom-", PREFIX.casefold())) or checkout_marker(old):
                continue
            data.setdefault("published_sources",{})[str(old)]=room
            if (old/".aetherloom/pending-session.json").is_file():
                data.setdefault("legacy_recovery",{})[room]=binding.copy()
            binding["world"]=str(saves/("Aetherloom-"+room))


def managed_world(path, exclusions=(), published=None):
    path=Path(path)
    normalized=path.resolve()
    if any(normalized==Path(value).resolve() for value in exclusions):
        return True
    control=path/".aetherloom"
    if (path.name.casefold().startswith(("aetherloom-", PREFIX.casefold())) or
            (control/"pending-session.json").exists() or (control/"incomplete").exists()):
        return True
    marker=control/"cloud-world.json"
    if not marker.exists():
        return False
    # A marker alone never proves local origin. Require the old publication
    # binding, the same path and a matching room identifier.
    for source,room in (published or {}).items():
        if Path(source).resolve()==normalized and not marker.is_symlink():
            try:
                if marker.stat().st_size<=4096 and json.loads(marker.read_text(encoding="utf8"))=={"room":room}:
                    return False
            except (ValueError,OSError):
                pass
    return True


def discover(run, exclusions=(), published=None):
    run=Path(run).resolve();saves=run/'saves';found=[]
    if not saves.is_dir() or saves.is_symlink() or not saves.resolve().is_relative_to(run):return []
    for path in sorted(saves.iterdir())[:1000]:
        if path.is_symlink() or not path.is_dir() or not path.resolve().is_relative_to(saves.resolve()):continue
        if managed_world(path,exclusions,published):continue
        if not (path/'level.dat').is_file() and not (path/'level.dat_old').is_file():continue
        record={'path':str(path.resolve()),'folder':path.name,'world_name':path.name,'game_version':'','error':None}
        try:record.update(level_info(path/'level.dat'))
        except (OSError,ValueError,TypeError,struct.error,UnicodeError,zlib.error) as error:
            backup=path/'level.dat_old'
            try:
                record.update(level_info(backup))
                record['metadata_warning']='已使用 level.dat_old 备份元数据'
            except (OSError,ValueError,TypeError,struct.error,UnicodeError,zlib.error):
                record['error']='元数据无法读取：'+str(error)
        found.append(record)
    return sorted(found,key=lambda row:row.get('last_played',0),reverse=True)
