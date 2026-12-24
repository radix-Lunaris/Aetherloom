"""Local management of server-confirmed retired checkouts. Never trust UI paths."""
import json
import os
import re
import secrets
import stat
import struct
import zipfile
import zlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .world_lock import closed_world
from .worlds import level_info

ROOM = re.compile(r"Aetherloom-([0-9a-f]{32})")


def plain(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("检测到链接或目录联接，已跳过")
    return info


def roots(data):
    """Enumerate registered games, isolated versions and explicit run paths."""
    found = {}
    def add(value, label=None):
        if not value or not Path(value).is_absolute():
            return
        try:
            run = Path(value).absolute()
            if stat.S_ISDIR(plain(run).st_mode) and run.resolve() == run:
                found.setdefault(run, label or run.name)
        except (ValueError, OSError, RuntimeError):
            pass

    for value in [data.get("root"), *data.get("game_roots", [])]:
        if not value or not Path(value).is_absolute():
            continue
        root = Path(value).absolute()
        add(root)
        versions = root / "versions"
        try:
            if root not in found or not stat.S_ISDIR(plain(versions).st_mode):
                continue
            for version in versions.iterdir():
                add(version, version.name)
                if version in found:
                    add(version / ".minecraft", version.name)
        except (ValueError, OSError):
            continue
    add(data.get("run"), data.get("version"))
    for key, profile in data.get("local_profiles", {}).items():
        add(profile.get("run"), key.split("|")[-1])
    for group in [data.get("room_bindings", {}), *data.get("instance_bindings", {}).values()]:
        for binding in group.values():
            add(binding.get("run"), binding.get("version"))
    return found


def identity(path, server):
    match = ROOM.fullmatch(path.name)
    if not match or path.parent.name != "saves" or path.resolve(strict=True) != path:
        raise ValueError("托管目录不匹配")
    control = path / ".aetherloom"
    marker = control / "cloud-world.json"
    for item in (path.parent, path, control):
        plain(item)
    info = plain(marker)
    if not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
        raise ValueError("无效的托管标记")
    data = json.loads(marker.read_text(encoding="utf8"))
    if not isinstance(data, dict) or data.get("room") != match[1] or data.get("server", server) != server:
        raise ValueError("存档标记与服务器不匹配")
    return match[1]


def retired(api, ids):
    ids = sorted(set(ids))
    result = set()
    for start in range(0, len(ids), 128):
        batch = ids[start:start+128]
        reply = api("/api/managed-worlds/retired", {"rooms": batch}, timeout=12)
        if not isinstance(reply, dict) or not isinstance(reply.get("retired"), list) or not all(
                isinstance(key, str) and key in batch for key in reply["retired"]):
            raise ValueError("云端未能确认已删除的存档")
        result.update(reply["retired"])
    return result


def files(path):
    """Snapshot the full tree and refuse junctions, symlinks and devices."""
    listing = {}
    def fail(exc):
        raise exc
    for base, dirs, names in os.walk(path, onerror=fail):
        for name in dirs + names:
            src = Path(base) / name
            info = plain(src)
            if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
                raise ValueError("不支持特殊文件")
            if src.name == "session.lock" and src.parent == path:
                continue
            listing[src.relative_to(path)] = (info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode)
    return listing


@dataclass
class Checkout:
    path: Path
    instance: str
    room: str
    listing: dict
    name: str
    pending: bool

    def size(self):
        return sum(item[1] for item in self.listing.values() if stat.S_ISREG(item[3]))

    def validate(self, api):
        if identity(self.path, api.url) != self.room or self.listing != files(self.path):
            raise ValueError("存档已变化，请重新扫描")


def scan(api, data, image):
    candidates, result, rows = {}, {}, []
    excluded = {Path(p).absolute() for p in data.get("published_sources", {})}
    for run, label in roots(data).items():
        saves = run / "saves"
        try:
            plain(saves)
            children = list(saves.iterdir())
        except (OSError, ValueError):
            continue
        for path in children:
            if path in excluded or not ROOM.fullmatch(path.name):
                continue
            try:
                candidates[path] = (label, identity(path, api.url))
            except (ValueError, OSError, RuntimeError):
                continue
    gone = retired(api, (room for _, room in candidates.values()))
    for path, (label, room) in candidates.items():
        if room not in gone:
            continue
        try:
            listing = files(path)
            title = ""
            for filename in ("level.dat", "level.dat_old"):
                try:
                    title = level_info(path / filename)["world_name"].strip()
                    if title:
                        break
                except (ValueError, OSError, TypeError, OverflowError, EOFError, struct.error, zlib.error):
                    continue
            if not any(Path(f) in listing for f in ("level.dat", "level.dat_old")):
                continue
            pending = any(Path(".aetherloom", f) in listing for f in ("pending-session.json", "incomplete"))
            item = Checkout(path, label, room, listing, title or label, pending)
            key = secrets.token_hex(16)
            cover = ""
            try:
                icon = path / "icon.png"
                if plain(icon).st_size <= 2**20:
                    cover = image(icon.read_bytes())
            except (OSError, ValueError):
                pass
            result[key] = item
            rows.append(dict(key=key, name=item.name, instance=label, room=room, size=item.size(),
                             path=str(path), cover=cover, pending=pending))
        except (ValueError, OSError):
            continue
    return result, rows


def archive(item, folder, progress):
    folder = Path(folder)
    if not folder.is_absolute() or not folder.is_dir() or folder.resolve() != folder or "saves" in (s.lower() for s in folder.parts):
        raise ValueError("请选择 saves 之外的现有导出目录")
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", f"{item.name[:48]} - {item.instance[:42]}").strip(". ")
    stem += datetime.now().strftime(" - %Y%m%d-%H%M%S")
    target = folder / (stem + ".zip")
    for index in range(2, 10000):
        if not target.exists():
            break
        target = folder / f"{stem} ({index}).zip"
    written, total = 0, max(1, item.size())
    with target.open("xb") as output:
        try:
            with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as dest:
                for rel, info in item.listing.items():
                    if not stat.S_ISREG(info[3]):
                        continue
                    if rel.parts[0] == ".aetherloom" and not (
                            item.pending and len(rel.parts) > 1 and rel.parts[1] in ("backups","staging","incomplete")):
                        continue
                    src = item.path / rel
                    plain(src)
                    with src.open("rb") as inp, dest.open(rel.as_posix(), "w", force_zip64=True) as out:
                        while chunk := inp.read(1024**2):
                            out.write(chunk)
                            written += len(chunk)
                            progress(.82 * written / total)
            output.flush()
            os.fsync(output.fileno())
            progress(.84)
            with zipfile.ZipFile(target) as check:
                if check.testzip() or not {"level.dat", "level.dat_old"}.intersection(check.namelist()):
                    raise ValueError("导出校验失败，已保留原存档")
        except Exception:
            output.close()
            target.unlink(missing_ok=True)
            raise
    return target


def process(api, item, folder, progress, *, discard_pending=False):
    if item.pending and not folder and not discard_pending:
        raise ValueError("有未提交或中断的进度，请先导出")
    if item.room not in retired(api, [item.room]):
        raise ValueError("云端未确认删除，已保留本地存档")
    item.validate(api)
    target = None
    with closed_world(item.path, require_level=False):
        if folder:
            target = archive(item, folder, progress)
            progress(.88)
            if item.room not in retired(api, [item.room]):
                raise ValueError("云端状态发生变化，已保留原存档")
        item.validate(api)
    staging = item.path.with_name(".aetherloom-retired-" + secrets.token_hex(16))
    item.path.rename(staging)
    try:
        plain(staging)
        if staging.resolve() != staging or files(staging) != item.listing:
            raise ValueError("存档已变化，请重新扫描")
        total = len(item.listing)
        # Keep control metadata until the last pass in case a locked file fails.
        order = sorted(item.listing, key=lambda p: (p.parts[0] == ".aetherloom", -len(p.parts)))
        for index, rel in enumerate(order):
            src = staging / rel
            info = plain(src)
            if stat.S_ISDIR(info.st_mode):
                src.rmdir()
            else:
                src.unlink()
            if index % 64 == 0:
                progress((.9 if folder else 0) + (.1 if folder else 1) * index / max(1, total))
        (staging / "session.lock").unlink(missing_ok=True)
        staging.rmdir()
    except Exception:
        if not item.path.exists() and staging.exists():
            staging.rename(item.path)
        raise
    progress(1)
    return str(target) if target else None
