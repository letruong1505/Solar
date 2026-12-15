"""Báo giá THIẾT BỊ từ danh mục (giá nhập tay / import) × số lượng do phân tích thiết kế xác định. Chưa gồm vật tư phụ."""
from __future__ import annotations

import copy
import math

from .pricebook import QLine, Quote

NOTES = ["Báo giá chỉ gồm THIẾT BỊ; CHƯA gồm vật tư phụ (khung giàn, cáp, tủ điện, tiếp địa, nhân công, vận chuyển...).",
         "Giá thiết bị theo bảng giá đã nhập; báo giá sơ bộ, cần khảo sát thực tế để chốt vật tư phụ.",
         "Dòng đánh dấu (*) là thiết bị chưa nhập giá."]


def equipment_pricebook(pb: dict) -> dict:
    p = copy.deepcopy(pb)
    p["title"] = "BẢNG BÁO GIÁ THIẾT BỊ"
    p["price_label"] = "Giá thiết bị"
    p["terms"]["notes"] = NOTES
    return p


def equipment_quote(project, cat, design, state: str) -> Quote:
    spec = project.variants.get(state) or project.system.__dict__
    get = spec.get if isinstance(spec, dict) else (lambda k, d=None: getattr(spec, k, d))
    m, inv = design.module, design.inverter
    main, other = [], []

    def line(lst, grp, item, spec_txt, unit, qty, price):
        lst.append(QLine(grp, item, spec_txt, unit, qty, price or 0.0, price is not None))

    line(main, "I", m.label, f"Voc {m.voc} V · Isc {m.isc} A · {m.length_mm:g}×{m.width_mm:g} mm", "tấm", design.n_modules, m.price)
    line(main, "I", inv.label, f"{inv.phases} pha · {inv.mppt_count} MPPT" + (" · hybrid" if inv.hybrid else " · hoà lưới"), "bộ", design.n_inverters, inv.price)
    bid = get("battery_id")
    if state == "storage" and cat.batteries:
        b = cat.battery(bid)
        qty = int(get("battery_qty", 1) or 1)
        line(main, "I", b.label, f"{b.voltage_v:g} V · {b.modules} module", "bộ", qty, b.price)
    for eq in get("other_equipment") or []:
        o = cat.others.get(eq["id"])
        if o is None:
            raise KeyError(f"Thiết bị khác '{eq['id']}' không có trong danh mục")
        line(other, "II", o["name"], o.get("spec", ""), o.get("unit", "bộ"), eq["qty"], o.get("price"))
    groups = [("I", "THIẾT BỊ CHÍNH", main)] + ([("II", "THIẾT BỊ KHÁC", other)] if other else [])
    return Quote(state, groups, design.n_modules, round(design.n_modules * m.pmax_w / 1000, 2))
