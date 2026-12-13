"""Public rolling activity regressions."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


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
            for invalid in ["{", "{}", '{"projects": []}']:
                activity.write_text(invalid)
                run = subprocess.run(command, text=True, capture_output=True)
                self.assertEqual(run.returncode, 2, invalid)
                self.assertEqual(run.stdout, "")
        print(None)
