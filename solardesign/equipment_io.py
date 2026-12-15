"""Danh mục thiết bị + giá: tạo file mẫu Excel/CSV, nhập (import) vào Catalog, hoặc nhập tay bằng JSON.

Một bảng duy nhất, mỗi dòng là một thiết bị; cột `loai` quyết định các cột thông số nào được dùng:
  tam_pin | inverter | pin_luu_tru | khac (đồng hồ, CT, ...)
Giá để trống = chưa nhập giá → báo giá đánh dấu "chưa có giá".
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Optional

from .catalog import Catalog
from .models import Battery, Inverter, PVModule

TYPES = {"tam_pin": "module", "inverter": "inverter", "pin_luu_tru": "battery", "khac": "other"}
COLUMNS = [
    ("loai", "Loại: tam_pin / inverter / pin_luu_tru / khac"), ("id", "Mã nội bộ (duy nhất)"), ("hang", "Hãng"),
    ("model", "Model"), ("gia_vnd", "Đơn giá VNĐ (đã gồm VAT)"), ("don_vi", "Đơn vị"),
    # tấm pin
    ("pmax_w", "Công suất Pmax (Wp)"), ("voc", "Voc (V)"), ("isc", "Isc (A)"), ("vmp", "Vmp (V)"), ("imp", "Imp (A)"),
    ("temp_coeff_voc", "Hệ số nhiệt Voc (%/°C, âm)"), ("dai_mm", "Dài (mm)"), ("rong_mm", "Rộng (mm)"), ("nang_kg", "Khối lượng (kg)"),
    # inverter
    ("so_pha", "Số pha (1/3)"), ("pac_kw", "Công suất AC (kW)"), ("max_dc_v", "Vdc tối đa (V)"),
    ("mppt_min_v", "MPPT min (V)"), ("mppt_max_v", "MPPT max (V)"), ("so_mppt", "Số MPPT"),
    ("string_moi_mppt", "String / MPPT"), ("max_isc_mppt_a", "Isc tối đa / MPPT (A)"), ("dien_ap_ac_v", "Điện áp AC (V)"),
    ("hybrid", "Hybrid (1 = có cổng pin)"), ("backup_kw", "Công suất backup (kW)"),
    ("kt_rong_mm", "Inverter: rộng (mm)"), ("kt_cao_mm", "Inverter: cao (mm)"), ("kt_sau_mm", "Inverter: sâu (mm)"),
    # pin lưu trữ
    ("kwh", "Dung lượng danh định (kWh)"), ("kwh_kha_dung", "Dung lượng khả dụng (kWh)"), ("dien_ap_pin_v", "Điện áp pin (V)"),
    ("so_module", "Số module pin"), ("chu_ky", "Số chu kỳ"), ("bao_hanh_nam", "Bảo hành (năm)"),
    ("mod_rong_mm", "Module pin: rộng (mm)"), ("mod_cao_mm", "Module pin: cao (mm)"), ("mod_sau_mm", "Module pin: sâu (mm)"),
    # khác
    ("mo_ta", "Mô tả / thông số (thiết bị khác)"),
]
KEYS = [c[0] for c in COLUMNS]
EXAMPLES = [
    ["tam_pin", "PV620", "Hãng A", "Mono 620", 2675000, "tấm", 620, 54.1, 14.5, 45.4, 13.66, -0.25, 2382, 1134, 32.0],
    ["inverter", "HYB6", "Hãng B", "Hybrid 6K 1P", 23700000, "bộ"] + [""] * 9 + [1, 6, 500, 125, 425, 2, 2, 22, 230, 1, 6, 500, 620, 240],
    ["pin_luu_tru", "BAT16", "Hãng C", "LFP 16kWh", 48300000, "bộ"] + [""] * 23 + [16, 13.4, 51.2, 2, 8000, 10, 600, 300, 360],
    ["khac", "CT1", "Hãng D", "Đồng hồ bám tải / CT", 1980000, "bộ"] + [""] * 32 + ["Chống phát ngược (Zero Export)"],
]


def _num(v, cast=float):
    if v in (None, ""):
        return None
    if isinstance(v, str):
        v = v.strip().replace(" ", "")
        if "," in v and "." not in v:
            v = v.replace(",", ".")
        elif v.count(".") > 1:  # 2.675.000 kiểu VN
            v = v.replace(".", "")
    return cast(float(v)) if cast is int else float(v)


def write_template(path) -> Path:
    path = Path(path)
    rows = [KEYS, [c[1] for c in COLUMNS]] + [r + [""] * (len(KEYS) - len(r)) for r in EXAMPLES]
    if path.suffix.lower() == ".csv":
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(rows)
        return path
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "ThietBi"
    for r in rows:
        ws.append(r)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1B2A56")
    for c in ws[2]:
        c.font = Font(italic=True, color="66758A")
    for i, k in enumerate(KEYS, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(12, min(30, len(k) + 4))
    ws.freeze_panes = "C3"
    note = wb.create_sheet("HuongDan")
    for line in ["Mỗi dòng là một thiết bị. Dòng 2 là chú thích cột, dòng 3 trở đi là ví dụ — xoá và nhập thiết bị của bạn.",
                 "Chỉ điền các cột thông số thuộc loại thiết bị đó, các cột còn lại để trống.",
                 "Giá để trống = chưa nhập giá; báo giá sẽ đánh dấu dòng đó.",
                 "Báo giá chỉ tính THIẾT BỊ, chưa gồm vật tư phụ (khung giàn, cáp, tủ điện, nhân công...)."]:
        note.append([line])
    wb.save(path)
    return path


def _read_rows(path) -> list[dict]:
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
    else:
        from openpyxl import load_workbook
        ws = load_workbook(path, data_only=True)["ThietBi"] if "ThietBi" in load_workbook(path, read_only=True).sheetnames else load_workbook(path, data_only=True).active
        rows = [[("" if c is None else c) for c in r] for r in ws.iter_rows(values_only=True)]
    if not rows:
        raise ValueError("File thiết bị rỗng")
    header = [str(h).strip() for h in rows[0]]
    unknown = [h for h in header if h and h not in KEYS]
    if "loai" not in header or "id" not in header:
        raise ValueError("Thiếu cột 'loai' hoặc 'id' — hãy dùng file mẫu (solardesign equipment-template).")
    out = []
    for r in rows[1:]:
        d = {h: v for h, v in zip(header, r) if h in KEYS}
        if str(d.get("loai", "")).strip() in TYPES:  # bỏ dòng chú thích / dòng trống
            out.append(d)
    return out


def import_equipment(path, currency: str = "VND", base: Optional[Catalog] = None) -> Catalog:
    cat = Catalog(currency=currency)
    if base is not None:
        cat.bos = dict(base.bos)
    errors = []
    for n, d in enumerate(_read_rows(path), 1):
        kind, _id = TYPES[str(d["loai"]).strip()], str(d.get("id", "")).strip()
        try:
            if not _id:
                raise ValueError("thiếu id")
            if any(_id in m for m in (cat.modules, cat.inverters, cat.batteries, cat.others)):
                raise ValueError(f"id '{_id}' bị trùng")
            price = _num(d.get("gia_vnd"))
            hang, model = str(d.get("hang") or "").strip(), str(d.get("model") or "").strip()
            req = lambda k: _need(d, k)
            if kind == "module":
                cat.modules[_id] = PVModule(_id, hang, model, req("pmax_w"), req("voc"), req("isc"), req("vmp"), req("imp"),
                                            req("temp_coeff_voc"), req("dai_mm"), req("rong_mm"), _num(d.get("nang_kg")) or 0.0, price)
            elif kind == "inverter":
                dims = [_num(d.get(k)) for k in ("kt_rong_mm", "kt_cao_mm", "kt_sau_mm")]
                cat.inverters[_id] = Inverter(
                    id=_id, brand=hang, model=model, phases=int(req("so_pha")), pac_kw=req("pac_kw"), max_dc_v=req("max_dc_v"),
                    mppt_min_v=req("mppt_min_v"), mppt_max_v=req("mppt_max_v"), mppt_count=int(req("so_mppt")),
                    strings_per_mppt=int(req("string_moi_mppt")), max_isc_per_mppt_a=req("max_isc_mppt_a"),
                    ac_voltage_v=_num(d.get("dien_ap_ac_v")) or 230.0, price=price, hybrid=str(d.get("hybrid") or "").strip() in ("1", "1.0", "x", "X", "true", "có"),
                    backup_kw=_num(d.get("backup_kw")), dims_mm=dims if all(dims) else None)
            elif kind == "battery":
                md = [_num(d.get(k)) for k in ("mod_rong_mm", "mod_cao_mm", "mod_sau_mm")]
                cat.batteries[_id] = Battery(
                    id=_id, brand=hang, model=model, nominal_kwh=req("kwh"), voltage_v=req("dien_ap_pin_v"),
                    usable_kwh=_num(d.get("kwh_kha_dung")), cycles=_num(d.get("chu_ky"), int), warranty_years=_num(d.get("bao_hanh_nam"), int),
                    weight_kg=_num(d.get("nang_kg")), modules=_num(d.get("so_module"), int) or 1,
                    module_dims_mm=md if all(md) else None, price=price)
            else:
                cat.others[_id] = {"id": _id, "name": f"{hang} {model}".strip(), "spec": str(d.get("mo_ta") or ""),
                                   "unit": str(d.get("don_vi") or "bộ"), "price": price}
        except (ValueError, TypeError) as ex:
            errors.append(f"Dòng thiết bị #{n} ({_id or '?'}): {ex}")
    if errors:
        raise ValueError("Lỗi khi nhập danh mục thiết bị:\n  " + "\n  ".join(errors))
    if not cat.modules or not cat.inverters:
        raise ValueError("Danh mục cần ít nhất 1 tấm pin và 1 inverter.")
    return cat


def _need(d, k):
    v = _num(d.get(k))
    if v is None:
        raise ValueError(f"thiếu cột '{k}'")
    return v


def catalog_to_json(cat: Catalog, path) -> Path:
    from dataclasses import asdict
    data = {"currency": cat.currency, "modules": [asdict(m) for m in cat.modules.values()],
            "inverters": [asdict(i) for i in cat.inverters.values()], "batteries": [asdict(b) for b in cat.batteries.values()],
            "others": list(cat.others.values()), "bos": cat.bos}
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return Path(path)
