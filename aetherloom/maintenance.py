"""Bounded idle-time collection of unreachable content-addressed world blocks."""
import asyncio
import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path


def collect(store, *, grace=3600, batch=1024, dry_run=False, verify=False):
    if grace<0 or batch<1:raise ValueError("Invalid GC limits")
    now=store.clock()
    result=dict(deleted=0,bytes_freed=0,unreferenced_bytes=0,protected_bytes=0,marked=0,skipped=False)
    with store.connect() as c:
        # Same cross-worker transaction lock as Host acquisition and commit.
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM rooms WHERE token IS NOT NULL AND expires>? LIMIT 1",(now,)).fetchone() or c.execute("SELECT 1 FROM recovery_uploads WHERE expires>? LIMIT 1",(now,)).fetchone():
            result["skipped"]=True
            return result
        rooms=c.execute("SELECT id,head FROM rooms").fetchall()
        room_ids={r["id"] for r in rooms}
        required={r["head"] for r in rooms if r["head"]}
        required.update(r["version"] for r in c.execute("SELECT room,version FROM retained_versions").fetchall() if r["room"] in room_ids)
        from .timeline import history
        for room in room_ids:
            for key,item in history(c,room,now).items():
                if item["protected"]:
                    required.add(key)
                elif not dry_run and item["kind"] not in ("discarded","retired"):
                    c.execute("UPDATE editions SET kind='retired' WHERE vid=?",(key,))
        versions=c.execute("SELECT id,room,manifest,candidate FROM versions").fetchall()
        protected={}
        found=set()
        for row in versions:
            if row["id"] not in required and not (row["candidate"] and row["room"] in room_ids):continue
            found.add(row["id"])
            for entry in json.loads(row["manifest"]).values():
                for _,size,digest in entry["pieces"]:
                    if not re.fullmatch("[a-f0-9]{64}",digest) or size<=0:raise ValueError("Invalid protected block")
                    if digest in protected and protected[digest]!=size:raise ValueError("Inconsistent block length")
                    protected[digest]=size
        if required-found:raise ValueError("Missing authoritative or recovery version; GC aborted")
        root=store.root/"blobs"
        if root.is_symlink():raise ValueError("Linked blob storage; GC aborted")
        # Fail closed before deleting anything if a protected file is missing.
        for digest,size in protected.items():
            path=root/digest[:2]/digest
            if path.is_symlink() or path.parent.is_symlink() or not path.is_file() or path.stat().st_size!=size:
                raise ValueError("Missing/corrupt protected block; GC aborted")
            if verify:
                with path.open("rb") as stream:
                    if hashlib.file_digest(stream,"sha256").hexdigest()!=digest:
                        raise ValueError("Protected block hash mismatch; GC aborted")
        result["protected_bytes"]=sum(protected.values())
        pending={r["digest"]:r["first_seen"] for r in c.execute("SELECT digest,first_seen FROM gc_pending").fetchall()}
        touched=0
        for path in sorted(root.glob("*/*")):
            if path.is_symlink() or path.parent.is_symlink():raise ValueError("Linked blob entry; GC aborted")
            digest=path.name
            if path.is_file() and re.fullmatch("[a-f0-9]{64}\\.[a-f0-9]{32}\\.tmp",digest) and now-path.stat().st_mtime>=max(3600,grace):
                if not dry_run and touched<batch:
                    size=path.stat().st_size;path.unlink();touched+=1
                    result["deleted"]+=1;result["bytes_freed"]+=size
                continue
            if not path.is_file() or not re.fullmatch("[a-f0-9]{64}",digest) or path.parent.name!=digest[:2]:continue
            if digest in protected:
                if digest in pending and not dry_run:c.execute("DELETE FROM gc_pending WHERE digest=?",(digest,))
                continue
            result["unreferenced_bytes"]+=path.stat().st_size
            if dry_run or touched>=batch:continue
            touched+=1
            if digest not in pending:
                c.execute("INSERT INTO gc_pending VALUES (?,?)",(digest,now))
                result["marked"]+=1
            first=pending.get(digest,now)
            # Grace is measured from becoming unreachable, not original file age.
            if now-first>=grace:
                size=path.stat().st_size
                path.unlink()
                c.execute("DELETE FROM gc_pending WHERE digest=?",(digest,))
                result["deleted"]+=1
                result["bytes_freed"]+=size
    return result


def prune_account_records(store):
    from .registration import prune
    with store.connect() as c:
        c.execute("BEGIN IMMEDIATE")
        prune(c, time.time())
        now = store.clock()
        c.execute("DELETE FROM ban_notices WHERE until_at<=?", (now,))
        c.execute("DELETE FROM ban_host_drains WHERE until_at<=?", (now,))


async def worker(store):
    while True:
        await asyncio.sleep(max(60,int(os.environ.get('AETHERLOOM_GC_INTERVAL','600'))))
        try:
            await asyncio.to_thread(prune_account_records,store)
            result=await asyncio.to_thread(collect,store,grace=max(0,int(os.environ.get('AETHERLOOM_GC_GRACE','3600'))))
            if result["deleted"]:
                logging.getLogger("aetherloom").info("Cloud GC reclaimed %s bytes in %s blocks",result["bytes_freed"],result["deleted"])
        except Exception:
            # No manifest or authority change is needed for GC. Retry next minute.
            logging.getLogger("aetherloom").exception("Cloud GC stopped without changing authority")
