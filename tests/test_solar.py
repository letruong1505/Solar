import math

import pytest

from solardesign import solar
from solardesign.bom import build_bom
from solardesign.catalog import Catalog
from solardesign.models import ArrayPlane, Cabling, Layout, Project, Site, SystemSpec
from solardesign.sizing import auto_design

CAT = Catalog.load()
HCM = dict(lat=10.78, lon=106.70)


def test_noon_elevation_matches_geometry():
    for n in (solar.DAY_JUN_SOLSTICE, solar.DAY_EQUINOX, solar.DAY_DEC_SOLSTICE):
        e, _ = solar.sun_position(40.0, n, 12)
        assert e == pytest.approx(90 - abs(40.0 - solar.declination(n)), abs=1e-6)


def test_azimuth_conventions():
    # Bắc bán cầu, đông chí: sáng ở phía Đông Nam, trưa chính Nam, chiều Tây Nam
    _, am = solar.sun_position(40, 355, 9)
    _, an = solar.sun_position(40, 355, 12)
    _, ap = solar.sun_position(40, 355, 15)
    assert 90 < am < 180 and an == pytest.approx(180) and 180 < ap < 270
    assert am + ap == pytest.approx(360)
    # Nam bán cầu, đông chí của họ (21/6): trưa mặt trời ở phía Bắc
    _, az = solar.sun_position(-33.9, 172, 12)
    assert az == pytest.approx(0, abs=1e-6) or az == pytest.approx(360, abs=1e-6)


def test_day_length_and_polar():
    eq = solar.day_info(10.78, solar.DAY_EQUINOX, "x")
    assert eq.day_length_h == pytest.approx(12, abs=0.1)
    s, w = solar.day_info(10.78, 172, "s"), solar.day_info(10.78, 355, "w")
    assert s.day_length_h > w.day_length_h
    night = solar.day_info(80, 355, "polar night")
    assert night.sunrise_solar is None and night.day_length_h == 0
    assert solar.day_info(80, 172, "midnight sun").day_length_h == 24


def test_solar_noon_clock_hcm():
    # Kinh độ 106.7 nằm đông kinh tuyến chuẩn UTC+7 (105°): chính ngọ sớm hơn 12:00 vài phút
    assert 11.8 < solar.solar_noon_clock(106.7, 7, 80) < 12.1


def test_orientation_factor_properties():
    assert solar.transposition_factor(40, 0, 180) == pytest.approx(1.0)
    south = solar.transposition_factor(40, 30, 180)
    assert south > solar.transposition_factor(40, 30, 90) > solar.transposition_factor(40, 30, 0)
    assert solar.optimal_tilt(10) < solar.optimal_tilt(30) < solar.optimal_tilt(50)
    # Nam bán cầu hướng Bắc có lợi, hướng Nam thì không
    assert solar.transposition_factor(-34, 30, 0) > solar.transposition_factor(-34, 30, 180)


def test_row_pitch_at_least_projection():
    p = solar.row_pitch(10.78, 15, 180, 2.279)
    assert p >= 2.279 * math.cos(math.radians(15))
    assert solar.row_pitch(10.78, 0, 180, 2.279) == pytest.approx(2.279)
    assert solar.row_pitch(40, 30, 180, 2.0) > solar.row_pitch(10, 30, 180, 2.0)


def project(**kw):
    return Project("t", Site(tmin_c=18, tmax_c=37, psh=4.8, **kw.pop("site", {})),
                   SystemSpec(target_kwp=10, module_id="GEN-550"),
                   kw.pop("layout", Layout(modules_per_row=9)), kw.pop("array", ArrayPlane()), Cabling())


def test_analyze_none_without_coordinates_and_yield_unchanged():
    p = project()
    assert solar.analyze(p.site, p.array) is None
    bom = build_bom(auto_design(p, CAT), p, CAT)
    assert "tilt_deg" not in bom.summary


def test_analyze_validation():
    with pytest.raises(ValueError):
        solar.analyze(Site(lat=95, lon=0), ArrayPlane())
    with pytest.raises(ValueError):
        solar.analyze(Site(lat=10, lon=100), ArrayPlane(tilt_deg=120))


def test_bom_uses_orientation_factor_and_warns_for_pole_facing():
    good = project(site=HCM, array=ArrayPlane(tilt_deg=10, azimuth_deg=180))
    bad = project(site=HCM, array=ArrayPlane(tilt_deg=30, azimuth_deg=0))
    bg, bb = (build_bom(auto_design(p, CAT), p, CAT) for p in (good, bad))
    assert bg.summary["annual_yield_kwh"] > bb.summary["annual_yield_kwh"]
    assert any("hướng về phía cực" in w for w in bb.warnings)
    assert not any("hướng" in w for w in bg.warnings)


def test_flat_roof_row_pitch_in_summary():
    p = project(site=HCM, layout=Layout(roof_type="flat", modules_per_row=5), array=ArrayPlane())
    bom = build_bom(auto_design(p, CAT), p, CAT)
    assert bom.summary["row_pitch_m"] > 0
    assert bom.summary["tilt_deg"] == solar.analyze(p.site, p.array).tilt


def test_cli_sun(capsys):
    from solardesign.cli import main
    assert main(["sun", "examples/house_hcm_solar.json"]) == 0
    out = capsys.readouterr().out
    assert "Hạ chí" in out and "Đông chí" in out
    assert main(["sun", "examples/house_10kwp.json"]) == 2
