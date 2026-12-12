#!/usr/bin/env bash
# Proves tested-tree.sh's find, the decision that lets a push to main take
# its test stages from the dev run that tested the same tree. Each case is a
# small repository with a dev branch, a release commit on main and a
# promote merge, and a stand-in for the statuses API. Run by the self-test,
# and by hand:
#
#   bash scripts/test-tested-tree.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tool="${here}/../.github/actions/tested-tree/tested-tree.sh"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

failures=0
pass() { echo "ok: $1"; }
fail() { echo "::error::$1"; failures=$((failures + 1)); }

fp="$("${tool}" fingerprint)"
[[ "${fp}" =~ ^[0-9a-f]{12}$ ]] && pass "fingerprint is 12 hex characters" || fail "fingerprint: '${fp}'"
[ "$("${tool}" fingerprint)" = "${fp}" ] && pass "fingerprint is stable" || fail "fingerprint changed between calls"

git_() { git -c user.name=t -c user.email=t@t -c init.defaultBranch=main -c commit.gpgsign=false "$@"; }

# A repository whose main holds one release and a promote of dev. $1 is a
# change to make on main before the promote (none, hotfix, package).
repo() {
  local dir="${work}/$1"
  rm -rf "${dir}"; mkdir -p "${dir}"; cd "${dir}"
  git_ init -q
  cat > .releaserc.json <<'JSON'
{"branches": ["main"], "plugins": ["@semantic-release/commit-analyzer",
 ["@semantic-release/git", {"assets": ["CHANGELOG.md", "package.json", "src/app/_version.py"]}]]}
JSON
  mkdir -p src/app
  echo '__version__ = "1.0.0"' > src/app/_version.py
  echo '{"name": "app", "version": "1.0.0", "dependencies": {"a": "1"}}' > package.json
  echo "# Changelog" > CHANGELOG.md
  echo "one" > code.py
  git_ add -A; git_ commit -qm init
  git_ checkout -qb dev
  echo "two" > code.py
  git_ commit -qam "feat: two"
  git_ checkout -q main
  echo '__version__ = "1.1.0"' > src/app/_version.py
  echo '{"name": "app", "version": "1.1.0", "dependencies": {"a": "1"}}' > package.json
  printf '# Changelog\n\n## 1.1.0\n' > CHANGELOG.md
  git_ commit -qam "chore(release): 1.1.0"
  case "$2" in
    hotfix) echo "fix" > hotfix.py; git_ add hotfix.py; git_ commit -qm "fix: on main" ;;
    package) echo '{"name": "app", "version": "1.1.0", "dependencies": {"a": "2"}}' > package.json; git_ commit -qam "deps on main" ;;
  esac
  git_ merge -q --no-ff -m "Merge dev" dev
  dev_tree="$(git rev-parse "dev^{tree}")"
}

statuses() { # state, description
  jq -n --arg s "$1" --arg d "$2" '{statuses: [{context: "pipeline / tested", state: $s, description: $d}, {context: "other", state: "success", description: ""}]}' > "${work}/statuses.json"
}

expect() { # what, wanted reuse
  local got
  got="$(STATUSES_FILE="${work}/statuses.json" REPO=o/r "${tool}" find | sed -n 's/^reuse=//p')"
  [ "${got}" = "$2" ] && pass "$1: reuse=${got}" || fail "$1: reuse=${got}, wanted $2"
}

repo plain none
statuses success "tree ${dev_tree} pipeline ${fp}"
expect "a promote differing only by the release's files, passed under this pipeline" true
statuses failure "tree ${dev_tree} pipeline ${fp}"
expect "the dev run failed" false
statuses success "tree ${dev_tree} pipeline 000000000000"
expect "the dev run passed under another pipeline" false
statuses success "tree 0000000000000000000000000000000000000000 pipeline ${fp}"
expect "the dev run passed on another tree" false
echo '{"statuses": []}' > "${work}/statuses.json"
expect "no record on the dev commit" false

repo hotfix hotfix
statuses success "tree ${dev_tree} pipeline ${fp}"
expect "main holds a change dev never tested" false

repo package package
statuses success "tree ${dev_tree} pipeline ${fp}"
expect "a release file that differs by more than its version" false

repo plain none
git_ commit -q --allow-empty -m "not a merge"
statuses success "tree ${dev_tree} pipeline ${fp}"
expect "HEAD is not a merge" false

cd "${here}"
if [ "${failures}" -gt 0 ]; then
  echo "::error::${failures} case(s) failed."
  exit 1
fi
echo "every case decided as it should"
