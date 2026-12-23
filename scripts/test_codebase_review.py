"""Tests for scripts/codebase_review.py: the review of existing code.

The API and Claude Code are replaced; nothing reaches the network.

Run with:
    python3 scripts/test_codebase_review.py
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import codebase_review as cr  # noqa: E402

PRICE = {"input": 2.0, "output": 10.0, "cache_write": 2.5, "cache_read": 0.1}
ENV = {
    "REVIEW_MODELS": json.dumps({"codebase": "large"}),
    "REVIEW_MODEL_PRICES": json.dumps({"large": PRICE}),
    "REVIEW_BUDGET_PER_CODEBASE_USD": "10",
    "REVIEW_BUDGET_CODEBASE_MONTHLY_USD": "30",
    "REVIEW_CODEBASE_MAX_FINDINGS": "2",
    "REVIEW_CODEBASE_MAX_IMPROVEMENTS": "1",
    "ANTHROPIC_API_KEY": "m",
    "API_KEY": "k",
    "API_URL": "https://api.test",
}
CATALOG = {
    "goal": "Less manual work.",
    "working_when": "It runs itself.",
    "services": [
        {"id": "watcher", "status": "active", "goal": "Work starts by itself.",
         "working_when": "Every file is handled once.", "description": "Watches folders."},
        {"id": "old", "status": "archived"},
        {"id": "aimless", "status": "active"},
    ],
}
#: In every result's text, so a log holding any of it is caught.
SECRET = "UNLOCKED-DOOR"


def result(kind: str = "finding", importance: int = 50, **more) -> dict:
    return {"kind": kind, "lens": "security", "title": f"{SECRET} title {importance}",
            "detail": f"{SECRET} detail", "path": "src/a.py", "line": 1, "importance": importance, **more}


class Fake:
    """The API and Claude Code, and what each was asked."""

    def __init__(self, work: Path, results: list[dict], verdicts: list[dict | None]):
        self.work, self.results, self.verdicts = work, results, verdicts
        self.spent = 0.0
        self.reviews: list[dict] = []
        self.calls: list[tuple[str, str, dict | None]] = []
        self.sessions: list[tuple[list[str], str, dict]] = []
        self.look_end: dict = {"subtype": "success", "total_cost_usd": 4.0}
        self.refuse: str | None = None
        self.last: list[dict] = []
        self.assessment = ""
        self.sources = ["manual", "codebase-review"]

    def http(self, method, url, *, headers=None, body=None, timeout=60):
        self.calls.append((method, url, body))
        if self.refuse and method == "POST" and url.endswith(self.refuse):
            raise cr.Failure(f"POST {url}: HTTP 422 {json.dumps(body)}")
        if url.endswith("/spend"):
            return {"data": {"cost_usd": 99, "codebase_cost_usd": self.spent}}
        if url.endswith("/openapi.json"):
            return {"components": {"schemas": {"TaskCreateRequest": {
                "properties": {"source": {"enum": self.sources}}}}}}
        if url.endswith("/reviews/codebase"):
            return {"data": self.last}
        if "/reviews/codebase/" in url:
            return {"data": self.reviews}
        return {"data": {"id": 12}}

    def run(self, args, **kwargs):
        if args[0] == "git":
            return REAL_RUN(args, **kwargs)
        self.sessions.append((args, kwargs["input"], kwargs["env"]))
        first = len(self.sessions) == 1
        folder = self.work / "notes" / ("results" if first else "verdicts")
        for n, note in enumerate(self.results if first else self.verdicts, 1):
            if note is not None:
                if not first:
                    note = {"of": self.results[n - 1]["title"], **note}
                (folder / f"{n:03}.json").write_text(json.dumps(note))
        if first and self.assessment:
            (folder / "assessment.json").write_text(json.dumps({"assessment": self.assessment}))
        end = self.look_end if first else {"subtype": "success", "total_cost_usd": 1.5}
        for event in (
            {"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": 1_000_000}, "content": [
                {"type": "tool_use", "name": "Read",
                 "input": {"file_path": str(self.work / "code/src/a.py")}},
                {"type": "text", "text": SECRET}]}},
            {"type": "result", "result": SECRET, **end},
        ):
            kwargs["stdout"].write(json.dumps(event) + "\n")

    def posted(self, end: str) -> list[dict]:
        return [b for m, u, b in self.calls if m == "POST" and u.endswith(end)]


REAL_RUN = subprocess.run


class CodebaseReview(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name) / "review"
        for path, text in {
            "code/src/a.py": "x = 1\n" * 1000, "code/docs/how.md": "How.\n",
            "code/uv.lock": "l" * 90_000, "ecosystem.json": json.dumps(CATALOG),
        }.items():
            (self.work / path).parent.mkdir(parents=True, exist_ok=True)
            (self.work / path).write_text(text)
        for args in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
            REAL_RUN(["git", "-C", str(self.work / "code"), *args], check=True)

    def go(self, *args: str, fake: Fake | None = None, environ: dict | None = None):
        fake = fake or Fake(self.work, [], [])
        out = io.StringIO()
        with (mock.patch.dict(os.environ, {**ENV, "GITHUB_RUN_ATTEMPT": "1", **(environ or {})}),
              mock.patch.object(cr, "http", fake.http), mock.patch("review.http", fake.http),
              mock.patch.object(cr.subprocess, "run", fake.run),
              mock.patch.object(cr.time, "sleep"), redirect_stdout(out)):
            if args[0] == "file":
                code = cr.main(list(args))
            else:
                verb = [] if args[0] == "choose" else ["run"]
                code = cr.main([*verb, *args, "--work", str(self.work)])
        self.assertNotIn(SECRET, out.getvalue())
        return code, out.getvalue(), fake

    # ── the dry-run and what may start ──

    def test_the_dry_run_estimates_and_does_nothing(self) -> None:
        code, out, fake = self.go("watcher")
        self.assertEqual(code, 0)
        self.assertIn("2 files, about 1,501 tokens", out)
        self.assertIn("Estimated $", out)
        self.assertIn("A live run would start.", out)
        self.assertEqual(fake.sessions, [])
        self.assertEqual({m for m, _, _ in fake.calls}, {"GET"})

    def test_the_estimate_grows_with_the_code_and_says_when_it_passes_the_cap(self) -> None:
        self.assertLess(cr.estimate(100_000, PRICE), cr.estimate(4_000_000, PRICE))
        _, out, _ = self.go("watcher", environ={"REVIEW_BUDGET_PER_CODEBASE_USD": "0.01"})
        self.assertIn("over the cap", out)

    def test_a_review_starts_only_when_the_month_covers_a_whole_one(self) -> None:
        fake = Fake(self.work, [result()], [{"holds": True}])
        fake.spent = 20.01
        code, out, _ = self.go("watcher", "--live", fake=fake)
        self.assertEqual((code, fake.sessions), (0, []))
        self.assertIn("does not cover a whole review", out)
        run = fake.posted("/runs")[0]
        self.assertEqual((run["kind"], run["outcome"]), ("codebase", "skipped"))
        self.assertNotIn("cost_usd", run)
        self.assertEqual(fake.posted("/tasks"), [])

    def test_the_last_whole_review_of_the_month_may_start(self) -> None:
        fake = Fake(self.work, [], [])
        fake.spent = 20.0
        self.go("watcher", "--live", fake=fake)
        self.assertEqual(len(fake.sessions), 1)

    def test_nothing_starts_without_its_settings_or_keys(self) -> None:
        for missing in ("REVIEW_MODELS", "REVIEW_MODEL_PRICES", "REVIEW_BUDGET_PER_CODEBASE_USD",
                        "REVIEW_BUDGET_CODEBASE_MONTHLY_USD", "ANTHROPIC_API_KEY", "API_KEY"):
            with self.subTest(missing):
                code, out, fake = self.go("watcher", "--live", environ={missing: ""})
                self.assertEqual((code, fake.sessions), (0, []))
                self.assertIn("Not reviewed", out)

    def test_only_an_active_repository_with_a_goal_is_reviewed(self) -> None:
        for name in ("old", "aimless", "unknown"):
            with self.subTest(name):
                code, out, fake = self.go(name, "--live")
                self.assertEqual((code, fake.calls), (1, []))
                self.assertIn(name, out)

    # ── a live run ──

    def test_a_live_run_records_and_files_what_held_up_and_prints_none_of_it(self) -> None:
        fake = Fake(self.work, [result(importance=10), result("improvement", 40)],
                    [{"holds": True, "importance": 60}, {"holds": True, "importance": 30}])
        code, out, _ = self.go("watcher", "--live", fake=fake)
        self.assertEqual(code, 0)
        run = fake.posted("/runs")[0]
        self.assertEqual((run["outcome"], run["cost_usd"], len(run["last_commit"])), ("reviewed", 5.5, 40))
        self.assertEqual([r["kind"] for r in run["results"]], ["finding", "improvement"])
        self.assertNotIn("importance", run["results"][0])
        task = fake.posted("/tasks")[0]
        self.assertEqual((task["source"], task["external_id"]), ("codebase-review", "codebase-review.watcher.12"))
        self.assertEqual(task["draft"]["labels"], ["cowork"])
        text = {s["label"]: s["text"] for s in task["draft"]["sections"]}
        self.assertTrue(text["Findings"].startswith("1. "))
        self.assertTrue(text["Improvements"].startswith("2. "))
        self.assertIn("Opened 1 of 2 files. Nothing was opened in: docs (1).", text["Covered"])
        self.assertIn("$5.50", out)

    def test_the_sessions_get_the_goal_every_lens_and_only_the_models_key(self) -> None:
        fake = Fake(self.work, [result()], [{"holds": True}])
        self.go("watcher", "--live", fake=fake)
        (look, look_prompt, look_env), (check, check_prompt, _) = fake.sessions
        for lens in cr.LENSES:
            self.assertIn(f"- {lens}: ", look_prompt)
        for prompt in (look_prompt, check_prompt):
            self.assertIn("Work starts by itself.", prompt)
            self.assertIn("Less manual work.", prompt)
        self.assertEqual(look_env["ANTHROPIC_API_KEY"], "m")
        self.assertNotIn("API_KEY", look_env)
        self.assertEqual(look[look.index("--max-budget-usd") + 1], "7.50")
        # The second look is a session of its own, on what the first left.
        self.assertEqual(check[check.index("--max-budget-usd") + 1], "6.00")
        self.assertNotIn("--continue", check)

    def test_a_session_can_write_only_its_own_notes_and_run_nothing(self) -> None:
        args = cr.command(self.work, "results", "large", 1.0)
        self.assertIn("--restricted", args)
        self.assertEqual(args[args.index("--permission-mode") + 1], "dontAsk")
        tools = args[args.index("--tools") + 1].split(",")
        self.assertFalse({"Bash", "Edit", "WebFetch"} & set(tools))
        allowed = args[args.index("--allowedTools") + 1:]
        self.assertEqual([a for a in allowed if a.startswith(("Edit", "Write"))],
                         [f"Edit(/{self.work.resolve()}/notes/results/**)"])

    def test_a_look_that_stops_at_its_budget_keeps_what_it_found_and_says_so(self) -> None:
        fake = Fake(self.work, [result()], [{"holds": True}])
        fake.look_end = {"subtype": "error_max_budget_usd", "is_error": True, "total_cost_usd": 7.6}
        code, _, _ = self.go("watcher", "--live", fake=fake)
        self.assertEqual(code, 0)
        self.assertEqual(len(fake.posted("/runs")[0]["results"]), 1)
        covered = fake.posted("/tasks")[0]["draft"]["sections"][-1]["text"]
        self.assertIn("stopped at its budget", covered)

    def test_a_review_that_finds_nothing_still_files_what_it_covered(self) -> None:
        fake = Fake(self.work, [], [])
        self.go("watcher", "--live", fake=fake)
        self.assertEqual(len(fake.sessions), 1)
        self.assertEqual(fake.posted("/runs")[0]["results"], [])
        self.assertEqual(fake.posted("/tasks")[0]["draft"]["sections"][0]["text"], "None.")

    def test_a_session_that_could_not_run_records_nothing(self) -> None:
        fake = Fake(self.work, [], [])
        fake.look_end = {"subtype": "success", "is_error": True, "total_cost_usd": 0}
        code, _, _ = self.go("watcher", "--live", fake=fake)
        self.assertEqual((code, fake.posted("/runs"), fake.posted("/tasks")), (1, [], []))

    def test_a_refusal_that_quotes_a_result_is_reported_by_its_status(self) -> None:
        for route in ("/runs", "/tasks"):
            with self.subTest(route):
                fake = Fake(self.work, [result()], [{"holds": True}])
                fake.refuse = route
                code, out, _ = self.go("watcher", "--live", fake=fake)
                self.assertEqual(code, 1)
                self.assertIn("HTTP 422", out)
                self.assertEqual("Review 12 is recorded" in out, route == "/tasks")

    def test_nothing_is_spent_when_the_api_would_not_take_the_task(self) -> None:
        fake = Fake(self.work, [result()], [{"holds": True}])
        fake.sources = ["manual"]
        code, out, _ = self.go("watcher", "--live", fake=fake)
        self.assertEqual((code, fake.sessions, fake.posted("/runs")), (1, [], []))
        self.assertIn("nothing was spent", out)

    def test_a_re_run_never_reviews(self) -> None:
        code, _, fake = self.go("watcher", "--live", environ={"GITHUB_RUN_ATTEMPT": "2"})
        self.assertEqual((code, fake.sessions), (1, []))

    def test_a_recorded_review_is_filed_without_a_model_call(self) -> None:
        fake = Fake(self.work, [], [])
        fake.reviews = [{"id": 9, "recorded_at": "2026-12-23T19:33:59.123456Z", "last_commit": "b" * 40,
                         "cost_usd": 1.25, "results": [result(), result("improvement")]},
                        {"id": 3, "results": []}]
        code, out, _ = self.go("file", "watcher", fake=fake)
        self.assertEqual((code, fake.sessions, fake.posted("/runs")), (0, [], []))
        task = fake.posted("/tasks")[0]
        self.assertEqual(task["external_id"], "codebase-review.watcher.9")
        self.assertIn("23 December 2026", task["draft"]["title"])
        self.assertIn("$1.25", task["draft"]["body"])
        self.assertIn("2 listed", out)

    def test_filing_with_no_recorded_review_says_so(self) -> None:
        code, out, fake = self.go("file", "watcher")
        self.assertEqual((code, fake.posted("/tasks")), (1, []))
        self.assertIn("no codebase review of watcher", out)

    def test_an_unexpected_error_is_reported_by_its_kind(self) -> None:
        fake = Fake(self.work, [result()], [{"holds": True}])
        with mock.patch.object(cr, "keep", side_effect=ValueError(SECRET)):
            code, out, _ = self.go("watcher", "--live", fake=fake)
        self.assertEqual(code, 1)
        self.assertIn("ValueError", out)

    def test_earlier_results_and_their_outcomes_reach_both_sessions(self) -> None:
        outcomes = self.work / "standards/codebase-reviews/watcher.md"
        outcomes.parent.mkdir(parents=True)
        outcomes.write_text("## Review 7\n\n- 1: turned down, by design\n")
        fake = Fake(self.work, [], [])
        fake.reviews = [{"id": 7, "recorded_at": "2026-12-01T00:00:00Z", "results": [result()]}]
        self.go("watcher", "--live", fake=fake)
        text = (self.work / "previous.md").read_text()
        self.assertIn("## Review 7 (2026-12-01)", text)
        self.assertIn(f"1. {SECRET} title", text)
        self.assertIn("turned down, by design", text)
        self.assertIn("previous.md", cr.LOOK)
        self.assertIn("previous.md", cr.CHECK)

    # ── the month's repositories ──

    def month(self, last: dict[str, int], outcomes: dict[str, str], limit: int):
        folder = self.work / "standards/codebase-reviews"
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in outcomes.items():
            (folder / f"{name}.md").write_text(text)
        services = [{"id": n, "status": "active", "goal": "g", "working_when": "w"} for n in "abcd"]
        catalog = {"services": [*services, {"id": "old", "status": "archived"}, {"id": "aimless", "status": "active"}]}
        return cr.month_of(catalog, last, folder, limit)

    def test_the_month_takes_the_never_reviewed_then_the_longest_ago(self) -> None:
        done = {n: f"# {n}\n\n## Review {i}\n" for n, i in (("c", 5), ("a", 9))}
        self.assertEqual(self.month({"old": 1, "c": 5, "a": 9, "ecosystem": 10}, done, 3), (["b", "d", "c"], []))

    def test_one_whose_last_review_has_no_outcome_is_passed_over_and_takes_no_place(self) -> None:
        last = {"c": 5, "a": 9, "b": 12, "d": 13}
        done = {"c": "## Review 4\n## Review 55\n", "a": "## Review 9\n", "b": "## Review 12\n"}
        self.assertEqual(self.month(last, done, 2), (["a", "b"], ["c"]))

    def test_the_choice_goes_to_the_workflow_and_a_limit_of_none_takes_none(self) -> None:
        output = self.work / "output"
        for limit, chosen in (("4", ["watcher"]), ("", [])):
            fake = Fake(self.work, [], [])
            output.write_text("")
            code, out, _ = self.go("choose", fake=fake, environ={
                "REVIEW_CODEBASE_REPOSITORIES_MONTHLY": limit, "GITHUB_OUTPUT": str(output)})
            self.assertEqual((code, fake.sessions), (0, []))
            self.assertEqual(json.loads(output.read_text().partition("=")[2]), chosen)
            self.assertIn("This month", out)

    def test_a_named_repository_is_checked_and_asks_the_api_nothing(self) -> None:
        output = self.work / "output"
        code, _, fake = self.go("choose", "watcher", environ={"GITHUB_OUTPUT": str(output)})
        self.assertEqual((code, fake.calls), (0, []))
        self.assertEqual(json.loads(output.read_text().partition("=")[2]), ["watcher"])
        self.assertEqual(self.go("choose", "old")[0], 1)

    # ── the ecosystem ──

    def test_the_ecosystem_comes_first_once_every_repository_had_its_turn(self) -> None:
        catalog = {"services": [{"id": n, "status": "active", "goal": "g", "working_when": "w"} for n in "ab"]}
        for last, done in (({"a": 1, "b": 2}, True), ({"a": 1}, False), ({}, False),
                           ({"a": 1, "ecosystem": 3, "b": 4}, False), ({"ecosystem": 3, "b": 4, "a": 5}, True)):
            self.assertEqual(cr.cycle_done(catalog, last), done, last)
        self.assertFalse(cr.cycle_done({"services": []}, {}))

    def test_the_month_that_ends_a_cycle_starts_with_the_ecosystem(self) -> None:
        output = self.work / "output"
        folder = self.work / "standards/codebase-reviews"
        folder.mkdir(parents=True)
        (folder / "watcher.md").write_text("## Review 4\n")
        fake = Fake(self.work, [], [])
        fake.last = [{"scope": "watcher", "review_id": 4}]
        self.go("choose", fake=fake, environ={"REVIEW_CODEBASE_REPOSITORIES_MONTHLY": "7",
                                              "GITHUB_OUTPUT": str(output)})
        self.assertEqual(json.loads(output.read_text().partition("=")[2]), ["ecosystem", "watcher"])

    def whole(self) -> None:
        """Every repository in code/, each under its name."""
        (self.work / "code").rename(self.work / "watcher")
        (self.work / "code").mkdir()
        (self.work / "watcher").rename(self.work / "code/watcher")
        (self.work / "code/watcher/README.md").write_text("Read me.\n" * 40)
        REAL_RUN(["git", "-C", str(self.work / "code/watcher"), "add", "-A"], check=True)

    def test_an_ecosystem_dry_run_counts_what_it_starts_from(self) -> None:
        self.whole()
        code, out, fake = self.go("ecosystem")
        self.assertEqual((code, fake.sessions), (0, []))
        self.assertIn("The ecosystem: 3 files, starting from about 90 tokens", out)

    def test_an_ecosystem_review_is_an_assessment_and_suggestions(self) -> None:
        self.whole()
        suggestion = result("suggestion", 70, lens="overlap")
        fake = Fake(self.work, [suggestion, result("finding", 90)], [{"holds": True}, {"holds": True}])
        fake.assessment = f"{SECRET} stands well."
        fake.reviews = [{"id": 7, "recorded_at": "2026-12-01T00:00:00Z", "results": [result()]}]
        code, _, _ = self.go("ecosystem", "--live", fake=fake)
        self.assertEqual(code, 0)
        look, check = fake.sessions[0][1], fake.sessions[1][1]
        for lens in cr.ECOSYSTEM_LENSES:
            self.assertIn(f"- {lens}: ", look)
        self.assertIn("## watcher\n\nGoal: Work starts by itself.", look)
        self.assertIn("a decision in\n  code/ecosystem-standards/docs/decisions/", check)
        self.assertIn("# watcher", (self.work / "repository-reviews.md").read_text())
        run = fake.posted("/runs")[0]
        self.assertEqual((run["repository"], run["last_commit"]), ("ecosystem", None))
        self.assertEqual([(r["kind"], r["lens"]) for r in run["results"]], [("suggestion", "overlap")])
        draft = fake.posted("/tasks")[0]["draft"]
        text = {s["label"]: s["text"] for s in draft["sections"]}
        self.assertEqual(list(text), ["Assessment", "Suggestions", "Left out", "Covered"])
        self.assertEqual(text["Assessment"], f"{SECRET} stands well.")
        self.assertIn("2 found, 1 listed", text["Left out"])
        self.assertIn("Go through the ecosystem's codebase review", draft["title"])
        self.assertIn("an ADR, a changed goal", draft["done_when"])

    def test_the_second_looks_assessment_replaces_the_first(self) -> None:
        found = {"assessment.json": {"assessment": "first"}, "001.json": result()}
        self.assertEqual(cr.assessment_of(found, {"assessment.json": {"assessment": "corrected"}}), "corrected")
        self.assertEqual(list(found), ["001.json"])
        self.assertEqual(cr.assessment_of({}, {}), "")

    # ── what is kept ──

    @staticmethod
    def keep(results: dict, verdicts: dict, *limits: int) -> cr.Kept:
        """keep(), each verdict naming its own result unless it says otherwise."""
        named = {n: {"of": results[n]["title"], **v} for n, v in verdicts.items()}
        return cr.keep(results, named, dict(zip(cr.KINDS, limits, strict=True)), cr.LENSES)

    def test_the_most_important_are_kept_not_the_first(self) -> None:
        results = {f"{n}.json": result(importance=99 - n) for n in range(5)}
        verdicts = {f"{n}.json": {"holds": True, "importance": n} for n in range(5)}
        kept = self.keep(results, verdicts, 2, 1)
        # By the second look's weighing, over everything found.
        self.assertEqual([r["title"][-2:] for r in kept.results], ["95", "96"])
        self.assertEqual(kept.over, 3)

    def test_what_does_not_hold_up_or_was_not_checked_is_left_out_and_counted(self) -> None:
        results = {"1.json": result(), "2.json": result(), "3.json": result(), "4.json": result("praise")}
        verdicts = {"1.json": {"holds": True}, "2.json": {"holds": False}, "4.json": {"holds": True}}
        kept = self.keep(results, verdicts, 10, 3)
        self.assertEqual((len(kept.results), kept.dropped, kept.unchecked), (1, 2, 1))
        said = cr.left_out(kept)
        self.assertIn("4 found, 1 listed", said)
        self.assertIn("1 the second look did not reach", said)

    def test_a_verdict_that_names_another_result_is_not_used(self) -> None:
        results = {"1.json": result(title="Every sweep lists Drive three times"),
                   "2.json": result(title="Migration tools ship in the package")}
        verdicts = {"1.json": {"holds": True, "of": "Migration tools ship in the package", "detail": "Wrong"},
                    "2.json": {"holds": True, "of": "Migration tools ship in the package."}}
        kept = self.keep(results, verdicts, 5, 5)
        self.assertEqual([r["title"] for r in kept.results], ["Migration tools ship in the package"])
        self.assertEqual(kept.unchecked, 1)

    def test_a_true_result_that_needs_nothing_done_is_left_out(self) -> None:
        kept = self.keep({"1.json": result(), "2.json": result()},
                         {"1.json": {"holds": True, "change": False}, "2.json": {"holds": True, "change": True}}, 5, 5)
        self.assertEqual((len(kept.results), kept.dropped), (1, 1))

    def test_a_correction_replaces_the_text_and_long_text_is_cut(self) -> None:
        kept = self.keep({"1.json": result(detail="d" * 9000, path="code/src/b.py", line="x")},
                       {"1.json": {"holds": True, "title": "Corrected"}}, 1, 1)
        only = kept.results[0]
        self.assertEqual((only["title"], only["path"], len(only["detail"])),
                         ("Corrected", "src/b.py", cr.MAX_DETAIL))
        self.assertNotIn("line", only)

    def test_a_full_task_fits_the_request(self) -> None:
        full = {"kind": "finding", "lens": "industry practice", "title": "t" * cr.MAX_TITLE,
                "detail": "d" * cr.MAX_DETAIL, "path": "p" * 100, "line": 1}
        request = cr.task_request("watcher", "a" * 40, 1, [full] * 10, "l", "c", 1.0,
                                  datetime(2027, 1, 5, tzinfo=UTC))
        draft = request["draft"]
        self.assertLess(max(len(s["text"]) for s in draft["sections"]), 20_000)
        self.assertLess(len(draft["done_when"]), 1000)
        self.assertEqual(draft["title"], "Go through watcher's codebase review of 5 January 2027")

    def test_a_timed_out_session_costs_what_its_messages_used(self) -> None:
        path = self.work / "t.jsonl"
        message = {"type": "assistant", "message": {"id": "a", "usage": {"input_tokens": 500_000}, "content": []}}
        path.write_text(json.dumps(message) + "\n" + json.dumps(message) + "\n{cut")
        session = cr.session_result(path, self.work / "code", PRICE, timed_out=True)
        self.assertEqual((session.ended, session.cost), ("time", 1.0))


if __name__ == "__main__":
    unittest.main()
