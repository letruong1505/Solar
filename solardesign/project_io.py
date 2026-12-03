from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path

from .models import ArrayPlane, Cabling, Layout, Project, Site, SystemSpec


def _build(cls, data: dict, section: str):
    unknown = set(data) - {f.name for f in fields(cls)}
    if unknown:
        raise ValueError(f"Khoá không hợp lệ trong '{section}': {sorted(unknown)}")
    return cls(**data)


def load_project(path) -> Project:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if "target_kwp" not in d.get("system", {}):
        raise ValueError("Project cần 'system.target_kwp'")
    return Project(
        name=d.get("name", "Solar project"),
        site=_build(Site, d.get("site", {}), "site"),
        system=_build(SystemSpec, d["system"], "system"),
        layout=_build(Layout, d.get("layout", {}), "layout"),
        array=_build(ArrayPlane, d.get("array", {}), "array"),
        cabling=_build(Cabling, d.get("cabling", {}), "cabling"),
    )
