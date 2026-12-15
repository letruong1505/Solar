from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .bom import build_bom
from .catalog import Catalog
from .export import EXPORTERS
from . import solar
from .report import build_report, html_to_pdf
from .climate import ClimateError, fetch_climate, resolve_site
from .project_io import load_project
from .sizing import DesignError, auto_design

TEMPLATE = {
    "name": "Dự án mẫu",
    "site": {"name": "", "lat": 10.78, "lon": 106.70},
    "system": {"target_kwp": 10, "phases": 1, "module_id": None, "inverter_id": None},
    "layout": {"roof_type": "metal_sheet", "orientation": "portrait", "modules_per_row": 10},
    "array": {"tilt_deg": None, "azimuth_deg": None},
    "cabling": {"dc_length_m": 30, "ac_length_m": 20, "earth_length_m": 20},
}


def cmd_design(a) -> int:
    cat = Catalog.load(a.catalog)
    project = load_project(a.project)
    try:
        project.site = resolve_site(project.site, use_cache=not a.refresh)
        if project.site.climate_note:
            print(f"ℹ {project.site.climate_note}")
        design = auto_design(project, cat)
        bom = build_bom(design, project, cat)
    except (DesignError, ClimateError, ValueError, KeyError) as e:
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


def cmd_report(a) -> int:
    cat = Catalog.load(a.catalog)
    project = load_project(a.project)
    try:
        project.site = resolve_site(project.site, use_cache=not a.refresh)
        design = auto_design(project, cat)
        bom = build_bom(design, project, cat)
    except (DesignError, ClimateError, ValueError, KeyError) as e:
        print(f"Lỗi thiết kế: {e}", file=sys.stderr)
        return 2
    rep = solar.analyze(project.site, project.array)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = Path(a.project).stem
    html_path = out / f"{stem}_report.html"
    html_path.write_text(build_report(project, design, bom, rep), encoding="utf-8")
    print(f"✔ {html_path}")
    if not a.no_pdf:
        try:
            print(f"✔ {html_to_pdf(html_path, out / f'{stem}_report.pdf')}")
        except RuntimeError as e:
            print(f"⚠ {e}", file=sys.stderr)
            return 3
    return 0


def cmd_package(a) -> int:
    from .package import build_package
    cat = Catalog.load(a.catalog)
    project = load_project(a.project)
    try:
        res = build_package(project, a.out, cat, pdf=not a.no_pdf)
    except (DesignError, ClimateError, ValueError, KeyError) as e:
        print(f"Lỗi: {e}", file=sys.stderr)
        return 2
    for name, path in res["files"].items():
        print(f"✔ {path}")
    for w in res["warnings"]:
        print(f"⚠ {w}", file=sys.stderr)
    return 0


def cmd_climate(a) -> int:
    try:
        c = fetch_climate(a.lat, a.lon, use_cache=not a.refresh)
    except ClimateError as e:
        print(f"Lỗi: {e}", file=sys.stderr)
        return 2
    print(c.note)
    names = ["T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8", "T9", "T10", "T11", "T12"]
    print("PSH theo tháng (kWh/m²/ngày, mặt ngang): " + "  ".join(f"{n}:{v:.2f}" for n, v in zip(names, c.psh_monthly)))
    print(f"Dùng để thiết kế: PSH {c.psh_annual:.2f} | Tmin {c.tmin_design}°C | Tmax {c.tmax_design}°C")
    return 0


def cmd_sun(a) -> int:
    project = load_project(a.project)
    rep = solar.analyze(project.site, project.array)
    if rep is None:
        print("Project chưa có site.lat / site.lon.", file=sys.stderr)
        return 2
    print(f"Vị trí {rep.lat:.4f}°, {rep.lon:.4f}° (UTC+{rep.tz:g})")
    print(f"Mặt pin: nghiêng {rep.tilt:.0f}°{' (tự chọn)' if rep.tilt_auto else ''}, "
          f"hướng {rep.azimuth:.0f}°{' (hướng xích đạo)' if rep.azimuth_auto else ''}")
    print(f"Hệ số hướng/góc nghiêng {rep.factor:.3f} | tối ưu: nghiêng {rep.optimal_tilt}° → "
          f"{rep.optimal_factor:.3f} | mất {rep.loss_vs_optimal_pct}% so với tối ưu")
    for w in rep.warnings:
        print(f"⚠ {w}")
    print()
    for day in (rep.summer, rep.equinox, rep.winter):
        print(f"{day.label}: chính ngọ cao {day.noon_elevation:.1f}°, mọc {solar.fmt_hour(day.sunrise_solar)} "
              f"(hướng {day.sunrise_azimuth:.0f}°), lặn {solar.fmt_hour(day.sunset_solar)}, "
              f"dài {day.day_length_h:.2f}h, chính ngọ đồng hồ {solar.fmt_hour(day.noon_clock)}")
    print("\nVị trí mặt trời theo giờ mặt trời (độ cao°/phương vị°):")
    days = [(d.label.split(" ")[0] + " " + d.label.split(" ")[1], d.day_of_year) for d in (rep.summer, rep.equinox, rep.winter)]
    print("  Giờ   " + "".join(f"{l:>22}" for l, _ in days))
    for h in range(6, 19):
        cells = []
        for _, n in days:
            e, az = solar.sun_position(rep.lat, n, h)
            cells.append(f"{e:6.1f}°/{az:5.0f}°" if e > 0 else "–")
        print(f"  {h:02d}:00 " + "".join(f"{c:>22}" for c in cells))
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
    d.add_argument("--refresh", action="store_true", help="bỏ cache, tải lại dữ liệu khí hậu")
    rp = sub.add_parser("report", help="báo cáo kỹ thuật (HTML + PDF)")
    rp.add_argument("project")
    rp.add_argument("-o", "--out", default="out")
    rp.add_argument("--no-pdf", action="store_true", help="chỉ xuất HTML")
    rp.add_argument("--refresh", action="store_true")
    rp.set_defaults(fn=cmd_report)
    pk = sub.add_parser("package", help="bộ hồ sơ khách hàng: hồ sơ KT (PDF) + 2 mô phỏng 3D + báo giá")
    pk.add_argument("project")
    pk.add_argument("-o", "--out", default="out/package")
    pk.add_argument("--no-pdf", action="store_true")
    pk.set_defaults(fn=cmd_package)
    cl = sub.add_parser("climate", help="tra PSH & nhiệt độ cực trị theo toạ độ (NASA POWER)")
    cl.add_argument("lat", type=float)
    cl.add_argument("lon", type=float)
    cl.add_argument("--refresh", action="store_true")
    cl.set_defaults(fn=cmd_climate)
    su = sub.add_parser("sun", help="góc mặt trời & hướng/góc nghiêng của project")
    su.add_argument("project")
    su.set_defaults(fn=cmd_sun)
    sub.add_parser("init", help="in project JSON mẫu").set_defaults(fn=cmd_init)
    a = p.parse_args(argv)
    return a.fn(a)
