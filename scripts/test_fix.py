"""Unit tests for scripts/fix.py. No network: every request is replaced.

Run by the self-test, and by hand:

    python3 scripts/test_fix.py
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fix  # noqa: E402
import review  # noqa: E402

REPO = "mini-app-polis/watcher-cog"
SHA = "c" * 40
OLD = "d" * 40

ENV = {
    "GITHUB_REPOSITORY": REPO,
    "GITHUB_TOKEN": "t",
    "HEAD_SHA": SHA,
    "RUN_ID": "99",
    "RUN_ATTEMPT": "1",
    "API_KEY": "k",
    "ANTHROPIC_API_KEY": "a",
    "REVIEW_MODELS": '{"command": "claude-sonnet-5-5"}',
    "REVIEW_BUDGET_PER_COMMAND_USD": "2",
    "REVIEW_BUDGET_MONTHLY_USD": "20",
}


class Fleet:
    """GitHub and the API, as one fake: what each request answers."""

    def __init__(self, *, jobs=None, logs=None, message="feat: a change", head=SHA,
                 promote=True, fixes=(), spent=0.0):
        self.jobs = jobs if jobs is not None else [{"id": 1, "name": "stages / unit", "conclusion": "failure"}]
        self.logs = logs or {1: "FAILED tests/test_a.py::test_b - AssertionError"}
        self.message = message
        self.head = head
        self.promote = promote
        self.fixes = list(fixes)
        self.spent = spent
        self.calls: list[tuple[str, str, object]] = []

    def http(self, method, url, *, headers=None, body=None, timeout=60):
        self.calls.append((method, url, body))
        path = urlparse(url).path
        query = urlparse(url).query
        if path.endswith("/actions/runs/99/attempts/1/jobs"):
            return {"jobs": self.jobs}
        if path.endswith(f"/commits/{SHA}"):
            return {"commit": {"message": self.message}}
        if path.endswith("/branches/dev"):
            return {"commit": {"sha": self.head}}
        if path.endswith("/pulls") and method == "GET":
            if "base=main" in query:
                return [{"number": 12}] if self.promote else []
            return self.fixes
        if path.endswith("/v1/reviews/spend"):
            return {"data": {"cost_usd": self.spent}}
        if method in ("POST", "PATCH"):
            return {}
        raise AssertionError(f"unexpected {method} {url}")

    def run(self, command, *args):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            env = {**ENV, "GITHUB_OUTPUT": str(output), "RUNNER_TEMP": tmp}
            with mock.patch.dict(os.environ, env, clear=False), \
                 mock.patch.object(review, "http", self.http), \
                 mock.patch.object(fix, "job_log", lambda gh, job_id: self.logs[job_id]), \
                 redirect_stdout(out):
                code = fix.main([command, *args])
            values = dict(line.split("=", 1) for line in output.read_text().splitlines()) \
                if output.exists() else {}
            prompt = Path(values["prompt"]).read_text() if "prompt" in values else ""
        return code, values, out.getvalue(), prompt


class Causes(unittest.TestCase):
    def test_each_transient_cause_is_recognised(self) -> None:
        causes = fix.load_causes()
        for text, cause in [
            ("fatal: Could not resolve host: github.com", "network"),
            ("The runner has received a shutdown signal.", "runner"),
            ("No space left on device", "runner"),
            ("API rate limit exceeded for installation", "rate-limit"),
            ("error: HTTP 503 from registry", "service"),
            ("Because there is no version of miniapppolis-common-utils==9.3.0", "not-yet-published"),
        ]:
            with self.subTest(cause=cause):
                self.assertEqual(fix.cause_of("...\n" + text, causes), cause)

    def test_a_test_failure_is_not_transient(self) -> None:
        self.assertIsNone(fix.cause_of("AssertionError: 3 != 4", fix.load_causes()))


class Gate(unittest.TestCase):
    def test_a_real_failure_is_fixed_with_its_log(self) -> None:
        code, out, _, prompt = Fleet().run("gate")
        self.assertEqual(code, 0)
        self.assertEqual(out["fix"], "true")
        self.assertEqual(out["branch"], f"fix/dev-{SHA[:7]}")
        self.assertEqual(out["promote"], "12")
        self.assertEqual(out["budget"], "2.00")
        self.assertIn("## Job: stages / unit", prompt)
        self.assertIn("AssertionError", prompt)

    def test_a_transient_failure_is_left_to_the_rerun(self) -> None:
        _, out, said, _ = Fleet(logs={1: "Could not resolve host: pypi.org"}).run("gate")
        self.assertEqual(out["fix"], "false")
        self.assertIn("transient (network)", said)

    def test_a_mixed_failure_is_fixed(self) -> None:
        jobs = [{"id": 1, "name": "stages / unit", "conclusion": "failure"},
                {"id": 2, "name": "stages / lint", "conclusion": "failure"}]
        logs = {1: "Connection reset by peer", 2: "ruff: E501 line too long"}
        _, out, _, _ = Fleet(jobs=jobs, logs=logs).run("gate")
        self.assertEqual(out["fix"], "true")

    def test_a_dependency_audit_failure_is_dependency_fix_s(self) -> None:
        jobs = [{"id": 1, "name": "stages / security / dependency-audit", "conclusion": "failure"}]
        _, out, said, _ = Fleet(jobs=jobs).run("gate")
        self.assertEqual(out["fix"], "false")
        self.assertIn("dependency-fix", said)

    def test_a_fix_never_fixes_its_own_failure(self) -> None:
        for branch in ("fix/dev-abc1234", "review-fix/7-abc1234", "agent/OPS-1-abc"):
            with self.subTest(branch=branch):
                message = f"Merge pull request #5 from mini-app-polis/{branch}"
                _, out, _, _ = Fleet(message=message).run("gate")
                self.assertEqual(out["fix"], "false")

    def test_it_stands_down_when_dev_moved(self) -> None:
        _, out, said, _ = Fleet(head=OLD).run("gate")
        self.assertEqual(out["fix"], "false")
        self.assertIn("dev has moved on", said)

    def test_one_fixer_a_repository(self) -> None:
        open_fix = {"number": 4, "head": {"ref": "fix/dev-1111111"}}
        _, out, said, _ = Fleet(fixes=[open_fix]).run("gate")
        self.assertEqual(out["fix"], "false")
        self.assertIn("already open", said)

    def test_no_promote_no_fix(self) -> None:
        _, out, _, _ = Fleet(promote=False).run("gate")
        self.assertEqual(out["fix"], "false")

    def test_the_month_s_cap_holds(self) -> None:
        _, out, said, _ = Fleet(spent=19.5).run("gate")
        self.assertEqual(out["fix"], "false")
        self.assertIn("monthly cap", said)

    def test_no_failed_job_no_fix(self) -> None:
        _, out, _, _ = Fleet(jobs=[]).run("gate")
        self.assertEqual(out["fix"], "false")


class StandDown(unittest.TestCase):
    def test_a_green_dev_closes_older_fixes(self) -> None:
        fleet = Fleet(fixes=[{"number": 4, "head": {"ref": "fix/dev-1111111"}},
                             {"number": 6, "head": {"ref": f"fix/dev-{SHA[:7]}"}}])
        code, _, _, _ = fleet.run("stand-down")
        self.assertEqual(code, 0)
        closed = [(m, u, b) for m, u, b in fleet.calls if m == "PATCH"]
        self.assertEqual(len(closed), 1)
        self.assertTrue(closed[0][1].endswith("/pulls/4"))
        self.assertEqual(closed[0][2], {"state": "closed"})


class StillCurrent(unittest.TestCase):
    def test_moved_dev_is_exit_one(self) -> None:
        self.assertEqual(Fleet().run("still-current", SHA)[0], 0)
        self.assertEqual(Fleet(head=OLD).run("still-current", SHA)[0], 1)


if __name__ == "__main__":
    unittest.main()
