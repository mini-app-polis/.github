#!/usr/bin/env python3
"""Fix a failed push to dev in the same run (fix.yml).

When a push to dev fails its stages, fix.yml runs Claude Code on that
commit with the failed jobs' logs, and the change goes to dev through a
fix/dev- branch and a pull request, opened as the agent App, which
automerge takes once its checks pass. No board task: the fix is the run's.

  gate
      Whether this run's failure gets a fix, and on what. It does not when:
      a failed job is a dependency audit or security job (dependency-fix
      owns those); every failed job's log is a transient failure
      (transient-causes.json: the task manager reruns those); the commit is
      itself the merge of a fix, review fix or agent change (a fix never
      fixes its own failure); dev has moved on since this commit; there is
      no open promote to say "Fixing:" on and record against; a fix pull
      request is already open (one fixer a repository); or the command
      budget, model, key or month's cap rule it out. Otherwise it writes
      fix=true with the model, budget, branch, promote and prompt to
      GITHUB_OUTPUT.

  stand-down
      On a push to dev whose stages passed: close each open fix pull
      request made for an older commit, since the failure it fixes is gone.

  still-current SHA
      Exit 0 when dev's head is still SHA, 1 when it has moved: the fix
      rechecks this just before it pushes, and stands down when dev moved.

The fix's cost is recorded by review.py fix-record, against the promote.
Uses review.py's HTTP, GitHub and API helpers; standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import review  # noqa: E402
from review import Api, Failure, GitHub, env, env_float, set_output  # noqa: E402

#: The branch a fix is pushed on. A dev commit that merged one is not fixed
#: again, and an open pull request from one means a fix is already at work.
FIX_BRANCH = "fix/dev-"

#: The branches whose merges are a fix's or an agent's own work.
OWN_WORK = (FIX_BRANCH, review.FIX_BRANCH, "agent/")

#: How much of each failed job's log is searched and sent: where a failure
#: says why.
TAIL_CHARS = 8000
#: The most log text a prompt carries, all jobs together.
PROMPT_LOG_CHARS = 40000

CAUSES_FILE = Path(__file__).resolve().parent / "transient-causes.json"


@dataclass(frozen=True)
class Causes:
    patterns: dict[str, list[re.Pattern[str]]]
    never_jobs: tuple[str, ...]


def load_causes(path: Path = CAUSES_FILE) -> Causes:
    data = json.loads(path.read_text(encoding="utf-8"))
    return Causes(
        patterns={name: [re.compile(p, re.IGNORECASE) for p in pats]
                  for name, pats in data["causes"].items()},
        never_jobs=tuple(data.get("never_jobs", ())),
    )


def cause_of(log: str, causes: Causes) -> str | None:
    """The transient cause a failed job's log shows, or None."""
    tail = log[-TAIL_CHARS:]
    for name, patterns in causes.patterns.items():
        if any(p.search(tail) for p in patterns):
            return name
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def job_log(gh: GitHub, job_id: int) -> str:
    """A job's log. GitHub answers with a redirect to a signed URL, which is
    fetched without the token."""
    url = f"{gh.api}/repos/{gh.repository}/actions/jobs/{job_id}/logs"
    request = urllib.request.Request(url)
    request.add_header("User-Agent", review.USER_AGENT)
    for key, value in gh.headers.items():
        request.add_header(key, value)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=60) as response:
            return response.read().decode(errors="replace")
    except urllib.error.HTTPError as exc:
        location = exc.headers.get("Location") if exc.code in (301, 302, 303, 307) else None
        if not location:
            raise Failure(f"log of job {job_id}: HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise Failure(f"log of job {job_id}: {exc}") from exc
    return review.text_get(location)


def failed_jobs(gh: GitHub, run_id: str, attempt: str) -> list[dict[str, Any]]:
    data = gh.get(f"actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100")
    return [j for j in data.get("jobs", []) if j.get("conclusion") == "failure"]


def dev_head(gh: GitHub) -> str:
    return gh.get("branches/dev")["commit"]["sha"]


def open_pulls(gh: GitHub, **query: str) -> list[dict[str, Any]]:
    params = "&".join(f"{k}={v}" for k, v in query.items())
    return gh.pages(f"pulls?state=open&{params}", limit=3)


def promote_number(gh: GitHub) -> int | None:
    owner = gh.repository.split("/", 1)[0]
    pulls = open_pulls(gh, base="main", head=f"{owner}:dev")
    return pulls[0]["number"] if pulls else None


def open_fixes(gh: GitHub) -> list[dict[str, Any]]:
    return [p for p in open_pulls(gh, base="dev")
            if p["head"]["ref"].startswith(FIX_BRANCH)]


def fix_prompt(jobs: list[tuple[str, str]], sha: str, run_url: str) -> str:
    """What the fix is asked: each failed job, with the end of its log."""
    out = [
        f"The push of {sha[:7]} to dev failed its pipeline run ({run_url}).",
        "Find why each job below failed and fix it in this checkout with the",
        "smallest change that does it, within the repository's own conventions.",
        "Do not edit .github/workflows, and do not skip, weaken or delete a",
        "check or a test to make it pass. When the failure is not the code's",
        "(a service down, a missing secret), change nothing and say so.",
        "End with one line per job: FIXED: <job> <what you changed>, or",
        "DECLINED: <job> <why>.",
        "",
    ]
    budget = PROMPT_LOG_CHARS
    for name, log in jobs:
        tail = log[-min(TAIL_CHARS, max(budget, 0)):] if budget > 0 else ""
        budget -= len(tail)
        out += [f"## Job: {name}", "", "```", tail.strip() or "(no log)", "```", ""]
    return "\n".join(out)


def gate() -> int:
    repository = env("GITHUB_REPOSITORY")
    sha = env("HEAD_SHA")
    run_id = env("RUN_ID")
    attempt = env("RUN_ATTEMPT", "1")
    run_url = f"{env('GITHUB_SERVER_URL', 'https://github.com')}/{repository}/actions/runs/{run_id}"
    gh = GitHub(env("GITHUB_API_URL", "https://api.github.com"), env("GITHUB_TOKEN"), repository)

    def no(reason: str) -> int:
        print(f"No fix: {reason}.")
        set_output(fix="false")
        return 0

    causes = load_causes()
    jobs = failed_jobs(gh, run_id, attempt)
    if not jobs:
        return no("no failed job")
    if any(n in j["name"].lower() for j in jobs for n in causes.never_jobs):
        return no("a dependency audit or security job failed: dependency-fix owns it")
    logs = [(j["name"], job_log(gh, j["id"])) for j in jobs]
    found = [cause_of(log, causes) for _, log in logs]
    if all(found):
        return no(f"the failure is transient ({', '.join(sorted(set(f for f in found if f)))}): "
                  "the task manager reruns it")
    message = gh.get(f"commits/{sha}").get("commit", {}).get("message", "")
    if any(b in message for b in OWN_WORK):
        return no("the commit merged a fix or an agent's change: left for a person")
    if dev_head(gh) != sha:
        return no("dev has moved on since this commit")
    promote = promote_number(gh)
    if promote is None:
        return no("no open promote pull request")
    if open_fixes(gh):
        return no("a fix pull request is already open")
    if not env("API_KEY") or not env("ANTHROPIC_API_KEY"):
        return no("no reviewer keys (REVIEWER_API_KEY, REVIEWER_ANTHROPIC_API_KEY)")
    per_fix = env_float("REVIEW_BUDGET_PER_COMMAND_USD")
    monthly = env_float("REVIEW_BUDGET_MONTHLY_USD")
    model = json.loads(env("REVIEW_MODELS", "{}") or "{}").get("command")
    if per_fix <= 0 or monthly <= 0 or not model:
        return no("no command budget or model (REVIEW_BUDGET_PER_COMMAND_USD, REVIEW_MODELS)")
    api = Api(env("API_URL", "https://api.kaianolevine.com"), env("API_KEY"))
    try:
        spent = float(api.spend().get("cost_usd") or 0)
    except Failure as exc:
        return no(f"the month's spend could not be read: {exc}")
    if spent + per_fix > monthly:
        return no(f"this month's review spend ${spent:.2f} is at the monthly cap ${monthly:.2f}")
    prompt = Path(env("RUNNER_TEMP", ".")) / "dev-fix.md"
    prompt.write_text(fix_prompt(logs, sha, run_url), encoding="utf-8")
    set_output(fix="true", model=model, budget=f"{per_fix:.2f}",
               branch=f"{FIX_BRANCH}{sha[:7]}", promote=str(promote), prompt=str(prompt))
    print(f"Fixing {len(jobs)} failed job(s) on {sha[:7]}.")
    return 0


def stand_down() -> int:
    repository = env("GITHUB_REPOSITORY")
    sha = env("HEAD_SHA")
    gh = GitHub(env("GITHUB_API_URL", "https://api.github.com"), env("GITHUB_TOKEN"), repository)
    for pull in open_fixes(gh):
        if pull["head"]["ref"] == f"{FIX_BRANCH}{sha[:7]}":
            continue
        number = pull["number"]
        review.comment(gh, number, f"Closed: dev passed its stages at {sha[:7]}, so the "
                                   "failure this fixes is gone.")
        gh.patch(f"pulls/{number}", {"state": "closed"})
        print(f"Closed #{number}: the failure is gone.")
    return 0


def still_current(sha: str) -> int:
    repository = env("GITHUB_REPOSITORY")
    gh = GitHub(env("GITHUB_API_URL", "https://api.github.com"), env("GITHUB_TOKEN"), repository)
    head = dev_head(gh)
    if head != sha:
        print(f"dev moved to {head[:7]}: standing down.")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("gate", help="whether this run's failure gets a fix")
    sub.add_parser("stand-down", help="close fix pull requests made stale by a green dev")
    current = sub.add_parser("still-current", help="exit 1 when dev has moved past SHA")
    current.add_argument("sha")
    args = parser.parse_args(argv)
    try:
        if args.command == "gate":
            return gate()
        if args.command == "stand-down":
            return stand_down()
        return still_current(args.sha)
    except Failure as exc:
        print(f"::error::{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
