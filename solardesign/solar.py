"""Vị trí mặt trời, hướng/góc nghiêng mặt pin và hệ số hiệu chỉnh sản lượng.

Quy ước góc phương vị: la bàn, 0°=Bắc, 90°=Đông, 180°=Nam, 270°=Tây (cho cả mặt trời và mặt pin).
Mô hình bầu trời quang (Meinel) + tán xạ đẳng hướng chỉ dùng để so sánh TƯƠNG ĐỐI giữa các hướng/góc nghiêng
(hệ số = bức xạ trên mặt nghiêng / bức xạ trên mặt phẳng ngang), không phải dự báo thời tiết thực tế.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

MID_DAYS = [17, 47, 75, 105, 135, 162, 198, 228, 258, 288, 318, 344]  # ngày đại diện mỗi tháng (Klein)
MONTH_LEN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
DAY_JUN_SOLSTICE, DAY_EQUINOX, DAY_DEC_SOLSTICE = 172, 80, 355
ALBEDO = 0.2

_r = math.radians
_d = math.degrees


def declination(n: int) -> float:
    return 23.45 * math.sin(_r(360 * (284 + n) / 365))


def equation_of_time(n: int) -> float:
    """Phương trình thời gian (phút)."""
    b = _r(360 * (n - 81) / 364)
    return 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)


def solar_noon_clock(lon: float, tz: float, n: int) -> float:
    """Giờ đồng hồ địa phương khi mặt trời qua kinh tuyến."""
    return 12 - (4 * (lon - 15 * tz) + equation_of_time(n)) / 60


def sun_position(lat: float, n: int, solar_hour: float) -> tuple[float, float]:
    """(độ cao, phương vị) của mặt trời theo GIỜ MẶT TRỜI (12 = chính ngọ)."""
    dec, phi, w = _r(declination(n)), _r(lat), _r(15 * (solar_hour - 12))
    sin_e = math.sin(phi) * math.sin(dec) + math.cos(phi) * math.cos(dec) * math.cos(w)
    elev = _d(math.asin(max(-1.0, min(1.0, sin_e))))
    az = _d(math.atan2(math.sin(w), math.cos(w) * math.sin(phi) - math.tan(dec) * math.cos(phi))) + 180
    return elev, az % 360


@dataclass
class DayInfo:
    label: str
    day_of_year: int
    declination: float
    noon_elevation: float
    sunrise_solar: Optional[float]  # giờ mặt trời; None nếu đêm/ngày địa cực
    sunset_solar: Optional[float]
    day_length_h: float
    sunrise_azimuth: Optional[float]
    sunset_azimuth: Optional[float]
    noon_clock: Optional[float] = None


def day_info(lat: float, n: int, label: str, lon: Optional[float] = None, tz: Optional[float] = None) -> DayInfo:
    dec = declination(n)
    cos_w0 = -math.tan(_r(lat)) * math.tan(_r(dec))
    noon_elev, _ = sun_position(lat, n, 12)
    noon_clock = solar_noon_clock(lon, tz, n) if lon is not None and tz is not None else None
    if cos_w0 >= 1:
        return DayInfo(label, n, dec, noon_elev, None, None, 0.0, None, None, noon_clock)
    if cos_w0 <= -1:
        return DayInfo(label, n, dec, noon_elev, None, None, 24.0, None, None, noon_clock)
    w0 = _d(math.acos(cos_w0)) / 15
    rise, set_ = 12 - w0, 12 + w0
    return DayInfo(label, n, dec, noon_elev, rise, set_, 2 * w0,
                   sun_position(lat, n, rise)[1], sun_position(lat, n, set_)[1], noon_clock)


def sun_path(lat: float, n: int, step_h: float = 1.0) -> list[tuple[float, float, float]]:
    """[(giờ mặt trời, độ cao, phương vị)] chỉ gồm lúc mặt trời trên đường chân trời."""
    out, h = [], 0.0
    while h <= 24 + 1e-9:
        e, a = sun_position(lat, n, h)
        if e > 0:
            out.append((h, e, a))
        h += step_h
    return out


def _clear_sky(elev: float, n: int) -> tuple[float, float]:
    if elev <= 2:
        return 0.0, 0.0
    am = 1 / (math.sin(_r(elev)) + 0.50572 * (elev + 6.07995) ** -1.6364)
    i0 = 1353 * (1 + 0.033 * math.cos(_r(360 * n / 365)))
    dni = i0 * 0.7 ** (am ** 0.678)
    return dni, 0.1 * dni


def transposition_factor(lat: float, tilt: float, azimuth: float) -> float:
    """Bức xạ năm trên mặt pin / bức xạ năm trên mặt phẳng ngang (bầu trời quang)."""
    t = _r(tilt)
    poa = ghi = 0.0
    for n, days in zip(MID_DAYS, MONTH_LEN):
        for k in range(48):
            e, a = sun_position(lat, n, (k + 0.5) / 2)
            dni, dhi = _clear_sky(e, n)
            if dni <= 0:
                continue
            se = math.sin(_r(e))
            g = dni * se + dhi
            cos_t = se * math.cos(t) + math.cos(_r(e)) * math.sin(t) * math.cos(_r(a - azimuth))
            p = dni * max(0.0, cos_t) + dhi * (1 + math.cos(t)) / 2 + g * ALBEDO * (1 - math.cos(t)) / 2
            poa += p * days
            ghi += g * days
    return poa / ghi


def equator_facing_azimuth(lat: float) -> float:
    return 180.0 if lat >= 0 else 0.0


def optimal_tilt(lat: float, azimuth: Optional[float] = None) -> int:
    """Góc nghiêng (độ nguyên) cho sản lượng năm cao nhất, theo hướng cho trước (mặc định hướng xích đạo)."""
    az = equator_facing_azimuth(lat) if azimuth is None else azimuth
    return max(range(0, 61), key=lambda t: (transposition_factor(lat, t, az), -t))


def row_pitch(lat: float, tilt: float, azimuth: float, slope_len_m: float) -> float:
    """Khoảng cách giữa mép trước 2 hàng liền nhau (m) để không che nhau lúc 9h mặt trời, ngày đông chí."""
    n = DAY_DEC_SOLSTICE if lat >= 0 else DAY_JUN_SOLSTICE
    elev, az_sun = sun_position(lat, n, 9)
    t = _r(tilt)
    flat = slope_len_m * math.cos(t)
    if elev <= 1:
        return flat
    shadow = slope_len_m * math.sin(t) * max(0.0, math.cos(_r(az_sun - azimuth))) / math.tan(_r(elev))
    return flat + shadow


@dataclass
class SolarReport:
    lat: float
    lon: float
    tz: float
    tilt: float
    azimuth: float
    tilt_auto: bool
    azimuth_auto: bool
    factor: float
    optimal_tilt: int
    optimal_factor: float
    summer: DayInfo
    winter: DayInfo
    equinox: DayInfo
    warnings: list[str] = field(default_factory=list)

    @property
    def loss_vs_optimal_pct(self) -> float:
        return round(100 * (1 - self.factor / self.optimal_factor), 1)


def analyze(site, plane) -> Optional[SolarReport]:
    """None nếu chưa nhập toạ độ (khi đó không hiệu chỉnh sản lượng)."""
    if site.lat is None or site.lon is None:
        return None
    if not -90 <= site.lat <= 90 or not -180 <= site.lon <= 180:
        raise ValueError("Vĩ độ phải trong [-90, 90], kinh độ trong [-180, 180]")
    tz = site.tz if site.tz is not None else float(round(site.lon / 15))
    az_auto = plane.azimuth_deg is None
    az = equator_facing_azimuth(site.lat) if az_auto else plane.azimuth_deg % 360
    tilt_auto = plane.tilt_deg is None
    tilt = float(optimal_tilt(site.lat, az)) if tilt_auto else plane.tilt_deg
    if not 0 <= tilt <= 90:
        raise ValueError("Góc nghiêng phải trong [0, 90]")
    opt = optimal_tilt(site.lat)
    rep = SolarReport(
        site.lat, site.lon, tz, tilt, az, tilt_auto, az_auto,
        transposition_factor(site.lat, tilt, az), opt,
        transposition_factor(site.lat, opt, equator_facing_azimuth(site.lat)),
        day_info(site.lat, DAY_JUN_SOLSTICE, "Hạ chí (21/6)", site.lon, tz),
        day_info(site.lat, DAY_DEC_SOLSTICE, "Đông chí (21/12)", site.lon, tz),
        day_info(site.lat, DAY_EQUINOX, "Xuân phân (21/3)", site.lon, tz),
    )
    off = abs((az - equator_facing_azimuth(site.lat) + 180) % 360 - 180)
    if off > 90:
        rep.warnings.append(f"Mặt pin hướng về phía cực ({az:.0f}°), cách hướng tối ưu {off:.0f}°: sản lượng giảm mạnh.")
    elif off > 45:
        rep.warnings.append(f"Mặt pin lệch {off:.0f}° so với hướng tối ưu: mất khoảng {rep.loss_vs_optimal_pct}% sản lượng.")
    if tilt < 5:
        rep.warnings.append("Góc nghiêng < 5°: dễ đọng nước/bụi bẩn; nên ≥ 10° nếu điều kiện cho phép.")
    return rep


def fmt_hour(h: Optional[float]) -> str:
    if h is None:
        return "–"
    h = h % 24
    hh, mm = int(h), int(round((h - int(h)) * 60))
    if mm == 60:
        hh, mm = (hh + 1) % 24, 0
    return f"{hh:02d}:{mm:02d}"
