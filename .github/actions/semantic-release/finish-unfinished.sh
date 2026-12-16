#!/usr/bin/env bash
# Finish the earlier releases a release is cut on top of: each release commit
# release-state.sh listed as `unfinished` (pushed, never tagged, because its
# run stopped between the push and the tag). Oldest first, each one as a
# re-run of its own release would finish it: its tag and major tag
# (finish-release.sh), then its GitHub release. Then semantic-release counts
# from their tags, and a release stopped partway does not hold up the next.
#
# Environment:
#   UNFINISHED   The release commits, oldest first, space separated.
#   GH_TOKEN     For the GitHub release: asked for, and made when missing.
#   GITHUB_REPOSITORY, RUNNER_TEMP   As in any Actions step.
#   DRY_RUN      "true": say what would be finished, and finish nothing.
#
# Asking GitHub whether the release exists is the same call the action's
# "Find this commit's release" step makes, and a 404 is the only answer taken
# to mean no release.
set -euo pipefail

: "${UNFINISHED:?UNFINISHED lists the release commits to finish}"
here="$(cd "$(dirname "$0")" && pwd)"

# One key of a release-state.sh output.
get() {
  sed -n "s/^$1=//p" <<< "$2"
}

for commit in ${UNFINISHED}; do
  state="$(TARGET_SHA="${commit}" bash "${here}/release-state.sh")"
  tag="$(get tag "${state}")"
  [ "$(get state "${state}")" = "finish" ] && [ -n "${tag}" ] \
    || { echo "::error::release-state.sh found no release to finish on ${commit}."; exit 1; }

  if [ "${DRY_RUN:-false}" = "true" ]; then
    echo "Dry run: would finish ${tag} on ${commit} before this release."
    continue
  fi

  if err="$(gh api "repos/${GITHUB_REPOSITORY}/releases/tags/${tag}" --silent 2>&1)"; then
    exists=true
  elif grep -q 'HTTP 404' <<< "${err}"; then
    exists=false
  else
    echo "::error::Could not ask GitHub for the release of ${tag}: ${err}"
    exit 1
  fi
  state="$(TARGET_SHA="${commit}" GITHUB_RELEASE_EXISTS="${exists}" bash "${here}/release-state.sh")"

  TAG="${tag}" VERSION="$(get version "${state}")" SHA="$(get sha "${state}")" \
    CREATE_TAG="$(get create-tag "${state}")" MOVE_MAJOR_TAG="$(get move-major-tag "${state}")" \
    bash "${here}/finish-release.sh"

  if [ "$(get create-github-release "${state}")" = "true" ]; then
    # A release commit's body holds its notes (the fleet's
    # @semantic-release/git message). It is not the latest: the release this
    # run cuts comes after it.
    git log -1 --format=%b "${commit}" > "${RUNNER_TEMP}/release-notes-${tag}.md"
    gh release create "${tag}" --repo "${GITHUB_REPOSITORY}" --verify-tag \
      --title "${tag}" --latest=false --notes-file "${RUNNER_TEMP}/release-notes-${tag}.md"
    echo "made the GitHub release ${tag}"
  fi
  echo "finished ${tag} on ${commit} before this release"
done
