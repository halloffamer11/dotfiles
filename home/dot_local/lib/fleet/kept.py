"""Lose no hand edit: remember what the Belt installed, and save what it replaces.

A skill or an MCP entry that is still as the Belt left it can be replaced. Any other
version is a person's, so a copy goes to ~/.local/state/fleet/replaced first.
"""
import contextlib
import datetime
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from declarations import HOME, SKILL_DIRS

STATE = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "fleet"
REPLACED = STATE / "replaced"
RECORD = STATE / "installed.json"


def load():
    try:
        return {"mcp": {}, "skills": {}, **json.loads(RECORD.read_text())}
    except (OSError, ValueError):
        return {"mcp": {}, "skills": {}}  # then each version counts as a person's


def store(record):
    STATE.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=STATE, delete=False) as stream:
        json.dump(record, stream)
    os.replace(stream.name, RECORD)


def folder():
    """A new private folder. MCP entries can hold credentials."""
    REPLACED.mkdir(parents=True, exist_ok=True)
    REPLACED.chmod(0o700)
    return Path(tempfile.mkdtemp(prefix=datetime.datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=REPLACED))


def say(what, where):
    print(f"{what}: replaced a version that the Belt did not install. A copy is in {where}", file=sys.stderr)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def save_mcp(harness, name, entry):
    """Call before the entry is replaced."""
    if load()["mcp"].get(f"{harness}/{name}") != digest(entry):
        path = folder() / f"{harness}-mcp-{name}.json"
        path.write_text(json.dumps({name: entry}, indent=2, default=str) + "\n")
        say(f"{harness} MCP {name}", path)


def record_mcp(harness, name, entry):
    record = load()
    record["mcp"][f"{harness}/{name}"] = digest(entry)
    store(record)


def tree(path):
    if path.is_symlink() or not path.is_dir():
        return None
    files = {}
    for item in sorted(path.rglob("*")):
        if item.is_symlink():
            files[str(item.relative_to(path))] = os.readlink(item)
        elif item.is_file():
            files[str(item.relative_to(path))] = hashlib.sha256(item.read_bytes()).hexdigest()
    return digest(files)


@contextlib.contextmanager
def skills_guard(names=None):
    """Put this around a skills CLI call. `names`: the skills it installs. None: it updates any skill."""
    def present():
        """Real folders only: the CLI links some Harnesses to its one copy."""
        return {p: tree(p) for folders in SKILL_DIRS.values() for folder in folders
                for p in sorted((HOME / folder).glob("*"))
                if not p.is_symlink() and p.is_dir() and (names is None or p.name in names)}

    def identity(path):
        return path.stat().st_ino, path.stat().st_ctime_ns

    known = load()["skills"]
    before = present()
    folders = {p: identity(p) for p in before}
    STATE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=STATE) as temp:
        copies = {}
        for number, (path, state) in enumerate(before.items()):
            if known.get(str(path.relative_to(HOME))) != state:
                copies[path] = Path(temp) / str(number)
                shutil.copytree(path, copies[path], symlinks=True)
        try:
            yield
        finally:
            kept = None
            for path, copy in copies.items():
                if tree(path) != before[path]:
                    kept = kept or folder()
                    target = kept / path.relative_to(HOME)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(copy, target)
                    say(f"Skill {path.name}", target)
            record = load()
            for path, state in present().items():
                # Ours is only what the CLI wrote now. It deletes a skill's folder and makes a new
                # one (read in skills 1.12.2), so the folder changes also when the text is the same.
                if state != before.get(path) or identity(path) != folders.get(path):
                    record["skills"][str(path.relative_to(HOME))] = state
            store(record)


def waiting():
    """Saved copies that a person has not dealt with yet."""
    return sorted(p.name for p in REPLACED.glob("*")) if REPLACED.is_dir() else []
