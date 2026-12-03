"""Run the official Harbor validation matrix (nop + oracle) and collect rewards."""

from __future__ import annotations

import json
import os
import subprocess
import time
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class TrialReward:
    task: str
    agent: str
    reward: float | None
    exception: str = ""
    trial_dir: str = ""


@dataclass
class AgentRun:
    agent: str
    job_dir: str
    seconds: float
    exit_code: int
    rewards: dict[str, TrialReward] = field(default_factory=dict)


def find_task_dirs(root: str) -> list[Path]:
    root_path = Path(root)
    if (root_path / "task.toml").is_file():
        return [root_path]
    return sorted(p.parent for p in root_path.glob("*/task.toml"))


def harbor_env() -> dict:
    env = dict(os.environ)
    env.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def run_agent(
    tasks_path: str,
    agent: str,
    jobs_dir: str,
    n_concurrent: int,
    stream: bool = True,
) -> AgentRun:
    out = Path(jobs_dir) / agent
    out.mkdir(parents=True, exist_ok=True)
    before = {p.name for p in out.iterdir() if p.is_dir()}
    cmd = [
        "harbor", "run", "-p", str(tasks_path), "-a", agent, "-k", "1",
        "-n", str(n_concurrent), "-o", str(out), "--no-delete", "-y",
    ]
    t0 = time.time()
    proc = subprocess.run(
        cmd, env=harbor_env(),
        stdout=None if stream else subprocess.PIPE,
        stderr=subprocess.DEVNULL if stream else subprocess.PIPE,
    )
    seconds = round(time.time() - t0, 1)

    new_jobs = sorted(p for p in out.iterdir() if p.is_dir() and p.name not in before)
    job_dir = new_jobs[-1] if new_jobs else None
    run = AgentRun(agent=agent, job_dir=str(job_dir or ""), seconds=seconds, exit_code=proc.returncode)
    if job_dir:
        run.rewards = collect_rewards(job_dir, agent)
    return run


def collect_rewards(job_dir: Path, agent: str) -> dict[str, TrialReward]:
    rewards: dict[str, TrialReward] = {}
    for result_file in Path(job_dir).glob("*/result.json"):
        try:
            data = json.loads(result_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        task_path = ((data.get("config") or {}).get("task") or {}).get("path") or ""
        task_name = Path(task_path).name or data.get("task_name", "?")
        reward = None
        vr = data.get("verifier_result") or {}
        if isinstance(vr.get("rewards"), dict):
            reward = vr["rewards"].get("reward")
        exc = data.get("exception_info") or {}
        rewards[task_name] = TrialReward(
            task=task_name,
            agent=agent,
            reward=reward,
            exception=(exc.get("exception_type") or "") + (
                f": {exc.get('exception_message', '')[:200]}" if exc else ""
            ),
            trial_dir=str(result_file.parent),
        )
    return rewards


def task_meta(task_dir: Path) -> dict:
    try:
        cfg = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    meta = cfg.get("metadata", {})
    return {
        "title": (cfg.get("task") or {}).get("description", task_dir.name),
        "difficulty": meta.get("difficulty", ""),
        "base_commit": meta.get("base_commit", ""),
        "f2p": meta.get("fail_to_pass_count"),
        "p2p": meta.get("pass_to_pass_count"),
        "mutation_score": meta.get("mutation_score"),
    }


def build_evidence(tasks_root: str, runs: dict[str, AgentRun]) -> dict:
    rows = []
    for task_dir in find_task_dirs(tasks_root):
        name = task_dir.name
        meta = task_meta(task_dir)
        nop = runs.get("nop").rewards.get(name) if runs.get("nop") else None
        oracle = runs.get("oracle").rewards.get(name) if runs.get("oracle") else None
        nop_r = nop.reward if nop else None
        oracle_r = oracle.reward if oracle else None
        rows.append({
            "task": name,
            **meta,
            "nop_reward": nop_r,
            "oracle_reward": oracle_r,
            "nop_error": nop.exception if nop else "not run",
            "oracle_error": oracle.exception if oracle else "not run",
            "pass": nop_r == 0.0 and oracle_r == 1.0,
        })
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "harbor_commands": {
            agent: f"harbor run -p {tasks_root} -a {agent} -k 1 -o <out_dir> --no-delete -y"
            for agent in runs
        },
        "jobs": {a: {"job_dir": r.job_dir, "seconds": r.seconds} for a, r in runs.items()},
        "tasks": rows,
        "summary": {
            "tasks": len(rows),
            "passed": sum(1 for r in rows if r["pass"]),
        },
    }


def write_evidence(tasks_root: str, evidence: dict) -> tuple[Path, Path]:
    root = Path(tasks_root)
    json_path = root / "VALIDATION.json"
    md_path = root / "VALIDATION.md"
    json_path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")

    lines = [
        "# Harbor validation evidence",
        "",
        f"Generated: {evidence['generated_at']}",
        "",
        "| Task | Difficulty | FAIL_TO_PASS | PASS_TO_PASS | Mutation score | nop reward | oracle reward | Result |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in evidence["tasks"]:
        ms = r.get("mutation_score")
        lines.append(
            f"| `{r['task']}` | {r.get('difficulty', '')} | {r.get('f2p', '')} | {r.get('p2p', '')} | "
            f"{'' if ms is None else f'{ms:.0%}'} | {r['nop_reward']} | {r['oracle_reward']} | "
            f"{'PASS' if r['pass'] else 'FAIL'} |"
        )
    s = evidence["summary"]
    lines += [
        "",
        f"**{s['passed']}/{s['tasks']} tasks** meet the validation matrix "
        "(nop = 0.0, oracle = 1.0).",
        "",
        "Commands:",
        "",
    ]
    for cmd in evidence["harbor_commands"].values():
        lines.append(f"    {cmd}")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path
