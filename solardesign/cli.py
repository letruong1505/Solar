from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .bom import build_bom
from .catalog import Catalog
from .export import EXPORTERS
from .project_io import load_project
from .sizing import DesignError, auto_design

TEMPLATE = {
    "name": "Dự án mẫu",
    "site": {"name": "", "tmin_c": 18, "tmax_c": 37, "psh": 4.5},
    "system": {"target_kwp": 10, "phases": 1, "module_id": None, "inverter_id": None},
    "layout": {"roof_type": "metal_sheet", "orientation": "portrait", "modules_per_row": 10},
    "cabling": {"dc_length_m": 30, "ac_length_m": 20, "earth_length_m": 20},
}


def cmd_design(a) -> int:
    cat = Catalog.load(a.catalog)
    project = load_project(a.project)
    try:
        design = auto_design(project, cat)
        bom = build_bom(design, project, cat)
    except (DesignError, ValueError, KeyError) as e:
        print(f"Lỗi thiết kế: {e}", file=sys.stderr)
        return 2
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(a.project).stem
    for fmt in a.format:
        print(f"✔ {EXPORTERS[fmt](bom, out / f'{stem}_bom.{fmt}')}")
    s = bom.summary
    print(f"\n{s['project']}: {s['dc_kwp']} kWp | {s['inverter']} | "
          f"{s['strings']}×{s['modules_per_string']} tấm | DC/AC {s['dc_ac_ratio']} | "
          f"~{s['annual_yield_kwh']:,} kWh/năm")
    for w in bom.warnings:
        print(f"⚠ {w}")
    return 0


def cmd_catalog(a) -> int:
    cat = Catalog.load(a.catalog)
    print("Tấm pin:")
    for m in cat.modules.values():
        print(f"  {m.id:12} {m.label}")
    print("Inverter:")
    for i in cat.inverters.values():
        print(f"  {i.id:12} {i.label} ({i.phases}P)")
    return 0


def cmd_init(a) -> int:
    print(json.dumps(TEMPLATE, ensure_ascii=False, indent=2))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="solardesign", description="Thiết kế PV on-grid & xuất BOM")
    p.add_argument("--catalog", help="catalog.json riêng (mặc định: catalog mẫu)")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("design", help="thiết kế từ file project và xuất BOM")
    d.add_argument("project")
    d.add_argument("-o", "--out", default="out")
    d.add_argument("-f", "--format", nargs="+", choices=sorted(EXPORTERS), default=["xlsx", "csv"])
    d.set_defaults(fn=cmd_design)
    sub.add_parser("catalog", help="liệt kê catalog").set_defaults(fn=cmd_catalog)
    sub.add_parser("init", help="in project JSON mẫu").set_defaults(fn=cmd_init)
    a = p.parse_args(argv)
    return a.fn(a)
