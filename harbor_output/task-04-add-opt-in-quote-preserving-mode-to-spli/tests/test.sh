#!/bin/bash
# EscapeVelocity verifier (SWE-bench style FAIL_TO_PASS / PASS_TO_PASS grading).
set -uo pipefail
cd /app
mkdir -p /logs/verifier

# Hidden feature tests are copied in only at verification time.
cp -R /tests/feature/. /app/

export PYTHONPATH="/tests${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
export EV_RESULTS=/logs/verifier/test_results.json

if [ "${EV_MODE:-grade}" = "collect" ]; then
  TARGETS="tests"
else
  TARGETS=$(python3 /tests/grade.py --files)
fi

python3 -m pytest -p ev_pytest_plugin -p no:cacheprovider \
  --continue-on-collection-errors -q --tb=short $TARGETS \
  > /logs/verifier/pytest.log 2>&1
tail -n 25 /logs/verifier/pytest.log

if [ "${EV_MODE:-grade}" != "collect" ]; then
  python3 /tests/grade.py
fi
