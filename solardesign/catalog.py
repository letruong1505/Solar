from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .models import Battery, Inverter, PVModule

DEFAULT_CATALOG = Path(__file__).parent / "data" / "catalog.json"


@dataclass
class Catalog:
    currency: str = "USD"
    modules: dict[str, PVModule] = field(default_factory=dict)
    inverters: dict[str, Inverter] = field(default_factory=dict)
    batteries: dict[str, Battery] = field(default_factory=dict)
    bos: dict[str, dict] = field(default_factory=dict)  # ghi đè mô tả/giá cho vật tư phụ
    others: dict[str, dict] = field(default_factory=dict)  # thiết bị khác: {id: {name, spec, unit, price}}

    @classmethod
    def load(cls, path: Optional[str | Path] = None) -> "Catalog":
        data = json.loads(Path(path or DEFAULT_CATALOG).read_text(encoding="utf-8"))
        return cls(
            currency=data.get("currency", "USD"),
            modules={m["id"]: PVModule(**m) for m in data.get("modules", [])},
            inverters={i["id"]: Inverter(**i) for i in data.get("inverters", [])},
            batteries={b["id"]: Battery(**b) for b in data.get("batteries", [])},
            bos=data.get("bos", {}),
            others={o["id"]: o for o in data.get("others", [])},
        )

    def module(self, module_id: Optional[str]) -> PVModule:
        if module_id is None:
            return next(iter(self.modules.values()))
        try:
            return self.modules[module_id]
        except KeyError:
            raise KeyError(f"Không có tấm pin '{module_id}' trong catalog") from None

    def battery(self, battery_id: Optional[str]) -> Battery:
        if not self.batteries:
            raise KeyError("Catalog chưa có pin lưu trữ")
        if battery_id is None:
            return next(iter(self.batteries.values()))
        try:
            return self.batteries[battery_id]
        except KeyError:
            raise KeyError(f"Không có pin '{battery_id}' trong catalog") from None

    def inverter(self, inverter_id: str) -> Inverter:
        try:
            return self.inverters[inverter_id]
        except KeyError:
            raise KeyError(f"Không có inverter '{inverter_id}' trong catalog") from None
