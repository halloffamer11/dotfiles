#!/bin/sh
# Real Git in a throwaway home, with a stub for the credential scanner.
. "$(dirname "$0")/lib.sh"
h=$(fresh_home)
trap 'rm -rf "$h"' EXIT
mkdir -p "$h/dotfiles/scripts" "$h/.config/git" "$h/public-repos"
cp "$REPO/scripts/public_review.py" "$h/dotfiles/scripts/"
export HOME="$h" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
export GITLEAKS="$h/scanner" GIT_LFS="$h/no-lfs"
printf '#!/bin/sh\necho "$*" >> "$HOME/scans"\n' > "$GITLEAKS"
chmod +x "$GITLEAKS"
repo="$h/public-repos/sample"
git init -q "$repo"
git init -q --bare "$h/remote"
g() { git -C "$repo" "$@"; }
g config user.email test@example.invalid
g config user.name Test
g config core.hooksPath "$REPO/stow/git/.config/git/hooks"
g remote add origin "$h/remote"
record() { printf '%s\n' "$1" > "$repo/file" && g add file && g commit -qm test; }
record safe || bad "clean public commit"
g push -q origin HEAD:main || bad "clean public push"
check "outgoing commits reach scanner" grep -q -- '--log-opts=' "$h/scans"
check "staged changes reach scanner" grep -q -- '--staged' "$h/scans"
printf 'private-marker\n' > "$h/.config/git/public-deny"
for sample in private-marker "/Users"/alice/data "name@"gmail.com "server."internal "192."168.1.2; do
  result=$(record "$sample" 2>&1) && bad "public marker accepted"
  check "review blocked public marker" has "$result" 'Public review blocked'
  case "$result" in *"$sample"*) bad "review disclosed marker" ;; esac
done
(GITLEAKS="$h/missing" record safe-again) >/dev/null 2>&1 && bad "missing scanner allowed"
g worktree add -q --detach "$h/tree" HEAD
(repo="$h/tree"; record private-marker) >/dev/null 2>&1 && bad "linked worktree bypassed guard"
# Even a transient addition in an intermediate commit must stop a push.
printf 'private-marker\n' > "$repo/file"
g -c core.hooksPath=/dev/null commit -qam intermediate || bad "fixture commit"
record safe || bad "clean removal"
result=$(g push -q origin HEAD:main 2>&1) && bad "intermediate marker published"
check "outgoing history is checked" has "$result" 'Public review blocked'
finish
