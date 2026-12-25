#!/usr/bin/env python3
"""Read Codex usage or ACC project commit counts for local consumers using only the standard library."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

MAX_GIT_READERS = 8
EVENT_MARKERS = ('"token_count"', '"turn_context"', '"session_meta"')


@dataclass(frozen=True)
class UsageDelta:
    """Timestamped generated and processed usage for one rollout event."""

    timestamp: float
    generated: int
    processed: int
    cwd: str


def parse_timestamp(value: object) -> float | None:
    """Convert an ISO timestamp or epoch seconds or milliseconds.
    Parameters: value - timestamp field from a Codex event.
    Returns: finite epoch seconds or None.
    """
    print(f"value={value}", file=sys.stderr)
    result = None
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            result = float(value)
            if result > 1e12:
                result /= 1000
        elif isinstance(value, str):
            result = datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (OverflowError, OSError, ValueError):
        pass
    if result is not None and not math.isfinite(result):
        result = None
    print(result, file=sys.stderr)
    return result


def reported_generated_tokens(info: dict) -> int | None:
    """Read the generated tokens Codex reports for its latest response.
    Parameters: info - token_count event details.
    Returns: the first valid output count, or None when none is reported.
    """
    print(f"info={info}", file=sys.stderr)
    last = info.get("last_token_usage")
    result = None
    if isinstance(last, dict):
        for key in ("output_tokens", "reasoning_output_tokens"):
            value = last.get(key)
            if type(value) is int and value >= 0:
                result = value
                break
    print(result, file=sys.stderr)
    return result


def read_rollout(path: Path) -> tuple[UsageDelta, ...]:
    """Convert native Codex token reports to per-event deltas.
    Parameters: path - rollout JSONL file.
    Returns: timestamped usage deltas in rollout order.
    """
    print(f"path={path}", file=sys.stderr)
    increments = []
    previous_total = 0
    previous_output = None
    cwd = ""
    try:
        with path.open(encoding="utf-8", errors="replace") as source:
            for line in source:
                # Most rollout bytes are messages and tool output, so parse only
                # lines that name an event this reader uses.
                if not any(marker in line for marker in EVENT_MARKERS):
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(event, dict) or not isinstance(payload := event.get("payload"), dict):
                    continue
                if event.get("type") in {"session_meta", "turn_context"}:
                    if isinstance(payload.get("cwd"), str) and payload["cwd"]:
                        cwd = payload["cwd"]
                if event.get("type") != "event_msg" or payload.get("type") != "token_count":
                    continue
                if not isinstance(info := payload.get("info"), dict):
                    continue
                timestamp = parse_timestamp(event.get("timestamp"))
                if timestamp is None:
                    continue
                usage = info.get("total_token_usage")
                if not isinstance(usage, dict):
                    usage = {}
                current_total = usage.get("total_tokens")
                current_output = usage.get("output_tokens")
                total_delta = output_delta = None
                if type(current_total) is int and current_total >= 0:
                    total_delta = current_total - previous_total if current_total >= previous_total else current_total
                    previous_total = current_total
                if type(current_output) is int and current_output >= 0:
                    output_delta = (
                        current_output - previous_output
                        if previous_output is not None and current_output >= previous_output
                        else current_output
                    )
                    previous_output = current_output

                generated = reported_generated_tokens(info)
                if generated is None:
                    generated = output_delta
                if generated is None:
                    generated = (total_delta or 0) if previous_output is None else 0
                processed = total_delta if total_delta is not None else generated
                if generated > 0 or processed > 0:
                    increments.append(UsageDelta(timestamp, generated, processed, cwd))
    except OSError as error:
        print(error, file=sys.stderr)
    result = tuple(increments)
    print(result, file=sys.stderr)
    return result


def require_window(now: float, window_seconds: int) -> None:
    """Validate the bounds of a rolling query.
    Parameters: now - right bound in epoch seconds, window_seconds - lookback in seconds.
    Returns: None.
    """
    print(f"now={now} window_seconds={window_seconds}", file=sys.stderr)
    if not math.isfinite(now) or window_seconds < 0:
        raise ValueError("the clock must be finite and the window must be nonnegative")
    print(None, file=sys.stderr)


def count_tokens(homes: list[Path], now: float, window_seconds: int) -> int:
    """Sum processed tokens over an inclusive rolling window.
    Parameters: homes - Codex data directories, now - right bound, window_seconds - lookback.
    Returns: processed tokens from the requested homes.
    """
    print(f"homes={homes} now={now} window_seconds={window_seconds}", file=sys.stderr)
    require_window(now, window_seconds)
    earliest = now - window_seconds
    files = {path.resolve() for home in homes for path in (home / "sessions").rglob("*.jsonl")}
    selected = {}
    for path in sorted(files):
        # Codex appends events to the rollout, so an inactive file whose last
        # write predates the window cannot contain an in-window native event.
        try:
            if path.stat().st_mtime < earliest:
                continue
        except OSError:
            continue
        rows = read_rollout(path)
        key = path.name if path.name.startswith("rollout-") else str(path)
        rank = (sum(row.processed for row in rows), len(rows))
        if key not in selected or rank > selected[key][0]:
            selected[key] = (rank, rows)
    result = sum(
        row.processed
        for _, rows in selected.values() for row in rows
        if earliest <= row.timestamp <= now
    )
    print(result, file=sys.stderr)
    return result


def parse_projects(activity: Path) -> list[Path]:
    """Read only project roots from an ACC activity snapshot.
    Parameters: activity - daily_activity.json path.
    Returns: absolute project paths from the tracker.
    """
    print(f"activity={activity}", file=sys.stderr)
    document = json.loads(activity.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or not isinstance(document.get("projects"), dict):
        raise ValueError("missing ACC project map")
    roots = document.get("commit_roots", list(document["projects"]))
    if not isinstance(roots, list):
        raise ValueError("invalid ACC commit roots")
    result = [Path(key) for key in roots if isinstance(key, str) and "\x00" not in key and Path(key).is_absolute()]
    print(result, file=sys.stderr)
    return result


def project_commits(repo: Path, earliest: float, now: float, runner=subprocess.run) -> dict[str, int]:
    """Read commits reachable from local branches or the current detached HEAD.
    Parameters: repo - checkout, earliest - inclusive lower bound, now - upper bound, runner - Git runner.
    Returns: matching Git object IDs mapped to committer epoch seconds.
    """
    print(f"repo={repo} earliest={earliest} now={now} runner={runner}", file=sys.stderr)
    result = {}
    options = dict(cwd=str(repo), capture_output=True, text=True, errors="replace", timeout=3, check=True)
    try:
        if (repo / ".git").exists():
            identity = runner(["git", "config", "--get", "user.email"], **options).stdout.strip().casefold()
            if "@" in identity and len(identity.split()) == 1:
                history = runner(
                    ["git", "log", "--no-show-signature", "--no-notes", f"--since=@{math.floor(earliest)}",
                     "--format=%H%x09%ct%x09%ae%x09%ce", "--branches", "HEAD", "--"], **options,
                )
                for line in history.stdout.splitlines():
                    fields = line.split("\t")
                    if len(fields) != 4 or not fields[1].isdigit():
                        continue
                    sha, stamp, author, committer = fields
                    timestamp = int(stamp)
                    if earliest <= timestamp <= now and identity in (author.casefold(), committer.casefold()):
                        result[sha] = timestamp
    except (OSError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
    print(result, file=sys.stderr)
    return result


def daily_counts(commits: dict[str, int]) -> dict[str, int]:
    """Group unique commits by local calendar day.
    Parameters: commits - object IDs mapped to committer epoch seconds.
    Returns: counts indexed by local ISO date.
    """
    print(f"commits={commits}", file=sys.stderr)
    result = dict(Counter(datetime.fromtimestamp(ts).date().isoformat() for ts in commits.values()))
    print(result, file=sys.stderr)
    return result


def commit_activity(projects: list[Path], now: float, window_seconds: int = 86400, runner=subprocess.run):
    """Build local calendar counts and a trailing day from the same deduplicated history.
    Parameters: projects - checkout roots, now - upper bound, window_seconds - history length, runner - Git runner.
    Returns: daily totals, daily totals by path and the last 24 hours within the requested history.
    """
    print(f"projects={projects} now={now} window_seconds={window_seconds} runner={runner}", file=sys.stderr)
    require_window(now, window_seconds)
    commits = {}
    per_repo = {}
    repos = list(dict.fromkeys(projects))
    with ThreadPoolExecutor(max_workers=MAX_GIT_READERS) as pool:
        # map() keeps project order, so results do not depend on Git speed.
        histories = list(pool.map(
            lambda repo: project_commits(repo, now - window_seconds, now, runner), repos,
        ))
    for repo, rows in zip(repos, histories):
        per_repo[repo] = daily_counts(rows)
        commits.update(rows)
    daily = daily_counts(commits)
    rolling = sum(ts >= now - 86400 for ts in commits.values())
    result = daily, per_repo, rolling
    print(result, file=sys.stderr)
    return result


def count_commits(projects: list[Path], now: float, window_seconds: int) -> int:
    """Count distinct commits across local branches in the requested rolling window.
    Parameters: projects - checkout roots, now - right bound, window_seconds - lookback.
    Returns: unique matching commit count.
    """
    print(f"projects={projects} now={now} window_seconds={window_seconds}", file=sys.stderr)
    daily, _, _ = commit_activity(projects, now, window_seconds)
    result = sum(daily.values())
    print(result, file=sys.stderr)
    return result


def parse_args(argv: list[str] | None) -> tuple[str, list[Path], float, int]:
    """Parse a collector query and resolve default directories.
    Parameters: argv - command arguments or None for process arguments.
    Returns: metric, Codex homes or tracked project roots, clock and window size.
    """
    print(f"argv={argv}", file=sys.stderr)
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--commit-activity", type=Path, help="count commits for projects in ACC daily_activity.json")
    source.add_argument("--codex-home", type=Path, action="append", help="Codex home, repeatable")
    parser.add_argument("--window-seconds", type=int, default=86400)
    parser.add_argument("--now", type=float, default=time.time())
    args = parser.parse_args(argv)
    if args.commit_activity is not None:
        result = ("commits", parse_projects(args.commit_activity.expanduser()), args.now, args.window_seconds)
    else:
        configured = os.environ.get("CODEX_HOME")
        homes = args.codex_home or ([Path(configured)] if configured else [Path.home() / ".codex"])
        result = ("processed_tokens", [home.expanduser() for home in homes], args.now, args.window_seconds)
    print(result, file=sys.stderr)
    return result


def main(argv: list[str] | None = None) -> int:
    """Run a query and publish the aggregate as JSON.
    Parameters: argv - command arguments or None for process arguments.
    Returns: process status code.
    """
    print(f"argv={argv}", file=sys.stderr)
    try:
        metric, paths, now, window = parse_args(argv)
        counter = count_commits if metric == "commits" else count_tokens
        result = {metric: counter(paths, now, window)}
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        status = 2
    else:
        print(json.dumps(result))
        status = 0
    print(status, file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.exit(main())
