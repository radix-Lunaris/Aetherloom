"""Readable local checkout paths with room identity stored inside the save."""
import json
import os
import re
import stat
import unicodedata
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from .world_lock import closed_world

ROOM_ID = re.compile(r"[a-f0-9]{32}")
LEGACY = re.compile(r"Aetherloom-([a-f0-9]{32})")
PREFIX = "Aetherloom - "
MARKER = ".aetherloom/cloud-world.json"


def plain(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("检测到链接或目录联接，已跳过")
    return info


def checkout_marker(path):
    """Accept named checkouts by marker. Legacy markers require the old exact path."""
    path = Path(path)
    try:
        if path.parent.name != "saves" or path.resolve(strict=True) != path:
            return None
        for directory in (path.parent, path, path / ".aetherloom"):
            if not stat.S_ISDIR(plain(directory).st_mode):
                return None
        marker = path / MARKER
        info = plain(marker)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
            return None
        data = json.loads(marker.read_text(encoding="utf8"))
        if not isinstance(data, dict) or not isinstance(data.get("room"), str) or not ROOM_ID.fullmatch(data["room"]):
            return None
        if "server" in data and not isinstance(data["server"], str):
            return None
        if data.get("kind") == "checkout" and data.get("server"):
            return data
        if "kind" not in data and path.name == "Aetherloom-" + data["room"]:
            return data
    except (OSError, ValueError, RuntimeError):
        pass
    return None


def display_name(value):
    name = str(value or "").strip()
    if not name or ROOM_ID.fullmatch(name.casefold()) or LEGACY.fullmatch(name):
        return "托管世界"
    return name[:100]


def unused_path(saves, title, date):
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", unicodedata.normalize("NFC", display_name(title)))
    safe = " ".join(safe.split())[:48].strip(" .") or "托管世界"
    stem = f"{PREFIX}{safe} - {date:%Y-%m-%d}"
    path = saves / stem
    number = 2
    while os.path.lexists(path):
        path = saves / f"{stem} ({number})"
        number += 1
    return path


def mark_checkout(path, room, server, title):
    control = path / ".aetherloom"
    control.mkdir(exist_ok=True)
    plain(control)
    record = dict(kind="checkout", room=room, server=server, name=display_name(title))
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf8", dir=control, delete=False) as output:
            temporary = Path(output.name)
            json.dump(record, output, ensure_ascii=False)
        temporary.replace(path / MARKER)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def validate_checkout(path, room, server):
    path = Path(path)
    if path.parent.name != "saves" or path.resolve() != path:
        raise ValueError("共享世界必须使用该实例下的托管目录")
    if not os.path.lexists(path):
        return
    marker = checkout_marker(path)
    if not marker or marker["room"] != room or marker.get("server", server) != server:
        raise ValueError("目录没有匹配的房间标记，禁止覆盖已有存档")


def checkout_path(run, room, server, title):
    if not ROOM_ID.fullmatch(room):
        raise ValueError("无效的房间 ID")
    saves = Path(run).resolve() / "saves"
    if os.path.lexists(saves) and (not stat.S_ISDIR(plain(saves).st_mode) or saves.resolve() != saves):
        raise ValueError("无法使用当前实例的 saves 目录")
    candidates = []
    if saves.is_dir():
        for path in saves.iterdir():
            if marker := checkout_marker(path):
                if marker["room"] == room and marker.get("server", server) == server:
                    candidates.append(path)
    if not candidates:
        return unused_path(saves, title, datetime.now())
    if len(candidates) > 1:
        raise ValueError("当前实例有多个匹配的托管副本，请先确认要保留的目录")
    existing = candidates[0]
    if not LEGACY.fullmatch(existing.name) or not server:
        return existing
    control = existing / ".aetherloom"
    if any((control / name).exists() for name in ("pending-session.json", "incomplete")):
        return existing
    date = datetime.fromtimestamp(existing.stat().st_mtime)
    if (existing / "level.dat").is_file():
        date = datetime.fromtimestamp((existing / "level.dat").stat().st_mtime)
    target = unused_path(saves, title, date)
    try:
        with closed_world(existing, require_level=False, read_only=True):
            # Add the new marker before renaming so an interrupted upgrade can retry.
            validate_checkout(existing, room, server)
            mark_checkout(existing, room, server, title)
        existing.rename(target)
        return target
    except (OSError, ValueError):
        # Preserve working or locked saves and retry on a later binding.
        return existing
