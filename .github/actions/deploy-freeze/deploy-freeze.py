"""The event deploy freeze (README, "The event deploy freeze").

A merge to main is held in the repositories pipeline.yaml's `deploy_freeze`
lists while an event is on. An event's freeze runs from the day before its
start date through its end date, whole days in the event's own timezone, and
is over the day after it ends. The dates come from the public events list,
and every event on it counts.

    python3 deploy-freeze.py repos
        The repositories under the freeze, one per line.

    python3 deploy-freeze.py check
        Decides for one pull request, REPO (owner/name) and PR (its number).
        Exits 1 to hold it: a freeze is on and it does not carry the override
        label. Exits 0 otherwise, and says who added the label when that is
        why. Dates that cannot be read are a warning, never a hold.

GH_TOKEN reads pull requests. EVENTS_URL is the events list. For tests only:
FREEZE_NOW, an ISO time with an offset, stands for the present,
FREEZE_RETRY_SECONDS is the wait between tries, and GITHUB_API_URL is where
GitHub answers.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

LABEL = "deploy-freeze-override"
# A named client: the API is behind Cloudflare, which refuses unidentified ones.
USER_AGENT = "mini-app-polis-deploy-freeze/1 (+https://github.com/mini-app-polis/.github)"
SETTINGS = Path(__file__).resolve().parents[3] / "pipeline.yaml"


def annotate(level: str, text: str) -> None:
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::{level} title=Deploy freeze::{text}")


def report(level: str, text: str) -> None:
    """An annotation and a line of the run's summary."""
    annotate(level, text)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as summary:
            summary.write(f"**Deploy freeze.** {text}\n\n")


def frozen_repos() -> list[str]:
    """The items of the `deploy_freeze` list, up to the next top-level line."""
    block = re.search(
        r"^deploy_freeze:[^\n]*\n((?:[ \t#-][^\n]*\n|\n)*)", SETTINGS.read_text(), re.M
    )
    return re.findall(r"^\s*-\s*\"?([\w.-]+)", block[1] if block else "", re.M)


def request(url: str, token: str = ""):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    asked = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(asked, timeout=20) as answer:
        return json.loads(answer.read())


def github(path: str):
    base = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    return request(f"{base}/{path}", os.environ["GH_TOKEN"])


def read_events() -> list | None:
    """The events list, or None, with a warning, when it cannot be read."""
    tries = 3
    for attempt in range(1, tries + 1):
        try:
            events = request(os.environ["EVENTS_URL"])["data"]
            if not isinstance(events, list):
                raise TypeError("`data` is not a list")
            return events
        except (OSError, ValueError, KeyError, TypeError) as exc:
            why = f"{type(exc).__name__}: {exc}"
        if attempt < tries:
            time.sleep(float(os.environ.get("FREEZE_RETRY_SECONDS", "5")))
    report(
        "warning",
        f"The event dates could not be read ({why}), so the freeze is not enforced.",
    )
    return None


def events_on(events: list, now: datetime) -> list[tuple[str, date, date]]:
    """The events whose freeze is on: (name, start, end)."""
    found = []
    for event in events:
        try:
            start = date.fromisoformat(event["start_date"])
            end = date.fromisoformat(event["end_date"])
            today = now.astimezone(ZoneInfo(event["timezone"])).date()
            name = str(event.get("name") or "an unnamed event")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            name = event.get("name") if isinstance(event, dict) else event
            report("warning", f"The dates of {name!r} could not be read ({exc!r}), so it is not counted.")
            continue
        if start - timedelta(days=1) <= today <= end:
            found.append((name, start, end))
    return found


def current_time() -> datetime:
    fixed = os.environ.get("FREEZE_NOW")
    return datetime.fromisoformat(fixed) if fixed else datetime.now(timezone.utc)


def labelled(pull: dict) -> bool:
    return any(label["name"] == LABEL for label in pull["labels"])


def label_added_by(repo: str, number: str) -> str:
    """Who put the override on, and when. Never a reason to refuse it."""
    added, page = None, 1
    try:
        while batch := github(f"repos/{repo}/issues/{number}/events?per_page=100&page={page}"):
            for event in batch:
                if event["event"] == "labeled" and event["label"]["name"] == LABEL:
                    added = f"{event['actor']['login']} at {event['created_at']}"
            page += 1
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return added or "someone (GitHub did not say who)"


def check() -> int:
    repo, number = os.environ["REPO"], os.environ["PR"]
    if repo.split("/")[-1] not in frozen_repos():
        print(f"{repo} is not under the event deploy freeze.")
        return 0
    events = read_events()
    if events is None:
        return 0
    on = events_on(events, current_time())
    if not on:
        print("No event's freeze is on.")
        return 0
    named = "; ".join(f"{name}, {start} to {end}" for name, start, end in on)
    # Read now, not from the event that started the run: a re-run keeps the
    # event it began with, so a label added since is not in it.
    try:
        overridden = labelled(github(f"repos/{repo}/pulls/{number}"))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report("error", f"Held for {named}. The pull request's labels could not be read ({exc!r}); re-run this job.")
        return 1
    if overridden:
        report("notice", f"Overridden for {named}: `{LABEL}` was added to #{number} by {label_added_by(repo, number)}.")
        return 0
    opens = max(end for _, _, end in on) + timedelta(days=1)
    report(
        "error",
        f"Held for {named}. Merge on or after {opens}, or add the label `{LABEL}` "
        "to the pull request and re-run this job.",
    )
    return 1


def main(argv: list[str]) -> int:
    if argv == ["repos"]:
        print("\n".join(frozen_repos()))
        return 0
    if argv == ["check"]:
        return check()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
