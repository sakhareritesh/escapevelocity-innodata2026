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
