#!/usr/bin/env bash
# Compiles a site's Cloudflare Pages Functions into its built site, so the
# site bundle the build stage seals carries them (README, "Build stage",
# "Pages Functions"). Kept out of the action so it can be tested on its own
# (scripts/test-pages-functions.sh):
#
#   pages-functions.sh bundle <wrangler> <functions-dir> <site-dir>
#
# Run from the repository, after the site is built and its dependencies are
# installed. With no <functions-dir>, it prints "functions=none" and changes
# nothing, so a site without Functions builds exactly as before. Otherwise
# the locked wrangler compiles the directory and everything it imports (the
# site's own sources, its npm dependencies) into one Worker,
# <site-dir>/_worker.js/index.js, with <site-dir>/_routes.json naming the
# routes it serves, which is how Pages takes Functions that are uploaded
# with the site rather than found beside it. It prints "functions=bundled"
# and "routes=<the routes, space-separated>".
#
# The same sources always give the same bytes: wrangler names one generated
# module after a random temporary file in a comment, which is replaced with
# a fixed name. A site that already has a _worker.js or _routes.json of its
# own is refused, since the two would overwrite one another.
set -euo pipefail

usage() {
  echo "usage: $0 bundle <wrangler> <functions-dir> <site-dir>" >&2
  exit 2
}

bundle() {
  local wrangler="$1" functions="$2" site="$3"
  if [ ! -d "${functions}" ]; then
    echo "functions=none"
    return 0
  fi
  if [ -z "$(find "${functions}" -type f \( -name '*.ts' -o -name '*.js' -o -name '*.mjs' -o -name '*.tsx' -o -name '*.jsx' \) -print -quit)" ]; then
    echo "${functions} holds no Function (.ts, .js, .mjs, .tsx, .jsx)." >&2
    return 1
  fi
  [ -d "${site}" ] || { echo "${site} is not a directory: build the site first." >&2; return 1; }
  if [ -e "${site}/_worker.js" ] || [ -e "${site}/_routes.json" ]; then
    echo "${site} already has a _worker.js or _routes.json of its own, which the compiled ${functions} would overwrite. Keep one or the other." >&2
    return 1
  fi
  local log
  log="$(mktemp)"
  if ! WRANGLER_SEND_METRICS=false "${wrangler}" pages functions build "${functions}" \
      --outdir "${site}/_worker.js" --output-routes-path "${site}/_routes.json" > "${log}" 2>&1; then
    cat "${log}" >&2
    rm -f "${log}"
    echo "wrangler could not compile ${functions}." >&2
    return 1
  fi
  rm -f "${log}"
  local worker="${site}/_worker.js/index.js"
  if [ ! -s "${worker}" ] || [ ! -s "${site}/_routes.json" ]; then
    echo "wrangler compiled ${functions} but left no ${worker} or ${site}/_routes.json." >&2
    return 1
  fi
  # The one comment that names a random temporary file.
  sed -i -E 's#^// (\.\./)*\.wrangler/tmp/[^ ]*/functionsRoutes-[0-9.]+\.mjs$#// functionsRoutes.mjs#' "${worker}"
  if grep -qE '\.wrangler/tmp/' "${worker}"; then
    echo "${worker} still names a temporary file, so the bundle would not be the same bytes from one build to the next." >&2
    return 1
  fi
  echo "functions=bundled"
  echo "routes=$(jq -r '.include | join(" ")' "${site}/_routes.json")"
}

[ "$#" -ge 1 ] || usage
command="$1"; shift
case "${command}" in
  bundle) [ "$#" -eq 3 ] || usage; bundle "$@" ;;
  *) usage ;;
esac
