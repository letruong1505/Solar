import json
import threading
import urllib.request
import zipfile
import io
from types import SimpleNamespace

import pytest

from solardesign import ai
from solardesign.catalog import Catalog
from solardesign.equipment_io import import_equipment, write_template
from solardesign.equip_quote import equipment_quote
from solardesign.package import build_package, design_variants
from solardesign.project_io import load_project, project_from_dict, project_to_dict
from solardesign.server import make_handler

RESULT = {
    "summary": "Mái ngói 2 phía 17,4×7,5 m, đặt pin ở mặt Tây Nam.", "confidence": "medium",
    "questions": ["Vị trí đặt inverter: sân giặt hay cạnh tủ điện tổng?"], "warnings": ["Chưa có bản vẽ phòng thiết bị, dùng 3,0×2,4 m."],
    "building": {"shape": "gable", "length_m": 17.4, "width_m": 7.5, "wall_height_m": 3.9, "pitch_deg": 32, "pv_azimuth_deg": 225, "source": "Mặt cắt A-A"},
    "layout": {"roof_type": "tile", "orientation": "landscape", "modules_per_row": 5, "ridge_margin_m": 0.5, "eave_margin_m": 0.5, "side_margin_m": 0.5},
    "room": {"width_m": 3.0, "depth_m": 2.4, "height_m": 3.0, "location": "Sân giặt P.10"},
    "plans": [
        {"variant": "storage", "module_id": "GEN-620", "inverter_id": "GEN-1P-6K-HYB", "battery_id": "CFE-16", "battery_qty": 1,
         "total_modules": 10, "modules_per_string": 5, "n_strings": 2, "other_equipment": [], "rationale": "10 tấm = 6,2 kWp, DC/AC 1,03."},
        {"variant": "no_storage", "module_id": "GEN-620", "inverter_id": "GEN-1P-5K", "battery_id": None, "battery_qty": 0,
         "total_modules": 7, "modules_per_string": 7, "n_strings": 1, "other_equipment": [], "rationale": "7 tấm = 4,34 kWp."},
    ],
}


class FakeClient:
    """Thay Anthropic client: ghi lại request, trả JSON cố định."""
    def __init__(self, result=RESULT, stop="end_turn"):
        self.calls, self.result, self.stop = [], result, stop
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kw):
        self.calls.append(kw)
        msg = SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type="text", text=json.dumps(self.result))])
        class Ctx:
            def __enter__(s): return SimpleNamespace(get_final_message=lambda: msg)
            def __exit__(s, *a): return False
        return Ctx()


def proj():
    p = load_project("examples/an_house_bac.json")
    p.site.tmin_c, p.site.tmax_c, p.site.psh = 4.0, 43.2, 3.94
    p.variants, p.building, p.room = {}, None, None
    return p


def test_analyze_applies_and_verifies():
    cat, p = Catalog.load(), proj()
    fc = FakeClient()
    r = ai.analyze(p, cat, [ai.attachment_block("mat-bang.pdf", "application/pdf", b"%PDF-1.4 x")], "ghi chú", client=fc)
    ai.apply_result(p, cat, r)
    assert p.variants["storage"]["n_strings"] == 2 and p.variants["storage"]["battery_id"] == "CFE-16"
    assert p.building.length_m == 17.4 and p.room.location == "Sân giặt P.10" and p.meta["ai"]["questions"]
    designs, _ = design_variants(p, cat)  # phần mềm kiểm tra lại bằng tính toán
    assert (designs["storage"].n_modules, designs["no_storage"].n_modules) == (10, 7)
    call = fc.calls[0]
    assert call["model"] == "claude-opus-5-5" and call["fallbacks"] == "default"
    assert call["messages"][0]["content"][0]["type"] == "document"


def test_prompt_has_no_prices_or_customer_name():
    cat = Catalog.load()
    cat.modules["GEN-620"] = cat.modules["GEN-620"].__class__(**{**cat.modules["GEN-620"].__dict__, "price": 999111})
    p = proj()
    req = ai.build_request(p, cat, [], "x")
    body = json.dumps(req, ensure_ascii=False)
    assert "999111" not in body and "Anh Bắc" not in body and p.customer.address not in body


def test_ai_cannot_invent_equipment():
    bad = json.loads(json.dumps(RESULT))
    bad["plans"][0]["inverter_id"] = "KHONG-CO"
    with pytest.raises(ai.AiError, match="không có trong danh mục"):
        ai.analyze(proj(), Catalog.load(), [], client=FakeClient(bad))


def test_refusal_and_unsupported_attachment():
    with pytest.raises(ai.AiError, match="refusal"):
        ai.analyze(proj(), Catalog.load(), [], client=FakeClient(stop="refusal"))
    with pytest.raises(ai.AiError, match="CAD"):
        ai.attachment_block("a.dwg", "application/acad", b"x")


def test_wrong_string_config_rejected_by_software():
    cat, p = Catalog.load(), proj()
    bad = json.loads(json.dumps(RESULT))
    bad["plans"][0].update(modules_per_string=12, n_strings=1, total_modules=12)
    ai.apply_result(p, cat, bad)
    from solardesign.sizing import DesignError
    with pytest.raises(DesignError, match="ngoài dải"):
        design_variants(p, cat)


def test_equipment_import_quote_and_package(tmp_path):
    tpl = write_template(tmp_path / "tb.xlsx")
    cat = import_equipment(tpl)
    # đổi sang id mẫu để khớp kết quả AI: dùng catalog mẫu + giá nhập tay
    base = Catalog.load()
    base.modules["GEN-620"] = base.modules["GEN-620"].__class__(**{**base.modules["GEN-620"].__dict__, "price": 2_675_000})
    base.inverters["GEN-1P-6K-HYB"] = base.inverters["GEN-1P-6K-HYB"].__class__(**{**base.inverters["GEN-1P-6K-HYB"].__dict__, "price": 23_700_000})
    base.batteries["CFE-16"] = base.batteries["CFE-16"].__class__(**{**base.batteries["CFE-16"].__dict__, "price": 48_300_000})
    base.others["CT1"] = cat.others["CT1"]
    p = proj()
    res = json.loads(json.dumps(RESULT))
    res["plans"][0]["other_equipment"] = [{"id": "CT1", "qty": 1}]
    ai.apply_result(p, base, res)
    designs, _ = design_variants(p, base)
    q = equipment_quote(p, base, designs["storage"], "storage")
    assert q.total == 10 * 2_675_000 + 23_700_000 + 48_300_000 + 1_980_000
    qn = equipment_quote(p, base, designs["no_storage"], "no_storage")
    assert qn.unverified  # inverter on-grid chưa nhập giá → bị đánh dấu
    out = build_package(p, tmp_path / "o", base, pdf=False, quote_mode="equipment")
    html = (tmp_path / "o" / "04-Bao-gia.html").read_text(encoding="utf-8")
    assert "BẢNG BÁO GIÁ THIẾT BỊ" in html and "CHƯA gồm vật tư phụ" in html
    assert "Phân tích" in (tmp_path / "o" / "01-Ho-so-ky-thuat.html").read_text(encoding="utf-8")


def test_server_flow(tmp_path):
    from http.server import ThreadingHTTPServer
    cat = Catalog.load()
    H = make_handler(cat, "tok", analyzer=lambda *a, **k: json.loads(json.dumps(RESULT)))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    def post(path, obj, tok="tok"):
        rq = urllib.request.Request(base + path, json.dumps(obj).encode(), {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
        return urllib.request.urlopen(rq)
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            post("/api/analyze", {}, tok="sai")
        assert e.value.code == 401
        pd = project_to_dict(proj())
        jid = json.loads(post("/api/analyze", {"project": pd, "notes": "x"}).read())["job_id"]
        import time
        for _ in range(100):
            rq = urllib.request.Request(base + "/api/jobs/" + jid, headers={"Authorization": "Bearer tok"})
            r = json.loads(urllib.request.urlopen(rq).read())
            if r["status"] != "running":
                break
            time.sleep(0.05)
        assert r["status"] == "done" and r["stage"] == "done"
        assert r["verification"]["storage"]["ok"] and r["verification"]["storage"]["modules"] == 10
        assert r["verification"]["no_storage"]["strings"] == "1 x 7"
        assert r["project"]["variants"]["storage"]["inverter_id"] == "GEN-1P-6K-HYB"
        z = zipfile.ZipFile(io.BytesIO(post("/api/package", {"project": r["project"], "quote_mode": "pricebook"}).read()))
        assert "04-Bao-gia.html" in z.namelist() and "canh-bao.txt" in z.namelist()
    finally:
        httpd.shutdown()


def test_multi_options_and_choice():
    import copy
    from solardesign.server import verify, apply_choice
    cat, p = Catalog.load(), proj()
    r = copy.deepcopy(RESULT)
    r["plans"][0].update(option=1, option_name="Cân bằng")
    r["plans"][1].update(option=1, option_name="Tiết kiệm")
    alt = copy.deepcopy(r["plans"][1]); alt.update(option=2, option_name="Mở rộng", total_modules=6, modules_per_string=6, n_strings=1)
    r["plans"].append(alt)
    fc = FakeClient(r)
    out = ai.analyze(p, cat, [], prefs={"module_id": "GEN-620"}, n_options=2, client=fc)
    assert "N_PHUONG_AN" not in fc.calls[0]["system"] and "`2` lựa chọn" in fc.calls[0]["system"]
    ai.apply_result(p, cat, out)
    assert set(p.meta["options"]["no_storage"]) == {"1", "2"}
    ver = verify(p, cat)
    assert {"storage", "no_storage", "no_storage#1", "no_storage#2"} <= set(ver) and ver["no_storage#2"]["ok"], ver
    apply_choice(p, {"no_storage": 2})
    assert p.variants["no_storage"]["n_strings"] == 1 and p.variants["no_storage"]["modules_per_string"] == 6
    with pytest.raises(ValueError):
        apply_choice(p, {"no_storage": 9})


def test_prefs_enforced():
    cat = Catalog.load()
    bad = copy_result = json.loads(json.dumps(RESULT))
    with pytest.raises(ai.AiError, match="đã chọn"):
        ai.analyze(proj(), cat, [], prefs={"inverter_id": "GEN-1P-5K"}, client=FakeClient(bad))


def test_catalog_listing_has_no_price():
    d = ai.catalog_listing(Catalog.load())
    assert d["modules"] and d["inverters"] and d["batteries"]
    assert "price" not in json.dumps(d)
