"""Mutation testing: prove the feature tests catch broken implementations.

Each mutant flips one operator on one line the reference solution added
(``==`` -> ``!=``, ``and`` -> ``or``, ``True`` -> ``False``, dropped
``return``/``raise`` ...). A mutant is *killed* when the hidden feature tests
no longer all pass against it.
"""

from __future__ import annotations

import ast
import difflib
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from escapevelocity.patching import make_patch, read_repo_file

from .docker_validator import DockerValidator
from .harness import SOLVE_SH

_OPERATORS: list[tuple[str, str, str]] = [
    ("negate-condition", r"\bif (?!not\b)", "if not "),
    ("eq-to-ne", r"==", "!="),
    ("ne-to-eq", r"!=", "=="),
    ("lt-to-ge", r"(?<![<>=!])<(?![<=])", ">="),
    ("gt-to-le", r"(?<![<>=!-])>(?![>=])", "<="),
    ("le-to-gt", r"<=", ">"),
    ("ge-to-lt", r">=", "<"),
    ("and-to-or", r"\band\b", "or"),
    ("or-to-and", r"\bor\b", "and"),
    ("true-to-false", r"\bTrue\b", "False"),
    ("false-to-true", r"\bFalse\b", "True"),
    ("is-to-is-not", r"\bis (?!not\b)", "is not "),
    ("plus-to-minus", r"(?<=\w|\)) \+ (?=\w|\()", " - "),
    ("return-none", r"\breturn (?!None\b)(.+)$", "return None"),
    ("raise-to-pass", r"^(\s*)raise\b.*$", r"\1pass"),
]


@dataclass
class Mutant:
    path: str
    line_no: int
    operator: str
    before: str
    after: str
    files: dict[str, str]


def _added_lines(original: str | None, new: str) -> list[int]:
    new_lines = new.split("\n")
    if original is None:
        return list(range(len(new_lines)))
    sm = difflib.SequenceMatcher(a=original.split("\n"), b=new_lines, autojunk=False)
    added = []
    for tag, _, _, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "insert"):
            added.extend(range(j1, j2))
    return added


def _is_code_line(line: str) -> bool:
    s = line.strip()
    return bool(s) and not s.startswith(("#", '"""', "'''", "@")) and not s.startswith(("import ", "from "))


def _docstring_lines(source: str) -> set[int]:
    """0-based indexes of lines inside docstrings or other bare string statements.

    Mutating prose there cannot change behaviour, so such mutants always survive.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    lines: set[int] = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            lines.update(range(node.lineno - 1, (node.end_lineno or node.lineno)))
    return lines


def generate_mutants(
    repo_path: str,
    solution_files: dict[str, str],
    max_mutants: int = 6,
) -> list[Mutant]:
    candidates: list[list[Mutant]] = []
    for path, content in sorted(solution_files.items()):
        if not path.endswith(".py") or "/tests/" in f"/{path}" or Path(path).name.startswith("test_"):
            continue
        original = read_repo_file(repo_path, path)
        lines = content.split("\n")
        prose = _docstring_lines(content)
        for idx in _added_lines(original, content):
            line = lines[idx]
            if idx in prose or not _is_code_line(line):
                continue
            per_line: list[Mutant] = []
            for op_name, pattern, repl in _OPERATORS:
                mutated_line, n = re.subn(pattern, repl, line, count=1)
                if n == 0 or mutated_line == line:
                    continue
                mutated = lines[:idx] + [mutated_line] + lines[idx + 1:]
                text = "\n".join(mutated)
                try:
                    compile(text, path, "exec")
                except SyntaxError:
                    continue
                per_line.append(Mutant(
                    path=path, line_no=idx + 1, operator=op_name,
                    before=line.strip(), after=mutated_line.strip(),
                    files={**solution_files, path: text},
                ))
            if per_line:
                candidates.append(per_line)

    # Spread mutants across as many different lines as possible.
    picked: list[Mutant] = []
    if not candidates:
        return picked
    step = max(1, len(candidates) // max_mutants)
    for group in candidates[::step]:
        picked.append(group[0])
        if len(picked) >= max_mutants:
            return picked
    depth = 1
    while len(picked) < max_mutants and any(len(g) > depth for g in candidates):
        for group in candidates:
            if len(group) > depth:
                picked.append(group[depth])
                if len(picked) >= max_mutants:
                    break
        depth += 1
    return picked


def run_mutation_tests(
    validator: DockerValidator,
    repo_path: str,
    base_commit: str,
    tests_dir: Path,
    mutants: list[Mutant],
    workers: int = 4,
) -> dict:
    def _one(m: Mutant) -> dict:
        sol = Path(tempfile.mkdtemp(prefix="ev-mutant-"))
        try:
            (sol / "solve.sh").write_text(SOLVE_SH, encoding="utf-8", newline="\n")
            patch = make_patch(repo_path, base_commit, m.files)
            (sol / "patch.diff").write_text(patch, encoding="utf-8", newline="\n")
            run = validator.run(tests_dir, sol, mode="grade", scope="feature")
            killed = (not run.solve_ok) or run.reward is None or run.reward < 1.0
            return {
                "file": m.path, "line": m.line_no, "operator": m.operator,
                "before": m.before, "after": m.after,
                "reward": run.reward, "killed": killed,
            }
        finally:
            shutil.rmtree(sol, ignore_errors=True)

    if not mutants:
        return {"total": 0, "killed": 0, "score": None, "mutants": []}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(_one, mutants))
    killed = sum(1 for r in rows if r["killed"])
    return {
        "total": len(rows),
        "killed": killed,
        "score": round(killed / len(rows), 3),
        "mutants": rows,
    }
