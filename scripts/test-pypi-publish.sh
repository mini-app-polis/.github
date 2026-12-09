#!/usr/bin/env bash
# Proves pypi.sh, the pypi-publish action's decisions: what is being
# published (identify), what PyPI already has of it (running), and whether
# PyPI would accept a publish from the job (mint), against a stand-in PyPI
# on the loopback. Run by the self-test, and by hand:
#
#   bash scripts/test-pypi-publish.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tool="${here}/../.github/actions/pypi-publish/pypi.sh"
decide="${here}/../.github/actions/deploy-decision/deploy-decision.sh"
work="$(mktemp -d)"
server_pid=""
cleanup() {
  [ -n "${server_pid}" ] && kill "${server_pid}" 2> /dev/null || true
  rm -rf "${work}"
}
trap cleanup EXIT

failures=0
pass() { echo "ok: $1"; }
fail() { echo "::error::$1"; failures=$((failures + 1)); }
accepts() {
  local what="$1"; shift
  if "$@" > "${work}/out" 2> "${work}/err"; then pass "${what}"; else fail "${what}: refused ($(cat "${work}/err"))"; fi
}
refuses() {
  local what="$1"; shift
  if "$@" > "${work}/out" 2> "${work}/err"; then fail "${what}: accepted ($(cat "${work}/out"))"; else pass "${what}"; fi
}
field() { sed -n "s/^$1=//p" "${work}/out"; }

# A wheel and an sdist of a package, as uv build makes them.
make_dist() {
  local dir="$1" name="$2" version="$3" stem
  # As uv build names its files: lower case, runs of - _ . as one _.
  stem="$(tr 'A-Z' 'a-z' <<< "${name}" | sed -E 's/[-_.]+/_/g')"
  mkdir -p "${dir}/src/${stem}-${version}.dist-info"
  printf 'Metadata-Version: 2.4\nName: %s\nVersion: %s\n\nThe description.\nName: not-this\n' \
    "${name}" "${version}" > "${dir}/src/${stem}-${version}.dist-info/METADATA"
  echo "x = 1" > "${dir}/src/${stem}.py"
  (cd "${dir}/src" && python3 -c "
import sys, zipfile
with zipfile.ZipFile(sys.argv[1], 'w') as z:
    for f in sys.argv[2:]:
        z.write(f)
" "../${stem}-${version}-py3-none-any.whl" "${stem}.py" "${stem}-${version}.dist-info/METADATA")
  tar -czf "${dir}/${stem}-${version}.tar.gz" -C "${dir}/src" "${stem}.py"
  rm -rf "${dir}/src"
}

V=1.4.0
dist="${work}/dist"
make_dist "${dist}" "Mini_App.Polis-Common" "${V}"

# ---- identify ---------------------------------------------------------------

accepts "a wheel and an sdist of the release" "${tool}" identify "${dist}" "${V}"
[ "$(field name)" = mini-app-polis-common ] && pass "the name is normalised as PyPI's URLs take it" || fail "name is '$(field name)'"
[[ "$(field id)" =~ ^sha256:[0-9a-f]{64}$ ]] && pass "the identity is a digest" || fail "id is '$(field id)'"
ID="$(field id)"
accepts "the same files again" "${tool}" identify "${dist}" "${V}"
[ "$(field id)" = "${ID}" ] && pass "the identity is the same for the same files" || fail "the identity changed"
[ "$(field files)" = "mini_app_polis_common-${V}-py3-none-any.whl mini_app_polis_common-${V}.tar.gz" ] \
  && pass "the files are listed by name in byte order" || fail "files are '$(field files)'"

refuses "another version than the wheel's" "${tool}" identify "${dist}" "1.4.1"
refuses "no version" "${tool}" identify "${dist}" ""
refuses "no dist directory" "${tool}" identify "${work}/nowhere" "${V}"

two="${work}/two-wheels"; make_dist "${two}" "pkg" "${V}"
cp "${two}/pkg-${V}-py3-none-any.whl" "${two}/pkg-${V}-py3-none-linux_x86_64.whl"
refuses "two wheels" "${tool}" identify "${two}" "${V}"
nosdist="${work}/no-sdist"; make_dist "${nosdist}" "pkg" "${V}"; rm "${nosdist}/pkg-${V}.tar.gz"
refuses "no sdist" "${tool}" identify "${nosdist}" "${V}"
odd="${work}/odd-sdist"; make_dist "${odd}" "pkg" "${V}"; mv "${odd}/pkg-${V}.tar.gz" "${odd}/pkg-1.3.0.tar.gz"
refuses "an sdist of another version" "${tool}" identify "${odd}" "${V}"
changed="${work}/changed"; make_dist "${changed}" "Mini_App.Polis-Common" "${V}"; echo more >> "${changed}/mini_app_polis_common-${V}.tar.gz"
accepts "changed bytes" "${tool}" identify "${changed}" "${V}"
[ "$(field id)" != "${ID}" ] && pass "changed bytes change the identity" || fail "changed bytes kept the identity"

# ---- the stand-in PyPI --------------------------------------------------------
#
# /pypi/<name>/<version>/json answers from ${work}/index/<name>/<version>.json
# when it exists (404 otherwise; 503 for the name "broken"). /_/oidc/audience
# names "pypi"; /_/oidc/mint-token mints only for the OIDC token "good". The
# GitHub token endpoint is /github-token and issues ${work}/oidc.

mkdir -p "${work}/index"
port="$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')"
cat > "${work}/stand-in.py" <<'PY'
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
root = sys.argv[2]
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def answer(self, code, body):
        data = (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        url = urlparse(self.path)
        parts = url.path.strip("/").split("/")
        if url.path == "/_/oidc/audience":
            return self.answer(200, {"audience": "pypi"})
        if url.path == "/github-token":
            if self.headers.get("Authorization") != "bearer request-token":
                return self.answer(403, {"message": "bad request token"})
            if parse_qs(url.query).get("audience") != ["pypi"]:
                return self.answer(400, {"message": "wrong audience"})
            return self.answer(200, {"value": open(os.path.join(root, "oidc")).read().strip()})
        if len(parts) == 4 and parts[0] == "pypi" and parts[3] == "json":
            if parts[1] == "broken":
                return self.answer(503, "<html>unavailable</html>")
            path = os.path.join(root, "index", parts[1], parts[2] + ".json")
            if os.path.exists(path):
                return self.answer(200, open(path).read())
            return self.answer(404, {"message": "Not Found"})
        self.answer(404, {"message": "Not Found"})
    def do_POST(self):
        if self.path != "/_/oidc/mint-token":
            return self.answer(404, {"message": "Not Found"})
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if body.get("token") == "good":
            return self.answer(200, {"success": True, "token": "pypi-minted"})
        if body.get("token") == "html":
            return self.answer(502, "<html>bad gateway</html>")
        self.answer(422, {"message": "Token request failed", "errors": [
            {"code": "invalid-publisher", "description": "valid token, but no corresponding publisher (job_workflow_ref did not match)"}]})
HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
PY
python3 "${work}/stand-in.py" "${port}" "${work}" > "${work}/server.log" 2>&1 &
server_pid=$!
index="http://127.0.0.1:${port}"
for _ in $(seq 1 50); do curl -s -o /dev/null "${index}/_/oidc/audience" && break; sleep 0.1; done

# The release JSON PyPI would serve for the files in a dist directory, or
# for some of them.
publish_to_standin() {
  local name="$1" version="$2" src="$3"; shift 3
  mkdir -p "${work}/index/${name}"
  (cd "${src}" && for f in "$@"; do
    jq -n --arg f "${f}" --arg s "$(sha256sum "${f}" | cut -d' ' -f1)" '{filename: $f, digests: {sha256: $s}}'
  done) | jq -s '{info: {version: "'"${version}"'"}, urls: .}' > "${work}/index/${name}/${version}.json"
}

N=mini-app-polis-common
WHL="mini_app_polis_common-${V}-py3-none-any.whl"
SDIST="mini_app_polis_common-${V}.tar.gz"

# ---- running ------------------------------------------------------------------

accepts "a release PyPI does not have" "${tool}" running "${index}" "${N}" "${V}" "${dist}"
[ -z "$(field version)$(field id)" ] && pass "nothing is reported for it" || fail "reported '$(field version)' '$(field id)'"
wanted_running() { "${decide}" decide "${V}" "${ID}" "$(field version)" "$(field id)" | sed -n 1p; }
[ "$(wanted_running)" = deploy ] && pass "nothing on PyPI: publish" || fail "nothing on PyPI: $(wanted_running)"

publish_to_standin "${N}" "${V}" "${dist}" "${WHL}"
accepts "a release PyPI has only part of" "${tool}" running "${index}" "${N}" "${V}" "${dist}"
[ -z "$(field version)" ] && [ "$(field id)" = "partial:1-of-2" ] && pass "a partial release reports no version" || fail "partial: '$(field version)' '$(field id)'"
[ "$(wanted_running)" = deploy ] && pass "part on PyPI: publish the rest" || fail "part on PyPI: $(wanted_running)"

publish_to_standin "${N}" "${V}" "${dist}" "${WHL}" "${SDIST}"
accepts "a release PyPI has whole" "${tool}" running "${index}" "${N}" "${V}" "${dist}"
[ "$(field version)" = "${V}" ] && [ "$(field id)" = "${ID}" ] && pass "the same bytes report the same identity" || fail "whole: '$(field version)' '$(field id)'"
[ "$(wanted_running)" = skip ] && pass "already on PyPI: skip" || fail "already on PyPI: $(wanted_running)"

publish_to_standin "${N}" "${V}" "${changed}" "${WHL}" "${SDIST}"
accepts "a release PyPI has from another build" "${tool}" running "${index}" "${N}" "${V}" "${dist}"
[ "$(field version)" = "${V}" ] && [ "$(field id)" != "${ID}" ] && pass "other bytes report another identity" || fail "other build: '$(field version)' '$(field id)'"

refuses "PyPI unavailable" "${tool}" running "${index}" "broken" "${V}" "${dist}"
refuses "PyPI unreachable" "${tool}" running "http://127.0.0.1:1" "${N}" "${V}" "${dist}"

# ---- mint -----------------------------------------------------------------------

export ACTIONS_ID_TOKEN_REQUEST_URL="${index}/github-token?x=1"
export ACTIONS_ID_TOKEN_REQUEST_TOKEN="request-token"
echo good > "${work}/oidc"
accepts "a job PyPI trusts" "${tool}" mint "${index}"
if grep -q pypi-minted "${work}/out" "${work}/err"; then fail "the minted token was printed"; else pass "the minted token is never printed"; fi
echo other > "${work}/oidc"
refuses "a job PyPI does not trust" "${tool}" mint "${index}"
grep -q "job_workflow_ref did not match" "${work}/err" && pass "PyPI's reason is shown" || fail "no reason shown: $(cat "${work}/err")"
echo html > "${work}/oidc"
refuses "PyPI answering with no JSON" "${tool}" mint "${index}"
refuses "GitHub refusing the token request" env ACTIONS_ID_TOKEN_REQUEST_TOKEN=wrong "${tool}" mint "${index}"
refuses "no id-token permission" env -u ACTIONS_ID_TOKEN_REQUEST_URL "${tool}" mint "${index}"

refuses "an unknown command" "${tool}" publish "${dist}"

if [ "${failures}" -ne 0 ]; then
  echo "${failures} pypi-publish case(s) failed."
  exit 1
fi
echo "Every pypi-publish case passed."
