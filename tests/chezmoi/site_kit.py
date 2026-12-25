"""A site Machine: move off Stow, take upstream's changes, and find out what is wrong."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from smoke import chezmoi_binary

REPO = Path(__file__).resolve().parents[2]
LAYERS = ("nvim", "yazi", "starship", "ghostty", "git", "claude", "zsh")


class Machine:
    """A disposable HOME, a local upstream that it cannot push to, and stub installers."""

    def __init__(self, temp, home="a home"):
        self.temp, self.home, self.upstream = temp, temp / home, temp / "upstream"
        self.site, self.source = self.home / ".config/fleet/site", self.home / ".local/share/chezmoi"
        bins, self.pack = temp / "bin", temp / "pack"
        for folder in (self.home, self.upstream, bins):
            folder.mkdir()
        for name in ("git", "python3", "zsh"):
            if shutil.which(name):
                (bins / name).symlink_to(shutil.which(name))
        for name in ("mise", "skills", "claude", "codex", "agy", "notify-send", "osascript", "playwright-mcp"):
            (bins / name).symlink_to(REPO / "tests/chezmoi/stub.py")
        (bins / "chezmoi").symlink_to(chezmoi_binary(temp))
        self.bins = bins
        self.env = {"PATH": f"{bins}:/usr/bin:/bin", "HOME": str(self.home), "SMOKE_ROOT": str(temp),
                    "SMOKE_HOME": str(self.home), "TMPDIR": str(temp), "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
                    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
        for rel in (".chezmoiroot", ".stowrc", "home", "references", "stow", "scripts"):
            src = REPO / rel
            if src.is_dir():
                shutil.copytree(src, self.upstream / rel, symlinks=True,
                                ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copyfile(src, self.upstream / rel)
        for skill in ("sample", "site"):
            self.write(self.pack / "skills" / skill / "SKILL.md", f"---\nname: {skill}\n---\n")
        self.repo = f"repo = {json.dumps(str(self.pack))}\n"
        self.write(self.upstream / "home/.chezmoidata/packs.toml",
                   "[packs.core]\n" + self.repo + "skills = { sample = true }\n")
        self.run("git", "init", "-q", "-b", "main", cwd=self.upstream)
        self.commit(self.upstream)

    def run(self, *args, cwd=None, code=0):
        proc = subprocess.run(list(map(str, args)), cwd=cwd or self.home, env=self.env, text=True,
                              capture_output=True, stdin=subprocess.DEVNULL, start_new_session=True, timeout=90)
        if proc.returncode != code:
            raise AssertionError(f"{args} returned {proc.returncode}\n{proc.stdout}{proc.stderr}")
        return proc.stdout + proc.stderr

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, repo):
        self.run("git", "add", "-A", cwd=repo)
        self.run("git", "-c", "core.hooksPath=/dev/null", "commit", "-qm", "Fixture", cwd=repo)

    def init(self, layers="true"):
        self.run("chezmoi", "init", "--promptDefaults", "--no-tty", self.upstream)
        self.run("git", "remote", "set-url", "--push", "origin", "no-push", cwd=self.source)
        return self.run("chezmoi", "execute-template", "{{ .allLayers }}")

    def read(self, rel):
        return (self.home / rel).read_text()

    def check(self, *args, code=0):
        return self.run(self.home / ".local/bin/fleet-check", *args, code=code)

    def sync(self, code=0):
        self.run(self.home / ".local/bin/fleet-sync", code=code)
        return self.read(".local/state/fleet/last-sync").split(" ", 1)[1]


def has(text, *expected):
    for item in expected:
        assert item in text, f"missing {item!r} in:\n{text}"


def leave_stow(m):
    """The old way: links into a checkout with local edits, some committed. The move loses none of them."""
    old = m.home / "dotfiles"
    m.run("git", "clone", "-q", m.upstream, old)
    m.run("git", "checkout", "-q", "--detach", cwd=old)
    for package in LAYERS:
        for src in (old / "stow" / package).rglob("*"):
            rel = src.relative_to(old / "stow" / package)
            if src.is_dir() and not src.is_symlink() or str(rel) == "README.md":
                continue
            link = m.home / rel
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(os.path.relpath(src, link.parent))
    link = m.home / ".claude/CLAUDE.md"
    link.parent.mkdir(exist_ok=True)
    link.symlink_to(old / "references/CLAUDE.md")
    # A committed edit, an installer through a link, and a conflict that stops every Git command.
    with (old / "references/CLAUDE.md").open("a") as stream:
        stream.write("committed here\n")
    m.commit(old)
    with (m.home / ".zshrc").open("a") as stream:
        stream.write("export INSTALLER=1\n")
    with (m.home / ".gitconfig").open("a") as stream:
        stream.write("<<<<<<< Updated upstream\n")
    m.run("git", "config", "user.name", code=128)
    # The Machine's own files: a comment that only names our line, a real file, and a link elsewhere.
    m.write(m.home / ".zprofile", "# mise activate is not here yet\nexport MINE=1")
    m.write(m.home / ".codex/AGENTS.md", "my own rules\n")
    m.write(m.home / "notstow/ghostty", "my own link\n")
    ghostty = m.home / ".config/ghostty/config"
    ghostty.unlink()
    ghostty.symlink_to(m.home / "notstow/ghostty")
    m.write(m.home / ".agents/skills/sample/SKILL.md", "my edited skill\n")

    m.write(old / "local.mk", "PROFILE = macos\n")
    m.write(old / ".git/info/exclude", "local.mk\n")

    m.env["GIT_CONFIG_GLOBAL"] = os.devnull  # as the guide says for the first two steps
    assert m.init() == "false"  # Stow owns the files, so the default leaves them alone
    del m.env["GIT_CONFIG_GLOBAL"]
    paths = (".zshrc", ".gitconfig", ".config/starship.toml", ".config/ghostty/config", ".claude/CLAUDE.md")
    before = {p: os.readlink(m.home / p) for p in paths}
    links = lambda: {p: os.readlink(m.home / p) for p in paths if (m.home / p).is_symlink()}
    # A Machine that ran init before this question existed is also left alone.
    settings = m.home / ".config/chezmoi/chezmoi.toml"
    text = settings.read_text()
    settings.write_text(text.replace("allLayers = false\n", ""))
    managed = m.run("chezmoi", "managed", "--exclude=dirs").splitlines()
    assert ".claude/CLAUDE.md" in managed
    assert not {".zshrc", ".zprofile", ".gitconfig", ".claude/statusline.sh"} & set(managed)
    assert not [p for p in managed if p.startswith(".config/") and not p.startswith((".config/mise", ".config/systemd"))]
    m.run("chezmoi", "apply", "--no-tty", "--error-on-conflict", m.home / ".config")
    assert links() == before
    settings.write_text(text)

    def move(*args, code=0):
        return m.run("/usr/bin/python3", m.source / "scripts/leave-stow.py", *args, code=code)

    def folder(output, label):
        return Path(next(line for line in output.splitlines() if line.startswith(label))[len(label):].strip())

    plan = move()
    has(plan, "Nothing changed. To move:", "  stow/zsh/.zshrc\n", "  stow/git/.gitconfig\n", "  references/CLAUDE.md\n", "  local.mk\n",
        "~/.codex/AGENTS.md", "~/.zprofile", "~/.config/ghostty/config")
    assert "stow/nvim" not in plan and links() == before
    # A file where chezmoi needs a folder: stop, and change nothing.
    (m.home / ".config/nvim").rename(m.home / "nvim-aside")
    m.write(m.home / ".config/nvim", "a file\n")
    has(move("--apply", code=1), "~/.config/nvim\n", "Nothing changed")
    assert m.read(".config/nvim") == "a file\n" and links() == before
    (m.home / ".config/nvim").unlink()
    (m.home / "nvim-aside").rename(m.home / ".config/nvim")

    done = move("--apply")
    has(done, "Git has no name and email now")  # upstream's owner is not the default for this Machine
    saved = folder(done, "Saved the present files in ")
    assert links() == {} and saved.stat().st_mode & 0o77 == 0
    has((saved / "old-checkout-0/stow/zsh/.zshrc").read_text(), "export INSTALLER=1")
    has((saved / "old-checkout-0/references/CLAUDE.md").read_text(), "committed here")
    has((old / "stow/zsh/.zshrc").read_text(), "export INSTALLER=1")  # the old checkout is only read
    assert "INSTALLER" not in m.read(".zshrc") and ".config/shell/zshrc" in m.read(".zshrc")
    assert m.read(".zprofile").startswith("# mise activate is not here yet\nexport MINE=1\n")
    has(m.read(".zprofile"), "mise activate zsh --shims")
    assert m.run("git", "config", "pull.rebase").strip() == "true"  # Git works again
    copies = list((m.home / ".local/state/fleet/replaced").rglob("SKILL.md"))
    assert [c.read_text() for c in copies] == ["my edited skill\n"], copies
    has(m.check(), "replaced a version that the Belt did not install")
    shutil.rmtree(m.home / ".local/state/fleet/replaced")
    changes = m.run("chezmoi", "status") + m.run("chezmoi", "diff", "--no-pager")
    assert changes == "", changes

    # Undo after later edits: they are saved and named, and chezmoi does not take the files again.
    m.run("git", "config", "--global", "user.name", "Later")
    (saved / "saved.json").rename(saved / "aside")
    has(move("--undo", saved, code=1), "not a complete copy. Nothing changed")
    (saved / "aside").rename(saved / "saved.json")
    copy = saved / "files/.gitconfig"
    target = os.readlink(copy)
    copy.unlink()
    copy.write_text("damaged")
    has(move("--undo", saved, code=1), ".gitconfig is missing or damaged. Nothing changed")
    copy.unlink()
    copy.symlink_to(target)
    # A folder that is now a link: undo must not write in the place behind it.
    (m.home / ".config/ghostty").rename(m.home / "ghostty-aside")
    (m.home / ".config/ghostty").symlink_to(m.home / "notstow")
    has(move("--undo", saved, code=1), "~/.config/ghostty\n", "Nothing changed")
    (m.home / ".config/ghostty").unlink()
    (m.home / "ghostty-aside").rename(m.home / ".config/ghostty")
    assert links() == {}
    back = move("--undo", saved)
    has(back, "You changed these after the move", "~/.gitconfig")
    assert "~/.zshrc" not in back
    has((folder(back, "Saved the present files in ") / "files/.gitconfig").read_text(), "Later")
    assert links() == before
    assert m.read(".codex/AGENTS.md") == "my own rules\n" and m.read(".zprofile").endswith("export MINE=1")
    assert not (m.home / ".config/shell/common.sh").is_file() or (m.home / ".config/shell/common.sh").is_symlink()
    assert not (m.home / ".config/shell/zshrc").exists()
    m.run("chezmoi", "apply", "--no-tty", "--error-on-conflict", m.home / ".config")
    assert (m.home / ".config/starship.toml").is_symlink()
    move("--apply")
    print("ok: leave Stow: plan, blocked folder, saved edits, apply, undo with later edits, and apply again")


def updates(m):
    """The Site kit and the Machine's own files stay while upstream changes the same subjects."""
    m.write(m.site / "rules.md", "Site rule.\n")
    m.write(m.site / "shell.sh", "alias ll='echo site'\nexport SITE_LINE=1\n")
    m.write(m.site / "skills.toml", "[packs.extra]\n" + m.repo + "skills = { site = true }\n")
    m.write(m.site / "mise.toml", '[tools]\nfixture = "1"\nnode = "22"\n[settings]\ndisable_tools = ["grok"]\n')
    m.write(m.site / "mcp.toml", '[mcp.good]\ncommand = "git"\n[mcp.absent]\ncommand = "not-here"\n'
            '[mcp.playwright]\nargs = ["--isolated"]\n')
    m.write(m.site / "ignore", ".config/ghostty/config\n")
    m.run("git", "config", "--global", "user.email", "site@example.invalid")
    m.run("git", "config", "--global", "pull.rebase", "false")
    with (m.home / ".zshrc").open("a") as stream:
        stream.write("export INSTALLER=2\n")
    assert m.sync() == "ok\n"
    # A Pack that only the Site kit declares needs no second question.
    assert (m.home / ".agents/skills/site/SKILL.md").exists()
    # One MCP entry without its program does not keep the others out.
    assert {"good", "playwright"} <= json.loads(m.read(".claude.json"))["mcpServers"].keys()
    assert "absent" not in m.read(".claude.json")

    rules, zshrc, git = (m.upstream / p for p in ("references/CLAUDE.md", "stow/zsh/.zshrc", "stow/git/.gitconfig"))
    rules.write_text(rules.read_text() + "New upstream rule.\n")
    zshrc.write_text(zshrc.read_text() + "export UPSTREAM_LINE=1\n")
    git.write_text(git.read_text().replace("[pull]\n\trebase = true", "[pull]\n\trebase = merges\n\toctopus = x"))
    m.commit(m.upstream)
    (m.bins / "not-here").symlink_to(REPO / "tests/chezmoi/stub.py")  # its program is installed later
    assert m.sync() == "ok\n"
    assert m.read(".claude/CLAUDE.md").endswith("New upstream rule.\n\nSite rule.\n")
    assert "UPSTREAM_LINE" in m.read(".config/shell/zshrc") and "INSTALLER=2" in m.read(".zshrc")
    assert m.read(".zshrc").count(".config/shell/zshrc\"") == 2  # one line: the test and the source
    assert "absent" in m.read(".claude.json")
    assert m.run("git", "config", "user.email").strip() == "site@example.invalid"
    assert m.run("git", "config", "pull.rebase").strip() == "false"  # the Machine wins
    assert m.run("git", "config", "pull.octopus").strip() == "x"  # upstream's other values arrive
    assert m.run("git", "status", "--porcelain", cwd=m.source) == ""

    if (m.bins / "zsh").exists():
        # brew, starship and the rest are not here; only the order of our own files matters.
        shell = subprocess.run([m.bins / "zsh", "-ic", 'alias ll; print -r -- "$SITE_LINE$UPSTREAM_LINE$INSTALLER"; alias dots'],
                               cwd=m.home, env=m.env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        has(shell.stdout, "ll='echo site'", "112", "fleet-sync")

    page = m.check("--site")
    has(page, "rules.md: 11 bytes", "MCP good", "Pack extra (site)", 'tool fixture "1"', "shell.sh: 2 lines",
        'MCP playwright args: ["--isolated", "--headless"] -> ["--isolated"]', 'tool node "latest" -> "22"',
        "tool grok is not installed", "upstream does not write .config/ghostty/config", "Problems\n  none")
    keeping(m)
    print("ok: upstream changes the rules, shell and Git files; the site's and the Machine's lines stay")


def keeping(m):
    """Upstream adds a file that is already here; a skill and an MCP entry have a hand edit."""
    m.write(m.home / ".config/mine", "mine\n")
    m.write(m.home / ".config/equal", "equal\n")
    m.write(m.upstream / "home/dot_config/mine", "upstream\n")
    m.write(m.upstream / "home/dot_config/equal", "equal\n")
    m.commit(m.upstream)
    m.write(m.home / ".config/empty", "data\n")  # an empty source file tells chezmoi to delete the target
    m.write(m.upstream / "home/dot_config/empty", "")
    m.commit(m.upstream)
    for _ in range(2):  # the second time, the checkout already has the new file
        has(m.sync(1), "upstream has a file that this Machine already has: .config/empty (to keep your own copy", ".config/mine (to keep")
        assert m.read(".config/mine") == "mine\n"
    has(m.check("--brief"), "already has: .config/mine")
    has(m.check("--site", code=1), ".config/mine: yours, but upstream also has it")
    ignore = m.site / "ignore"
    ignore.write_text(ignore.read_text() + ".config/mine\n.config/empty\n")
    assert m.sync() == "ok\n" and m.read(".config/empty") == "data\n" and m.read(".config/mine") == "mine\n"
    m.write(m.upstream / "home/dot_config/equal", "changed\n")
    m.commit(m.upstream)
    assert m.sync() == "ok\n" and m.read(".config/equal") == "changed\n"

    replaced = m.home / ".local/state/fleet/replaced"
    assert not replaced.exists()  # our own replacements so far need no copy
    m.write(m.home / ".claude/skills/sample/SKILL.md", "edited by hand\n")
    config = m.home / ".claude.json"
    data = json.loads(config.read_text())
    data["mcpServers"]["good"]["args"] = ["by-hand"]
    config.write_text(json.dumps(data))
    # A shell can select another Claude profile. The Belt leaves it alone.
    other = m.home / "work-profile/.claude.json"
    m.write(other, '{"mcpServers": {"good": {"command": "mine"}}}')
    m.env["CLAUDE_CONFIG_DIR"] = str(other.parent)
    m.env["CODEX_HOME"] = str(other.parent)
    codex = m.bins / "codex"  # and a Harness that is installed later gets its entries
    codex.unlink()
    (m.home / ".codex/config.toml").unlink()
    for name, text in (("skills.toml", "# changed\n"), ("mcp.toml", '[mcp.more]\ncommand = "git"\n')):
        (m.site / name).write_text((m.site / name).read_text() + text)
    assert m.sync() == "ok\n"
    assert not (m.home / ".codex/config.toml").exists()
    codex.symlink_to(REPO / "tests/chezmoi/stub.py")
    assert m.sync() == "ok\n"
    has(m.read(".codex/config.toml"), "good", "playwright")
    assert other.read_text() == '{"mcpServers": {"good": {"command": "mine"}}}' and len(list(other.parent.iterdir())) == 1
    del m.env["CLAUDE_CONFIG_DIR"], m.env["CODEX_HOME"]
    copies = {p.name: p.read_text() for p in replaced.rglob("*") if p.is_file()}
    assert sorted(copies) == ["SKILL.md", "claude-mcp-good.json"] and copies["SKILL.md"] == "edited by hand\n"
    has(copies["claude-mcp-good.json"], "by-hand")
    has(m.check("--brief"), "replaced a version that the Belt did not install. A copy is in ~/.local/state/fleet/replaced/")
    shutil.rmtree(replaced)
    assert m.sync() == "ok\n" and not replaced.exists()
    # The line that loads upstream's setup comes back; a line for a similar file does not count.
    entry = m.read(".zshrc")
    m.write(m.home / ".zshrc", 'source "$HOME/.config/shell/zshrc.local"\n')
    assert m.sync() == "ok\n"
    has(m.read(".zshrc"), '&& source "$HOME/.config/shell/zshrc"\nsource "$HOME/.config/shell/zshrc.local"')
    m.write(m.home / ".zshrc", entry)
    text = (m.site / "mcp.toml").read_text()
    (m.site / "mcp.toml").write_text(text.replace('[mcp.more]\ncommand = "git"\n', ""))
    m.run("chezmoi", "apply", "--no-tty")


def faults(m):
    """Each fault names the file and what to do. None of them loses a change."""
    def problem(name, text, *expected, code=1):
        path = m.site / name
        old = path.read_text() if path.exists() else None
        m.write(path, text)
        page = m.check("--site", code=code)
        has(page, *expected)
        stops = ("not valid TOML", "bytes", "must be a table", "with !", "another Pack")
        reason = m.sync(1) if any(text in expected[0] for text in stops) else ""
        if reason:
            has(reason, "stopped: Site kit:", expected[0])
            has(m.check("--brief"), expected[0])
        path.unlink() if old is None else path.write_text(old)

    problem("mcp.toml", '[mcp.good]\ncommand = = "secret-value"\n', "mcp.toml is not valid TOML (line 2, column 11)")
    assert "secret-value" not in m.read(".local/state/fleet/last-sync")
    problem("mcp.toml", '[mcp]\ngood = "git"\n', "mcp.good must be a table")
    problem("skills.toml", '[packs]\nextra = 1\n', "packs.extra must be a table")
    problem("skills.toml", '[packs.extra]\nskills = { site = "true" }\n', "skills of Pack extra must be a table")
    problem("ignore", "!.gitconfig\n", "ignore: a pattern with ! is not possible")
    problem("skills.toml", "[packs.extra]\n" + m.repo + "skills = { sample = true }\n", "is reserved, or another Pack has it")
    problem("external.toml", 'mcp = "x"\n', "Expected a list of names for mcp")
    problem("rules.md", "x" * 24000, "bytes with upstream's. The limit is 23999")
    problem("mpc.toml", "", "mpc.toml: nothing reads this file. Did you mean mcp.toml?")
    problem("mcp.toml", '[mpc.good]\ncommand = "git"\n', "nothing reads [mpc]. Known: mcp")
    problem("mcp.toml", '[mcp.gone]\ncommand = "gone"\n', "MCP gone is skipped for agy, claude, codex: command gone is not installed")
    problem("mcp.toml", '[mcp.playwright]\ncommand = "playwright-mcp"\n', "MCP playwright is the same as upstream")
    problem("mcp.toml", "[mcp.odd]\ncommand = 123\n[mcp.late]\ncommand = \"git\"\n", "MCP odd is skipped", "must be text")
    problem("skills.toml", "[packs.extra]\nskills = { site = true }\n", "Pack extra needs repo and skills")
    problem("ignore", ".config/ghosty\n", ".config/ghosty is not an upstream file")
    problem("external.toml", 'mcp = ["good"]\n', "MCP good has two owners")
    if (m.bins / "zsh").exists():
        problem("shell.sh", "if true; then\n", "shell.sh: syntax error")
    assert m.sync() == "ok\n"

    # An edit of an upstream file: the message says where the lines belong.
    rules = m.home / ".claude/CLAUDE.md"
    original = rules.read_text()
    rules.write_text(original + "mine\n")
    has(m.sync(1), "edited deployed target: .claude/CLAUDE.md (put your lines in ~/.config/fleet/site/rules.md)")
    has(m.check("--site", code=1), ".claude/CLAUDE.md: changed after chezmoi wrote it")
    assert rules.read_text() == original + "mine\n"
    m.run("chezmoi", "apply", "--force", rules)  # the guide's way back
    assert rules.read_text() == original
    tools = m.source / "home/.chezmoidata/tools.toml"
    tools.write_text(tools.read_text() + 'mine = "1"\n')
    has(m.sync(1), "dirty source checkout: home/.chezmoidata/tools.toml (put your lines in ~/.config/fleet/site/mise.toml)")
    m.commit(m.source)
    m.write(m.upstream / "home/dot_new", "new\n")
    m.commit(m.upstream)
    has(m.sync(1), "1 local commit(s) in the upstream checkout block 1 from upstream: home/.chezmoidata/tools.toml")
    has(m.check("--site", code=1), "tools.toml: changed in the upstream checkout: put your lines in ~/.config/fleet/site/mise.toml")
    # The guide's way out: keep the commit on a branch, then follow upstream again.
    m.run("git", "branch", "my-changes", cwd=m.source)
    m.run("git", "reset", "-q", "--keep", "@{upstream}", cwd=m.source)
    assert m.sync() == "ok\n" and m.read(".new") == "new\n"

    # Upstream itself is broken, or cannot be reached.
    m.write(m.upstream / "home/dot_bad.tmpl", "{{ fail \"fixture template\" }}\n")
    m.commit(m.upstream)
    has(m.sync(1), "chezmoi failed: error in the template of .bad")
    assert "fixture template" not in m.read(".local/state/fleet/last-sync")
    has(m.sync(1), "error in the template of .bad")  # and again, until upstream repairs it
    (m.upstream / "home/dot_bad.tmpl").unlink()
    m.commit(m.upstream)
    assert m.sync() == "ok\n"
    secret = "https://user:hidden@example.invalid/pack"
    (m.site / "skills.toml").write_text(f'[packs.extra]\nrepo = "{secret}"\nskills = {{ site = true }}\n')
    has(m.sync(1), "chezmoi failed: a skill was not installed. Run: chezmoi apply")
    assert "hidden" not in m.read(".local/state/fleet/last-sync")
    m.run("git", "remote", "set-url", "origin", m.temp / "gone", cwd=m.source)
    has(m.sync(1), "cannot get upstream's changes")
    print("ok: each Site kit fault, a changed upstream file, a local commit and the way out")


if __name__ == "__main__":
    if sys.platform != "darwin":  # the zsh files are for macOS; smoke.py covers the other Platforms
        sys.exit()
    with tempfile.TemporaryDirectory(prefix="fleet-site-") as folder:
        machine = Machine(Path(folder).resolve())
        leave_stow(machine)
        updates(machine)
        faults(machine)
