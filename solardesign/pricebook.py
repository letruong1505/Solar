"""Bảng giá công ty (JSON) → dòng báo giá theo phương án có / không pin lưu trữ."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

DATA = Path(__file__).parent / "data"
DEFAULT_PRICEBOOK = DATA / "pricebook_namlinh.json"
STATES = ("storage", "no_storage")


@dataclass
class QLine:
    group: str
    item: str
    spec: str
    unit: str
    qty: float
    price: float
    verified: bool = True

    @property
    def total(self) -> float:
        return self.qty * self.price


@dataclass
class Quote:
    state: str
    groups: list  # [(id, title, [QLine])]
    n_modules: int
    kwp: float

    @property
    def total(self) -> float:
        return sum(l.total for _, _, ls in self.groups for l in ls)

    def group_total(self, gid: str) -> float:
        return sum(l.total for g, _, ls in self.groups if g == gid for l in ls)

    @property
    def unverified(self) -> list:
        return [l for _, _, ls in self.groups for l in ls if not l.verified]


def load_pricebook(path=None) -> dict:
    return json.loads(Path(path or DEFAULT_PRICEBOOK).read_text(encoding="utf-8"))


def _qty(rule: dict, n_modules: int) -> float:
    r, v = rule["rule"], rule["value"]
    if r == "fixed":
        return v
    if r == "per_panel":
        return v * n_modules
    if r == "per_panel_div":  # 1 bộ cho mỗi v tấm, làm tròn lên
        return math.ceil(n_modules / v)
    raise ValueError(f"Quy tắc số lượng không hợp lệ: {r}")


def build_quote(pb: dict, state: str, n_modules: int, kwp: float) -> Quote:
    if state not in STATES:
        raise ValueError(f"state phải là một trong {STATES}")
    groups = []
    for g in pb["groups"]:
        ls = [QLine(g["id"], l["item"], l.get("spec", ""), l["unit"], _qty(l["qty"], n_modules),
                    l["price"], l.get("verified", True))
              for l in g["lines"] if l["when"] in ("always", state)]
        if ls:
            groups.append((g["id"], g["title"], ls))
    return Quote(state, groups, n_modules, kwp)
