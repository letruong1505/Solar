from __future__ import annotations

import csv
import json
from pathlib import Path

from .bom import BomResult

HEADERS = ["STT", "Hạng mục", "Vật tư", "Mô tả / quy cách", "SL", "ĐVT", "Đơn giá", "Thành tiền", "Ghi chú"]


def _rows(bom: BomResult):
    for i, l in enumerate(bom.lines, 1):
        qty = int(l.qty) if float(l.qty).is_integer() else l.qty
        yield [i, l.category, l.item, l.description, qty, l.unit,
               "" if l.unit_price is None else l.unit_price,
               "" if l.total is None else l.total, l.notes]


def to_csv(bom: BomResult, path) -> Path:
    path = Path(path)
    with path.open("w", newline="", encoding="utf-8-sig") as f:  # BOM để Excel đọc đúng tiếng Việt
        w = csv.writer(f)
        w.writerow(HEADERS)
        w.writerows(_rows(bom))
        if bom.total is not None:
            w.writerow(["", "", "", "", "", "", "TỔNG", bom.total,
                        f"{bom.currency}; {bom.unpriced_count} dòng chưa có giá"])
    return path


def to_json(bom: BomResult, path) -> Path:
    path = Path(path)
    data = {
        "summary": bom.summary,
        "currency": bom.currency,
        "total": bom.total,
        "warnings": bom.warnings,
        "assumptions": bom.assumptions,
        "lines": [{"category": l.category, "item": l.item, "description": l.description,
                   "qty": l.qty, "unit": l.unit, "unit_price": l.unit_price,
                   "total": l.total, "notes": l.notes} for l in bom.lines],
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def to_markdown(bom: BomResult, path) -> Path:
    path = Path(path)
    s = bom.summary
    out = [f"# BOM – {s['project']}", "",
           f"- Công suất DC: **{s['dc_kwp']} kWp** ({s['modules']} × {s['module']})",
           f"- Inverter: {s['inverter']} (AC {s['ac_kw']} kW, DC/AC {s['dc_ac_ratio']})",
           f"- Cấu hình: {s['strings']} string × {s['modules_per_string']} tấm "
           f"(Voc lạnh {s['string_voc_cold_v']} V)",
           f"- Sản lượng ước tính: ~{s['annual_yield_kwh']:,} kWh/năm", ""]
    if "tilt_deg" in s:
        out.insert(len(out) - 1, f"- Mặt pin: nghiêng {s['tilt_deg']}°, hướng {s['azimuth_deg']}° "
                   f"(hệ số hướng {s['orientation_factor']}; tối ưu {s['optimal_tilt_deg']}°). "
                   f"Mặt trời chính ngọ cao {s['sun_noon_elev_winter_deg']}° (đông chí) – "
                   f"{s['sun_noon_elev_summer_deg']}° (hạ chí)")
    if bom.warnings:
        out += ["## Cảnh báo", *[f"- ⚠️ {w}" for w in bom.warnings], ""]
    out += ["| " + " | ".join(HEADERS) + " |", "|" + "---|" * len(HEADERS)]
    for r in _rows(bom):
        out.append("| " + " | ".join(str(c).replace("|", "/") for c in r) + " |")
    if bom.total is not None:
        out.append(f"\n**Tổng: {bom.total:,} {bom.currency}** ({bom.unpriced_count} dòng chưa có giá)")
    out += ["", "## Giả định", *[f"- {a}" for a in bom.assumptions]]
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path


def to_xlsx(bom: BomResult, path) -> Path:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("Cần cài openpyxl để xuất XLSX: pip install openpyxl") from e
    path = Path(path)
    wb = Workbook()
    ws = wb.active
    ws.title = "BOM"
    ws.append(HEADERS)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(horizontal="center", vertical="center")
    for r in _rows(bom):
        ws.append(r)
        row = ws.max_row
        ws.cell(row, 8).value = f'=IF(G{row}="","",E{row}*G{row})'  # sửa đơn giá trong Excel là tự cập nhật
        ws.cell(row, 4).alignment = Alignment(wrap_text=True, vertical="top")
    last = ws.max_row
    ws.append(["", "", "", "", "", "", "TỔNG", f"=SUM(H2:H{last})", bom.currency])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for i, w in enumerate([5, 24, 34, 52, 8, 8, 12, 14, 48], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"

    s = wb.create_sheet("Tóm tắt thiết kế")
    for k, v in bom.summary.items():
        s.append([k, str(v) if isinstance(v, list) else v])
    s.column_dimensions["A"].width = 26
    s.column_dimensions["B"].width = 50
    a = wb.create_sheet("Giả định & cảnh báo")
    for w_ in bom.warnings:
        a.append(["CẢNH BÁO", w_])
    for x in bom.assumptions:
        a.append(["Giả định", x])
    a.column_dimensions["A"].width = 12
    a.column_dimensions["B"].width = 120
    wb.save(path)
    return path


EXPORTERS = {"csv": to_csv, "json": to_json, "md": to_markdown, "xlsx": to_xlsx}
