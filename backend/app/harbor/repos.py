"""Starter repository configurations for the Innodata hackathon."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RepoConfig:
    name: str
    url: str
    language: str
    test_runner: str
    install_cmd: str
    test_cmd: str
    build_cmd: str
    base_image: str
    dockerfile_extra: str = ""


STARTER_REPOS: dict[str, RepoConfig] = {
    "click": RepoConfig(
        name="pallets/click",
        url="https://github.com/pallets/click.git",
        language="python",
        test_runner="pytest",
        install_cmd="pip install -e '.[dev]'",
        test_cmd="python -m pytest",
        build_cmd="pip install -e .",
        base_image="python:3.12-slim",
        dockerfile_extra=(
            "RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*\n"
        ),
    ),
    "zod": RepoConfig(
        name="colinhacks/zod",
        url="https://github.com/colinhacks/zod.git",
        language="typescript",
        test_runner="vitest",
        install_cmd="pnpm install && pnpm build",
        test_cmd="pnpm vitest run",
        build_cmd="pnpm build",
        base_image="node:20-slim",
        dockerfile_extra=(
            "RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*\n"
            "RUN npm install -g pnpm\n"
        ),
    ),
    "jsoncpp": RepoConfig(
        name="open-source-parsers/jsoncpp",
        url="https://github.com/open-source-parsers/jsoncpp.git",
        language="cpp",
        test_runner="ctest",
        install_cmd="mkdir -p build && cd build && cmake .. && cmake --build .",
        test_cmd="cd build && ctest --output-on-failure",
        build_cmd="cd build && cmake --build .",
        base_image="gcc:13",
        dockerfile_extra=(
            "RUN apt-get update && apt-get install -y git cmake && rm -rf /var/lib/apt/lists/*\n"
        ),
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
