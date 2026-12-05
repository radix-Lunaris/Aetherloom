"""Explicit, stopped-world SHA-256 snapshots. No watcher or scheduled work."""
import hashlib
import os
from pathlib import Path
import uuid
import shutil
import stat
from .launcher import inside


def assert_no_reparse_points(world):
    """Reject symlinks, junctions and other reparse points before any world write."""
    world = Path(world)
    if not world.exists():
        return
    for path in (world, *world.rglob('*')):
        if path.is_symlink() or getattr(path.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('存档包含链接或重解析目录，禁止物化')


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as source:
        while data := source.read(4*1024*1024):
            digest.update(data)
    return digest.hexdigest()


def snapshot(world, store, progress=None):
    assert_no_reparse_points(world)
    world = Path(world).resolve()
    manifest = {}
    files=[]
    for path in sorted(world.rglob("*")):
        if path.is_symlink():
            raise ValueError("World symlinks are unsupported")
        if not path.is_file() or path.name == "session.lock":
            continue
        rel = path.relative_to(world).as_posix()
        if ".aetherloom" in path.relative_to(world).parts:
            continue
        files.append(path)
    total=sum(path.stat().st_size for path in files);done=0
    if progress:progress('hash',0,total)
    for path in files:
        rel=path.relative_to(world).as_posix()
        before = path.stat()
        pieces = []
        full = hashlib.sha256()
        size = 256*1024 if path.suffix == ".mca" else 4*1024*1024
        offset = 0
        with path.open("rb") as f:
            while data := f.read(size):
                h = store.put_blob(data)
                pieces.append([offset,len(data),h])
                offset += len(data)
                full.update(data)
                done+=len(data)
                if progress:progress('hash',done,total)
        after = path.stat()
        if (before.st_size,before.st_mtime_ns) != (after.st_size,after.st_mtime_ns):
            raise ValueError("World changed during snapshot")
        manifest[rel] = dict(size=offset,hash=full.hexdigest(),pieces=pieces)
    return manifest

def materialize(world, manifest, store, progress=None):
    """Stage all files before replacing; journal persists until all replacements finish."""
    store._validate(manifest)
    assert_no_reparse_points(world)
    world = Path(world).resolve()
    world.mkdir(parents=True,exist_ok=True)
    if (world/'.aetherloom/incomplete').exists():
        raise ValueError('上次存档替换未完成，需先从本地备份恢复，禁止覆盖恢复日志')
    staging = inside(world, ".aetherloom/staging/" + uuid.uuid4().hex)
    staged = []
    total=sum(entry['size'] for entry in manifest.values());done=0
    if progress:progress('assemble',0,total)
    targets = {}
    for rel in manifest:
        target = inside(world,rel)
        identity = os.path.normcase(str(target))
        if identity in targets:
            raise ValueError('清单中的多个路径解析到同一个目标')
        targets[identity] = rel
    for rel, entry in manifest.items():
        target = inside(world,rel)
        temp = inside(staging,rel)
        temp.parent.mkdir(parents=True,exist_ok=True)
        full = hashlib.sha256()
        with temp.open("xb") as f:
            for _,_,h in entry["pieces"]:
                data = inside(store.root/"blobs",h[:2]+"/"+h).read_bytes()
                f.write(data)
                full.update(data)
                done+=len(data)
                if progress:progress('assemble',done,total)
            f.flush()
            os.fsync(f.fileno())
        if full.hexdigest() != entry["hash"]:
            raise ValueError("File hash mismatch")
        staged.append((temp,target))
    journal = inside(world, ".aetherloom/incomplete")
    journal.parent.mkdir(parents=True,exist_ok=True)
    backup=inside(world,'.aetherloom/backups/'+uuid.uuid4().hex)
    journal.write_text(str(backup),encoding="utf-8")
    if progress:progress('apply',0,len(staged))
    assert_no_reparse_points(world)
    for index,(temp,target) in enumerate(staged,1):
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == hashlib.sha256(temp.read_bytes()).hexdigest():
            temp.unlink()
            if progress:progress('apply',index,len(staged))
            continue
        target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():
            saved=inside(backup,target.relative_to(world).as_posix());saved.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(target,saved)
        os.replace(temp,target)
        if progress:progress('apply',index,len(staged))
    # Exact checkout: removed files remain in a local recovery backup.
    for target in sorted(world.rglob('*')):
        rel=target.relative_to(world)
        if '.aetherloom' in rel.parts or target.name=='session.lock' or not target.is_file():continue
        if rel.as_posix() not in manifest:
            saved=inside(backup,rel.as_posix());saved.parent.mkdir(parents=True,exist_ok=True)
            os.replace(target,saved)
    assert_no_reparse_points(world)
    for rel,entry in manifest.items():
        target=inside(world,rel)
        if not target.is_file() or target.stat().st_size != entry['size'] or file_hash(target) != entry['hash']:
            raise ValueError('物化后的文件校验失败，恢复日志已保留')
    journal.unlink()

