#!/usr/bin/env bash
# The pypi-publish action's decisions, kept out of the action so they can be
# tested on their own (scripts/test-pypi-publish.sh):
#
#   identify <dist> <version>
#       What is being published. <dist> must hold exactly one wheel and one
#       sdist, both of <version>. Prints three lines:
#         name=<the package's name, normalised as PyPI's URLs take it>
#         id=sha256:<hex>, the identity of the files: the SHA-256 of
#            "<sha256>  <file name>" a line, by file name in byte order
#         files=<the file names, space-separated>
#
#   running <index-url> <name> <version> <dist>
#       What PyPI already has of that release, for deploy-decision.sh's
#       decide. Prints two lines:
#         version=<version> when PyPI has every file in <dist> under that
#                 release, empty otherwise (nothing, or only some of them)
#         id=<identity>, computed as identify computes it but from the
#            SHA-256 PyPI records for those files, so it equals identify's
#            id exactly when PyPI holds these bytes; empty when PyPI has
#            none of them
#       A release PyPI does not know answers 404, which is "nothing yet",
#       not a failure. Anything else PyPI cannot answer fails.
#
#   mint <index-url>
#       The OIDC exchange `uv publish --trusted-publishing always` makes,
#       with the token thrown away: whether PyPI would accept a publish from
#       this job. Needs ACTIONS_ID_TOKEN_REQUEST_URL and
#       ACTIONS_ID_TOKEN_REQUEST_TOKEN (the job's id-token: write). Fails
#       with PyPI's reason when it would not, and never prints a token.
#
# <index-url> is PyPI's base, https://pypi.org; the tests point it at a
# stand-in.
set -euo pipefail

usage() {
  echo "usage: $0 identify <dist> <version>" >&2
  echo "       $0 running <index-url> <name> <version> <dist>" >&2
  echo "       $0 mint <index-url>" >&2
  exit 2
}

# The files to publish, by name in byte order, one a line.
dist_files() {
  (cd "$1" && find . -maxdepth 1 -type f \( -name '*.whl' -o -name '*.tar.gz' \) -printf '%P\n' | LC_ALL=C sort)
}

identity_of() {
  # stdin: "<sha256>  <name>" lines, already in order
  printf 'sha256:%s\n' "$(sha256sum | cut -d' ' -f1)"
}

identify() {
  local dist="$1" version="$2"
  [ -d "${dist}" ] || { echo "${dist} is not a directory: the artifact holds no dist/." >&2; return 1; }
  [ -n "${version}" ] || { echo "No version to publish." >&2; return 1; }
  local files wheels sdists
  files="$(dist_files "${dist}")"
  wheels="$(grep -c '\.whl$' <<< "${files}" || true)"
  sdists="$(grep -c '\.tar\.gz$' <<< "${files}" || true)"
  if [ "${wheels}" -ne 1 ] || [ "${sdists}" -ne 1 ]; then
    echo "dist/ must hold one wheel and one sdist; it holds ${wheels} wheel(s) and ${sdists} sdist(s): ${files//$'\n'/ }" >&2
    return 1
  fi
  local wheel sdist
  wheel="$(grep '\.whl$' <<< "${files}")"
  sdist="$(grep '\.tar\.gz$' <<< "${files}")"
  # The wheel's own metadata names the package and its version; the file
  # names must agree with it.
  local meta name meta_version
  meta="$(python3 - "${dist}/${wheel}" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    names = [n for n in z.namelist() if n.endswith(".dist-info/METADATA") and n.count("/") == 1]
    if len(names) != 1:
        sys.exit("the wheel has no single .dist-info/METADATA")
    fields = {}
    for line in z.read(names[0]).decode().splitlines():
        if not line:
            break
        key, _, value = line.partition(": ")
        fields.setdefault(key, value)
    print(fields.get("Name", ""))
    print(fields.get("Version", ""))
PY
)" || { echo "Could not read ${wheel}'s metadata." >&2; return 1; }
  name="$(sed -n 1p <<< "${meta}")"
  meta_version="$(sed -n 2p <<< "${meta}")"
  if [ -z "${name}" ]; then
    echo "${wheel} names no package." >&2
    return 1
  fi
  if [ "${meta_version}" != "${version}" ]; then
    echo "${wheel} is version ${meta_version:-unknown}, not ${version}: the build did not make this release." >&2
    return 1
  fi
  case "${sdist}" in
    *-"${version}".tar.gz) ;;
    *) echo "${sdist} is not version ${version}: the build did not make this release." >&2; return 1 ;;
  esac
  # PEP 503: lower case, runs of - _ . as one -.
  name="$(tr 'A-Z' 'a-z' <<< "${name}" | sed -E 's/[-_.]+/-/g')"
  local id
  id="$(cd "${dist}" && while IFS= read -r f; do sha256sum -- "${f}"; done <<< "${files}" | identity_of)"
  echo "name=${name}"
  echo "id=${id}"
  echo "files=${files//$'\n'/ }"
}

running() {
  local index="${1%/}" name="$2" version="$3" dist="$4"
  local body code
  body="$(mktemp)"
  code="$(curl -sS --location --max-time 30 --retry 3 --retry-all-errors -o "${body}" -w '%{http_code}' \
    "${index}/pypi/${name}/${version}/json")" || { rm -f "${body}"; echo "Could not reach ${index}." >&2; return 1; }
  if [ "${code}" = 404 ]; then
    rm -f "${body}"
    echo "version="
    echo "id="
    return 0
  fi
  if [ "${code}" != 200 ]; then
    echo "${index}/pypi/${name}/${version}/json answered ${code}: $(head -c 200 "${body}")" >&2
    rm -f "${body}"
    return 1
  fi
  local files have total lines
  files="$(dist_files "${dist}")"
  total="$(wc -l <<< "${files}" | tr -d ' ')"
  # PyPI's SHA-256 for each of our files it has, in our order.
  lines="$(jq -r --arg files "${files}" '
      ($files | split("\n")) as $want
      | [.urls[] | {key: .filename, value: .digests.sha256}] | from_entries as $have
      | $want[] | select($have[.]) | "\($have[.])  \(.)"' "${body}")" || {
    echo "${index}/pypi/${name}/${version}/json is not the release JSON PyPI serves." >&2
    rm -f "${body}"
    return 1
  }
  rm -f "${body}"
  have=0
  [ -n "${lines}" ] && have="$(wc -l <<< "${lines}" | tr -d ' ')"
  if [ "${have}" -eq 0 ]; then
    echo "version="
    echo "id="
  elif [ "${have}" -eq "${total}" ]; then
    echo "version=${version}"
    echo "id=$(identity_of <<< "${lines}")"
  else
    # Some files and not others: a publish that stopped partway. No version,
    # so the decision publishes, and the files PyPI has are skipped.
    echo "version="
    echo "id=partial:${have}-of-${total}"
  fi
}

mint() {
  local index="${1%/}"
  if [ -z "${ACTIONS_ID_TOKEN_REQUEST_URL:-}" ] || [ -z "${ACTIONS_ID_TOKEN_REQUEST_TOKEN:-}" ]; then
    echo "No OIDC token is available to this job: it needs permissions: id-token: write." >&2
    return 1
  fi
  local audience oidc answer
  audience="$(curl -sS --fail --max-time 30 --retry 3 --retry-all-errors "${index}/_/oidc/audience" | jq -r '.audience // empty')" || {
    echo "${index} did not say which audience its tokens are for." >&2
    return 1
  }
  [ -n "${audience}" ] || { echo "${index} named no audience." >&2; return 1; }
  oidc="$(curl -sS --fail --max-time 30 --retry 3 --retry-all-errors \
    -H "Authorization: bearer ${ACTIONS_ID_TOKEN_REQUEST_TOKEN}" \
    "${ACTIONS_ID_TOKEN_REQUEST_URL}&audience=${audience}" | jq -r '.value // empty')" || {
    echo "GitHub did not issue an OIDC token." >&2
    return 1
  }
  [ -n "${oidc}" ] || { echo "GitHub issued no OIDC token." >&2; return 1; }
  answer="$(jq -cn --arg t "${oidc}" '{token: $t}' \
    | curl -sS --max-time 30 --retry 3 --retry-all-errors -X POST -H 'Content-Type: application/json' \
        --data-binary @- "${index}/_/oidc/mint-token")" || {
    echo "${index} did not answer the token exchange." >&2
    return 1
  }
  if jq -e '.token // empty | length > 0' <<< "${answer}" > /dev/null 2>&1; then
    echo "${index} would accept a publish from this job: its trusted publisher matches."
    return 0
  fi
  if ! jq -e . <<< "${answer}" > /dev/null 2>&1; then
    echo "${index} answered the token exchange with no JSON: $(head -c 200 <<< "${answer}")" >&2
    return 1
  fi
  {
    echo "${index} would refuse a publish from this job: $(jq -r '.message // "no reason given"' <<< "${answer}")"
    jq -r '.errors[]? | "  - \(.description // .)"' <<< "${answer}"
  } >&2
  return 1
}

[ "$#" -ge 1 ] || usage
command="$1"; shift
case "${command}" in
  identify) [ "$#" -eq 2 ] || usage; identify "$@" ;;
  running) [ "$#" -eq 4 ] || usage; running "$@" ;;
  mint) [ "$#" -eq 1 ] || usage; mint "$@" ;;
  *) usage ;;
esac
