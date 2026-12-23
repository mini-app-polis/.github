"""Tests for scripts/harvest.py: the coding standards harvest.

GitHub, the API and the model are replaced; nothing reaches the network.

Run with:
    python3 scripts/test_harvest.py
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import harvest  # noqa: E402

PRICE = {"input": 2.0, "output": 10.0, "cache_write": 2.5, "cache_read": 0.1}
ENV = {
    "REVIEW_MODELS": json.dumps({"harvest": "large"}),
    "REVIEW_MODEL_PRICES": json.dumps({"large": PRICE}),
    "REVIEW_BUDGET_PER_HARVEST_USD": "1",
    "REVIEW_BUDGET_MONTHLY_USD": "10",
    "ANTHROPIC_API_KEY": "m",
    "API_KEY": "k",
    "API_URL": "https://api.test",
}

POINTS = [
    {"source": "review", "text": "Name the retry count; 3 is a magic number.", "url": "u0", "resolved": True},
    {"source": "review", "text": "Another unnamed constant: 60.", "url": "u1", "resolved": True},
    {"source": "remember", "text": "Prefer early returns over nested ifs", "url": "u2"},
    {"source": "remember", "text": "Comments explain why, not what", "url": "u3"},
    {"source": "inbox", "text": "Keep functions under a screen long.", "url": "u4"},
]


class Harvest(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        self.calls: list[tuple[str, str, object]] = []

    def write_points(self, rejected: list[str]) -> Path:
        path = self.dir / "points.json"
        path.write_text(json.dumps({"points": POINTS, "rejected": rejected}))
        return path

    def fake_http(self, method, url, *, headers=None, body=None, timeout=60):
        self.calls.append((method, url, body))
        if url.endswith("/v1/reviews/spend"):
            return {"data": {"cost_usd": 0}}
        if url.endswith("/v1/messages"):
            return {
                "content": [{"type": "tool_use", "name": "propose_candidates", "input": {"candidates": [
                    {"title": "Name constants", "description": "Give numbers names.",
                     "check_notes": "LLM CHECK.\nFlag bare numbers.", "points": [0, 1]}]}}],
                "usage": {"input_tokens": 1000, "output_tokens": 200},
            }
        return {}

    def propose(self, *extra: str, rejected: list[str] | None = None) -> dict:
        out = self.dir / "candidates.json"
        with mock.patch.dict(os.environ, ENV, clear=True), \
             mock.patch.object(harvest, "http", self.fake_http), \
             mock.patch("review.http", self.fake_http), \
             redirect_stdout(io.StringIO()):
            self.assertEqual(harvest.main(["propose", str(self.write_points(rejected or [])),
                                           "--out", str(out), *extra]), 0)
        return json.loads(out.read_text())

    def test_the_dry_run_makes_no_model_call_and_no_write(self) -> None:
        result = self.propose()
        self.assertFalse(result["live"])
        self.assertFalse([u for _, u, _ in self.calls if "messages" in u])
        self.assertFalse([c for c in self.calls if c[0] == "POST"])

    def test_every_remember_reply_is_carried_in_the_owners_words(self) -> None:
        titles = [c["title"] for c in self.propose()["candidates"]]
        self.assertEqual(titles, ["Prefer early returns over nested ifs", "Comments explain why, not what"])

    def test_a_candidate_matching_a_recorded_rejection_is_dropped(self) -> None:
        titles = [c["title"] for c in self.propose(rejected=["Prefer early returns over nested if statements"])["candidates"]]
        self.assertEqual(titles, ["Comments explain why, not what"])

    def test_a_live_run_makes_one_call_per_batch_and_records_a_harvest(self) -> None:
        result = self.propose("--live")
        self.assertTrue(result["grouped"])
        self.assertEqual(len([u for _, u, _ in self.calls if u.endswith("/v1/messages")]), 1)
        grouped = [c for c in result["candidates"] if c["title"] == "Name constants"][0]
        self.assertEqual(grouped["evidence"], ["u0", "u1"])
        record = [b for m, u, b in self.calls if m == "POST" and u.endswith("/v1/reviews/runs")][0]
        self.assertEqual((record["kind"], record["outcome"]), ("harvest", "reviewed"))
        self.assertNotIn("pull_request", record)
        self.assertAlmostEqual(record["cost_usd"], (1000 * 2 + 200 * 10) / 1e6)

    def test_a_zero_harvest_budget_carries_only_remember_candidates(self) -> None:
        with mock.patch.dict(ENV, {"REVIEW_BUDGET_PER_HARVEST_USD": "0"}):
            result = self.propose("--live")
        self.assertTrue(result["live"])
        self.assertFalse(result["grouped"])
        self.assertFalse([u for _, u, _ in self.calls if "messages" in u])
        self.assertEqual(len(result["candidates"]), 2)

    def test_rejections_are_read_from_the_bullets(self) -> None:
        text = "# Rejected\n\nIntro.\n\n- Name constants: too noisy\n- Short functions: subjective\n"
        self.assertEqual(harvest.rejected_titles(text), ["Name constants", "Short functions"])

    def test_an_accepted_finding_and_the_reviewers_replies_are_not_points(self) -> None:
        bot, owner = {"login": harvest.REVIEWER_LOGIN}, {"login": "me"}
        comments = [
            {"id": 1, "user": bot, "body": "Name it."},
            {"id": 2, "user": bot, "body": "The cap is unnamed."},
            {"id": 3, "user": bot, "in_reply_to_id": 2, "body": "**ACCEPTED**: the cap is meant"},
            {"id": 4, "user": bot, "in_reply_to_id": 1, "body": "**FIXED** in https://pr/9: named it"},
            {"id": 5, "user": owner, "in_reply_to_id": 1, "body": "Agreed."},
        ]
        with mock.patch.object(harvest, "resolved_threads", lambda *a: {1: True, 2: True}), \
             mock.patch.object(harvest, "gh_get", lambda path: comments if "/pulls/" in path else []):
            points = harvest.points_from_pull_request("o/r", 7, "me")
        self.assertEqual([(p["source"], p["text"]) for p in points], [("review", "Name it."), ("owner", "Agreed.")])

    def test_owner_commands_are_not_points(self) -> None:
        self.assertEqual(harvest.owner_point("/reviewer fix it", "u"), [])
        self.assertEqual(harvest.owner_point("remember: no magic numbers", "u")[0]["source"], "remember")

    def test_candidates_are_appended_as_rules_with_the_next_ids(self) -> None:
        standards = self.dir / "repo"
        (standards / "coding-standards").mkdir(parents=True)
        rules = standards / "coding-standards" / "general.yaml"
        rules.write_text("standards:\n  - id: CODE-013\n    title: x\n")
        candidates = self.dir / "c.json"
        candidates.write_text(json.dumps({"candidates": [
            {"title": "Name constants", "description": "Give numbers names.",
             "check_notes": "Flag bare numbers.", "evidence": ["u0"]}]}))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(harvest.main(["write-rules", str(candidates), "--standards-dir", str(standards)]), 0)
        text = rules.read_text()
        self.assertIn("- id: CODE-014", text)
        self.assertIn("LLM CHECK.\n      Flag bare numbers.", text)
        self.assertIn("u0", (self.dir / "harvest-pr.md").read_text())


if __name__ == "__main__":
    unittest.main()
