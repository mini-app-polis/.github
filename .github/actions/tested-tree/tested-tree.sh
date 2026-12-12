#!/usr/bin/env bash
# Whether a push to main can take its test stages from dev, and the record
# that lets it (README, "Testing a tree once").
#
# A promote merges dev into main, and main differs from dev only by its
# release commits (CHANGELOG.md and the version files .releaserc.json's
# @semantic-release/git assets name), so the merge's tree is the dev tree
# that was tested plus the release's own files. The dev push run records the
# tree it tested, and the pipeline that tested it, as a commit status on the
# dev commit; the main push finds that record on the merge's dev parent and,
# when it matches, skips the stages.
#
#   tested-tree.sh fingerprint
#       The pipeline's identity: a hash of this repository's workflows,
#       actions and pipeline.yaml at the commit that is running. Two runs of
#       the same pipeline print the same value.
#   tested-tree.sh mark
#       Record STATE (success or failure) for SHA's tree on SHA, as the
#       status CONTEXT. Env: REPO, SHA, STATE, RUN_URL, GH_TOKEN.
#   tested-tree.sh find
#       From a checkout of a push to main holding HEAD's parents
#       (fetch-depth 2): print `reuse=true` and the dev commit when HEAD is a
#       merge whose second parent's tree passed under the same pipeline and
#       differs from HEAD only by the release's own files, else
#       `reuse=false` and why. Env: REPO, GH_TOKEN; STATUSES_FILE replaces
#       the statuses API with a file of its answer (scripts/test-tested-tree.sh).
set -euo pipefail

CONTEXT="pipeline / tested"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"

fingerprint() {
  (
    cd "${root}"
    find .github/workflows .github/actions pipeline.yaml -type f -print0 \
      | LC_ALL=C sort -z \
      | xargs -0 sha256sum \
      | sha256sum | cut -c1-12
  )
}

describe() { printf 'tree %s pipeline %s' "$1" "$2"; }

# A release-written JSON file (package.json, package-lock.json) counts as
# unchanged when it differs only in the version the release writes.
same_but_version() {
  local path="$1" a b
  a="$(git show "${parent}:${path}" | jq -S 'del(.version) | if (.packages? | type) == "object" then del(.packages[""].version) else . end')" || return 1
  b="$(git show "HEAD:${path}" | jq -S 'del(.version) | if (.packages? | type) == "object" then del(.packages[""].version) else . end')" || return 1
  [ "${a}" = "${b}" ]
}

no() { echo "reuse=false"; echo "reason=$1"; exit 0; }

find_tested() {
  local parents fp tree assets changed path state description
  read -ra parents <<< "$(git rev-list --parents -n 1 HEAD)"
  [ "${#parents[@]}" -eq 3 ] || no "HEAD is not a merge, so it is not a promote of a tested dev commit"
  parent="${parents[2]}"
  git cat-file -e "${parent}^{tree}" 2> /dev/null || no "the merge's dev parent is not in the checkout"

  assets="$(git show HEAD:.releaserc.json 2> /dev/null \
    | jq -r '.plugins[]? | select(type == "array" and .[0] == "@semantic-release/git") | .[1].assets[]?' 2> /dev/null || true)"
  changed="$(git diff --name-only "${parent}" HEAD)"
  while IFS= read -r path; do
    [ -n "${path}" ] || continue
    grep -qxF -- "${path}" <<< "${assets}" || no "${path} differs from the dev commit and is not a file the release writes"
    case "${path}" in
      *.json) same_but_version "${path}" || no "${path} differs from the dev commit by more than its version" ;;
    esac
  done <<< "${changed}"

  tree="$(git rev-parse "${parent}^{tree}")"
  fp="$(fingerprint)"
  if [ -n "${STATUSES_FILE:-}" ]; then
    state="$(jq -r --arg c "${CONTEXT}" '[.statuses[] | select(.context == $c)][0] | "\(.state)\t\(.description)"' "${STATUSES_FILE}")"
  else
    state="$(gh api "repos/${REPO}/commits/${parent}/status" \
      --jq "[.statuses[] | select(.context == \"${CONTEXT}\")][0] | \"\(.state)\t\(.description)\"")"
  fi
  description="${state#*$'\t'}"
  state="${state%%$'\t'*}"
  [ "${state}" = success ] || no "no passing dev run recorded on ${parent} (${state:-none})"
  [ "${description}" = "$(describe "${tree}" "${fp}")" ] \
    || no "the dev run on ${parent} recorded '${description}', not this tree under this pipeline"
  echo "reuse=true"
  echo "sha=${parent}"
  echo "reason=the dev run on ${parent} passed the stages on tree ${tree} under pipeline ${fp}"
}

mark() {
  case "${STATE}" in success|failure) ;; *) echo "::error::STATE must be success or failure, not '${STATE}'." >&2; exit 2 ;; esac
  local tree
  tree="$(gh api "repos/${REPO}/git/commits/${SHA}" --jq .tree.sha)"
  gh api -X POST "repos/${REPO}/statuses/${SHA}" \
    -f state="${STATE}" -f context="${CONTEXT}" -f target_url="${RUN_URL}" \
    -f description="$(describe "${tree}" "$(fingerprint)")" > /dev/null
  echo "${CONTEXT}: ${STATE} for tree ${tree} on ${SHA}"
}

case "${1:-}" in
  fingerprint) fingerprint ;;
  find) find_tested ;;
  mark) mark ;;
  *) echo "usage: tested-tree.sh fingerprint|find|mark" >&2; exit 2 ;;
esac
