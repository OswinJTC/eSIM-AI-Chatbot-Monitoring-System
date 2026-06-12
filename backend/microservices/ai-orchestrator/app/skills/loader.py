"""Load conversation skill metadata from this service's SKILL.md files.

Skills live inside ai-orchestrator:

    app/skills/
      db-skill/
        SKILL.md

SKILL.md frontmatter looks like:

    ---
    name: rag-skill
    description: Answer general FAQ about eSIM service using docs.
    routing: true
    ---
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class SkillMeta:
    name: str
    description: str
    instructions: str = ""
    routing_enabled: bool = True


_FRONT_RE = re.compile(r"^---\n(.*?)\n---", re.DOTALL)


def _skills_dir() -> Path:
    return Path(__file__).resolve().parent


def _parse(path: str) -> SkillMeta:
    with open(path) as f:
        text = f.read()
    m = _FRONT_RE.search(text)
    if not m:
        raise ValueError(f"{path}: missing frontmatter")
    meta = yaml.safe_load(m.group(1))
    instructions = text[m.end() :].strip()
    return SkillMeta(
        name=meta["name"],
        description=meta["description"],
        instructions=instructions,
        routing_enabled=bool(meta.get("routing", True)),
    )


def _skill_files() -> list[str]:
    paths: list[str] = []
    seen: set[str] = set()
    candidates: list[str] = []
    skills_dir = _skills_dir()
    for fname in sorted(os.listdir(skills_dir)):
        full = os.path.join(skills_dir, fname)
        if os.path.isfile(full) and fname.endswith(".md"):
            candidates.append(full)
        if os.path.isdir(full):
            for skill_name in ("SKILL.md", "skill.md"):
                nested = os.path.join(full, skill_name)
                if os.path.isfile(nested):
                    candidates.append(nested)
                    break

    for path in candidates:
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        paths.append(path)
    return paths


def load_all(*, include_disabled: bool = False) -> list[SkillMeta]:
    out: list[SkillMeta] = []
    if not os.path.isdir(_skills_dir()):
        return out
    for path in _skill_files():
        meta = _parse(path)
        if meta.routing_enabled or include_disabled:
            out.append(meta)
    return out


def load_one(name: str) -> SkillMeta | None:
    for meta in load_all(include_disabled=True):
        if meta.name == name:
            return meta
    return None
