#!/usr/bin/env bash
# Proves pages-functions.sh, which compiles an astro-site's Pages Functions
# into its built site: the astro-site fixture's Functions compile into
# _worker.js and _routes.json, the same sources give the same bytes, a
# changed Function gives other bytes, a site with no Functions is left as it
# is, and a site with a _worker.js of its own is refused. Installs the
# locked wrangler from tools/wrangler. Run by the self-test, and by hand:
#
#   bash scripts/test-pages-functions.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="${here}/.."
tool="${root}/.github/actions/pages-functions/pages-functions.sh"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

failures=0
pass() { echo "ok: $1"; }
fail() { echo "::error::$1"; failures=$((failures + 1)); }

# The deploy stage's wrangler, as the wrangler action installs it.
mkdir -p "${work}/wrangler"
cp "${root}/tools/wrangler/package.json" "${root}/tools/wrangler/package-lock.json" "${work}/wrangler/"
npm ci --prefix "${work}/wrangler" --ignore-scripts --no-audit --no-fund > /dev/null
wrangler="${work}/wrangler/node_modules/.bin/wrangler"

# A copy of the fixture with a built site in dist/, at a path of its own.
site_copy() {
  local dir="$1"
  mkdir -p "${dir}"
  cp -r "${root}/fixtures/astro-site/." "${dir}/"
  mkdir -p "${dir}/dist"
  echo '<!doctype html><title>fixture</title>' > "${dir}/dist/index.html"
}
bundle() { (cd "$1" && "${tool}" bundle "${wrangler}" "${2:-functions}" dist); }
digest() { (cd "$1/dist" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1); }

# ---- the fixture's Functions compile into the site -------------------------

site_copy "${work}/a"
if out="$(bundle "${work}/a" 2> "${work}/err")"; then
  pass "the fixture's Functions compile"
  grep -qx "functions=bundled" <<< "${out}" && pass "it says they were bundled" || fail "it said: ${out}"
  grep -qx "routes=/api/ping" <<< "${out}" && pass "it names the routes" || fail "routes: ${out}"
else
  fail "the fixture's Functions did not compile: $(cat "${work}/err")"
fi
worker="${work}/a/dist/_worker.js/index.js"
[ -s "${worker}" ] && pass "_worker.js/index.js is in the site" || fail "no _worker.js/index.js"
jq -e '.include == ["/api/ping"]' "${work}/a/dist/_routes.json" > /dev/null 2>&1 \
  && pass "_routes.json routes /api/ping to the Worker" || fail "_routes.json: $(cat "${work}/a/dist/_routes.json" 2> /dev/null)"
grep -q 'VERSION = "0.0.0"' "${worker}" && pass "the Worker carries what the Function imports from src/" || fail "the Worker does not carry src/version.ts"
grep -q '/api/ping' "${worker}" && pass "the Worker routes /api/ping" || fail "the Worker has no /api/ping route"
[ -f "${work}/a/dist/index.html" ] && pass "the built site is still there" || fail "the built site is gone"
if grep -q '\.wrangler/tmp/' "${worker}"; then fail "the Worker names a temporary file"; else pass "the Worker names no temporary file"; fi

# ---- the same sources give the same bytes ------------------------------------

site_copy "${work}/b"
bundle "${work}/b" > /dev/null 2> "${work}/err" || fail "the second compile failed: $(cat "${work}/err")"
[ "$(digest "${work}/a")" = "$(digest "${work}/b")" ] \
  && pass "the same sources, compiled twice in different places, give the same bytes" \
  || fail "two compiles of the same sources differ: $(diff -r "${work}/a/dist" "${work}/b/dist" | head -5)"

# ---- a changed Function gives other bytes -----------------------------------

site_copy "${work}/c"
sed -i 's/pong: true/pong: "changed"/' "${work}/c/functions/api/ping.ts"
bundle "${work}/c" > /dev/null 2> "${work}/err" || fail "the changed compile failed: $(cat "${work}/err")"
[ "$(digest "${work}/a")" != "$(digest "${work}/c")" ] && pass "a changed Function changes the bytes" || fail "a changed Function left the bytes the same"

# ---- a site with no Functions is left as it is --------------------------------

site_copy "${work}/d"
rm -rf "${work}/d/functions"
before="$(digest "${work}/d")"
if out="$(bundle "${work}/d" 2> "${work}/err")"; then
  [ "${out}" = "functions=none" ] && pass "no functions/: it says so" || fail "no functions/: it said ${out}"
else
  fail "no functions/: it failed ($(cat "${work}/err"))"
fi
[ "$(digest "${work}/d")" = "${before}" ] && [ ! -e "${work}/d/dist/_worker.js" ] && [ ! -e "${work}/d/dist/_routes.json" ] \
  && pass "no functions/: the site is unchanged" || fail "no functions/: the site changed"
out="$(bundle "${work}/d" "elsewhere" 2> /dev/null || true)"
[ "${out}" = "functions=none" ] && pass "a functions-dir that does not exist: none" || fail "a missing functions-dir: ${out}"

# ---- refusals -----------------------------------------------------------------

site_copy "${work}/e"
echo 'export default {}' > "${work}/e/dist/_worker.js"
if bundle "${work}/e" > /dev/null 2> "${work}/err"; then fail "a site with its own _worker.js was overwritten"; else pass "a site with its own _worker.js is refused"; fi
site_copy "${work}/f"
echo '{}' > "${work}/f/dist/_routes.json"
if bundle "${work}/f" > /dev/null 2> "${work}/err"; then fail "a site with its own _routes.json was overwritten"; else pass "a site with its own _routes.json is refused"; fi
site_copy "${work}/g"
rm -f "${work}/g/functions/api/ping.ts"
echo note > "${work}/g/functions/api/README.md"
if bundle "${work}/g" > /dev/null 2> "${work}/err"; then fail "a functions/ with no Function passed"; else pass "a functions/ with no Function is refused"; fi
site_copy "${work}/h"
echo 'export const onRequest = (' > "${work}/h/functions/api/broken.ts"
if bundle "${work}/h" > /dev/null 2> "${work}/err"; then fail "a Function that does not compile passed"; else pass "a Function that does not compile fails the build"; fi
if (cd "${work}/a" && "${tool}" bundle "${wrangler}" functions) > /dev/null 2>&1; then fail "two arguments were taken"; else pass "bundle needs three arguments"; fi

if [ "${failures}" -ne 0 ]; then
  echo "${failures} pages-functions case(s) failed."
  exit 1
fi
echo "Every pages-functions case passed."
