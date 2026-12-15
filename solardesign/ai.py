"""Nhờ Claude phân tích thông số + bản vẽ nhà và đề xuất phương án kỹ thuật & bố trí.

Claude ĐỀ XUẤT (chọn thiết bị trong danh mục, số tấm/string, bố trí mái, kích thước phòng thiết bị);
phần mềm KIỂM TRA lại bằng tính toán (dải string, Voc lạnh, MPPT, dòng, sụt áp...) rồi dựng 3D/báo giá/hồ sơ.
Dữ liệu gửi đi: toạ độ, hướng, ghi chú, danh mục thiết bị (thông số, KHÔNG gồm giá) và các file đính kèm. Không gửi tên/SĐT khách.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
from pathlib import Path
from typing import Optional

from .catalog import Catalog
from .models import Building, EquipmentRoom, Layout, Project
from .sizing import string_limits

MODEL = os.environ.get("SOLARDESIGN_MODEL", "claude-opus-5-5")
MAX_ATTACH_BYTES = 28 * 1024 * 1024  # giới hạn request ~32 MB
IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


class AiError(RuntimeError):
    pass


def _nullable(t):
    return {"anyOf": [{"type": t}, {"type": "null"}]}


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


PLAN = _obj({
    "variant": {"type": "string", "enum": ["storage", "no_storage"]},
    "option": {"type": "integer"}, "option_name": {"type": "string"},
    "module_id": {"type": "string"}, "inverter_id": {"type": "string"},
    "battery_id": _nullable("string"), "battery_qty": {"type": "integer"},
    "total_modules": {"type": "integer"}, "modules_per_string": {"type": "integer"}, "n_strings": {"type": "integer"},
    "other_equipment": {"type": "array", "items": _obj({"id": {"type": "string"}, "qty": {"type": "integer"}})},
    "rationale": {"type": "string"},
})
SCHEMA = _obj({
    "summary": {"type": "string"},
    "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    "questions": {"type": "array", "items": {"type": "string"}},
    "warnings": {"type": "array", "items": {"type": "string"}},
    "building": _obj({
        "shape": {"type": "string", "enum": ["gable", "flat"]}, "length_m": {"type": "number"}, "width_m": {"type": "number"},
        "wall_height_m": {"type": "number"}, "pitch_deg": _nullable("number"), "pv_azimuth_deg": _nullable("number"),
        "source": {"type": "string"}}),
    "layout": _obj({
        "roof_type": {"type": "string", "enum": ["tile", "metal_sheet", "flat"]},
        "orientation": {"type": "string", "enum": ["portrait", "landscape"]}, "modules_per_row": {"type": "integer"},
        "ridge_margin_m": {"type": "number"}, "eave_margin_m": {"type": "number"}, "side_margin_m": {"type": "number"}}),
    "room": _obj({"width_m": {"type": "number"}, "depth_m": {"type": "number"}, "height_m": {"type": "number"},
                  "location": {"type": "string"}}),
    "plans": {"type": "array", "items": PLAN},
})

SYSTEM = """Bạn là kỹ sư thiết kế điện mặt trời mái nhà tại Việt Nam, làm việc cho một công ty lắp đặt. \
Nhiệm vụ: từ thông số công trình và bản vẽ đính kèm, đề xuất phương án kỹ thuật và bố trí để công ty báo giá cho khách.

Quy tắc bắt buộc:
- Chỉ chọn thiết bị có trong DANH MỤC THIẾT BỊ (dùng đúng `id`). Không bịa thiết bị, không bịa thông số.
- Mỗi loại phương án (`storage`/`no_storage`) đề xuất đúng `N_PHUONG_AN` lựa chọn BOM khác nhau, đánh `option` = 1..N và `option_name` ngắn (vd "Tiết kiệm", "Cân bằng", "Dự phòng cao"). Các lựa chọn phải khác nhau thật sự về cấu hình (số tấm / inverter / dung lượng pin) theo nhu cầu khách (điện tiêu thụ, ngân sách, nhu cầu dự phòng) và `rationale` nêu rõ khác biệt, ưu/nhược. Option 1 = phương án Claude khuyến nghị nhất.
- Nếu NGƯỜI DÙNG ĐÃ CHỌN CỐ ĐỊNH tấm pin / inverter / pin lưu trữ (mục RÀNG BUỘC THIẾT BỊ) thì mọi lựa chọn phải dùng đúng thiết bị đó; chỉ thay đổi những phần chưa chốt.
- Đề xuất các phương án: `storage` (hybrid có pin lưu trữ) và `no_storage` (hoà lưới Zero Export). Nếu người dùng chỉ yêu cầu một phương án, vẫn trả đủ phần được yêu cầu và bỏ phần còn lại khỏi `plans`.
- Số tấm/string phải nằm trong dải cho phép ở BẢNG GIỚI HẠN STRING (đã tính từ Voc lạnh, Vmp nóng/lạnh và cửa sổ MPPT). `total_modules` = `modules_per_string` × `n_strings`.
- Bố trí tấm trên mái dốc: đọc kích thước mái từ bản vẽ; chừa cách nóc/mép theo `layout`; kiểm tra số hàng × số tấm mỗi hàng lọt trong mặt mái hướng PV. Ghi rõ mặt mái nào đặt pin.
- Phòng/khu đặt inverter + pin: ghi kích thước thực nếu đọc được từ bản vẽ; nếu bản vẽ không có thì dùng mặc định 3,0 × 2,4 × 3,0 m và NÊU RÕ trong `warnings`. Chọn nơi thông thoáng, có mái che, gần tủ điện tổng, không chặn lối thoát nạn.
- Khi bản vẽ thiếu hoặc mâu thuẫn (kích thước, hướng, vị trí đặt thiết bị, kết cấu mái), KHÔNG đoán: đặt giá trị hợp lý nhất vào các trường, hạ `confidence`, và ghi câu hỏi cụ thể vào `questions`.
- `building.source` nói số liệu lấy từ đâu (trang/ảnh nào, hay người dùng nhập, hay ước lượng).
- Viết `summary`, `warnings`, `questions`, `rationale` bằng tiếng Việt, ngắn gọn, nêu số liệu cụ thể. Kết quả sẽ được kỹ sư của công ty kiểm tra trước khi gửi khách."""


def _limits_table(project: Project, catalog: Catalog) -> list:
    rows = []
    for m in catalog.modules.values():
        for inv in catalog.inverters.values():
            try:
                lim = string_limits(m, inv, project.site)
                rows.append({"module_id": m.id, "inverter_id": inv.id,
                             "modules_per_string_min": lim.n_min, "modules_per_string_max": lim.n_max})
            except Exception as ex:  # noqa: BLE001 — chỉ để báo cho model biết cặp không ghép được
                rows.append({"module_id": m.id, "inverter_id": inv.id, "error": str(ex)})
    return rows


def catalog_for_prompt(catalog: Catalog) -> dict:
    """Thông số thiết bị gửi cho Claude — cố ý KHÔNG có giá."""
    return {
        "modules": [{"id": m.id, "name": m.label, "pmax_w": m.pmax_w, "voc": m.voc, "isc": m.isc, "vmp": m.vmp, "imp": m.imp,
                     "temp_coeff_voc_pct": m.temp_coeff_voc, "size_mm": [m.length_mm, m.width_mm]} for m in catalog.modules.values()],
        "inverters": [{"id": i.id, "name": i.label, "hybrid": i.hybrid, "phases": i.phases, "pac_kw": i.pac_kw,
                       "max_dc_v": i.max_dc_v, "mppt_v": [i.mppt_min_v, i.mppt_max_v], "mppt_count": i.mppt_count,
                       "strings_per_mppt": i.strings_per_mppt, "max_isc_per_mppt_a": i.max_isc_per_mppt_a,
                       "dims_mm": i.dims_mm} for i in catalog.inverters.values()],
        "batteries": [{"id": b.id, "name": b.label, "nominal_kwh": b.nominal_kwh, "usable_kwh": b.usable_kwh, "voltage_v": b.voltage_v,
                       "modules": b.modules, "module_dims_mm": b.module_dims_mm} for b in catalog.batteries.values()],
        "other_equipment": [{"id": o["id"], "name": o["name"], "spec": o.get("spec", "")} for o in catalog.others.values()],
    }


def load_attachment(path) -> dict:
    """File → content block (PDF hoặc ảnh). CAD (dwg/dxf) cần xuất ra PDF trước."""
    p = Path(path)
    mt = mimetypes.guess_type(p.name)[0] or ""
    data = p.read_bytes()
    return attachment_block(p.name, mt, data)


def attachment_block(name: str, media_type: str, data: bytes) -> dict:
    if media_type == "application/pdf":
        kind = "document"
    elif media_type in IMAGE_TYPES:
        kind = "image"
    else:
        raise AiError(f"'{name}': định dạng {media_type or 'không rõ'} chưa hỗ trợ. Dùng PDF hoặc ảnh PNG/JPG/WEBP (bản vẽ CAD hãy xuất ra PDF).")
    return {"type": kind, "source": {"type": "base64", "media_type": media_type, "data": base64.standard_b64encode(data).decode()},
            "_name": name, "_size": len(data)}


def catalog_listing(catalog: Catalog) -> dict:
    """Danh sách thiết bị (id, tên, thông số chính) cho app chọn — KHÔNG có giá."""
    return {
        "modules": [{"id": m.id, "name": m.label, "spec": f"{m.pmax_w:.0f} Wp"} for m in catalog.modules.values()],
        "inverters": [{"id": i.id, "name": i.label, "spec": f"{i.pac_kw:g} kW · {i.phases} pha · {'hybrid' if i.hybrid else 'hoà lưới'}"}
                      for i in catalog.inverters.values()],
        "batteries": [{"id": b.id, "name": b.label, "spec": f"{b.nominal_kwh:g} kWh"} for b in catalog.batteries.values()],
    }


def build_request(project: Project, catalog: Catalog, attachments: list, notes: str = "", want: str = "both",
                  prefs: Optional[dict] = None, n_options: int = 1) -> dict:
    n_options = max(1, min(3, int(n_options or 1)))
    prefs = {k: v for k, v in (prefs or {}).items() if v and k in ("module_id", "inverter_id", "battery_id")}
    total = sum(a.get("_size", 0) for a in attachments)
    if total > MAX_ATTACH_BYTES:
        raise AiError(f"Tệp đính kèm tổng {total / 1e6:.1f} MB vượt giới hạn {MAX_ATTACH_BYTES / 1e6:.0f} MB; hãy giảm dung lượng hoặc tách bớt.")
    site, arr, bld, eco = project.site, project.array, project.building, project.economics
    facts = {
        "toa_do": {"lat": site.lat, "lon": site.lon},
        "khi_hau": {"psh_kwh_m2_ngay": site.psh, "tmin_thiet_ke_c": site.tmin_c, "tmax_thiet_ke_c": site.tmax_c},
        "huong_mat_pv_do_la_ban_0_bac_180_nam": arr.azimuth_deg, "do_doc_mai_do": arr.tilt_deg,
        "loai_mai": project.layout.roof_type, "so_pha": project.system.phases,
        "dien_tieu_thu_kwh_thang": eco.monthly_consumption_kwh,
        "kich_thuoc_nguoi_dung_nhap": ({"dai_m": bld.length_m, "rong_m": bld.width_m, "cao_tuong_m": bld.wall_height_m, "hinh_dang": bld.shape} if bld else None),
        "phuong_an_can_de_xuat": {"both": ["storage", "no_storage"], "storage": ["storage"], "no_storage": ["no_storage"]}[want],
        "so_lua_chon_BOM_moi_phuong_an": n_options,
        "RANG_BUOC_THIET_BI_nguoi_dung_da_chon": prefs or None,
    }
    text = ("THÔNG SỐ CÔNG TRÌNH (json):\n" + json.dumps(facts, ensure_ascii=False, indent=1)
            + "\n\nDANH MỤC THIẾT BỊ (json):\n" + json.dumps(catalog_for_prompt(catalog), ensure_ascii=False, indent=1)
            + "\n\nBẢNG GIỚI HẠN STRING (đã tính theo khí hậu công trình):\n" + json.dumps(_limits_table(project, catalog), ensure_ascii=False)
            + ("\n\nGHI CHÚ CỦA NGƯỜI DÙNG:\n" + notes if notes else "")
            + "\n\nCác file bản vẽ/ảnh đính kèm ở trên (nếu có). Hãy phân tích và trả kết quả đúng schema.")
    blocks = [{k: v for k, v in a.items() if not k.startswith("_")} for a in attachments]
    blocks.append({"type": "text", "text": text})
    return {"model": MODEL, "max_tokens": 32000, "system": SYSTEM.replace("N_PHUONG_AN", str(n_options)), "thinking": {"type": "adaptive"},
            "output_config": {"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
            "messages": [{"role": "user", "content": blocks}]}


def analyze(project: Project, catalog: Catalog, attachments: Optional[list] = None, notes: str = "", want: str = "both",
            client=None, prefs: Optional[dict] = None, n_options: int = 1) -> dict:
    """Gọi Claude và trả về kết quả đã kiểm tra cấu trúc. Khoá API lấy từ môi trường (ANTHROPIC_API_KEY hoặc `ant auth login`)."""
    req = build_request(project, catalog, attachments or [], notes, want, prefs, n_options)
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    try:
        with client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **req) as stream:
            msg = stream.get_final_message()
    except Exception as ex:  # noqa: BLE001
        raise AiError(f"Gọi Claude thất bại: {ex}") from ex
    if msg.stop_reason == "refusal":
        raise AiError("Claude từ chối xử lý yêu cầu này (stop_reason=refusal).")
    if msg.stop_reason == "max_tokens":
        raise AiError("Phản hồi bị cắt do hết max_tokens; thử giảm số/độ phức tạp của bản vẽ.")
    text = next((b.text for b in msg.content if b.type == "text"), None)
    if not text:
        raise AiError("Claude không trả nội dung văn bản.")
    try:
        result = json.loads(text)
    except json.JSONDecodeError as ex:
        raise AiError(f"Kết quả không phải JSON hợp lệ: {ex}") from ex
    check_result(result, catalog, want, prefs)
    return result


def check_result(r: dict, catalog: Catalog, want: str = "both", prefs: Optional[dict] = None) -> None:
    """Kiểm tra tham chiếu thiết bị và tính nhất quán; ném AiError nếu AI bịa thiết bị."""
    errs = []
    for k in SCHEMA["required"]:
        if k not in r:
            errs.append(f"thiếu '{k}'")
    prefs = {k: v for k, v in (prefs or {}).items() if v}
    seen = set()
    for p in r.get("plans", []):
        v = p.get("variant")
        key = (v, p.get("option", 1))
        if key in seen:
            errs.append(f"{v}: trùng option {key[1]}")
        seen.add(key)
        for pk, fld in (("module_id", "module_id"), ("inverter_id", "inverter_id"), ("battery_id", "battery_id")):
            if pk in prefs and (v == "storage" or pk != "battery_id") and p.get(fld) != prefs[pk]:
                errs.append(f"{v}#{key[1]}: người dùng đã chọn {pk}={prefs[pk]} nhưng Claude dùng '{p.get(fld)}'")
        if p.get("module_id") not in catalog.modules:
            errs.append(f"{v}: tấm pin '{p.get('module_id')}' không có trong danh mục")
        if p.get("inverter_id") not in catalog.inverters:
            errs.append(f"{v}: inverter '{p.get('inverter_id')}' không có trong danh mục")
        if v == "storage" and p.get("battery_id") not in catalog.batteries:
            errs.append(f"{v}: pin '{p.get('battery_id')}' không có trong danh mục")
        for eq in p.get("other_equipment", []):
            if eq["id"] not in catalog.others:
                errs.append(f"{v}: thiết bị '{eq['id']}' không có trong danh mục")
        if p.get("modules_per_string", 0) * p.get("n_strings", 0) != p.get("total_modules"):
            errs.append(f"{v}: total_modules ≠ modules_per_string × n_strings")
    need = {"both": {"storage", "no_storage"}, "storage": {"storage"}, "no_storage": {"no_storage"}}[want]
    got = {p.get("variant") for p in r.get("plans", [])}
    if need - got:
        errs.append(f"thiếu phương án: {sorted(need - got)}")
    if errs:
        raise AiError("Kết quả của Claude không hợp lệ:\n  " + "\n  ".join(errs))


def apply_result(project: Project, catalog: Catalog, r: dict) -> Project:
    """Đưa đề xuất của Claude vào project (building, layout, room, variants). Phần mềm sau đó tự kiểm tra lại khi thiết kế."""
    vs = {p["variant"] for p in r["plans"]}
    check_result(r, catalog, want="both" if len(vs) > 1 else next(iter(vs), "both"))
    b, lay, room = r["building"], r["layout"], r["room"]
    project.building = Building(length_m=b["length_m"], width_m=b["width_m"], wall_height_m=b["wall_height_m"], shape=b["shape"],
                                pitch_deg=b["pitch_deg"], ridge_margin_m=lay["ridge_margin_m"], eave_margin_m=lay["eave_margin_m"],
                                side_margin_m=lay["side_margin_m"])
    project.layout = Layout(roof_type=lay["roof_type"], orientation=lay["orientation"], modules_per_row=lay["modules_per_row"],
                            foot_spacing_m=project.layout.foot_spacing_m)
    if project.array.azimuth_deg is None and b.get("pv_azimuth_deg") is not None:
        project.array.azimuth_deg = b["pv_azimuth_deg"]
    if project.array.tilt_deg is None and b.get("pitch_deg") is not None:
        project.array.tilt_deg = b["pitch_deg"]
    project.room = EquipmentRoom(width_m=room["width_m"], depth_m=room["depth_m"], height_m=room["height_m"], location=room["location"])
    project.variants = {}
    options: dict = {}
    for p in sorted(r["plans"], key=lambda q: q.get("option", 1)):
        m, inv = catalog.modules[p["module_id"]], catalog.inverters[p["inverter_id"]]
        spec = {"target_kwp": round(p["total_modules"] * m.pmax_w / 1000, 3), "phases": inv.phases, "module_id": m.id,
                "inverter_id": inv.id, "zero_export": True, "modules_per_string": p["modules_per_string"], "n_strings": p["n_strings"]}
        if p["variant"] == "storage":
            bat = catalog.batteries[p["battery_id"]]
            spec.update(battery_id=bat.id, battery_qty=max(1, p["battery_qty"]), storage_kwh=bat.nominal_kwh * max(1, p["battery_qty"]))
        if p["other_equipment"]:
            spec["other_equipment"] = p["other_equipment"]
        opt = int(p.get("option", 1))
        options.setdefault(p["variant"], {})[str(opt)] = {"name": p.get("option_name") or f"Phương án {opt}", "spec": spec,
                                                           "rationale": p["rationale"]}
        project.variants.setdefault(p["variant"], spec)  # mặc định = lựa chọn đầu (option nhỏ nhất)
    project.meta["options"] = options
    project.meta = dict(project.meta, ai={"model": MODEL, "summary": r["summary"], "confidence": r["confidence"],
                                          "questions": r["questions"], "warnings": r["warnings"], "source": b["source"],
                                          "rationale": {p["variant"]: p["rationale"] for p in r["plans"]}})
    return project
