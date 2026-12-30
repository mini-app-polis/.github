"""Unit tests for scripts/review.py. No network: every request is replaced.

Run by the self-test, and by hand:

    python3 scripts/test_review.py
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
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

import review  # noqa: E402

REPO = "mini-app-polis/watcher-cog"
HEAD = "b" * 40
LAST = "a" * 40
PRICE = {"input": 2.0, "output": 10.0, "cache_write": 2.5, "cache_read": 0.1}


def pr(base: str, head: str, *, draft: bool = False, repo: str = REPO, body: str = "") -> dict:
    return {
        "number": 7,
        "draft": draft,
        "body": body,
        "base": {"ref": base},
        "head": {"ref": head, "sha": HEAD, "repo": {"full_name": repo}},
    }


def changed(name: str, patch: str = "@@ -1 +1 @@\n-a\n+b") -> dict:
    return {"filename": name, "status": "modified", "patch": patch}


class Classify(unittest.TestCase):
    def test_promote_and_agent_pull_requests(self) -> None:
        self.assertEqual(review.classify(pr("main", "dev"), REPO), "promote")
        self.assertEqual(review.classify(pr("dev", "agent/mini-1-abc"), REPO), "agent")

    def test_an_agent_pull_request_is_one_draft_or_not(self) -> None:
        self.assertEqual(review.classify(pr("dev", "agent/x", draft=True), REPO), "agent")

    def test_others_are_not(self) -> None:
        for case in (
            pr("dev", "feature"),
            pr("main", "dev", repo="someone/fork"),
            pr("main", "release"),
        ):
            with self.subTest(case=case["head"]["ref"]):
                self.assertIsNone(review.classify(case, REPO))


class FreeFilter(unittest.TestCase):
    def test_lockfiles_generated_and_release_files_are_skipped(self) -> None:
        files = [changed("uv.lock"), changed("facts.json"), changed("CHANGELOG.md"), changed("web/pnpm-lock.yaml")]
        self.assertIsNotNone(review.skip_reason(files))

    def test_documentation_is_skipped(self) -> None:
        self.assertIsNotNone(review.skip_reason([changed("README.md"), changed("docs/decisions/ADR-0001.md")]))

    def test_a_dependency_bump_in_a_manifest_is_skipped(self) -> None:
        patch = (
            '@@ -8,3 +8,3 @@\n dependencies = [\n-  "miniapppolis-common-utils>=9.18.1,<10",\n'
            '+  "miniapppolis-common-utils>=9.18.2,<10",\n ]'
        )
        self.assertIsNotNone(review.skip_reason([changed("pyproject.toml", patch), changed("uv.lock")]))
        npm = '@@ -3 +3 @@\n-    "astro": "^5.1.0",\n+    "astro": "^5.2.0",'
        self.assertIsNotNone(review.skip_reason([changed("package.json", npm)]))
        version = '@@ -2 +2 @@\n-version = "1.2.3"\n+version = "1.2.4"'
        self.assertIsNotNone(review.skip_reason([changed("pyproject.toml", version)]))

    def test_code_is_reviewed(self) -> None:
        self.assertIsNone(review.skip_reason([changed("uv.lock"), changed("src/app/main.py")]))

    def test_a_manifest_change_beyond_dependencies_is_reviewed(self) -> None:
        patch = '@@ -20 +20,2 @@\n [tool.pytest.ini_options]\n+addopts = "-x"'
        self.assertIsNone(review.skip_reason([changed("pyproject.toml", patch)]))

    def test_a_manifest_without_a_text_diff_is_reviewed(self) -> None:
        self.assertIsNone(review.skip_reason([{"filename": "package.json", "status": "modified"}]))


class DiffLines(unittest.TestCase):
    def test_added_and_context_lines_take_comments(self) -> None:
        patch = "@@ -10,4 +10,5 @@\n keep\n-old\n+new\n+added\n keep2\n@@ -40 +41 @@\n+far"
        self.assertEqual(review.right_lines(patch), {10, 11, 12, 13, 41})

    def test_the_diff_sent_numbers_the_lines_comments_may_take(self) -> None:
        patch = "@@ -10,3 +10,3 @@\n keep\n-old\n+new\n keep2"
        self.assertEqual(
            review.numbered_patch(patch),
            "@@ -10,3 +10,3 @@\n   10  keep\n      -old\n   11 +new\n   12  keep2",
        )


class Standards(unittest.TestCase):
    def read(self, response) -> tuple[str, str]:
        out = io.StringIO()
        with mock.patch.object(review, "http", lambda *a, **k: response), redirect_stdout(out):
            text = review.standards_text("https://api.example/v1/standards/catalog")
        return text, out.getvalue()

    def test_the_instructions_are_read_from_the_apis_envelope(self) -> None:
        text, out = self.read({"data": {"reviewer_instructions": "# Rules\n"}, "meta": {}})
        self.assertEqual(text, "# Rules\n")
        self.assertEqual(out, "")

    def test_a_catalog_without_instructions_warns(self) -> None:
        text, out = self.read({"data": {"rules": []}, "meta": {}})
        self.assertEqual(text, "")
        self.assertIn("::warning::", out)


class CallModel(unittest.TestCase):
    CONTEXT = review.Context(prefix="instructions", rest="the diff", paths=[])
    REFUSED = (
        'POST https://api.anthropic.com/v1/messages: HTTP 400 {"type":"error","error":'
        '{"type":"invalid_request_error","message":"tool_choice: type \\"tool\\" and '
        '\\"any\\" are not supported for this model."}}'
    )

    def call(self, answers: list) -> list[dict]:
        sent: list[dict] = []

        def fake_http(method, url, *, headers=None, body=None, timeout=60):
            sent.append(json.loads(json.dumps(body)))
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        with mock.patch.object(review, "http", fake_http):
            self.result = review.call_model(key="k", model="m", context=self.CONTEXT, max_output=10)
        return sent

    def test_a_model_that_accepts_forcing_is_forced_to_post_review(self) -> None:
        sent = self.call([{"content": []}])
        self.assertEqual([b["tool_choice"] for b in sent], [{"type": "tool", "name": "post_review"}])

    def test_a_model_that_refuses_forcing_is_asked_again_with_auto(self) -> None:
        sent = self.call([review.Failure(self.REFUSED), {"content": ["the review"]}])
        self.assertEqual(
            [b["tool_choice"] for b in sent],
            [{"type": "tool", "name": "post_review"}, {"type": "auto"}],
        )
        self.assertEqual(self.result, {"content": ["the review"]})

    def test_any_other_failure_is_not_retried(self) -> None:
        with self.assertRaises(review.Failure):
            self.call([review.Failure("POST https://api.anthropic.com/v1/messages: HTTP 529 overloaded")])


class Task(unittest.TestCase):
    def test_the_headings_agent_pull_requests_carry(self) -> None:
        body = "Opened by the agent.\n\n### Done when\n\nIt works.\n\n### Constraints\n\nNone here.\n\n### The agent's summary\n\nDid it."
        self.assertEqual(review.task_sections(body), {"Done when": "It works.", "Constraints": "None here."})
        self.assertEqual(review.task_sections(""), {"Done when": "", "Constraints": ""})


class Cost(unittest.TestCase):
    def test_estimate_is_the_cached_prefix_the_rest_and_the_output_limit(self) -> None:
        # 4000 chars = 1000 tokens each side; 1000 output tokens.
        self.assertAlmostEqual(review.estimate_cost(4000, 4000, 1000, PRICE), (2500 + 2000 + 10000) / 1e6)

    def test_usage_cost(self) -> None:
        usage = {"input_tokens": 1000, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 1000, "output_tokens": 100}
        self.assertAlmostEqual(review.usage_cost(usage, PRICE), (2000 + 2500 + 100 + 1000) / 1e6)

    def test_a_zero_budget_skips_every_review(self) -> None:
        self.assertIn("budget is 0", review.cap_reason("agent", 0.01, 0, 20, 0))
        self.assertIn("budget is 0", review.cap_reason("promote", 0.01, 0.5, 0, 0))

    def test_over_the_per_review_cap(self) -> None:
        self.assertIn("per-review cap", review.cap_reason("promote", 0.6, 0.5, 20, 0))

    def test_promotes_stop_one_review_short_and_agents_still_run(self) -> None:
        self.assertIsNone(review.cap_reason("promote", 0.1, 0.5, 20, 19.0))
        self.assertIn("monthly cap", review.cap_reason("promote", 0.1, 0.5, 20, 19.5))
        self.assertIsNone(review.cap_reason("agent", 0.1, 0.5, 20, 19.5))
        self.assertIn("monthly cap", review.cap_reason("agent", 0.1, 0.5, 20, 19.95))


class Compose(unittest.TestCase):
    review_input = {
        "summary": "Adds a retry.",
        "objective": {"verdict": "met", "notes": "Every item done."},
        "walkthrough": [{"path": "src/a.py", "summary": "retry | loop"}],
        "findings": [
            {"path": "src/a.py", "line": 12, "severity": "WARN", "rule": "CODE-001", "message": "Name it.", "suggestion": "retries = 3"},
            {"path": "src/a.py", "line": 14, "start_line": 12, "severity": "ERROR", "rule": "general", "message": "Leaks."},
            {"path": "src/a.py", "line": 99, "severity": "ERROR", "rule": "general", "message": "Not in the diff."},
            {"path": "src/a.py", "line": 12, "severity": "INFO", "rule": "general", "message": "Filtered."},
        ],
    }

    def compose(self, **kw):
        defaults = dict(kind="agent", allowed={"ERROR", "WARN"}, lines={"src/a.py": {12, 13, 14}}, failing=["unit"], reviewed_from=None)
        defaults.update(kw)
        return review.compose(self.review_input, **defaults)

    def test_inline_comments_with_severity_rule_and_suggestion(self) -> None:
        self.review_input = {**self.review_input, "findings": [
            {"path": "src/a.py", "line": 12, "severity": "ERROR", "rule": "CODE-001", "message": "Name it.", "suggestion": "retries = 3"},
            *self.review_input["findings"][1:],
        ]}
        body, comments = self.compose()
        self.assertEqual(len(comments), 3)
        self.assertEqual(comments[0]["line"], 12)
        self.assertIn("**ERROR** · CODE-001", comments[0]["body"])
        self.assertIn("```suggestion\nretries = 3\n```", comments[0]["body"])
        self.assertEqual((comments[1]["start_line"], comments[1]["line"]), (12, 14))
        self.assertNotIn("Filtered.", body + json.dumps(comments))

    def test_every_severity_posted_is_a_thread(self) -> None:
        body, comments = self.compose(allowed={"ERROR", "WARN", "INFO"})
        self.assertEqual([c["body"].split(" ")[0] for c in comments],
                         ["**WARN**", "**ERROR**", "**ERROR**", "**INFO**"])
        self.assertIn("```suggestion\nretries = 3\n```", comments[0]["body"])
        self.assertNotIn("Name it.", body)
        self.assertIn("each open thread holds the promote", body)

    def test_a_finding_outside_the_diff_is_a_file_thread_that_keeps_its_suggestion(self) -> None:
        self.review_input = {**self.review_input, "findings": [
            {"path": "src/a.py", "line": 99, "start_line": 98, "severity": "ERROR", "rule": "general",
             "message": "Not in the diff.", "suggestion": "x = 1\ny = 2"},
        ]}
        body, comments = self.compose()
        self.assertEqual(comments, [{
            "path": "src/a.py", "subject_type": "file",
            "body": "**ERROR** · general · lines 98-99, outside the diff\n\nNot in the diff."
                    "\n\nSuggested lines 98-99:\n\n```\nx = 1\ny = 2\n```",
        }])
        self.assertNotIn("Not in the diff.", body)
        self.assertIn("each open thread holds the promote", body)

    def test_a_finding_on_an_unchanged_file_is_a_thread_on_a_changed_one(self) -> None:
        self.review_input = {**self.review_input, "findings": [
            {"path": "src/other.py", "line": 3, "severity": "WARN", "rule": "general", "message": "Elsewhere."},
        ]}
        _, comments = self.compose()
        self.assertEqual(comments, [{
            "path": "src/a.py", "subject_type": "file",
            "body": "**WARN** · general · `src/other.py`, line 3, a file this pull request does not change"
                    "\n\nElsewhere.",
        }])

    def test_an_empty_suggestion_is_no_suggestion_block(self) -> None:
        self.review_input = {**self.review_input, "findings": [
            {"path": "src/a.py", "line": 12, "severity": "ERROR", "rule": "general", "message": "Wordy.", "suggestion": ""},
        ]}
        _, comments = self.compose()
        self.assertNotIn("```suggestion", comments[0]["body"])

    def test_no_findings_no_note_about_threads(self) -> None:
        self.review_input = {**self.review_input, "findings": []}
        body, comments = self.compose()
        self.assertEqual(comments, [])
        self.assertNotIn("holds the promote", body)

    def test_the_summary_carries_task_checks_and_walkthrough(self) -> None:
        body, _ = self.compose(reviewed_from=LAST)
        self.assertIn("**Task:** met. Every item done.", body)
        self.assertIn("**Failing checks:**\n- unit", body)
        self.assertIn("| `src/a.py` | retry / loop |", body)
        self.assertIn("Reviewed from `aaaaaaa`", body)
        self.assertNotIn("blocks nothing", body)

    def test_unreadable_checks_say_so_and_promotes_carry_no_task(self) -> None:
        body, _ = self.compose(kind="promote", failing=None)
        self.assertIn("not readable", body)
        self.assertNotIn("**Task:**", body)

    def test_findings_are_counted_by_severity(self) -> None:
        self.assertEqual(review.count(self.review_input["findings"]), {"error": 2, "warn": 1, "info": 1})


class Fakes(unittest.TestCase):
    """GitHub, the API and the model, replaced."""

    def setUp(self) -> None:
        self.env = {
            "GITHUB_REPOSITORY": REPO,
            "GITHUB_TOKEN": "t",
            "PR_NUMBER": "7",
            "API_KEY": "k",
            "API_URL": "https://api.test",
            "ANTHROPIC_API_KEY": "m",
            "REVIEW_MODELS": json.dumps({"promote": "small", "agent": "large"}),
            "REVIEW_MODEL_PRICES": json.dumps({"small": PRICE, "large": PRICE}),
            "REVIEW_BUDGET_PER_REVIEW_USD": "0.5",
            "REVIEW_BUDGET_MONTHLY_USD": "20",
            "REVIEW_MAX_OUTPUT_TOKENS": "2000",
            "REVIEW_MAX_CONTEXT_CHARS": "100000",
            "WORKSPACE": "/nonexistent",
        }
        self.calls: list[tuple[str, str, object]] = []
        self.pr = pr("main", "dev")
        self.files = [changed("src/a.py", "@@ -1,2 +1,3 @@\n a\n+b\n c")]
        self.last = None
        self.spent = 0.0
        self.severity = "WARN"
        self.extra_findings: list[dict] = []
        self.head_message = "feat: a change"
        self.threads: list[dict] = []
        self.thread_answers: list[dict] = []
        self.threads_fail = False

    def fake_http(self, method, url, *, headers=None, body=None, timeout=60):
        self.calls.append((method, url, body))
        if url.endswith("/graphql"):
            if "resolveReviewThread" in body["query"]:
                self.resolved_with = (headers or {}).get("Authorization")
                return {"data": {"resolveReviewThread": {"thread": {"isResolved": True}}}}
            if self.threads_fail:
                raise review.Failure("GraphQL: forbidden")
            return {"data": {"repository": {"pullRequest": {"reviewThreads": {"nodes": self.threads}}}}}
        if method == "POST" and url.endswith("/pulls/7/reviews"):
            return {"id": 55}
        if method == "GET" and f"/commits/{HEAD}" in url and "check-runs" not in url and not url.endswith("/status"):
            return {"commit": {"message": self.head_message}}
        if url.endswith("/pulls/7"):
            return self.pr
        if "/pulls/7/files" in url:
            return self.files
        if "last-reviewed-commit" in url:
            return {"data": {"commit": self.last}}
        if url.endswith("/v1/reviews/spend"):
            return {"data": {"cost_usd": self.spent}}
        if "standards/catalog" in url:
            return {"data": {"reviewer_instructions": "# Rules\n"}, "meta": {}}
        if "/compare/" in url:
            return {"status": "ahead", "files": self.files}
        if "check-runs" in url:
            return {"check_runs": [{"name": "unit", "conclusion": "failure"}, {"name": "pipeline / review", "conclusion": "failure"}]}
        if url.endswith("/status"):
            return {"statuses": []}
        if urlparse(url).hostname == "api.anthropic.com":
            return {
                "content": [{"type": "tool_use", "name": "post_review", "input": {
                    "summary": "Fine.", "walkthrough": [], "threads": self.thread_answers,
                    "findings": [{"path": "src/a.py", "line": 2, "severity": self.severity, "rule": "general", "asks": "change", "message": "Hm."},
                                 *self.extra_findings]}}],
                "usage": {"input_tokens": 100, "output_tokens": 50},
            }
        return {}

    def posted(self, path_end: str) -> list[object]:
        return [b for m, u, b in self.calls if m == "POST" and u.endswith(path_end)]


class Run(Fakes):
    """The run end to end."""

    def go(self) -> int:
        with mock.patch.dict(os.environ, self.env, clear=True), \
             mock.patch.object(review, "http", self.fake_http), \
             mock.patch.object(review, "file_map", lambda w: ["src/a.py"]), \
             redirect_stdout(io.StringIO()):
            return review.main(["run"])

    def test_a_promote_is_reviewed_and_recorded(self) -> None:
        self.assertEqual(self.go(), 0)
        reviews = self.posted("/pulls/7/reviews")
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["event"], "COMMENT")
        self.assertEqual(reviews[0]["comments"], [
            {"path": "src/a.py", "line": 2, "side": "RIGHT", "body": "**WARN** · general\n\nHm."}])
        self.assertIn("- unit", reviews[0]["body"])
        self.assertNotIn("pipeline / review", reviews[0]["body"])
        model_call = [b for m, u, b in self.calls if "anthropic" in u][0]
        self.assertEqual(model_call["model"], "small")
        self.assertEqual(model_call["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertIn("# Rules", model_call["system"][0]["text"])
        self.assertIn("    2 +b", model_call["messages"][0]["content"])
        record = self.posted("/v1/reviews/runs")[0]
        self.assertEqual(record["outcome"], "reviewed")
        self.assertEqual(record["last_commit"], HEAD)
        self.assertEqual(record["findings"], {"error": 0, "warn": 1, "info": 0})
        self.assertAlmostEqual(record["cost_usd"], (100 * 2 + 50 * 10) / 1e6)

    def test_a_change_and_a_question_are_posted_and_one_asking_nothing_is_dropped_and_logged(self) -> None:
        self.extra_findings = [
            {"path": "src/a.py", "line": 2, "severity": "WARN", "rule": "general", "asks": "question",
             "message": "Is the retry meant to be unbounded?"},
            {"path": "src/a.py", "line": 3, "severity": "WARN", "rule": "general", "asks": "nothing",
             "message": "No defect here; withdrawn."},
        ]
        out = io.StringIO()
        with mock.patch.dict(os.environ, self.env, clear=True), \
             mock.patch.object(review, "http", self.fake_http), \
             mock.patch.object(review, "file_map", lambda w: ["src/a.py"]), \
             redirect_stdout(out):
            self.assertEqual(review.main(["run"]), 0)
        body = json.dumps(self.posted("/pulls/7/reviews")[0])
        self.assertIn("Hm.", body)
        self.assertIn("Is the retry meant to be unbounded?", body)
        self.assertNotIn("withdrawn", body)
        self.assertIn("Dropped 1 finding(s)", out.getvalue())
        self.assertIn("No defect here; withdrawn.", out.getvalue())
        self.assertEqual(self.posted("/v1/reviews/runs")[0]["findings"], {"error": 0, "warn": 2, "info": 0})

    def test_the_schema_requires_what_a_finding_asks(self) -> None:
        item = review.REVIEW_TOOL["input_schema"]["properties"]["findings"]["items"]
        self.assertIn("asks", item["required"])
        self.assertEqual(item["properties"]["asks"]["enum"], ["change", "question", "nothing"])
        self.assertIn("withdrawn", review.INSTRUCTIONS)
        self.assertIn("from the files provided", review.INSTRUCTIONS)

    def test_askers_keeps_changes_and_questions_at_any_severity(self) -> None:
        found = [{"asks": a, "severity": s} for a in ("change", "question", "nothing") for s in ("ERROR", "INFO")]
        kept, dropped = review.askers(found + [{"severity": "WARN"}])
        self.assertEqual([f["asks"] for f in kept], ["change", "change", "question", "question"])
        self.assertEqual(len(dropped), 3)

    def fix_outputs(self) -> dict[str, str]:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            self.env.setdefault("REVIEW_BUDGET_PER_COMMAND_USD", "1")
            self.env.update(GITHUB_OUTPUT=str(out), RUNNER_TEMP=tmp,
                            REVIEW_MODELS=json.dumps({"promote": "small", "command": "fixer"}))
            self.assertEqual(self.go(), 0)
            outputs = dict(line.split("=", 1) for line in out.read_text().splitlines())
            if outputs.get("fix") == "true":
                outputs["prompt_text"] = Path(outputs["prompt"]).read_text()
            return outputs

    def test_an_error_finding_gets_a_fix_run_with_its_prompt(self) -> None:
        self.severity = "ERROR"
        outputs = self.fix_outputs()
        self.assertEqual(outputs["fix"], "true")
        self.assertEqual(outputs["model"], "fixer")
        self.assertEqual(outputs["budget"], "1.00")
        self.assertEqual(outputs["branch"], f"review-fix/7-{HEAD[:7]}")
        self.assertIn("## Finding 1: src/a.py:2", outputs["prompt_text"])
        self.assertIn("**ERROR** · general", outputs["prompt_text"])

    def test_a_warn_gets_a_fix_run_that_may_edit(self) -> None:
        outputs = self.fix_outputs()
        self.assertEqual((outputs["fix"], outputs["edit"]), ("true", "true"))
        self.assertIn("FIXED: <number>", outputs["prompt_text"])

    def test_a_head_that_is_a_review_fix_is_accepted_or_left_open_never_fixed(self) -> None:
        self.severity = "ERROR"
        self.head_message = "Merge pull request #9 from mini-app-polis/review-fix/7-abcdef0"
        outputs = self.fix_outputs()
        self.assertEqual((outputs["fix"], outputs["edit"]), ("true", "false"))
        self.assertNotIn("FIXED: <number>", outputs["prompt_text"])
        self.assertIn("ACCEPTED: <number>", outputs["prompt_text"])

    def test_a_finding_outside_the_diff_is_posted_on_its_own(self) -> None:
        self.extra_findings = [{"path": "src/a.py", "line": 90, "severity": "INFO", "rule": "general",
                                "asks": "change", "message": "Far."}]
        self.assertEqual(self.go(), 0)
        self.assertEqual(len(self.posted("/pulls/7/reviews")[0]["comments"]), 1)
        alone = self.posted("/pulls/7/comments")
        self.assertEqual([(c["commit_id"], c["path"], c["subject_type"]) for c in alone], [(HEAD, "src/a.py", "file")])

    def test_no_fix_run_past_the_monthly_cap(self) -> None:
        self.severity = "ERROR"
        self.spent = 16.0
        self.env["REVIEW_BUDGET_PER_COMMAND_USD"] = "5"
        outputs = self.fix_outputs()
        self.assertEqual(outputs["fix"], "false")
        self.assertIn("left open for the owner", self.posted("/issues/7/comments")[0]["body"])

    def test_an_agent_pull_request_is_not_reviewed(self) -> None:
        self.pr = pr("dev", "agent/x", body="### Done when\n\nShip it.\n\n### Constraints\n\nSmall.")
        self.assertEqual(self.go(), 0)
        self.assertFalse([c for c in self.calls if c[0] == "POST"])

    def test_a_dependency_only_promote_is_skipped_with_a_note_and_no_model_call(self) -> None:
        self.files = [changed("uv.lock"), changed("facts.json")]
        self.assertEqual(self.go(), 0)
        self.assertFalse([u for _, u, _ in self.calls if "anthropic" in u])
        self.assertIn("Review skipped", self.posted("/issues/7/comments")[0]["body"])
        self.assertEqual(self.posted("/v1/reviews/runs")[0]["outcome"], "skipped")

    def reported(self, code: int = 0) -> bool:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            self.env.update(GITHUB_OUTPUT=str(out), RUNNER_TEMP=tmp)
            self.assertEqual(self.go(), code)
            return out.exists() and "reported=true" in out.read_text().splitlines()

    def test_a_posted_review_and_a_skip_are_reported_to_the_finished_check(self) -> None:
        self.assertTrue(self.reported())
        self.files = [changed("uv.lock")]
        self.assertTrue(self.reported())

    def test_a_failed_model_call_fails_the_run_but_is_reported(self) -> None:
        with mock.patch.object(review, "call_model", side_effect=review.Failure("529 overloaded")):
            self.assertTrue(self.reported(code=1))
        self.assertIn("the model call failed", self.posted("/issues/7/comments")[0]["body"])

    def test_a_zero_budget_skips_with_a_comment_and_a_record(self) -> None:
        self.env["REVIEW_BUDGET_PER_REVIEW_USD"] = "0"
        self.assertEqual(self.go(), 0)
        self.assertFalse([u for _, u, _ in self.calls if "anthropic" in u])
        self.assertIn("budget is 0", self.posted("/issues/7/comments")[0]["body"])
        record = self.posted("/v1/reviews/runs")[0]
        self.assertEqual((record["outcome"], record["kind"]), ("skipped", "promote"))
        self.assertNotIn("cost_usd", record)

    def test_a_new_push_is_reviewed_from_the_last_commit(self) -> None:
        self.last = LAST
        self.assertEqual(self.go(), 0)
        self.assertTrue([u for _, u, _ in self.calls if u.endswith(f"/compare/{LAST}...{HEAD}")])
        self.assertIn("Reviewed from `aaaaaaa`", self.posted("/pulls/7/reviews")[0]["body"])

    def test_a_head_already_reviewed_is_left_alone(self) -> None:
        self.last = HEAD
        self.assertEqual(self.go(), 0)
        self.assertFalse(self.posted("/pulls/7/reviews") or self.posted("/v1/reviews/runs"))

    def test_other_pull_requests_and_a_missing_key_do_nothing(self) -> None:
        self.pr = pr("dev", "feature")
        self.assertEqual(self.go(), 0)
        self.assertFalse([c for c in self.calls if c[0] == "POST"])
        self.pr = pr("main", "dev")
        self.env["API_KEY"] = ""
        self.calls.clear()
        self.assertEqual(self.go(), 0)
        self.assertFalse([c for c in self.calls if c[0] == "POST"])

    def test_no_model_variable_skips_with_a_record(self) -> None:
        self.env["REVIEW_MODELS"] = ""
        self.assertEqual(self.go(), 0)
        self.assertIn("no model is set", self.posted("/v1/reviews/runs")[0]["reason"])


def thread(tid: str, *, author: str = "github-actions", resolved: bool = False,
           comment_id: int = 41, comments: int = 1) -> dict:
    return {"id": tid, "isResolved": resolved, "isOutdated": True, "path": "uv.lock",
            "comments": {"totalCount": comments, "nodes": [{"databaseId": comment_id, "body": "**ERROR** · general\n\nPinned to a branch.",
                                    "author": {"login": author}}]}}


class Threads(Fakes):
    """Earlier reviews' open threads: shown to the model, settled when addressed."""

    go = Run.go
    fix_outputs = Run.fix_outputs

    def test_a_rerun_fixes_the_threads_the_first_run_left_unanswered(self) -> None:
        self.last = HEAD
        self.threads = [thread("T1"), thread("T2", comments=2), thread("T3", author="kaiano"),
                        thread("T4", resolved=True)]
        outputs = self.fix_outputs()
        self.assertEqual((outputs["fix"], outputs["edit"]), ("true", "true"))
        self.assertEqual(outputs["prompt_text"].count("## Finding"), 1)
        self.assertIn("## Finding 1: uv.lock", outputs["prompt_text"])
        self.assertFalse(self.posted("/pulls/7/reviews"))

    def test_a_rerun_with_every_thread_answered_runs_and_says_nothing(self) -> None:
        self.last = HEAD
        self.threads = [thread("T1", comments=2)]
        self.assertEqual(self.fix_outputs()["fix"], "false")
        self.assertFalse(self.posted("/issues/7/comments"))

    def test_a_later_review_fixes_an_unanswered_thread_with_its_own_findings(self) -> None:
        self.threads = [thread("T1"), thread("T2", comment_id=42)]
        self.thread_answers = [{"id": "T2", "addressed": True, "note": "Gone."}]
        prompt = self.fix_outputs()["prompt_text"]
        self.assertIn("## Finding 1: src/a.py:2", prompt)
        self.assertIn("## Finding 2: uv.lock", prompt)
        self.assertEqual(prompt.count("## Finding"), 2)

    def prompt(self) -> str:
        return [b for m, u, b in self.calls if "anthropic" in u][0]["messages"][0]["content"]

    def mutations(self) -> list[object]:
        return [b for m, u, b in self.calls if u.endswith("/graphql") and "resolveReviewThread" in b["query"]]

    def test_an_addressed_thread_gets_a_reply_and_is_resolved(self) -> None:
        self.threads = [thread("T1")]
        self.thread_answers = [{"id": "T1", "addressed": True, "note": "The pin is gone."}]
        self.env["REVIEW_RESOLVE_TOKEN"] = "app"
        self.assertEqual(self.go(), 0)
        self.assertIn("## T1 · `uv.lock` (outdated", self.prompt())
        self.assertIn("Pinned to a branch.", self.prompt())
        reply = self.posted("/pulls/7/comments/41/replies")[0]
        self.assertEqual(reply["body"], f"Addressed at `{HEAD[:7]}`. The pin is gone.")
        self.assertEqual([m["variables"] for m in self.mutations()], [{"id": "T1"}])
        self.assertEqual(self.resolved_with, "Bearer app")

    def test_a_documentation_only_fix_is_reviewed_and_resolves_its_thread(self) -> None:
        self.last = LAST
        self.files = [changed("README.md")]
        self.threads = [thread("T1", comments=2)]
        self.thread_answers = [{"id": "T1", "addressed": True, "note": "The README says so now."}]
        self.env["REVIEW_RESOLVE_TOKEN"] = "app"
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.posted("/v1/reviews/runs")[0]["outcome"], "reviewed")
        self.assertEqual([m["variables"] for m in self.mutations()], [{"id": "T1"}])

    def test_a_documentation_only_change_is_skipped_once_its_threads_are_closed(self) -> None:
        self.files = [changed("README.md")]
        self.threads = [thread("T1", resolved=True), thread("T2", author="kaianolevine")]
        self.assertEqual(self.go(), 0)
        self.assertIn("Review skipped", self.posted("/issues/7/comments")[0]["body"])

    def test_a_thread_still_open_is_left_alone(self) -> None:
        self.threads = [thread("T1")]
        self.thread_answers = [{"id": "T1", "addressed": False, "note": "Still pinned."}]
        self.env["REVIEW_RESOLVE_TOKEN"] = "app"
        self.assertEqual(self.go(), 0)
        self.assertFalse(self.posted("/replies") or self.mutations())

    def test_without_the_app_token_the_reply_is_posted_and_the_thread_stays(self) -> None:
        self.threads = [thread("T1")]
        self.thread_answers = [{"id": "T1", "addressed": True, "note": "Fixed."}]
        self.assertEqual(self.go(), 0)
        self.assertTrue(self.posted("/pulls/7/comments/41/replies"))
        self.assertFalse(self.mutations())

    def test_only_the_reviews_own_unresolved_threads_are_considered(self) -> None:
        self.threads = [thread("mine"), thread("person", author="kaianolevine"),
                        thread("done", resolved=True)]
        self.thread_answers = [{"id": t, "addressed": True, "note": "x"} for t in ("mine", "person", "done")]
        self.env["REVIEW_RESOLVE_TOKEN"] = "app"
        self.assertEqual(self.go(), 0)
        self.assertNotIn("## person", self.prompt())
        self.assertEqual([m["variables"]["id"] for m in self.mutations()], ["mine"])

    def test_unreadable_threads_do_not_stop_the_review(self) -> None:
        self.threads_fail = True
        self.assertEqual(self.go(), 0)
        self.assertEqual(len(self.posted("/pulls/7/reviews")), 1)
        self.assertNotIn("Open threads", self.prompt())


class Command(Fakes):
    """The owner's chat and commands: the gate and the record."""

    def setUp(self) -> None:
        super().setUp()
        self.env["REVIEW_MODELS"] = json.dumps({"promote": "small", "agent": "large", "command": "large"})
        self.env["REVIEW_BUDGET_PER_COMMAND_USD"] = "1"
        self.out = io.StringIO()

    def gate(self) -> str:
        with mock.patch.dict(os.environ, self.env, clear=True), \
             mock.patch.object(review, "http", self.fake_http), \
             redirect_stdout(self.out):
            self.assertEqual(review.main(["command-gate"]), 0)
        return self.out.getvalue()

    def test_an_owner_command_on_a_promote_may_run_with_its_model_and_budget(self) -> None:
        out = self.gate()
        self.assertIn("run=true", out)
        self.assertIn("model=large", out)
        self.assertIn("budget=1.00", out)
        self.assertFalse([c for c in self.calls if c[0] == "POST"])

    def test_a_command_on_an_agent_pull_request_ready_for_review_may_run(self) -> None:
        self.pr = pr("dev", "agent/x", draft=False)
        self.assertIn("run=true", self.gate())

    def test_a_command_on_another_pull_request_does_nothing(self) -> None:
        self.pr = pr("dev", "feature")
        self.assertIn("run=false", self.gate())
        self.assertFalse([c for c in self.calls if c[0] == "POST"])

    def test_a_zero_command_budget_skips_with_a_comment_and_a_record(self) -> None:
        self.env["REVIEW_BUDGET_PER_COMMAND_USD"] = "0"
        self.assertIn("run=false", self.gate())
        self.assertIn("Command skipped: the command budget is 0", self.posted("/issues/7/comments")[0]["body"])
        record = self.posted("/v1/reviews/runs")[0]
        self.assertEqual((record["kind"], record["outcome"]), ("command", "skipped"))

    def test_the_monthly_cap_skips_a_command(self) -> None:
        self.spent = 19.5
        self.assertIn("run=false", self.gate())
        self.assertIn("monthly cap", self.posted("/v1/reviews/runs")[0]["reason"])

    def test_the_run_is_recorded_with_claude_codes_cost(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump([{"type": "system"}, {"type": "result", "total_cost_usd": 0.42}], f)
        self.env.update({"EXECUTION_FILE": f.name, "BUDGET": "1.00"})
        with mock.patch.dict(os.environ, self.env, clear=True), \
             mock.patch.object(review, "http", self.fake_http), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(review.main(["command-record"]), 0)
        record = self.posted("/v1/reviews/runs")[0]
        self.assertEqual((record["kind"], record["outcome"], record["cost_usd"]), ("command", "reviewed", 0.42))

    def test_a_run_with_no_reported_cost_is_recorded_at_its_budget(self) -> None:
        self.assertIsNone(review.execution_cost("/nonexistent.json"))
        self.env.update({"EXECUTION_FILE": "/nonexistent.json", "BUDGET": "1.00"})
        with mock.patch.dict(os.environ, self.env, clear=True), \
             mock.patch.object(review, "http", self.fake_http), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(review.main(["command-record"]), 0)
        self.assertEqual(self.posted("/v1/reviews/runs")[0]["cost_usd"], 1.0)


class UserAgent(unittest.TestCase):
    def test_every_request_names_the_reviewer(self) -> None:
        seen = []

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def fake_urlopen(request, timeout=None):
            seen.append(request.get_header("User-agent"))
            return Response(b"{}")

        with mock.patch.object(review.urllib.request, "urlopen", fake_urlopen):
            review.http("GET", "https://api.example.test/v1/x")
            review.text_get("https://api.example.test/v1/y")
        self.assertEqual(seen, [review.USER_AGENT, review.USER_AGENT])


class Outcomes(unittest.TestCase):
    """What a fix run says of each finding, and what its thread gets."""

    def test_the_prompt_keeps_the_owner_for_what_the_repository_does_not_settle(self) -> None:
        finding = {"path": "a.py", "line": 2, "body": "**INFO** · general\n\nIs this wanted?"}
        for edit in (True, False):
            prompt = " ".join(review.fix_prompt([finding], 7, edit=edit).split())
            self.assertIn("only asks to confirm something is wanted", prompt)
            self.assertIn("nothing in the repository settles it", prompt)
            self.assertIn("choose this for a WARN and ACCEPTED for an INFO", prompt)
            self.assertIn("an ERROR is never accepted here", prompt)

    def test_the_closing_lines_are_read_with_or_without_markdown(self) -> None:
        text = "I looked.\nFIXED: 1: renamed it\n- **ACCEPTED**: 2: the cap is meant\nNEEDS OWNER: #3: Which?\nFIXED: 9: no such"
        self.assertEqual(review.outcomes(text, 3), {
            1: ("FIXED", "renamed it"), 2: ("ACCEPTED", "the cap is meant"), 3: ("NEEDS OWNER", "Which?")})

    def test_two_outcomes_or_no_reason_is_no_outcome(self) -> None:
        self.assertEqual(review.outcomes("FIXED: 1: a\nACCEPTED: 1: b\nACCEPTED: 2:\n", 2), {})

    def test_a_comment_is_matched_to_the_thread_it_opened(self) -> None:
        body = "**WARN** · general\n\nHm."
        threads = [{"id": "T0", "comment_id": 1, "path": "b.py", "body": body},
                   {"id": "T1", "comment_id": 2, "path": "a.py", "body": body.replace("\n", "\r\n")}]
        posted = review.match_threads([{"path": "a.py", "line": 2, "body": body}, {"path": "c.py", "body": body}], threads)
        self.assertEqual([(p["severity"], p["thread_id"], p["comment_id"]) for p in posted],
                         [("WARN", "T1", 2), ("WARN", None, None)])

    def settle(self, result: str | None, *, severity: str = "WARN", token: str = "app", **env: str):
        """(the reply, the threads resolved) for one finding."""
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            findings = Path(tmp) / "findings.json"
            findings.write_text(json.dumps([{"path": "a.py", "line": 2, "body": "x", "severity": severity,
                                             "thread_id": "T1", "comment_id": 5}]))
            answer = Path(tmp) / "result.md"
            if result is not None:
                answer.write_text(result)

            def http(method, url, *, headers=None, body=None, timeout=60):
                calls.append((url, body, (headers or {}).get("Authorization")))
                return {"data": {}}

            with mock.patch.dict(os.environ, {
                "GITHUB_REPOSITORY": REPO, "GITHUB_TOKEN": "t", "PR_NUMBER": "7", "FINDINGS": str(findings),
                "RESULT": str(answer), "REVIEW_RESOLVE_TOKEN": token, **env}, clear=True), \
                    mock.patch.object(review, "http", http), redirect_stdout(io.StringIO()):
                self.assertEqual(review.main(["fix-settle"]), 0)
        replies = [b["body"] for u, b, _ in calls if u.endswith("/pulls/7/comments/5/replies")]
        resolved = [(b["variables"]["id"], auth) for u, b, auth in calls if u.endswith("/graphql")]
        self.assertEqual(len(replies), 1)
        return replies[0], resolved

    def test_fixed_names_the_pull_request_and_leaves_the_thread_to_the_next_review(self) -> None:
        reply, resolved = self.settle("FIXED: 1: renamed it", FIX_URL="https://pr/9")
        self.assertIn("**FIXED** in https://pr/9: renamed it", reply)
        self.assertEqual(resolved, [])

    def test_a_fix_that_was_not_pushed_stays_open_and_says_why(self) -> None:
        reply, resolved = self.settle("FIXED: 1: edited it", DROPPED="it touched a workflow file, which it may not")
        self.assertIn("not pushed (it touched a workflow file", reply)
        self.assertEqual(resolved, [])

    def test_an_accepted_warn_or_info_gets_its_reason_and_is_resolved_with_the_apps_token(self) -> None:
        for severity in ("WARN", "INFO"):
            reply, resolved = self.settle("ACCEPTED: 1: the cap is meant", severity=severity)
            self.assertEqual(reply, "**ACCEPTED**: the cap is meant")
            self.assertEqual([t for t, _ in resolved], ["T1"])
            self.assertIn("app", resolved[0][1])

    def test_an_error_marked_accepted_stays_open(self) -> None:
        reply, resolved = self.settle("ACCEPTED: 1: harmless", severity="ERROR")
        self.assertIn("**NEEDS OWNER**", reply)
        self.assertIn("harmless", reply)
        self.assertEqual(resolved, [])

    def test_needs_owner_asks_and_stays_open(self) -> None:
        reply, resolved = self.settle("NEEDS OWNER: 1: Which zone?")
        self.assertEqual((reply, resolved), ("**NEEDS OWNER**: Which zone?", []))

    def test_no_outcome_or_no_result_stays_open(self) -> None:
        for result in ("I ran out of turns.", None):
            reply, resolved = self.settle(result)
            self.assertIn("without an outcome", reply)
            self.assertEqual(resolved, [])


class Finished(unittest.TestCase):
    """review.yml's `finished` job: its comment step, run with a stand-in gh."""

    WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "review.yml"

    def say(self, current: str) -> str:
        """What the step comments when `current` is the promote's head now."""
        job = self.WORKFLOW.read_text().split("\n  finished:\n", 1)[1]
        block = job.split("        run: |\n", 1)[1].split("\n\n", 1)[0]
        script = "\n".join(line[10:] for line in block.splitlines())
        with tempfile.TemporaryDirectory() as tmp:
            gh = Path(tmp) / "gh"
            gh.write_text('#!/bin/sh\nif [ "$1" = api ]; then echo "$CURRENT"; '
                          'else echo "$@" > "$SAID"; fi\n')
            gh.chmod(0o755)
            said = Path(tmp) / "said"
            subprocess.run(["bash", "-e", "-c", script], check=True, capture_output=True, env={
                "PATH": f"{tmp}:{os.environ['PATH']}", "CURRENT": current, "SAID": str(said),
                "GITHUB_REPOSITORY": "o/r", "PR_NUMBER": "7", "HEAD_SHA": HEAD, "RUN_URL": "https://run"})
            return said.read_text() if said.exists() else ""

    def test_a_review_that_did_not_finish_is_said_on_the_promote(self) -> None:
        said = self.say(HEAD)
        self.assertIn("pr comment 7 -R o/r", said)
        self.assertIn(f"The review of {HEAD[:7]} did not finish", said)
        self.assertIn("https://run", said)

    def test_a_replaced_head_says_nothing(self) -> None:
        self.assertEqual(self.say("f" * 40), "")

    def test_the_check_keeps_the_name_the_ruleset_requires(self) -> None:
        text = self.WORKFLOW.read_text()
        self.assertIn("\n  finished:\n    name: finished\n    needs: review\n    if: >-\n      always() &&", text)
        pipeline = self.WORKFLOW.with_name("pipeline.yml").read_text()
        self.assertIn("\n  review:\n    needs: stages\n", pipeline)


if __name__ == "__main__":
    unittest.main(verbosity=2)
