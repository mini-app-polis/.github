#!/usr/bin/env bash
# Print the version this commit's release has or will have, X.Y.Z, or
# nothing when the commit releases nothing. Run in a checkout of the release
# branch with its full history and tags. It changes nothing.
#
# release-state.sh, the release stage's own, says whether the commit already
# has a release (a re-run); its version is then the answer. Otherwise
# semantic-release works it out (next-version.mjs) in a scratch clone whose
# only remote is a bare copy beside it: semantic-release checks it may push
# even on a dry run, and here that needs no token.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
release="${here}/../semantic-release"

state="$(DRY_RUN=true TARGET_REF="" bash "${release}/release-state.sh")"
if grep -qx 'state=finish' <<< "${state}"; then
  sed -n 's/^version=//p' <<< "${state}"
  exit 0
fi

scratch="$(mktemp -d)"
trap 'rm -rf "${scratch}"' EXIT
branch="${RELEASE_BRANCH:-main}"
git init --quiet --bare --initial-branch="${branch}" "${scratch}/origin.git"
git push --quiet "${scratch}/origin.git" "HEAD:refs/heads/${branch}" "refs/tags/*:refs/tags/*"
git clone --quiet "file://${scratch}/origin.git" "${scratch}/repo"

# Without the runner's variables semantic-release reads the branch from git
# rather than from the run, and there is no token for it to find.
env -u CI -u GITHUB_ACTIONS -u GITHUB_EVENT_NAME -u GITHUB_REF \
    -u GITHUB_HEAD_REF -u GITHUB_BASE_REF -u GITHUB_TOKEN -u GH_TOKEN \
    node "${here}/next-version.mjs" "${scratch}/repo" "file://${scratch}/origin.git"
