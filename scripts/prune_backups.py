"""Keep bounded, verified deployment rollback backups. Never touches world volumes."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess


def prune(root,keep=2,apply=False):
    root=Path(root)
    if not root.is_absolute() or root.is_symlink() or root.resolve()!=root or keep<1:
        raise ValueError("Unsafe backup root or retention count")
    required=("world-data.tgz","source-config.tgz","aetherloom.sql","metadata-before.sha256","metadata-after.sha256")
    complete=[]
    for folder in root.iterdir():
        if folder.is_symlink():raise ValueError("Linked backup entry")
        if not folder.is_dir():continue
        if all((folder/name).is_file() and not (folder/name).is_symlink() for name in required):
            if (folder/"metadata-before.sha256").read_bytes()==(folder/"metadata-after.sha256").read_bytes() and (folder/"aetherloom.sql").stat().st_size:
                complete.append(folder)
    complete.sort(key=lambda p:(p/"metadata-after.sha256").stat().st_mtime_ns,reverse=True)
    kept,targets=complete[:keep],complete[keep:]
    if apply and targets:
        for folder in kept:
            signature={name:[(folder/name).stat().st_size,(folder/name).stat().st_mtime_ns] for name in required}
            marker=folder/".retention-verified.json"
            try:verified=json.loads(marker.read_text())==signature
            except (OSError,ValueError):verified=False
            if not verified:
                for name in ("world-data.tgz","source-config.tgz"):
                    subprocess.run(["tar","-tzf",str(folder/name)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,check=True)
                marker.write_text(json.dumps(signature))
    total=0
    for folder in targets:
        if folder.resolve().parent!=root or folder.is_symlink():raise ValueError("Backup target escaped root")
        for path in folder.rglob("*"):
            if path.is_symlink():raise ValueError("Linked backup content")
            if path.is_file():total+=path.stat().st_size
    if apply:
        for folder in targets:shutil.rmtree(folder)
    return dict(kept=[p.name for p in kept],removed=[p.name for p in targets] if apply else [],planned=[p.name for p in targets],bytes_reclaimed=total if apply else 0)


if __name__=="__main__":
    import fcntl
    parser=argparse.ArgumentParser()
    parser.add_argument("--root",default="/opt/aetherloom/backups")
    parser.add_argument("--keep",type=int,default=2)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    root=Path(args.root)
    if root.is_symlink() or not root.is_absolute() or root.resolve()!=root:raise SystemExit("Unsafe backup root")
    with (root/".retention.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        print(json.dumps(prune(root,args.keep,args.apply)))
