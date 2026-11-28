"""Detailed, bounded client event log. Never accept request bodies or tokens."""
import logging
from logging.handlers import TimedRotatingFileHandler
import re
from pathlib import Path

TRACE=5
logging.addLevelName(TRACE,"TRACE")
LEVELS={"TRACE":TRACE,"DEBUG":logging.DEBUG,"INFO":logging.INFO,"WARNING":logging.WARNING,"ERROR":logging.ERROR}

logger = logging.getLogger('aetherloom.client')
logger.setLevel(logging.DEBUG)
logger.propagate=False
logger.addHandler(logging.NullHandler())

def setup(directory):
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handler = TimedRotatingFileHandler(directory/'client.log', when='midnight', backupCount=5, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        for old in list(logger.handlers):
            logger.removeHandler(old);old.close()
        logger.addHandler(handler)
    except OSError: pass

def safe(message):
    return re.sub(r'(?i)(bearer\s+|(?:token|password|resume|punch_key|secret)[\s\"\x27]*[:=][\s\"\x27]*)([^\s,}\"\x27]+)', r'\1[REDACTED]', str(message))

def configure(level):
    logger.setLevel(LEVELS.get(level,logging.DEBUG))


def export_log(destination,directory,game_log=None):
    files=sorted(directory.glob("client.log.????-??-??"))[-5:]
    files.append(directory/"client.log")
    if game_log:
        files.append(Path(game_log))
    destination=Path(destination).resolve()
    if any(destination==path.resolve() for path in files):
        raise ValueError("请选择不同于原日志的保存位置")
    with destination.open("w",encoding="utf8") as output:
        for path in files:
            if not path.is_file():
                continue
            output.write(f"\n===== {path.name} =====\n")
            with path.open("r",encoding="utf8",errors="replace") as source:
                for line in source:
                    output.write(safe(line))


def event(code, *, trace=False, **fields):
    level=TRACE if trace else logging.DEBUG
    if not logger.isEnabledFor(level):
        return
    logger.log(level,'EVENT code=%s %s', code, ' '.join(f'{k}={safe(v)!r}' for k,v in fields.items()))

def close():
    for handler in list(logger.handlers):
        logger.removeHandler(handler);handler.close()
