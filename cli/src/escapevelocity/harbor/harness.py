"""Scripts shipped inside every Harbor task package.

The verifier follows the hackathon grading rule: reward is 0.0 if any
PASS_TO_PASS (regression) test fails, otherwise the share of FAIL_TO_PASS
(feature) tests that pass.
"""

from __future__ import annotations

from .repos import RepoConfig

SOLVE_SH = """\
#!/bin/bash
# Oracle solution: apply the EscapeVelocity reference implementation.
set -euo pipefail
cd /app
git apply --verbose --whitespace=nowarn /solution/patch.diff
"""

TEST_SH_PYTHON = """\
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

python3 -m pytest -p ev_pytest_plugin -p no:cacheprovider \\
  --continue-on-collection-errors -q --tb=short $TARGETS \\
  > /logs/verifier/pytest.log 2>&1
tail -n 25 /logs/verifier/pytest.log

if [ "${EV_MODE:-grade}" != "collect" ]; then
  python3 /tests/grade.py
fi
"""

PYTEST_PLUGIN = '''\
"""Record the outcome of every pytest node id to $EV_RESULTS."""

import json
import os

_outcomes = {}


def pytest_runtest_logreport(report):
    if report.when == "call":
        if report.passed:
            _outcomes[report.nodeid] = "passed"
        elif report.skipped:
            _outcomes[report.nodeid] = "skipped"
        else:
            _outcomes[report.nodeid] = "failed"
    elif report.failed:
        _outcomes[report.nodeid] = "failed"
    elif report.when == "setup" and report.skipped:
        _outcomes[report.nodeid] = "skipped"


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("EV_RESULTS", "/logs/verifier/test_results.json")
    with open(path, "w") as fh:
        json.dump(_outcomes, fh, indent=1, sort_keys=True)
'''

GRADE_PY = '''\
"""Grade a verifier run.

reward = 0.0 if any PASS_TO_PASS test fails,
         otherwise passed FAIL_TO_PASS / total FAIL_TO_PASS.
"""

import json
import os
import sys
from pathlib import Path

TESTS = Path("/tests")
OUT = Path("/logs/verifier")


def _load(name):
    return json.loads((TESTS / name).read_text())


def main():
    f2p = _load("fail_to_pass.json")
    p2p = _load("pass_to_pass.json")
    feature_only = os.environ.get("EV_SCOPE") == "feature"
    if feature_only:
        p2p = []

    if "--files" in sys.argv:
        print(" ".join(sorted({t.split("::")[0] for t in f2p + p2p})) or "tests")
        return

    try:
        results = json.loads((OUT / "test_results.json").read_text())
    except (OSError, ValueError):
        results = {}

    feature_passed = [t for t in f2p if results.get(t) == "passed"]
    regressions = [t for t in p2p if results.get(t) != "passed"]
    if regressions or not f2p:
        reward = 0.0
    else:
        reward = len(feature_passed) / len(f2p)

    (OUT / "reward.txt").write_text(str(round(reward, 4)))
    (OUT / "grading.json").write_text(json.dumps({
        "reward": reward,
        "fail_to_pass": {"total": len(f2p), "passed": len(feature_passed),
                         "failed": [t for t in f2p if t not in feature_passed]},
        "pass_to_pass": {"total": len(p2p), "failed": regressions},
    }, indent=2))

    print("")
    print("EscapeVelocity grading")
    print(f"  FAIL_TO_PASS (feature tests)   : {len(feature_passed)}/{len(f2p)} passed")
    print(f"  PASS_TO_PASS (regression tests): {len(p2p) - len(regressions)}/{len(p2p)} passed")
    print(f"  reward = {round(reward, 4)}")


if __name__ == "__main__":
    main()
'''


def dockerfile(repo: RepoConfig, base_commit: str) -> str:
    return (
        f"FROM {repo.base_image}\n"
        f"{repo.dockerfile_extra.rstrip()}\n"
        "WORKDIR /app\n"
        f"RUN git clone {repo.url} /app \\\n"
        f" && git checkout --quiet {base_commit} \\\n"
        " && git config --global --add safe.directory /app\n"
        f"RUN {repo.install_cmd}\n"
    )
