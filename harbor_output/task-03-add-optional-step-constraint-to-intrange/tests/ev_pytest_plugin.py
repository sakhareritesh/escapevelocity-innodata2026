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
