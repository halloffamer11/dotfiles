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

## The steps

1. Install the two tools: `brew install chezmoi mise`
2. Get upstream in a new, separate checkout:

   ```
   export GIT_CONFIG_GLOBAL=/dev/null
   chezmoi init https://github.com/halloffamer11/dotfiles.git
   git -C "$(chezmoi source-path)" remote set-url --push origin no-push
   unset GIT_CONFIG_GLOBAL
   ```

   Choose the Packs of skills. To the question about the shell, Git, editor and terminal files, answer **no**: step 5 changes it.
3. See what would change:

   ```
   python3 "$(chezmoi source-path)/../scripts/leave-stow.py"
   ```

   It lists your files that chezmoi changes, and each file in `~/dotfiles` with contents that upstream never had.
   It does not list a file that you deleted there, or one that Git ignores, except `local.mk`.
   If it says `Stop`, move the named file or link aside.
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
   python3 "$(chezmoi source-path)/../scripts/leave-stow.py" --apply
   ```

   It saves each file that it replaces and your edits from `~/dotfiles`. **Write down the line `To go back: ...`.**
   A file that you listed in the Site kit's `ignore` stays a link into `~/dotfiles`. Replace it with a copy, for example
   `cp -L ~/FILE ~/FILE.new && mv ~/FILE.new ~/FILE`.
6. Close every old terminal, because it still has the old `dots`. In a new one, run `fleet-check --site`, then `fleet-check`.
   They name each problem and the place to correct it. When a tool comes from both Homebrew and mise, remove one of the two.

## After the move

- **Update with `dots`** (the same as `fleet-sync`, then `fleet-check`). If it stops, it says why: [what to do](site-kit.md#update).
- `git pull` in `~/dotfiles` is no longer the update. `make apply` there leaves the moved files alone. If that folder is
  still at an old version, `make apply` stops with a list of conflicts. That is harmless: nothing changed.
- Keep `~/dotfiles` while you use WezTerm, Hammerspoon or the Herdr app: their files stay with Stow.
- `~/.zshrc`, `~/.zprofile` and `~/.gitconfig` now belong to this Mac. You and installers can write in them.
  Each has one line that loads upstream's part. Do not edit upstream's parts: `~/.config/shell/` and `~/.config/git/config`.

## The way back

| You want | Do this |
| --- | --- |
| Everything as before the move | The line that step 5 printed: `python3 .../leave-stow.py --undo FOLDER`. The folders are in `~/.local/state/fleet/before-chezmoi/` |
| Only one file back in your own hands | Add its path to `~/.config/fleet/site/ignore`, for example `.zshrc`. chezmoi then never writes it. Remove the path to give it back. Without its line that loads upstream's part, `.zshrc` has no `dots`: use `~/.local/bin/fleet-sync` |

`--undo` puts the old files and links back, and first saves what you changed since. Tools, skills and MCP entries stay.
It does not touch a file that was in `ignore` at step 5. To give such a file back to Stow, move your copy aside and run `make -C ~/dotfiles configs`.
