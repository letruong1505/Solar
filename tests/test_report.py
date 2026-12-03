import shutil
from pathlib import Path

import pytest

from solardesign import report, solar
from solardesign.bom import build_bom
from solardesign.catalog import Catalog
from solardesign.climate import resolve_site
from solardesign.models import ArrayPlane, Layout
from solardesign.project_io import load_project
from solardesign.sizing import auto_design

CAT = Catalog.load()
FIX = Path(__file__).parent / "fixtures" / "nasa_hcm_2021_2023.json"


def make(example, tmp_path, **site_over):
    p = load_project(example)
    p.site = resolve_site(p.site, end_year=2023, years=3, http_get=lambda u: FIX.read_text(), cache_dir=tmp_path)
    d = auto_design(p, CAT)
    bom = build_bom(d, p, CAT)
    return p, d, bom, solar.analyze(p.site, p.array)


def test_report_sections_and_numbers(tmp_path):
    p, d, bom, rep = make("examples/house_auto_climate.json", tmp_path)
    h = report.build_report(p, d, bom, rep)
    for sec in ("1. Vị trí", "2. Khí hậu", "3. Phân tích vị trí mặt trời", "4. Thiết kế điện", "5. Sản lượng", "6. Danh mục vật tư", "7. Giả định"):
        assert sec in h
    assert f"{d.n_modules} tấm" in h and f"{bom.summary['annual_yield_kwh']:,}" in h
    assert h.count("<svg") == 4  # PSH tháng, quỹ đạo mặt trời, cửa sổ string, sản lượng tháng
    assert "KHÔNG ĐẠT" not in h and "ĐẠT" in h
    assert "mái tôn" in h and "metal_sheet" not in h.split("<h2>6.")[0]
    assert "NASA POWER" in h


def test_report_without_coordinates_still_builds():
    p = load_project("examples/house_10kwp.json")  # nhập tay, không toạ độ
    d = auto_design(p, CAT)
    h = report.build_report(p, d, build_bom(d, p, CAT), None)
    assert "Chưa nhập" in h and "3. Phân tích vị trí mặt trời" not in h and "<svg" in h


def test_report_flags_failed_check_and_escapes_html(tmp_path):
    p, d, bom, rep = make("examples/house_auto_climate.json", tmp_path)
    p.name = "<script>alert(1)</script> & Co"
    d.inverter = type(d.inverter)(**{**d.inverter.__dict__, "max_dc_v": 300})  # ép vi phạm
    h = report.build_report(p, d, bom, rep)
    assert "<script>" not in h and "&lt;script&gt;" in h
    assert "KHÔNG ĐẠT" in h


def test_flat_roof_report_has_row_pitch(tmp_path):
    p, d, bom, rep = make("examples/house_auto_climate.json", tmp_path)
    p.layout = Layout(roof_type="flat", modules_per_row=5)
    p.array = ArrayPlane()
    rep = solar.analyze(p.site, p.array)
    bom = build_bom(d, p, CAT)
    assert "Khoảng cách giữa các hàng" in report.build_report(p, d, bom, rep)


@pytest.mark.skipif(report._chrome() is None, reason="không có Chrome/Chromium")
def test_pdf_generation(tmp_path):
    p, d, bom, rep = make("examples/house_auto_climate.json", tmp_path)
    html = tmp_path / "r.html"
    html.write_text(report.build_report(p, d, bom, rep), encoding="utf-8")
    pdf = report.html_to_pdf(html, tmp_path / "r.pdf")
    assert pdf.read_bytes()[:5] == b"%PDF-" and pdf.stat().st_size > 20_000


def test_pdf_without_browser_gives_clear_error(monkeypatch, tmp_path):
    monkeypatch.setattr(report, "_chrome", lambda: None)
    with pytest.raises(RuntimeError, match="Chrome"):
        report.html_to_pdf(tmp_path / "a.html", tmp_path / "a.pdf")
