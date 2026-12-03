import csv
import json

import pytest

from solardesign.bom import build_bom
from solardesign.catalog import Catalog
from solardesign.cli import main
from solardesign.models import Cabling, Layout, Project, Site, SystemSpec
from solardesign.sizing import DesignError, auto_design, string_limits

CAT = Catalog.load()


def project(**system):
    sp = dict(target_kwp=10, phases=1, module_id="GEN-550")
    sp.update(system)
    return Project("t", Site(tmin_c=18, tmax_c=37, psh=4.8), SystemSpec(**sp), Layout(), Cabling())


def test_string_limits_respect_inverter_window():
    m, inv = CAT.module("GEN-550"), CAT.inverter("GEN-1P-8K")
    lim = string_limits(m, inv, Site(tmin_c=18, tmax_c=37))
    assert lim.n_min <= lim.n_max
    assert lim.n_max * lim.voc_cold <= inv.max_dc_v
    assert lim.n_min * lim.vmp_hot >= inv.mppt_min_v


def test_design_is_electrically_valid():
    d = auto_design(project(), CAT)
    inv, m = d.inverter, d.module
    assert d.string_voc_cold <= inv.max_dc_v
    assert abs(d.kwp - 10) / 10 <= 0.10
    for mppts in d.strings_per_mppt:
        for s in mppts:
            assert s <= inv.strings_per_mppt and s * m.isc <= inv.max_isc_per_mppt_a
    assert sum(sum(x) for x in d.strings_per_mppt) == d.n_strings


def test_three_phase_selection_and_ac_cable_cores():
    d = auto_design(project(target_kwp=100, phases=3, module_id="GEN-620"), CAT)
    assert d.inverter.phases == 3
    bom = build_bom(d, project(target_kwp=100, phases=3, module_id="GEN-620"), CAT)
    assert any("5C" in l.description for l in bom.lines if l.item == "Cáp AC")
    assert any(l.item == "MCCB tổng AC" for l in bom.lines)


def test_wrong_phase_inverter_rejected():
    with pytest.raises(DesignError):
        auto_design(project(phases=3, inverter_id="GEN-1P-8K"), CAT)


def test_bom_quantities_consistent():
    p = project()
    d = auto_design(p, CAT)
    bom = build_bom(d, p, CAT)
    q = {l.item: l.qty for l in bom.lines}
    assert q["Tấm pin PV"] == d.n_modules
    assert q["Đầu nối MC4 (cặp đực/cái)"] == 2 * d.n_strings
    rows = -(-d.n_modules // p.layout.modules_per_row)
    assert q["Kẹp biên"] == 4 * rows


def test_pricing_rollup_from_catalog(tmp_path):
    data = json.loads(open("solardesign/data/catalog.json", encoding="utf-8").read())
    data["modules"][0]["price"] = 100.0
    f = tmp_path / "c.json"
    f.write_text(json.dumps(data))
    cat = Catalog.load(f)
    p = project()
    d = auto_design(p, cat)
    bom = build_bom(d, p, cat)
    assert bom.total == d.n_modules * 100.0


def test_cli_exports_all_formats(tmp_path):
    rc = main(["design", "examples/house_10kwp.json", "-o", str(tmp_path), "-f", "csv", "xlsx", "json", "md"])
    assert rc == 0
    for ext in ("csv", "xlsx", "json", "md"):
        assert (tmp_path / f"house_10kwp_bom.{ext}").stat().st_size > 0
    rows = list(csv.reader(open(tmp_path / "house_10kwp_bom.csv", encoding="utf-8-sig")))
    assert rows[0][2] == "Vật tư" and len(rows) > 15
    from openpyxl import load_workbook
    assert load_workbook(tmp_path / "house_10kwp_bom.xlsx").sheetnames[0] == "BOM"
