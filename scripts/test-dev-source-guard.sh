#!/usr/bin/env bash
# Proves python-checks' dev-source-guard.sh: a uv.lock that takes one of the
# fleet's libraries from git is refused, and one that takes them from PyPI
# (or a third-party package from git, or the library itself as an editable
# source) passes; and that checks.sh runs it only on main or a pull request
# into main. Run by the self-test, and by hand:
#
#   bash scripts/test-dev-source-guard.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
guard="${here}/../.github/actions/python-checks/dev-source-guard.sh"
checks="${here}/../.github/actions/python-checks/checks.sh"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

failures=0
pass() { echo "ok: $1"; }
fail() { echo "::error::$1"; failures=$((failures + 1)); }
accepts() {
  local what="$1"; shift
  if "$@" > "${work}/out" 2>&1; then pass "${what}"; else fail "${what}: refused ($(cat "${work}/out"))"; fi
}
refuses() {
  local what="$1"; shift
  if "$@" > "${work}/out" 2>&1; then fail "${what}: accepted ($(cat "${work}/out"))"; else pass "${what}"; fi
}

# A uv.lock of name, version and source triples, as uv writes them.
lock() {
  local file="$1"; shift
  printf 'version = 1\nrequires-python = ">=3.14"\n\n' > "${file}"
  while [ "$#" -gt 0 ]; do
    printf '[[package]]\nname = "%s"\nversion = "%s"\nsource = %s\n\n' "$1" "$2" "$3" >> "${file}"
    shift 3
  done
}
pypi='{ registry = "https://pypi.org/simple" }'
git_identity='{ git = "https://github.com/mini-app-polis/identity?branch=dev#4aafcd8cef55ce8e31f1bdec0371cbedef0f2398" }'

lock "${work}/pypi.lock" miniapppolis-common-utils 9.26.0 "${pypi}" miniapppolis-identity 2.5.3 "${pypi}"
accepts "the fleet's libraries from PyPI" bash "${guard}" "${work}/pypi.lock"

lock "${work}/git.lock" miniapppolis-common-utils 9.26.0 "${pypi}" miniapppolis-identity 2.0.3 "${git_identity}"
refuses "a fleet library from git" bash "${guard}" "${work}/git.lock"
grep -q "miniapppolis-identity from git (https://github.com/mini-app-polis/identity?branch=dev#4aafcd8" "${work}/out" \
  && pass "the library and its commit are named" || fail "not named: $(cat "${work}/out")"

lock "${work}/third.lock" miniapppolis-identity 2.5.3 "${pypi}" somelib 1.0.0 '{ git = "https://github.com/someone/somelib?rev=abc#abc" }'
accepts "a third party from git" bash "${guard}" "${work}/third.lock"

lock "${work}/self.lock" miniapppolis-identity 2.5.3 '{ editable = "." }'
accepts "a library's own lock, itself editable" bash "${guard}" "${work}/self.lock"

accepts "no lockfile" bash "${guard}" "${work}/absent.lock"

list() {
  env -i PATH="${PATH}" PYTHON_VERSION=3.14 PYTEST_ARGS= TYPECHECK= TF_DIR= STAGE=lint LOG=/dev/null "$@" \
    bash "${checks}" --print
}
guarded() { grep -q dev-source-guard.sh <<< "$(list "$@")"; }
guarded GITHUB_REF=refs/heads/main && pass "checks.sh guards a run on main" || fail "no guard on main"
guarded GITHUB_REF=refs/pull/7/merge GITHUB_BASE_REF=main && pass "checks.sh guards a pull request into main" || fail "no guard on a pull request into main"
if guarded GITHUB_REF=refs/heads/dev; then fail "checks.sh guards dev"; else pass "dev may take a library from git"; fi
if guarded GITHUB_REF=refs/pull/7/merge GITHUB_BASE_REF=dev; then fail "checks.sh guards a pull request into dev"; else pass "a pull request into dev may take a library from git"; fi

if [ "${failures}" -ne 0 ]; then
  echo "${failures} dev-source-guard case(s) failed."
  exit 1
fi
echo "Every dev-source-guard case passed."
