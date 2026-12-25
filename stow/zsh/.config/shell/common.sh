# Commands that act the same on every Machine. ~/.zshrc reads this file last but one.
# Use only syntax that zsh and bash both accept.

export VISUAL="$EDITOR"

# `ls` and `lt` stay the Platform's own. `unalias` first: an alias of the same
# name would break the function below.
unalias ll la lg y 2>/dev/null || true
alias ll='eza -l --group-directories-first --icons=auto --git'
alias la='eza -la --group-directories-first --icons=auto --git'
alias lg='lazygit'

# Yazi: q changes to the folder you were in, Q stays. Returns Yazi's exit status.
y() {
  local tmp cwd rc
  tmp="$(mktemp "${TMPDIR:-/tmp}/yazi-cwd.XXXXXX")" || return 1
  command yazi "$@" --cwd-file="$tmp"
  rc=$?
  IFS= read -r -d '' cwd <"$tmp"
  [ -n "$cwd" ] && [ "$cwd" != "$PWD" ] && [ -d "$cwd" ] && builtin cd -- "$cwd"
  rm -f -- "$tmp"
  return "$rc"
}

# The Site kit's shell lines. ~/.zshrc.local comes after this file, so the Machine wins.
if [ -f "$HOME/.config/fleet/site/shell.sh" ]; then . "$HOME/.config/fleet/site/shell.sh"; fi
