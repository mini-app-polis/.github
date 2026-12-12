#!/usr/bin/env bash
# Proves shard.py, the integration stage's split by test file: every file in
# exactly one shard, the same split for the same tree, options and their
# values kept for every shard, the floor left to the combined coverage, and
# the check that catches a file run twice or not at all. Run by the
# self-test, and by hand:
#
#   bash scripts/test-integration-shard.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tool="${here}/../.github/actions/integration-shard/shard.py"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

failures=0
pass() { echo "ok: $1"; }
fail() { echo "::error::$1"; failures=$((failures + 1)); }

cd "${work}"
mkdir -p src/app tests/unit tests/integration/deep tests/integration/__pycache__
touch src/app/__init__.py src/app/test_helpers_not_a_test.txt
for f in tests/unit/test_a.py tests/unit/test_b.py tests/integration/test_c.py \
  tests/integration/test_d.py tests/integration/deep/test_e.py tests/integration/f_test.py \
  tests/integration/conftest.py tests/integration/helpers.py tests/integration/__pycache__/test_c.cpython-312.py; do
  echo "def test(): pass" > "${f}"
done
args="tests/integration tests/unit --cov=src --cov src --cov-report=term-missing"

split() { PYTEST_ARGS="$1" SHARD_LIST="${work}/lists/shard-$2.txt" python3 "${tool}" split "$2" "$3"; }

mkdir -p lists
all=""
for i in 0 1 2; do
  out="$(split "${args}" "${i}" 3)"
  all+="$(cat "lists/shard-${i}.txt")"$'\n'
  case "${out}" in
    *"--cov=src --cov src --cov-report=term-missing --cov-fail-under=0") pass "shard ${i} keeps every option and its value, and drops the floor" ;;
    *) fail "shard ${i}: ${out}" ;;
  esac
done
want="tests/integration/deep/test_e.py
tests/integration/f_test.py
tests/integration/test_c.py
tests/integration/test_d.py
tests/unit/test_a.py
tests/unit/test_b.py"
got="$(sort <<< "${all}" | sed '/^$/d')"
[ "${got}" = "${want}" ] && pass "the six test files, once each, and no conftest, helper or cache file" || fail "files across shards: ${got}"
PYTEST_ARGS="${args}" python3 "${tool}" check 3 lists > /dev/null 2>&1 && pass "check accepts the split" || fail "check refused the split"

first="$(split "${args}" 1 3)"; again="$(split "${args}" 1 3)"
[ "${first}" = "${again}" ] && pass "the same tree splits the same way" || fail "the split changed between runs"

cat lists/shard-0.txt >> lists/shard-1.txt
if PYTEST_ARGS="${args}" python3 "${tool}" check 3 lists > /dev/null 2>&1; then fail "check accepted a file in two shards"; else pass "check refuses a file in two shards"; fi
split "${args}" 1 3 > /dev/null
: > lists/shard-2.txt
if PYTEST_ARGS="${args}" python3 "${tool}" check 3 lists > /dev/null 2>&1; then fail "check accepted a file in no shard"; else pass "check refuses a file in no shard"; fi
rm lists/shard-2.txt
if PYTEST_ARGS="${args}" python3 "${tool}" check 3 lists > /dev/null 2>&1; then fail "check accepted a missing list"; else pass "check refuses a shard with no list"; fi

out="$(split "${args}" 7 8)"
[ -z "${out}" ] && pass "a shard with no test file runs nothing" || fail "an empty shard: ${out}"
if split "${args}" 3 3 > /dev/null 2>&1; then fail "shard 3 of 3 accepted"; else pass "a shard index past the count is refused"; fi

out="$(PYTEST_ARGS="tests/unit/test_a.py tests/integration -x" python3 "${tool}" split 0 1)"
[ "${out}" = "tests/integration/deep/test_e.py tests/integration/f_test.py tests/integration/test_c.py tests/integration/test_d.py tests/unit/test_a.py -x --cov-fail-under=0" ] \
  && pass "a test file named outright is one of the files" || fail "file argument: ${out}"

[ "$(PYTEST_ARGS="tests --cov-fail-under=85" python3 "${tool}" fail-under)" = 85 ] && pass "the floor from --cov-fail-under=N" || fail "fail-under, = form"
[ "$(PYTEST_ARGS="tests --cov-fail-under 70" python3 "${tool}" fail-under)" = 70 ] && pass "the floor from --cov-fail-under N" || fail "fail-under, spaced form"
[ -z "$(PYTEST_ARGS="tests" python3 "${tool}" fail-under)" ] && pass "no floor named: the repository's own" || fail "fail-under, none"

printf '[tool.pytest.ini_options]\npython_files = ["check_*.py"]\n' > pyproject.toml
echo "def test(): pass" > tests/unit/check_g.py
out="$(PYTEST_ARGS="tests/unit" python3 "${tool}" split 0 1)"
[ "${out}" = "tests/unit/check_g.py --cov-fail-under=0" ] && pass "pyproject's python_files decide what a test file is" || fail "python_files: ${out}"

if [ "${failures}" -gt 0 ]; then
  echo "::error::${failures} case(s) failed."
  exit 1
fi
echo "every case decided as it should"
