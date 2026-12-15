from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path

from .models import (ArrayPlane, Building, Cabling, Customer, Economics,
                     EquipmentRoom, Layout, Project, Site, SystemSpec)


def _build(cls, data: dict, section: str):
    unknown = set(data) - {f.name for f in fields(cls)}
    if unknown:
        raise ValueError(f"Khoá không hợp lệ trong '{section}': {sorted(unknown)}")
    return cls(**data)


def load_project(path) -> Project:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if "target_kwp" not in d.get("system", {}):
        raise ValueError("Project cần 'system.target_kwp'")
    variants = d.get("variants", {})
    bad = set(variants) - {"storage", "no_storage"}
    if bad:
        raise ValueError(f"'variants' chỉ nhận storage / no_storage, thừa: {sorted(bad)}")
    for k, v in variants.items():
        if "target_kwp" not in v:
            raise ValueError(f"variants.{k} cần 'target_kwp'")
        _build(SystemSpec, v, f"variants.{k}")  # kiểm tra khoá
    return Project(
        name=d.get("name", "Solar project"),
        site=_build(Site, d.get("site", {}), "site"),
        system=_build(SystemSpec, d["system"], "system"),
        layout=_build(Layout, d.get("layout", {}), "layout"),
        array=_build(ArrayPlane, d.get("array", {}), "array"),
        cabling=_build(Cabling, d.get("cabling", {}), "cabling"),
        customer=_build(Customer, d.get("customer", {}), "customer"),
        building=_build(Building, d["building"], "building") if "building" in d else None,
        room=_build(EquipmentRoom, d["room"], "room") if "room" in d else None,
        economics=_build(Economics, d.get("economics", {}), "economics"),
        variants=variants,
        meta=d.get("meta", {}),
        dossier=d.get("dossier", {}),
    )


def variant_project(p: Project, key: str) -> Project:
    """Project với hệ thống của phương án 'storage' / 'no_storage' (nếu không khai báo variants thì dùng system gốc)."""
    import copy
    q = copy.deepcopy(p)
    if key in p.variants:
        q.system = _build(SystemSpec, p.variants[key], f"variants.{key}")
    elif key == "no_storage":
        q.system.storage_kwh = 0.0
    return q
