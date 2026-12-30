"""Tests for the event deploy freeze (.github/actions/deploy-freeze).

The script runs as it does in a job, against one stand-in on the loopback for
both the events list and GitHub; nothing reaches the network.

Run with:
    python3 scripts/test_deploy_freeze.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".github/actions/deploy-freeze/deploy-freeze.py"
LABEL = "deploy-freeze-override"


def run_script(*args: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        env={"PATH": os.environ["PATH"], "GH_TOKEN": "t", "FREEZE_RETRY_SECONDS": "0", **env},
        capture_output=True, text=True, check=False,
    )


COVERED = run_script("repos").stdout.split()


def event(start: str, end: str, zone: str = "America/New_York", name: str = "Winter Swing") -> dict:
    return {"name": name, "start_date": start, "end_date": end, "timezone": zone, "status": "upcoming"}


NEW_YEAR = event("2026-12-31", "2027-01-03")
INSIDE = "2027-01-01T12:00:00-05:00"
AFTER = "2027-01-04T00:00:00-05:00"


class StandIn(BaseHTTPRequestHandler):
    """Answers a path from `answers`: (status, body). Anything else is a 404."""

    answers: dict[str, tuple[int, object]] = {}
    agents: set[str] = set()

    def answer(self) -> None:
        status, body = self.answers.get(self.path, (404, {"message": "Not Found"}))
        self.agents.add(self.headers["User-Agent"])
        self.send_response(status)
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

    do_GET = answer

    def log_message(self, *_args: object) -> None:
        pass


class FreezeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        StandIn.answers, StandIn.agents = {}, set()
        self.repo = f"mini-app-polis/{COVERED[0]}"
        self.events(NEW_YEAR)
        self.pull()

    def events(self, *events: object) -> None:
        StandIn.answers["/events"] = (200, {"data": list(events), "meta": {"count": len(events)}})

    def pull(self, *labels: str) -> None:
        pull = {"number": 7, "labels": [{"name": name} for name in labels]}
        StandIn.answers[f"/repos/{self.repo}/pulls/7"] = (200, pull)

    def run_check(self, now: str) -> subprocess.CompletedProcess:
        with tempfile.NamedTemporaryFile("r") as summary:
            done = run_script(
                "check", FREEZE_NOW=now, EVENTS_URL=f"{self.url}/events", GITHUB_API_URL=self.url,
                REPO=self.repo, PR="7", GITHUB_STEP_SUMMARY=summary.name,
            )
            self.summary = summary.read()
        self.assertEqual(done.stderr, "")
        return done

    def assert_check(self, now: str, held: bool, says: str = "") -> str:
        done = self.run_check(now)
        self.assertEqual(done.returncode, int(held), done.stdout)
        self.assertEqual("::error" in done.stdout, held)
        self.assertIn(says, done.stdout)
        return done.stdout


class CheckTest(FreezeTest):
    def test_the_freeze_runs_from_the_day_before_through_the_last_day(self) -> None:
        for now, held in (
            ("2026-12-29T23:59:59-05:00", False),
            ("2026-12-30T00:00:00-05:00", True),
            ("2026-12-31T09:00:00-05:00", True),
            (INSIDE, True),
            ("2027-01-03T23:59:59-05:00", True),
            (AFTER, False),
        ):
            with self.subTest(now=now):
                self.assert_check(now, held)

    def test_days_are_the_events_own(self) -> None:
        self.events(event("2026-12-31", "2027-01-03", "America/Los_Angeles"))
        self.assert_check("2027-01-04T07:59:00+00:00", held=True)
        self.assert_check("2027-01-04T08:00:00+00:00", held=False)

    def test_a_hold_says_which_event_until_when_and_how_to_override(self) -> None:
        self.assert_check(INSIDE, held=True, says="Winter Swing, 2026-12-31 to 2027-01-03")
        for part in ("on or after 2027-01-04", LABEL):
            self.assertIn(part, self.summary)

    def test_no_events(self) -> None:
        self.events()
        self.assert_check(INSIDE, held=False, says="No event's freeze is on.")

    def test_overlapping_events_hold_until_the_last_is_over(self) -> None:
        self.events(event("2027-01-02", "2027-01-05", name="Second"), NEW_YEAR, event("2026-06-01", "2026-06-02"))
        out = self.assert_check(INSIDE, held=True, says="on or after 2027-01-06")
        self.assertIn("Second, ", out)
        self.assertIn("Winter Swing, ", out)
        self.assert_check(AFTER, held=True, says="Second")

    def test_a_repository_not_listed_is_never_held(self) -> None:
        self.repo = "mini-app-polis/watcher-cog"
        self.assert_check(INSIDE, held=False, says="not under")
        self.assertEqual(StandIn.agents, set(), "it asks nobody")

    def test_the_override_passes_and_is_recorded(self) -> None:
        self.pull("other", LABEL)
        path = f"/repos/{self.repo}/issues/7/events?per_page=100&page="
        StandIn.answers[path + "1"] = (200, [{"event": "closed"}])
        StandIn.answers[path + "2"] = (200, [
            {"event": "labeled", "label": {"name": LABEL}, "actor": {"login": "owner"}, "created_at": "2027-01-01T10:00:00Z"},
        ])
        StandIn.answers[path + "3"] = (200, [])
        self.assert_check(INSIDE, held=False, says="::notice")
        self.assertIn("Overridden for Winter Swing", self.summary)
        self.assertIn("by owner at 2027-01-01T10:00:00Z", self.summary)

    def test_the_override_passes_when_github_does_not_say_who(self) -> None:
        self.pull(LABEL)
        self.assert_check(INSIDE, held=False, says="Overridden")

    def test_another_label_does_not_override(self) -> None:
        self.pull("other")
        self.assert_check(INSIDE, held=True)

    def test_unreadable_labels_hold(self) -> None:
        StandIn.answers[f"/repos/{self.repo}/pulls/7"] = (500, {})
        self.assert_check(INSIDE, held=True, says="labels could not be read")

    def test_unreadable_dates_warn_and_pass(self) -> None:
        for answer in ((503, {}), (403, b"<!doctype html>"), (200, b"<html>"), (200, b""), (200, {"data": {}}), (200, []), (200, {})):
            with self.subTest(answer=answer):
                StandIn.answers["/events"] = answer
                self.assert_check(INSIDE, held=False, says="::warning")
                self.assertIn("could not be read", self.summary)

    def test_an_api_that_is_down_warns_and_passes(self) -> None:
        done = run_script("check", REPO=self.repo, PR="7", EVENTS_URL="http://127.0.0.1:1/events")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("::warning", done.stdout)

    def test_one_bad_event_is_warned_about_and_the_rest_count(self) -> None:
        for bad in ({}, None, "x", event("soon", "2027-01-03"), event("2026-12-31", "2027-01-03", "Mars/Base"),
                    event("2026-12-31", "2027-01-03", "../etc")):
            with self.subTest(bad=bad):
                self.events(bad)
                self.assert_check(INSIDE, held=False, says="::warning")
                self.events(bad, NEW_YEAR)
                self.assert_check(INSIDE, held=True, says="::warning")

    def test_a_name_cannot_write_a_workflow_command(self) -> None:
        self.events(event("2026-12-31", "2027-01-03", name="a\n::set-env name=X::y"))
        out = self.assert_check(INSIDE, held=True)
        self.assertNotIn("\n::set-env", out)

    def test_the_events_list_is_asked_by_a_named_client(self) -> None:
        self.assert_check(AFTER, held=False)
        self.assertTrue(all(agent.startswith("mini-app-polis-") for agent in StandIn.agents))


class WiringTest(unittest.TestCase):
    def test_the_list_is_the_settings_list(self) -> None:
        block = re.search(r"^deploy_freeze:\n((?:  - \S+\n)+)", (ROOT / "pipeline.yaml").read_text(), re.M)
        self.assertEqual(COVERED, re.findall(r"- (\S+)", block[1]))


if __name__ == "__main__":
    unittest.main()
