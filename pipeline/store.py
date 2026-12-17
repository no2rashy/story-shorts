"""The shared memory every agent reads and writes. Lives in data/ and is committed back to the repo."""
import json
from pathlib import Path

from .config import ROOT

DATA = ROOT / "data"


def path(name):
    DATA.mkdir(exist_ok=True)
    return DATA / name


def load(name, default):
    p = path(name)
    return json.loads(p.read_text()) if p.exists() else default


def save(name, obj):
    path(name).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def read_text(name, default=""):
    p = path(name)
    return p.read_text() if p.exists() else default


def append_text(name, line):
    p = path(name)
    with p.open("a") as f:
        f.write(line.rstrip() + "\n")
