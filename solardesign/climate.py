"""Lấy PSH và nhiệt độ cực trị theo TOẠ ĐỘ từ NASA POWER (dữ liệu hằng ngày 20 năm, miễn phí, không cần API key).

- PSH = bức xạ ALLSKY_SFC_SW_DWN trên mặt phẳng NGANG (kWh/m²/ngày), trung bình theo tháng rồi theo năm.
- Tmin / Tmax = cực trị tuyệt đối của T2M_MIN / T2M_MAX trong giai đoạn, cộng biên an toàn ±CLIMATE_MARGIN_C
  (dữ liệu là trung bình ô lưới ~50 km nên có thể không phản ánh hết cực trị tại chỗ).
Kết quả được cache trên đĩa theo toạ độ nên chỉ cần mạng ở lần đầu.
Toạ độ nhà được gửi tới NASA POWER để tra cứu (đó là mục đích của tính năng này).
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .models import Site

API = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMS = "ALLSKY_SFC_SW_DWN,T2M_MAX,T2M_MIN"
CLIMATE_MARGIN_C = 2.0
YEARS = 20


class ClimateError(RuntimeError):
    pass


@dataclass
class Climate:
    lat: float
    lon: float
    start_year: int
    end_year: int
    psh_monthly: list[float]  # 12 giá trị, kWh/m²/ngày trên mặt ngang
    psh_annual: float
    tmin_abs: float  # cực tiểu tuyệt đối của T2M_MIN
    tmax_abs: float  # cực đại tuyệt đối của T2M_MAX
    source: str = "NASA POWER"

    @property
    def tmin_design(self) -> float:
        return round(self.tmin_abs - CLIMATE_MARGIN_C, 1)

    @property
    def tmax_design(self) -> float:
        return round(self.tmax_abs + CLIMATE_MARGIN_C, 1)

    @property
    def note(self) -> str:
        return (f"{self.source} {self.start_year}–{self.end_year} tại ({self.lat:.2f}, {self.lon:.2f}): "
                f"PSH {self.psh_annual:.2f}, Tmin {self.tmin_abs:.1f}°C, Tmax {self.tmax_abs:.1f}°C "
                f"(thiết kế ±{CLIMATE_MARGIN_C:g}°C)")


def build_url(lat: float, lon: float, y0: int, y1: int) -> str:
    q = {"parameters": PARAMS, "community": "RE", "longitude": f"{lon:.4f}", "latitude": f"{lat:.4f}",
         "start": f"{y0}0101", "end": f"{y1}1231", "format": "JSON"}
    return API + "?" + urllib.parse.urlencode(q)


def parse_daily(text: str, lat: float, lon: float, y0: int, y1: int) -> Climate:
    """Phân tích JSON hằng ngày của NASA POWER (giá trị thiếu = fill_value, thường -999)."""
    try:
        data = json.loads(text)
        par = data["properties"]["parameter"]
        fill = float(data.get("header", {}).get("fill_value", -999.0))
        ghi, tmax, tmin = par["ALLSKY_SFC_SW_DWN"], par["T2M_MAX"], par["T2M_MIN"]
    except (ValueError, KeyError, TypeError) as e:
        raise ClimateError(f"Phản hồi NASA POWER không đúng định dạng: {e!r}") from None

    sums, counts = [0.0] * 12, [0] * 12
    for day, v in ghi.items():
        if v is None or float(v) == fill:
            continue
        m = int(day[4:6]) - 1
        sums[m] += float(v)
        counts[m] += 1
    if not all(counts):
        raise ClimateError("Dữ liệu bức xạ thiếu cho một số tháng")
    monthly = [s / c for s, c in zip(sums, counts)]
    tmins = [float(v) for v in tmin.values() if v is not None and float(v) != fill]
    tmaxs = [float(v) for v in tmax.values() if v is not None and float(v) != fill]
    if not tmins or not tmaxs:
        raise ClimateError("Dữ liệu nhiệt độ trống")
    return Climate(lat, lon, y0, y1, [round(x, 3) for x in monthly], round(sum(monthly) / 12, 3),
                   min(tmins), max(tmaxs))


def _cache_path(lat: float, lon: float, y0: int, y1: int, cache_dir: Optional[Path]) -> Optional[Path]:
    base = cache_dir or Path(os.environ.get("SOLARDESIGN_CACHE", Path.home() / ".cache" / "solardesign"))
    return base / f"climate_{lat:.2f}_{lon:.2f}_{y0}_{y1}.json"


def _http_get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "solardesign"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ClimateError(f"Không kết nối được NASA POWER: {e}") from None


def fetch_climate(lat: float, lon: float, *, years: int = YEARS, end_year: Optional[int] = None,
                  http_get: Callable[[str], str] = _http_get, cache_dir: Optional[Path] = None,
                  use_cache: bool = True) -> Climate:
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ClimateError("Vĩ độ phải trong [-90, 90], kinh độ trong [-180, 180]")
    y1 = end_year or dt.date.today().year - 1
    y0 = y1 - years + 1
    path = _cache_path(lat, lon, y0, y1, cache_dir)
    if use_cache and path and path.exists():
        try:
            return Climate(**json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, TypeError, OSError):
            pass  # cache hỏng → tải lại
    c = parse_daily(http_get(build_url(lat, lon, y0, y1)), lat, lon, y0, y1)
    if use_cache and path:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(dataclasses.asdict(c), ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return c


def resolve_site(site: Site, **fetch_kwargs) -> Site:
    """Điền PSH / Tmin / Tmax còn trống theo toạ độ. Giá trị người dùng nhập tay luôn được giữ nguyên."""
    missing = [k for k in ("psh", "tmin_c", "tmax_c") if getattr(site, k) is None]
    if not missing:
        return site
    if site.lat is None or site.lon is None:
        raise ClimateError(f"Thiếu {', '.join(missing)}: hãy nhập toạ độ (site.lat, site.lon) để tự lấy, hoặc nhập tay.")
    c = fetch_climate(site.lat, site.lon, **fetch_kwargs)
    return dataclasses.replace(
        site,
        psh=site.psh if site.psh is not None else c.psh_annual,
        tmin_c=site.tmin_c if site.tmin_c is not None else c.tmin_design,
        tmax_c=site.tmax_c if site.tmax_c is not None else c.tmax_design,
        psh_monthly=c.psh_monthly if site.psh is None else None,
        climate_note=c.note,
    )
