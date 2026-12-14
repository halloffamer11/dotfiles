"""Review staged or outgoing public changes without logging matched content."""
import os
from pathlib import Path
import re
import subprocess
import sys


RULES = {
    "local path": rb"(?<![\w./-])/(?:Users|home)/[\w.-]+/|(?:~|\$HOME|\$\{HOME\})/(?:repos|projects|Documents|private|hq|\.ssh)(?:/|\b)",
    "private host": rb"\b[\w.-]+\.(?:ts\.net|internal|lan|home\.arpa)\b|\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2}\b",
    "personal email": rb"[\w.+-]+@(?:gmail|icloud|outlook|hotmail|yahoo|protonmail)\.com\b",
    "personal number": rb"\b\d{3}-\d{2}-\d{4}\b|(?<!\d)\(\d{3}\) \d{3}-\d{4}\b",
}


def git(*args):
    return subprocess.check_output(["git", *args], stdin=subprocess.DEVNULL)


def review(data):
    findings = [label for label, pattern in RULES.items() if re.search(pattern, data, re.I)]
    deny = Path.home() / ".config/git/public-deny"
    if deny.exists() and any(item.strip() in data for item in deny.read_bytes().splitlines() if item.strip()):
        findings.append("local deny list")
    if findings:
        sys.exit("Public review blocked this change (" + ", ".join(findings) +
                 "). Inspect the staged or outgoing changes locally.")


def changes(command, *args):
    diff = git(command, *args, "--no-ext-diff", "--no-textconv", "--no-renames",
               "--no-color", "-U0", "--")
    review(b"\n".join(line[1:] for line in diff.splitlines() if line.startswith(b"+")))


def outgoing(remote):
    for line in sys.stdin.buffer:
        _, tip, _, base = line.decode(errors="replace").split()
        if not all(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", oid) for oid in (tip, base)):
            sys.exit("Cannot verify push revisions")
        if not tip.strip("0"):
            continue
        # A new branch has no old tip. Exclude only this remote's known history.
        revisions = [tip + "^0"]
        if base.strip("0"):
            revisions.append("^" + base + "^0")
        elif re.fullmatch(r"[\w.-]+", remote):
            revisions.extend(["--not", "--remotes=" + remote])
        commits = git("rev-list", *revisions).decode().splitlines()
        for commit in commits:
            review(git("show", "-s", "--format=%B", commit))
            changes("diff-tree", "--root", "--no-commit-id", "-r", "-m", "-p", commit)
        if commits:
            subprocess.run([os.environ.get("GITLEAKS", "gitleaks"), "git", "--redact",
                            "--no-banner", "--log-level", "warn", "--log-opts=" + " ".join(revisions)],
                           stdin=subprocess.DEVNULL, check=True)


if __name__ == "__main__":
    try:
        if sys.argv[1] == "pre-commit":
            changes("diff", "--cached")
        elif sys.argv[1] == "pre-push":
            outgoing(sys.argv[2])
        else:
            sys.exit("Unknown review action")
    except (OSError, subprocess.CalledProcessError, ValueError):
        sys.exit("Public review could not complete. Check Git, Gitleaks and local review settings.")
