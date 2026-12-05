"""Stream game output while redacting credentials across read boundaries."""
import threading
import re
from pathlib import Path

def collect(process,path,secrets):
    needles=[s.encode('utf-8') for s in secrets if s]
    keep=max((len(n) for n in needles),default=1)-1
    def run():
        pending=b''
        try:
            with path.open('wb') as output:
                while chunk:=process.stdout.read1(8192):
                    pending+=chunk
                    for needle in needles:pending=pending.replace(needle,b'[REDACTED]')
                    size=max(0,len(pending)-keep)
                    output.write(pending[:size]);output.flush();pending=pending[size:]
                for needle in needles:pending=pending.replace(needle,b'[REDACTED]')
                output.write(pending)
        finally:process.stdout.close()
    thread=threading.Thread(target=run,name='Aetherloom game log',daemon=True);thread.start()
    process.aetherloom_log_thread=thread
    return process

def forge_startup_failure(process):
    """Identify a fatal Forge loading overlay before the readiness timeout."""
    path = getattr(process, "aetherloom_log_path", None)
    if not path:
        return None
    try:
        with Path(path).open("rb") as stream:
            size = stream.seek(0, 2)
            stream.seek(max(0, size - 512 * 1024))
            text = stream.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    if not re.search(r"(?:\[|/)FATAL\]", text) or not re.search(r"Failed to complete lifecycle event|Crash report saved to", text):
        return None
    mixins = re.findall(r"Mixin apply failed ([^:\s]+):", text)
    cause = "，涉及 " + "、".join(sorted(set(mixins))[:3]) if mixins else ""
    return "Forge 在打开世界之前加载模组失败" + cause + "。请核对整合包模组及 Java 版本。游戏日志：" + str(path)
