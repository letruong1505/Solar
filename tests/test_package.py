import json
import shutil

import pytest

from solardesign.catalog import Catalog
from solardesign.package import build_package
from solardesign.project_io import load_project, variant_project
from solardesign import threed
from solardesign.sizing import auto_design


def manual(p):
    """Nhập tay khí hậu để test không phụ thuộc mạng."""
    p.site.tmin_c, p.site.tmax_c, p.site.psh = 4.0, 43.2, 3.94
    return p


@pytest.fixture(scope="module")
def pkg(tmp_path_factory):
    p = manual(load_project("examples/an_house_bac.json"))
    out = tmp_path_factory.mktemp("pkg")
    return build_package(p, out, Catalog.load(), pdf=False), out, p


def test_files_and_content(pkg):
    res, out, _ = pkg
    names = {f.name for f in out.iterdir()}
    for n in ("01-Ho-so-ky-thuat.html", "02-3D-Bo-tri-Pin-Inverter-PCCC.html", "03-3D-Pin-tren-mai.html",
              "04-Bao-gia.html", "04-Bao-gia-co-luu-tru.xlsx", "04-Bao-gia-khong-luu-tru.xlsx", "index.html"):
        assert n in names
    three = (out / "02-3D-Bo-tri-Pin-Inverter-PCCC.html").read_text(encoding="utf-8")
    assert "cdnjs" not in three and "WebGLRenderer" in three  # three.js nhúng sẵn, chạy offline
    assert "140.480.000" in (out / "04-Bao-gia.html").read_text(encoding="utf-8")
    assert any("GIẢ ĐỊNH" in w for w in res["warnings"])


def test_designs_match_user_plans(pkg):
    res, _, _ = pkg
    assert res["designs"]["storage"].n_modules == 10 and res["designs"]["storage"].inverter.hybrid
    assert res["designs"]["no_storage"].n_modules == 7 and not res["designs"]["no_storage"].inverter.hybrid


def test_roof_panel_layout_fits_gable():
    p = load_project("examples/an_house_bac.json")
    p.layout.orientation = "landscape"
    cat = Catalog.load()
    mod = cat.module("GEN-620")
    panels, warns, info = threed._layout_panels(p, mod, 10, 32, p.site.lat)
    assert len(panels) == 10 and not warns and info["rows"] == 2
    # dàn pin tâm đối xứng quanh nóc, mọi tấm nằm dưới nóc
    ridge = p.building.wall_height_m + p.building.width_m / 2 * 0.6249
    assert all(pp["y"] < ridge + 0.2 for pp in panels)


def test_overflow_warns():
    p = load_project("examples/an_house_bac.json")
    p.building.length_m = 4
    _, warns, _ = threed._layout_panels(p, Catalog.load().module("GEN-620"), 10, 32, p.site.lat)
    assert warns


def test_hybrid_filter():
    p = manual(load_project("examples/an_house_bac.json"))
    cat = Catalog.load()
    for st, hyb in (("storage", True), ("no_storage", False)):
        vp = variant_project(p, st)
        assert auto_design(vp, cat).inverter.hybrid == hyb
