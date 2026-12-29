"""Proves the hand-over between agent.yml's jobs (agent_change.py), and that
the job running the agent's code is given no credential that can write.

Every case works in a throwaway repository; nothing leaves the machine.

    python3 scripts/test_agent_change.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import agent_change

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github/workflows/agent.yml"


def run(cwd: Path, *args: str) -> str:
    done = subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout


class Case(unittest.TestCase):
    """Two checkouts of one commit: the agent's machine and the clean one."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        self.tmp = Path(tmp.name)
        origin = self.tmp / "origin"
        origin.mkdir()
        run(origin, "git", "init", "-q", "-b", "dev")
        run(origin, "git", "config", "user.name", "t")
        run(origin, "git", "config", "user.email", "t@example.com")
        (origin / "keep.py").write_text("a = 1\n")
        (origin / "gone.py").write_text("b = 1\n")
        (origin / ".github/workflows").mkdir(parents=True)
        (origin / ".github/workflows/ci.yml").write_text("name: ci\n")
        run(origin, "git", "add", "-A")
        run(origin, "git", "commit", "-q", "-m", "start")
        self.agent = self.tmp / "agent"
        self.clean = self.tmp / "clean"
        for to in (self.agent, self.clean):
            run(self.tmp, "git", "clone", "-q", str(origin), str(to))
            run(to, "git", "config", "user.name", "t")
            run(to, "git", "config", "user.email", "t@example.com")
        self.temp = self.tmp / "temp"
        self.temp.mkdir()
        self.out = self.tmp / "handed"

    def pack(self, **env: str) -> None:
        os.chdir(self.agent)
        values = {"RUNNER_TEMP": str(self.temp), "PATH": os.environ["PATH"], **env}
        with mock.patch.dict(os.environ, values, clear=True):
            self.assertEqual(agent_change.main(["pack", str(self.out)]), 0)

    def take(self) -> dict:
        os.chdir(self.clean)
        output = self.temp / "output"
        output.write_text("")
        values = {"RUNNER_TEMP": str(self.temp), "GITHUB_OUTPUT": str(output)}
        with mock.patch.dict(os.environ, values):
            self.assertEqual(agent_change.main(["take", str(self.out)]), 0)
        self.outputs = output.read_text().splitlines()
        return json.loads((self.temp / "landed.json").read_text())

    def forge(self, **result: object) -> None:
        self.out.mkdir(exist_ok=True)
        (self.out / "result.json").write_text(json.dumps(result))

    def staged(self) -> list[str]:
        return run(self.clean, "git", "diff", "--cached", "--name-only").split()

    # ---- the way through -------------------------------------------------

    def test_a_change_arrives_whole_and_none_of_it_on_disk(self) -> None:
        (self.agent / "keep.py").write_text("a = 2\n")
        (self.agent / "gone.py").unlink()
        (self.agent / "new dir").mkdir()
        (self.agent / "new dir/é.bin").write_bytes(bytes(range(256)))
        script = self.agent / "run.sh"
        script.write_text("#!/bin/sh\n")
        script.chmod(0o755)
        (self.agent / ".coverage").write_text("x")
        (self.temp / "answers.json").write_text('["Done: keep.py"]')
        (self.temp / "summary.md").write_text("I changed it.")
        self.pack(OUTCOME="succeeded", PUSH="true", COST="1.2", SUBJECT="fix(a): change it")
        landed = self.take()
        self.assertEqual(landed["outcome"], "succeeded")
        self.assertTrue(landed["push"])
        self.assertEqual(landed["cost"], "1.2")
        self.assertEqual(landed["subject"], "fix(a): change it")
        self.assertEqual(landed["answers"], ["Done: keep.py"])
        self.assertEqual(landed["summary"], "I changed it.")
        self.assertEqual(self.outputs, ["outcome=succeeded", "push=true"])
        self.assertFalse((self.clean / "run.sh").exists())
        self.assertEqual((self.clean / "keep.py").read_text(), "a = 1\n")
        run(self.clean, "git", "switch", "-q", "-c", "agent/x")
        run(self.clean, "git", "commit", "-q", "-m", "x")
        run(self.agent, "git", "commit", "-q", "-m", "x")
        tree = "HEAD^{tree}"
        self.assertEqual(
            run(self.clean, "git", "rev-parse", tree),
            run(self.agent, "git", "rev-parse", tree),
        )
        self.assertNotIn(".coverage", run(self.clean, "git", "ls-files"))

    def test_a_failed_change_to_look_at_is_pushed_as_failed(self) -> None:
        (self.agent / "keep.py").write_text("a = 2\n")
        self.pack(OUTCOME="failed", PUSH="true", REASON="the tests fail")
        landed = self.take()
        self.assertEqual((landed["outcome"], landed["push"]), ("failed", True))
        self.assertEqual(landed["reason"], "the tests fail")

    def test_questions_arrive_and_no_change_does(self) -> None:
        (self.agent / "keep.py").write_text("a = 2\n")
        (self.temp / "questions.json").write_text('["Which one?"]')
        self.pack(OUTCOME="needs_refining", PUSH="false")
        self.assertFalse((self.out / "change.patch").exists())
        landed = self.take()
        self.assertEqual(landed["outcome"], "needs_refining")
        self.assertEqual(landed["questions"], ["Which one?"])
        self.assertFalse(landed["push"])

    def test_a_dry_run_says_whether_the_checks_failed(self) -> None:
        self.pack(CHECKS="failure")
        self.assertTrue(self.take()["checks_failed"])

    # ---- a run that stopped ----------------------------------------------

    def test_nothing_handed_over_is_a_failed_run(self) -> None:
        landed = self.take()
        self.assertEqual((landed["outcome"], landed["push"]), ("failed", False))
        self.assertIn("stopped before", landed["reason"])

    def test_a_run_that_stopped_before_settling_is_a_failed_run(self) -> None:
        self.pack()
        self.assertIn("stopped before", self.take()["reason"])

    # ---- a hand-over that cannot be trusted ------------------------------

    def test_a_workflow_file_is_refused_whatever_the_agent_job_said(self) -> None:
        for path in (".github/workflows/ci.yml", ".github/workflows/new.yml"):
            with self.subTest(path):
                (self.agent / path).write_text("name: other\n")
                self.pack(OUTCOME="succeeded", PUSH="true")
                landed = self.take()
                self.assertEqual((landed["outcome"], landed["push"]), ("failed", False))
                self.assertIn("workflow file", landed["reason"])
                run(self.clean, "git", "reset", "-q", "--hard")
                run(self.agent, "git", "reset", "-q", "--hard")

    def test_a_workflow_file_moved_away_is_refused(self) -> None:
        run(self.agent, "git", "mv", ".github/workflows/ci.yml", "ci.yml")
        self.pack(OUTCOME="succeeded", PUSH="true")
        self.assertIn("workflow file", self.take()["reason"])

    def test_a_patch_cannot_reach_git_or_leave_the_repository(self) -> None:
        for path in (".git/hooks/pre-commit", "../escaped", "/tmp/escaped"):
            with self.subTest(path):
                self.forge(outcome="succeeded", push=True)
                (self.out / "change.patch").write_text(
                    f"diff --git a/{path} b/{path}\nnew file mode 100755\n"
                    f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1 @@\n+echo hello\n"
                )
                landed = self.take()
                if landed["push"]:
                    # git reads "/tmp/x" as the path tmp/x of the repository.
                    self.assertEqual(self.staged(), ["tmp/escaped"])
                self.assertFalse((self.clean / ".git/hooks/pre-commit").exists())
                self.assertFalse((self.tmp / "escaped").exists())
                run(self.clean, "git", "reset", "-q", "--hard")

    def test_a_patch_that_does_not_apply_is_refused(self) -> None:
        self.forge(outcome="succeeded", push=True)
        (self.out / "change.patch").write_text("not a patch\n")
        landed = self.take()
        self.assertEqual((landed["outcome"], landed["push"]), ("failed", False))
        self.assertEqual(self.staged(), [])

    def test_a_success_without_a_change_is_a_failure(self) -> None:
        self.forge(outcome="succeeded", push=False)
        self.assertEqual(self.take()["outcome"], "failed")
        self.forge(outcome="succeeded", push=True)
        self.assertEqual(self.take()["outcome"], "failed")

    def test_only_a_success_or_a_failure_can_push(self) -> None:
        self.forge(outcome="capped", push=True)
        self.assertFalse(self.take()["push"])
        self.forge(outcome="capped", push="true")
        self.assertFalse(self.take()["push"])

    def test_fields_out_of_shape_are_dropped(self) -> None:
        self.forge(
            outcome="failed\npush=true",
            subject="fix: a\nmore",
            cost="1; rm -rf /",
            reason={"a": 1},
            answers="x",
            questions=[1, None, "a\nb"],
        )
        landed = self.take()
        self.assertEqual(self.outputs, ["outcome=failed", "push=false"])
        self.assertEqual(landed["subject"], agent_change.DEFAULT_SUBJECT)
        self.assertEqual(landed["cost"], "")
        self.assertEqual(landed["questions"], [])
        self.assertEqual(landed["answers"], [])

    def test_long_lists_and_lines_are_cut(self) -> None:
        self.forge(outcome="needs_refining", questions=["q\nq" * 2000] * 50, push=False)
        questions = self.take()["questions"]
        self.assertEqual(len(questions), agent_change.MAX_QUESTIONS)
        self.assertLessEqual(len(questions[0]), agent_change.MAX_LINE)
        self.assertNotIn("\n", questions[0])

    def test_a_result_that_is_not_json_or_too_big_is_a_failed_run(self) -> None:
        for content in ("{", "[]", '"' + "x" * agent_change.MAX_RESULT_BYTES + '"'):
            self.out.mkdir(exist_ok=True)
            (self.out / "result.json").write_text(content)
            self.assertEqual(self.take()["outcome"], "failed")


class WhatEachJobIsGiven(unittest.TestCase):
    """A job is given every secret its steps name, even only to test it."""

    def setUp(self) -> None:
        text = WORKFLOW.read_text().split("\njobs:\n", 1)[1]
        parts = re.split(r"^  ([a-z]+):\n", text, flags=re.MULTILINE)
        self.jobs = dict(zip(parts[1::2], parts[2::2], strict=True))

    def test_the_agents_job_is_given_the_model_key_alone(self) -> None:
        self.assertEqual(set(self.jobs), {"preflight", "agent", "land"})
        named = re.findall(r"\bsecrets\b[^\s,)}]*", self.jobs["agent"])
        self.assertEqual(set(named), {"secrets.AGENT_ANTHROPIC_API_KEY"})
        self.assertNotIn("github.token", self.jobs["agent"])
        self.assertNotIn("GITHUB_TOKEN", self.jobs["agent"])

    def test_the_jobs_with_credentials_run_nothing_from_the_repository(self) -> None:
        for job in ("preflight", "land"):
            for command in ("uv ", "uvx ", "npm ", "pnpm ", "claude ", "python-checks"):
                self.assertNotIn(command, self.jobs[job], f"{job} runs {command}")
        self.assertNotIn("actions/checkout", self.jobs["preflight"])


if __name__ == "__main__":
    unittest.main()
