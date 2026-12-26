"""The life of a site laptop, with the real stow, make, git and chezmoi in a throwaway HOME.

An old Stow checkout with local edits, an upstream change on the same lines, the move with
leave-stow.py, then two updates. Once for each old version and for each habit: `dots`, or
`git pull` and `make apply`. "direct" moves without one more old update, as the guide says.
Installers and Harness CLIs are stubs.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from site_kit import Machine, REPO, has

OLD = ("6660d20", "8eff9ee", "aba2114", "55597e4")  # 2026-12-13, 11-23, 11-17, 11-06


def real(*args, cwd=REPO):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


class Laptop(Machine):
    def __init__(self, temp, old, habit):
        self.habit = habit
        super().__init__(temp, "home")  # make cannot use a path with a space
        packs = (self.upstream / "home/.chezmoidata/packs.toml").read_text()
        shutil.rmtree(self.upstream)
        # Upstream with its real history: first the old version, later this working tree.
        real("clone", "-q", "--no-hardlinks", str(REPO), str(self.upstream))
        real("checkout", "-q", "-B", "main", old, cwd=self.upstream)
        self.packs = packs
        self.old = self.home / "dotfiles"
        for name in ("npx", "brew"):
            stub = self.bins / name
            stub.write_text("#!/bin/sh\n" + (f"echo '{temp}/hunk'" if name == "brew" else f"echo \"$*\" >> '{temp}/npx.log'") + "\n")
            stub.chmod(0o755)
        for name in ("stow", "make"):
            (self.bins / name).symlink_to(shutil.which(name))
        self.write(temp / "hunk/libexec/skills/hunk-review/SKILL.md", "Homebrew's\n")
        scanner = self.bins / "scanner"
        scanner.write_text("#!/bin/sh\nexit 0\n")
        scanner.chmod(0o755)
        self.env.update(LOCAL_MK="local.mk", BOOTSTRAP_TEST="1", GITLEAKS=str(scanner), GIT_LFS="no-lfs")

    def release(self):
        """Upstream publishes this working tree."""
        for path in self.upstream.iterdir():
            if path.name != ".git":
                shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()
        for name in real("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0"):
            if name and ((REPO / name).exists() or (REPO / name).is_symlink()):
                target = self.upstream / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO / name, target, follow_symlinks=False)
        self.write(self.upstream / "home/.chezmoidata/packs.toml", self.packs)
        self.commit(self.upstream)

    def shell(self, text):
        """A line that the owner types. Return its code and output."""
        proc = subprocess.run([self.bins / "zsh", "-ic", text], cwd=self.home, env=self.env, text=True,
                              capture_output=True, stdin=subprocess.DEVNULL, start_new_session=True, timeout=120)
        return proc.returncode, proc.stdout + proc.stderr

    def update(self):
        """The owner's habit. After the move both must be safe, and `dots` must work."""
        if self.habit != "make apply":
            return self.shell("dots")
        pull, text = self.shell("git -C ~/dotfiles pull")
        code, more = self.shell("make -C ~/dotfiles apply")
        return pull or code, f"pull={pull} apply={code}\n{text}{more}"


def edit(path, old, new):
    text = path.read_text()
    assert old in text, f"{old!r} is not in {path}"
    path.write_text(text.replace(old, new, 1))


def life(old, habit):
    with tempfile.TemporaryDirectory(prefix="fleet-laptop-") as folder:
        m = Laptop(Path(folder).resolve(), old, habit)
        log = []
        try:
            story(m, log, old)
        except AssertionError as exc:
            return f"FAIL {old} {habit}: after {log[-1] if log else 'start'}\n{exc}"
        return f"ok: {old} {habit}: " + ", ".join(log)


def story(m, log, old):
    m.run("git", "clone", "-q", m.upstream, m.old)
    m.run("make", "-C", m.old, "configs")
    assert (m.home / ".zshrc").is_symlink()
    log.append("old checkout linked")

    # What a year at work leaves behind.
    with (m.home / ".zshrc").open("a") as stream:
        stream.write("export INSTALLER=1\n")
    edit(m.old / "stow/zsh/.zshrc", "alias lg='lazygit'", "alias lg='lazygit --site'")
    m.run("git", "config", "--global", "user.email", "me@site.invalid")
    m.run("git", "config", "--global", "http.proxy", "http://proxy.invalid:1")
    with (m.home / ".claude/CLAUDE.md").open("a") as stream:
        stream.write("\nSite rule in the wrong place.\n")
    m.write(m.home / ".config/nvim/lua/plugins/site.lua", "return {}\n")
    m.write(m.home / ".config/nvim/lazy-lock.json", "{}\n")
    edit(m.home / ".config/nvim/lazyvim.json", "{", "{ ")
    m.write(m.home / ".zshrc.local", "export LOCAL=1\n")
    m.write(m.old / "local.mk", "CONFIG_PACKAGES = claude git nvim starship yazi zsh ghostty\n")
    log.append("local edits")

    # Upstream publishes the new version. The owner updates once more in the old way: a conflict is possible.
    m.release()
    if m.habit != "direct":
        code, text = m.update()
        # This is the friction. Git can also exit 0 and leave the conflict in the live files.
        left = [n for n in ("stow/zsh/.zshrc", "stow/git/.gitconfig", "references/CLAUDE.md") if "<<<<<<<" in (m.old / n).read_text()]
        assert left, f"no conflict (exit {code})\n{text[-1500:]}"
        log.append(f"the old update leaves {len(left)} conflicts")
    edits = {n: (m.old / n).read_text() for n in ("stow/zsh/.zshrc", "stow/git/.gitconfig", "references/CLAUDE.md")}

    # The guide, in order.
    page = (REPO / "docs/leave-stow.md").read_text()
    block = page.split("\n2. ")[1].split("```")[1].replace(
        "chezmoi init https://github.com/halloffamer11/dotfiles.git", f"chezmoi init --promptDefaults --no-tty '{m.upstream}'")
    assert str(m.upstream) in block

    def step2():
        text = m.run("sh", "-c", block)
        assert ("Ready for step 3" in text) != ("STOP" in text), text
        return "Ready for step 3" in text

    m.env["XDG_CONFIG_HOME"] = str(m.home / "elsewhere")
    assert not step2() and not (m.home / "elsewhere").exists()
    del m.env["XDG_CONFIG_HOME"]
    m.write(m.source / "mine", "")
    assert not step2() and (m.source / "mine").exists()  # another checkout, without chezmoi's settings
    (m.source / "mine").unlink()  # an empty folder is what a network error leaves
    assert step2()
    assert not step2()  # chezmoi is in use now
    assert "pushurl = no-push\n" in (m.source / ".git/config").read_text()  # Git cannot read a conflicted ~/.gitconfig here
    assert m.run("chezmoi", "execute-template", "{{ .allLayers }}") == "false"

    def move(*args, code=0):
        return m.run("/usr/bin/python3", m.source / "scripts/leave-stow.py", *args, code=code)

    plan = move()
    has(plan, "stow/zsh/.zshrc", "stow/git/.gitconfig", "references/CLAUDE.md", "local.mk", "Nothing changed")
    m.write(m.site / "ignore", ".gitconfig\n")
    has(move(code=1), "Stop:", "~/.gitconfig", "Nothing changed")
    (m.site / "ignore").unlink()
    m.env["XDG_CONFIG_HOME"] = str(m.home / "elsewhere")
    has(move("--apply", code=1), "Stop: XDG_CONFIG_HOME", "Nothing changed")
    del m.env["XDG_CONFIG_HOME"]
    m.write(m.site / "rules.md", "Site rule.\n")
    m.write(m.site / "shell.sh", "alias lg='lazygit --site'\n")
    m.write(m.home / ".gitconfig.local", "[user]\n\tname = Me\n\temail = me@site.invalid\n[http]\n\tproxy = http://proxy.invalid:1\n")
    if m.habit == "direct":
        good = {m.home / ".gitconfig.local": "<<<<<<< conflict\n", m.site / "shell.sh": "<<<<<<< conflict\n",
                m.home / ".zshrc.local": "alias dots='fleet-sync'\nalias dots='git pull'\n"}
        for path, bad in good.items():
            good[path] = path.read_text()
            path.write_text(bad)
        text = move("--apply", code=1)
        has(text, "git config --list", "Keep this terminal open", "shell.sh", ".zshrc.local: line 2 sets the old `dots`")
        assert "Done." not in text and "line 1 sets" not in text
        move("--undo", Path(next(line for line in text.splitlines() if line.startswith("Saved the present")).split(" in ")[1]))
        for path, right in good.items():
            path.write_text(right)
    done = move("--apply")
    has(done, "Your Git name and email are now: Me <me@site.invalid>")
    saved = Path(next(line for line in done.splitlines() if line.startswith("Saved the present")).split(" in ")[1])
    for name, text in edits.items():
        assert (saved / "old-checkout-0" / name).read_text() == text, name
        assert (m.old / name).read_text() == text, f"{name} changed in the old checkout"
    log.append("move")

    def works(extra=""):
        code, text = m.shell('alias lg; print -r -- "local=$LOCAL installer=$INSTALLER up=$UP"; alias dots; whence -w y')
        has(text, "lg='lazygit --site'", "dots='fleet-sync", "y: function")
        assert f"local=1 {extra}" in text.splitlines(), f"expected {extra!r}:\n{text}"
        assert m.run("git", "config", "user.email").strip() == "me@site.invalid"
        assert m.run("git", "config", "http.proxy").strip() == "http://proxy.invalid:1"
        assert m.read(".claude/CLAUDE.md").endswith("Site rule.\n")
        assert m.read(".config/nvim/lua/plugins/site.lua") == "return {}\n" and m.read(".config/nvim/lazy-lock.json") == "{}\n"
        assert not (m.home / ".zshrc").is_symlink() and not (m.home / ".gitconfig").is_symlink()

    works("installer= up=")
    public = m.home / "public-repos/sample"
    m.run("git", "init", "-q", public)
    for line, code in (("safe", 0), ("name@" + "gmail.com", 1)):  # the hook's helper came with the hook
        m.write(public / "file", line + "\n")
        m.run("git", "add", "file", cwd=public)
        text = m.run("git", "commit", "-qm", "Test", cwd=public, code=code)
        assert not code or "Public review blocked" in text, text
    has(m.check("--site"), "Problems\n  none")
    npx = m.home.parent / "npx.log"
    calls = npx.read_text() if npx.exists() else ""

    # Two updates. Upstream changes the lines that the site cares about; the laptop gets new local lines too.
    for number in (1, 2):
        with (m.home / ".zshrc").open("a") as stream:
            stream.write(f"export INSTALLER={number}\n")
        m.run("git", "config", "--global", f"alias.site{number}", "status")
        zshrc = m.upstream / "stow/zsh/.zshrc"
        zshrc.write_text(zshrc.read_text() + f"export UP={number}\n")
        edit(m.upstream / "stow/zsh/.config/shell/common.sh", "alias lg='lazygit", f"alias lg='lazygit -{number}")
        rules = m.upstream / "references/CLAUDE.md"
        rules.write_text(rules.read_text() + f"Upstream rule {number}.\n")
        edit(m.upstream / "stow/git/.gitconfig", "[rerere]", f"[alias]\n\tup{number} = log\n[rerere]")
        m.commit(m.upstream)
        code, text = m.update()
        if m.habit == "make apply":
            # `make apply` in the old checkout must break nothing, and must say what to use.
            assert "Update them with: fleet-sync" in text and " apply=0\n" in text, text[-1500:]
            assert "conflicts:" not in text and (npx.read_text() if npx.exists() else "") == calls, text[-1500:]
            works(f"installer={number} up={number - 1 or ''}")
            code, text = m.shell("dots")
        assert code == 0, f"dots returned {code}\n{text[-1500:]}"
        assert m.read(".local/state/fleet/last-sync").endswith(" ok\n")
        works(f"installer={number} up={number}")
        assert m.run("git", "config", f"alias.site{number}").strip() == "status"
        assert m.run("git", "config", f"alias.up{number}").strip() == "log"
        has(m.read(".claude/CLAUDE.md"), f"Upstream rule {number}.\n\nSite rule.")
        assert m.run("git", "status", "--porcelain", cwd=m.source) == ""
        log.append(f"update {number}")

    # The new Makefile, for the packages that stay with Stow. Homebrew's hunk does not replace the Pack's skill.
    m.write(m.home / ".claude/skills/hunk-review/SKILL.md", "The Pack's\n")
    code, text = m.shell("make -C ~/.local/share/chezmoi apply CONFIG_PACKAGES='bash zsh'")
    assert code == 0 and (m.home / ".bashrc").is_symlink(), text[-1500:]
    assert m.read(".claude/skills/hunk-review/SKILL.md") == "The Pack's\n"
    works("installer=2 up=2")

    # An old Makefile with the packages of this checkout stops, and the moved files stay.
    calls = npx.read_text() if npx.exists() else ""
    makefile = m.old / "Makefile"
    present = makefile.read_text()
    makefile.write_text(real("show", f"{old}:Makefile"))
    code, text = m.shell("make -C ~/dotfiles apply")
    makefile.write_text(present)
    assert code and "conflicts" in text, f"exit {code}\n{text[-1500:]}"
    assert (npx.read_text() if npx.exists() else "") == calls
    works("installer=2 up=2")
    log.append("make in the old checkout")

    # The way back for one file: chezmoi leaves an ignored file alone, and takes it again later.
    zshrc, ignore = m.home / ".zshrc", m.site / "ignore"
    own = {n: m.read(n) for n in (".zprofile", ".gitconfig")}
    whole = zshrc.read_text()
    ignore.write_text(".zshrc\n.zprofile\n.gitconfig\n")
    zshrc.write_text("export MINE=1\n")
    code, text = m.shell("~/.local/bin/fleet-sync")
    assert code == 0, text[-1500:]
    assert zshrc.read_text() == "export MINE=1\n" and own == {n: m.read(n) for n in own}
    ignore.unlink()
    code, text = m.shell("~/.local/bin/fleet-sync")
    assert code == 0, text[-1500:]
    has(zshrc.read_text(), "export MINE=1\n", ".config/shell/zshrc")
    zshrc.write_text(whole)
    log.append("own files")

    # The way back for all: the links and the old edits are there again, and the later lines are saved.
    back = move("--undo", saved)
    has(back, "You changed these after the move", ".zshrc")
    assert (m.home / ".zshrc").is_symlink() and (m.home / ".gitconfig").is_symlink()
    for name, text in edits.items():
        assert (m.old / name).read_text() == text, name
    kept = Path(next(line for line in back.splitlines() if line.startswith("Saved the present")).split(" in ")[1])
    has((kept / "files/.zshrc").read_text(), "export INSTALLER=2")
    log.append("undo")


if __name__ == "__main__":
    if sys.platform != "darwin" or not shutil.which("stow"):
        print("skipped: the laptop test needs macOS and GNU Stow")
        sys.exit()
    cases = [(old, habit) for old in OLD for habit in ("dots", "make apply")]
    cases += [(OLD[0], "direct"), (OLD[-1], "direct")]
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda case: life(*case), cases))
    print("\n".join(results))
    sys.exit(any(r.startswith("FAIL") for r in results))
