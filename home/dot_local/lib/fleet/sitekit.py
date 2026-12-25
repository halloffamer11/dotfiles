"""Compare the Site kit with upstream. Read-only: it never writes a file."""

import difflib
import json
import re
import shutil
import subprocess
import tomllib

from declarations import HOME, external, installed_harnesses, mcp_arguments, selections

SITE = HOME / ".config/fleet/site"
RULES_LIMIT = 24000
# Each file the Site kit can have, and its tables. None: another tool reads the whole file.
FILES = {"rules.md": None, "mcp.toml": {"mcp"}, "skills.toml": {"packs"}, "mise.toml": None,
         "external.toml": {"mcp", "skills"}, "ignore": None, "shell.sh": None}
UPSTREAM = ('{{ dict "platform" .platform "mcp" .mcp "packs" .packs "tools" .tools '
            '"selected" (includeTemplate "selected-packs" . | fromJson) | toJson }}')
# Where a change belongs, by the path of the upstream file or of its deployed copy.
PLACES = [
    (r"references/CLAUDE\.md|\.claude/CLAUDE\.md|\.codex/AGENTS\.md|\.gemini/AGENTS\.md|.*global-rules", "rules.md"),
    (r"home/\.chezmoidata/mcp\.toml", "mcp.toml"),
    (r"home/\.chezmoidata/packs\.toml", "skills.toml"),
    (r"home/\.chezmoidata/tools\.toml|.*mise/conf\.d/50-belt\.toml.*", "mise.toml"),
    (r"(home/dot_config|\.config)/shell/.*|stow/zsh/.*", "shell.sh"),
]


def place(path):
    """Say where a local change to this upstream file belongs."""
    for pattern, name in PLACES:
        if re.fullmatch(pattern, path):
            return f"put your lines in {show(SITE / name)}"
    if re.fullmatch(r"stow/git/\.gitconfig|(home/dot_config|\.config)/git/config.*", path):
        return "put your settings in ~/.gitconfig"
    return f"to keep your own copy, add its path under ~ to {show(SITE / 'ignore')}"


def show(path):
    return f"~/{path.relative_to(HOME)}" if HOME in path.parents else str(path)


def read(name):
    """One TOML file of the Site kit. A parse error names the place, not the contents."""
    path = SITE / name
    if not path.exists():
        return {}
    try:
        with path.open("rb") as stream:
            return tomllib.load(stream)
    except tomllib.TOMLDecodeError as exc:
        where = re.search(r"at (line \d+, column \d+|end of document)", str(exc))
        raise ValueError(f"{name} is not valid TOML ({where[1] if where else 'unknown place'})") from None
    except UnicodeDecodeError:
        raise ValueError(f"{name} is not UTF-8 text") from None


def faults(rules):
    """What stops a sync: files that chezmoi cannot read. `rules` is upstream's rules file."""
    for name in ("mcp.toml", "skills.toml", "mise.toml", "external.toml"):
        try:
            data = read(name)
        except (OSError, ValueError) as exc:
            yield str(exc) if isinstance(exc, ValueError) else f"{name} cannot be read"
            continue
        if name in ("mcp.toml", "skills.toml"):
            key = "mcp" if name == "mcp.toml" else "packs"
            entries = data.get(key, {})
            if not isinstance(entries, dict):
                yield f"{name}: {key} must be a table, such as [{key}.example]"
                continue
            for entry, value in entries.items():
                if not isinstance(value, dict):
                    yield f"{name}: {key}.{entry} must be a table, [{key}.{entry}]"
                elif key == "packs" and not (isinstance(value.get("skills", {}), dict) and
                                             all(isinstance(on, bool) for on in value.get("skills", {}).values())):
                    yield f"{name}: skills of Pack {entry} must be a table of true or false, such as {{ name = true }}"
    try:
        external(SITE / "external.toml")
    except ValueError as exc:
        if not isinstance(exc, tomllib.TOMLDecodeError):
            yield str(exc)
    except OSError:
        pass  # reported above
    if (SITE / "ignore").exists() and re.search(r"(?m)^\s*!", (SITE / "ignore").read_text(errors="replace")):
        yield "ignore: a pattern with ! is not possible. It could give chezmoi a file that Stow owns"
    if (SITE / "rules.md").exists():
        size = rules_size(rules)
        if size >= RULES_LIMIT:
            yield f"rules.md: the rules are {size} bytes with upstream's. The limit is {RULES_LIMIT - 1}"


def pack_faults(data):
    """What stops the skill installation. `data` is the merged declarations, upstream's and the site's."""
    try:
        selections(data)
    except (ValueError, KeyError) as exc:
        yield f"skills.toml: {exc}" if isinstance(exc, ValueError) else "skills.toml: a Pack needs repo and skills"


def rules_size(rules):
    return rules.stat().st_size + 1 + (SITE / "rules.md").stat().st_size


def flat(value, prefix=""):
    if not isinstance(value, dict):
        return {prefix: value}
    result = {}
    for key, item in value.items():
        result.update(flat(item, f"{prefix}.{key}" if prefix else key))
    return result


def differences(base, site):
    """The fields that the site changes: 'field: upstream value -> site value'."""
    old = flat(base)
    for key, value in flat(site).items():
        if key not in old or old[key] != value:
            before = json.dumps(old[key]) if key in old else "(none)"
            yield (f"{key}: " if key else "") + f"{before} -> {json.dumps(value)}"


def survey(data, rules, ignored):
    """Return (adds, overrides, problems), each a list of (file, text)."""
    adds, overrides, problems = [], [], []
    present = sorted(p.name for p in SITE.iterdir()) if SITE.is_dir() else []
    for name in present:
        if name in FILES or name.startswith((".", "README", "LICENSE")):
            continue
        close = difflib.get_close_matches(name, FILES, n=1)
        problems.append((name, "nothing reads this file" + (f". Did you mean {close[0]}?" if close else "")))
    for name, keys in FILES.items():
        if keys:
            for key in sorted(read(name).keys() - keys):
                problems.append((name, f"nothing reads [{key}]. Known: {', '.join(sorted(keys))}"))

    if "rules.md" in present:
        size = (SITE / "rules.md").stat().st_size
        adds.append(("rules.md", f"{size} bytes after upstream's rules ({rules_size(rules)} of {RULES_LIMIT - 1})"))

    def compare(name, kind, site, base, describe):
        for entry, value in site.items():
            if entry not in base:
                adds.append((name, f"{kind} {entry}{describe(value)}"))
                continue
            changes = list(differences(base[entry], value))
            overrides.extend((name, f"{kind} {entry} {change}") for change in changes)
            if not changes:
                problems.append((name, f"{kind} {entry} is the same as upstream. You can remove it"))

    servers = read("mcp.toml").get("mcp", {})
    compare("mcp.toml", "MCP", servers, data["mcp"], lambda _: "")
    for entry, value in servers.items():
        merged = {**data["mcp"].get(entry, {}), **value}
        for other in ({"url"} if value.get("command") else {"command", "args"} if value.get("url") else ()):
            if other not in value:
                merged.pop(other, None)  # as the site-table template does
        reasons = {}
        for harness in sorted(installed_harnesses()):
            try:
                reason = mcp_arguments(harness, entry, merged, data["platform"])[1]
            except ValueError as exc:
                reason = str(exc)
            if reason and reason not in ("other Platform", "disabled"):
                reasons.setdefault(reason, []).append(harness)
        for reason, harnesses in reasons.items():
            problems.append(("mcp.toml", f"MCP {entry} is skipped for {', '.join(harnesses)}: {reason}"))

    packs = read("skills.toml").get("packs", {})
    compare("skills.toml", "Pack", packs, data["packs"], lambda pack: " (" + ", ".join(
        sorted(name for name, on in pack.get("skills", {}).items() if on is True)) + ")")
    for pack, value in packs.items():
        if pack not in data["packs"] and not (isinstance(value.get("repo"), str) and value.get("skills")):
            problems.append(("skills.toml", f"Pack {pack} needs repo and skills"))
        if pack not in data["selected"]:
            problems.append(("skills.toml", f"Pack {pack} is not selected on this Machine: run chezmoi init --prompt"))

    mise = read("mise.toml")
    tools = mise.get("tools", {})
    compare("mise.toml", "tool", tools if isinstance(tools, dict) else {}, data["tools"],
            lambda version: f" {json.dumps(version)}")
    settings = mise.get("settings", {})
    settings = settings if isinstance(settings, dict) else {}
    off = settings.get("disable_tools", [])
    overrides.extend(("mise.toml", f"tool {tool} is not installed") for tool in off if tool in data["tools"])
    problems.extend(("mise.toml", f"disable_tools: upstream has no tool {tool}") for tool in off if tool not in data["tools"])
    adds.extend(("mise.toml", f"section [{key}]") for key in mise
                if key != "tools" and not (key == "settings" and settings.keys() == {"disable_tools"}))

    if "shell.sh" in present:
        lines = len((SITE / "shell.sh").read_text(errors="replace").splitlines())
        if (HOME / ".config/shell/common.sh").exists():
            adds.append(("shell.sh", f"{lines} lines, read after upstream's shell setup"))
        else:
            problems.append(("shell.sh", "nothing reads it here: this Machine does not have upstream's zsh files"))
        shell = shutil.which("zsh") or shutil.which("bash")
        if shell and subprocess.run([shell, "-n", str(SITE / "shell.sh")], stdin=subprocess.DEVNULL,
                                    capture_output=True, timeout=8).returncode:
            problems.append(("shell.sh", f"syntax error. Run: {shell.split('/')[-1]} -n {show(SITE / 'shell.sh')}"))

    if "ignore" in present:
        for line in (SITE / "ignore").read_text(errors="replace").splitlines():
            pattern = line.strip()
            if not pattern or pattern.startswith("#"):
                continue
            overrides.append(("ignore", f"upstream does not write {pattern}"))
            if not re.search(r"[*?\[{!]", pattern) and pattern.rstrip("/") not in ignored:
                problems.append(("ignore", f"{pattern} is not an upstream file. Give its path under ~"))

    outside = external(SITE / "external.toml")
    for key, kind, declared in (("mcp", "MCP", data["mcp"].keys() | servers.keys()),
                                ("skills", "skill", {name for pack in data["selected"]
                                 for name, on in {**data["packs"].get(pack, {}).get("skills", {}),
                                                  **packs.get(pack, {}).get("skills", {})}.items() if on is True})):
        for name in sorted(outside[key]):
            adds.append(("external.toml", f"{kind} {name} belongs to another tool"))
            if name in declared:
                problems.append(("external.toml", f"{kind} {name} has two owners: the Belt also declares it"))
    return adds, overrides, problems


def upstream_edits(root, git):
    """Files changed on this Machine in the upstream checkout, not committed or not pushed."""
    files = {line[3:].split(" -> ")[-1].strip('"') for line in
             git("status", "--porcelain", "--untracked-files=all").splitlines()}
    try:
        files |= set(git("diff", "--name-only", "@{upstream}...HEAD").splitlines())
    except subprocess.CalledProcessError:
        pass  # no upstream branch; the Git report says so
    return sorted(files)
