import dataclasses
import datetime as dt
import json
from pathlib import Path

import pytest

from solardesign.bom import build_bom
from solardesign.catalog import Catalog
from solardesign.climate import (CLIMATE_MARGIN_C, Climate, ClimateError, build_url, fetch_climate, parse_daily,
                                 resolve_site)
from solardesign.models import Site
from solardesign.project_io import load_project
from solardesign.sizing import DesignError, auto_design

FIX = Path(__file__).parent / "fixtures"
RAW = (FIX / "nasa_hcm_2021_2023.json").read_text(encoding="utf-8")  # dữ liệu NASA POWER thật, cắt 3 năm
EXPECTED = json.loads((FIX / "nasa_hcm_2021_2023_expected.json").read_text(encoding="utf-8"))
CAT = Catalog.load()


def fake_get(calls):
    def get(url):
        calls.append(url)
        return RAW
    return get


def test_parse_matches_independent_computation():
    c = parse_daily(RAW, 10.78, 106.7, 2021, 2023)
    assert dataclasses.asdict(c) == EXPECTED
    par = json.loads(RAW)["properties"]["parameter"]
    by_month = {m: [] for m in range(1, 13)}
    for day, v in par["ALLSKY_SFC_SW_DWN"].items():
        by_month[dt.datetime.strptime(day, "%Y%m%d").month].append(v)
    for m in range(12):
        assert c.psh_monthly[m] == pytest.approx(sum(by_month[m + 1]) / len(by_month[m + 1]), abs=1e-3)
    assert c.tmin_abs == min(par["T2M_MIN"].values()) and c.tmax_abs == max(par["T2M_MAX"].values())
    assert c.tmin_design == round(c.tmin_abs - CLIMATE_MARGIN_C, 1)
    assert c.tmax_design == round(c.tmax_abs + CLIMATE_MARGIN_C, 1)


def test_fill_values_ignored():
    d = json.loads(RAW)
    par = d["properties"]["parameter"]
    first = next(iter(par["ALLSKY_SFC_SW_DWN"]))
    par["ALLSKY_SFC_SW_DWN"][first] = -999.0
    par["T2M_MIN"][first] = -999.0
    c = parse_daily(json.dumps(d), 10.78, 106.7, 2021, 2023)
    assert c.tmin_abs > -100 and 3 < min(c.psh_monthly) < 8


@pytest.mark.parametrize("bad", ["not json", "{}", json.dumps({"properties": {"parameter": {}}})])
def test_bad_payload(bad):
    with pytest.raises(ClimateError):
        parse_daily(bad, 0, 0, 2021, 2023)


def test_missing_month_rejected():
    d = json.loads(RAW)
    d["properties"]["parameter"]["ALLSKY_SFC_SW_DWN"] = {k: v for k, v in d["properties"]["parameter"]["ALLSKY_SFC_SW_DWN"].items() if k[4:6] != "07"}
    with pytest.raises(ClimateError):
        parse_daily(json.dumps(d), 0, 0, 2021, 2023)


def test_url_uses_coordinates():
    u = build_url(10.78, 106.7, 2006, 2025)
    assert "latitude=10.7800" in u and "longitude=106.7000" in u and "start=20060101" in u and "end=20251231" in u


def test_cache_avoids_second_request(tmp_path):
    calls = []
    a = fetch_climate(10.78, 106.7, end_year=2023, years=3, http_get=fake_get(calls), cache_dir=tmp_path)
    b = fetch_climate(10.78, 106.7, end_year=2023, years=3, http_get=fake_get(calls), cache_dir=tmp_path)
    assert a == b and len(calls) == 1
    fetch_climate(10.78, 106.7, end_year=2023, years=3, http_get=fake_get(calls), cache_dir=tmp_path, use_cache=False)
    assert len(calls) == 2


def test_network_error_message(tmp_path):
    def boom(url):
        raise ClimateError("Không kết nối được NASA POWER: x")
    with pytest.raises(ClimateError, match="NASA POWER"):
        fetch_climate(10.78, 106.7, http_get=boom, cache_dir=tmp_path)


def test_invalid_coordinates():
    with pytest.raises(ClimateError):
        fetch_climate(91, 0)


def test_resolve_fills_only_missing(tmp_path):
    calls = []
    kw = dict(end_year=2023, years=3, http_get=fake_get(calls), cache_dir=tmp_path)
    s = resolve_site(Site(lat=10.78, lon=106.7, psh=4.0), **kw)
    assert s.psh == 4.0 and s.psh_monthly is None  # nhập tay được giữ nguyên
    assert s.tmin_c == round(EXPECTED["tmin_abs"] - CLIMATE_MARGIN_C, 1)
    assert s.tmax_c == round(EXPECTED["tmax_abs"] + CLIMATE_MARGIN_C, 1)
    full = Site(lat=10.78, lon=106.7, psh=4.0, tmin_c=10, tmax_c=40)
    assert resolve_site(full, **kw) is full
    n = len(calls)
    with pytest.raises(ClimateError, match="toạ độ"):
        resolve_site(Site(), **kw)
    assert len(calls) == n


def test_design_requires_climate():
    p = load_project("examples/house_auto_climate.json")
    with pytest.raises(DesignError, match="Thiếu"):
        auto_design(p, CAT)


def test_end_to_end_bom_uses_coordinates(tmp_path):
    p = load_project("examples/house_auto_climate.json")
    p.site = resolve_site(p.site, end_year=2023, years=3, http_get=fake_get([]), cache_dir=tmp_path)
    bom = build_bom(auto_design(p, CAT), p, CAT)
    s = bom.summary
    assert s["psh_kwh_m2_day"] == EXPECTED["psh_annual"]
    assert s["tmax_c"] == round(EXPECTED["tmax_abs"] + CLIMATE_MARGIN_C, 1)
    assert len(s["monthly_kwh"]) == 12 and s["annual_yield_kwh"] == sum(s["monthly_kwh"])
    assert any(a.startswith("Khí hậu theo toạ độ") for a in bom.assumptions)


def test_hotter_site_never_gets_unsafe_string(tmp_path):
    """Nơi lạnh hơn → Voc cao hơn → số tấm/string tối đa không được tăng."""
    cold = Climate(21, 105.8, 2021, 2023, [3.0] * 12, 3.0, tmin_abs=-5, tmax_abs=40)
    warm = Climate(10.8, 106.7, 2021, 2023, [5.0] * 12, 5.0, tmin_abs=15, tmax_abs=40)
    from solardesign.sizing import string_limits
    m, inv = CAT.module("GEN-550"), CAT.inverter("GEN-1P-8K")
    lc = string_limits(m, inv, Site(tmin_c=cold.tmin_design, tmax_c=cold.tmax_design))
    lw = string_limits(m, inv, Site(tmin_c=warm.tmin_design, tmax_c=warm.tmax_design))
    assert lc.n_max <= lw.n_max
