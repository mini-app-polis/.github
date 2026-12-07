#!/usr/bin/env bash
# Prove that a release run builds the version it releases: next-version.sh
# and write-version.mjs, as the release-version action runs them, in scratch
# repositories whose only remote is a bare repository beside them. Nothing
# here reaches GitHub or a registry.
#
# Usage: scripts/test-release-version.sh, after `npm ci` in
# tools/semantic-release.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
action="${root}/.github/actions/release-version"
semantic_release="${root}/tools/semantic-release/node_modules/.bin/semantic-release"
[ -x "${semantic_release}" ] || { echo "::error::${semantic_release} not found: run npm ci in tools/semantic-release first."; exit 1; }

scratch="$(mktemp -d)"
trap 'rm -rf "${scratch}"' EXIT
failures=0
check() {
  if [ "$2" = "$3" ]; then echo "ok: $1 ($2)"; else echo "::error::$1: got '$2', wanted '$3'"; failures=$((failures + 1)); fi
}
next() { bash "${action}/next-version.sh" 2> "${scratch}/next.log" || { cat "${scratch}/next.log" >&2; echo refused; }; }
commit() { git commit --quiet --allow-empty --message "$1"; git push --quiet origin main; }

git init --quiet --bare --initial-branch=main "${scratch}/origin.git"
git clone --quiet "file://${scratch}/origin.git" "${scratch}/repo" 2> /dev/null
cd "${scratch}/repo"
git checkout --quiet -B main
git config user.name fixture
git config user.email fixture@invalid
git config commit.gpgsign false
git config tag.gpgsign false
# The plugins a fleet repository lists, the ones that need credentials
# included: none of them may run or be asked for any.
cat > .releaserc.json <<'JSON'
{
  "branches": ["main"],
  "repositoryUrl": "https://github.com/mini-app-polis/no-such-repository",
  "plugins": [
    ["@semantic-release/commit-analyzer", { "releaseRules": [{ "type": "perf", "release": "minor" }] }],
    "@semantic-release/release-notes-generator",
    ["@semantic-release/exec", { "prepareCmd": "printf '__version__ = \"%s\"\\n' \"${nextRelease.version}\" > _version.py" }],
    ["@semantic-release/git", { "assets": ["_version.py"], "message": "chore(release): ${nextRelease.version} [skip actions]" }],
    "@semantic-release/github"
  ]
}
JSON
echo '__version__ = "0.0.0"' > _version.py
git add --all

commit "feat: first"
git tag v1.4.0
git push --quiet origin v1.4.0
commit "docs: nothing to release"
check "a push with nothing to release" "$(next)" ""
commit "fix: a fix"
check "a fix" "$(next)" "1.4.1"
commit "feat: a feature"
check "a feature" "$(next)" "1.5.0"
check "the checkout is left as it was" "$(git status --porcelain)$(git tag | tr '\n' ' ')" "v1.4.0 "
run="$(git rev-parse HEAD)"

node "${action}/write-version.mjs" 1.5.0
check "the repository's prepareCmd writes it" "$(cat _version.py)" '__version__ = "1.5.0"'

# The release is cut; the same run again, at its own commit, finds it.
git add _version.py
for marker in "skip actions" "skip ci"; do
  git commit --quiet --allow-empty --message "chore(release): 1.5.0 [${marker}]"
  git tag --force v1.5.0 > /dev/null
  git push --quiet --force origin main v1.5.0
  git checkout --quiet -B main "${run}"
  check "a re-run after the release [${marker}]" "$(next)" "1.5.0"
done
git checkout --quiet -B main origin/main
check "the release commit itself" "$(next)" "1.5.0"

commit "perf: the repository's own release rules count"
check "a rule of the repository's" "$(next)" "1.6.0"
commit $'feat: breaking\n\nBREAKING CHANGE: it is'
check "a breaking change" "$(next)" "2.0.0"

refuses() {
  if node "${action}/write-version.mjs" "$2" > "${scratch}/write.log" 2>&1; then
    check "$1 is refused" accepted refused
  else
    check "$1 is refused" refused refused
  fi
}
refuses "a version that is not X.Y.Z" "1.5.0+gabc"
refuses "no version" ""
# shellcheck disable=SC2016 # semantic-release fills it in, not the shell
echo '{ "plugins": [["@semantic-release/exec", { "prepareCmd": "echo ${nextRelease.notes}" }]] }' > .releaserc.json
refuses "a prepareCmd that needs more than the version" 1.5.0
echo '{ "plugins": ["@semantic-release/commit-analyzer"] }' > .releaserc.json
refuses "a repository with no prepareCmd" 1.5.0

[ "${failures}" -eq 0 ]
