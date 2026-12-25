"""Public rolling activity regressions."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from linux_codex_token_counter import commit_activity  # noqa: E402


class CommitTest(unittest.TestCase):
    def test_project_window(self):
        """Count local project commits across midnight without duplicates or notes syncs.
        Parameters: self - test case.
        Returns: None.
        """
        print(f"self={self}")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "project"
            now = 1_800_000_000
            subprocess.run(["git", "init", "-q", repo], check=True)
            git = ["git", "-C", repo]
            subprocess.run(git + ["config", "user.email", "me@example.org"], check=True)
            for offset, author, committer in [
                (-86401, "me", "me"), (-86400, "me", "other"),
                (-25, "other", "other"), (0, "other", "ME"), (1, "me", "me"),
            ]:
                env = dict(os.environ, GIT_AUTHOR_NAME="Fixture", GIT_COMMITTER_NAME="Fixture",
                           GIT_AUTHOR_EMAIL=f"{author}@example.org", GIT_COMMITTER_EMAIL=f"{committer}@example.org",
                           GIT_AUTHOR_DATE=f"@{now - 50} +0000", GIT_COMMITTER_DATE=f"@{now + offset} +0000")
                subprocess.run(git + ["commit", "--allow-empty", "-qm", "fixture"], env=env, check=True)
            copy = root / "copy"
            subprocess.run(["git", "clone", "-q", repo, copy], check=True)
            subprocess.run(["git", "-C", copy, "config", "user.email", "me@example.org"], check=True)
            activity = root / "daily_activity.json"
            activity.write_text(json.dumps({
                "daily": {"commits": {"2027-01-14": 459}},
                "projects": {str(repo): {}, str(copy): {}, str(root / "absent"): {}},
            }))
            command = [sys.executable, Path(__file__).resolve().parents[1] / "linux_codex_token_counter.py",
                       "--commit-activity", activity, "--now", str(now)]
            for window, expected in [([], 2), (["--window-seconds", "0"], 1)]:
                run = subprocess.run(command + window, text=True, capture_output=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(json.loads(run.stdout), {"commits": expected}, window)
            for options in (["--codex-home", root], ["--window-seconds", "-1"], ["--now", "nan"]):
                run = subprocess.run(command + options, text=True, capture_output=True)
                self.assertEqual(run.returncode, 2, options)
            activity.write_text('{"projects": {}}')
            self.assertEqual(json.loads(subprocess.check_output(command, stderr=subprocess.PIPE)), {"commits": 0})
            for invalid in ["{", "{}", '{"projects": []}', '{"projects": {}, "commit_roots": 1}']:
                activity.write_text(invalid)
                run = subprocess.run(command, text=True, capture_output=True)
                self.assertEqual(run.returncode, 2, invalid)
                self.assertEqual(run.stdout, "")
        print(None)

    def test_local_branches(self):
        """Include unpushed local tips and exclude remote-only history.
        Parameters: self - test case.
        Returns: None.
        """
        print(f"self={self}")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / "repo"
            subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
            git = ["git", "-C", repo]
            subprocess.run(git + ["config", "user.email", "me@example.org"], check=True)
            now = 1_800_000_000
            env = dict(os.environ, GIT_AUTHOR_NAME="Fixture", GIT_COMMITTER_NAME="Fixture",
                       GIT_AUTHOR_EMAIL="me@example.org", GIT_COMMITTER_EMAIL="me@example.org",
                       GIT_COMMITTER_DATE=f"@{now} +0000")
            for ref in ("main", "topic", "remote-only"):
                if ref != "main":
                    subprocess.run(git + ["checkout", "-qb", ref, "main"], check=True)
                subprocess.run(git + ["commit", "--allow-empty", "-qm", ref], env=env, check=True)
            subprocess.run(git + ["update-ref", "refs/remotes/origin/other", "HEAD"], check=True)
            subprocess.run(git + ["checkout", "-q", "main"], check=True)
            subprocess.run(git + ["branch", "-D", "remote-only"], check=True, capture_output=True)
            subprocess.run(git + ["update-ref", "refs/remotes/origin/main", "main"], check=True)
            activity = root / "daily_activity.json"
            activity.write_text(json.dumps({"projects": {str(repo): {}}, "daily": {"commits": {"today": 70}}}))
            command = [sys.executable, Path(__file__).resolve().parents[1] / "linux_codex_token_counter.py",
                       "--commit-activity", activity, "--now", str(now)]
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout), {"commits": 2})
            activity.write_text(json.dumps({"projects": {}, "commit_roots": [str(repo)]}))
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout), {"commits": 2})
            from datetime import date
            day = date.fromtimestamp(now).isoformat()
            daily, per_repo, rolling = commit_activity([repo, repo], now)
            self.assertEqual((daily, per_repo, rolling), ({day: 2}, {repo: {day: 2}}, 2))
        print(None)

    def test_repositories_are_read_concurrently(self):
        """Overlap two Git reads and keep the requested project order.

        Parameters: self - test case.
        Returns: None.
        """
        print(f"self={self}")
        barrier = threading.Barrier(2, timeout=10)

        def runner(command: list[str], **options) -> subprocess.CompletedProcess:
            """Return fixture Git output only once both repositories are being read.

            Parameters: command - Git command; options - subprocess options.
            Returns: completed Git result.
            """
            print(f"command={command} options={options}")
            if command[1] == "config":
                barrier.wait()
                output = "me@example.org"
            else:
                output = f"{Path(options['cwd']).name}\t100\tme@example.org\tme@example.org\n"
            result = subprocess.CompletedProcess(command, 0, stdout=output, stderr="")
            print(result)
            return result

        with tempfile.TemporaryDirectory() as directory:
            repos = [Path(directory) / name for name in ("second", "first")]
            for repo in repos:
                (repo / ".git").mkdir(parents=True)
            daily, per_repo, rolling = commit_activity(repos, 100, 10, runner)
        self.assertEqual((sum(daily.values()), list(per_repo), rolling), (2, repos, 2))
        print(None)
