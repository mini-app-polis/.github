#!/usr/bin/env python3
"""Review a promote pull request with one capped model call.

review.yml runs this on a pull request's run (ecosystem-standards ADR-0019):

  run
      Reviews the promote pull request (dev into main) named by the
      environment against the standards; others are not reviewed. A
      promote whose changes are only dependency updates, documentation or
      generated files is skipped with a one-line note and no model call,
      unless a thread of an earlier review is still open: the change may be
      its fix, and only a review resolves it.
      Otherwise one request to the model API, with the
      standards' reviewer instructions and the repository's file map as a
      cached prefix and the diff with the changed files in full after it,
      returns structured findings, posted as one GitHub review: each one
      a thread (on its lines with a suggestion, on its file when the lines
      are outside the diff, or on a changed file, naming the real place, when
      the promote does not change its file), which holds the promote through
      the main ruleset's conversation-resolution rule until it is resolved.
      The review's own threads still open from earlier reviews go to the
      model with the change: each one it finds addressed (fixed, or no
      longer applying) gets a reply saying so and is resolved, with the
      agent App's token (REVIEW_RESOLVE_TOKEN), since the workflow's token
      may not resolve a thread; without that token the reply alone is
      posted. A new push is reviewed only from the last commit reviewed. Before the
      call the month's spend is read from the API and the cost estimated; a
      review past a cap is skipped with a comment, and every run is recorded
      through the API.

  command-gate
      review-command.yml's first step, for a comment by the owner that
      mentions the reviewer on a pull request. On an agent or promote pull
      request it checks the per-command and monthly caps, the command model
      and the key, and writes run=true with the model and budget to
      GITHUB_OUTPUT; a command it cannot run is skipped with a comment and a
      record. On any other pull request it does nothing.

  command-record
      review-command.yml's last step: records the command run through the
      API, with the cost Claude Code reported in its execution file.

  fix-settle
      review.yml's step after a fix run: reads the one outcome the run gave
      each finding and answers its thread. FIXED names the fix pull request
      and leaves the thread to the next review, which resolves it when it
      sees the fix. ACCEPTED, for WARN and INFO, posts the reason and
      resolves the thread. NEEDS OWNER posts the question. That, an ERROR
      the run would accept, and a finding with no outcome stay open and hold
      the promote.

  fix-record
      review.yml's last step after a fix run: records it through the API as
      a command run, with the cost Claude Code reported. Whether a fix runs
      is decided at the end of `run`: when the review posted findings, under
      the command budget and the month's cap, it writes fix=true with the
      model, budget, branch and prompt to GITHUB_OUTPUT, and edit=false when
      the dev head is itself a review fix, whose findings are accepted or
      left open and never fixed again.

  estimate OWNER/REPO#N [...] --models JSON --prices JSON [--output-tokens N]
      The dry-run: for each pull request named, the kind, whether the free
      filter skips it, and the estimated tokens and cost of its review, from
      GitHub alone. No model call and no write anywhere.

Every value that sets what a review costs comes from outside the code:
models, prices and caps from the organization's variables, which Doppler
syncs, read through the environment.

  REVIEW_MODELS            {"promote": model, "agent": model,
                            "command": model}
  REVIEW_MODEL_PRICES      {model: {"input", "output", "cache_write",
                            "cache_read"}}, USD per million tokens
  REVIEW_BUDGET_PER_REVIEW_USD, REVIEW_BUDGET_MONTHLY_USD
  REVIEW_BUDGET_PER_COMMAND_USD  the cap on one chat or command run
  REVIEW_SEVERITIES        which severities are posted (default all)
  REVIEW_MAX_CONTEXT_CHARS the size cap on the diff and files sent
  REVIEW_MAX_OUTPUT_TOKENS the model's output limit

Tokens are estimated at four characters each, before the call; the cost
recorded is the one the model's usage reports.

Standard library only, so it runs on a bare runner.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import math
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SEVERITIES = ("ERROR", "WARN", "INFO")

#: What a finding may ask of the author. Only the first two are posted.
ASKS = ("change", "question", "nothing")

#: Characters per token, for the estimate made before the call.
CHARS_PER_TOKEN = 4

#: Files a promote may change and still need no review: lockfiles,
#: generated records and release files. Matched against the whole path and
#: the file name.
GENERATED = (
    "*.lock",
    "uv.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    ".terraform.lock.hcl",
    "facts.json",
    "CHANGELOG.md",
)

#: Documentation.
DOCUMENTATION = ("*.md", "*.rst", "docs/*", "*/docs/*", "LICENSE")

#: Manifests whose changed lines may be dependency or version lines only.
MANIFESTS = ("pyproject.toml", "package.json")

#: A dependency or version line in a manifest: `"pkg>=1.2,<2",`,
#: `"pkg": "^1.2.3",`, `version = "1.2.3"`, `"version": "1.2.3",`.
_DEPENDENCY_LINE = re.compile(
    r"""^\s*(
        "[A-Za-z0-9_.\-\[\],@/ ]+\s*([<>=!~^]=?|@)\s*[^"]*",?
      | "[@A-Za-z0-9_.\-/]+"\s*:\s*"[~^<>=*]?[0-9][^"]*",?
      | "?version"?\s*[=:]\s*"[0-9][^"]*",?
    )\s*$""",
    re.VERBOSE,
)

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

_SHA = re.compile(r"^[0-9a-f]{40}$")


class Failure(Exception):
    """A step failed; the message says which."""


#: Sent on every request. The API's edge refuses the default urllib agent
#: (403, error code 1010), so the reviewer names itself.
USER_AGENT = "pull-request-reviewer/1 (+https://github.com/mini-app-polis/.github)"


# ── HTTP ──────────────────────────────────────────────────────────────────


def http(method: str, url: str, *, headers: dict[str, str] | None = None,
         body: Any = None, timeout: float = 60) -> Any:
    """One JSON request. Returns the decoded body, or raises Failure."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("User-Agent", USER_AGENT)
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:500]
        raise Failure(f"{method} {url}: HTTP {exc.code} {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise Failure(f"{method} {url}: {exc}") from exc
    return json.loads(raw) if raw else None


def text_get(url: str, *, headers: dict[str, str] | None = None) -> str:
    request = urllib.request.Request(url)
    request.add_header("User-Agent", USER_AGENT)
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read().decode(errors="replace")
    except (urllib.error.URLError, TimeoutError) as exc:
        raise Failure(f"GET {url}: {exc}") from exc


class GitHub:
    def __init__(self, api: str, token: str, repository: str):
        self.api = api.rstrip("/")
        self.repository = repository
        self.headers = {"Accept": "application/vnd.github+json",
                        "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    def get(self, path: str) -> Any:
        return http("GET", f"{self.api}/repos/{self.repository}/{path}", headers=self.headers)

    def post(self, path: str, body: Any) -> Any:
        return http("POST", f"{self.api}/repos/{self.repository}/{path}",
                    headers=self.headers, body=body)

    def patch(self, path: str, body: Any) -> Any:
        return http("PATCH", f"{self.api}/repos/{self.repository}/{path}",
                    headers=self.headers, body=body)

    def graphql(self, query: str, variables: dict[str, Any]) -> Any:
        out = http("POST", f"{self.api}/graphql", headers=self.headers,
                   body={"query": query, "variables": variables})
        if (out or {}).get("errors"):
            raise Failure(f"GraphQL: {out['errors']}")
        return (out or {}).get("data") or {}

    def pages(self, path: str, limit: int = 30) -> list[Any]:
        out: list[Any] = []
        sep = "&" if "?" in path else "?"
        for page in range(1, limit + 1):
            batch = self.get(f"{path}{sep}per_page=100&page={page}")
            out.extend(batch)
            if len(batch) < 100:
                break
        return out


class Api:
    """The fleet API's review records, as the reviewer machine."""

    def __init__(self, base: str, key: str):
        self.base = base.rstrip("/")
        self.headers = {"Authorization": f"Bearer {key}"}

    def spend(self) -> dict[str, Any]:
        return http("GET", f"{self.base}/v1/reviews/spend", headers=self.headers)["data"]

    def last_commit(self, repository: str, pull_request: int) -> str | None:
        query = urllib.parse.urlencode({"repository": repository, "pull_request": pull_request})
        data = http("GET", f"{self.base}/v1/reviews/last-reviewed-commit?{query}",
                    headers=self.headers)["data"]
        return data.get("commit")

    def record(self, run: dict[str, Any]) -> None:
        http("POST", f"{self.base}/v1/reviews/runs", headers=self.headers, body=run)


# ── what is reviewed ──────────────────────────────────────────────────────


def classify(pr: dict[str, Any], repository: str) -> str | None:
    """agent, promote, or None for any other pull request.

    Only a promote is reviewed; an agent pull request still answers the
    owner's commands.
    """
    base = pr["base"]["ref"]
    head = pr["head"]["ref"]
    same_repo = (pr["head"].get("repo") or {}).get("full_name") == repository
    if not same_repo:
        return None
    if base == "main" and head == "dev":
        return "promote"
    if base == "dev" and head.startswith("agent/"):
        return "agent"
    return None


def _matches(path: str, patterns: tuple[str, ...]) -> bool:
    name = path.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(name, p) for p in patterns)


def _changed_lines(patch: str) -> list[str]:
    return [
        line[1:]
        for line in patch.splitlines()
        if line[:1] in "+-" and not line.startswith(("+++", "---"))
    ]


def skip_reason(files: list[dict[str, Any]]) -> str | None:
    """Why a promote needs no review, or None when it does.

    It needs none when every changed file is a lockfile, a generated record,
    a release file or documentation, or a manifest whose changed lines are
    all dependency or version lines.
    """
    if not files:
        return "no file changes"
    for f in files:
        path = f["filename"]
        if _matches(path, GENERATED) or _matches(path, DOCUMENTATION):
            continue
        if _matches(path, MANIFESTS):
            patch = f.get("patch")
            lines = [ln for ln in _changed_lines(patch or "") if ln.strip()]
            if patch is not None and all(_DEPENDENCY_LINE.match(ln) for ln in lines):
                continue
        return None
    return "only dependency updates, documentation or generated files changed"


def right_lines(patch: str) -> set[int]:
    """Lines of the new file a review comment may sit on: the diff's added
    and context lines."""
    out: set[int] = set()
    line = 0
    for raw in (patch or "").splitlines():
        hunk = _HUNK.match(raw)
        if hunk:
            line = int(hunk.group(1))
            continue
        if not line:
            continue
        if raw.startswith("-"):
            continue
        if raw.startswith(("+", " ")):
            out.add(line)
            line += 1
    return out


def numbered_patch(patch: str) -> str:
    """The diff with each added and context line led by its line in the new
    file, so a finding names a line a comment can sit on."""
    out: list[str] = []
    line = 0
    for raw in (patch or "").splitlines():
        hunk = _HUNK.match(raw)
        if hunk:
            line = int(hunk.group(1))
            out.append(raw)
        elif line and raw.startswith(("+", " ")):
            out.append(f"{line:>5} {raw}")
            line += 1
        else:
            out.append(f"{'':>5} {raw}")
    return "\n".join(out)


def task_sections(body: str) -> dict[str, str]:
    """The Done when and Constraints an agent pull request carries."""
    out: dict[str, str] = {}
    for name in ("Done when", "Constraints"):
        match = re.search(rf"^### {name}\s*\n(.*?)(?=^### |\Z)", body or "", re.S | re.M)
        out[name] = match.group(1).strip() if match else ""
    return out


# ── cost ──────────────────────────────────────────────────────────────────


def tokens(chars: int) -> int:
    return math.ceil(chars / CHARS_PER_TOKEN)


def estimate_cost(prefix_chars: int, rest_chars: int, output_tokens: int,
                  price: dict[str, float]) -> float:
    """Upper-bound cost of one review: the prefix written to the cache, the
    rest read as input, and the output at its limit."""
    return (
        tokens(prefix_chars) * price["cache_write"]
        + tokens(rest_chars) * price["input"]
        + output_tokens * price["output"]
    ) / 1_000_000


def usage_cost(usage: dict[str, Any], price: dict[str, float]) -> float:
    return (
        usage.get("input_tokens", 0) * price["input"]
        + usage.get("cache_creation_input_tokens", 0) * price["cache_write"]
        + usage.get("cache_read_input_tokens", 0) * price["cache_read"]
        + usage.get("output_tokens", 0) * price["output"]
    ) / 1_000_000


def cap_reason(kind: str, estimate: float, per_review: float, monthly: float,
               spent: float) -> str | None:
    """Why a review may not run on cost, or None.

    A promote stops one review short of the monthly cap, so the owner's
    commands can still run when promotes alone would be skipped.
    """
    if per_review <= 0 or monthly <= 0:
        return "the review budget is 0"
    if estimate > per_review:
        return f"the estimate ${estimate:.4f} is over the per-review cap ${per_review:.2f}"
    limit = monthly if kind == "agent" else monthly - per_review
    if spent + estimate > limit:
        return f"this month's review spend ${spent:.2f} is at the monthly cap ${monthly:.2f}"
    return None


# ── the prompt and the call ───────────────────────────────────────────────

REVIEW_TOOL = {
    "name": "post_review",
    "description": "Post the review of this pull request.",
    "input_schema": {
        "type": "object",
        "required": ["summary", "walkthrough", "findings"],
        "properties": {
            "summary": {"type": "string", "description": "What the change does, in two or three sentences."},
            "objective": {
                "type": "object",
                "description": "Agent pull requests only: whether the change meets its task.",
                "required": ["verdict", "notes"],
                "properties": {
                    "verdict": {"type": "string", "enum": ["met", "partly met", "not met"]},
                    "notes": {"type": "string"},
                },
            },
            "walkthrough": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["path", "summary"],
                    "properties": {"path": {"type": "string"}, "summary": {"type": "string"}},
                },
            },
            "threads": {
                "type": "array",
                "description": "One entry per open thread from an earlier review, by its id.",
                "items": {
                    "type": "object",
                    "required": ["id", "addressed", "note"],
                    "properties": {
                        "id": {"type": "string"},
                        "addressed": {"type": "boolean", "description": "Fixed, or no longer applies, as the change shows."},
                        "note": {"type": "string", "description": "One sentence: what addressed it, or what is still missing."},
                    },
                },
            },
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["path", "line", "severity", "rule", "asks", "message"],
                    "properties": {
                        "asks": {
                            "type": "string",
                            "enum": list(ASKS),
                            "description": (
                                "What the finding asks of the author: 'change' (the message names "
                                "the change), 'question' (the message is a question only the owner "
                                "can answer), or 'nothing' (no defect, acceptable as is, noted for "
                                "awareness, withdrawn). A finding that asks for nothing is not posted."
                            ),
                        },
                        "path": {"type": "string"},
                        "line": {"type": "integer", "description": "Line in the new file."},
                        "start_line": {"type": "integer", "description": "First line, for a finding over several lines."},
                        "severity": {"type": "string", "enum": list(SEVERITIES)},
                        "rule": {"type": "string", "description": "The rule ID it rests on, or 'general'."},
                        "message": {"type": "string"},
                        "suggestion": {"type": "string", "description": "Replacement text for the lines, when the fix is a small edit."},
                    },
                },
            },
        },
    },
}

INSTRUCTIONS = """You review one pull request against the coding standards below.
Report only real problems in the changed lines, each on the line it concerns,
with the rule it rests on (a rule ID from the standards, or "general"). Do not
restate what the code does as a finding.

Every finding must ask for something: set asks to "change" and name the change
in the message, or to "question" and ask what only the owner can answer. A
finding that asks for neither (no defect, acceptable as is, no action needed,
noted for awareness, withdrawn) is not posted at any severity: leave it out.
Settle a doubt from the files provided before you post. When the files show a
suspected problem is not one, leave the finding out; do not post it and then
withdraw it in its own message.

Each line of the diff is led by its line number in the new file: use those
numbers for line and start_line. Give a suggestion for every finding whose fix
is an edit of the lines it covers. The suggestion replaces lines start_line to
line (or line alone) whole, so write every one of those lines as it should
read, with the file's indentation, and nothing else: no diff markers, no line
numbers, no fences. Leave the suggestion out only when the fix lies outside
those lines or needs a decision.

When open threads from earlier reviews are listed, answer every one in
threads, by its id: addressed when the diff or the files show it fixed or no
longer applying, otherwise not, saying what is still missing. Do not post a
finding again for a thread that is still open. Call post_review once.
"""


@dataclass
class Context:
    prefix: str
    rest: str
    paths: list[str] = field(default_factory=list)

    @property
    def chars(self) -> tuple[int, int]:
        return len(self.prefix), len(self.rest)


def build_context(*, kind: str, standards: str, file_map: list[str],
                  files: list[dict[str, Any]], read_file, body: str,
                  max_chars: int,
                  threads: list[dict[str, Any]] | None = None) -> Context:
    prefix = (
        INSTRUCTIONS
        + "\n# Coding standards\n\n" + (standards or "(none published)")
        + "\n\n# Repository files\n\n" + "\n".join(file_map)
    )
    parts: list[str] = []
    if kind == "agent":
        task = task_sections(body)
        parts.append(
            "# The task this pull request is for\n\nReview it against the task first "
            "(set objective), then against the standards.\n\n## Done when\n\n"
            + (task["Done when"] or "Not stated")
            + "\n\n## Constraints\n\n" + (task["Constraints"] or "None")
        )
    if threads:
        parts.append("# Open threads from earlier reviews\n\n" + "\n\n".join(
            f"## {t['id']} · `{t['path']}`" + (" (outdated: its lines have changed)" if t["outdated"] else "")
            + f"\n\n{t['body']}" for t in threads))
    parts.append("# Diff\n")
    for f in files:
        parts.append(f"## {f['filename']} ({f.get('status')})\n```diff\n{numbered_patch(f['patch']) if f.get('patch') else '(no text diff)'}\n```")
    used = sum(len(p) for p in parts)
    shown: list[str] = []
    # A thread's file is shown too, so whether it was addressed can be seen
    # even when this push did not change it.
    paths = [f["filename"] for f in files if f.get("status") != "removed"]
    paths += [t["path"] for t in threads or [] if t["path"] not in paths]
    for path in paths:
        content = read_file(path)
        if content is None:
            continue
        block = f"## {path}\n```\n{content}\n```"
        if used + len(block) > max_chars:
            continue
        parts.append(block if shown else "# Changed files in full\n\n" + block)
        shown.append(path)
        used += len(block)
    return Context(prefix=prefix, rest="\n\n".join(parts), paths=shown)


#: The API's refusal of a forced tool call, from a model that accepts only auto.
FORCED_TOOL_REFUSED = "tool_choice: type"


def call_model(*, key: str, model: str, context: Context, max_output: int) -> dict[str, Any]:
    """One review from the model, through post_review.

    The call forces post_review. Some models refuse a forced tool_choice; for
    those the API rejects the request before the model runs, and it is sent
    again with auto, where the instructions ask for post_review. A model that
    accepts forcing is held to it: with auto it may answer in prose instead.
    """
    body = {
        "model": model,
        "max_tokens": max_output,
        "system": [{"type": "text", "text": context.prefix, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": context.rest}],
        "tools": [REVIEW_TOOL],
        "tool_choice": {"type": "tool", "name": "post_review"},
    }

    def send() -> dict[str, Any]:
        return http(
            "POST",
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
            body=body,
            timeout=300,
        )

    try:
        return send()
    except Failure as exc:
        if FORCED_TOOL_REFUSED not in str(exc):
            raise
    body["tool_choice"] = {"type": "auto"}
    return send()


def review_input(response: dict[str, Any]) -> dict[str, Any]:
    for block in response.get("content") or []:
        if block.get("type") == "tool_use" and block.get("name") == "post_review":
            return block.get("input") or {}
    raise Failure("the model returned no review")


# ── the GitHub review ─────────────────────────────────────────────────────


def count(findings: list[dict[str, Any]]) -> dict[str, int]:
    out = {"error": 0, "warn": 0, "info": 0}
    for f in findings:
        key = str(f.get("severity", "")).lower()
        if key in out:
            out[key] += 1
    return out


def askers(findings: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The findings that ask for a change or a decision, and the rest.

    A finding is kept only when it says it asks for a change or a question;
    one that asks for nothing, or does not say, is dropped, and the caller
    logs it."""
    kept = [f for f in findings if f.get("asks") in ("change", "question")]
    return kept, [f for f in findings if f not in kept]


def compose(review: dict[str, Any], *, kind: str, allowed: set[str],
            lines: dict[str, set[int]], failing: list[str] | None,
            reviewed_from: str | None) -> tuple[str, list[dict[str, Any]]]:
    """The review body and its comments.

    Every finding becomes a thread: a line comment, with GitHub's suggestion
    block, when its lines are in the diff; otherwise a comment on the file,
    carrying the suggested lines as text, so no suggestion is dropped. One on
    a file the pull request does not change sits on the first file it does
    change, and names the real place. An empty suggestion is no suggestion:
    as a suggestion block it would delete the lines.
    """
    comments: list[dict[str, Any]] = []
    for f in review.get("findings") or []:
        severity = f.get("severity")
        if severity not in allowed:
            continue
        path, line = f.get("path"), f.get("line")
        start = f.get("start_line")
        label = f"**{severity}** · {f.get('rule') or 'general'}"
        suggestion = f.get("suggestion") or None
        valid = lines.get(path, set())
        if isinstance(line, int) and line in valid and (start is None or (start in valid and start < line)):
            text = f"{label}\n\n{f.get('message', '')}"
            if suggestion is not None:
                text += f"\n\n```suggestion\n{suggestion}\n```"
            comment = {"path": path, "line": line, "side": "RIGHT", "body": text}
            if start is not None:
                comment.update(start_line=start, start_side="RIGHT")
            comments.append(comment)
            continue
        span = f"lines {start}-{line}" if start is not None else f"line {line}"
        where = (f"{span}, outside the diff" if path in lines
                 else f"`{path}`, {span}, a file this pull request does not change")
        text = f"{label} · {where}\n\n{f.get('message', '')}"
        if suggestion is not None:
            text += f"\n\nSuggested {span}:\n\n```\n{suggestion}\n```"
        comments.append({"path": path if path in lines else next(iter(lines)),
                         "subject_type": "file", "body": text})

    out = ["## Review", "", review.get("summary", "").strip()]
    if reviewed_from:
        out += ["", f"Reviewed from `{reviewed_from[:7]}`, the last commit already reviewed."]
    objective = review.get("objective")
    if kind == "agent" and objective:
        out += ["", f"**Task:** {objective.get('verdict', '')}. {objective.get('notes', '')}".rstrip()]
    if failing is None:
        out += ["", "**Failing checks:** not readable from this run."]
    elif failing:
        out += ["", "**Failing checks:**", *[f"- {name}" for name in failing]]
    walk = review.get("walkthrough") or []
    if walk:
        out += ["", "### Walkthrough", "", "| File | Change |", "|---|---|"]
        out += [f"| `{w.get('path')}` | {str(w.get('summary', '')).replace('|', '/')} |" for w in walk]
    if comments:
        out += ["", ("_Each finding is a thread, and each open thread holds the promote. This run "
                     "fixes, accepts or hands back each one; answer what it leaves open by applying "
                     "the suggestion, pushing a fix, or resolving it (a reply saying why helps)._")]
    return "\n".join(out).strip() + "\n", comments


def post_review(gh: GitHub, number: int, head: str, body: str,
                comments: list[dict[str, Any]]) -> None:
    """The review with its line comments, then each comment on a whole file:
    GitHub takes `subject_type` on a comment of its own, not inside a review."""
    gh.post(f"pulls/{number}/reviews",
            {"commit_id": head, "body": body, "event": "COMMENT",
             "comments": [c for c in comments if "subject_type" not in c]})
    for c in comments:
        if "subject_type" in c:
            gh.post(f"pulls/{number}/comments", {"commit_id": head, **c})


#: The login the workflow's token posts as, in GraphQL and in REST.
OWN_AUTHORS = ("github-actions", "github-actions[bot]")

THREADS_QUERY = """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(last: 100) {
        nodes {
          id isResolved isOutdated path
          comments(first: 1) { totalCount nodes { databaseId body author { login } } }
        }
      }
    }
  }
}
"""

RESOLVE_MUTATION = """
mutation($id: ID!) { resolveReviewThread(input: {threadId: $id}) { thread { isResolved } } }
"""


def severity_of(body: str) -> str:
    """The severity a finding's body opens with, `**WARN** · ...`; empty when
    it does not open with one."""
    return body.split("**")[1] if body.startswith("**") else ""


def open_threads(gh: GitHub, number: int) -> list[dict[str, Any]]:
    """The review's own threads still open on the pull request; none when
    they cannot be read, so the review goes on without them."""
    owner, name = gh.repository.split("/", 1)
    try:
        data = gh.graphql(THREADS_QUERY, {"owner": owner, "name": name, "number": number})
    except Failure as exc:
        print(f"::warning::Open threads not read: {exc}")
        return []
    nodes = ((data.get("repository") or {}).get("pullRequest") or {}).get("reviewThreads", {}).get("nodes") or []
    out = []
    for node in nodes:
        first = ((node.get("comments") or {}).get("nodes") or [{}])[0]
        if node.get("isResolved") or (first.get("author") or {}).get("login") not in OWN_AUTHORS:
            continue
        body = first.get("body") or ""
        out.append({"id": node["id"], "comment_id": first.get("databaseId"), "path": node.get("path") or "",
                    "outdated": bool(node.get("isOutdated")), "body": body, "severity": severity_of(body),
                    "answered": (node.get("comments") or {}).get("totalCount", 1) > 1})
    return out


def waiting(threads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The findings of open threads nobody has answered, as a fix run takes
    them: a cap or an outage kept an earlier run from them. Any reply, a run's
    or the owner's, takes a thread out, so none is tried again and again."""
    out = []
    for t in threads:
        if not t["answered"] and t["severity"] in SEVERITIES:
            out.append({"path": t["path"], "line": None, "body": t["body"], "severity": t["severity"],
                        "thread_id": t["id"], "comment_id": t["comment_id"]})
    return out


def settle_threads(gh: GitHub, resolver: GitHub | None, number: int, head: str,
                   threads: list[dict[str, Any]], answers: list[dict[str, Any]]) -> int:
    """Reply to each open thread the review found addressed, and resolve it
    when there is a token that may. Returns how many were resolved. Never
    raises: a thread left open still holds the promote, as it should."""
    known = {t["id"]: t for t in threads}
    resolved = 0
    for answer in answers:
        thread = known.get(answer.get("id"))
        if thread is None or not answer.get("addressed"):
            continue
        note = str(answer.get("note") or "").strip()
        try:
            if thread["comment_id"]:
                gh.post(f"pulls/{number}/comments/{thread['comment_id']}/replies",
                        {"body": f"Addressed at `{head[:7]}`. {note}".strip()})
            if resolver is not None:
                resolver.graphql(RESOLVE_MUTATION, {"id": thread["id"]})
                resolved += 1
        except Failure as exc:
            print(f"::warning::Thread {thread['id']} not settled: {exc}")
    return resolved


def failing_checks(gh: GitHub, sha: str, own: str) -> list[str] | None:
    """Failed checks and statuses on the commit, by name; None when the
    run cannot read them."""
    try:
        runs = gh.get(f"commits/{sha}/check-runs?per_page=100").get("check_runs", [])
        statuses = gh.get(f"commits/{sha}/status").get("statuses", [])
    except Failure:
        return None
    names = [
        r["name"] for r in runs
        if r.get("conclusion") in ("failure", "timed_out", "cancelled", "action_required")
        and own not in r["name"]
    ]
    names += [s["context"] for s in statuses if s.get("state") in ("failure", "error")]
    return sorted(set(names))


# ── run ───────────────────────────────────────────────────────────────────


def env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def env_float(name: str) -> float:
    try:
        return float(env(name, "0"))
    except ValueError:
        return 0.0


def file_map(workspace: Path) -> list[str]:
    result = subprocess.run(["git", "-C", str(workspace), "ls-files"],
                            capture_output=True, text=True, check=False)
    return result.stdout.splitlines()


def standards_text(url: str) -> str:
    try:
        response = http("GET", url)
    except Failure as exc:
        print(f"::warning::the standards catalog could not be read ({exc}); reviewing without it")
        return ""
    catalog = response.get("data", response) if isinstance(response, dict) else {}
    text = str((catalog or {}).get("reviewer_instructions") or "")
    if not text:
        print("::warning::the standards catalog has no reviewer instructions; reviewing without them")
    return text


def comment(gh: GitHub, number: int, text: str) -> None:
    gh.post(f"issues/{number}/comments", {"body": text})


def run() -> int:
    repository = env("GITHUB_REPOSITORY")
    name = repository.split("/", 1)[-1]
    number = int(env("PR_NUMBER"))
    gh = GitHub(env("GITHUB_API_URL", "https://api.github.com"), env("GITHUB_TOKEN"), repository)
    pr = gh.get(f"pulls/{number}")
    kind = classify(pr, repository)
    if kind != "promote":
        print("Not a promote pull request: not reviewed.")
        return 0
    if not env("API_KEY"):
        print("::notice::No reviewer API key (REVIEWER_API_KEY): not reviewed.")
        return 0
    api = Api(env("API_URL", "https://api.kaianolevine.com"), env("API_KEY"))
    head = pr["head"]["sha"]

    def skipped(reason: str) -> int:
        comment(gh, number, f"Review skipped: {reason}.")
        set_output(reported="true")
        api.record({"repository": name, "pull_request": number, "kind": kind,
                    "outcome": "skipped", "reason": reason[:500]})
        print(f"Skipped: {reason}.")
        return 0

    last = api.last_commit(name, number)
    if last == head:
        print(f"{head[:7]} is already reviewed.")
        # A rerun: what the first run could not answer is tried now.
        fix_gate(gh, api, number=number, head=head, posted=waiting(open_threads(gh, number)))
        return 0
    pr_files = gh.pages(f"pulls/{number}/files")
    files = pr_files
    reviewed_from = None
    if last and _SHA.match(last):
        try:
            compare = gh.get(f"compare/{last}...{head}")
            if compare.get("status") == "ahead":
                files = compare.get("files") or []
                reviewed_from = last
        except Failure:
            pass  # the commit is gone (a force push): review it all

    threads = open_threads(gh, number)
    # With a thread open the change may be its fix, a README's included, and
    # only a review resolves it.
    reason = skip_reason(files)
    if reason and not (files and threads):
        return skipped(reason)

    models = json.loads(env("REVIEW_MODELS", "{}") or "{}")
    prices = json.loads(env("REVIEW_MODEL_PRICES", "{}") or "{}")
    model = models.get(kind)
    if not model:
        return skipped(f"no model is set for {kind} reviews (REVIEW_MODELS)")
    if model not in prices:
        return skipped(f"no price is set for {model} (REVIEW_MODEL_PRICES)")
    if not env("ANTHROPIC_API_KEY"):
        return skipped("no model key (REVIEWER_ANTHROPIC_API_KEY)")
    price = prices[model]
    max_output = int(env("REVIEW_MAX_OUTPUT_TOKENS", "4096"))
    workspace = Path(env("WORKSPACE", "."))

    def read_file(path: str) -> str | None:
        p = workspace / path
        try:
            return p.read_text() if p.is_file() else None
        except (UnicodeDecodeError, OSError):
            return None

    context = build_context(
        threads=threads,
        kind=kind,
        standards=standards_text(env("CATALOG_URL", "https://api.kaianolevine.com/v1/standards/catalog")),
        file_map=file_map(workspace), files=files, read_file=read_file,
        body=pr.get("body") or "", max_chars=int(env("REVIEW_MAX_CONTEXT_CHARS", "300000")),
    )
    estimate = estimate_cost(*context.chars, max_output, price)
    spent = float(api.spend().get("cost_usd") or 0)
    reason = cap_reason(kind, estimate, env_float("REVIEW_BUDGET_PER_REVIEW_USD"),
                        env_float("REVIEW_BUDGET_MONTHLY_USD"), spent)
    if reason:
        return skipped(reason)

    try:
        response = call_model(key=env("ANTHROPIC_API_KEY"), model=model, context=context,
                              max_output=max_output)
        review = review_input(response)
    except Failure as exc:
        skipped(f"the model call failed: {exc}")
        return 1
    cost = usage_cost(response.get("usage") or {}, price)
    review["findings"], dropped = askers(review.get("findings") or [])
    if dropped:
        print(f"Dropped {len(dropped)} finding(s) that ask for no change or decision:")
        for f in dropped:
            print(f"  {f.get('path')}:{f.get('line')} {f.get('severity')} {f.get('rule')}: {f.get('message', '')}")

    allowed = {s.strip().upper() for s in env("REVIEW_SEVERITIES", ",".join(SEVERITIES)).split(",") if s.strip()}
    lines = {f["filename"]: right_lines(f.get("patch") or "") for f in pr_files}
    body, comments = compose(review, kind=kind, allowed=allowed, lines=lines,
                             failing=failing_checks(gh, head, env("OWN_CHECK", "review")),
                             reviewed_from=reviewed_from)
    post_review(gh, number, head, body, comments)
    set_output(reported="true")
    resolve_token = env("REVIEW_RESOLVE_TOKEN")
    resolver = GitHub(env("GITHUB_API_URL", "https://api.github.com"), resolve_token,
                      repository) if resolve_token else None
    settled = settle_threads(gh, resolver, number, head, threads, review.get("threads") or [])
    if threads:
        print(f"{settled} of {len(threads)} open thread(s) resolved.")
    findings = review.get("findings") or []
    api.record({"repository": name, "pull_request": number, "kind": kind, "outcome": "reviewed",
                "cost_usd": round(cost, 6), "findings": count(findings), "last_commit": head})
    known = {t["id"] for t in threads}
    addressed = {a.get("id") for a in review.get("threads") or [] if a.get("addressed")}
    new = [t for t in open_threads(gh, number) if t["id"] not in known] if comments else []
    fix_gate(gh, api, number=number, head=head, posted=match_threads(comments, new)
             + waiting([t for t in threads if t["id"] not in addressed]))
    print(f"Reviewed {kind} #{number} at {head[:7]} with {model}: {len(findings)} finding(s), ${cost:.4f}.")
    return 0


# ── estimate (the dry-run) ────────────────────────────────────────────────


#: The branch a review's fix is pushed on; a dev head that merged one is not
#: fixed again, so a fix never fixes its own findings.
FIX_BRANCH = "review-fix/"


#: What a fix run may do with a finding.
FIXED, ACCEPTED, NEEDS_OWNER = "FIXED", "ACCEPTED", "NEEDS OWNER"

#: One outcome line: `ACCEPTED: 2: why`, with or without Markdown around it.
_OUTCOME = re.compile(
    r"^[\s*`_-]*(FIXED|ACCEPTED|NEEDS OWNER)[\s*`_]*:\s*(?:finding\s*)?#?(\d+)[\s*`_]*[:.–—-]?\s*(.*)$",
    re.IGNORECASE,
)


def match_threads(comments: list[dict[str, Any]], threads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each posted comment with the thread it opened. One whose thread was
    not found keeps no ids: it can be fixed, and stays open."""
    left = list(threads)
    posted = []
    for c in comments:
        text = c["body"].replace("\r\n", "\n").strip()
        thread = next((t for t in left if t["path"] == c["path"]
                       and t["body"].replace("\r\n", "\n").strip() == text), None)
        if thread is not None:
            left.remove(thread)
        posted.append({"path": c["path"], "line": c.get("line"), "body": c["body"],
                       "severity": severity_of(c["body"]),
                       "thread_id": (thread or {}).get("id"), "comment_id": (thread or {}).get("comment_id")})
    return posted


def fix_prompt(posted: list[dict[str, Any]], number: int, *, edit: bool) -> str:
    """What the fix run is asked: one outcome for each finding."""
    out = [
        f"The pull request reviewer posted these findings on promote #{number}.",
        "Read the code each one is about and give each exactly one outcome.",
        "",
    ]
    if edit:
        out += [
            "- FIXED: the finding is right. Fix it in this checkout with the smallest",
            "  change that does it, within the repository's own conventions. Do not edit",
            "  .github/workflows, and do not skip, weaken or delete a check or a test.",
        ]
    else:
        out += [
            "This head is itself a fix of an earlier review, so change nothing: FIXED is",
            "not an outcome here.",
            "",
        ]
    out += [
        "- ACCEPTED: the code is right as it is. The finding is wrong, or it is about",
        "  something intended, or the change costs more than it is worth. Give the",
        "  reason, resting on what the code or its documents show. Only for WARN and",
        "  INFO: an ERROR is never accepted here. This is also the outcome for a",
        "  finding that only asks to confirm something is wanted, or whether another",
        "  design would do, when the code works as it is: the work was asked for, so",
        "  keep it and say why it holds.",
        "- NEEDS OWNER: it names a real risk or a change in what the software does,",
        "  and nothing in the repository settles it. Ask the one question whose answer",
        "  does. When unsure between this and ACCEPTED, choose this for a WARN and",
        "  ACCEPTED for an INFO.",
        "",
        "End with one line per finding, by its number, and nothing after them:",
        *(["FIXED: <number>: <what you changed>"] if edit else []),
        "ACCEPTED: <number>: <the reason>",
        "NEEDS OWNER: <number>: <the question>",
        "",
    ]
    for i, c in enumerate(posted, 1):
        where = f"{c['path']}:{c['line']}" if c.get("line") else c["path"]
        out += [f"## Finding {i}: {where}", "", c["body"], ""]
    return "\n".join(out)


def fix_gate(gh: GitHub, api: Api, *, number: int, head: str,
             posted: list[dict[str, Any]]) -> bool:
    """Whether the review's findings get a fix run now, and on what.

    A fix runs at once after the review, on the review's own workflow: the
    agent's change goes to dev through a pull request of its own, which
    automerge takes once its checks pass. It is held to the command budget
    and the month's cap, as a /reviewer command is. On a dev head that is
    itself a review fix the run may accept or hand back a finding and change
    nothing. Sets the step outputs the workflow reads, and writes the prompt
    and the findings. With no run every finding stays open, and the promote
    is told why."""
    def no(reason: str) -> bool:
        if posted:
            print(f"No fix run: {reason}.")
            comment(gh, number, f"The findings are left open for the owner: {reason}.")
        set_output(fix="false")
        return False

    if not posted:
        return no("no findings")
    try:
        message = gh.get(f"commits/{head}").get("commit", {}).get("message", "")
    except Failure as exc:
        # Unknown, so it may be a review fix: one that is must not be fixed again.
        print(f"::warning::The head's message was not read: {exc}")
        message = FIX_BRANCH
    per_fix = env_float("REVIEW_BUDGET_PER_COMMAND_USD")
    monthly = env_float("REVIEW_BUDGET_MONTHLY_USD")
    model = json.loads(env("REVIEW_MODELS", "{}") or "{}").get("command")
    if per_fix <= 0 or monthly <= 0 or not model:
        return no("no command budget or model (REVIEW_BUDGET_PER_COMMAND_USD, REVIEW_MODELS)")
    try:
        spent = float(api.spend().get("cost_usd") or 0)
    except Failure as exc:
        return no(f"the month's spend could not be read: {exc}")
    if spent + per_fix > monthly:
        return no(f"this month's review spend ${spent:.2f} is at the monthly cap ${monthly:.2f}")
    edit = FIX_BRANCH not in message
    folder = Path(env("RUNNER_TEMP", "."))
    prompt = folder / "review-fix-prompt.md"
    prompt.write_text(fix_prompt(posted, number, edit=edit), encoding="utf-8")
    findings = folder / "review-findings.json"
    findings.write_text(json.dumps(posted), encoding="utf-8")
    set_output(fix="true", edit=str(edit).lower(), model=model, budget=f"{per_fix:.2f}",
               branch=f"{FIX_BRANCH}{number}-{head[:7]}", prompt=str(prompt), findings=str(findings))
    return True


def outcomes(text: str, total: int) -> dict[int, tuple[str, str]]:
    """{finding number: (outcome, its text)}, from the run's closing lines. A
    finding given two different outcomes, or an outcome without its reason or
    question, has none."""
    found: dict[int, tuple[str, str]] = {}
    torn: set[int] = set()
    for line in text.splitlines():
        m = _OUTCOME.match(line)
        if not m or not 1 <= int(m[2]) <= total:
            continue
        n, outcome, note = int(m[2]), m[1].upper(), m[3].strip()
        if n in found and found[n][0] != outcome:
            torn.add(n)
        found[n] = (outcome, note)
    return {n: o for n, o in found.items() if n not in torn and (o[1] or o[0] == FIXED)}


def fix_settle() -> int:
    """Answer each finding's thread with the outcome the fix run gave it.

    Only an ACCEPTED WARN or INFO is resolved here. Never raises for one
    thread: a thread left open still holds the promote, as it should."""
    number = int(env("PR_NUMBER"))
    repository = env("GITHUB_REPOSITORY")
    base = env("GITHUB_API_URL", "https://api.github.com")
    gh = GitHub(base, env("GITHUB_TOKEN"), repository)
    token = env("REVIEW_RESOLVE_TOKEN")
    resolver = GitHub(base, token, repository) if token else None
    posted = json.loads(Path(env("FINDINGS")).read_text(encoding="utf-8"))
    result = Path(env("RESULT"))
    given = outcomes(result.read_text(encoding="utf-8") if result.is_file() else "", len(posted))
    url = env("FIX_URL")
    tally = {FIXED: 0, ACCEPTED: 0, NEEDS_OWNER: 0, "no outcome": 0}
    for n, finding in enumerate(posted, 1):
        outcome, note = given.get(n, ("no outcome", ""))
        resolve = False
        if outcome == FIXED and url:
            reply = f"**FIXED** in {url}: {note} The next review resolves this once the fix is in `dev`."
        elif outcome == ACCEPTED and finding["severity"] in ("WARN", "INFO"):
            reply, resolve = f"**ACCEPTED**: {note}", True
        elif outcome == ACCEPTED:
            outcome = NEEDS_OWNER
            reply = f"**NEEDS OWNER**: the run would accept this, and an ERROR is the owner's to accept. {note}"
        elif outcome == NEEDS_OWNER:
            reply = f"**NEEDS OWNER**: {note}"
        elif outcome == FIXED:
            outcome = "no outcome"
            why = env("DROPPED") or "no pull request was opened"
            reply = f"The fix run's change was not pushed ({why}), so this stays open for the owner."
        else:
            outcome = "no outcome"
            reply = "The fix run left this without an outcome, so it stays open for the owner."
        tally[outcome] += 1
        try:
            if finding["comment_id"]:
                gh.post(f"pulls/{number}/comments/{finding['comment_id']}/replies", {"body": reply})
                if resolve and resolver is not None and finding["thread_id"]:
                    resolver.graphql(RESOLVE_MUTATION, {"id": finding["thread_id"]})
        except Failure as exc:
            print(f"::warning::Finding {n} not settled: {exc}")
    print("; ".join(f"{count} {name}" for name, count in tally.items() if count) + ".")
    return 0


def fix_record() -> int:
    """Record the fix run, as a command run: its cost is Claude Code's own
    figure, or its budget when it reported none."""
    repository = env("GITHUB_REPOSITORY")
    number = int(env("PR_NUMBER"))
    cost = execution_cost(env("EXECUTION_FILE"))
    if cost is None:
        cost = env_float("BUDGET")
        print(f"::warning::the fix reported no cost; recording its budget, ${cost:.2f}")
    api = Api(env("API_URL", "https://api.kaianolevine.com"), env("API_KEY"))
    api.record({"repository": repository.split("/", 1)[-1], "pull_request": number,
                "kind": "command", "outcome": "reviewed", "cost_usd": round(cost, 6)})
    print(f"Recorded the fix of #{number}'s findings: ${cost:.4f}.")
    return 0


# ── chat and commands (review-command.yml) ───────────────────────────────


def set_output(**values: str) -> None:
    """Write step outputs for the workflow; printed when run by hand."""
    path = env("GITHUB_OUTPUT")
    lines = "".join(f"{key}={value}\n" for key, value in values.items())
    if path:
        with open(path, "a", encoding="utf-8") as out:
            out.write(lines)
    else:
        print(lines, end="")


def command_gate() -> int:
    """Whether the owner's command on this pull request may run, and on what."""
    repository = env("GITHUB_REPOSITORY")
    name = repository.split("/", 1)[-1]
    number = int(env("PR_NUMBER"))
    gh = GitHub(env("GITHUB_API_URL", "https://api.github.com"), env("GITHUB_TOKEN"), repository)
    pr = gh.get(f"pulls/{number}")
    if classify(pr, repository) is None:
        print("Not an agent or promote pull request: no command run.")
        set_output(run="false")
        return 0
    if not env("API_KEY"):
        print("::notice::No reviewer API key (REVIEWER_API_KEY): no command run.")
        set_output(run="false")
        return 0
    api = Api(env("API_URL", "https://api.kaianolevine.com"), env("API_KEY"))

    def skipped(reason: str) -> int:
        comment(gh, number, f"Command skipped: {reason}.")
        api.record({"repository": name, "pull_request": number, "kind": "command",
                    "outcome": "skipped", "reason": reason[:500]})
        print(f"Skipped: {reason}.")
        set_output(run="false")
        return 0

    per_command = env_float("REVIEW_BUDGET_PER_COMMAND_USD")
    monthly = env_float("REVIEW_BUDGET_MONTHLY_USD")
    if per_command <= 0 or monthly <= 0:
        return skipped("the command budget is 0")
    model = json.loads(env("REVIEW_MODELS", "{}") or "{}").get("command")
    if not model:
        return skipped("no model is set for commands (REVIEW_MODELS)")
    if not env("ANTHROPIC_API_KEY"):
        return skipped("no model key (REVIEWER_ANTHROPIC_API_KEY)")
    spent = float(api.spend().get("cost_usd") or 0)
    if spent + per_command > monthly:
        return skipped(f"this month's review spend ${spent:.2f} is at the monthly cap ${monthly:.2f}")
    set_output(run="true", model=model, budget=f"{per_command:.2f}")
    return 0


def execution_cost(path: str) -> float | None:
    """The total cost Claude Code reported in its execution file, if any."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    events = data if isinstance(data, list) else [data]
    for event in reversed(events):
        if isinstance(event, dict) and event.get("type") == "result":
            cost = event.get("total_cost_usd")
            return float(cost) if isinstance(cost, (int, float)) else None
    return None


def command_record() -> int:
    """Record the command run. Its cost is Claude Code's own figure; when the
    run reported none, its budget, the most it could have cost."""
    repository = env("GITHUB_REPOSITORY")
    number = int(env("PR_NUMBER"))
    cost = execution_cost(env("EXECUTION_FILE"))
    if cost is None:
        cost = env_float("BUDGET")
        print(f"::warning::the run reported no cost; recording its budget, ${cost:.2f}")
    api = Api(env("API_URL", "https://api.kaianolevine.com"), env("API_KEY"))
    api.record({"repository": repository.split("/", 1)[-1], "pull_request": number,
                "kind": "command", "outcome": "reviewed", "cost_usd": round(cost, 6)})
    print(f"Recorded the command on #{number}: ${cost:.4f}.")
    return 0


def estimate(args: argparse.Namespace) -> int:
    models = json.loads(args.models)
    prices = json.loads(args.prices)
    token = env("GITHUB_TOKEN")
    standards = standards_text(args.catalog_url)
    totals: dict[str, list[float]] = {"agent": [], "promote": []}
    skipped = 0
    for ref in args.pull_requests:
        repository, _, number = ref.partition("#")
        gh = GitHub(args.github_api, token, repository)
        pr = gh.get(f"pulls/{number}")
        files = gh.pages(f"pulls/{number}/files", limit=3)
        kind = classify(pr, repository)
        if kind != "promote":
            print(f"{ref}: not reviewed (not a promote)")
            continue
        if kind == "promote" and (why := skip_reason(files)):
            skipped += 1
            print(f"{ref}: promote, skipped free: {why}")
            continue
        sha = pr["head"]["sha"]
        tree = gh.get(f"git/trees/{sha}?recursive=1")
        paths = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob"]

        def read_file(path: str, repository: str = repository, sha: str = sha) -> str | None:
            try:
                return text_get(f"https://raw.githubusercontent.com/{repository}/{sha}/{urllib.parse.quote(path)}")
            except Failure:
                return None

        context = build_context(kind=kind, standards=standards, file_map=paths, files=files,
                                read_file=read_file, body=pr.get("body") or "",
                                max_chars=args.max_context_chars)
        cost = estimate_cost(*context.chars, args.output_tokens, prices[models[kind]])
        totals[kind].append(cost)
        prefix, rest = context.chars
        print(f"{ref}: {kind}, {models[kind]}, ~{tokens(prefix)} prefix + ~{tokens(rest)} "
              f"input tokens, up to ${cost:.4f}")
    print()
    for kind, costs in totals.items():
        if costs:
            print(f"{kind}: {len(costs)} reviewed, mean up to ${sum(costs) / len(costs):.4f}, "
                  f"max ${max(costs):.4f}")
    print(f"promote: {skipped} skipped free")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="review the pull request the environment names")
    sub.add_parser("command-gate", help="whether the owner's command may run")
    sub.add_parser("command-record", help="record a command run and its cost")
    sub.add_parser("fix-settle", help="answer each finding's thread with its outcome")
    sub.add_parser("fix-record", help="record a fix run of the review's findings")
    est = sub.add_parser("estimate", help="the dry-run: estimate reviews, call nothing paid")
    est.add_argument("pull_requests", nargs="+", metavar="OWNER/REPO#N")
    est.add_argument("--models", required=True, help='{"promote": model, "agent": model}')
    est.add_argument("--prices", required=True, help="{model: {input, output, cache_write, cache_read}}")
    est.add_argument("--output-tokens", type=int, required=True)
    est.add_argument("--max-context-chars", type=int, required=True)
    est.add_argument("--catalog-url", default="https://api.kaianolevine.com/v1/standards/catalog")
    est.add_argument("--github-api", default="https://api.github.com")
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            return run()
        if args.command == "command-gate":
            return command_gate()
        if args.command == "command-record":
            return command_record()
        if args.command == "fix-settle":
            return fix_settle()
        if args.command == "fix-record":
            return fix_record()
        return estimate(args)
    except Failure as exc:
        print(f"::error::{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
