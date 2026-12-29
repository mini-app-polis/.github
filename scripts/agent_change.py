"""Hands an agent run's change from the machine that ran it to a clean one.

The agent, the repository's checks and the repairs all run code nobody has
reviewed, so agent.yml gives their job the model key and nothing else. A
second job, on a machine that code never touched, holds the credentials that
push the branch and report the result. This script is the way between them:

    agent_change.py pack DIR    in the agent's job, from the repository's root
    agent_change.py take DIR    in the clean job, from a checkout of the
                                commit the agent started from

``pack`` writes DIR/result.json and, for a change to push, DIR/change.patch.
It reads how the run ended from the environment (OUTCOME, COST, REASON,
SUBJECT, PUSH, CHECKS) and the agent's questions, answers and summary from
files in RUNNER_TEMP.

``take`` trusts nothing in DIR. Code from the change could have written any
of it, so every field is checked and anything out of shape is dropped. The
patch goes into git's index only: none of its files is written to disk, and
nothing from it runs. It is refused when it touches a workflow file. What is
left goes to RUNNER_TEMP/landed.json, for the steps that push and report,
and ``outcome`` and ``push`` to the step's outputs.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

OUTCOMES = ("succeeded", "failed", "capped", "needs_refining")
SUBJECT = re.compile(
    r"(feat|fix|docs|refactor|perf|test|build|ci|chore|style)"
    r"(\([a-z0-9._-]+\))?!?: [^\r\n]{3,200}"
)
DEFAULT_SUBJECT = "chore(agent): implement the task"
COST = re.compile(r"[0-9]{1,4}(\.[0-9]{1,10})?")
WORKFLOWS = ".github/workflows/"
MAX_RESULT_BYTES = 1_000_000
MAX_LINE = 2000
MAX_SUMMARY = 20_000
MAX_QUESTIONS = 10
MAX_ANSWERS = 30
# Coverage data from the checks is never part of a change.
NOT_COVERAGE = (
    "--",
    ".",
    ":(exclude,glob)**/.coverage",
    ":(exclude,glob)**/.coverage.*",
)


def git(*args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], capture_output=True, check=False)


def temp() -> Path:
    return Path(os.environ["RUNNER_TEMP"])


def read_json(path: Path) -> Any:
    try:
        if path.stat().st_size > MAX_RESULT_BYTES:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None


def pack(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    env = os.environ.get
    outcome = env("OUTCOME", "")
    push = env("PUSH", "") == "true"
    result: dict[str, Any] = {
        "outcome": outcome,
        "cost": env("COST", ""),
        "reason": env("REASON", ""),
        "subject": env("SUBJECT", ""),
        "push": push,
        "checks": env("CHECKS", ""),
    }
    # Only what the ending needs: the artifact can be read by anyone who can
    # read the repository.
    if outcome == "needs_refining":
        result["questions"] = read_json(temp() / "questions.json")
    if outcome == "succeeded":
        result["answers"] = read_json(temp() / "answers.json")
        summary = temp() / "summary.md"
        if summary.exists():
            text = summary.read_text(encoding="utf-8", errors="replace")
            result["summary"] = text[:MAX_SUMMARY]
    if push:
        added = git("add", "-A", *NOT_COVERAGE)
        made = git(
            "diff", "--cached", "--binary", "--full-index",
            "--no-ext-diff", "--no-textconv", "--no-color", "HEAD",
        )
        if added.returncode or made.returncode:
            print("::error::could not make a patch of the change.")
            sys.stdout.write((added.stderr + made.stderr).decode(errors="replace"))
            return 1
        (out / "change.patch").write_bytes(made.stdout)
    (out / "result.json").write_text(json.dumps(result), encoding="utf-8")
    print(f"Packed: {outcome or 'no outcome'}{', with a change' if push else ''}")
    return 0


def text(value: Any, limit: int) -> str:
    return value[:limit] if isinstance(value, str) else ""


def lines(value: Any, most: int) -> list[str]:
    """``value``'s strings, each one line, at most ``most`` of them."""
    if not isinstance(value, list):
        return []
    kept = [" ".join(v.split())[:MAX_LINE] for v in value if isinstance(v, str)]
    return [v for v in kept if v][:most]


def refused(patch: Path) -> str:
    """Put the patch in the index. Why it cannot be pushed, or ``""``."""
    if not patch.is_file():
        return "the change did not reach the job that pushes it"
    applied = git("apply", "--cached", "--whitespace=nowarn", str(patch))
    if applied.returncode:
        sys.stdout.write(applied.stderr.decode(errors="replace"))
        return "the change could not be applied to the commit it started from"
    # -z, so no path is quoted; no renames, so both ends of one are listed.
    names = git("diff", "--cached", "--name-only", "--no-renames", "-z", "HEAD")
    if names.returncode:
        return "the change could not be read"
    paths = [n.decode(errors="replace") for n in names.stdout.split(b"\0") if n]
    if not paths:
        return "the agent changed nothing"
    if any(p.casefold().startswith(WORKFLOWS) for p in paths):
        return "the agent changed a workflow file, which it may not"
    return ""


def take(source: Path) -> int:
    raw = read_json(source / "result.json")
    if not isinstance(raw, dict):
        raw = {}
    outcome = raw.get("outcome")
    reason = text(raw.get("reason"), MAX_LINE)
    push = raw.get("push") is True and outcome in ("succeeded", "failed")
    questions = lines(raw.get("questions"), MAX_QUESTIONS)
    if outcome not in OUTCOMES:
        outcome = "failed"
        reason = "the run stopped before the agent finished; see the workflow run"
    elif outcome == "succeeded" and not push:
        outcome = "failed"
        reason = "the run ended without a change to push; see the workflow run"
    elif outcome == "needs_refining" and not questions:
        outcome = "failed"
        reason = "the agent asked for refining without a question"
    if push:
        problem = refused(source / "change.patch")
        if problem:
            outcome, reason, push = "failed", problem, False
    cost = text(raw.get("cost"), 20)
    subject = text(raw.get("subject"), 300)
    landed = {
        "outcome": outcome,
        "push": push,
        "reason": reason,
        "cost": cost if COST.fullmatch(cost) else "",
        "subject": subject if SUBJECT.fullmatch(subject) else DEFAULT_SUBJECT,
        "summary": text(raw.get("summary"), MAX_SUMMARY),
        "questions": questions if outcome == "needs_refining" else [],
        "answers": lines(raw.get("answers"), MAX_ANSWERS)
        if outcome == "succeeded"
        else [],
        "checks_failed": raw.get("checks") == "failure",
    }
    (temp() / "landed.json").write_text(json.dumps(landed), encoding="utf-8")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        out.write(f"outcome={outcome}\npush={'true' if push else 'false'}\n")
    print(f"Taken: {outcome}{', with a change' if push else ''}")
    return 0


def main(argv: list[str]) -> int:
    commands = {"pack": pack, "take": take}
    if len(argv) != 2 or argv[0] not in commands:
        print("usage: agent_change.py pack|take DIR", file=sys.stderr)
        return 2
    return commands[argv[0]](Path(argv[1]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
