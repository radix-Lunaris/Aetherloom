"""Metadata and opt-in updates for locally installed Minecraft mods."""
import hashlib
import json
from pathlib import Path
import re
import tempfile
import tomllib
import urllib.error
import urllib.request
import zipfile
from urllib.parse import urlsplit


def metadata(path):
    try:
        with zipfile.ZipFile(path) as archive:
            for name in ("fabric.mod.json", "quilt.mod.json", "META-INF/neoforge.mods.toml", "META-INF/mods.toml"):
                try:
                    entry = archive.getinfo(name)
                except KeyError:
                    continue
                if entry.file_size > 256 * 1024:
                    break
                data = archive.read(entry).decode("utf8")
                if name.endswith(".toml"):
                    row = tomllib.loads(data)["mods"][0]
                    return {"title":str(row.get("displayName",row.get("modId",path.name))),
                            "version":str(row.get("version","")),"id":str(row.get("modId",""))}
                value = json.loads(data)
                row = value["quilt_loader"] if name.startswith("quilt") else value
                return {"title":str(row.get("name",row.get("metadata",{}).get("name",path.name))),
                        "version":str(row.get("version","")),"id":str(row.get("id",""))}
    except (OSError, ValueError, KeyError, IndexError, TypeError, zipfile.BadZipFile):
        pass
    return {}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def open_request(url, body=None):
    request = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
              headers={"User-Agent":"radix-Lunaris/Aetherloom/1.0.0", "Content-Type":"application/json"})
    return urllib.request.build_opener(NoRedirect()).open(request, timeout=18)


def latest(path, environment):
    with path.open("rb") as source:
        current = hashlib.file_digest(source,"sha512").hexdigest()
    try:
        with open_request("https://api.modrinth.com/v2/version_file/"+current+"/update?algorithm=sha512",
                          {"loaders":[environment["loader"]],"game_versions":[environment["minecraft"]]}) as response:
            data = json.loads(response.read(1024*1024))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return {"status":"unlisted"}
        raise
    if any(row.get("hashes",{}).get("sha512")==current for row in data.get("files",[])):
        return {"status":"current"}
    file = next((row for row in data.get("files",[]) if row.get("primary")),None)
    if not file:
        return {"status":"unlisted"}
    return {"status":"update","source_hash":current,"version":str(data["version_number"]),
            "name":file["filename"],"url":file["url"],"digest":file["hashes"]["sha512"],"size":file["size"]}


def download(path, file):
    uri = urlsplit(file["url"])
    name = file["name"]
    size = file["size"]
    if (uri.scheme != "https" or uri.netloc != "cdn.modrinth.com" or Path(name).name != name
            or not name.endswith(".jar") or not 0 < size <= 350*1024**2
            or not re.fullmatch(r"[0-9a-f]{128}",file["digest"])):
        raise ValueError("Invalid Modrinth file metadata")
    with path.open("rb") as source:
        if hashlib.file_digest(source,"sha512").hexdigest()!=file["source_hash"]:
            raise ValueError("The installed JAR has changed. Check again.")
    destination = path.with_name(name+(".disabled" if path.name.endswith(".disabled") else ""))
    if destination.exists():
        raise ValueError("The target file already exists.")
    fd, temporary_name = tempfile.mkstemp(prefix=".aetherloom-",dir=path.parent)
    temporary = Path(temporary_name)
    import os
    try:
        with os.fdopen(fd,"wb") as target, open_request(file["url"]) as response:
            digest=hashlib.sha512()
            total=0
            while chunk:=response.read(1024**2):
                total+=len(chunk)
                if total>size:
                    raise ValueError("Modrinth file exceeds its declared size.")
                digest.update(chunk)
                target.write(chunk)
        if digest.hexdigest()!=file["digest"] or total!=size:
            raise ValueError("Downloaded JAR checksum does not match.")
        temporary.rename(destination)
        try:
            path.rename(path.with_name(path.name+".aetherloom-backup"))
        except OSError:
            destination.unlink()
            raise
    finally:
        temporary.unlink(missing_ok=True)
