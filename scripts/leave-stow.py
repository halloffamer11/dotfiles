#!/usr/bin/env python3
"""Move this Machine from the Stow links to chezmoi's copies.

  leave-stow.py              show what would change. It changes no file of yours.
  leave-stow.py --apply      save the present files, then run chezmoi apply
  leave-stow.py --undo DIR   put the saved files and links back

The old checkout is only read, never changed. docs/leave-stow.md has the full steps.
It runs with the Python 3.9 of macOS, because the Belt's own Python arrives with the first apply.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

HOME = Path.home()
SOURCE = Path(__file__).resolve().parents[1]
SAVED = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "fleet/before-chezmoi"
MEMORY = ".config/chezmoi/chezmoistate.boltdb"  # what chezmoi wrote before
# The scripts change these through another tool. --undo leaves them alone: the tool has
# also written its own data there since. A copy is saved for you.
OTHERS = [".claude.json", ".codex/config.toml", ".gemini/config/mcp_config.json", ".agents/.skill-lock.json",
          ".agents/skills", ".claude/skills", ".codex/skills", ".gemini/config/skills"]
# A new terminal and every Git command read these.
ENTRY = (".zshrc", ".zprofile", ".gitconfig") if sys.platform == "darwin" else (".gitconfig",)
# mise installs the tools during the first apply; its shims must be found right after. A conflict
# in the linked ~/.gitconfig stops every Git command, so ours do not read it.
ENV = {**os.environ, "PATH": f"{HOME}/.local/share/mise/shims:{os.environ['PATH']}",
       "GIT_CONFIG_GLOBAL": os.devnull}


def run(*args, stdin=None, check=True):
    proc = subprocess.run(list(map(str, args)), cwd=HOME, env=ENV, input=stdin, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)
    if check and proc.returncode:
        sys.exit(f"leave-stow: {' '.join(map(str, args[:2]))} failed. Nothing changed.\n{proc.stderr.strip()}")
    return proc.stdout


def chezmoi(*args):
    # The present answer is "Stow". Show what the other answer does.
    return run("chezmoi", "--override-data", '{"allLayers":true}', *args)


def command(*args):
    return " ".join(shlex.quote(str(a)) for a in ("python3", Path(__file__).resolve(), *args))


def there(path):
    return path.is_symlink() or path.exists()


def mark(path):
    if path.is_symlink():
        return "link " + os.readlink(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir() and not source.is_symlink():
        shutil.copytree(source, target, symlinks=True)
    else:
        shutil.copy2(source, target, follow_symlinks=False)


def stop_if_blocked(files, folders=()):
    """Each parent must be a real folder and each file must not be one. Else we would write elsewhere."""
    blocked = {str(parent) for path in [*files, *(f + "/x" for f in folders)]
               for parent in Path(path).parents if str(parent) != "." and there(HOME / parent)
               and (not (HOME / parent).is_dir() or (HOME / parent).is_symlink())}
    blocked |= {p for p in files if (HOME / p).is_dir() and not (HOME / p).is_symlink()}
    if blocked:
        sys.exit("\n".join(["Stop: a folder is needed here and yours is a file or a link, or the reverse:",
                            *(f"  ~/{p}" for p in sorted(blocked)),
                            "Move each one aside, or add its path to the Site kit's ignore file. Nothing changed."]))


def save(name, paths, facts):
    """Copy the files into a new private folder, and check the copies before anything changes."""
    SAVED.mkdir(parents=True, exist_ok=True)
    SAVED.chmod(0o700)
    folder = Path(tempfile.mkdtemp(prefix=f"{datetime.datetime.now():%Y%m%d-%H%M%S}-{name}-", dir=str(SAVED)))
    marks = {p: mark(HOME / p) for p in paths if there(HOME / p)}
    for path in marks:
        copy(HOME / path, folder / "files" / path)
        if marks[path] != mark(folder / "files" / path):
            sys.exit(f"leave-stow: {path} changed while it was saved. Nothing else changed. Run this again.")
    # Last: a folder without it is not complete, and --undo refuses it.
    (folder / "saved.json").write_text(json.dumps({"saved": marks, **facts}, indent=1))
    return folder


def answer(value):
    """Set the Machine's answer in chezmoi's own settings."""
    path = HOME / ".config/chezmoi/chezmoi.toml"
    text, count = re.subn(r"(?m)^allLayers = \w+$", f"allLayers = {value}", path.read_text())
    if count != 1:
        sys.exit("leave-stow: chezmoi.toml has no allLayers answer. Run chezmoi init, then run this again.")
    path.write_text(text)


def timer():
    if sys.platform == "darwin" and shutil.which("launchctl"):
        name = f"gui/{os.getuid()}/org.dotfiles.fleet-sync"
        if f"path = {HOME}/Library/LaunchAgents/" in run("launchctl", "print", name, check=False):
            sys.exit(f"leave-stow: the update timer runs. Stop it first: launchctl bootout {name}")


def stow_checkout(link):
    """The dotfiles checkout behind a Stow link, or None for a link of your own."""
    target = Path(os.path.normpath(os.path.join(str(link.parent), os.readlink(link))))
    for parent in target.parents:
        if parent.name == "stow" and (parent.parent / ".stowrc").exists():
            return parent.parent
        if parent.name == "references" and (parent.parent / ".stowrc").exists():
            return parent.parent
    return None


def changed_files(old):
    """Files in the old checkout whose contents upstream never had, committed or not.

    Not: a file that you deleted there, or one that Git ignores, except local.mk."""
    names = run("git", "-C", old, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    names.append("local.mk")  # ignored by Git, and the place for a Machine's choices with make
    files = sorted({n for n in names if n and "\n" not in n and (old / n).is_file() and not (old / n).is_symlink()})
    hashes = run("git", "-C", old, "hash-object", "--no-filters", "--stdin-paths", stdin="\n".join(files)).split()
    known = run("git", "-C", SOURCE, "cat-file", "--batch-check=%(objecttype)", stdin="\n".join(hashes)).splitlines()
    return [name for name, kind in zip(files, known) if kind != "blob"]


def survey():
    """What the move would do: a dict of facts, and the text for a person."""
    folders = chezmoi("managed", "--include=dirs").splitlines()
    files = [p for p in chezmoi("managed", "--exclude=dirs,scripts").splitlines() if p not in folders]
    stop_if_blocked(files, folders)
    held = [p for p in ENTRY if p not in files]
    if held:
        sys.exit("\n".join(["Stop: the Site kit's ignore file has these. The move needs them:", *(f"  ~/{p}" for p in held),
                            "Take them out of ignore. You can put them back after the move. Nothing changed."]))
    status = {line[3:] for line in chezmoi("status", "--exclude=scripts").splitlines() if line[1:2] in ("M", "D")}
    links = [p for p in files if (HOME / p).is_symlink()]
    checkouts = sorted({str(c) for c in (stow_checkout(HOME / p) for p in links) if c})
    own = [p for p in files if p in status and (p not in links or not stow_checkout(HOME / p))]
    edits = {old: changed_files(Path(old)) for old in checkouts}
    lines = [f"Stow links that become copies: {len(links) - len([p for p in own if p in links])}"]
    if own:
        lines += ["Your own files that chezmoi changes. A copy is saved:", *(f"  ~/{p}" for p in own)]
        lines += ["  See each change: chezmoi --override-data '{\"allLayers\":true}' diff ~/FILE"]
    for old, names in edits.items():
        lines.append(f"Old checkout: {old}")
        if names:
            lines += ["It has contents that upstream never had. They do NOT become active after the move.",
                      "Put what you need in the place that docs/leave-stow.md names:", *(f"  {n}" for n in names)]
    return {"files": files, "checkouts": checkouts, "edits": edits}, lines


def apply(facts):
    timer()
    folder = save("move", [*facts["files"], ".config/chezmoi/chezmoi.toml", MEMORY, *OTHERS], {"files": facts["files"]})
    for number, (old, names) in enumerate(facts["edits"].items()):
        for name in names:
            copy(Path(old) / name, folder / f"old-checkout-{number}" / name)
    print(f"\nSaved the present files in {folder}\nTo go back: {command('--undo', folder)}\n", flush=True)
    answer("true")
    code = subprocess.run(["chezmoi", "apply", "--no-tty", "--error-on-conflict"], cwd=HOME,
                          env={**os.environ, "PATH": ENV["PATH"]},  # the scripts run after the new Git files are there
                          stdin=subprocess.DEVNULL).returncode
    (folder / "after.json").write_text(json.dumps({p: mark(HOME / p) for p in facts["files"]}))
    if code:
        sys.exit("leave-stow: chezmoi apply stopped before the end. Correct the cause and run chezmoi apply, or go back.")
    left = [p for base in (".config", ".claude", ".hammerspoon", ".bashrc")
            for p in ([HOME / base] if (HOME / base).is_symlink() else (HOME / base).rglob("*"))
            if p.is_symlink() and any(os.path.realpath(p).startswith(os.path.realpath(old) + os.sep)
                                      for old in facts["checkouts"])]
    if left:
        print("These links still use the old checkout. Keep it, or replace a link with a copy of its file:",
              *(f"  {p}" for p in left), sep="\n")
    after = {**os.environ, "PATH": ENV["PATH"]}
    shell = [HOME / p for p in (".zshrc", ".zprofile", ".zshrc.local", ".config/fleet/site/shell.sh")
             if sys.platform == "darwin" and (HOME / p).exists()]
    checks = [["git", "config", "--list"], *(["zsh", "-n", str(p)] for p in shell)]
    broken = [(c, r.stderr.strip()) for c in checks for r in [subprocess.run(
        c, cwd=str(HOME), env=after, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, universal_newlines=True)] if r.returncode]
    broken += [([str(p)], f"line {n} sets the old `dots`. Remove it: upstream's `dots` runs fleet-sync") for p in shell
               for n, line in enumerate(p.read_text(errors="replace").splitlines(), 1) if re.match(r"\s*alias dots=(?!.*fleet-sync)", line)]
    if broken:
        sys.exit("\n".join(["leave-stow: the files are in place, but these do not work. Keep this terminal open. Correct them, or go back.",
                            *(f"  {' '.join(c)}: {error}" for c, error in broken)]))
    who = [subprocess.run(["git", "config", "--get", key], cwd=str(HOME), env=after, stdout=subprocess.PIPE,
                          universal_newlines=True).stdout.strip() for key in ("user.name", "user.email")]
    print(f"Your Git name and email are now: {who[0]} <{who[1]}>" if all(who) else
          "Git has no name and email now. Set them: git config --global user.name NAME; git config --global user.email EMAIL")
    print("Done. Keep this terminal open. Open a new one and run: fleet-check --site")


def undo(folder):
    folder = Path(folder).expanduser().resolve()
    try:
        facts = json.loads((folder / "saved.json").read_text())
        files = [*facts["files"], MEMORY]
        saved = [p for p in facts["saved"] if p in files]
        damaged = [p for p in saved if not there(folder / "files" / p) or mark(folder / "files" / p) != facts["saved"][p]]
    except (OSError, ValueError, KeyError):
        sys.exit(f"leave-stow: {folder} is not a complete copy. Nothing changed.")
    if damaged:
        sys.exit(f"leave-stow: the copy of {', '.join(damaged)} is missing or damaged. Nothing changed.")
    stop_if_blocked(files)
    timer()
    try:
        after = json.loads((folder / "after.json").read_text())
    except (OSError, ValueError):
        after = {}
    later = [p for p in facts["files"] if there(HOME / p) and mark(HOME / p) != after.get(p)]
    present = save("undo", [*files, ".config/chezmoi/chezmoi.toml"], {"files": facts["files"]})
    print(f"Saved the present files in {present}")
    answer("false")  # else the next chezmoi apply takes the files again
    for path in files:
        if there(HOME / path):
            (HOME / path).unlink()
        if path in saved:
            copy(folder / "files" / path, HOME / path)
    print("The files and links from before the move are back. Tools, skills and MCP entries stay.")
    if later:
        print("You changed these after the move. That version is in the folder above, under files:",
              *(f"  ~/{p}" for p in later), sep="\n")


def main(args):
    if args[:1] == ["--undo"] and len(args) == 2:
        return undo(args[1])
    if args not in ([], ["--apply"]):
        sys.exit(__doc__)
    for tool in ("git", "chezmoi", "mise"):
        if not shutil.which(tool, path=ENV["PATH"]):
            sys.exit(f"leave-stow: {tool} is missing. Install it first.")
    for name, usual in (("XDG_CONFIG_HOME", HOME / ".config"), ("XDG_DATA_HOME", HOME / ".local/share")):
        if os.environ.get(name) and Path(os.environ[name]) != usual:
            sys.exit(f"Stop: {name} is not {usual}. This move does not support that. Nothing changed.")
    facts, lines = survey()
    print("\n".join(lines))
    if args:
        return apply(facts)
    print(f"Nothing changed. To move: {command('--apply')}")


if __name__ == "__main__":
    main(sys.argv[1:])
