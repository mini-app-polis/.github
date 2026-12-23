#!/usr/bin/env python3
"""Harvest review threads and session corrections into candidate coding standards.

harvest.yml runs this monthly, and by hand (ecosystem-standards ADR-0019,
section 3). Nothing becomes a rule here: the last step opens one pull
request to the standards repository, which the owner merges, edits or
rejects.

  collect --since YYYY-MM-DD --out points.json
      Reads the organization's pull requests updated since the date: the
      reviewer's inline comments (with whether their thread was resolved),
      the owner's own comments and replies, and the owner's replies that
      start with "remember:". Adds the notes in the coding standards' inbox
      and the recorded rejections. Writes them as points. Reads only.

  propose points.json --out candidates.json [--live]
      Groups recurring points into candidate rules with one model call per
      batch. Every remember: reply becomes a candidate in the owner's words,
      whether or not it recurs, with no model call. Candidates matching a
      recorded rejection are dropped. Without --live (the dry-run, and the
      first mode run) it makes no model call and nothing is written: it
      reports the batches and their estimated cost. A live run is capped at
      REVIEW_BUDGET_PER_HARVEST_USD and the month's REVIEW_BUDGET_MONTHLY_USD,
      and its cost is recorded through the API as a harvest run.

  write-rules candidates.json --standards-dir DIR
      Appends the candidates to DIR/coding-standards/general.yaml as rules,
      with the next CODE- IDs, and writes the pull request's description,
      each candidate with the comments or notes it came from, to
      DIR/../harvest-pr.md.

Models, prices and caps come from the organization's variables:
REVIEW_MODELS ("harvest"), REVIEW_MODEL_PRICES, REVIEW_BUDGET_PER_HARVEST_USD
and REVIEW_BUDGET_MONTHLY_USD. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from review import (  # noqa: E402
    CHARS_PER_TOKEN,
    Api,
    Failure,
    env,
    env_float,
    http,
    text_get,
    usage_cost,
)

REMEMBER = re.compile(r"^\s*remember:\s*(.+)", re.IGNORECASE | re.DOTALL)

#: The bot that posts the reviewer's comments.
REVIEWER_LOGIN = "github-actions[bot]"

#: Characters of points sent in one model call.
BATCH_CHARS = 60_000

#: Output tokens a batch's answer may use; the estimate takes it at this.
OUTPUT_TOKENS = 4_000

#: Words below this share are not the same candidate.
SAME = 0.6

INSTRUCTIONS = """\
You maintain a set of portable coding standards: rules about how code is
written, applicable in any codebase. Below are points from code review
(a reviewer's comments, whether the author resolved them, and the owner's
replies) and notes the owner wrote down. Group points that recur into
candidate rules. Propose a rule only where two or more points make the same
point, or where one owner note states a rule outright. Each rule is one
atomic requirement, phrased in general terms: never name a codebase,
company, organization, product, hosting provider or service, or a rule ID.
Give each a title, a description of what it asks and why, check notes that
begin with "LLM CHECK." and say how to spot a violation in a diff, and the
numbers of the points it came from. Propose nothing if nothing recurs.
Answer only by calling propose_candidates once, with an empty list when
nothing recurs.
"""

TOOL = {
    "name": "propose_candidates",
    "description": "Propose candidate coding standards.",
    "input_schema": {
        "type": "object",
        "required": ["candidates"],
        "properties": {
            "candidates": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["title", "description", "check_notes", "points"],
                    "properties": {
                        "title": {"type": "string"},
                        "description": {"type": "string"},
                        "check_notes": {"type": "string"},
                        "points": {"type": "array", "items": {"type": "integer"}},
                    },
                },
            }
        },
    },
}


# ── collect ───────────────────────────────────────────────────────────────


def gh_get(path: str) -> Any:
    api = env("GITHUB_API_URL", "https://api.github.com")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if env("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {env('GITHUB_TOKEN')}"
    return http("GET", f"{api}/{path.lstrip('/')}", headers=headers)


def resolved_threads(repo: str, number: int) -> dict[int, bool]:
    """{first comment id: resolved} for the pull request's review threads."""
    api = env("GITHUB_API_URL", "https://api.github.com")
    owner, name = repo.split("/", 1)
    query = """query($o:String!,$n:String!,$p:Int!){repository(owner:$o,name:$n){
      pullRequest(number:$p){reviewThreads(first:100){nodes{isResolved
      comments(first:1){nodes{databaseId}}}}}}}"""
    try:
        data = http("POST", f"{api}/graphql",
                    headers={"Authorization": f"Bearer {env('GITHUB_TOKEN')}"},
                    body={"query": query, "variables": {"o": owner, "n": name, "p": number}})
        threads = data["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
    except (Failure, KeyError, TypeError):
        return {}
    out: dict[int, bool] = {}
    for thread in threads:
        first = (thread.get("comments") or {}).get("nodes") or []
        if first:
            out[int(first[0]["databaseId"])] = bool(thread.get("isResolved"))
    return out


def points_from_pull_request(repo: str, number: int, owner_login: str) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    resolved = resolved_threads(repo, number)
    comments = gh_get(f"repos/{repo}/pulls/{number}/comments?per_page=100")
    # A finding the fix run accepted was turned down, so it is no point; its
    # thread is resolved, which would otherwise read as the author agreeing.
    accepted = {c.get("in_reply_to_id") for c in comments
                if (c.get("user") or {}).get("login") == REVIEWER_LOGIN
                and (c.get("body") or "").startswith("**ACCEPTED**")}
    for c in comments:
        login = (c.get("user") or {}).get("login", "")
        body = c.get("body") or ""
        if login == REVIEWER_LOGIN and (c.get("in_reply_to_id") or c["id"] in accepted):
            continue
        if login == REVIEWER_LOGIN:
            points.append({"source": "review", "text": body, "url": c.get("html_url"),
                           "resolved": resolved.get(int(c["id"]))})
        elif owner_login and login == owner_login:
            points.extend(owner_point(body, c.get("html_url")))
    for c in gh_get(f"repos/{repo}/issues/{number}/comments?per_page=100"):
        if owner_login and (c.get("user") or {}).get("login") == owner_login:
            points.extend(owner_point(c.get("body") or "", c.get("html_url")))
    return points


def owner_point(body: str, url: str | None) -> list[dict[str, Any]]:
    if body.strip().startswith("/reviewer"):
        return []  # a command, not a point
    match = REMEMBER.match(body)
    if match:
        return [{"source": "remember", "text": match.group(1).strip(), "url": url}]
    return [{"source": "owner", "text": body.strip(), "url": url}]


def standards_file(repo: str, path: str) -> str | None:
    try:
        return text_get(f"https://raw.githubusercontent.com/{repo}/dev/{path}")
    except Failure:
        return None


def rejected_titles(text: str | None) -> list[str]:
    """The titles in rejected.md: each bullet up to its first colon."""
    titles = []
    for line in (text or "").splitlines():
        if line.startswith("- "):
            titles.append(line[2:].split(":", 1)[0].strip())
    return [t for t in titles if t]


def collect(args: argparse.Namespace) -> int:
    org = args.org
    owner_login = env("REVIEW_OWNER_LOGIN")
    query = urllib.parse.quote(f"org:{org} is:pr updated:>={args.since}")
    points: list[dict[str, Any]] = []
    page = 1
    while True:
        found = gh_get(f"search/issues?q={query}&per_page=100&page={page}")
        for item in found.get("items", []):
            repo = item["repository_url"].split("/repos/", 1)[1]
            points.extend(points_from_pull_request(repo, int(item["number"]), owner_login))
        if len(found.get("items", [])) < 100 or page >= 10:
            break
        page += 1
    standards = f"{org}/{args.standards_repo}"
    listing = []
    try:
        listing = gh_get(f"repos/{standards}/contents/coding-standards/inbox?ref=dev")
    except Failure:
        pass
    for entry in listing if isinstance(listing, list) else []:
        name = entry.get("name", "")
        if name.endswith(".md") and name != "README.md":
            text = standards_file(standards, f"coding-standards/inbox/{name}") or ""
            points.append({"source": "inbox", "text": text.strip(), "url": entry.get("html_url")})
    rejected = rejected_titles(standards_file(standards, "coding-standards/rejected.md"))
    Path(args.out).write_text(json.dumps({"points": points, "rejected": rejected}, indent=2))
    by_source: dict[str, int] = {}
    for p in points:
        by_source[p["source"]] = by_source.get(p["source"], 0) + 1
    print(f"Collected {len(points)} point(s) {by_source} and {len(rejected)} rejection(s).")
    return 0


# ── propose ───────────────────────────────────────────────────────────────


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def is_rejected(title: str, rejected: list[str]) -> bool:
    mine = words(title)
    for other in rejected:
        theirs = words(other)
        if mine and theirs and len(mine & theirs) / len(mine | theirs) >= SAME:
            return True
    return False


def remembered(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every remember: reply, as a candidate in the owner's words."""
    out = []
    for i, p in enumerate(points):
        if p["source"] == "remember":
            text = p["text"]
            out.append({
                "title": text.splitlines()[0][:100],
                "description": text,
                "check_notes": f"LLM CHECK.\n{text}",
                "evidence": [p.get("url") or f"point {i}"],
            })
    return out


def batches(points: list[dict[str, Any]]) -> list[list[tuple[int, dict[str, Any]]]]:
    """The points the model groups, in batches under BATCH_CHARS."""
    out: list[list[tuple[int, dict[str, Any]]]] = [[]]
    size = 0
    for i, p in enumerate(points):
        if p["source"] == "remember":
            continue
        n = len(p["text"])
        if out[-1] and size + n > BATCH_CHARS:
            out.append([])
            size = 0
        out[-1].append((i, p))
        size += n
    return [b for b in out if b]


def batch_text(batch: list[tuple[int, dict[str, Any]]]) -> str:
    lines = []
    for i, p in batch:
        state = "" if p.get("resolved") is None else (" (resolved)" if p["resolved"] else " (unresolved)")
        lines.append(f"[{i}] {p['source']}{state}: {p['text']}")
    return "\n\n".join(lines)


def estimate(batch_chars: int, price: dict[str, float]) -> float:
    prompt = (len(INSTRUCTIONS) + batch_chars) / CHARS_PER_TOKEN
    return (prompt * price["input"] + OUTPUT_TOKENS * price["output"]) / 1_000_000


def call_model(model: str, text: str) -> dict[str, Any]:
    return http(
        "POST", "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": env("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"},
        body={
            "model": model,
            "max_tokens": OUTPUT_TOKENS,
            "system": INSTRUCTIONS,
            "tools": [TOOL],
            # auto, not a forced tool: the review models refuse a forced
            # tool_choice. The instructions ask for the tool call.
            "tool_choice": {"type": "auto"},
            "messages": [{"role": "user", "content": text}],
        },
        timeout=300,
    )


def propose(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.points).read_text())
    points, rejected = data["points"], data["rejected"]
    candidates = remembered(points)
    groups = batches(points)
    models = json.loads(env("REVIEW_MODELS", "{}") or "{}")
    prices = json.loads(env("REVIEW_MODEL_PRICES", "{}") or "{}")
    model = models.get("harvest")
    price = prices.get(model or "")
    costs = [estimate(len(batch_text(b)), price) if price else None for b in groups]
    for n, (b, c) in enumerate(zip(groups, costs, strict=True), 1):
        print(f"batch {n}: {len(b)} point(s), estimated "
              + (f"${c:.4f}" if c is not None else "cost unknown (no model or price for harvest)"))
    total = sum(c for c in costs if c is not None)
    print(f"{len(candidates)} remember: candidate(s); {len(groups)} batch(es), estimated ${total:.4f}")

    grouped = False
    if args.live and groups:
        cap = env_float("REVIEW_BUDGET_PER_HARVEST_USD")
        monthly = env_float("REVIEW_BUDGET_MONTHLY_USD")
        reason = None
        if not model or price is None:
            reason = "no model or price is set for the harvest (REVIEW_MODELS, REVIEW_MODEL_PRICES)"
        elif not env("ANTHROPIC_API_KEY"):
            reason = "no model key (REVIEWER_ANTHROPIC_API_KEY)"
        elif cap <= 0 or monthly <= 0:
            reason = "the harvest budget is 0"
        elif total > cap:
            reason = f"the estimate ${total:.4f} is over the harvest cap ${cap:.2f}"
        api = Api(env("API_URL", "https://api.kaianolevine.com"), env("API_KEY")) if env("API_KEY") else None
        if reason is None and api is not None:
            spent = float(api.spend().get("cost_usd") or 0)
            if spent + total > monthly:
                reason = f"this month's review spend ${spent:.2f} is at the monthly cap ${monthly:.2f}"
        if reason is None and api is None:
            reason = "no reviewer API key (REVIEWER_API_KEY) to record the cost"
        if reason:
            print(f"::notice::Not grouped: {reason}. Only remember: candidates are carried.")
        else:
            cost = 0.0
            for b in groups:
                response = call_model(model, batch_text(b))
                cost += usage_cost(response.get("usage") or {}, price)
                for block in response.get("content") or []:
                    if block.get("type") == "tool_use":
                        for c in block["input"].get("candidates") or []:
                            urls = [points[i].get("url") or f"point {i}" for i in c.get("points") or []
                                    if 0 <= i < len(points)]
                            candidates.append({
                                "title": c["title"], "description": c["description"],
                                "check_notes": c["check_notes"], "evidence": urls,
                            })
            api.record({"repository": args.standards_repo, "kind": "harvest",
                        "outcome": "reviewed", "cost_usd": round(cost, 6)})
            grouped = True
            print(f"Grouped {len(groups)} batch(es) for ${cost:.4f}; recorded.")

    kept = [c for c in candidates if not is_rejected(c["title"], rejected)]
    if len(kept) < len(candidates):
        print(f"Dropped {len(candidates) - len(kept)} candidate(s) matching a recorded rejection.")
    Path(args.out).write_text(
        json.dumps({"candidates": kept, "live": args.live, "grouped": grouped}, indent=2)
    )
    print(f"{len(kept)} candidate(s) {'proposed' if args.live else '(dry-run: nothing written)'}.")
    return 0


# ── write-rules ───────────────────────────────────────────────────────────


def _block(text: str, indent: str) -> str:
    return "\n".join(indent + line if line.strip() else "" for line in text.strip().splitlines())


def rule_yaml(rule_id: str, c: dict[str, Any]) -> str:
    notes = c["check_notes"].strip()
    if not notes.startswith("LLM CHECK."):
        notes = "LLM CHECK.\n" + notes
    title = c["title"].replace('"', "'").strip()
    return (
        f"\n  - id: {rule_id}\n"
        f'    title: "{title}"\n'
        "    status: convention\n"
        "    dimension: structural_conformance\n"
        "    severity: WARN\n"
        "    applies_to: [all]\n"
        "    description: |\n"
        f"{_block(c['description'], '      ')}\n"
        "    checkable: true\n"
        "    check_notes: |\n"
        f"{_block(notes, '      ')}\n"
    )


def write_rules(args: argparse.Namespace) -> int:
    candidates = json.loads(Path(args.candidates).read_text())["candidates"]
    standards = Path(args.standards_dir) / "coding-standards"
    rules = standards / "general.yaml"
    text = rules.read_text()
    used = [int(n) for n in re.findall(r"^\s*-\s*id:\s*CODE-(\d{3})", text, re.MULTILINE)]
    next_id = max(used, default=0) + 1
    if re.search(r"^standards:\s*\[\]\s*$", text, re.MULTILINE):
        text = re.sub(r"^standards:\s*\[\]\s*$", "standards:", text, flags=re.MULTILINE)
    body = ["Candidate coding standards from this month's harvest. Merge, edit or",
            "reject each; record a rejected one in coding-standards/rejected.md.", ""]
    for c in candidates:
        rule_id = f"CODE-{next_id:03d}"
        next_id += 1
        text = text.rstrip("\n") + "\n" + rule_yaml(rule_id, c)
        body.append(f"- **{rule_id}** {c['title']}")
        body += [f"  - {e}" for e in c.get("evidence") or []]
    rules.write_text(text)
    (Path(args.standards_dir).parent / "harvest-pr.md").write_text("\n".join(body) + "\n")
    print(f"Wrote {len(candidates)} candidate rule(s) to {rules}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    col = sub.add_parser("collect", help="read review threads, the inbox and rejections")
    col.add_argument("--since", required=True)
    col.add_argument("--org", default="mini-app-polis")
    col.add_argument("--standards-repo", default="ecosystem-standards")
    col.add_argument("--out", required=True)
    pro = sub.add_parser("propose", help="group points into candidates (dry-run unless --live)")
    pro.add_argument("points")
    pro.add_argument("--out", required=True)
    pro.add_argument("--live", action="store_true")
    pro.add_argument("--standards-repo", default="ecosystem-standards")
    wr = sub.add_parser("write-rules", help="append candidates as rules")
    wr.add_argument("candidates")
    wr.add_argument("--standards-dir", required=True)
    args = parser.parse_args(argv)
    try:
        return {"collect": collect, "propose": propose, "write-rules": write_rules}[args.command](args)
    except Failure as exc:
        print(f"::error::{exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
