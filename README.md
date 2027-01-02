# dotfiles

Install software and configure your user account with Homebrew and Ansible.
Keep this repository on the machine: configuration files link into it.

## First setup

Run as your normal user, not root:

```sh
bash -c "$(curl -fsSL https://raw.githubusercontent.com/mcuste/dotfiles/main/bootstrap.sh)" -- --profile personal --category desktop --interactive
```

Review the script before running it. It installs Homebrew, Git, uv, Python,
and Ansible, then applies your choices. Homebrew may ask for your sudo password.
The checkout stays at `~/dotfiles`; use `--checkout PATH` to change that.
Use `--source PATH` for an existing checkout. Existing checkouts are not updated.

| Choice        | Values                | Meaning                                        |
| ------------- | --------------------- | ---------------------------------------------- |
| Profile       | `personal`, `work`    | Which software and settings to use             |
| Category      | `headless`, `desktop` | CLI tools only, or CLI tools plus desktop apps |
| Optional flag | `--interactive`       | Include Handy, Hammerspoon, and iKanata        |

Always choose a profile and category. The OS does not choose them for you.
`--interactive` requires desktop. Run its setup commands separately, below.
Linux desktop currently has no GUI packages defined.

## Normal use

Run from the checkout after `git pull`:

| Command                                      | Purpose                                              |
| -------------------------------------------- | ---------------------------------------------------- |
| `just bootstrap`                             | Sync Python dependencies and Ansible collections     |
| `just apply work headless`                   | Install missing software and apply settings          |
| `just config personal desktop --interactive` | Apply settings without software installation/removal |
| `just plan personal desktop --interactive`   | Preview changes                                      |
| `just apply work desktop --tags languages`   | Apply one role                                       |

These commands run locally. Each requires a profile and category; they do not
remember the last selection or use the checked-in host groups.
Add `--interactive` when you want those tools included. Pass other Ansible
options after the selections. Avoid `--diff` on private settings.

Applies do not generally upgrade existing software. Use Homebrew or each tool's
update command. Python is an exception: uv updates the latest stable Python and
Python 3.13. All Python dependency and version management uses uv.

## Machine-specific setup

```sh
just apply work headless --host hermes-vm --group hermes_agents
```

- `--host` selects `host_vars/<name>.yml`; the default is `localhost`.
- `--group` selects extra `group_vars/<name>.yml` files. Repeat it if needed.
- Extra groups do not install tools by themselves. Add a role and a play for
  that group in `configure.yml`. No Hermes role exists yet.
- Ansible replaces lists between groups; it does not combine them automatically.

## Where to change things

| Location                                 | Change here                                      |
| ---------------------------------------- | ------------------------------------------------ |
| `ansible/roles/<name>/defaults/main.yml` | Packages and role options                        |
| `ansible/roles/<name>/tasks/`            | Installation, configuration, and removal         |
| `ansible/roles/<name>/files/`            | Static configuration and helpers                 |
| `ansible/roles/<name>/templates/`        | Configuration that needs target-specific values  |
| `ansible/playbooks/configure.yml`        | Which groups run which roles                     |
| `ansible/inventory/group_vars/`          | Profile and machine-group settings               |
| `ansible/inventory/host_vars/`           | One machine's exceptions                         |
| `ansible/inventory/hosts.yml`            | Hosts and groups for direct Ansible use          |
| `ansible/roles/managed_files/`           | Shared linking, template, and safe-removal tasks |

`host_vars/localhost.yml` is ignored by Git. Use it for local overrides, such as
`agents_claude_code_cask` to select a Claude Code channel. Both profiles default
to `claude-code@latest`; the `agents` role does not install the Claude desktop app.
The `agents` role manages Claude Code and OMP. Hunk and Herdr have separate roles.

Graphite belongs to the work profile, and Slack belongs to work desktops.
The Git role explicitly adds the Graphite tap before installing it on clean hosts.
Personal desktops include Blender, Godot, Steam, and the gdtoolkit uv tool.

Go manages gopls, goimports, and gofumpt. pnpm manages TypeScript,
typescript-language-server, and Knip. uv manages Trafilatura in both profiles.
uv also manages Python 3.12 alongside the other declared Python versions.
Keep one installation of each tool under its declared manager.

## Delegate a feature from OMP or Claude Code

Start either agent in a Herdr pane. Use `/skill:delegate-worktree` in OMP or
`/rigkit:delegate-worktree` in Claude Code. For example, ask: “Create a worktree
and have a new Claude Code agent implement CSV export.” The worker defaults to
OMP unless you name another agent.

The Git role installs Worktrunk in both profiles. Rigkit keeps one worktree per
stack and uses temporary worktrees for parallel tasks. It uses Graphite for
`recogni` and `tensordyne` repositories. When Herdr is running, Rigkit shows
each new or selected worktree in the sidebar without taking focus. Switching
Graphite branches in the same worktree reuses its workspace.

The current agent does the work unless you explicitly request delegation.
Ask the original agent for progress or a review. Request integration explicitly.
For unpublished Git branches, Rigkit prefers a fast-forward and rebases first
if needed. “Merge and push” publishes only the target branch.

After integration, Rigkit removes the local source worktree and branch when
safe. It keeps active stacks and worktrees with pending changes or sessions.
Ask to keep a worktree or branch to opt out. Standalone cleanup still requires
an explicit request.

## macOS cleanup

Run `/cleanup` in Claude or `/skill:cleanup` in OMP from this checkout.
Both use `.claude/skills/cleanup` and the Python environment from `just bootstrap`.
Nothing installs globally.

- Ask for a short review, a package audit for your profile and category, a disk
  review, or a check of specific tools. For example, `/skill:cleanup disk`.
- The skill scans once and saves a private report in `.scratch/`. You can ask
  about another item without repeating the scan. A deep disk review also checks
  app support, preferences, containers and services without reading their contents.
- Pick items to investigate, or keep everything. The skill rechecks the selection
  and shows the commands, paths and risks. Only explicit approval of that plan
  permits changes. It then verifies the affected installations and paths.

## Removal and safety

- Removing a package from a list does **not** uninstall it.
- Removing a role or changing category does **not** remove its old setup.
- Most roles accept `<role>_state=absent`. Keep the role selected while removing
  it, for example `just apply work headless --tags scripts -e scripts_state=absent`.
- Removal uses the current package list and preserves application data.
- Hunk removes only extensions listed in `hunk_owned_extensions` but omitted
  from `hunk_extensions`. Other extensions stay installed.
- Herdr applies the same rule using `herdr_owned_plugins` and `herdr_plugins`.
- Managed file removal refuses unrelated links or edited templates.
- Keep credentials, sessions, caches, and databases out of this repository.

Ansible installs Bun from Homebrew core. No third-party tap is needed for Bun.
The tap role grants trust to listed third-party packages, not entire taps.

## Manual desktop steps

Requires macOS and an apply with `--interactive`. Replace `personal` with `work`
where needed.

| Tool  | Steps                                                                                                                                                      |
| ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Handy | Launch it, grant Microphone and Accessibility permissions, download a model, and add it to Open at Login. Run `just handy personal desktop --interactive`. |

Handy keeps device and model settings and uses **§**.

SSH key creation and GitHub enrollment remain manual. Reload OMP after changing
Herdr integration.

The agents role installs `rigkit@rigkit` (0.11.0 or newer) at user scope
through the Claude Code and OMP marketplaces. Git needs SSH access to
`mcuste/rigkit`. Image builds skip this authenticated step. After verifying
Rigkit, the role removes the old dotfiles-managed `delegate-worktree` links.
To configure only Rigkit after installing the tools, run:

```sh
just config personal headless --tags rigkit
```

Start new sessions after installation. Rigkit supplies shared instructions
through Claude Code's session and subagent hooks and OMP's always-on rule.
Keep personal rules in `~/.claude/CLAUDE.md` and `~/.omp/agent/RULES.md`.

The local Bash hooks for Claude Code and OMP use `shfmt` to parse commands
and Python 3 to check inline Python without running it. The hooks ask for
approval for guarded changes and code they cannot classify. Routine branch
and worktree creation uses normal tool permissions. The hooks ask before
commits, pushes, Worktrunk merges and removals. They do not sandbox scripts or
cover OMP's separate `eval` tool. Reload OMP after changing the hooks.

To skip local Bash approval checks for one session and its subagents, use
the command for your agent:

```sh
CLAUDE_DISABLE_GUARDRAILS=1 claude
OMP_DISABLE_GUARDRAILS=1 omp
```

Other hooks and built-in permissions still apply. Do not export these
variables in your shell profile.

The agents role also installs `claude-yolo` and `omp-yolo` in `~/.local/bin`.
These commands skip both the local Bash checks and the agent's built-in
approval prompts. Use them only in trusted environments. They pass all
arguments to the agent, including `--resume` for the session picker,
`--resume <id>` for a specific session and `--continue` for the last session.

The tools manage their own marketplace and installation records. The agents
role seeds OMP's `package.json` and `bun.lock` without overwriting local
copies. The tracked `omp-plugins.lock.json` records expected versions.

### Kanata

On Apple Silicon with macOS 15 or later, `--interactive` installs or upgrades
iKanata from `mcuste/tap/ikanata` (currently 0.2.0) and links the Kanata keymap
to `~/.config/kanata/config.kbd`.
The keymap includes home-row modifiers, symbol and Unicode layers, and leaves
the ISO § and backtick keys unswapped. Ansible leaves existing regular files in place.
Move an existing `config.kbd` aside before applying the role.

1. Disable KeyPath or any standalone Kanata service before starting iKanata.
2. If Homebrew requires trust approval, run `brew tap mcuste/tap` and
   `brew trust --cask mcuste/tap/ikanata` after reviewing the cask.
3. Run `just apply personal desktop --interactive --tags kanata`.
4. Complete iKanata onboarding for Accessibility, Input Monitoring, and
   the background service and VirtualHID driver in Login Items & Extensions.

### Hammerspoon

On macOS 13+, run `just apply personal desktop --interactive --tags hammerspoon`.
Move any existing regular `~/.hammerspoon/init.lua` aside first.
Open Hammerspoon and enable launch at login.
Enable **Hammerspoon** in **System Settings → Privacy & Security → Accessibility**.
Window shortcuts need this permission even if app launch shortcuts already work.
The default Kanata Hyper key needs no changes for these bindings.

| Shortcut  | Action                                                                         |
| --------- | ------------------------------------------------------------------------------ |
| Hyper + F | Fill the usable area of the current display without entering macOS full screen |
| Hyper + L | Move the focused window to the left half of its display                        |
| Hyper + R | Move the focused window to the right half of its display                       |
| Hyper + S | Open or focus Slack if installed                                               |

### Sunshine

Sunshine streams this Mac to Moonlight on the TV. Personal desktops only.
It does not start at login.

1. Run `just apply personal desktop --tags desktop_apps`.
2. Run `livingroom on`. The first run guides the macOS permissions, password and pairing.
3. Run `livingroom` to switch to the TV. In Moonlight, choose the Mac, then **Desktop**.
4. Run `livingroom` again to switch back to the desk.
5. Run `livingroom off` to stop Sunshine.

| Command             | Action                                                   |
| ------------------- | -------------------------------------------------------- |
| `livingroom`        | Switch between the TV and the desk                       |
| `livingroom tv`     | Show one desktop for the TV; start Sunshine if needed    |
| `livingroom desk`   | Restore the desk displays; leave Sunshine running        |
| `livingroom on`     | Start Sunshine                                           |
| `livingroom off`    | Stop Sunshine and restore the desk displays              |
| `livingroom status` | Show the service and display state                       |

For the TV, all displays mirror the main one and the Mac stays awake.
Its own screens keep showing the desktop.

Keep `~/.config/sunshine` out of this repository. It holds the login and pairing keys.
A Sunshine update can reset the macOS permissions. `livingroom` then asks for them again.
Moonlight does not forward the Command key. Use Right Option instead.

## Images

For a local Tart VM, run `just vm-build work headless` and `just vm-run`.
Both profile (`work` or `personal`) and category (`headless` or `desktop`) are
required. The build installs Homebrew, applies dotfiles through
`bootstrap.sh --image`, hardens the account, and shuts the guest down.
Interactive setup is never included.

The guest downloads bootstrap and clones this GitHub repository at
`PKR_VAR_dotfiles_ref` (default `main`). Use a published branch or tag, for example
`PKR_VAR_dotfiles_ref=vm-image just vm-build personal desktop`. Commit and push
changes before building: local changes are not uploaded. The checkout stays at
`/Users/admin/dotfiles` because configuration files link into it. Host credentials
and directories are not copied or shared.

The build definition is `ansible/packer/macos.pkr.hcl`.
See [VM setup](packer/README.md) for credentials, requirements, validation, and
lifecycle commands. For an external Ansible controller, prepare Python,
Homebrew, and the same checkout revision on the target. Set `dotfiles_checkout`
to its absolute path. The `just` commands are for local maintenance.
