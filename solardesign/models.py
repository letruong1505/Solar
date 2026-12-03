from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class PVModule:
    id: str
    brand: str
    model: str
    pmax_w: float
    voc: float
    isc: float
    vmp: float
    imp: float
    temp_coeff_voc: float  # %/°C (âm), ví dụ -0.25
    length_mm: float
    width_mm: float
    weight_kg: float = 0.0
    price: Optional[float] = None

    @property
    def label(self) -> str:
        return f"{self.brand} {self.model} {self.pmax_w:g}Wp"


@dataclass(frozen=True)
class Inverter:
    id: str
    brand: str
    model: str
    phases: int  # 1 hoặc 3
    pac_kw: float
    max_dc_v: float
    mppt_min_v: float
    mppt_max_v: float
    mppt_count: int
    strings_per_mppt: int
    max_isc_per_mppt_a: float
    ac_voltage_v: float = 230.0  # 230 (1P, pha-trung tính) hoặc 400 (3P, dây-dây)
    has_dc_switch: bool = True
    price: Optional[float] = None

    @property
    def label(self) -> str:
        return f"{self.brand} {self.model} {self.pac_kw:g}kW"

    @property
    def max_strings(self) -> int:
        return self.mppt_count * self.strings_per_mppt

    @property
    def ac_current_a(self) -> float:
        if self.phases == 3:
            return self.pac_kw * 1000 / (3**0.5 * self.ac_voltage_v)
        return self.pac_kw * 1000 / self.ac_voltage_v


@dataclass
class Site:
    # None = tự lấy theo toạ độ (NASA POWER). Nhập tay thì giá trị nhập tay được ưu tiên.
    tmin_c: Optional[float] = None  # nhiệt độ môi trường thấp nhất (tính Voc lạnh)
    tmax_c: Optional[float] = None  # nhiệt độ môi trường cao nhất (tính Vmp nóng)
    psh: Optional[float] = None  # giờ nắng đỉnh trung bình ngày trên mặt phẳng NGANG (kWh/m²/ngày)
    name: str = ""
    psh_monthly: Optional[list] = None  # 12 giá trị PSH theo tháng (điền khi lấy theo toạ độ)
    climate_note: str = ""  # nguồn dữ liệu khí hậu
    lat: Optional[float] = None  # vĩ độ (độ, Bắc dương). None → không hiệu chỉnh hướng/góc nghiêng
    lon: Optional[float] = None  # kinh độ (độ, Đông dương)
    tz: Optional[float] = None  # múi giờ UTC+; None → làm tròn lon/15


@dataclass
class ArrayPlane:
    """Mặt phẳng dàn pin. Mái dốc: = độ dốc & hướng mái. Mái bằng: tự chọn."""
    tilt_deg: Optional[float] = None  # None → tối ưu theo vĩ độ
    azimuth_deg: Optional[float] = None  # 0=B, 90=Đ, 180=N, 270=T; None → hướng về xích đạo


@dataclass
class Layout:
    roof_type: str = "metal_sheet"  # tile | metal_sheet | flat
    orientation: str = "portrait"  # portrait | landscape
    modules_per_row: int = 10
    foot_spacing_m: Optional[float] = None


@dataclass
class Cabling:
    dc_length_m: float = 30.0  # một chiều, trung bình mỗi string → inverter
    ac_length_m: float = 20.0  # inverter → tủ AC / điểm đấu nối
    earth_length_m: float = 20.0
    max_dc_drop_pct: float = 1.0
    max_ac_drop_pct: float = 2.0


@dataclass
class SystemSpec:
    target_kwp: float
    phases: int = 1
    module_id: Optional[str] = None
    inverter_id: Optional[str] = None  # None → tự chọn
    max_dc_ac_ratio: float = 1.3
    performance_ratio: float = 0.8
    include_rcd: bool = True


@dataclass
class Project:
    name: str
    site: Site
    system: SystemSpec
    layout: Layout = field(default_factory=Layout)
    array: ArrayPlane = field(default_factory=ArrayPlane)
    cabling: Cabling = field(default_factory=Cabling)


@dataclass
class BomLine:
    category: str
    item: str
    description: str
    qty: float
    unit: str
    unit_price: Optional[float] = None
    notes: str = ""

    @property
    def total(self) -> Optional[float]:
        return None if self.unit_price is None else round(self.qty * self.unit_price, 2)
