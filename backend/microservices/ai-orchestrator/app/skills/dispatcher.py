from __future__ import annotations

import importlib.util
import inspect
import re
import sys
from pathlib import Path
from types import ModuleType

from .base import Skill

_MODULE_CACHE: dict[str, ModuleType] = {}
_SKILL_CACHE: dict[tuple[str, int | None], Skill] = {}
_FALLBACK_SKILL = "chatting-skill"


def _package_name(skill_name: str) -> str:
    normalized = re.sub(r"[^0-9a-zA-Z_]", "_", skill_name)
    return f"conversation_skillpkg_{normalized}"


def _load_module_from_path(
    *,
    module_name: str,
    path: Path,
    submodule_search_locations: list[str] | None = None,
) -> ModuleType:
    cache_key = str(path.resolve())
    if cache_key in _MODULE_CACHE:
        return _MODULE_CACHE[cache_key]

    spec = importlib.util.spec_from_file_location(
        module_name,
        path,
        submodule_search_locations=submodule_search_locations,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load skill runtime: {path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    _MODULE_CACHE[cache_key] = module
    return module


def _load_skill_runtime(skill_name: str) -> ModuleType:
    skill_root = Path(__file__).resolve().parent / skill_name
    runtime_path = skill_root / "runtime.py"
    if not runtime_path.is_file():
        raise FileNotFoundError(f"Skill runtime not found: {runtime_path}")

    package_name = _package_name(skill_name)
    if package_name not in sys.modules:
        pkg = ModuleType(package_name)
        pkg.__path__ = [str(skill_root)]  # type: ignore[attr-defined]
        sys.modules[package_name] = pkg

    return _load_module_from_path(
        module_name=f"{package_name}.runtime",
        path=runtime_path,
        submodule_search_locations=[str(skill_root)],
    )


def _create_skill(skill_name: str, *, llm_client=None) -> Skill:
    module = _load_skill_runtime(skill_name)
    skill = None
    factory = getattr(module, "create_skill", None)
    if callable(factory):
        signature = inspect.signature(factory)
        if "llm_client" in signature.parameters:
            skill = factory(llm_client=llm_client)
        else:
            skill = factory()
    if skill is None:
        skill = getattr(module, "SKILL", None)
    if skill is None or not callable(getattr(skill, "stream", None)):
        raise RuntimeError(f"{skill_name}: runtime.py must expose a stream-capable skill")
    return skill


def get(name: str, *, llm_client=None) -> Skill:
    skill_name = name if name else _FALLBACK_SKILL
    cache_key = (skill_name, id(llm_client) if llm_client is not None else None)
    try:
        if cache_key not in _SKILL_CACHE:
            _SKILL_CACHE[cache_key] = _create_skill(skill_name, llm_client=llm_client)
        return _SKILL_CACHE[cache_key]
    except Exception:
        if skill_name == _FALLBACK_SKILL:
            raise
        fallback_key = (_FALLBACK_SKILL, id(llm_client) if llm_client is not None else None)
        if fallback_key not in _SKILL_CACHE:
            _SKILL_CACHE[fallback_key] = _create_skill(_FALLBACK_SKILL, llm_client=llm_client)
        return _SKILL_CACHE[fallback_key]
