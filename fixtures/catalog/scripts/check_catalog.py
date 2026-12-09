"""Check the fixture's catalog: every rule has an id, and no id repeats."""

import sys

import yaml


def check(path: str) -> list[str]:
    with open(path) as f:
        rules = yaml.safe_load(f)["rules"]
    ids = [rule.get("id") for rule in rules]
    problems = [f"rule {i} has no id" for i, rule_id in enumerate(ids) if not rule_id]
    problems += [f"{rule_id} repeats" for rule_id in {i for i in ids if ids.count(i) > 1}]
    return problems


if __name__ == "__main__":
    found = check(sys.argv[1] if len(sys.argv) > 1 else "catalog/rules.yaml")
    for problem in found:
        print(problem)
    sys.exit(1 if found else 0)
