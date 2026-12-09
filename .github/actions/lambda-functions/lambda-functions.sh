#!/usr/bin/env bash
# Reads a python-service's `lambda-functions`: several Lambda functions
# shipped from one repository, one zip and one release (README, "Several
# Lambda functions"). Kept out of the action so it can be tested on its own
# (scripts/test-lambda-functions.sh). Everything comes in through the
# environment, so no value is ever spliced into a command line:
#
#   SPEC              the lambda-functions input: a JSON array, one object a
#                     function:
#                       handler                    module.path.function (required)
#                       trigger                    sqs | schedule (default DEFAULT_TRIGGER)
#                       function-name              production's function
#                       role-arn                   its CI deploy role
#                       function-name-development  development's; empty or
#                                                  absent: none, and
#                                                  development skips it
#                       role-arn-development       empty or absent: role-arn
#   HANDLER           the single-function lambda-handler input, which must
#                     be empty when SPEC is set
#   DEFAULT_TRIGGER   the lambda-trigger input
#
#   lambda-functions.sh handlers
#       Every handler the zip must serve, one "<handler> <trigger>" a line,
#       in the spec's order, each once. Checks only what the build needs, so
#       a pull request whose run cannot see the repository's variables (the
#       names and roles) still builds.
#
#   lambda-functions.sh resolve <environment>
#       The functions to deploy to and verify in development or production,
#       as one line of JSON: [{"handler", "trigger", "name", "role"}, ...].
#       Development leaves out every function with no development name; the
#       array may then be empty. Fails on a missing name or role, or two
#       functions with one name.
set -euo pipefail

fail() { echo "$1" >&2; exit 1; }

spec_ok() {
  [ -z "${HANDLER:-}" ] || fail "lambda-handler and lambda-functions are two ways to name the same thing: pass one. lambda-handler is for a single function, lambda-functions for several."
  local trigger="${DEFAULT_TRIGGER:-sqs}"
  jq -e 'type == "array" and length > 0 and all(.[]; type == "object")' <<< "${SPEC}" > /dev/null 2>&1 \
    || fail "lambda-functions is not a JSON array of objects, one a function: ${SPEC:0:200}"
  local unknown
  unknown="$(jq -r '[.[] | keys[] | select(IN("handler", "trigger", "function-name", "role-arn", "function-name-development", "role-arn-development") | not)] | unique | join(", ")' <<< "${SPEC}")"
  [ -z "${unknown}" ] || fail "lambda-functions: unknown key(s) ${unknown}. Each function takes handler, trigger, function-name, role-arn, function-name-development and role-arn-development."
  local bad
  bad="$(jq -r --arg t "${trigger}" '.[] | .handler // "" | select(test("^[A-Za-z_][A-Za-z0-9_]*(\\.[A-Za-z_][A-Za-z0-9_]*)+$") | not) | if . == "" then "(none)" else . end' <<< "${SPEC}")"
  [ -z "${bad}" ] || fail "lambda-functions: every function needs a handler, module.path.function: ${bad//$'\n'/, }"
  bad="$(jq -r --arg t "${trigger}" '.[] | (.trigger // $t) | select(IN("sqs", "schedule") | not)' <<< "${SPEC}")"
  [ -z "${bad}" ] || fail "lambda-functions: a trigger is sqs or schedule, not ${bad//$'\n'/, }."
  case "${trigger}" in sqs|schedule) ;; *) fail "lambda-trigger is sqs or schedule, not '${trigger}'." ;; esac
  # One handler with two triggers would need two probes of one function.
  bad="$(jq -r --arg t "${trigger}" 'group_by(.handler) | .[] | select((map(.trigger // $t) | unique | length) > 1) | .[0].handler' <<< "${SPEC}")"
  [ -z "${bad}" ] || fail "lambda-functions: ${bad//$'\n'/, } is given more than one trigger."
}

handlers() {
  spec_ok
  jq -r --arg t "${DEFAULT_TRIGGER:-sqs}" '
    reduce (.[] | {handler, trigger: (.trigger // $t)}) as $f ([];
      if any(.[]; .handler == $f.handler) then . else . + [$f] end)
    | .[] | "\(.handler) \(.trigger)"' <<< "${SPEC}"
}

resolve() {
  local environment="$1"
  case "${environment}" in development|production) ;; *) fail "environment is '${environment}': it is development or production." ;; esac
  spec_ok
  local functions
  functions="$(jq -c --arg e "${environment}" --arg t "${DEFAULT_TRIGGER:-sqs}" '[.[] |
      {handler, trigger: (.trigger // $t),
       name: (if $e == "production" then (.["function-name"] // "") else (.["function-name-development"] // "") end),
       role: (if $e == "production" then (.["role-arn"] // "")
              else ((.["role-arn-development"] // "") | if . == "" then null else . end) // (.["role-arn"] // "") end),
       production: (.["function-name"] // "")}
      | select($e == "production" or .name != "")]' <<< "${SPEC}")"
  local missing
  missing="$(jq -r '.[] | select(.name == "") | .handler' <<< "${functions}")"
  [ -z "${missing}" ] || fail "lambda-functions: no function-name for ${missing//$'\n'/, }."
  missing="$(jq -r '.[] | select(.role == "") | "\(.name) (\(.handler))"' <<< "${functions}")"
  [ -z "${missing}" ] || fail "lambda-functions: no role-arn for ${missing//$'\n'/, } in ${environment}."
  local twice
  twice="$(jq -r '[.[].name] | group_by(.) | .[] | select(length > 1) | .[0]' <<< "${functions}")"
  [ -z "${twice}" ] || fail "lambda-functions: ${twice//$'\n'/, } is named by more than one function in ${environment}."
  if [ "${environment}" = development ]; then
    twice="$(jq -r '.[] | select(.name == .production) | .name' <<< "${functions}")"
    [ -z "${twice}" ] || fail "lambda-functions: ${twice//$'\n'/, } is both a production and a development function."
  fi
  jq -c '[.[] | del(.production)]' <<< "${functions}"
}

case "${1:-}" in
  handlers) [ "$#" -eq 1 ] || fail "usage: $0 handlers"; handlers ;;
  resolve) [ "$#" -eq 2 ] || fail "usage: $0 resolve <environment>"; resolve "$2" ;;
  *) fail "usage: $0 handlers | resolve <environment>" ;;
esac
