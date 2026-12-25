# ~/dotfiles/Makefile — machine provisioning entry points.
#
# Usage:
#   make bootstrap   # fresh machine. macOS: brew packages + config/skills + audiotee/mictee.
#                    # Linux (omarchy, linux): config/skills; system packages stay the distro's.
#   make brew        # install/verify Brewfile packages only
#   make apply       # reconcile configs and declared skills
#   make configs     # restow the profile's config packages and link ~/.claude/CLAUDE.md
#   make configs-plan  # dry run of configs: the profile, its links and any conflicts; writes nothing
#   make test-bootstrap  # isolated-home checks of configs and skills (needs stow and make)
#   make skills      # drop stale links to skills and agents that this repo no longer has + brew-provided skill links
#   make externals   # ensure declared skills (personal and third-party) are installed at current upstream
#   make external-updates  # reinstall the declared skills from their sources (a hand edit to one is replaced)
#   make update      # macOS: Brewfile packages + declared skills; Linux: declared skills only
#   make doctor      # read-only diagnosis: profile, prerequisites, conflicts, broken links, skills,
#                    # gitleaks and a dotfiles checkout behind upstream
#   make audiotee    # build the audiotee system-audio capture binary into ~/.local/bin (Swift 5.9+, macOS 14.2+)
#   make mictee      # build the mictee mic capture binary into ~/.local/bin (Swift)
#   make test-recorder  # regression harness for the record-meeting rig
#   make meeting-notes  # build meeting-asr (VoiceInk-style offline transcription: FluidAudio 0.17.5, Apple Speech) into ~/.local/bin
#   make test-meeting-notes  # transcription on synthetic recordings, VoiceInk settings, Local CLI enhancement stub (macOS)
#
# Editing:
#   - PROFILE: macos, omarchy or linux, detected (Darwin; Omarchy's /usr/share/omarchy or
#     ~/.local/share/omarchy; any other Linux). Override with `make PROFILE=linux ...` or a
#     PROFILE line in local.mk.
#   - CONFIG_PACKAGES: config packages under stow/, targeted at ~. Each profile is
#     COMMON_PACKAGES plus its own list; setting CONFIG_PACKAGES (local.mk) replaces the lot.
#   - hammerspoon is NOT in CONFIG_PACKAGES: .stowrc sets --no-folding, but Hammerspoon
#     needs ~/.hammerspoon to be ONE whole-directory symlink (per-file links break
#     hs.configdir and the pathwatcher auto-reload — upstream issue #830), so `configs`
#     links it explicitly instead of stowing it
#   - herdr-app is NOT in CONFIG_PACKAGES either: the Herdr app watches its own folder and
#     misses edits made through a symlink (tested 2026-11-02), so live key reload needs a
#     regular file. `configs` copies keys.json in only when it is missing; after editing the
#     live file, copy it back to stow/herdr-app to commit it
#   - CORE_SKILLS and PERSONAL_PACK_SKILLS select Stow skills from their respective Packs.
#     Leave either list empty to skip its Pack.
#   - SKILL_AGENTS: which harnesses the skills CLI installs into
#   - this repo deploys no agent definitions; ~/.claude/agents belongs to the machine
#   - Recipes must be indented with a literal TAB (make syntax rule)
#   - Idempotency lives in the tools: `brew bundle` no-ops when satisfied; `stow -R` re-syncs
LOCAL_MK ?= local.mk
-include $(LOCAL_MK)

# The configuration every profile takes: nothing in it needs macOS or Omarchy.
COMMON_PACKAGES := claude git nvim starship yazi
MACOS_PACKAGES := borders ghostty wezterm zsh
OMARCHY_PACKAGES := bash ghostty hypr voxtype
LINUX_PACKAGES :=
ifeq ($(shell uname -s),Darwin)
DETECTED_PROFILE := macos
else ifneq ($(wildcard /usr/share/omarchy $(HOME)/.local/share/omarchy),)
DETECTED_PROFILE := omarchy
else
DETECTED_PROFILE := linux
endif
PROFILE ?= $(DETECTED_PROFILE)
ifeq ($(PROFILE),macos)
PROFILE_PACKAGES := $(MACOS_PACKAGES)
else ifeq ($(PROFILE),omarchy)
PROFILE_PACKAGES := $(OMARCHY_PACKAGES)
else ifeq ($(PROFILE),linux)
PROFILE_PACKAGES := $(LINUX_PACKAGES)
else
$(error PROFILE must be macos, omarchy or linux, not '$(PROFILE)')
endif
CONFIG_PACKAGES ?= $(sort $(COMMON_PACKAGES) $(PROFILE_PACKAGES))
# Packages under stow/ this profile leaves out, named so a skipped one is a choice, not a surprise.
UNSELECTED_PACKAGES = $(filter-out $(CONFIG_PACKAGES) hammerspoon herdr-app,$(notdir $(wildcard $(CURDIR)/stow/*)))
SKILL_AGENTS ?= claude-code codex antigravity-cli
# Share the explicit selection with chezmoi. Skip experimental and retired skills.
MATTPOCOCK_SKILLS ?= $(shell awk '/^\[/{pack=($$0=="[packs.mattpocock.skills]")} pack && $$2=="=" && $$3=="true"{print $$1}' home/.chezmoidata/packs.toml)
PERSONAL_PACK_NAMES = facebook-marketplace google-access product-research
ifeq ($(origin PERSONAL_SKILLS),undefined)
CORE_SKILLS ?= council fresh-context skillsmith toolsmith
# Personal procedures require a selection in local.mk or on the command line.
PERSONAL_PACK_SKILLS ?=
else
# Existing local.mk files selected both Packs with this single variable.
CORE_SKILLS ?= $(filter-out $(PERSONAL_PACK_NAMES),$(PERSONAL_SKILLS))
PERSONAL_PACK_SKILLS ?= $(filter $(PERSONAL_PACK_NAMES),$(PERSONAL_SKILLS))
endif
EXTRA_BREWFILES ?=
# Checkouts `make doctor` compares with their upstream main (it asks the remote, writes nothing).
DOCTOR_UPSTREAM ?= dotfiles
SKILLS_CLI = DISABLE_TELEMETRY=1 npx -y skills@latest
# True when chezmoi (the Belt) deploys ~/.claude/CLAUDE.md; then `configs` leaves it to chezmoi.
BELT_OWNS_RULES = command -v chezmoi >/dev/null 2>&1 && \
	chezmoi managed --include=files --path-style=relative 2>/dev/null | grep -qx '.claude/CLAUDE.md'
# "true" when chezmoi owns every Layer that it has (docs/site-kit.md). Then `apply` leaves those
# files and the skills to fleet-sync, and Stow keeps only the packages that chezmoi does not have.
BELT_LAYERS := $(shell command -v chezmoi >/dev/null 2>&1 && HOME="$(HOME)" chezmoi execute-template '{{ get . "allLayers" | default false }}' 2>/dev/null)
ifeq ($(BELT_LAYERS),true)
# The same choice as home/.chezmoiignore.
BELT_PACKAGES := claude git nvim starship yazi $(if $(filter macos omarchy,$(PROFILE)),ghostty) $(if $(filter macos,$(PROFILE)),borders zsh)
STOW_PACKAGES = $(filter-out $(BELT_PACKAGES),$(CONFIG_PACKAGES))
else
STOW_PACKAGES = $(CONFIG_PACKAGES)
endif

.PHONY: bootstrap preflight conflicts doctor brew apply configs configs-plan skills externals external-updates update audiotee mictee meeting-notes test-recorder test-meeting-notes test-bootstrap

# Prerequisites run left to right. Each profile first checks what it cannot do without, so
# a machine missing one stops before anything in the home directory changes; existing
# files in the way stop it next, with what to do, since stow never adopts or overwrites.
ifeq ($(PROFILE),macos)
bootstrap: preflight brew conflicts apply audiotee mictee
else
bootstrap: preflight conflicts apply
	@echo "note: Linux system packages (git, make, stow, node, npm, the tools the configs call) are the distribution's or yours; bootstrap installs none."
endif

LINUX_NEEDS := git make stow node npm
preflight:
ifeq ($(PROFILE),macos)
	@command -v brew >/dev/null 2>&1 || { echo "ERROR: Homebrew is missing. Install it from https://brew.sh (after xcode-select --install), then run make bootstrap again."; exit 1; }
else
	@missing=""; for c in $(LINUX_NEEDS); do command -v $$c >/dev/null 2>&1 || missing="$$missing $$c"; done; \
	if [ -n "$$missing" ]; then echo "ERROR: missing:$$missing. Install them with your distribution's package manager, then run make bootstrap again."; exit 1; fi
endif

conflicts:
	@# A plain `make`, not $(MAKE): `make -n bootstrap` then prints this check instead of running it.
	@plan="$$(MAKEFLAGS= make -s --no-print-directory -C $(CURDIR) configs-plan PROFILE=$(PROFILE) HOME=$(HOME) CONFIG_PACKAGES='$(CONFIG_PACKAGES)')"; \
	found="$$(printf '%s\n' "$$plan" | grep -E 'CONFLICT|existing target' || true)"; \
	if [ -n "$$found" ]; then printf '%s\n' "$$found"; \
		echo "ERROR: files already at these paths would be replaced. Compare each with the repo's copy, keep what you need, move it aside (mv FILE FILE.pre-dotfiles), then run make bootstrap again."; exit 1; fi

brew:
	brew bundle --file=$(CURDIR)/Brewfile
	@for f in $(EXTRA_BREWFILES); do brew bundle --file=$$f; done

apply: configs skills externals

configs:
	@echo "profile: $(PROFILE)"
ifeq ($(BELT_LAYERS),true)
	@echo "chezmoi owns the shell, Git, editor and terminal files here. Update them with: fleet-sync"
endif
ifneq ($(strip $(STOW_PACKAGES)),)
	stow -d $(CURDIR)/stow -t $(HOME) -R $(STOW_PACKAGES)
endif
	@[ -z "$(strip $(UNSELECTED_PACKAGES))" ] || echo "not selected for $(PROFILE): $(strip $(UNSELECTED_PACKAGES))"
ifeq ($(PROFILE),macos)
	@if [ -d $(HOME)/.hammerspoon ] && [ ! -L $(HOME)/.hammerspoon ]; then \
		echo "ERROR: ~/.hammerspoon is a real directory (Hammerspoon launched before configs?) — move it aside first"; exit 1; fi
	ln -sfn $(CURDIR)/stow/hammerspoon/.hammerspoon $(HOME)/.hammerspoon
	@# A copy, never a link, and never over the live file (see herdr-app above).
	@if [ ! -e $(HOME)/.config/herdr-app/keys.json ]; then mkdir -p $(HOME)/.config/herdr-app && \
		cp $(CURDIR)/stow/herdr-app/.config/herdr-app/keys.json $(HOME)/.config/herdr-app/keys.json && echo "copied herdr-app keys.json"; fi
endif
	@# ~/.claude/CLAUDE.md is the user's global steering file, kept in references/. One owner:
	@# where chezmoi deploys it, leave it alone. Any other real file is someone's data: stop.
	@if $(BELT_OWNS_RULES); then echo "skipped: ~/.claude/CLAUDE.md (chezmoi manages it)"; \
	elif [ -e $(HOME)/.claude/CLAUDE.md ] && [ ! -L $(HOME)/.claude/CLAUDE.md ]; then \
		echo "ERROR: ~/.claude/CLAUDE.md is a real file — diff it against references/CLAUDE.md, then move it aside"; exit 1; \
	else mkdir -p $(HOME)/.claude && ln -sfn $(CURDIR)/references/CLAUDE.md $(HOME)/.claude/CLAUDE.md; fi
	@# stow -R unlinks before relinking; a Hyprland reload landing in that
	@# window raises a persistent "config has errors" overlay that outlives
	@# the restow. Reloading here clears it. No-op without hyprctl (macOS).
	@if [ -z "$(BOOTSTRAP_TEST)" ] && command -v hyprctl >/dev/null 2>&1; then hyprctl reload >/dev/null; fi

# What `configs` would do, without doing it: stow's simulation lists each link it would
# make and each existing file in the way, and the two hand-made links are checked the same way.
configs-plan:
	@echo "profile: $(PROFILE) (detected $(DETECTED_PROFILE))"
	@echo "packages: $(CONFIG_PACKAGES)"
	@[ -z "$(strip $(UNSELECTED_PACKAGES))" ] || echo "not selected: $(strip $(UNSELECTED_PACKAGES))"
ifeq ($(BELT_LAYERS),true)
	@echo "skip: the packages that chezmoi owns: $(filter-out $(STOW_PACKAGES),$(CONFIG_PACKAGES))"
endif
ifneq ($(strip $(STOW_PACKAGES)),)
	@stow -n -v -d $(CURDIR)/stow -t $(HOME) -R $(STOW_PACKAGES) 2>&1 | grep -v '^WARNING: in simulation mode' || true
endif
ifeq ($(PROFILE),macos)
	@if [ -e $(HOME)/.hammerspoon ] && [ ! -L $(HOME)/.hammerspoon ]; then echo "CONFLICT: ~/.hammerspoon is a real directory"; \
		elif [ "$$(readlink $(HOME)/.hammerspoon)" = $(CURDIR)/stow/hammerspoon/.hammerspoon ]; then echo "in place: .hammerspoon"; \
		else echo "LINK: .hammerspoon => $(CURDIR)/stow/hammerspoon/.hammerspoon"; fi
	@if [ ! -e $(HOME)/.config/herdr-app/keys.json ]; then echo "COPY: .config/herdr-app/keys.json"; \
		elif cmp -s $(HOME)/.config/herdr-app/keys.json $(CURDIR)/stow/herdr-app/.config/herdr-app/keys.json; then echo "in place: .config/herdr-app/keys.json"; \
		else echo "differs: .config/herdr-app/keys.json (live copy kept; copy it back to commit)"; fi
endif
	@if $(BELT_OWNS_RULES); then echo "skip: .claude/CLAUDE.md (chezmoi manages it)"; \
		elif [ -e $(HOME)/.claude/CLAUDE.md ] && [ ! -L $(HOME)/.claude/CLAUDE.md ]; then echo "CONFLICT: ~/.claude/CLAUDE.md is a real file"; \
		elif [ "$$(readlink $(HOME)/.claude/CLAUDE.md)" = $(CURDIR)/references/CLAUDE.md ]; then echo "in place: .claude/CLAUDE.md"; \
		else echo "LINK: .claude/CLAUDE.md => $(CURDIR)/references/CLAUDE.md"; fi

skills:
	@# This repo once stowed its own skills and agents into the harness dirs. After a pull
	@# those links dangle: the skills CLI replaces the skills, and the agents are retired.
	@for t in $(HOME)/.claude/skills $(HOME)/.agents/skills $(HOME)/.claude/agents; do for l in $$t $$t/*; do \
		if [ -L "$$l" ] && [ ! -e "$$l" ]; then case "$$(readlink "$$l")" in */dotfiles/agents|*/dotfiles/agents/*) rm "$$l" && echo "removed stale link $$l";; esac; fi; \
	done; done
ifneq ($(BELT_LAYERS),true)
	@# hunk-review ships inside Homebrew's hunk; without both, it is skipped and the rest goes on.
	@hunk="$$(command -v brew >/dev/null 2>&1 && brew --prefix hunk 2>/dev/null)/libexec/skills/hunk-review"; \
	if [ -d "$$hunk" ]; then mkdir -p $(HOME)/.claude/skills && ln -sfn "$$hunk" $(HOME)/.claude/skills/hunk-review && echo "linked hunk-review"; \
	else echo "notice: Homebrew's hunk is not installed, so the optional hunk-review skill is skipped"; fi
endif

.PHONY: mattpocock-skills
mattpocock-skills:
ifneq ($(strip $(MATTPOCOCK_SKILLS)),)
	$(SKILLS_CLI) add mattpocock/skills --skill $(MATTPOCOCK_SKILLS) --agent $(SKILL_AGENTS) -g -y
endif

ifeq ($(BELT_LAYERS),true)
externals:
	@echo "skipped: the declared skills (fleet-sync updates them)"
else
externals: mattpocock-skills
	@# These declarations are desired state: add installs a missing skill and refreshes an existing one.
ifneq ($(strip $(CORE_SKILLS)),)
	$(SKILLS_CLI) add halloffamer11/skills --skill $(CORE_SKILLS) --agent $(SKILL_AGENTS) -g -y
endif
ifneq ($(strip $(PERSONAL_PACK_SKILLS)),)
	$(SKILLS_CLI) add halloffamer11/skills-personal --skill $(PERSONAL_PACK_SKILLS) --agent $(SKILL_AGENTS) -g -y
endif
	$(SKILLS_CLI) add blader/humanizer --skill humanizer --agent $(SKILL_AGENTS) -g -y
endif

# Reinstall from the declared sources so old lock entries migrate to the new Pack.
external-updates: externals

# Linux packages belong to the distribution, so update touches only the skills there.
ifeq ($(PROFILE),macos)
update: brew external-updates
else
update: external-updates
	@echo "note: system packages are not updated on $(PROFILE); use the distribution's tools."
endif

# Writes nothing. Exits non-zero when it prints an ACTION line.
doctor:
	@PLAN="$$(MAKEFLAGS= make -s --no-print-directory -C $(CURDIR) configs-plan PROFILE=$(PROFILE) HOME=$(HOME) CONFIG_PACKAGES='$(CONFIG_PACKAGES)' 2>&1)" \
	REPO=$(CURDIR) PROFILE=$(PROFILE) HOME=$(HOME) SKILLS="humanizer $(CORE_SKILLS) $(PERSONAL_PACK_SKILLS) $(MATTPOCOCK_SKILLS)" \
	UPSTREAM="$(DOCTOR_UPSTREAM)" \
	NEEDS="$(if $(filter macos,$(PROFILE)),brew git make stow node npm,$(LINUX_NEEDS))" sh $(CURDIR)/scripts/doctor.sh

audiotee:
	rm -rf /tmp/audiotee-build
	git clone --depth 1 https://github.com/makeusabrew/audiotee.git /tmp/audiotee-build
	cd /tmp/audiotee-build && swift build -c release
	mkdir -p $(HOME)/.local/bin
	install /tmp/audiotee-build/.build/release/audiotee $(HOME)/.local/bin/audiotee

mictee:
	mkdir -p $(HOME)/.local/bin
	swiftc -O -o $(HOME)/.local/bin/mictee $(CURDIR)/tools/mictee/mictee.swift

# Debug on purpose: a release build of FluidAudio takes over 20 minutes; Core ML does the work.
MEETING_NOTES_BUILD = $(HOME)/.cache/meeting-notes/build
meeting-notes:
	mkdir -p $(HOME)/.local/bin
	swift build -c debug --package-path $(CURDIR)/tools/meeting-notes --scratch-path $(MEETING_NOTES_BUILD)
	install $(MEETING_NOTES_BUILD)/out/Products/Debug/meeting-asr $(HOME)/.local/bin/meeting-asr

test-bootstrap: export BOOTSTRAP_TEST = 1
test-bootstrap: export LOCAL_MK = /dev/null
test-bootstrap:
	@for t in $(CURDIR)/tests/bootstrap/*.sh; do sh "$$t" || exit 1; done

test-meeting-notes:
	python3 $(CURDIR)/tools/meeting-notes/tests/transcribe_test.py
	python3 $(CURDIR)/tools/meeting-notes/tests/pipeline_test.py

test-recorder:
	python3 $(CURDIR)/tools/record-meeting-tests/finalize_test.py
	python3 $(CURDIR)/tools/record-meeting-tests/harness.py

.PHONY: test-chezmoi
test-chezmoi:
	@python3 -B tests/chezmoi/smoke.py
	@python3 -B tests/chezmoi/site_kit.py
	@python3 -B tests/chezmoi/laptop.py
