# Move a Mac from Stow to chezmoi

For a Mac where the updates of `~/dotfiles` stop at conflicts. You need the network: step 5 also installs tools.
You can stop at any time before step 5: until then, none of your present files has changed.

**Why it conflicts.** `~/.zshrc`, `~/.gitconfig` and others are links into `~/dotfiles`. Each local edit,
also one by an installer or `git config --global`, changes upstream's file. After the move they are copies, and your lines have their own place.

**Before you start**

- Do not run `dots` or `make apply`, and do not repair a conflict in `~/dotfiles`. The move only reads that folder.
- Do not add lines to `~/.zshrc` or `~/.gitconfig` until step 5 is done.
- If Git needs a proxy or a certificate file here, set both in this terminal first, because step 2
  hides your `~/.gitconfig`: `export HTTPS_PROXY=...` and `export GIT_SSL_CAINFO=...`
- Use one terminal for all steps, and keep it open until step 6 is good.

## The steps

1. Install the two tools: `HOMEBREW_NO_AUTO_UPDATE=1 brew install chezmoi mise`
2. Get upstream in a new, separate checkout, and block a push from it. Paste all lines together:

   ```
   ( export GIT_CONFIG_GLOBAL=/dev/null
     [ "${XDG_CONFIG_HOME:-$HOME/.config}" = "$HOME/.config" ] &&
     [ "${XDG_DATA_HOME:-$HOME/.local/share}" = "$HOME/.local/share" ] &&
     { rmdir ~/.local/share/chezmoi 2>/dev/null; [ ! -e ~/.local/share/chezmoi ]; } && [ ! -e ~/.config/chezmoi ] &&
     chezmoi init https://github.com/halloffamer11/dotfiles.git &&
     git -C ~/.local/share/chezmoi remote set-url --push origin no-push &&
     [ -f ~/.local/share/chezmoi/scripts/leave-stow.py ] &&
     echo "Ready for step 3" || echo "STOP: do not continue" )
   ```

   It asks three questions. Packs of skills: choose. T3 Antigravity instance IDs: press Enter.
   The shell, Git, editor and terminal files: **no**, because step 5 changes it.
   It must end with `Ready for step 3`. `STOP` with no other message means that chezmoi is already in use here, or that
   your `XDG_CONFIG_HOME` or `XDG_DATA_HOME` is not the usual folder: these steps are then not for this Mac.
   After a network error you can paste the lines again: `rmdir` removes only the empty folder that the error left.
3. See what would change:

   ```
   python3 ~/.local/share/chezmoi/scripts/leave-stow.py
   ```

   It lists your files that chezmoi changes, and each file in `~/dotfiles` with contents that upstream never had.
   It does not list a file that you deleted there, or one that Git ignores, except `local.mk`.
   If it says `Stop`, do what it says. Never move `~/.zshrc`, `~/.zprofile` or `~/.gitconfig` aside, and do not put them in `ignore` before the move.
4. Put the lines that you want to keep from those files in one of these places. Create the file if it is not there.

   | Lines | Place |
   | --- | --- |
   | Git name, email, proxy, certificate, any Git option | `~/.gitconfig.local` |
   | Shell lines for this Mac only | `~/.zshrc.local` |
   | Shell lines for every Mac of this site | `~/.config/fleet/site/shell.sh` |
   | Rules for the agents | `~/.config/fleet/site/rules.md` |
   | Tools, MCP servers, skills, a file that must stay yours | [The Site kit](site-kit.md#what-goes-where) |

   Put no password or token in the Site kit.
5. Move:

   ```
   python3 ~/.local/share/chezmoi/scripts/leave-stow.py --apply
   ```

   It saves each file that it replaces and your edits from `~/dotfiles`. **Write down the line `To go back: ...`.**
   It must end with your correct Git name and email, and `Done`. If it says that something does not work, correct that file and continue with step 6, or go back.
   A file that you listed in the Site kit's `ignore` stays a link into `~/dotfiles`. Replace it with a copy:
   `f=~/FILE; t=$(mktemp "$f.XXXXXX") && cp -pL "$f" "$t" && mv "$t" "$f"`
6. Open a new terminal. `alias dots` must show `fleet-sync && fleet-check`. If not, remove the old `alias dots=` line from your own files.
   Then run `fleet-check --site` and `fleet-check`. They name each problem and the place to correct it.
   When a tool comes from both Homebrew and mise, remove one of the two. Then close every old terminal: they still have the old `dots`.

## After the move

- **Update with `dots`** (the same as `fleet-sync`, then `fleet-check`). If it stops, it says why: [what to do](site-kit.md#update).
- Do not use `git pull` and `make` in `~/dotfiles` for this any more. A new version of its Makefile leaves the moved
  files alone and names `fleet-sync`. An old version does not know about the move, and can add links again.
- Keep `~/dotfiles` while you use WezTerm, Hammerspoon or the Herdr app: their files stay with Stow.
- `~/.zshrc`, `~/.zprofile` and `~/.gitconfig` now belong to this Mac. You and installers can write in them.
  `.zshrc` has one line that loads upstream's shell part, and `.zprofile` one that finds mise's tools. Leave these two lines.
  Git reads upstream's part itself, before yours. Do not edit upstream's parts: `~/.config/shell/` and `~/.config/git/`.

## The way back

| You want | Do this |
| --- | --- |
| Everything as before the move | The line that step 5 printed: `python3 .../leave-stow.py --undo FOLDER`. The folders are in `~/.local/state/fleet/before-chezmoi/` |
| Only one file back in your own hands, after the move | Add its path to `~/.config/fleet/site/ignore`, for example `.zshrc`. chezmoi then never writes it. Remove the path to give it back. Without its line that loads upstream's part, `.zshrc` has no `dots`: use `~/.local/bin/fleet-sync` |

`--undo` puts the old files and links back, and first saves what you changed since. Tools, skills and MCP entries stay.
It brings back everything as it was: also a conflict that was in `~/.zshrc` or `~/.gitconfig` before the move.
It does not touch a file that was in `ignore` at step 5. To give such a file back to Stow, move your copy aside and run `make -C ~/dotfiles configs`.
