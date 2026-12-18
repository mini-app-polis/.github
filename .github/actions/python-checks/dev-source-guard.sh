#!/usr/bin/env bash
# Refuses a uv.lock that takes one of the fleet's own libraries
# (miniapppolis-*) from git rather than from PyPI. A consumer's dev may point
# a library at an unreleased commit to test a change across repositories
# without releasing the library first (a [tool.uv.sources] git entry); main,
# and a pull request into main, must not, so what ships is a release.
#
#   dev-source-guard.sh [lockfile]    (default uv.lock)
#
# checks.sh runs it in the lint stage when the run is on main or is a pull
# request into main. Prints each library taken from git and exits 1 when
# there is one; exits 0 when there is none, or no lockfile.
set -euo pipefail

lock="${1:-uv.lock}"
[ -f "${lock}" ] || exit 0

found="$(awk '
  /^\[\[package\]\]/ { name = ""; next }
  /^name = "/ { name = $3; gsub(/"/, "", name); next }
  /^source = \{ *git = "/ {
    if (name ~ /^miniapppolis-/) {
      url = $0; sub(/^source = \{ *git = "/, "", url); sub(/".*$/, "", url)
      print name " " url
    }
  }
' "${lock}")"

if [ -n "${found}" ]; then
  while read -r name url; do
    echo "::error title=unreleased library on main::${lock} takes ${name} from git (${url}). Release the change and depend on the release (remove the [tool.uv.sources] entry, then uv lock) before this reaches main."
  done <<< "${found}"
  exit 1
fi
echo "${lock} takes every one of the fleet's libraries from PyPI."
