"""Version identity, independent of a launcher's friendly profile name."""
import json
from pathlib import Path
import re
from .launcher import manifest


def game_flag(args, name):
    for i, value in enumerate(args):
        if not isinstance(value, str):
            continue
        if value == name and i + 1 < len(args) and isinstance(args[i + 1], str):
            return args[i + 1]
        if value.startswith(name + "="):
            return value[len(name)+1:]
    return None


def game_release(data):
    """Resolve a merged or renamed instance without guessing from its display name."""
    args = data.get("arguments", {}).get("game", [])
    release = game_flag(args, "--fml.mcVersion") or data.get("clientVersion")
    if release:
        return str(release)
    for lib in data.get("libraries", []):
        parts = lib.get("name", "").split(":")
        if len(parts) >= 3 and parts[:2] == ["net.minecraftforge", "forge"]:
            return parts[2].partition("-")[0]
    base = str(data.get("_client") or data.get("jar") or data.get("id") or "")
    if re.fullmatch(r"\d+\.\d+(?:\.\d+)?", base):
        return base
    # A loader or a mod patch may precede the game patch in merged HMCL profiles.
    for patch in data.get("patches") or []:
        if isinstance(patch, dict) and (patch.get("id") or patch.get("uid")) in ("game", "minecraft", "net.minecraft"):
            if patch.get("version"):
                return str(patch["version"])
    for lib in data.get("libraries", []):
        parts = lib.get("name", "").split(":")
        if (len(parts) >= 3 and parts[0] in ("net.fabricmc", "net.legacyfabric")
                and parts[1] == "intermediary" and re.fullmatch(r"1\.\d+(?:\.\d+)?", parts[2])):
            return parts[2]
    return base


def describe(root, version):
    return describe_manifest(manifest(Path(root), version), version)


def describe_manifest(data, version):
    args = data.get('arguments', {}).get('game', [])
    def flag(name):
        return game_flag(args, name)
    minecraft = game_release(data)
    loader, loader_version = 'vanilla', ''
    for lib in data.get('libraries', []):
        parts = lib.get('name', '').split(':')
        if len(parts) < 3: continue
        if parts[:2] == ['net.minecraftforge','forge']:
            loader = 'forge'
            # Forge publishes both game-version-prefixed coordinates
            # (1.20.1-47.4.22) and loader-only coordinates (47.4.22).
            # Some installers append a classifier after the loader version.
            coordinate_version = parts[2]
            game_prefix = minecraft + '-'
            if coordinate_version.startswith(game_prefix):
                coordinate_version = coordinate_version[len(game_prefix):]
            versions = re.findall(r'(?<!\d)(\d+(?:\.\d+){1,3})(?!\d)', coordinate_version)
            loader_version = versions[-1] if versions else coordinate_version
        elif parts[:2] == ['net.fabricmc','fabric-loader']:
            loader, loader_version = 'fabric', parts[2]
        elif parts[:2] == ['net.neoforged','neoforge']:
            loader, loader_version = 'neoforge', parts[2]
    if flag('--fml.forgeVersion'):
        loader, loader_version = 'forge', flag('--fml.forgeVersion')
    if flag('--fml.neoForgeVersion'):
        loader,loader_version='neoforge',flag('--fml.neoForgeVersion')
    if any(lib.get('name','').startswith('org.quiltmc:quilt-loader:') for lib in data.get('libraries',[])):
        loader='quilt';loader_version=next(lib['name'].split(':')[2] for lib in data['libraries'] if lib.get('name','').startswith('org.quiltmc:quilt-loader:'))
    # Some exported Forge profiles omit Forge's Maven coordinate and version
    # flags while retaining the Forge bootstrap class or profile name.
    if loader == 'vanilla':
        main_class = str(data.get('mainClass', ''))
        profile_name = str(data.get('id', version))
        if 'forge' in main_class.casefold() or re.search(r'(?:^|[-_ ])forge(?:[-_ ]|$)', profile_name, re.I):
            loader = 'forge'
            match = re.search(r'forge[-_ ]*(?:\d+(?:\.\d+){1,2}[-_ ])?(\d+(?:\.\d+){1,3})', profile_name, re.I)
            loader_version = flag('--fml.forgeVersion') or (match.group(1) if match else '')
    return {'minecraft': str(minecraft), 'loader': loader, 'loader_version': loader_version}


def encode(environment):
    return json.dumps(environment, separators=(',', ':'), sort_keys=True)


def decode(value):
    try:
        result = value if isinstance(value,dict) else json.loads(value)
        if isinstance(result,dict) and set(result) in ({'minecraft','loader','loader_version'},{'minecraft','loader','loader_version','authentication'}):
            if result.get('authentication','offline') not in ('offline','littleskin'):return None
            return {k:result[k] for k in ('minecraft','loader','loader_version')}
    except (ValueError, TypeError): pass
    match = re.fullmatch(r'(?:Minecraft\s+)?(\d+\.\d+(?:\.\d+)?)\s+[Ff]orge\s*(\d+\.\d+\.\d+)', value or '')
    if match: return {'minecraft':match[1], 'loader':'forge', 'loader_version':match[2]}
    return None


def authentication(value):
    if isinstance(value,str):
        try:value=json.loads(value)
        except (TypeError,ValueError):return 'offline'
    result=value.get('authentication','offline') if isinstance(value,dict) else 'offline'
    if result not in ('offline','littleskin'):raise ValueError('未知房间游戏认证模式')
    return result


def loader_family(environment):
    version=environment['loader_version']
    if environment['loader']=='forge':return str(version).split('.')[0]
    return version


def validate(local, remote,backend='bridge'):
    if backend=='agent':
        # Agent room matching deliberately ignores loader type, major and patch.
        # Runtime capabilities and save/identity barriers remain independent.
        try:value=json.loads(remote) if isinstance(remote,str) else remote
        except (ValueError,TypeError):value=remote
        if isinstance(value,dict):version=value.get('minecraft')
        elif isinstance(value,str):
            legacy=decode(value)
            version=legacy['minecraft'] if legacy else value.strip().removeprefix('Minecraft ')
        else:version=None
        valid=lambda v:isinstance(v,str) and bool(re.fullmatch(r'(?:\d+\.\d+(?:\.\d+)?(?:-(?:pre|rc)\d+)?|\d{2}w\d{2}[a-z])',v))
        if not valid(version) or not valid(local.get('minecraft')):
            raise ValueError('房间或本机缺少明确的Minecraft游戏版本，请补充版本声明后再绑定')
        if local['minecraft']!=version:
            raise ValueError('游戏版本不匹配：本机 '+local['minecraft']+'；房间 '+version)
        return
    expected = decode(remote)
    if expected is None:
        raise ValueError('房间缺少明确版本声明，请管理员在面板设置版本和加载器后再绑定')
    if any(local[k]!=expected[k] for k in ('minecraft','loader')) or loader_family(local)!=loader_family(expected):
        raise ValueError('游戏环境不匹配：本机 '+encode(local)+'；房间 '+encode(expected))
    family=(local['minecraft'],local['loader'],loader_family(local))
    if family==('1.20.1','forge','47'):return
    raise ValueError('Bridge模式需要1.20.1/Forge47；如需只按Minecraft版本匹配，请启用实验Agent并重新绑定')
