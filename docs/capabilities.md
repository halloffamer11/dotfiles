# Capabilities

A Capability is a promise that each Platform keeps with its own tool. Check it by hand after a change.
"None yet" is a valid entry, not a defect.

| Capability | Promise | macOS | Omarchy |
| --- | --- | --- | --- |
| Theme source | See below | One fixed dark theme in each tool's own file | Omarchy's live theme folder |
| Package manifest | Each tool has one intended source and one copy | Commands: mise (`home/.chezmoidata/tools.toml`). Apps: the `Brewfile`. The Herdr app installs itself. Until a Mac uses mise, the `Brewfile` supplies the commands too | Omarchy's mise list and pacman packages first. The Belt's mise list adds the rest |
| Dictation | Hold or toggle a key, speak, and the text appears at the cursor | VoiceInk. Gap: no list here names its source | Voxtype |
| Meeting recording | Record both sides of a call and get a transcript | Hammerspoon starts `audiotee` (system sound), `mictee` (microphone) and `meeting-notes` (transcript) | None yet |

## Theme source

- **Omarchy:** one theme change reaches the terminal and the statusline. *Check:* change the theme; both change.
- **macOS:** the theme does not follow the system's light or dark mode, and the palettes may differ. Each has one place:
  Ghostty `stow/ghostty/.config/ghostty/config`; the statusline's built-in palette in
  `stow/claude/.claude/statusline.sh`; Neovim `stow/nvim/.config/nvim/lua/plugins/colorscheme.lua`.
  *Check:* change the system to light; all three stay dark.

## The other checks

- **Package manifest:** `mise ls` shows nothing missing, and `fleet-check` reports no second copy except one that you keep
  on purpose. On macOS, `brew bundle check` passes and the Herdr app opens. On Omarchy, `pacman -Q <package>` finds each pacman tool.
- **Dictation:** dictate one sentence into a terminal.
- **Meeting recording:** record one minute; both voices are in the transcript.
