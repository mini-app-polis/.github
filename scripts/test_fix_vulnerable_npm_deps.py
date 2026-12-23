"""Unit tests for scripts/fix-vulnerable-npm-deps.py. No network, no npm.

osv-scanner is replaced by an audit that flags what a stand-in advisory list
says is vulnerable in the lock as it stands, and npm by a stand-in that
rewrites package-lock.json the way `npm update` and `npm install
--package-lock-only` would for these small fixtures.

Run by the self-test, and by hand:

    python3 scripts/test_fix_vulnerable_npm_deps.py
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent

# The fixer imports the pnpm fixer for its audit, and that imports yaml at
# the top; nothing on the npm path reads YAML, so a runner's bare Python
# runs these without installing it.
try:
    import yaml  # noqa: F401
except ModuleNotFoundError:
    sys.modules["yaml"] = types.ModuleType("yaml")
_spec = importlib.util.spec_from_file_location(
    "fix_vulnerable_npm_deps", HERE / "fix-vulnerable-npm-deps.py"
)
assert _spec and _spec.loader
fix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fix)

GHSA = "GHSA-rfgr-cjwv-66j6"


def record(name: str, fixed: str | None, ident: str = GHSA) -> dict:
    events: list[dict] = [{"introduced": "0"}]
    if fixed:
        events.append({"fixed": fixed})
    return {
        "id": ident,
        "affected": [
            {
                "package": {"ecosystem": "npm", "name": name},
                "ranges": [{"type": "SEMVER", "events": events}],
            }
        ],
    }


def finding(name: str, fixed: str | None, ident: str = GHSA) -> dict:
    rec = record(name, fixed, ident)
    return {"ids": [ident], "records": [rec]}


def lock_for(packages: dict[str, dict], root: dict | None = None) -> dict:
    return {
        "name": "site",
        "lockfileVersion": 3,
        "requires": True,
        "packages": {"": root or {"name": "site"}, **packages},
    }


class Fleet:
    """A repo on disk, with stand-ins for the audit and npm.

    `advisories`: name -> fixed version (None: no fix published).
    `registry`: name -> published versions.
    `caps`: name -> the highest version its dependents' ranges allow.
    `unresolvable`: override keys that npm refuses to resolve.
    `ci_refuses`: override keys whose lock CI's npm refuses; `None` in it
    refuses every lock.
    """

    def __init__(
        self,
        tmp: Path,
        manifest: dict,
        lock: dict,
        advisories: dict[str, str | None],
        registry: dict[str, list[str]],
        caps: dict[str, str] | None = None,
        unresolvable: set[str] | None = None,
        ci_refuses: set[str | None] | None = None,
    ) -> None:
        self.repo = tmp / "repo"
        self.repo.mkdir()
        (self.repo / "package.json").write_text(json.dumps(manifest, indent=2) + "\n")
        (self.repo / "package-lock.json").write_text(json.dumps(lock, indent=2) + "\n")
        self.advisories = advisories
        self.registry = registry
        self.caps = caps or {}
        self.unresolvable = unresolvable or set()
        self.ci_refuses = ci_refuses or set()
        self.calls: list[list[str]] = []

    # osv-scanner
    def audit(self, repo: Path) -> dict:
        found: dict = {}
        for name, versions in fix.locked_versions(repo).items():
            if name not in self.advisories:
                continue
            fixed = self.advisories[name]
            for version in versions:
                if fixed is None or fix.vkey(version) < fix.vkey(fixed):
                    found[(name, version)] = [finding(name, fixed)]
        return found

    # npm
    def newest(self, name: str, floor: str | None = None, cap: str | None = None) -> str:
        options = [
            v
            for v in self.registry[name]
            if (floor is None or fix.vkey(v) >= fix.vkey(floor))
            and (cap is None or fix.vkey(v) <= fix.vkey(cap))
        ]
        return max(options, key=fix.vkey)

    def set_version(self, name: str, version: str) -> None:
        path = self.repo / "package-lock.json"
        lock = json.loads(path.read_text())
        for key, entry in lock["packages"].items():
            if key and fix.package_name(key, entry) == name:
                entry["version"] = version
        path.write_text(json.dumps(lock, indent=2) + "\n")

    def npm(self, args: list[str], repo: Path) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        if args[0] == "update":
            name = args[1]
            self.set_version(name, self.newest(name, cap=self.caps.get(name)))
            return subprocess.CompletedProcess(args, 0, "", "")
        if args[0] == "install":
            manifest = json.loads((repo / "package.json").read_text())
            for key, value in (manifest.get("overrides") or {}).items():
                if key in self.unresolvable:
                    return subprocess.CompletedProcess(args, 1, "", "ERESOLVE")
                name = key.split("@")[0] if not key.startswith("@") else "@" + key[1:].split("@")[0]
                self.set_version(name, self.newest(name, floor=value.lstrip("^~")))
            for section in fix.DIRECT_SECTIONS:
                for name, spec in (manifest.get(section) or {}).items():
                    if name in self.registry and spec[:1] in "^~":
                        lock = json.loads((repo / "package-lock.json").read_text())
                        current = lock["packages"][f"node_modules/{name}"]["version"]
                        if fix.vkey(current) < fix.vkey(spec[1:]):
                            self.set_version(name, self.newest(name, floor=spec[1:]))
            return subprocess.CompletedProcess(args, 0, "", "")
        raise AssertionError(f"unexpected npm call {args}")

    # CI's `npm ci --dry-run`
    def ci_refusal(self, repo: Path) -> str:
        overrides = self.manifest().get("overrides") or {}
        refused = None in self.ci_refuses or self.ci_refuses & set(overrides)
        return "Missing: semver@7.8.5 from lock file" if refused else ""

    def run_main(self) -> dict[str, str]:
        out = self.repo.parent / "github_output"
        out.write_text("")
        cwd = os.getcwd()
        os.chdir(self.repo.parent)
        try:
            with mock.patch.object(fix, "audit", self.audit), mock.patch.object(
                fix, "npm", self.npm
            ), mock.patch.object(fix, "ci_refusal", self.ci_refusal), mock.patch.object(fix, "require_npm", lambda repo: None), mock.patch.dict(
                os.environ, {"GITHUB_OUTPUT": str(out)}
            ), mock.patch.object(sys, "argv", ["fix", str(self.repo)]), contextlib.redirect_stdout(
                io.StringIO()
            ):
                fix.main()
        finally:
            os.chdir(cwd)
        outputs = dict(line.split("=", 1) for line in out.read_text().split())
        outputs["report"] = (self.repo.parent / "fix-report.md").read_text()
        outputs["body"] = (self.repo.parent / "fix-body.md").read_text()
        outputs["subject"] = (self.repo.parent / "fix-subject.txt").read_text().strip()
        return outputs

    def manifest(self) -> dict:
        return json.loads((self.repo / "package.json").read_text())

    def lock_versions(self) -> dict[str, list[str]]:
        return fix.locked_versions(self.repo)


SEMVER = ["7.8.4", "7.8.5", "7.8.6", "7.9.0"]
ASTRO_LOCK = lock_for(
    {
        "node_modules/astro": {"version": "7.4.14", "dependencies": {"semver": "^7.6.0"}},
        "node_modules/semver": {"version": "7.8.5"},
        "node_modules/@img/sharp-linux-x64": {
            "version": "0.34.5",
            "optional": True,
            "libc": ["glibc"],
        },
    },
    root={"name": "site", "dependencies": {"astro": "^7.4.0"}},
)
MANIFEST = {"name": "site", "dependencies": {"astro": "^7.4.0"}}


class LockReading(unittest.TestCase):
    def test_locked_versions_reads_nested_scoped_aliased_and_skips_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            lock = lock_for(
                {
                    "node_modules/semver": {"version": "7.8.5"},
                    "node_modules/a/node_modules/semver": {"version": "6.3.1"},
                    "node_modules/@scope/pkg": {"version": "1.2.3"},
                    "node_modules/old-semver": {"name": "semver", "version": "5.7.2"},
                    "node_modules/local": {"resolved": "packages/local", "link": True},
                    "packages/local": {"version": "0.0.0"},
                }
            )
            (repo / "package-lock.json").write_text(json.dumps(lock))
            self.assertEqual(
                fix.locked_versions(repo),
                {"semver": ["5.7.2", "6.3.1", "7.8.5"], "@scope/pkg": ["1.2.3"]},
            )

    def test_direct_versions_are_the_roots_dependencies_at_the_top_level(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            lock = lock_for(
                {
                    "node_modules/semver": {"version": "7.8.5"},
                    "node_modules/vite": {"version": "7.1.0"},
                    "node_modules/x/node_modules/semver": {"version": "6.3.1"},
                },
                root={
                    "dependencies": {"semver": "^7.0.0"},
                    "devDependencies": {"vite": "^7.0.0"},
                },
            )
            (repo / "package-lock.json").write_text(json.dumps(lock))
            self.assertEqual(
                fix.direct_versions(repo), {"semver": "7.8.5", "vite": "7.1.0"}
            )


class Planning(unittest.TestCase):
    def plan(self, manifest: dict, lock: dict, findings: dict):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "package-lock.json").write_text(json.dumps(lock))
            return fix.plan(repo, manifest, findings)

    def test_a_direct_dependency_has_its_range_raised_in_the_same_form(self) -> None:
        lock = lock_for(
            {"node_modules/semver": {"version": "7.8.5"}},
            root={"devDependencies": {"semver": "~7.8.0"}},
        )
        edits, skipped = self.plan(
            {"devDependencies": {"semver": "~7.8.0"}},
            lock,
            {("semver", "7.8.5"): [finding("semver", "7.8.6")]},
        )
        self.assertEqual(skipped, [])
        self.assertEqual(
            [(e.section, e.key, e.value) for e in edits],
            [("devDependencies", "semver", "~7.8.6")],
        )

    def test_a_transitive_dependency_gets_an_override_for_its_release_line(self) -> None:
        edits, _ = self.plan(
            MANIFEST, ASTRO_LOCK, {("semver", "7.8.5"): [finding("semver", "7.8.6")]}
        )
        self.assertEqual(
            [(e.section, e.key, e.value) for e in edits], [(None, "semver@7", "^7.8.6")]
        )

    def test_an_existing_bare_override_is_raised_instead(self) -> None:
        manifest = {**MANIFEST, "overrides": {"semver": "^7.8.0"}}
        edits, _ = self.plan(
            manifest, ASTRO_LOCK, {("semver", "7.8.5"): [finding("semver", "7.8.6")]}
        )
        self.assertEqual([(e.key, e.value) for e in edits], [("semver", "^7.8.6")])

    def test_two_copies_on_one_line_share_one_override_at_the_higher_fix(self) -> None:
        findings = {
            ("semver", "7.8.4"): [finding("semver", "7.8.5", "GHSA-aaaa-aaaa-aaaa")],
            ("semver", "7.8.5"): [finding("semver", "7.8.6")],
        }
        edits, _ = self.plan(MANIFEST, ASTRO_LOCK, findings)
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0].value, "^7.8.6")
        self.assertEqual(len(edits[0].pairs), 2)

    def test_no_published_fix_is_skipped(self) -> None:
        edits, skipped = self.plan(
            MANIFEST, ASTRO_LOCK, {("semver", "7.8.5"): [finding("semver", None)]}
        )
        self.assertEqual(edits, [])
        self.assertIn("no fixed version is published", skipped[0])

    def test_a_declaration_with_no_simple_range_is_skipped(self) -> None:
        lock = lock_for(
            {"node_modules/semver": {"version": "7.8.5"}},
            root={"dependencies": {"semver": "github:npm/node-semver"}},
        )
        edits, skipped = self.plan(
            {"dependencies": {"semver": "github:npm/node-semver"}},
            lock,
            {("semver", "7.8.5"): [finding("semver", "7.8.6")]},
        )
        self.assertEqual(edits, [])
        self.assertIn("no simple range to raise", skipped[0])


class RequireNpm(unittest.TestCase):
    def version(self, text: str):
        return mock.patch.object(
            fix, "run", lambda cmd, cwd, check=True: subprocess.CompletedProcess(cmd, 0, text, "")
        )

    def test_npm_10_is_refused(self) -> None:
        with self.version("10.9.2\n"), self.assertRaises(SystemExit) as raised:
            fix.require_npm(Path("."))
        self.assertIn("libc", str(raised.exception))

    def test_npm_11_is_accepted(self) -> None:
        with self.version("11.6.2\n"):
            fix.require_npm(Path("."))


class CiRefusal(unittest.TestCase):
    def refusal(self, code: int, stderr: str) -> str:
        with mock.patch.object(
            fix,
            "run",
            lambda cmd, cwd, check=True: subprocess.CompletedProcess(cmd, code, "", stderr),
        ):
            return fix.ci_refusal(Path("."))

    def test_an_installable_lock_is_not_refused(self) -> None:
        self.assertEqual(self.refusal(0, "npm warn deprecated x"), "")

    def test_the_reason_names_what_is_out_of_sync(self) -> None:
        stderr = (
            "npm error code EUSAGE\nnpm error\n"
            "npm error Missing: domutils@3.2.2 from lock file\nnpm error\n"
        )
        self.assertEqual(
            self.refusal(1, stderr), "Missing: domutils@3.2.2 from lock file"
        )

    def test_any_other_failure_is_a_refusal_with_its_output(self) -> None:
        self.assertEqual(self.refusal(1, "npm error network\n"), "npm error network")


class Main(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_a_re_lock_inside_the_range_clears_it_and_leaves_package_json(self) -> None:
        fleet = Fleet(self.tmp, MANIFEST, ASTRO_LOCK, {"semver": "7.8.6"}, {"semver": SEMVER})
        out = fleet.run_main()
        self.assertEqual((out["changed"], out["remaining"]), ("true", "0"))
        self.assertEqual(fleet.manifest(), MANIFEST)
        self.assertEqual(fleet.lock_versions()["semver"], ["7.9.0"])
        self.assertEqual(fleet.calls, [["update", "semver"]])
        self.assertIn(f"semver 7.8.5 → 7.9.0 for {GHSA}, by re-locking", out["body"])
        self.assertEqual(
            out["subject"], "fix(deps): patch vulnerable dependencies (semver)"
        )
        lock = json.loads((fleet.repo / "package-lock.json").read_text())
        self.assertEqual(
            lock["packages"]["node_modules/@img/sharp-linux-x64"]["libc"], ["glibc"]
        )

    def test_a_range_that_caps_the_re_lock_gets_an_override(self) -> None:
        fleet = Fleet(
            self.tmp,
            MANIFEST,
            ASTRO_LOCK,
            {"semver": "7.8.6"},
            {"semver": SEMVER},
            caps={"semver": "7.8.5"},
        )
        out = fleet.run_main()
        self.assertEqual((out["changed"], out["remaining"]), ("true", "0"))
        self.assertEqual(fleet.manifest()["overrides"], {"semver@7": "^7.8.6"})
        self.assertIn('override `"semver@7": "^7.8.6"`', out["body"])

    def test_an_override_that_does_not_resolve_is_dropped_and_reported(self) -> None:
        fleet = Fleet(
            self.tmp,
            MANIFEST,
            ASTRO_LOCK,
            {"semver": "7.8.6"},
            {"semver": SEMVER},
            caps={"semver": "7.8.5"},
            unresolvable={"semver@7"},
        )
        out = fleet.run_main()
        self.assertEqual((out["changed"], out["remaining"]), ("false", "1"))
        self.assertEqual(fleet.manifest(), MANIFEST)
        self.assertIn("does not resolve", out["report"])
        self.assertIn("npm explain", out["report"])

    def test_an_override_cis_npm_refuses_is_retried_under_the_bare_name(self) -> None:
        fleet = Fleet(
            self.tmp,
            MANIFEST,
            ASTRO_LOCK,
            {"semver": "7.8.6"},
            {"semver": SEMVER},
            caps={"semver": "7.8.5"},
            ci_refuses={"semver@7"},
        )
        out = fleet.run_main()
        self.assertEqual((out["changed"], out["remaining"]), ("true", "0"))
        self.assertEqual(fleet.manifest()["overrides"], {"semver": "^7.8.6"})
        self.assertIn('override `"semver": "^7.8.6"`', out["body"])

    def test_the_bare_name_is_not_used_when_it_would_move_another_line(self) -> None:
        lock = lock_for(
            {
                **ASTRO_LOCK["packages"],
                "node_modules/a/node_modules/semver": {"version": "8.0.0"},
            },
            root=ASTRO_LOCK["packages"][""],
        )
        fleet = Fleet(
            self.tmp,
            MANIFEST,
            lock,
            {"semver": "7.8.6"},
            {"semver": SEMVER},
            ci_refuses={"semver@7"},
        )
        # The re-lock would move both copies in this stand-in; leave them be.
        with mock.patch.object(fix, "update_pass", lambda *args: None):
            out = fleet.run_main()
        self.assertEqual((out["changed"], out["remaining"]), ("false", "1"))
        self.assertEqual(fleet.manifest(), MANIFEST)
        self.assertEqual(fleet.lock_versions()["semver"], ["7.8.5", "8.0.0"])
        self.assertIn("CI's `npm ci` refuses the lock", out["report"])

    def test_an_override_refused_under_both_keys_is_dropped_and_reported(self) -> None:
        fleet = Fleet(
            self.tmp,
            MANIFEST,
            ASTRO_LOCK,
            {"semver": "7.8.6"},
            {"semver": SEMVER},
            caps={"semver": "7.8.5"},
            ci_refuses={"semver@7", "semver"},
        )
        out = fleet.run_main()
        self.assertEqual((out["changed"], out["remaining"]), ("false", "1"))
        self.assertEqual(fleet.manifest(), MANIFEST)
        self.assertIn('`"semver@7": "^7.8.6"`', out["report"])
        self.assertIn('`"semver": "^7.8.6"`', out["report"])

    def test_a_re_lock_cis_npm_refuses_is_undone_and_reported(self) -> None:
        fleet = Fleet(
            self.tmp,
            MANIFEST,
            ASTRO_LOCK,
            {"semver": "7.8.6"},
            {"semver": SEMVER},
            ci_refuses={None},
        )
        out = fleet.run_main()
        self.assertEqual((out["changed"], out["remaining"]), ("false", "1"))
        self.assertEqual(fleet.lock_versions()["semver"], ["7.8.5"])
        self.assertIn("refuses the re-locked result", out["report"])

    def test_no_published_fix_fails_the_job_with_the_reason(self) -> None:
        fleet = Fleet(self.tmp, MANIFEST, ASTRO_LOCK, {"semver": None}, {"semver": SEMVER[:2]})
        out = fleet.run_main()
        self.assertEqual((out["changed"], out["remaining"]), ("false", "1"))
        self.assertIn(f"semver 7.8.5: {GHSA}", out["report"])
        self.assertIn("no fixed version is published", out["report"])

    def test_a_clean_audit_changes_nothing(self) -> None:
        fleet = Fleet(self.tmp, MANIFEST, ASTRO_LOCK, {}, {"semver": SEMVER})
        out = fleet.run_main()
        self.assertEqual((out["changed"], out["remaining"]), ("false", "0"))
        self.assertEqual(fleet.calls, [])
        self.assertIn("The audit is clean", out["report"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
