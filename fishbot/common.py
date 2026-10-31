import json
import logging
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
CAPTURE_DIR = ROOT / "captures"
LOG_DIR = ROOT / "logs"


def load_config(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_setting(key, value, path=CONFIG_PATH):
    text = Path(path).read_text(encoding="utf-8")
    pattern = re.compile(rf'("{re.escape(key)}":\s*)(true|false|-?[\d.]+)')
    text, count = pattern.subn(lambda m: m.group(1) + json.dumps(value), text, count=1)
    if count:
        Path(path).write_text(text, encoding="utf-8")


def setup_logging(name):
    LOG_DIR.mkdir(exist_ok=True)
    logfile = LOG_DIR / f"{name}-{time.strftime('%Y%m%d')}.log"
    fmt = logging.Formatter("%(asctime)s.%(msecs)03d  %(message)s", "%Y-%m-%d %H:%M:%S")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handlers = [logging.FileHandler(logfile, encoding="utf-8")]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(fmt)
        root.addHandler(handler)
    return logfile
