# Linux Codex Token Counter Dependency

This repository is part of [Mt_stack](https://github.com/mikaeltorni/mt_stack), a collection of independent Linux setup projects.

Shared Linux CLI for reading local Codex token usage and Git commit counts for Agent Command Center and desktop integrations. It adds up the tokens Codex reports in its local session files over a rolling time window, then prints one JSON result. It runs on demand, sends nothing over the network and never changes your Codex history.

Most people get this tool as a dependency of another project. Agent Command Center (ACC) uses its session reader, and Discord Rich Presence can query the total directly. You can also run it on its own.

[![Last commit](https://img.shields.io/github/last-commit/mikaeltorni/linux_codex_token_counter_dep)](https://github.com/mikaeltorni/linux_codex_token_counter_dep/commits/master)
[![Commit activity](https://img.shields.io/github/commit-activity/m/mikaeltorni/linux_codex_token_counter_dep)](https://github.com/mikaeltorni/linux_codex_token_counter_dep/graphs/commit-activity)
[![Issues](https://img.shields.io/github/issues/mikaeltorni/linux_codex_token_counter_dep)](https://github.com/mikaeltorni/linux_codex_token_counter_dep/issues)

[Install](#installation) · [Token usage](#read-codex-token-usage) · [Commit counts](#rolling-project-commits) · [Environment variables](#environment-variables) · [FAQ](#codex-token-counter-faq) · [MIT License](LICENSE.md)

## Requirements

- Linux with Python 3.10 or later. Only the standard library is used.
- Bash for the installer.
- Local Codex session history for token totals. An empty history gives a total of zero.
- Git for commit counts only.

No account, API key or `sudo` is needed.

## Installation

```bash
git clone https://github.com/mikaeltorni/linux_codex_token_counter_dep.git
cd linux_codex_token_counter_dep
bash install.sh --select token_counter
```

This installs one file, `~/.local/bin/linux_codex_token_counter.py`. [MT Stack](https://github.com/mikaeltorni/mt_stack) can also install it as a dependency of the projects that need it.

| Command | What it does |
| --- | --- |
| `bash install.sh` | Open the interactive menu |
| `bash install.sh --default` or `--all` | Install the default selection |
| `bash install.sh --detect` | Check whether it is installed |
| `bash install.sh --reconfigure token_counter` | Reinstall it, for example after `git pull` |
| `bash install.sh --uninstall token_counter` | Remove it and leave Codex history alone |
| `bash install.sh --list-components` | List component IDs and defaults |
| `bash install.sh --export-selection` | Print the selection as JSON |
| `bash install.sh --help` | Show all installer options |

The detect, list, export and help commands are read-only.

After installing, run it from any folder with `linux_codex_token_counter.py`. The examples below use `./linux_codex_token_counter.py`, which runs it from the cloned folder.

To update, run `git pull` in the cloned folder, then `bash install.sh --reconfigure token_counter`. Uninstalling removes only the installed file. Your Codex history stays.

## Read Codex token usage

```bash
./linux_codex_token_counter.py --codex-home ~/.codex
./linux_codex_token_counter.py --codex-home ~/.codex --codex-home ~/.codex-account-2
```

With no `--codex-home`, the command uses `CODEX_HOME` or `~/.codex`. Repeat
the option to combine instances. Each path is a Codex home containing a
`sessions/` directory. Overlapping aliases and copied rollouts with the same
rollout filename count once. Missing histories contribute zero.

The token query returns one JSON object with `processed_tokens`, the sum of
reported processed usage in an inclusive rolling window. Use
`--window-seconds N` to change the default 86,400-second window and
`--now EPOCH_SECONDS` to supply a reference clock. Use `--help` for option
syntax. Standard error carries diagnostic output. The JSON contains only the
aggregate. The query reads local histories without modifying them. Rolling
queries skip files whose last modification predates the window. Native Codex
rollouts are appended when events occur.

Python consumers can use `read_rollout(path)` for a sequence of
`UsageDelta(timestamp, generated, processed, cwd)` values or call
`count_tokens(homes, now, window_seconds)` for the same aggregate as the
CLI. The rollout reader exposes the working directory for local grouping.

## Rolling project commits

```bash
./linux_codex_token_counter.py --commit-activity ~/.local/state/codex-agent-tracker/daily_activity.json
```

This separate query requires Git. It returns a single JSON object such as
`{"commits": 21}`. The same `--now` and `--window-seconds` options apply.
Choose either `--commit-activity FILE` or the token query with optional
`--codex-home` arguments. Missing or malformed snapshots without a
`projects` map exit with status 2.

ACC supplies absolute checkout paths in `commit_roots`. Older snapshots use
the keys of the `projects` map. The counter reads all local branches and
the current HEAD, including unpushed work. It skips commits reachable only
from remote-tracking refs and never fetches. It matches the configured `user.email`
against the author or committer. It counts each commit hash once, including
merges, by committer timestamp within the inclusive window. Unavailable
checkouts contribute zero. ACC chooses which checkouts to include. Local diagnostics can
include paths and hashes. Only the count goes to standard output.

Python consumers can call `commit_activity(projects, now, window_seconds=86400)`
with a list of checkout paths as `Path` objects. It returns local-date counts,
counts by checkout and date, and a rolling 24-hour count within the requested
history. ACC requests 84 days for its calendar. The optional `runner` argument
defaults to `subprocess.run`. For just the requested window total, use
`count_commits(projects, now, window_seconds)`.

## Environment variables

| Variable | Default | What it does |
| --- | --- | --- |
| `CODEX_HOME` | `~/.codex` | Codex home to read when no `--codex-home` is given. This variable belongs to the Codex CLI. |

There are no other variables to set. The installer does not edit shell startup files or systemd units.

## Codex token counter FAQ

### Why is the command not found?

`~/.local/bin` is not in your `PATH`. Run `export PATH="$HOME/.local/bin:$PATH"`, and add that line to `~/.bashrc` to keep it.

### Why is the token total zero?

Codex reported no usage in the window, or the path is not a Codex home with a `sessions/` directory. Pass the right path with `--codex-home`, or widen the window with `--window-seconds`.

### Does it count several Codex accounts?

Yes. Repeat `--codex-home` for each account. Copied session files with the same name count once.

### Why does the commit query exit with status 2?

The file given to `--commit-activity` is missing, malformed or has no `projects` map. Use the `daily_activity.json` file written by ACC.

## Development

Run the fixture checks with:

```bash
python3 -m unittest discover -s tests
```

## Related projects

- [Linux Agent Command Center](https://github.com/mikaeltorni/linux_agent_command_center) tracks running coding agents.
- [Linux Taskbar Agentic Coding CLI Status Bar](https://github.com/mikaeltorni/linux_taskbar_agentic_coding_cli_status_bar) shows usage limits in the GNOME panel.

## License

Released under the [MIT License](LICENSE.md). It is provided without warranty; see the [disclaimer](DISCLAIMER.md).
