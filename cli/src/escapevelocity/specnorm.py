"""Normalize LLM-produced task specifications.

Models sometimes return a list field as a JSON *string* (occasionally with
broken quoting), or leave it out. Everything downstream (prompts, the
instruction.md the evaluated agent reads) expects real lists, and must never
iterate a string character by character.
"""

from __future__ import annotations

import json
import re

LIST_FIELDS = (
    "requirements", "acceptance_criteria", "edge_cases", "constraints",
    "code_locations", "files_to_modify", "skills_tested", "hints",
)

_STR_TOKEN = r'"((?:[^"\\]|\\.)*)"'


def _unescape(s: str) -> str:
    try:
        return json.loads(f'"{s}"')
    except ValueError:
        return s.replace('\\"', '"').replace("\\n", "\n")


def _lenient_requirements(text: str) -> list[dict]:
    """Recover {"id", "description", "priority"} objects from damaged JSON text."""
    out = []
    for chunk in re.split(r'(?=\{\s*"id"\s*:)', text):
        desc = re.search(r'"description"\s*:\s*' + _STR_TOKEN, chunk, re.S)
        if not desc:
            continue
        rid = re.search(r'"id"\s*:\s*' + _STR_TOKEN, chunk)
        prio = re.search(r'"priority"\s*:\s*"(\w+)"', chunk)
        out.append({
            "id": _unescape(rid.group(1)) if rid else f"R{len(out) + 1}",
            "description": _unescape(desc.group(1)).strip(),
            "priority": prio.group(1).lower() if prio else "must",
        })
    return out


def _lenient_strings(text: str) -> list[str]:
    """Recover a list of strings from damaged JSON text or a bulleted block."""
    if text.lstrip().startswith("["):
        items = [_unescape(m).strip() for m in re.findall(_STR_TOKEN, text, re.S)]
        items = [i for i in items if len(i) > 1]
        if items:
            return items
    lines = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", ln).strip() for ln in text.splitlines()]
    return [ln for ln in lines if ln]


def as_list(value, field: str = "") -> list:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        items = value
    elif isinstance(value, str):
        text = value.strip()
        items = None
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                items = parsed if isinstance(parsed, list) else [parsed]
            except ValueError:
                items = None
        if items is None:
            items = (_lenient_requirements(text) if field == "requirements" else []) or _lenient_strings(text)
    else:
        items = [value]

    if field == "requirements":
        out = []
        for i, r in enumerate(items, 1):
            if isinstance(r, dict):
                out.append({"id": r.get("id") or f"R{i}", "description": str(r.get("description", "")).strip(),
                            "priority": str(r.get("priority") or "must").lower()})
            elif isinstance(r, str) and r.strip():
                rec = _lenient_requirements(r) if r.lstrip().startswith("{") else []
                out.extend(rec or [{"id": f"R{i}", "description": r.strip(), "priority": "must"}])
        return [r for r in out if r["description"]]
    return [x.strip() if isinstance(x, str) else json.dumps(x) for x in items if x not in (None, "")]


_STRING_FIELDS = ("summary", "public_interface", "novelty_note", "title")
_FOLDED_KEY = re.compile(r'"(' + "|".join(LIST_FIELDS + _STRING_FIELDS + ("estimated_loc", "already_exists"))
                         + r')"\s*:')


def _unfold(spec: dict) -> None:
    """A model sometimes writes the remaining fields *inside* one string field
    ('[...], "edge_cases": [...], "public_interface": "..."'). Split them back out."""
    for field in LIST_FIELDS:
        text = spec.get(field)
        if not isinstance(text, str):
            continue
        marks = [m for m in _FOLDED_KEY.finditer(text) if m.group(1) != field]
        if not marks:
            continue
        spec[field] = text[:marks[0].start()].rstrip().rstrip(",")
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            seg = text[m.end():end].strip().rstrip(",").strip()
            if i + 1 == len(marks):
                seg = seg.rstrip("}").strip()
            key = m.group(1)
            if spec.get(key) not in (None, "", []):
                continue
            if key in _STRING_FIELDS:
                tok = re.match(_STR_TOKEN, seg, re.S)
                spec[key] = _unescape(tok.group(1)) if tok else seg.strip('"')
            elif key == "estimated_loc":
                num = re.match(r"\d+", seg)
                spec[key] = int(num.group(0)) if num else spec.get(key)
            elif key == "already_exists":
                spec[key] = seg.lower().startswith("true")
            else:
                spec[key] = seg


def _meaningful(item) -> bool:
    return not isinstance(item, str) or len(re.findall(r"[A-Za-z0-9]", item)) >= 3


def normalize_spec(spec: dict) -> dict:
    """Coerce list fields in place and return the spec."""
    _unfold(spec)
    for field in LIST_FIELDS:
        if field in spec or field in ("requirements", "acceptance_criteria", "edge_cases", "constraints"):
            spec[field] = [x for x in as_list(spec.get(field), field) if _meaningful(x)]
    for field in ("summary", "public_interface", "title", "novelty_note"):
        value = spec.get(field)
        if isinstance(value, str):
            spec[field] = value.strip().strip('"').strip() if field == "public_interface" else value.strip()
    return spec
