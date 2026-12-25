# The Site kit: your changes, apart from upstream's

**First check who owns your files.** Run `ls -l ~/.zshrc ~/.gitconfig`. An arrow to `dotfiles/stow/` means
that Stow owns them: each edit there, also `git config --global`, changes upstream's file. Do not
follow the rest of this guide yet. On a Mac, [move from the Stow links](#move-a-mac-from-the-stow-links) first.
On Omarchy, Bash stays on Stow for now: use `~/.bashrc.local` and `~/.gitconfig.local`, and `dots` to update.

**Never edit a file that upstream owns.** Upstream then updates without a conflict, because
no file has two writers. Your changes go in one of two places:

- **The Site kit**, `~/.config/fleet/site/`: for every Machine of one site, such as a workplace.
  It can be its own private repository. Upstream never writes there.
- **The Machine's own files**: `~/.zshrc`, `~/.zshrc.local`, `~/.zprofile` and `~/.gitconfig`.
  You and installers can write in them freely.

See what you have, and what is wrong with it:

```
fleet-check --site
```

It lists what the Site kit **adds**, what it **overrides** (upstream's value, then yours), and
each **problem** with the place to correct it. It changes nothing, and exits 1 when there is a problem.

## What goes where

| You want to | Put it in | Wins over upstream? |
| --- | --- | --- |
| Add rules for the agents | Site kit `rules.md` | It comes after upstream's rules. Both together: less than 24,000 bytes |
| Add or change an MCP server | Site kit `mcp.toml` | Yes, for each field you give |
| Turn off an MCP server | Site kit `mcp.toml`: `enabled = false` | Yes. An installed one stays until you remove it with its Harness CLI |
| Add a Pack of skills | Site kit `skills.toml` | No question at init: a Pack that only you declare is always installed |
| Turn off one skill of a Pack | Site kit `skills.toml`: `skills = { name = false }` | Yes. An installed copy stays until you remove it |
| Add a tool, or fix its version | Site kit `mise.toml`, `[tools]` | Yes |
| Not install one of upstream's tools | Site kit `mise.toml`: `[settings]`, `disable_tools = ["name"]` | Yes |
| Add shell lines: aliases, variables, PATH | Site kit `shell.sh` (zsh on macOS) | Yes, it is read after upstream's |
| Keep your own copy of an upstream file | Site kit `ignore`: its path under `~`, one per line | Yes. Upstream no longer writes that file. If it is still a Stow link, replace it with a copy first |
| Say that another tool installs a skill or server | Site kit `external.toml` | `fleet-check` then does not report it as unknown |
| Set your Git name, email or any Git option | `~/.gitconfig`, or `git config --global` | Yes. Upstream gives no name and email: without yours, a commit stops |
| Add shell lines for this Machine only | `~/.zshrc.local`, or `~/.zshrc` | Yes: `.zshrc.local` is read last, then the rest of `~/.zshrc` |

`~/.zshrc` has one line that loads upstream's file, and chezmoi puts that line back when it is
missing. chezmoi leaves the other lines alone. Upstream's parts are in `~/.config/shell/` and
`~/.config/git/config`: do not edit those.

Never put a password or token in the Site kit. Give the **name** of an environment variable.

## A complete example

```
~/.config/fleet/site/
  rules.md      mcp.toml      skills.toml      mise.toml
  shell.sh      ignore        external.toml
```

`rules.md`

```markdown
# Site rules
- Use the site's package mirror.
```

`mcp.toml`

```toml
[mcp.wiki]                      # new
url = "https://wiki.example.invalid/mcp"
secrets = ["WIKI_TOKEN"]        # the name of a variable, not its value

[mcp.playwright]                # upstream's entry: only args changes
args = ["--isolated"]
```

`skills.toml`

```toml
[packs.site]
repo = "https://git.example.invalid/skills.git"
skills = { release-notes = true }
```

`mise.toml`

```toml
[tools]
terraform = "latest"            # new
node = "22"                     # upstream says "latest"

[settings]
disable_tools = ["grok"]        # do not install upstream's
```

`shell.sh`

```sh
export HTTPS_PROXY="http://proxy.example.invalid:8080"
alias k='kubectl'
```

`ignore`

```
.config/ghostty/config
```

`external.toml`

```toml
skills = ["company-helper"]     # another tool installs it
mcp = []
```

Then run `fleet-sync`. All files are optional. `docs/bootstrap.md` lists every field of an MCP entry.

## Update

`fleet-sync` (on a Mac after the move, `dots` is the same and also runs `fleet-check`) gets upstream's changes, applies them with the Site kit, and updates the skills.
It checks first, and stops before it changes a file when it finds one of these. A tool, skill or MCP
server that cannot be installed stops it later, after the files are written. It then says which step failed.

| It says | Do this |
| --- | --- |
| `Site kit: mcp.toml is not valid TOML (line 3, ...)` | Correct that line |
| `edited deployed target: FILE (put your lines in ...)` | Move your lines there. Then `chezmoi apply --force ~/FILE` puts upstream's version back |
| `upstream has a file that this Machine already has: FILE` | Keep yours: add its path to `ignore`. Or take upstream's: copy yours away, then `chezmoi apply --force ~/FILE` |
| `dirty source checkout: FILE (put your lines in ...)` | Move your lines there. Then `git -C "$(chezmoi source-path)" restore --staged --worktree :/FILE`, or delete FILE if it is new |
| `N local commit(s) in the upstream checkout block ...` | See below |
| `cannot get upstream's changes` | Connect to the network, or sign in to the Git host |
| `chezmoi failed: mise did not install every tool` | Run `mise install` to see which. If this Machine cannot have it, add it to `disable_tools` |
| `chezmoi failed: ...` | Run `chezmoi apply` to see the details |

The skills and MCP servers of upstream and the Site kit replace your own version of the same skill or server.
A copy of any version that the Belt did not install is saved first, and `fleet-check` names it until you delete the copy.
The Belt writes to the default profile of Claude and Codex only. A profile that you select with
`CLAUDE_CONFIG_DIR` or `CODEX_HOME` stays as it is.

**Local commits in the upstream checkout.** Keep them on a branch, and follow upstream again:

```
cd "$(chezmoi source-path)"
git branch my-changes
git reset --keep '@{upstream}'
git diff '@{upstream}...my-changes'     # move what you need to the Site kit
```

A change that is good for every site belongs upstream: send it there as a pull request.

## Move a Mac from the Stow links

With Stow, `~/.zshrc` and the other files are links into `~/dotfiles`. Each local edit, also one by an
installer, then changes upstream's files, and `git pull` can conflict. chezmoi writes copies instead.

**Do not run `dots` first, and do not repair a conflict in `~/dotfiles`.** The move uses a new checkout
and only reads the old one. Until step 6, `~/.zshrc` and `~/.gitconfig` are still links into the old checkout:
do not add lines to them.

1. Install the two tools: `brew install chezmoi mise`.
2. Get upstream in a new checkout, and block an accidental push from it. This writes only the
   checkout and chezmoi's own settings. The first line keeps a conflict in `~/.gitconfig` out of the way.

   ```
   export GIT_CONFIG_GLOBAL=/dev/null
   chezmoi init https://github.com/halloffamer11/dotfiles.git
   git -C "$(chezmoi source-path)" remote set-url --push origin no-push
   unset GIT_CONFIG_GLOBAL
   ```

   Choose the Packs. To the question about the shell, Git, editor and terminal files, answer **no**: step 6 changes it.
3. See what would change. This changes no file of yours:

   ```
   python3 "$(chezmoi source-path)/../scripts/leave-stow.py"
   ```

   It lists your own files that chezmoi changes, and each file in the old checkout with contents that upstream never had.
   It does not list a file that you deleted there, or one that Git ignores, except `local.mk`.
4. Put the lines that you need from those files in the Site kit. Lines for this Machine only go in
   `~/.zshrc.local` and `~/.gitconfig.local`. Your Git name and email are usually among them.
5. If it says `Stop`, move the named file or link aside.
6. Move: the same command with `--apply`. It first saves each file and link that it replaces, and your
   edits from the old checkout. It prints the folder, the command that goes back (`--undo`), and your Git name and email.
   A file that you listed in `ignore` stays a link into the old checkout: replace it with a copy, for example
   `cp -L ~/FILE ~/FILE.new && mv ~/FILE.new ~/FILE`.
7. Open a new terminal. Run `fleet-check --site`, then `fleet-check`.

`--undo` puts the old files and links back, and saves what you changed since. Tools, skills and MCP entries stay.
It does not touch a file that was in `ignore` when you ran `--apply`. To give such a file back to Stow, move your copy aside and run
`make -C ~/dotfiles configs`.

`fleet-check` then names each tool that both Homebrew and mise installed. Remove one of the two when
the new one works. The WezTerm, Hammerspoon and Herdr app files stay with Stow. Keep `~/dotfiles` while you use them.
