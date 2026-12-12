# Linux Codex Token Counter Dependency

This repository is part of [Mt_stack](https://github.com/mikaeltorni/mt_stack), a collection of independent Linux setup projects.

A shared reader for reported Codex token usage on Linux. Agent Command Center
uses the rollout reader for its existing views. Discord Rich Presence can
query the aggregate directly. The counter runs on demand and uses Python
3.10 or later with standard library modules.

```bash
./linux_codex_token_counter.py --codex-home ~/.codex
./linux_codex_token_counter.py --codex-home ~/.codex --codex-home ~/.codex-account-2
```

With no `--codex-home`, the command uses `CODEX_HOME` or `~/.codex`. Repeat
the option to combine instances. Each path is a Codex home containing a
`sessions/` directory. Overlapping aliases and copied rollouts with the same
rollout filename count once. Missing histories contribute zero.

The command returns one JSON object with `processed_tokens`, the sum of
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

The shared installer installs the `token_counter` component in
`~/.local/bin/linux_codex_token_counter.py`. Run `bash install.sh` for
interactive selection, `--select token_counter` to install just this
component, or `--default` or `--all` for the default selection.
`--reconfigure token_counter` reapplies it and `--uninstall token_counter`
removes it without touching Codex history. `--help`, `--list-components`,
`--detect`, and `--export-selection` are read-only.

Run the fixture checks with `python3 -m unittest discover -s tests`.
