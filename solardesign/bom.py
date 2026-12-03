"""Sinh BOM từ kết quả thiết kế."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from .catalog import Catalog
from . import solar
from .models import BomLine, Project
from .sizing import (AC_AMPACITY, BREAKER_RATINGS, CELL_TEMP_RISE_C, DC_AMPACITY, FUSE_RATINGS,
                     RHO_CU_70C, SPD_UCPV, Design, next_rating, pick_cable)

RAIL_LEN_M = 4.2
MODULE_GAP_M = 0.02
RAIL_OVERHANG_M = 0.10
DEFAULT_SPAN_M = {"tile": 1.2, "metal_sheet": 1.0, "flat": 1.5}
ROOF_TYPES = tuple(DEFAULT_SPAN_M)


@dataclass
class BomResult:
    lines: list[BomLine]
    summary: dict
    assumptions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    currency: str = "USD"
    details: dict = field(default_factory=dict)  # số liệu kiểm tra cho báo cáo kỹ thuật

    @property
    def total(self) -> Optional[float]:
        priced = [l.total for l in self.lines if l.total is not None]
        return round(sum(priced), 2) if priced else None

    @property
    def unpriced_count(self) -> int:
        return sum(1 for l in self.lines if l.unit_price is None)


def build_bom(design: Design, project: Project, cat: Catalog) -> BomResult:
    lines: list[BomLine] = []
    assumptions: list[str] = []
    d, m, inv = design, design.module, design.inverter
    cab = project.cabling

    def add(category, key, item, desc, qty, unit, price=None, notes=""):
        ov = cat.bos.get(key, {})
        lines.append(BomLine(category, ov.get("item", item), ov.get("description", desc),
                             qty, ov.get("unit", unit), ov.get("price", price), ov.get("notes", notes)))

    # --- Thiết bị chính ---
    add("1. Thiết bị chính", f"module:{m.id}", "Tấm pin PV", m.label, d.n_modules, "tấm", m.price,
        f"{d.n_strings} string × {d.modules_per_string} tấm")
    add("1. Thiết bị chính", f"inverter:{inv.id}", "Inverter hoà lưới", inv.label, d.n_inverters,
        "bộ", inv.price, f"{inv.phases} pha, {inv.mppt_count} MPPT")

    # --- Cáp DC ---
    dc_drop = lambda size: 100 * 2 * cab.dc_length_m * m.imp * RHO_CU_70C / (size * d.string_vmp_stc)
    dc_size, dc_pct = pick_cable(DC_AMPACITY, 1.25 * m.isc, dc_drop, cab.max_dc_drop_pct)
    if dc_pct > cab.max_dc_drop_pct:
        d.warnings.append(f"Sụt áp DC {dc_pct:.2f}% > {cab.max_dc_drop_pct}% ngay cả với {dc_size}mm².")
    dc_len = d.n_strings * cab.dc_length_m
    c2 = "2. Cáp & đầu nối DC"
    add(c2, f"dc_cable_red_{dc_size}", "Cáp DC solar (đỏ, +)",
        f"PV1-F 1×{dc_size}mm² 1.5kV DC, chống UV", dc_len, "m", notes=f"sụt áp ~{dc_pct:.2f}%")
    add(c2, f"dc_cable_black_{dc_size}", "Cáp DC solar (đen, −)",
        f"PV1-F 1×{dc_size}mm² 1.5kV DC, chống UV", dc_len, "m")
    add(c2, "mc4", "Đầu nối MC4 (cặp đực/cái)",
        f"MC4 tương thích cáp {dc_size}mm², 1500V DC", 2 * d.n_strings, "cặp",
        notes="2 cặp/string: đầu mảng + đầu inverter")
    add(c2, "mc4_tool", "Dụng cụ bấm MC4", "Kìm bấm + cờ lê MC4", 1, "bộ")

    # --- Bảo vệ DC ---
    c3 = "3. Bảo vệ DC"
    ucpv = next_rating(1.2 * d.string_voc_cold, SPD_UCPV)
    n_mppt_used = sum(1 for mp in d.strings_per_mppt for s in mp if s > 0)
    add(c3, "dc_spd", "Chống sét lan truyền DC (SPD Type II)",
        f"SPD DC Type II, Ucpv ≥ {ucpv}V, 2P", n_mppt_used, "bộ", notes="1 bộ / MPPT đang dùng")
    if not inv.has_dc_switch:
        add(c3, "dc_isolator", "Cầu dao cách ly DC",
            f"DC isolator ≥ {ucpv}V, ≥ {next_rating(1.25 * m.isc * 2, BREAKER_RATINGS)}A",
            n_mppt_used, "bộ", notes="Inverter không có công tắc DC tích hợp")
    if max(s for mp in d.strings_per_mppt for s in mp) >= 3:
        fuse = next_rating(1.5 * m.isc, FUSE_RATINGS)
        add(c3, f"dc_fuse_{fuse}", "Cầu chì string DC (gPV)",
            f"Cầu chì gPV 10×38 {fuse}A ≥ {ucpv}V DC kèm đế", 2 * d.n_strings, "cái",
            notes="≥3 string song song/MPPT: cần bảo vệ dòng ngược (kiểm tra series-fuse của tấm pin)")
    else:
        assumptions.append("Không cần cầu chì string vì ≤2 string song song trên mỗi MPPT.")

    # --- AC ---
    c4 = "4. AC & bảo vệ AC"
    i_ac = inv.ac_current_a
    cores = 5 if inv.phases == 3 else 3
    k = math.sqrt(3) if inv.phases == 3 else 2
    ac_drop = lambda s: 100 * k * cab.ac_length_m * i_ac * RHO_CU_70C / (s * inv.ac_voltage_v)
    ac_size, ac_pct = pick_cable(AC_AMPACITY, 1.25 * i_ac, ac_drop, cab.max_ac_drop_pct)
    if ac_pct > cab.max_ac_drop_pct:
        d.warnings.append(f"Sụt áp AC {ac_pct:.2f}% > {cab.max_ac_drop_pct}% ngay cả với {ac_size}mm².")
    add(c4, f"ac_cable_{cores}x{ac_size}", "Cáp AC", f"Cu/XLPE/PVC {cores}C×{ac_size}mm²",
        d.n_inverters * cab.ac_length_m, "m", notes=f"I = {i_ac:.1f}A/inverter, sụt áp ~{ac_pct:.2f}%")
    brk = next_rating(1.25 * i_ac, BREAKER_RATINGS)
    poles = "4P" if inv.phases == 3 else "2P"
    add(c4, f"ac_breaker_{poles}_{brk}", "MCB/MCCB AC cho inverter",
        f"{poles} {brk}A, đường cong C", d.n_inverters, "cái")
    if d.n_inverters > 1:
        total_i = d.n_inverters * i_ac
        main = next_rating(1.25 * total_i, BREAKER_RATINGS)
        add(c4, f"ac_main_{poles}_{main}", "MCCB tổng AC", f"{poles} {main}A", 1, "cái",
            notes=f"Tổng dòng AC {total_i:.1f}A")
    if project.system.include_rcd:
        add(c4, "rcd", "Chống dòng rò (RCD)",
            f"RCD {poles} {max(brk, 25)}A 30mA — Type A (Type B nếu nhà sản xuất inverter yêu cầu)",
            d.n_inverters, "cái")
    add(c4, "ac_spd", "Chống sét lan truyền AC (SPD Type II)", f"SPD AC Type II {poles}, Uc ≥ 275/440V", 1, "bộ")
    add(c4, "ac_db", "Tủ điện AC", "Vỏ tủ IP65 kèm thanh cái/ray DIN", 1, "cái")

    # --- Giá đỡ ---
    _mounting(add, d, project, assumptions)

    # --- Nối đất & phụ kiện ---
    c6 = "6. Nối đất & phụ kiện"
    add(c6, "earth_cable", "Cáp nối đất", "Cu 1×16mm² vàng-xanh", cab.earth_length_m, "m")
    add(c6, "earth_rod", "Cọc tiếp địa", "Cọc thép mạ đồng Φ16 L=2.4m kèm kẹp", 1, "bộ",
        notes="Đo điện trở nối đất & kiểm tra theo quy chuẩn địa phương")
    add(c6, "conduit", "Ống luồn/máng cáp", "Ống HDPE/PVC chống UV hoặc máng cáp",
        math.ceil(cab.dc_length_m + cab.ac_length_m), "m")
    add(c6, "ties", "Phụ kiện đi dây", "Dây rút chống UV, ống co nhiệt, đầu cos", 1, "lô")
    add(c6, "labels", "Nhãn cảnh báo", "Nhãn cảnh báo DC/AC, sơ đồ một sợi", 1, "bộ")

    assumptions += [
        f"Nhiệt độ pin = Tmôi trường + {CELL_TEMP_RISE_C:g}°C; Voc/Vmp hiệu chỉnh bằng hệ số nhiệt Voc.",
        "Sụt áp tính cho đồng ở 70°C; dòng cho phép của cáp là giá trị tham khảo, cần đối chiếu "
        "TCVN/IEC 60364-5-52 & IEC 62548.",
        "Dòng cáp ≥ 1.25×Isc (DC); ≥ 1.25×In inverter (AC).",
        "Số lượng giá đỡ tính theo hình học đơn giản (hàng đều, 2 thanh ray/hàng), chưa xét tải gió/kết cấu mái.",
    ]
    rep = solar.analyze(project.site, project.array)
    factor = rep.factor if rep else 1.0
    warnings = list(d.warnings)
    solar_summary: dict = {}
    if rep:
        warnings += rep.warnings
        solar_summary = {
            "lat": rep.lat, "lon": rep.lon, "utc_offset": rep.tz,
            "tilt_deg": round(rep.tilt, 1), "azimuth_deg": round(rep.azimuth, 1),
            "orientation_factor": round(rep.factor, 4),
            "optimal_tilt_deg": rep.optimal_tilt,
            "orientation_loss_pct": rep.loss_vs_optimal_pct,
            "sun_noon_elev_summer_deg": round(rep.summer.noon_elevation, 1),
            "sun_noon_elev_winter_deg": round(rep.winter.noon_elevation, 1),
            "sun_noon_elev_equinox_deg": round(rep.equinox.noon_elevation, 1),
            "day_length_summer_h": round(rep.summer.day_length_h, 2),
            "day_length_winter_h": round(rep.winter.day_length_h, 2),
        }
        lay = project.layout
        n_rows = -(-d.n_modules // lay.modules_per_row)
        if lay.roof_type == "flat" and rep.tilt > 0 and n_rows > 1:
            slope = (m.length_mm if lay.orientation == "portrait" else m.width_mm) / 1000
            pitch = solar.row_pitch(rep.lat, rep.tilt, rep.azimuth, slope)
            solar_summary["row_pitch_m"] = round(pitch, 2)
            assumptions.append(
                f"Mái bằng: khoảng cách giữa các hàng {pitch:.2f}m (mép trước → mép trước) để không che bóng "
                "từ 9h tới 15h giờ mặt trời ngày đông chí.")
        assumptions.append(
            f"Sản lượng = kWp × PSH(mặt ngang) × 365 × PR × hệ số hướng/góc nghiêng {rep.factor:.3f} "
            f"(tilt {rep.tilt:.0f}°, hướng {rep.azimuth:.0f}°; mô hình bầu trời quang, chỉ có giá trị so sánh tương đối).")
        if project.layout.roof_type != "flat":
            assumptions.append("Mái dốc: góc nghiêng & hướng pin lấy theo độ dốc và hướng mái.")
    site = project.site
    pr = project.system.performance_ratio
    monthly_kwh = None
    if site.psh_monthly:
        monthly_kwh = [round(d.kwp * p * days * pr * factor) for p, days in zip(site.psh_monthly, solar.MONTH_LEN)]
    annual_kwh = sum(monthly_kwh) if monthly_kwh else round(d.annual_kwh(site, pr, factor))
    if site.climate_note:
        assumptions.append("Khí hậu theo toạ độ: " + site.climate_note + ".")
    summary = {
        "project": project.name,
        "module": m.label,
        "modules": d.n_modules,
        "inverter": f"{d.n_inverters} × {inv.label}",
        "dc_kwp": round(d.kwp, 2),
        "ac_kw": round(d.ac_kw, 2),
        "dc_ac_ratio": round(d.dc_ac_ratio, 2),
        "modules_per_string": d.modules_per_string,
        "strings": d.n_strings,
        "string_voc_cold_v": round(d.string_voc_cold, 1),
        "string_vmp_stc_v": round(d.string_vmp_stc, 1),
        "string_range_modules": f"{d.limits.n_min}–{d.limits.n_max}",
        "dc_cable_mm2": dc_size,
        "ac_cable_mm2": ac_size,
        "annual_yield_kwh": annual_kwh,
        "psh_kwh_m2_day": round(site.psh, 3),
        "tmin_c": site.tmin_c,
        "tmax_c": site.tmax_c,
        "mppt_allocation": d.strings_per_mppt,
        "module_area_m2": round(d.n_modules * m.length_mm * m.width_mm / 1e6, 1),
    }
    if monthly_kwh:
        summary["psh_monthly"] = site.psh_monthly
        summary["monthly_kwh"] = monthly_kwh
    summary.update(solar_summary)
    details = {
        "dc_drop_pct": dc_pct, "dc_cable_mm2": dc_size, "dc_max_drop_pct": cab.max_dc_drop_pct,
        "ac_drop_pct": ac_pct, "ac_cable_mm2": ac_size, "ac_max_drop_pct": cab.max_ac_drop_pct,
        "ac_current_a": i_ac, "ac_breaker_a": brk, "ac_cores": cores,
        "dc_spd_ucpv": ucpv, "dc_cable_length_m": cab.dc_length_m, "ac_cable_length_m": cab.ac_length_m,
    }
    return BomResult(lines, summary, assumptions, warnings, cat.currency, details)


def _mounting(add, d: Design, project: Project, assumptions: list[str]) -> None:
    lay, m = project.layout, d.module
    if lay.roof_type not in DEFAULT_SPAN_M:
        raise ValueError(f"roof_type phải thuộc {ROOF_TYPES}")
    if lay.orientation not in ("portrait", "landscape"):
        raise ValueError("orientation phải là 'portrait' hoặc 'landscape'")
    if lay.modules_per_row < 1:
        raise ValueError("modules_per_row phải ≥ 1")
    along = (m.width_mm if lay.orientation == "portrait" else m.length_mm) / 1000
    span = lay.foot_spacing_m or DEFAULT_SPAN_M[lay.roof_type]
    full, rest = divmod(d.n_modules, lay.modules_per_row)
    rows = [lay.modules_per_row] * full + ([rest] if rest else [])

    rail_total = splices = feet = mids = ends = 0
    for n in rows:
        run = n * along + (n - 1) * MODULE_GAP_M + 2 * RAIL_OVERHANG_M
        rail_total += 2 * run
        splices += 2 * (math.ceil(run / RAIL_LEN_M) - 1)
        feet += 2 * (math.ceil(run / span) + 1)
        mids += 2 * (n - 1)
        ends += 4
    rails = math.ceil(rail_total * 1.05 / RAIL_LEN_M)
    c5 = "5. Giá đỡ"
    attach = {
        "tile": ("Móc mái ngói", "Móc mái ngói inox/nhôm điều chỉnh độ cao"),
        "metal_sheet": ("Chân L / kẹp tôn", "Chân L nhôm + vít tự khoan có gioăng EPDM"),
        "flat": ("Khung tam giác + đối trọng", "Khung tam giác tăng góc + khối bê tông đối trọng"),
    }[lay.roof_type]
    add(c5, "rail", "Thanh ray nhôm", f"Ray nhôm {RAIL_LEN_M}m", rails, "thanh",
        notes=f"{len(rows)} hàng, tổng ~{rail_total:.0f}m (+5% hao hụt)")
    add(c5, "rail_splice", "Nối ray", "Bộ nối ray kèm bulong", splices, "bộ")
    add(c5, f"attach_{lay.roof_type}", attach[0], attach[1], feet, "bộ", notes=f"khoảng cách ≤ {span}m")
    add(c5, "mid_clamp", "Kẹp giữa", "Kẹp giữa tấm pin (khung ~30–35mm)", mids, "bộ")
    add(c5, "end_clamp", "Kẹp biên", "Kẹp biên tấm pin (khung ~30–35mm)", ends, "bộ")
    add("6. Nối đất & phụ kiện", "bond_lug", "Lug nối đất khung/ray", "1 cái/hàng", len(rows), "cái")
    assumptions.append(
        f"Bố trí {lay.orientation}, tối đa {lay.modules_per_row} tấm/hàng, khe giữa các tấm {MODULE_GAP_M*1000:g}mm.")
