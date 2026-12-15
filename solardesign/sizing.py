"""Tính toán thiết kế: string, số inverter, dây dẫn, bảo vệ."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from .catalog import Catalog
from .models import Inverter, Project, PVModule, Site

CELL_TEMP_RISE_C = 30.0  # nhiệt độ pin = Tmôi trường + 30 °C (bảo thủ)
RHO_CU_70C = 0.0214  # Ω·mm²/m, đồng ở 70 °C

# Dòng cho phép (A) – giá trị tham khảo đã bao gồm hệ số suy giảm thông dụng.
DC_AMPACITY = {4: 30, 6: 39, 10: 53, 16: 70, 25: 93, 35: 117}
AC_AMPACITY = {4: 30, 6: 38, 10: 52, 16: 69, 25: 90, 35: 111, 50: 133, 70: 168, 95: 201, 120: 232}
BREAKER_RATINGS = [6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400]
FUSE_RATINGS = [10, 12, 15, 16, 20, 25, 30, 32]
SPD_UCPV = [600, 800, 1000, 1200, 1500]


class DesignError(ValueError):
    pass


@dataclass
class StringLimits:
    n_min: int
    n_max: int
    voc_cold: float  # Voc 1 tấm tại Tmin
    vmp_cold: float
    vmp_hot: float


@dataclass
class Design:
    module: PVModule
    inverter: Inverter
    limits: StringLimits
    modules_per_string: int
    n_strings: int
    n_inverters: int
    strings_per_mppt: list[list[int]]  # [inverter][mppt] = số string song song
    warnings: list[str] = field(default_factory=list)

    @property
    def n_modules(self) -> int:
        return self.modules_per_string * self.n_strings

    @property
    def kwp(self) -> float:
        return self.n_modules * self.module.pmax_w / 1000

    @property
    def ac_kw(self) -> float:
        return self.n_inverters * self.inverter.pac_kw

    @property
    def dc_ac_ratio(self) -> float:
        return self.kwp / self.ac_kw

    @property
    def string_voc_cold(self) -> float:
        return self.modules_per_string * self.limits.voc_cold

    @property
    def string_vmp_stc(self) -> float:
        return self.modules_per_string * self.module.vmp

    def annual_kwh(self, site: Site, pr: float, orientation_factor: float = 1.0) -> float:
        return self.kwp * site.psh * 365 * pr * orientation_factor


def string_limits(m: PVModule, inv: Inverter, site: Site) -> StringLimits:
    kv = m.temp_coeff_voc / 100
    voc_cold = m.voc * (1 + kv * (site.tmin_c - 25))
    vmp_cold = m.vmp * (1 + kv * (site.tmin_c - 25))  # xấp xỉ: dùng hệ số Voc cho Vmp
    vmp_hot = m.vmp * (1 + kv * (site.tmax_c + CELL_TEMP_RISE_C - 25))
    n_max = min(math.floor(inv.max_dc_v / voc_cold), math.floor(inv.mppt_max_v / vmp_cold))
    n_min = math.ceil(inv.mppt_min_v / vmp_hot)
    return StringLimits(n_min, n_max, voc_cold, vmp_cold, vmp_hot)


def _spread(total: int, parts: int) -> list[int]:
    base, extra = divmod(total, parts)
    return [base + (1 if i < extra else 0) for i in range(parts)]


def _require_climate(site: Site) -> None:
    missing = [k for k in ("tmin_c", "tmax_c", "psh") if getattr(site, k) is None]
    if missing:
        raise DesignError(f"Thiếu {', '.join(missing)}: nhập tay hoặc dùng climate.resolve_site() để lấy theo toạ độ.")


def design_for(module: PVModule, inv: Inverter, project: Project) -> Design:
    _require_climate(project.site)
    sp = project.system
    if inv.phases != sp.phases:
        raise DesignError(f"{inv.id}: số pha ({inv.phases}) khác yêu cầu ({sp.phases})")
    lim = string_limits(module, inv, project.site)
    if lim.n_min > lim.n_max:
        raise DesignError(
            f"{module.id} + {inv.id}: không có số tấm/string hợp lệ "
            f"(min {lim.n_min} > max {lim.n_max})"
        )
    target_modules = max(1, math.ceil(sp.target_kwp * 1000 / module.pmax_w))
    mid = (inv.mppt_min_v + inv.mppt_max_v) / 2

    if sp.modules_per_string and sp.n_strings:  # cấu hình do người/AI chỉ định → chỉ kiểm tra
        n, n_strings = sp.modules_per_string, sp.n_strings
        if not lim.n_min <= n <= lim.n_max:
            raise DesignError(f"{module.id} + {inv.id}: {n} tấm/string ngoài dải cho phép {lim.n_min}–{lim.n_max}")
    else:
        best = None
        for n in range(lim.n_min, lim.n_max + 1):
            s = max(1, round(target_modules / n))
            key = (abs(s * n - target_modules), abs(n * module.vmp - mid))
            if best is None or key < best[0]:
                best = (key, n, s)
        _, n, n_strings = best

    kwp = n * n_strings * module.pmax_w / 1000
    n_inv = max(
        math.ceil(n_strings / inv.max_strings),
        math.ceil(kwp / (inv.pac_kw * sp.max_dc_ac_ratio)),
    )
    n_inv = min(n_inv, n_strings)  # không dùng nhiều inverter hơn số string
    per_inv = _spread(n_strings, n_inv)
    per_mppt = [_spread(s, inv.mppt_count) for s in per_inv]

    d = Design(module, inv, lim, n, n_strings, n_inv, per_mppt)
    _validate(d, project)
    return d


def _validate(d: Design, project: Project) -> None:
    inv, m, w = d.inverter, d.module, d.warnings
    for i, mppts in enumerate(d.strings_per_mppt, 1):
        for j, s in enumerate(mppts, 1):
            if s > inv.strings_per_mppt:
                raise DesignError(f"Inverter {i} MPPT {j}: {s} string > tối đa {inv.strings_per_mppt}")
            if s * m.isc > inv.max_isc_per_mppt_a:
                raise DesignError(
                    f"Inverter {i} MPPT {j}: Isc {s * m.isc:.1f}A > {inv.max_isc_per_mppt_a}A"
                )
    if d.string_voc_cold > inv.max_dc_v:  # phòng hờ, đã chặn ở string_limits
        raise DesignError("Voc string vượt điện áp DC tối đa của inverter")
    target = project.system.target_kwp
    if abs(d.kwp - target) / target > 0.10:
        w.append(f"Công suất thực {d.kwp:.2f} kWp lệch >10% so với mục tiêu {target:g} kWp "
                 "(do ràng buộc string/MPPT).")
    if d.dc_ac_ratio > project.system.max_dc_ac_ratio + 1e-9:
        w.append(f"DC/AC = {d.dc_ac_ratio:.2f} vượt ngưỡng {project.system.max_dc_ac_ratio}.")
    if d.dc_ac_ratio < 0.9:
        w.append(f"DC/AC = {d.dc_ac_ratio:.2f} thấp: inverter có thể dư công suất.")
    used = [s for mppts in d.strings_per_mppt for s in mppts]
    if len({s for s in used if s}) > 1 and len(used) > 1:
        w.append("Số string giữa các MPPT không đều; nên bố trí cùng hướng/độ nghiêng trên mỗi MPPT.")
    if any(s == 0 for mppts in d.strings_per_mppt for s in mppts):
        w.append("Có MPPT không dùng.")


def auto_design(project: Project, cat: Catalog) -> Design:
    module = cat.module(project.system.module_id)
    if project.system.inverter_id:
        return design_for(module, cat.inverter(project.system.inverter_id), project)
    results, errors = [], []
    want_hybrid = project.system.storage_kwh > 0
    for inv in cat.inverters.values():
        if inv.hybrid != want_hybrid:
            continue  # có lưu trữ → chỉ xét inverter hybrid; không lưu trữ → chỉ xét on-grid
        try:
            results.append(design_for(module, inv, project))
        except DesignError as e:
            errors.append(str(e))
    if not results:
        kind = "hybrid" if want_hybrid else "on-grid"
        raise DesignError(f"Không inverter {kind} nào phù hợp:\n  " + "\n  ".join(errors))
    results.sort(key=lambda d: (
        abs(d.kwp - project.system.target_kwp) / project.system.target_kwp > 0.10,
        d.n_inverters,
        abs(d.dc_ac_ratio - 1.15),
    ))
    return results[0]


# ---------- dây dẫn & bảo vệ ----------

def pick_cable(table: dict[int, float], min_ampacity: float, drop_fn, max_drop_pct: float) -> tuple[int, float]:
    """Chọn tiết diện nhỏ nhất thoả dòng cho phép và sụt áp. Trả về (mm², %sụt áp)."""
    for size, amp in sorted(table.items()):
        if amp >= min_ampacity:
            drop = drop_fn(size)
            if drop <= max_drop_pct:
                return size, drop
    size = max(table)
    return size, drop_fn(size)


def next_rating(value: float, ratings: list[int]) -> int:
    for r in ratings:
        if r >= value:
            return r
    return ratings[-1]
