# devicelease

Shared Android device claims for agent sessions.

Several coding agents on one machine (Claude Code in a terminal, Claude Code in T3 Code, Pi, Antigravity, opencode) often want the same phone or emulator. devicelease gives each session a way to see which devices exist, claim one for the length of its work, and leave the others alone. Hooks block device commands on a device the session has not claimed, and claims end on their own when a session or T3 Code thread is done.

Linux only, Android only (physical devices and emulators), Python 3.11 or newer with no dependencies.

## Install

```sh
git clone https://github.com/iboalali/device-lease.git
cd device-lease
ln -s "$PWD/bin/devicelease" ~/.local/bin/devicelease
scripts/install-desktop-entry   # icon and name for desktop notifications
devicelease list
```

`~/.local/bin` must be on `PATH`. The symlink points into the clone, so moving the clone means recreating the symlink.

devicelease finds the Android SDK through `ANDROID_HOME`, then `ANDROID_SDK_ROOT`, then `~/Android/Sdk`. `DEVICELEASE_ADB` and `DEVICELEASE_EMULATOR` point it at specific `adb` and `emulator` binaries.

## Use

```sh
devicelease list                        # every device, its state and who holds it
devicelease claim --any                 # first free running device, emulators before phones
devicelease claim 0A1B2C3D4E           # a specific device, by serial or AVD name
devicelease claim Pixel_6a --boot       # claim a stopped emulator and start it
devicelease claim Pixel_6a --no-snapshot  # same, but cold boot without the Quick Boot snapshot
devicelease claim Pixel_6a -- -no-window -no-audio  # boot with your own emulator arguments
devicelease serial                      # the adb serial of the device you hold
adb -s "$(devicelease serial)" shell    # use it
devicelease exec -- ./gradlew connectedAndroidTest
devicelease release                     # free it again
devicelease queue Pixel_6a --wait       # wait until a taken device is yours
devicelease help                        # the full guide
```

`devicelease help` prints everything an agent needs to know in one go: the workflow, how to wait for a taken device, every command, ownership and files. The denial messages point to it.

| Command | What it does |
|---|---|
| `list [--json]` | Every device adb and the AVD folder know about: kind, API level, state (`online`, `stopped`, `offline`) and lease (`free`, `yours`, `taken by ...`, `not allowed here`, `out of rotation: failed to ...`). Pool emulators show `emulator, pool` as kind and `wipe pending` in the state while they wait for their wipe, and emulators with a home show `home: <project>`. `--watch` redraws it every 2 seconds (`--interval` changes that) until Ctrl-C, for a terminal pane. |
| `claim <id>` | Claims one device. A physical device is named by its serial, an emulator by its AVD name or current serial. Fails with the holder's name if the device is taken. `--boot` starts a stopped emulator with the host GPU (`-gpu host`) and waits until Android has booted. `--no-snapshot` does the same as a cold boot: the emulator neither loads nor saves its Quick Boot snapshot. Arguments after `--` go to the emulator as they are and imply `--boot`. A `-gpu` among them replaces `-gpu host`. If a boot with the host GPU exits early, the error names the log and suggests a cold boot with the host GPU (`devicelease claim <id> --no-snapshot`), because a Quick Boot snapshot can crash the host renderer while a cold boot works. Only when a cold boot with the host GPU fails too does it name `--no-snapshot -- -gpu swiftshader_indirect`, as a last resort that renders in software and is slow. `-avd` and `@name` are rejected, because the claimed AVD is the one that boots. A running emulator is not restarted, so the arguments only apply to a stopped one. A pool emulator always cold boots, and after another agent used it, the boot wipes it and runs its `afterWipe` step. `-- -wipe-data` restarts a pool emulator wiped, and is refused for any other AVD. Agents cannot claim an emulator that is out of rotation. `--note` stores free text with the claim. |
| `claim --any` | Claims the first free, allowed, running device, the home project's own emulators first, then emulators before phones. It skips other projects' home emulators, pool emulators waiting for their wipe, and failed ones. `--emulator`, `--physical` and `--min-api N` narrow the choice. If nothing is free, it says how to get a device and lists the emulators you may boot. |
| `queue <id>` | Waits for a taken device. If it is free, claims it right away. When the device frees up, it is claimed for the first waiter in line, and the waiter is told. `--any` with `--emulator`, `--physical` and `--min-api N` waits for the first matching device. A pool emulator is booted for the waiter before it is reported. See "Wait for a taken device". |
| `unqueue [<id>]` | Leaves the queue. `--any` leaves the queue for any device, `--all` leaves every queue. |
| `wipe [<id>]` | Restarts a pool emulator you hold with its user data wiped, runs its `afterWipe` step and prints the new serial. You keep the claim. Arguments after `--` go to the emulator. Only for pool emulators. |
| `release [<id>]` | Frees your claim. Without an ID it frees your only claim. `--all` frees every claim you hold. `--force <id>` frees another session's claim after a confirmation (`--yes` skips it). |
| `status [--json]` | Every claim, including stale ones, with owner, project and age, and every queue entry. `--watch` redraws it like `list --watch`. |
| `whoami [--json]` | Who devicelease thinks you are, your project, the policy that applies and the devices you may use. |
| `serial` | Prints the current adb serial of your single claimed device. An emulator's serial changes on every boot, so use this instead of remembering it. |
| `check <id or serial>` | Exits 0 if you hold the device, 1 otherwise. For scripts. |
| `exec [<id>] -- <command>` | Runs a command with `ANDROID_SERIAL` set to your device. Gradle device tasks use every connected device without it. |
| `heartbeat` | Refreshes your claims. The Claude Code hooks call it for you. |
| `gc` | Removes stale claims and cleans the state folder (see Files). Every command removes stale claims anyway before it acts. |
| `watch` | Hands devices to queued Claude Code sessions and messages them. `queue` starts it in the background. |
| `help [<command>]` | The full guide, or the options of one command. |

Every command takes `--owner <name>` and most take `--json`.

### Wait for a taken device

When a device is taken, the message says how to wait for it, worded for where the caller runs:

| Where | How it waits | How it hears |
|---|---|---|
| Claude Code inside T3 Code | `devicelease queue <id> --wait`, run with Bash `run_in_background`, then the agent ends its turn | The command exits when the device is yours, which wakes the thread. A running background command keeps the thread alive past T3 Code's 30-minute idle limit. |
| Claude Code in a terminal | `devicelease queue <id>`, then keep working | A message from a headless `claude -p --model haiku` run, sent by `devicelease watch` |
| Pi | `devicelease queue <id>`, then keep working | The devicelease extension checks for a hand-off every 15 seconds and starts a turn with the message, after booting a pool emulator |
| Antigravity, Codex, opencode, scripts | `devicelease queue <id> --wait` | The command returns |

- `--wait` exits 0 with `<id> is free and now yours (serial ...)`, 3 with "still queued" after 115 minutes (below the 2-hour limit of a background command, run it again to keep the place), and 1 when the entry ended. Ctrl-C leaves the queue.
- First come, first served, across named and `--any` waiters. A direct `claim` cannot jump the queue.
- The waiter's own policy decides which devices it may get.
- A pool emulator is handed over stopped, or while it stops for its wipe. The waiter's side boots it before saying it is yours: `queue --wait` and `queue` themselves, the watcher before its message, and `device_open`. That boot wipes it and runs its `afterWipe` step. A boot that fails is reported instead, as described under Policy.
- A waiter queued by name for an emulator that fails is told once, with the failure, and leaves the queue.
- An entry ends with its owner (session exits, thread settled), with `unqueue`, or 10 minutes after the last poll of its `--wait`.
- A session that got a device from the queue is also told on its next devicelease command or Bash call, if no message reached it.
- A session in `bypassPermissions` mode holds a message from a sender in any other mode until you approve it. So the sender runs in `bypassPermissions` mode for such a waiter, and in `manual` mode otherwise. `--tools SendMessage` and `--strict-mcp-config` leave it no other tool, in either mode.

### Who owns a claim

| Where the command runs | Owner | The claim ends when |
|---|---|---|
| Claude Code inside T3 Code | the thread, `t3:<thread id>` | the thread is settled, archived or deleted |
| Claude Code in a terminal | the session ID | the session exits, or 30 minutes pass without a heartbeat |
| `DEVICELEASE_OWNER=<name>` set | that name | 30 minutes pass without a heartbeat |
| Pi | `pi:<session id>` | Pi exits or switches to another session, or 30 minutes without a heartbeat |
| Antigravity (`agy`) | `agy:<conversation id>` | `agy` exits, or 30 minutes without a heartbeat |
| Codex or opencode | `pid:<agent process>` | the agent process exits, or 30 minutes without a heartbeat |
| `--owner me` | you, by hand | the phone is unplugged or the emulator closes |

A claim on a stopped emulator by `--owner me` also ends if the emulator never starts within 30 minutes.

A harness started from another harness's shell inherits its session variable, for example `CLAUDE_CODE_SESSION_ID` in a Pi or `agy` started from Claude Code. The nearest harness process above the command (`pi` or `agy`) then decides which variable names the session.

## Policy

Without a policy file every device is allowed everywhere. `~/.config/devicelease/policy.json` limits which devices each project may use:

```json
{
  "expiryMinutes": 30,
  "deny": ["Pixel_rooted"],
  "projects": {
    "~/Projects/shop-app": { "allow": ["0A1B2C3D4E", "shop_api36_*"] },
    "~/Projects/ui-tests": { "allow": ["uitest_*"], "deny": ["uitest_pixel"] },
    "t3:6f1c2a7e-0b9d-4e15-9a3c-2d8e7f0b4c61": { "allow": ["uitest_*"] }
  },
  "defaults": { "allow": ["*"] },
  "wipeAfterUse": ["pool_*", "root_api36_magisk"],
  "devices": {
    "root_api36_magisk": {
      "home": "~/Projects/root-checker",
      "afterWipe": "scripts/emulator/provision-magisk.sh"
    }
  }
}
```

- Patterns are shell-style globs, matched against the device ID and its display name.
- The global `deny` list wins. Then the project's `deny`, then the project's `allow` (or `defaults.allow` for a project not listed).
- A project is the main repository root, so a git worktree follows the same entry as its repository. A path entry also covers the folders below it, and the longest matching path wins.
- A `t3:<project id>` entry applies to every thread of that T3 Code project, in any worktree, and wins over path entries. `devicelease whoami` inside a T3 Code thread prints the key.
- `wipeAfterUse` lists the pool. A pool emulator only boots through devicelease (in Bash, `emulator -avd` and `android emulator start` are refused for it, with a pointer to `devicelease claim <id> --boot`), and always cold boots, so no Quick Boot snapshot is saved. When an agent's claim on it ends (release, session end, settled thread, stale heartbeat, `device_close`), devicelease stops it and marks it "wipe pending". The next boot through devicelease runs with `-wipe-data`, then runs the emulator's `afterWipe` command. A claim by `--owner me` is never wiped. `devicelease claim <id> -- -wipe-data` and `devicelease wipe` are refused for emulators outside the pool.
- `devices.<id>` sets per-emulator options: `home`, the project the emulator is meant for (matched like a `projects` path, so a worktree counts as its repository), and `afterWipe`, a command run after each wiped boot with `ANDROID_SERIAL` set, in `home` when there is one. Its output goes to the emulator's boot log in `~/.local/state/devicelease/logs/`.
- An emulator with a `home` is a preference, not a lock. `claim --any` and `queue --any` from other projects skip it, but they can still claim or queue for it by name. The home project's `claim --any` picks it first, and in its queue the home project's oldest waiter goes ahead of waiters from other projects. Nobody loses a claim to it. To keep other projects off an emulator entirely, use `deny`.
- A boot, wipe or `afterWipe` that fails marks the pool emulator failed. Its claim is released, the agent's message tells it to report the failure to you with the log, and a desktop notification shows the same (`scripts/install-desktop-entry` installs its icon). The queue and `claim --any` skip a failed emulator, and agents cannot claim it, until you boot it successfully with `devicelease claim <id> --boot --owner me`. `devicelease list` shows it as out of rotation, with the log kept as `<id>.failed.log`.
- A repository can add a `.devicelease.json` at its root, with `allow` and `deny` in the same format. It can only narrow what the user policy allows, never widen it.

## Integrate

### Claude Code

```sh
scripts/install-claude-hooks
```

This adds six hooks to `~/.claude/settings.json`, with a backup next to it. They apply to Claude Code in a terminal and inside T3 Code.

- **Before every Bash command** the command line is checked for device use: `adb -s X`, `ANDROID_SERIAL=X`, `./gradlew connected*`/`install*`/`uninstall*`, `emulator -avd X`, `android install/run/layout/screen capture/input/device hub/profiler ... --device=X`, `scrcpy` and `fastboot`, through pipes, `&&` chains, `if`/`for`/`while` bodies, `$(...)`, backticks, `sh -c`, and variables set earlier in the same command (`S=X; adb -s $S`). A command that uses a device the session has not claimed is blocked, and the message says what to run instead. A command that names no device (`adb shell`), or names it through a variable devicelease cannot read (`adb -s $SERIAL` with `SERIAL` set outside the command), is only allowed while the session's own device is the only one online. `$(devicelease serial)` is always allowed while the session holds exactly one device.
- The check runs before any part of the command, so claim a device in its own command before using it.
- **Changes to emulators and system images** are refused: `avdmanager create/delete/move avd`, `android emulator create/remove`, `android sdk install/remove/update` and `sdkmanager` for system images, `rootAVD`, and any `rm`, `mv`, `cp`, `ln`, `install`, `rsync`, `touch`, `truncate`, `tee`, `mkdir`, `sed -i` or `>` redirection that writes or removes files under the AVD folder or `<sdk>/system-images/`, including removing a parent folder of them. Reading them is fine. The message tells the agent to use an existing emulator or queue for a busy one. When the user asked for the change, the agent puts `DEVICELEASE_USER_REQUESTED=1` in front of the command, and the hook asks the user for approval instead (in T3 Code, the approval dialog).
- **Write and Edit** into the AVD folder or `system-images/` are refused, with no approval path, because those tools cannot carry the prefix.
- **A pool emulator booted in Bash** (`emulator -avd X`, `android emulator start X`) is blocked whatever its arguments, because that boot would skip its wipe. The message points to `devicelease claim X --boot`.
- **An emulator boot in Bash** without `-gpu` (`emulator -avd X`, `android emulator start X`) is blocked, because the AVD's own setting is usually `auto`, which renders in software when the emulator runs headless. The message points to `devicelease claim X --boot`.
- **T3 Code's `device_open`** claims the device it opens, and is blocked if another session holds it. **`device_close`** releases it. A stopped emulator is booted first, headless with the host GPU (`-gpu host -no-window -no-audio`), so T3 Code attaches to it instead of booting it with `-gpu auto`. If that boot exits early, the refusal gives the same advice as `claim`: cold boot it with `devicelease claim <id> --no-snapshot` in Bash, then call `device_open` again. A pool emulator that waits for its wipe is booted the same way, cold, with its data wiped and its `afterWipe` step run, and a failure is reported to the agent and as a desktop notification. This hook's timeout is 300 seconds to leave room for the boot.
- **After every Bash or device tool call** the session's claims are refreshed.
- **After every Bash or device tool call** Google's `android-cli` agent skill is corrected where `android update` reinstalled it: its `references/interact.md` documents `android screen resolve --screen`, which the CLI rejects, so devicelease rewrites it to `--screenshot`. It checks the copies under `~/.claude`, `~/.gemini`, `~/.gemini/antigravity`, `~/.android-studio`, `~/.agents` and `~/.copilot`, and changes nothing else in them. Pi and Antigravity run the same correction after each command.
- **After every Bash or device tool call** a session that the queue handed a device is told so, once.
- **When a session ends** its claims are released and it leaves the queue. Inside T3 Code the thread keeps them until it is settled, because T3 Code stops a thread's idle `claude` process after about 30 minutes and starts a new one when the thread goes on.
- **Every hook** records the session's permission mode, which decides the mode of the queue's message sender.

A hook that fails lets the tool call through, so a broken devicelease never blocks your work.

### T3 Code

Nothing to set up beyond the Claude Code hooks. devicelease reads T3 Code's database (`~/.t3/userdata/state.sqlite`, read-only) to find the thread and project of a session.

- The thread owns its claims, and they end when the thread is settled.
- `t3:<project id>` policy entries apply per T3 Code project.
- T3 Code's `agent-device` keeps its own hold on a device opened with `device_open`, even after `device_close`. When devicelease releases such a claim, it also ends that `agent-device` session (`agent-device close`), which closes the app the session opened. The calls are logged to `~/.local/state/devicelease/logs/agent-device.log`.

T3 Code's database layout and session naming are not a public API. If a T3 Code update changes them, devicelease prints a warning and falls back to the 30-minute heartbeat.

### Pi

```sh
scripts/install-pi-extension
```

This links `pi/devicelease.ts` into `~/.pi/agent/extensions/` (or `$PI_CODING_AGENT_DIR/extensions/`). Pi loads it on the next start, or on `/reload`. The extension runs the same `devicelease hook` handlers as Claude Code, with `PI_SESSION_ID` in the environment:

- **Before every `bash` call** the same check as `pre-bash`. A command that needs approval (`DEVICELEASE_USER_REQUESTED=1`) asks in a Pi confirm dialog, and is blocked when Pi runs without a UI (`pi -p`).
- **Before every `write` and `edit` call** the same check as `pre-write`.
- **After every `bash` call** the session's claims are refreshed, and a hand-off notice is added to the tool result.
- **Every 15 seconds** the session checks for a device the queue handed it (`devicelease hook pi-handoffs`). Pi has no way in from outside, so this replaces the message the watcher sends to Claude Code. It boots a pool emulator first, and starts a turn with the result.
- **When the session ends** (quit, `/new`, `/resume`, fork) its claims are released and it leaves the queue. `/reload` keeps them.

A hook that fails, times out or prints nothing lets the tool call through, as in Claude Code.

### Antigravity

```sh
scripts/install-antigravity-hooks
```

This adds a `devicelease` entry to Antigravity's global `~/.gemini/config/hooks.json`, with a backup next to it, and keeps any other named hooks. All its handlers run `devicelease hook agy`, which translates Antigravity's hook JSON for the Claude Code handlers. The conversation owns its claims as `agy:<conversation id>`: hooks get the ID in `conversationId`, and commands the agent runs get it in `ANTIGRAVITY_CONVERSATION_ID`.

- **Before every `run_command`** the same check as `pre-bash`, in the command's own `Cwd`. A command that needs approval (`DEVICELEASE_USER_REQUESTED=1`) returns `force_ask`, so an earlier "always allow" does not skip the question.
- **Before the tools that write, edit, move or delete files** the same check as `pre-write` on each path argument. The matcher and `AGY_FILE_TOOLS` in `src/devicelease/hook.py` name them by pattern, because Antigravity does not document its tool names. Tools that only read are not checked.
- **After every `run_command`** the conversation's claims are refreshed and the `android-cli` skill is corrected, as for Claude Code.
- **Before every model call** (`PreInvocation`) a conversation that the queue handed a device is told so, once.
- `--dangerously-skip-permissions` does not skip a `deny`.

Antigravity has no session-end hook. A conversation's claims end when the `agy` process exits, or after 30 minutes without a heartbeat. Antigravity cannot be messaged from outside, so it waits for a taken device with `devicelease queue <id> --wait`.

Antigravity blocks the tool call when a hook exits non-zero, unlike Claude Code. The hook command ends in `|| true`, so a broken devicelease prints nothing and lets the call through. A hook that times out (30 seconds) is likely to block as well; that case is not tested.

This is tested with the `agy` CLI. The Antigravity IDE has its own hook support, which is not tested. Its agent process is probably not among the processes devicelease recognizes, and then its claims end only by the 30-minute heartbeat.

### Agent instructions

Tell agents about devicelease in their global instructions (`~/.claude/AGENTS.md` or `CLAUDE.md` for Claude Code, `~/.config/opencode/AGENTS.md` for opencode, `~/.codex/AGENTS.md` for Codex), and let `devicelease help` carry the details, for example:

```markdown
## Claim an Android device before using it

Devices and emulators on this machine are shared between agent sessions. `devicelease` records which session holds which device, and hooks block device commands on a device this session has not claimed. Run `devicelease help` before your first device command in a session: it explains how to claim a device, name it in commands, run Gradle device tasks, wait for a taken device, and release it.

- Claim a device in its own command, never chained with its first use.
- Name the device in every command (`adb -s <serial>`, `--device=<serial>`).
- Never use a device another session holds. Pick a free one or queue for it, as `devicelease help` describes.
- Release the device when done.
- Never create, delete or change an emulator or a system image. Use an existing emulator, and queue for a busy one.
```

Codex and opencode only get these instructions. Nothing blocks them, because the hooks exist in Claude Code, Pi and Antigravity only. Pi reads `~/.pi/agent/AGENTS.md`.

### Scripts and other tools

Any script can take part: claim with a fixed owner name, and use `check` or `exec`.

```sh
export DEVICELEASE_OWNER=nightly-e2e
devicelease claim --any --emulator --note "nightly run"
devicelease exec -- ./gradlew connectedAndroidTest
devicelease release --all
```

## Files

| Path | Contents |
|---|---|
| `~/.local/state/devicelease/claims/` | One JSON file per claimed device (`DEVICELEASE_STATE_DIR` moves it). |
| `~/.local/state/devicelease/queue/` | One JSON file per queue entry. |
| `~/.local/state/devicelease/sessions/` | Each Claude Code session's permission mode, recorded by the hooks. |
| `~/.local/state/devicelease/logs/` | Emulator boot logs with `afterWipe` output, `<id>.failed.log` copies of failed boots, `agent-device close` calls, queue messages and desktop notifications (`notify.log`) and the watcher's output. |
| `~/.local/state/devicelease/wipe/` | One file per pool emulator marked "wipe pending". |
| `~/.local/state/devicelease/failed/` | One file per pool emulator out of rotation: what failed, when, for whom, and the log. |
| `~/.config/devicelease/policy.json` | The policy (`DEVICELEASE_POLICY` moves it). |

The folder cleans itself. `gc` does it, and so does any sweep, at most once an hour:

- `notify.log`, `watcher.log` and `agent-device.log` are rotated to `<name>.1` once they pass 5 MiB.
- A running emulator's boot log is emptied once it passes 50 MiB. The boot log of an emulator not used for 7 days is deleted.
- Temp files left by a process that died mid-write, and claim or queue files that cannot be read, are deleted after an hour.
- A session's permission-mode record is deleted when the session has not been seen for 7 days.
- A failed emulator's `<id>.failed.log` stays as long as the emulator is out of rotation.

## Limits

- Claims are advisory between cooperating tools. Android Studio, or any process that skips the hooks, can still use any device.
- The guard on emulators and system images only sees what Claude Code runs. A script that calls `avdmanager` itself, or an agent outside Claude Code, gets past it. Android Studio can still boot a pool emulator without its wipe; `devicelease list` then still shows "wipe pending", and the next devicelease boot wipes it.
- A claim is created atomically, so two sessions can never both win a device. Expiry is the safety net for sessions that crash.

## Development

```sh
PYTHONPATH=src:tests python3 -m unittest discover -s tests
```

[docs/queue-plan.md](docs/queue-plan.md) holds the queue's design, and [docs/avd-management-plan.md](docs/avd-management-plan.md) the design of the emulator guard, the pool wipe and home projects.
