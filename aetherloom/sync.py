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


def snapshot(world, store, progress=None, *, overlay=None):
    assert_no_reparse_points(world)
    world = Path(world).resolve()
    manifest = {}
    sources={}
    for path in sorted(world.rglob("*")):
        if path.is_symlink():
            raise ValueError("World symlinks are unsupported")
        if not path.is_file() or path.name == "session.lock":
            continue
        rel = path.relative_to(world).as_posix()
        if ".aetherloom" in path.relative_to(world).parts:
            continue
        sources[rel]=path
    if overlay:
        assert_no_reparse_points(overlay)
        for path in overlay.rglob("*"):
            rel=path.relative_to(overlay)
            if path.is_file() and path.name!="session.lock" and ".aetherloom" not in rel.parts:
                sources[rel.as_posix()]=path
    files=list(sources.values())
    total=sum(path.stat().st_size for path in files);done=0
    if progress:progress('hash',0,total)
    for rel,path in sources.items():
        before = path.stat()
        pieces = []
        full = hashlib.sha256()
        size = 256*1024 if path.suffix == ".mca" else 4*1024*1024
        offset = 0
        with path.open("rb") as f:
            while data := f.read(size):
                h = store.put_blob(data) if store is not None else hashlib.sha256(data).hexdigest()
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

def materialize(world, manifest, store, progress=None, *, read_piece=None):
    """Stage changed files and keep rollback data until verification finishes."""
    store._validate(manifest,check_blobs=read_piece is None)
    assert_no_reparse_points(world)
    world = Path(world).resolve()
    world.mkdir(parents=True,exist_ok=True)
    if (world/'.aetherloom/incomplete').exists():
        raise ValueError('上次存档替换未完成，需先从本地备份恢复，禁止覆盖恢复日志')
    staging = inside(world, ".aetherloom/staging/" + uuid.uuid4().hex)
    try:
        _replace_files(world, manifest, store, progress, read_piece, staging)
    finally:
        _remove_transaction_dir(world,staging)


def _remove_transaction_dir(world,path):
    if path.exists():
        if path.resolve()!=path or not path.is_relative_to(world/'.aetherloom'):
            raise ValueError("临时目录不安全")
        assert_no_reparse_points(path)
        shutil.rmtree(path)


def _replace_files(world,manifest,store,progress,read_piece,staging):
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
        if target.is_file() and target.stat().st_size==entry["size"] and file_hash(target)==entry["hash"]:
            done+=entry["size"]
            if progress:progress("assemble",done,total)
            continue
        temp = inside(staging,rel)
        temp.parent.mkdir(parents=True,exist_ok=True)
        full = hashlib.sha256()
        with temp.open("xb") as f:
            for _,_,h in entry["pieces"]:
                data = read_piece(h) if read_piece else inside(store.root/"blobs",h[:2]+"/"+h).read_bytes()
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
    created=[]
    try:
        if progress:progress('apply',0,len(staged))
        assert_no_reparse_points(world)
        for index,(temp,target) in enumerate(staged,1):
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():
                saved=inside(backup,target.relative_to(world).as_posix());saved.parent.mkdir(parents=True,exist_ok=True)
                if read_piece:
                    os.replace(target,saved)
                else:
                    shutil.copy2(target,saved)
            else:
                created.append(target)
            os.replace(temp,target)
            if progress:progress('apply',index,len(staged))
        # Keep displaced files until the new checkout passes verification.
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
                raise ValueError('替换后的文件校验失败')
    except Exception:
        # Never erase an unfinished journal if rollback itself is interrupted.
        assert_no_reparse_points(world)
        for target in created:
            target.unlink(missing_ok=True)
        for saved in sorted(backup.rglob("*")):
            if saved.is_file():
                os.replace(saved,inside(world,saved.relative_to(backup)))
        journal.unlink()
        _remove_transaction_dir(world,backup)
        raise
    journal.unlink()
    # Managed checkout rollback files exist only for the verified transaction.
    if read_piece:
        _remove_transaction_dir(world,backup)
