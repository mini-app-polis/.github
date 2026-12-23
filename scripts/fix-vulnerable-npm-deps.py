#!/usr/bin/env python3
"""Clear the dependency audit's findings in an npm repository.

The npm counterpart of fix-vulnerable-pnpm-deps.py, run by dependency-fix.yml
for a repository with a package-lock.json on `dev` (and no uv.lock or
pnpm-lock.yaml). It audits what the gate audits (security.yml's Node
dependency audit) with the pnpm script's own audit: osv-scanner over the
repository's lockfiles, which honours an osv-scanner.toml beside a lockfile.

Two passes, the second only for what the first leaves:

1. Re-lock. Each flagged package is updated in the lock alone, with
   `npm update <name> --package-lock-only`: every copy of it moves to the
   newest release its dependents' declared ranges allow, and nothing else in
   the lock changes. Most advisories end here, because the fix is a patch
   release inside the range that pulled the package in.
2. Raise. A package still flagged gets the pnpm script's edit, in npm's
   form. A direct dependency, resolved at the flagged version, has its
   declared range raised to the smallest version that clears every advisory
   against it, keeping its `^`, `~` or exact form. Anything else gets an
   `overrides` entry for the locked version's release line (`name@7`) that
   moves it to `^fixed`; an override already under the same key, or the bare
   name, is raised instead. The lock is re-resolved with
   `npm install --package-lock-only`, which keeps every other resolution that
   still satisfies its range. An edit the lock will not resolve, or that does
   not clear its advisory, is dropped, so package.json only ever gains
   entries that did something.

Whatever is written must also install in the repository's own CI, which runs
`npm ci` with the npm its Node ships, not the npm 11 used here. The two do
not always apply an override alike: npm 10 has left a nested copy of a
package out of a `name@<range>` override that npm 11 applied to it, and then
refuses the lock as out of sync. So each edit is tried with CI's npm
(`npm ci --dry-run`). An override it refuses is retried under the bare
package name, when every locked copy is one being fixed, and dropped if that
is refused too. A lock CI's npm would still refuse is never written.

npm 11 or later is required: an older npm drops the `libc` fields of
platform-specific packages from any lock it rewrites, which would churn every
optional native binary in a pull request meant to move one package. The
script refuses to run on an older npm.

Usage: fix-vulnerable-npm-deps.py <repo-dir>

Writes the same outputs and files as the uv and pnpm scripts:
  $GITHUB_OUTPUT  changed (package.json or package-lock.json modified and
                  something cleared), remaining (advisories still reported)
  fix-subject.txt, fix-body.md, fix-report.md in the current directory

Exit status is 0 whether or not anything was fixed; a non-zero exit is an
audit or a re-lock that could not run at all.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def _load_pnpm():
    """The pnpm script, for its audit and its version arithmetic."""
    path = Path(__file__).resolve().parent / "fix-vulnerable-pnpm-deps.py"
    spec = importlib.util.spec_from_file_location("fix_vulnerable_pnpm_deps", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pnpm = _load_pnpm()
vkey = pnpm.vkey
target = pnpm.target
selector = pnpm.selector
bump_spec = pnpm.bump_spec
advisory_id = pnpm.advisory_id
run = pnpm.run

LOCK = "package-lock.json"
MANIFEST = "package.json"
DIRECT_SECTIONS = pnpm.DIRECT_SECTIONS
NPM_MIN_MAJOR = 11
# The npm the pipeline's `npm ci` runs: the one its default Node ships.
CI_NPM = "npm@10"
# Lock only: no install, no lifecycle scripts, and none of npm's own
# audit or funding chatter in the log.
LOCK_ONLY = ["--package-lock-only", "--ignore-scripts", "--no-audit", "--no-fund"]


def audit(repo: Path) -> dict[tuple[str, str], list[dict]]:
    """(name, version) -> its OSV findings, as security.yml scans."""
    return pnpm.audit(repo)


def npm(args: list[str], repo: Path) -> subprocess.CompletedProcess[str]:
    return run(["npm", *args, *LOCK_ONLY], repo, check=False)


def require_npm(repo: Path) -> None:
    version = run(["npm", "--version"], repo).stdout.strip()
    if vkey(version)[0] < NPM_MIN_MAJOR:
        raise SystemExit(
            f"npm {version} would strip the lock's libc fields; "
            f"npm {NPM_MIN_MAJOR} or later is required."
        )


def ci_refusal(repo: Path) -> str:
    """Why CI's `npm ci` would refuse this lock, or "" when it would install."""
    proc = run(
        ["npx", "--yes", CI_NPM, "ci", "--dry-run", *LOCK_ONLY[1:]], repo, check=False
    )
    if proc.returncode == 0:
        return ""
    lines = [
        line.removeprefix("npm error").strip()
        for line in proc.stderr.splitlines()
        if re.match(r"npm error (Missing|Invalid):", line)
    ]
    return "; ".join(lines[:3]) or proc.stderr.strip()[-300:] or "no output"


# --- the manifest and lock --------------------------------------------------


def package_name(key: str, entry: dict) -> str:
    """The package a lock entry holds: its `name` (an alias's real name), or its path."""
    return str(entry.get("name") or key.rpartition("node_modules/")[2])


def locked_versions(repo: Path) -> dict[str, list[str]]:
    lock = json.loads((repo / LOCK).read_text())
    versions: dict[str, list[str]] = {}
    for key, entry in (lock.get("packages") or {}).items():
        if not key.startswith("node_modules/") and "/node_modules/" not in key:
            continue  # the root, or a workspace's own entry
        if entry.get("link") or "version" not in entry:
            continue
        versions.setdefault(package_name(key, entry), []).append(entry["version"])
    return {n: sorted(set(vs), key=vkey) for n, vs in versions.items()}


def direct_versions(repo: Path) -> dict[str, str]:
    """The root's direct dependencies, at their locked versions."""
    packages = json.loads((repo / LOCK).read_text()).get("packages") or {}
    root = packages.get("") or {}
    versions: dict[str, str] = {}
    for section in DIRECT_SECTIONS:
        for name in root.get(section) or {}:
            entry = packages.get(f"node_modules/{name}") or {}
            if "version" in entry:
                versions[name] = entry["version"]
    return versions


class Edit:
    """One change to package.json that should clear one package's findings."""

    def __init__(
        self,
        name: str,
        pairs: list[tuple[str, str]],
        fixed: str,
        section: str | None,
        key: str,
        value: str,
    ) -> None:
        self.name, self.pairs, self.fixed = name, pairs, fixed
        self.section, self.key, self.value = section, key, value

    def apply(self, manifest: dict) -> None:
        if self.section:
            manifest[self.section][self.key] = self.value
        else:
            manifest.setdefault("overrides", {})[self.key] = self.value

    def bare(self, locked: dict[str, list[str]]) -> Edit | None:
        """This override under the bare package name, or None.

        A bare name moves every copy, so only when each locked copy is one
        this edit is fixing: a copy on another release line stays where it is.
        """
        if self.section or self.key == self.name:
            return None
        if set(locked.get(self.name, [])) != {v for _, v in self.pairs}:
            return None
        return Edit(self.name, self.pairs, self.fixed, None, self.name, self.value)

    def describe(self, original: dict) -> str:
        if self.section:
            was = original[self.section][self.key]
            return f"`{self.section}` `{self.key}`: `{was}` → `{self.value}`"
        return f'override `"{self.key}": "{self.value}"`'


def plan(
    repo: Path, manifest: dict, findings: dict[tuple[str, str], list[dict]]
) -> tuple[list[Edit], list[str]]:
    direct = direct_versions(repo)
    overrides = manifest.get("overrides") or {}
    edits: dict[str, Edit] = {}
    skipped: list[str] = []
    for (name, version), found in sorted(findings.items()):
        fixed = target(name, version, found)
        if fixed is None:
            skipped.append(f"{name} {version}: no fixed version is published")
            continue
        section = next(
            (s for s in DIRECT_SECTIONS if name in (manifest.get(s) or {})), None
        )
        if section and direct.get(name) == version:
            spec = bump_spec(manifest[section][name], fixed)
            if spec is None:
                skipped.append(
                    f"{name} {version}: declared as `{manifest[section][name]}`, "
                    "which has no simple range to raise"
                )
                continue
            edit = Edit(name, [(name, version)], fixed, section, name, spec)
        else:
            key = (
                name
                if isinstance(overrides.get(name), str)
                else selector(name, version, fixed)
            )
            edit = Edit(name, [(name, version)], fixed, None, key, f"^{fixed}")
        ident = f"{edit.section}:{edit.key}"
        if ident in edits:
            prior = edits[ident]
            prior.pairs += edit.pairs
            if vkey(fixed) > vkey(prior.fixed):
                prior.fixed, prior.value = fixed, edit.value
        else:
            edits[ident] = edit
    return list(edits.values()), skipped


def write_manifest(repo: Path, original_text: str, edits: list[Edit]) -> None:
    manifest = json.loads(original_text)
    for edit in edits:
        edit.apply(manifest)
    indent = re.search(r'\n([ \t]+)"', original_text)
    text = json.dumps(manifest, indent=indent[1] if indent else 2, ensure_ascii=False)
    (repo / MANIFEST).write_text(text + "\n")


def relock(repo: Path) -> subprocess.CompletedProcess[str]:
    return npm(["install"], repo)


def restore(repo: Path, manifest_text: str, lock_text: str) -> None:
    (repo / MANIFEST).write_text(manifest_text)
    (repo / LOCK).write_text(lock_text)


# --- the two passes -----------------------------------------------------------


def update_pass(
    repo: Path, before: dict[tuple[str, str], list[dict]], skipped: list[str]
) -> None:
    """`npm update` each flagged package in the lock; a failed update is undone."""
    for name in sorted({n for n, _ in before}):
        lock_text = (repo / LOCK).read_text()
        proc = npm(["update", name], repo)
        if proc.returncode != 0:
            (repo / LOCK).write_text(lock_text)
            skipped.append(f"{name}: `npm update` failed: {proc.stderr.strip()[-300:]}")


def raise_pass(
    repo: Path,
    original: dict,
    manifest_text: str,
    lock_text: str,
    flagged: dict[tuple[str, str], list[dict]],
    skipped: list[str],
) -> tuple[list[Edit], dict[tuple[str, str], list[dict]]]:
    """The package.json edits that clear what the update left, and the audit after."""
    edits, more = plan(repo, original, flagged)
    skipped += more

    # Each edit is kept only if the lock still resolves with it and CI's npm
    # would install the result.
    locked = locked_versions(repo)
    kept: list[Edit] = []
    for edit in edits:
        for attempt in filter(None, (edit, edit.bare(locked))):
            write_manifest(repo, manifest_text, kept + [attempt])
            if relock(repo).returncode != 0:
                problem = "does not resolve"
            elif refusal := ci_refusal(repo):
                problem = f"resolves, but CI's `npm ci` refuses the lock: {refusal}"
            else:
                problem = ""
            restore(repo, manifest_text, lock_text)
            if not problem:
                kept.append(attempt)
                break
            skipped.append(f"{edit.name}: {attempt.describe(original)} {problem}")
            if problem == "does not resolve":
                break
    if not kept:
        return [], flagged
    write_manifest(repo, manifest_text, kept)
    relock(repo).check_returncode()
    after = audit(repo)

    # Then only if it cleared what it was for.
    cleared = [e for e in kept if not any(p in after for p in e.pairs)]
    if len(cleared) == len(kept):
        return cleared, after
    for edit in kept:
        if edit not in cleared:
            skipped.append(
                f"{edit.name}: {edit.describe(original)} resolves, "
                "but does not clear the advisory"
            )
    restore(repo, manifest_text, lock_text)
    if not cleared:
        return [], flagged
    write_manifest(repo, manifest_text, cleared)
    relock(repo).check_returncode()
    return cleared, audit(repo)


def main() -> None:
    repo = Path(sys.argv[1]).resolve()
    require_npm(repo)
    manifest_text = (repo / MANIFEST).read_text()
    lock_text = (repo / LOCK).read_text()
    original = json.loads(manifest_text)
    before = audit(repo)
    skipped: list[str] = []

    # 1. Re-lock each flagged package within its dependents' ranges.
    if before:
        update_pass(repo, before, skipped)
    updated_lock = (repo / LOCK).read_text()
    after_update = audit(repo) if updated_lock != lock_text else before
    relocked = sorted(
        {n for n, _ in before} - {n for n, _ in after_update},
    )

    # 2. Raise a range, or override, for what is left.
    edits: list[Edit] = []
    after = after_update
    if after_update:
        edits, after = raise_pass(
            repo, original, manifest_text, updated_lock, after_update, skipped
        )

    def is_changed() -> bool:
        return (repo / MANIFEST).read_text() != manifest_text or (
            repo / LOCK
        ).read_text() != lock_text

    # A pull request CI cannot install is worth less than the red job that
    # says why there is none.
    if is_changed() and (refusal := ci_refusal(repo)):
        restore(repo, manifest_text, lock_text)
        relocked, edits, after = [], [], before
        skipped.append(f"CI's `npm ci` refuses the re-locked result: {refusal}")

    changed = is_changed()
    cleared_any = len(after) < len(before) or sum(map(len, after.values())) < sum(
        map(len, before.values())
    )
    locked = locked_versions(repo) if changed else {}
    remaining = sum(len(f) for f in after.values())

    def ids_for(pairs: list[tuple[str, str]]) -> str:
        return ", ".join(sorted({advisory_id(f) for p in pairs for f in before[p]}))

    lines: list[tuple[str, str]] = []
    for name in relocked:
        pairs = [p for p in before if p[0] == name]
        was = ", ".join(sorted({v for _, v in pairs}, key=vkey))
        now = ", ".join(locked.get(name, [])) or "?"
        lines.append((name, f"- {name} {was} → {now} for {ids_for(pairs)}, by re-locking"))
    for edit in edits:
        was = ", ".join(sorted({v for _, v in edit.pairs}, key=vkey))
        now = ", ".join(locked.get(edit.name, [])) or "?"
        lines.append(
            (
                edit.name,
                f"- {edit.name} {was} → {now} for {ids_for(edit.pairs)}, "
                f"by {edit.describe(original)}",
            )
        )
    lines.sort()
    fixed_names = sorted({n for n, _ in lines})

    subject = (
        "fix(deps): patch vulnerable dependencies (" + ", ".join(fixed_names) + ")"
    )
    body_lines = ["Re-locked to clear the dependency audit (SEC-003):", ""]
    body_lines += [line for _, line in lines]
    body_lines += ["", "Opened by dependency-fix.yml in mini-app-polis/.github."]

    report = ["## Dependency fix", ""]
    if not before:
        report.append("The audit is clean; nothing to fix.")
    else:
        report += (
            body_lines[2:-2] if lines else ["Nothing could be fixed by re-locking."]
        )
    if after:
        report += ["", "### Not cleared", ""]
        for (name, version), found in sorted(after.items()):
            for finding in found:
                report.append(f"- {name} {version}: {advisory_id(finding)}")
        if skipped:
            report += [""] + [f"- {s}" for s in skipped]
        report += [
            "",
            (
                "Either no fixed version exists yet, or a declared range — this repo's or a "
                "dependency's — keeps the lock below it. Find what pulls it in with "
                "`npm explain <name>`."
            ),
        ]

    Path("fix-subject.txt").write_text(subject + "\n")
    Path("fix-body.md").write_text("\n".join(body_lines) + "\n")
    Path("fix-report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report))

    if out := os.environ.get("GITHUB_OUTPUT"):
        with open(out, "a") as fh:
            fh.write(f"changed={'true' if changed and cleared_any else 'false'}\n")
            fh.write(f"remaining={remaining}\n")


if __name__ == "__main__":
    main()
