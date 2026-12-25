# Upstream's zsh setup. Your own lines go in ~/.config/fleet/site/shell.sh (a whole site)
# or ~/.zshrc.local (this Machine). See docs/site-kit.md.

# --- Completion & history (previously provided by Oh My Zsh) ---
fpath=(~/.grok/completions/zsh $fpath)   # grok CLI completions; must precede compinit
autoload -Uz compinit && compinit
HISTFILE="$HOME/.zsh_history"
HISTSIZE=50000
SAVEHIST=50000
setopt share_history hist_ignore_all_dups hist_reduce_blanks

# --- Plugins (package-manager installed, sourced directly) ---
# Homebrew: <prefix>/share/<plugin>/<plugin>.zsh   Arch: /usr/share/zsh/plugins/<plugin>/<plugin>.zsh
if command -v brew >/dev/null 2>&1; then
  ZSH_PLUGIN_DIR="$(brew --prefix)/share"
else
  ZSH_PLUGIN_DIR="/usr/share/zsh/plugins"
fi
source "$ZSH_PLUGIN_DIR/zsh-autosuggestions/zsh-autosuggestions.zsh"
source "$ZSH_PLUGIN_DIR/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh"

# --- Environment ---
export EDITOR="nvim"
export PATH="$HOME/.local/bin:$PATH"
export PATH="$HOME/.grok/bin:$PATH"     # grok CLI
export PATH="$PATH:$HOME/.bun/bin"     # Bun global tools; keep existing providers first
# mise finds its tools through PATH, so it comes before the tools that start below.
if command -v mise >/dev/null 2>&1; then eval "$(mise activate zsh)"; fi

# --- Prompt (Starship) ---
eval "$(starship init zsh)"

# --- Aliases ---
# eza: ls carries the shared flags; lt builds on it via alias expansion.
# No theme.yml on purpose — default ANSI colors inherit the Ghostty palette.
alias ls='eza --group-directories-first --icons=auto'
alias lt='ls --tree --level=2'
alias pip='python3 -m pip'
# Update this Machine: the Stow way, then the chezmoi way where chezmoi owns the shell files.
alias dots='git -C ~/dotfiles pull --rebase && make -C ~/dotfiles apply; git -C ~/dotfiles status --short'
if [ -f "$HOME/.config/shell/zshrc" ]; then alias dots='fleet-sync && fleet-check'; fi

# --- Tool integrations ---
source <(fzf --zsh)
eval "$(zoxide init zsh)"

# --- Shared with bash, then the Site kit's shell.sh. After the lines above, so the later file wins ---
if [ -f "$HOME/.config/shell/common.sh" ]; then source "$HOME/.config/shell/common.sh"; fi

# --- Per-machine overrides (never committed) ---
if [ -f "$HOME/.zshrc.local" ]; then
	source "$HOME/.zshrc.local"
fi
