"""Starter repository configurations for the Innodata hackathon."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RepoConfig:
    key: str
    name: str
    url: str
    language: str
    test_runner: str
    install_cmd: str
    test_cmd: str
    base_image: str
    license: str
    dockerfile_extra: str = ""
    harness: str = "pytest"
    agent_notes: str = ""   # repository facts every code-writing agent must respect


_APT_GIT = (
    "RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates less "
    "&& rm -rf /var/lib/apt/lists/*\n"
)

STARTER_REPOS: dict[str, RepoConfig] = {
    "click": RepoConfig(
        key="click",
        name="pallets/click",
        url="https://github.com/pallets/click.git",
        language="python",
        test_runner="pytest",
        install_cmd="pip install --no-cache-dir -e . pytest==9.2.0",
        test_cmd="python -m pytest",
        base_image="python:3.12-slim",
        license="BSD-3-Clause",
        dockerfile_extra=_APT_GIT + "ENV PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1\n",
        harness="pytest",
        agent_notes=(
            "Repository facts (pallets/click 8.5.1):\n"
            "- Python >= 3.10. Package source lives in src/click/, tests in tests/.\n"
            "- pytest runs with filterwarnings = error: any warning raised during a test "
            "fails it.\n"
            "- tests/test_imports.py only allows click to import these stdlib modules at "
            "import time: abc, codecs, collections, configparser, contextlib, datetime, enum, "
            "errno, fcntl, functools, gettext, inspect, io, itertools, os, re, stat, struct, "
            "sys, threading, types, typing, uuid, weakref. Import anything else lazily "
            "inside the function that needs it.\n"
            "- Test CLIs with click.testing.CliRunner: result = CliRunner().invoke(cli, args); "
            "check result.exit_code, result.output and result.exception.\n"
            "- Public names are re-exported from src/click/__init__.py."
        ),
    ),
    "zod": RepoConfig(
        key="zod",
        name="colinhacks/zod",
        url="https://github.com/colinhacks/zod.git",
        language="typescript",
        test_runner="vitest",
        install_cmd="pnpm install && pnpm build",
        test_cmd="pnpm vitest run",
        base_image="node:20-slim",
        license="MIT",
        dockerfile_extra=_APT_GIT + "RUN npm install -g pnpm\n",
        harness="vitest",
    ),
    "jsoncpp": RepoConfig(
        key="jsoncpp",
        name="open-source-parsers/jsoncpp",
        url="https://github.com/open-source-parsers/jsoncpp.git",
        language="cpp",
        test_runner="ctest",
        install_cmd="cmake -S . -B build && cmake --build build -j4",
        test_cmd="ctest --test-dir build --output-on-failure",
        base_image="gcc:13",
        license="MIT",
        dockerfile_extra=(
            "RUN apt-get update && apt-get install -y --no-install-recommends git cmake "
            "&& rm -rf /var/lib/apt/lists/*\n"
        ),
        harness="ctest",
    ),
}


def get_repo_config(repo_name: str) -> RepoConfig:
    key = repo_name.lower().strip()
    if "/" in key:
        key = key.split("/")[-1]
    if key not in STARTER_REPOS:
        raise ValueError(
            f"Unknown starter repo '{repo_name}'. "
            f"Choose from: {', '.join(STARTER_REPOS)}"
        )
    return STARTER_REPOS[key]
