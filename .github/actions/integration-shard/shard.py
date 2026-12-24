"""Integration sharding (README, "Sharding the integration stage").

The integration stage's pytest arguments name the tests to run (directories
and files) and options. With a shard count, each shard runs every Nth test
file of the sorted list, so every test file runs in exactly one shard and a
shard always gets the same files for the same tree. A path is a test path
when it is a test file or a directory holding one; anything else (an
option, an option's value such as `--cov src`) stays an argument of every
shard. Test files are the ones pytest collects: pyproject's
[tool.pytest.ini_options] python_files, or pytest's default test_*.py and
*_test.py.

    shard.py split INDEX COUNT   print this shard's pytest arguments
    shard.py check COUNT DIR     every test file is in exactly one of the
                                 shard lists in DIR (shard-<i>.txt)
    shard.py newest COUNT DIR OUT
                                 copy each shard's newest result to OUT, from
                                 DIR's integration-shard-<attempt>-<i>
    shard.py fail-under          the floor --cov-fail-under sets, or nothing

The arguments are read from PYTEST_ARGS, as the stage passes them to
pytest, from the repository's directory.
"""

from __future__ import annotations

import fnmatch
import os
import shlex
import shutil
import sys
import tomllib
from pathlib import Path

DEFAULT_PATTERNS = ("test_*.py", "*_test.py")


def patterns() -> tuple[str, ...]:
    try:
        with open("pyproject.toml", "rb") as f:
            options = tomllib.load(f)["tool"]["pytest"]["ini_options"]
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return DEFAULT_PATTERNS
    value = options.get("python_files")
    if isinstance(value, str):
        return tuple(value.split())
    if isinstance(value, list) and value:
        return tuple(str(v) for v in value)
    return DEFAULT_PATTERNS


def is_test_file(path: Path, pats: tuple[str, ...]) -> bool:
    return path.is_file() and any(fnmatch.fnmatch(path.name, p) for p in pats)


def test_files(path: Path, pats: tuple[str, ...]) -> list[str]:
    if is_test_file(path, pats):
        return [path.as_posix()]
    if path.is_dir():
        return sorted(
            p.as_posix()
            for p in path.rglob("*.py")
            if is_test_file(p, pats) and "__pycache__" not in p.parts
        )
    return []


def parse(args: str) -> tuple[list[str], list[str]]:
    """The test files the arguments name, sorted and once each, and the rest."""
    pats = patterns()
    files: dict[str, None] = {}
    rest: list[str] = []
    for token in shlex.split(args):
        found = [] if token.startswith("-") else test_files(Path(token), pats)
        if found:
            files.update(dict.fromkeys(found))
        else:
            rest.append(token)
    return sorted(files), rest


def shard(files: list[str], index: int, count: int) -> list[str]:
    return [f for i, f in enumerate(files) if i % count == index]


def fail_under(rest: list[str]) -> str:
    floor = ""
    for i, token in enumerate(rest):
        if token.startswith("--cov-fail-under="):
            floor = token.split("=", 1)[1]
        elif token == "--cov-fail-under" and i + 1 < len(rest):
            floor = rest[i + 1]
    return floor


def newest(directory: Path, index: int) -> Path | None:
    """The shard's result from its highest run attempt, if it left any."""
    prefix, suffix = "integration-shard-", f"-{index}"
    attempts = {}
    for path in directory.glob(f"{prefix}*{suffix}"):
        attempt = path.name[len(prefix) : -len(suffix)]
        if path.is_dir() and attempt.isdecimal():
            attempts[int(attempt)] = path
    return attempts[max(attempts)] if attempts else None


def main(argv: list[str]) -> int:
    files, rest = parse(os.environ.get("PYTEST_ARGS", ""))
    command = argv[1] if len(argv) > 1 else ""
    if command == "split":
        index, count = int(argv[2]), int(argv[3])
        if not 0 <= index < count:
            print(f"shard {index} is not one of {count}", file=sys.stderr)
            return 2
        mine = shard(files, index, count)
        # The shards' own coverage is not held to the floor: the combined
        # coverage is, once, after every shard.
        print(shlex.join([*mine, *rest, "--cov-fail-under=0"]) if mine else "")
        listing = os.environ.get("SHARD_LIST")
        if listing:
            Path(listing).write_text("".join(f"{f}\n" for f in mine))
        return 0
    if command == "check":
        count, directory = int(argv[2]), Path(argv[3])
        seen: dict[str, int] = {}
        for i in range(count):
            listing = directory / f"shard-{i}.txt"
            if not listing.is_file():
                print(f"shard {i} left no list of its test files", file=sys.stderr)
                return 1
            for line in listing.read_text().splitlines():
                if line:
                    seen[line] = seen.get(line, 0) + 1
        twice = sorted(f for f, n in seen.items() if n > 1)
        missing = sorted(set(files) - set(seen))
        extra = sorted(set(seen) - set(files))
        for label, names in (("in more than one shard", twice), ("in no shard", missing), ("not a test file of this tree", extra)):
            for name in names:
                print(f"{name}: {label}", file=sys.stderr)
        if twice or missing or extra:
            return 1
        print(f"{len(files)} test files, each in exactly one of {count} shards")
        return 0
    if command == "newest":
        count, directory, out = int(argv[2]), Path(argv[3]), Path(argv[4])
        out.mkdir(parents=True, exist_ok=True)
        for i in range(count):
            result = newest(directory, i)
            if result is None:
                print(f"shard {i}: no result in any attempt")
                continue
            shutil.copytree(result, out, dirs_exist_ok=True)
            print(f"shard {i}: {result.name}")
        return 0
    if command == "fail-under":
        print(fail_under(rest))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
