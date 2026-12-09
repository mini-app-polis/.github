#!/usr/bin/env bash
# Proves lambda-functions.sh, which reads a python-service's several Lambda
# functions: the handlers the build zips and probes, and the functions each
# environment deploys to and verifies, with every way the spec can be
# wrong. Run by the self-test, and by hand:
#
#   bash scripts/test-lambda-functions.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tool="${here}/../.github/actions/lambda-functions/lambda-functions.sh"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

failures=0
pass() { echo "ok: $1"; }
fail() { echo "::error::$1"; failures=$((failures + 1)); }
# run <what> <spec> <args...>: the tool with SPEC set, output in work/out
run() {
  local spec="$1"; shift
  SPEC="${spec}" HANDLER="${HANDLER:-}" DEFAULT_TRIGGER="${DEFAULT_TRIGGER:-sqs}" "${tool}" "$@" > "${work}/out" 2> "${work}/err"
}
gives() {
  local what="$1" spec="$2" want="$3"; shift 3
  if run "${spec}" "$@"; then
    [ "$(cat "${work}/out")" = "${want}" ] && pass "${what}" || fail "${what}: got '$(cat "${work}/out")', wanted '${want}'"
  else
    fail "${what}: refused ($(cat "${work}/err"))"
  fi
}
refuses() {
  local what="$1" spec="$2"; shift 2
  if run "${spec}" "$@"; then fail "${what}: accepted ($(cat "${work}/out"))"; else pass "${what}"; fi
}

# The deejay-cog shape: four functions from one package, none in development
# but one, and one scheduled.
DEEJAY='[
  {"handler": "deejay_cog.worker.lambda_handler", "function-name": "deejay", "role-arn": "arn:role/deejay", "function-name-development": "deejay-dev", "role-arn-development": "arn:role/deejay-dev"},
  {"handler": "deejay_cog.fingerprint.lambda_handler", "function-name": "fingerprint", "role-arn": "arn:role/fingerprint", "function-name-development": "fingerprint-dev"},
  {"handler": "deejay_cog.library_worker.lambda_handler", "function-name": "library", "role-arn": "arn:role/library"},
  {"handler": "deejay_cog.intake_worker.lambda_handler", "trigger": "schedule", "function-name": "intake", "role-arn": "arn:role/intake"}
]'

# ---- handlers ------------------------------------------------------------------

gives "every handler, in order, with its trigger" "${DEEJAY}" "deejay_cog.worker.lambda_handler sqs
deejay_cog.fingerprint.lambda_handler sqs
deejay_cog.library_worker.lambda_handler sqs
deejay_cog.intake_worker.lambda_handler schedule" handlers
DEFAULT_TRIGGER=schedule gives "a function with no trigger takes lambda-trigger" \
  '[{"handler": "a.b"}]' "a.b schedule" handlers
gives "a handler two functions share is zipped and probed once" \
  '[{"handler": "a.b", "function-name": "one"}, {"handler": "a.b", "function-name": "two"}]' "a.b sqs" handlers
gives "the build needs no names or roles (a pull request that cannot see variables)" \
  '[{"handler": "a.b", "function-name": "", "role-arn": ""}]' "a.b sqs" handlers

# ---- resolve ---------------------------------------------------------------------

gives "production: every function, with its own role" "${DEEJAY}" \
  '[{"handler":"deejay_cog.worker.lambda_handler","trigger":"sqs","name":"deejay","role":"arn:role/deejay"},{"handler":"deejay_cog.fingerprint.lambda_handler","trigger":"sqs","name":"fingerprint","role":"arn:role/fingerprint"},{"handler":"deejay_cog.library_worker.lambda_handler","trigger":"sqs","name":"library","role":"arn:role/library"},{"handler":"deejay_cog.intake_worker.lambda_handler","trigger":"schedule","name":"intake","role":"arn:role/intake"}]' \
  resolve production
gives "development: only the functions with a development name; the role falls back to production's" "${DEEJAY}" \
  '[{"handler":"deejay_cog.worker.lambda_handler","trigger":"sqs","name":"deejay-dev","role":"arn:role/deejay-dev"},{"handler":"deejay_cog.fingerprint.lambda_handler","trigger":"sqs","name":"fingerprint-dev","role":"arn:role/fingerprint"}]' \
  resolve development
gives "development with no development function at all: none" \
  '[{"handler": "a.b", "function-name": "f", "role-arn": "r"}]' '[]' resolve development
gives "an empty development role falls back to production's" \
  '[{"handler": "a.b", "function-name": "f", "role-arn": "r", "function-name-development": "f-dev", "role-arn-development": ""}]' \
  '[{"handler":"a.b","trigger":"sqs","name":"f-dev","role":"r"}]' resolve development

# ---- refusals ---------------------------------------------------------------------

refuses "not JSON" 'handler: a.b' handlers
refuses "an empty array" '[]' handlers
refuses "an object, not an array" '{"handler": "a.b"}' handlers
refuses "an array of strings" '["a.b"]' handlers
refuses "no handler" '[{"function-name": "f"}]' handlers
refuses "a handler that is not module.function" '[{"handler": "handler"}]' handlers
refuses "a handler with a space" '[{"handler": "a.b c"}]' handlers
refuses "an unknown trigger" '[{"handler": "a.b", "trigger": "http"}]' handlers
DEFAULT_TRIGGER=cron refuses "an unknown lambda-trigger" '[{"handler": "a.b"}]' handlers
refuses "one handler with two triggers" '[{"handler": "a.b", "trigger": "sqs"}, {"handler": "a.b", "trigger": "schedule"}]' handlers
refuses "an unknown key (a typo)" '[{"handler": "a.b", "function_name": "f"}]' handlers
HANDLER=a.b refuses "lambda-handler set as well" '[{"handler": "a.b"}]' handlers
refuses "production: no function-name" '[{"handler": "a.b", "role-arn": "r"}]' resolve production
refuses "production: an empty function-name (an unset variable)" '[{"handler": "a.b", "function-name": "", "role-arn": "r"}]' resolve production
refuses "production: no role" '[{"handler": "a.b", "function-name": "f"}]' resolve production
refuses "development: no role at all" '[{"handler": "a.b", "function-name": "f", "function-name-development": "f-dev"}]' resolve development
refuses "two functions with one name" '[{"handler": "a.b", "function-name": "f", "role-arn": "r"}, {"handler": "a.c", "function-name": "f", "role-arn": "r"}]' resolve production
refuses "a development function that is production's" '[{"handler": "a.b", "function-name": "f", "role-arn": "r", "function-name-development": "f"}]' resolve development
refuses "an unknown environment" "${DEEJAY}" resolve staging
refuses "resolve without an environment" "${DEEJAY}" resolve
refuses "an unknown command" "${DEEJAY}" deploy

if [ "${failures}" -ne 0 ]; then
  echo "${failures} lambda-functions case(s) failed."
  exit 1
fi
echo "Every lambda-functions case passed."
