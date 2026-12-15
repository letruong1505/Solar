"""Hồ sơ phương án kỹ thuật (PDF) theo bố cục hồ sơ của Nam Linh: bìa, mục lục, 5 mục, chữ ký."""
from __future__ import annotations

import base64
import datetime as dt
import html
import json
from typing import Optional

from .bom import build_bom
from .models import Project
from .pricebook import DATA, load_pricebook
from .project_io import variant_project

e = html.escape
MONTHS = [f"T{i}" for i in range(1, 13)]

CSS = """
@page{size:A4;margin:16mm 14mm 18mm}
*{box-sizing:border-box}
body{font-family:"Noto Sans","DejaVu Sans","Liberation Sans",Arial,sans-serif;font-size:10.5pt;color:#1a1c1e;line-height:1.45;margin:0}
.cover{height:262mm;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;border:3px solid #1B2A56;padding:20mm;break-after:page}
.cover img{width:55mm;height:55mm;object-fit:contain}
.cover .co{color:#1B2A56;font-weight:700;margin-top:6mm}
.cover h1{font-size:23pt;color:#1B2A56;margin:14mm 0 4mm;line-height:1.25}
.cover h2{font-size:14pt;color:#4A8BC2;margin:0 0 10mm}
.cover table{width:auto;margin:4mm auto;font-size:11pt}.cover td{border:0;padding:2pt 10pt;text-align:left}
h2.s{font-size:14pt;color:#1B2A56;border-bottom:2px solid #4A8BC2;padding-bottom:3pt;margin:18pt 0 8pt;break-after:avoid}
h3{font-size:11pt;margin:11pt 0 4pt;color:#4A8BC2;break-after:avoid}
table{border-collapse:collapse;width:100%;margin:6pt 0;font-size:9.6pt}
th{background:#1B2A56;color:#fff;text-align:left;padding:4pt 6pt}
td{padding:3.5pt 6pt;border:1px solid #dde4ec;vertical-align:top}
tr{break-inside:avoid}thead{display:table-header-group}.r{text-align:right}.c{text-align:center}
.k td:first-child{width:32%;background:#EAF2F9;font-weight:600}
.pa{display:grid;grid-template-columns:1fr 1fr;gap:10pt}.pa>div{border:1px solid #cbd8e6;border-radius:6pt;padding:8pt 10pt;break-inside:avoid}
.pa .main{border-color:#1F7A3D;background:#f3faf5}.tag{display:inline-block;background:#1B2A56;color:#fff;font-size:8.5pt;padding:1pt 7pt;border-radius:8pt}
.main .tag{background:#1F7A3D}
.box{border-left:4px solid #E0A92E;background:#fff7e6;padding:6pt 10pt;margin:6pt 0;font-size:9.5pt;break-inside:avoid}
.note{font-size:8.5pt;color:#5c6770}
ul{margin:3pt 0 3pt 18pt;padding:0}
.toc{font-size:11.5pt;line-height:2}.toc li{list-style:none}
.sign{display:flex;justify-content:space-around;margin-top:24pt;text-align:center;break-inside:avoid}.sign div{min-width:40%}
.bars{display:flex;align-items:flex-end;gap:3pt;height:70pt;margin:6pt 0}
.bars div{flex:1;text-align:center;font-size:7.5pt;color:#44556b}.bars i{display:block;background:#4A8BC2;width:100%}
.pb{break-before:page}
"""


def _fmt(x, d=0):
    return f"{x:,.{d}f}".replace(",", ".")


def _dms(deg: float, pos: str, neg: str) -> str:
    h = pos if deg >= 0 else neg
    a = abs(deg)
    d = int(a)
    m = int((a - d) * 60)
    s = round(((a - d) * 60 - m) * 60)
    if s == 60:
        s, m = 0, m + 1
    return f"{d}°{m:02d}'{s:02d}\"{h}"


def _logo(pb):
    p = DATA / pb["company"].get("logo", "")
    return ("data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()) if p.is_file() else ""


def _kv(rows):
    return '<table class="k">' + "".join(f"<tr><td>{e(str(k))}</td><td>{e(str(v)) if not str(v).startswith('<') else v}</td></tr>"
                                         for k, v in rows if v not in (None, "")) + "</table>"


def _bars(monthly):
    mx = max(monthly)
    return '<div class="bars">' + "".join(
        f'<div><span>{v}</span><i style="height:{max(2, 52 * v / mx):.0f}pt"></i>{MONTHS[i]}</div>' for i, v in enumerate(monthly)) + "</div>"


def build_dossier(project: Project, cat, designs: dict, boms: dict, quotes: dict, pb: Optional[dict] = None,
                  legal: Optional[dict] = None, today: Optional[dt.date] = None) -> str:
    pb = pb or load_pricebook()
    legal = legal or json.loads((DATA / "templates" / "legal_vn.json").read_text(encoding="utf-8"))
    today = today or dt.date.today()
    co, cu, b, meta, eco = pb["company"], project.customer, project.building, project.meta, project.economics
    site, dos = project.site, project.dossier
    ds, dn = designs["storage"], designs["no_storage"]
    bs, bn = boms["storage"], boms["no_storage"]
    qs, qn = quotes["storage"], quotes["no_storage"]
    date = meta.get("date", today.strftime("%d/%m/%Y"))
    ver = meta.get("version", "V1.0")
    coords = (f"{_dms(site.lat, 'N', 'S')} {_dms(site.lon, 'E', 'W')} ({site.lat:.4f}, {site.lon:.4f})"
              if site.lat is not None and site.lon is not None else "")
    battery = cat.battery(project.system.battery_id) if cat.batteries else None
    az = project.array.azimuth_deg
    from .threed import az_name
    h = [f'<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>Hồ sơ kỹ thuật – {e(project.name)}</title><style>{CSS}</style></head><body>']
    logo = _logo(pb)
    img = f'<img src="{logo}" alt="logo">' if logo else ''
    h.append(f'<div class="cover">{img}'
             f'<div class="co">{e(co["name"])}</div>'
             f'<h1>HỒ SƠ PHƯƠNG ÁN<br>ĐIỆN MẶT TRỜI MÁI NHÀ<br>TỰ SẢN XUẤT – TỰ TIÊU THỤ</h1><h2>{e(project.name)}</h2>'
             f'<table><tr><td>Khách hàng</td><td><b>{e(cu.name or "—")}</b></td></tr>'
             f'<tr><td>Địa điểm</td><td>{e(cu.address or site.name)}</td></tr>'
             + (f'<tr><td>Toạ độ</td><td>{e(coords)}</td></tr>' if coords else "")
             + f'<tr><td>Ngày lập / Phiên bản</td><td>{e(date)} · {e(ver)}</td></tr>'
             + (f'<tr><td>Bàn giao</td><td>{e(meta["handover"])}</td></tr>' if meta.get("handover") else "")
             + f'</table><p class="note">{e(co["address"])} · {e(co["phone"])} · {e(co["email"])}</p></div>')
    h.append('<h2 class="s" style="margin-top:0">MỤC LỤC</h2><ul class="toc"><li>1. Thông tin công trình</li>'
             '<li>2. Phương án đề xuất &amp; so sánh</li><li>3. Thông số thiết bị tối thiểu</li>'
             '<li>4. Căn cứ pháp lý &amp; tiến độ</li><li>5. Thông tin cần khách hàng cung cấp &amp; cam kết của Nam Linh</li></ul>')

    # 1. thông tin công trình
    rows = [("Chủ đầu tư", cu.name), ("Địa chỉ", cu.address or site.name), ("Toạ độ", coords)]
    if b:
        rows += [("Công trình", f"Nhà {b.length_m:g} × {b.width_m:g} m, cao tường {b.wall_height_m:g} m, "
                  f"{'mái dốc 2 phía' if b.shape == 'gable' else 'mái bằng'}"
                  + (f", độ dốc ≈{b.pitch_deg:g}°" if b.pitch_deg is not None else ""))]
    if az is not None:
        rows.append(("Hướng mặt PV", f"{az_name(az)} ({az:.0f}°) · dốc {bs.summary['tilt_deg']}° · hệ số hướng/góc {bs.summary['orientation_factor']}"))
    rows += [("Bức xạ (NASA POWER)", f"PSH TB {bs.summary['psh_kwh_m2_day']} kWh/m²/ngày"),
             ("Nhiệt độ thiết kế", f"{bs.summary['tmin_c']} … {bs.summary['tmax_c']} °C"),
             ("Phương thức", "Tự sản xuất – tự tiêu thụ, Zero Export (CT chống phát ngược)" if project.system.zero_export else "Tự sản xuất – tự tiêu thụ")]
    if project.room and project.room.location:
        rows.append(("Vị trí đặt thiết bị", project.room.location))
    if eco.monthly_consumption_kwh:
        rows.append(("Điện tiêu thụ", f"≈ {eco.monthly_consumption_kwh:g} kWh/tháng"))
    for k, v in dos.get("facts", []):
        rows.append((k, v))
    h.append('<h2 class="s">1. THÔNG TIN CÔNG TRÌNH</h2>' + _kv(rows))
    if dos.get("loads"):
        h.append(f'<h3>Phụ tải</h3><p>{e(dos["loads"])}</p>')

    # 2. phương án
    def pa_block(key, tag, main):
        d, bom, q = designs[key], boms[key], quotes[key]
        inv = d.inverter
        r = [("Công suất DC", f"{d.n_modules} × {d.module.pmax_w:g} Wp = {bom.summary['dc_kwp']} kWp"),
             ("Inverter", f"{inv.brand} {inv.model} ({inv.pac_kw:g} kW)")]
        if key == "storage" and battery:
            r.append(("Pin lưu trữ", f"{battery.brand} {battery.model}"))
        r += [("Sản lượng", f"≈ {_fmt(bom.summary['annual_yield_kwh'])} kWh/năm"), (pb.get("price_label", "Giá sơ bộ"), f"{_fmt(q.total / 1e6, 1)} triệu VNĐ")]
        return f'<div class="{"main" if main else ""}"><span class="tag">{tag}</span>' + _kv(r) + "</div>"
    h.append('<h2 class="s">2. PHƯƠNG ÁN ĐỀ XUẤT</h2><div class="pa">'
             + pa_block("storage", "PHƯƠNG ÁN CHÍNH – Hybrid có lưu trữ", True)
             + pa_block("no_storage", "PHƯƠNG ÁN TIẾT KIỆM – On-grid Zero Export", False) + "</div>")
    # so sánh
    sc_s, sc_n = eco.self_consumption_storage, eco.self_consumption_no_storage
    yr_s, yr_n = bs.summary["annual_yield_kwh"], bn.summary["annual_yield_kwh"]
    cmp = [("Công suất DC (kWp)", bs.summary["dc_kwp"], bn.summary["dc_kwp"]),
           ("Sản lượng (kWh/năm)", _fmt(yr_s), _fmt(yr_n)),
           ("Tỷ lệ tự dùng giả định", f"{sc_s*100:.0f}%", f"{sc_n*100:.0f}%"),
           ("Điện tự dùng (kWh/năm)", _fmt(yr_s * sc_s), _fmt(yr_n * sc_n)),
           ("Dự phòng khi mất điện lưới", "Có (backup)", "Không"),
           (pb.get("price_label", "Giá sơ bộ") + " (triệu VNĐ)", _fmt(qs.total / 1e6, 1), _fmt(qn.total / 1e6, 1))]
    if eco.avoided_tariff_vnd_per_kwh:
        t = eco.avoided_tariff_vnd_per_kwh
        sv_s, sv_n = yr_s * sc_s * t, yr_n * sc_n * t
        cmp += [(f"Tiết kiệm (triệu VNĐ/năm) @ {_fmt(t)} đ/kWh", _fmt(sv_s / 1e6, 1), _fmt(sv_n / 1e6, 1)),
                ("Hoàn vốn giản đơn (năm)", f"{qs.total / sv_s:.1f}", f"{qn.total / sv_n:.1f}")]
    h.append('<div style="break-inside:avoid"><h3>Bảng so sánh</h3><table><thead><tr><th>Chỉ tiêu</th><th class="c">PA chính (có lưu trữ)</th><th class="c">PA tiết kiệm</th></tr></thead><tbody>'
             + "".join(f'<tr><td>{e(a)}</td><td class="c">{e(str(x))}</td><td class="c">{e(str(y))}</td></tr>' for a, x, y in cmp) + "</tbody></table></div>")
    h.append('<p class="note">Tỷ lệ tự dùng và giá điện là <b>giả định</b> để ước tính sơ bộ; sẽ hiệu chỉnh theo hoá đơn và biểu đồ phụ tải thực tế. '
             'Giá sơ bộ gồm các dòng chưa xác nhận (xem báo giá).</p>')
    if bs.summary.get("monthly_kwh"):
        h.append("<h3>Sản lượng theo tháng (kWh) — PA chính</h3>" + _bars(bs.summary["monthly_kwh"]))
        h.append("<h3>Sản lượng theo tháng (kWh) — PA tiết kiệm</h3>" + _bars(bn.summary["monthly_kwh"]))

    ai = meta.get("ai")
    if ai:
        h.append('<h3>Phân tích &amp; đề xuất của Claude (đã được kỹ sư kiểm tra)</h3><div class="box"><b>Tóm tắt:</b> ' + e(ai["summary"])
                 + f' <span class="note">(độ tin cậy: {e(ai["confidence"])}; nguồn số liệu: {e(ai["source"])})</span></div>')
        for k, lab in (("storage", "PA chính"), ("no_storage", "PA tiết kiệm")):
            if ai["rationale"].get(k):
                h.append(f'<p><b>{lab}:</b> {e(ai["rationale"][k])}</p>')
        for w in ai["warnings"]:
            h.append(f'<div class="box">⚠ {e(w)}</div>')

    # 3. thông số thiết bị
    m, inv = ds.module, ds.inverter
    dt_ = bs.details
    h.append('<h2 class="s pb">3. THÔNG SỐ THIẾT BỊ TỐI THIỂU</h2>')
    h.append("<h3>Tấm pin PV</h3>" + _kv([
        ("Công suất", f"≥ {m.pmax_w:g} Wp"), ("Voc / Isc", f"{m.voc} V / {m.isc} A"), ("Vmp / Imp", f"{m.vmp} V / {m.imp} A"),
        ("Kích thước", f"{m.length_mm} × {m.width_mm} mm"), ("Hệ số nhiệt Voc", f"{m.temp_coeff_voc} %/°C")]))
    h.append("<h3>Inverter</h3>" + _kv([
        ("PA chính (hybrid)", f"{inv.pac_kw:g} kW, {inv.phases} pha, {inv.mppt_count} MPPT, cổng pin & backup" + (f" {inv.backup_kw:g} kW" if inv.backup_kw else "")),
        ("PA tiết kiệm (on-grid)", f"{dn.inverter.pac_kw:g} kW, {dn.inverter.phases} pha, {dn.inverter.mppt_count} MPPT, hỗ trợ CT Zero Export"),
        ("Dải MPPT / Vdc max", f"{inv.mppt_min_v:g}–{inv.mppt_max_v:g} V / {inv.max_dc_v:g} V"),
        ("Cấu hình string (PA chính)", f"{ds.n_strings} string × {ds.modules_per_string} tấm (Voc lạnh {bs.summary['string_voc_cold_v']} V)"),
        ("Cấu hình string (PA tiết kiệm)", f"{dn.n_strings} string × {dn.modules_per_string} tấm (Voc lạnh {bn.summary['string_voc_cold_v']} V)")]))
    if battery:
        h.append("<h3>Pin lưu trữ LFP (PA chính)</h3>" + _kv([
            ("Dung lượng", f"{battery.nominal_kwh:g} kWh danh định" + (f" / {battery.usable_kwh:g} kWh khả dụng" if battery.usable_kwh else "")),
            ("Điện áp", f"{battery.voltage_v:g} V"), ("Số module", battery.modules),
            ("Tuổi thọ / bảo hành", f"{battery.cycles or '—'} chu kỳ · {battery.warranty_years or '—'} năm"),
            ("Khối lượng", f"≈ {battery.weight_kg:g} kg" if battery.weight_kg else "")]))
    h.append("<h3>Khung giàn &amp; điện bảo vệ</h3>" + _kv([
        ("Khung giàn", {"tile": "Khung mái ngói: rail nhôm + chân móc inox", "metal_sheet": "Khung mái tôn: rail nhôm + chân kẹp", "flat": "Khung mái bằng: giàn nghiêng mạ kẽm"}[project.layout.roof_type]),
        ("Cáp DC", f"PV1-F {dt_['dc_cable_mm2']} mm² 1.5 kV, sụt áp {dt_['dc_drop_pct']:.2f}% (≤ {dt_['dc_max_drop_pct']}%)"),
        ("Cáp AC", f"{dt_['ac_cable_mm2']} mm² × {dt_['ac_cores']} lõi, sụt áp {dt_['ac_drop_pct']:.2f}% · I = {dt_['ac_current_a']:.1f} A"),
        ("CB AC", f"{dt_['ac_breaker_a']} A"), ("SPD DC", f"Type II, Ucpv ≥ {dt_['dc_spd_ucpv']} V"),
        ("Đầu nối", "MC4 chính hãng, 1500 V DC"), ("Tiếp địa & chống sét", "Cọc tiếp địa, đấu nối đẳng thế khung – tủ – inverter"),
        ("PCCC", f"Bình chữa cháy ({legal['extinguisher']}), đầu báo khói, vùng trống ≥{legal['clearances']['inv_side_mm']} mm quanh inverter"
                 f" và ≥{legal['clearances']['battery_front_mm']} mm trước pin; không chặn lối thoát nạn")]))
    seen = set()
    for key, label in (("storage", "PA chính"), ("no_storage", "PA tiết kiệm")):
        for w in designs[key].warnings + boms[key].warnings:
            if (key, w) not in seen:
                seen.add((key, w))
                h.append(f'<div class="box">⚠ <b>{label}:</b> {e(w)}</div>')

    # 4. pháp lý & tiến độ
    h.append('<h2 class="s">4. CĂN CỨ PHÁP LÝ &amp; TIẾN ĐỘ</h2><h3>Căn cứ</h3><ul>'
             + "".join(f"<li>{e(x)}</li>" for x in legal["legal_basis"]) + f'</ul><p class="note">{e(legal["legal_note"])}</p><h3>Tiến độ dự kiến</h3>')
    sched = meta.get("schedule") or [{"step": s} for s in legal["schedule"]]
    h.append("<table><thead><tr><th>Bước</th><th>Hạng mục</th><th>Thời gian</th></tr></thead><tbody>"
             + "".join(f'<tr><td class="c">{i}</td><td>{e(s["step"] if isinstance(s, dict) else s)}</td><td>{e(s.get("when", "") if isinstance(s, dict) else "")}</td></tr>'
                       for i, s in enumerate(sched, 1)) + "</tbody></table>")
    if meta.get("handover"):
        h.append(f"<p>Mục tiêu bàn giao: <b>{e(meta['handover'])}</b>.</p>")

    # 5. thông tin & cam kết
    qs_ai = (ai or {}).get("questions", [])
    h.append('<h2 class="s">5. THÔNG TIN CẦN KHÁCH HÀNG CUNG CẤP &amp; CAM KẾT CỦA NAM LINH</h2><h3>Khách hàng cung cấp</h3><ul>'
             + "".join(f"<li>{e(x)}</li>" for x in legal["customer_needs"] + qs_ai) + "</ul><h3>Cam kết của Nam Linh</h3><ul>"
             + "".join(f"<li>{e(x)}</li>" for x in legal["commitments"]) + "</ul>")
    h.append(f'<div class="sign"><div><b>KHÁCH HÀNG</b><br><span class="note">(Ký, ghi rõ họ tên)</span><br><br><br>{e(cu.name)}</div>'
             f'<div><b>ĐẠI DIỆN {e(co["short"])}</b><br><span class="note">(Ký, đóng dấu)</span></div></div></body></html>')
    return "".join(h)
