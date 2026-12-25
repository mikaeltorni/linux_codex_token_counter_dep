"""Exercise the dependency through its machine-readable command."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from linux_codex_token_counter import read_rollout  # noqa: E402


def usage_event(timestamp: int, total: int) -> dict:
    """Build one native Codex token event.

    Parameters: timestamp - epoch seconds; total - cumulative token total.
    Returns: event document.
    """
    print(f"timestamp={timestamp} total={total}")
    result = {"type": "event_msg", "timestamp": timestamp, "payload": {
        "type": "token_count", "info": {"total_token_usage": {"total_tokens": total}}}}
    print(result)
    return result


class CounterTest(unittest.TestCase):
    def test_isolated_and_combined_homes(self):
        """Check individual and combined totals, aliases, and rolling boundaries.

        Parameters: self - test case.
        Returns: None.
        """
        print(f"self={self}")
        command = [sys.executable, str(Path(__file__).resolve().parents[1] / "linux_codex_token_counter.py")]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first, second = root / "first", root / "second"
            for home, totals, name in ((first, [10, 30, 30, 4], "a"), (second, [9], "b")):
                sessions = home / "sessions"
                sessions.mkdir(parents=True)
                rows = [{"type": "event_msg", "timestamp": 1600000000 + index * 10, "payload": {
                    "type": "token_count", "info": {"total_token_usage": {"total_tokens": total}}
                }} for index, total in enumerate(totals, 1)]
                (sessions / f"rollout-{name}.jsonl").write_text(
                    "\n".join(map(json.dumps, rows)) + '\n{"incomplete":'
                )
            alias = root / "alias"
            alias.symlink_to(first)
            for homes, window, expected in (
                ([first], 25, 24), ([second], 40, 9),
                ([first, second, alias], 40, 43), ([root / "missing"], 40, 0),
            ):
                options = [item for home in homes for item in ("--codex-home", str(home))]
                completed = subprocess.run(
                    command + options + ["--now", "1600000040", "--window-seconds", str(window)],
                    text=True, capture_output=True,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertEqual(json.loads(completed.stdout), {"processed_tokens": expected}, homes)
            for options in (["--window-seconds", "-1"], ["--now", "nan"], ["--codex-home"]):
                completed = subprocess.run(command + options, text=True, capture_output=True)
                self.assertEqual(completed.returncode, 2, options)
        print(None)

    def test_reader_skips_unrelated_lines(self):
        """Keep native totals and folders when other rollout lines are skipped.

        Parameters: self - test case.
        Returns: None.
        """
        print(f"self={self}")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "rollout-a.jsonl"
            path.write_text("\n".join([
                json.dumps({"type": "session_meta", "payload": {"cwd": "/one"}}),
                json.dumps(usage_event(10, 5)),
                json.dumps({"type": "response_item", "payload": {"text": '"token_count"', "cwd": "/no"}}),
                '{"type": "response_item", "broken',
                json.dumps({"type": "turn_context", "payload": {"cwd": "/two"}}, separators=(",", ":")),
                json.dumps(usage_event(20, 12), separators=(",", ":")),
            ]), encoding="utf-8")
            rows = [(row.timestamp, row.processed, row.cwd) for row in read_rollout(path)]
        self.assertEqual(rows, [(10.0, 5, "/one"), (20.0, 7, "/two")])
        print(None)


if __name__ == "__main__":
    unittest.main()
