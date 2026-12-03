"""Báo cáo kỹ thuật (HTML tự chứa, biểu đồ SVG nội tuyến) và chuyển sang PDF bằng Chromium nếu có."""
from __future__ import annotations

import datetime as dt
import html
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from . import solar
from .bom import BomResult
from .models import Project
from .sizing import Design

e = html.escape
ROOF_VI = {"metal_sheet": "mái tôn", "tile": "mái ngói", "flat": "mái bằng"}
ORIENT_VI = {"portrait": "dọc", "landscape": "ngang"}
BLUE, AMBER, GREEN, RED, GREY = "#1b5e8a", "#f5a623", "#2e9e5b", "#d32f2f", "#6b7a86"

CSS = """
@page{size:A4;margin:16mm 14mm 18mm}
*{box-sizing:border-box}
body{font-family:"Noto Sans","DejaVu Sans","Liberation Sans",Arial,sans-serif;font-size:10.5pt;color:#1a1c1e;line-height:1.45;margin:0}
h1{font-size:23pt;margin:0 0 4pt;color:#12425f}
h2{font-size:14pt;color:#12425f;border-bottom:2px solid #1b5e8a;padding-bottom:3pt;margin:20pt 0 8pt;break-after:avoid}
h3{font-size:11pt;margin:12pt 0 4pt;color:#1b5e8a;break-after:avoid}
.meta{color:#4d6577;font-size:10pt;margin-bottom:12pt}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:8pt;margin:10pt 0}
.kpi{border:1px solid #d5dde3;border-radius:6pt;padding:8pt 10pt;background:#f6f9fb;break-inside:avoid}
.kpi b{display:block;font-size:16pt;color:#12425f}.kpi span{font-size:8.5pt;color:#5c6770}
table{border-collapse:collapse;width:100%;margin:6pt 0;font-size:9.5pt}
th{background:#1f4e78;color:#fff;text-align:left;padding:4pt 6pt}
td{padding:3.5pt 6pt;border-bottom:1px solid #e1e6ea;vertical-align:top}
tr{break-inside:avoid}thead{display:table-header-group}.r{text-align:right}
.ok{color:#1d7a43;font-weight:700}.bad{color:#c62828;font-weight:700}.warn{color:#b26a00;font-weight:700}
.box{border-left:4px solid #f5a623;background:#fff7e6;padding:6pt 10pt;margin:6pt 0;font-size:9.5pt;break-inside:avoid}
.note{font-size:8.5pt;color:#5c6770}
figure{margin:8pt 0;break-inside:avoid}figcaption{font-size:8.5pt;color:#5c6770;margin-top:2pt}
svg{width:100%;height:auto;display:block}
.cat td{background:#eef4f9;font-weight:700;color:#1b5e8a}
.foot{margin-top:18pt;font-size:8.5pt;color:#5c6770;border-top:1px solid #d5dde3;padding-top:6pt}
.pb{break-before:page}
"""


def _n(x, d=1):
    return f"{x:,.{d}f}"


def _status(ok: bool, warn: bool = False) -> str:
    return '<span class="warn">LƯU Ý</span>' if warn else ('<span class="ok">ĐẠT</span>' if ok else '<span class="bad">KHÔNG ĐẠT</span>')


# ---------------- biểu đồ SVG ----------------

def sun_path_svg(rep: solar.SolarReport) -> str:
    W, H, L, R, T, B = 700, 318, 40, 24, 12, 52
    pw, ph = W - L - R, H - T - B
    x = lambda az: L + az / 360 * pw
    y = lambda el: T + ph - el / 90 * ph
    out = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-size="11" font-family="DejaVu Sans,Arial">']
    for el in (0, 30, 60, 90):
        out.append(f'<line x1="{L}" y1="{y(el):.1f}" x2="{W-R}" y2="{y(el):.1f}" stroke="#d9e0e5"/>'
                   f'<text x="{L-6}" y="{y(el)+4:.1f}" text-anchor="end" fill="{GREY}">{el}°</text>')
    for az, lab in ((0, "Bắc"), (90, "Đông"), (180, "Nam"), (270, "Tây"), (360, "Bắc")):
        anchor = "start" if az == 0 else "end" if az == 360 else "middle"
        out.append(f'<line x1="{x(az):.1f}" y1="{T}" x2="{x(az):.1f}" y2="{T+ph}" stroke="#d9e0e5"/>'
                   f'<text x="{x(az):.1f}" y="{T+ph+15}" text-anchor="{anchor}" fill="{GREY}">{lab} ({az}°)</text>')
    for color, day in ((AMBER, rep.summer), (GREEN, rep.equinox), (BLUE, rep.winter)):
        pts = solar.sun_path(rep.lat, day.day_of_year, 0.25)
        seg = []
        for i, (_, el, az) in enumerate(pts):
            if seg and abs(az - pts[i - 1][2]) > 180:
                out.append(f'<polyline points="{" ".join(seg)}" fill="none" stroke="{color}" stroke-width="2.4"/>')
                seg = []
            seg.append(f"{x(az):.1f},{y(el):.1f}")
        if seg:
            out.append(f'<polyline points="{" ".join(seg)}" fill="none" stroke="{color}" stroke-width="2.4"/>')
        for h in range(6, 19, 2):
            el, az = solar.sun_position(rep.lat, day.day_of_year, h)
            if el > 0 and day is rep.equinox:
                out.append(f'<circle cx="{x(az):.1f}" cy="{y(el):.1f}" r="3" fill="{color}"/>'
                           f'<text x="{x(az)+5:.1f}" y="{y(el)-5:.1f}" fill="{GREY}" font-size="9">{h}h</text>')
    xp = x(rep.azimuth)
    out.append(f'<line x1="{xp:.1f}" y1="{T}" x2="{xp:.1f}" y2="{T+ph}" stroke="{RED}" stroke-width="2" stroke-dasharray="6 5"/>'
               f'<text x="{min(xp+5, W-120):.1f}" y="{T+12}" fill="{RED}">Hướng mặt pin {rep.azimuth:.0f}°</text>')
    lx = L + 8
    for color, lab in ((AMBER, "Hạ chí 21/6"), (GREEN, "Xuân/Thu phân"), (BLUE, "Đông chí 21/12")):
        out.append(f'<rect x="{lx}" y="{H-12}" width="16" height="4" fill="{color}"/>'
                   f'<text x="{lx+22}" y="{H-7}" fill="#333">{lab}</text>')
        lx += 150
    out.append("</svg>")
    return "".join(out)


def monthly_bars_svg(values: list[float], title: str, unit: str, color: str, decimals: int = 0) -> str:
    W, H, L, B, T = 700, 200, 40, 26, 22
    mx = max(values) * 1.15
    bw = (W - L - 10) / 12
    out = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-size="11" font-family="DejaVu Sans,Arial">',
           f'<text x="{L}" y="12" fill="#333" font-weight="700">{e(title)} ({e(unit)})</text>']
    for i, v in enumerate(values):
        h = v / mx * (H - B - T)
        x = L + i * bw + bw * 0.15
        out.append(f'<rect x="{x:.1f}" y="{H-B-h:.1f}" width="{bw*0.7:.1f}" height="{h:.1f}" fill="{color}" rx="2"/>'
                   f'<text x="{x+bw*0.35:.1f}" y="{H-B-h-4:.1f}" text-anchor="middle" font-size="9.5" fill="#333">{v:,.{decimals}f}</text>'
                   f'<text x="{x+bw*0.35:.1f}" y="{H-8}" text-anchor="middle" fill="{GREY}">T{i+1}</text>')
    out.append(f'<line x1="{L}" y1="{H-B}" x2="{W-10}" y2="{H-B}" stroke="#9fb0bd"/></svg>')
    return "".join(out)


def string_window_svg(d: Design) -> str:
    inv, lim, n = d.inverter, d.limits, d.modules_per_string
    marks = [("Vmp nóng", n * lim.vmp_hot, BLUE), ("Vmp STC", n * d.module.vmp, GREEN),
             ("Vmp lạnh", n * lim.vmp_cold, AMBER), ("Voc lạnh", d.string_voc_cold, RED)]
    top = inv.max_dc_v * 1.08
    W, H, L, R = 700, 118, 20, 20
    x = lambda v: L + v / top * (W - L - R)
    out = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" font-size="11" font-family="DejaVu Sans,Arial">',
           f'<rect x="{x(inv.mppt_min_v):.1f}" y="30" width="{x(inv.mppt_max_v)-x(inv.mppt_min_v):.1f}" height="26" fill="#dff1e5" stroke="{GREEN}"/>',
           f'<text x="{x(inv.mppt_min_v):.1f}" y="24" fill="#1d7a43">Dải MPPT {inv.mppt_min_v:g}–{inv.mppt_max_v:g} V</text>',
           f'<line x1="{x(inv.max_dc_v):.1f}" y1="22" x2="{x(inv.max_dc_v):.1f}" y2="70" stroke="{RED}" stroke-width="2.5"/>',
           f'<text x="{x(inv.max_dc_v)-4:.1f}" y="16" text-anchor="end" fill="{RED}">Vdc max {inv.max_dc_v:g} V</text>',
           f'<line x1="{L}" y1="62" x2="{W-R}" y2="62" stroke="#9fb0bd"/>',
           f'<text x="{L}" y="80" fill="{GREY}" font-size="9.5">0 V</text>']
    for _, v, c in marks:
        out.append(f'<line x1="{x(v):.1f}" y1="34" x2="{x(v):.1f}" y2="70" stroke="{c}" stroke-width="2.5"/>')
    lx = L
    for lab, v, c in marks:
        out.append(f'<circle cx="{lx+5}" cy="100" r="5" fill="{c}"/>'
                   f'<text x="{lx+15}" y="104" fill="#333">{lab}: <tspan font-weight="700">{v:.0f} V</tspan></text>')
        lx += 165
    out.append("</svg>")
    return "".join(out)


# ---------------- nội dung ----------------

def _checks(d: Design, bom: BomResult, project: Project) -> list[tuple[str, str, str, str]]:
    inv, m, lim, n = d.inverter, d.module, d.limits, d.modules_per_string
    det = bom.details
    rows = []
    voc, vhot, vcold = d.string_voc_cold, n * lim.vmp_hot, n * lim.vmp_cold
    rows.append(("Voc string ở Tmin ≤ Vdc tối đa inverter", f"{voc:.0f} V", f"≤ {inv.max_dc_v:g} V", _status(voc <= inv.max_dc_v)))
    rows.append(("Vmp string ở Tmax ≥ MPPT tối thiểu", f"{vhot:.0f} V", f"≥ {inv.mppt_min_v:g} V", _status(vhot >= inv.mppt_min_v)))
    rows.append(("Vmp string ở Tmin ≤ MPPT tối đa", f"{vcold:.0f} V", f"≤ {inv.mppt_max_v:g} V", _status(vcold <= inv.mppt_max_v)))
    worst = max(max(mp) for mp in d.strings_per_mppt)
    rows.append(("Isc tổng trên MPPT bất lợi nhất", f"{worst * m.isc:.1f} A", f"≤ {inv.max_isc_per_mppt_a:g} A", _status(worst * m.isc <= inv.max_isc_per_mppt_a)))
    rows.append(("Số string song song trên MPPT", f"{worst}", f"≤ {inv.strings_per_mppt}", _status(worst <= inv.strings_per_mppt)))
    r = d.dc_ac_ratio
    rows.append(("Tỉ lệ DC/AC", f"{r:.2f}", f"0.9 – {project.system.max_dc_ac_ratio:g}",
                 _status(0.9 <= r <= project.system.max_dc_ac_ratio, warn=r < 0.9)))
    rows.append((f"Sụt áp DC (cáp {det['dc_cable_mm2']} mm², {det['dc_cable_length_m']:g} m)", f"{det['dc_drop_pct']:.2f} %",
                 f"≤ {det['dc_max_drop_pct']:g} %", _status(det['dc_drop_pct'] <= det['dc_max_drop_pct'])))
    rows.append((f"Sụt áp AC (cáp {det['ac_cores']}C×{det['ac_cable_mm2']} mm², {det['ac_cable_length_m']:g} m)", f"{det['ac_drop_pct']:.2f} %",
                 f"≤ {det['ac_max_drop_pct']:g} %", _status(det['ac_drop_pct'] <= det['ac_max_drop_pct'])))
    return rows


def build_report(project: Project, design: Design, bom: BomResult, rep: Optional[solar.SolarReport],
                 today: Optional[dt.date] = None) -> str:
    d, m, inv, s, site = design, design.module, design.inverter, bom.summary, project.site
    today = today or dt.date.today()
    h = [f"<!doctype html><html lang=vi><head><meta charset=utf-8><title>Báo cáo kỹ thuật – {e(project.name)}</title>"
         f"<style>{CSS}</style></head><body>"]
    h.append(f"<h1>Báo cáo kỹ thuật hệ thống điện mặt trời</h1>"
             f"<div class=meta><b>{e(project.name)}</b> · Ngày lập: {today.strftime('%d/%m/%Y')} · "
             f"Hệ thống hòa lưới {d.inverter.phases} pha</div>")
    h.append('<div class=kpis>'
             f'<div class=kpi><b>{s["dc_kwp"]} kWp</b><span>Công suất DC ({d.n_modules} tấm × {m.pmax_w:g} Wp)</span></div>'
             f'<div class=kpi><b>{s["ac_kw"]:g} kW</b><span>Công suất AC ({d.n_inverters} inverter)</span></div>'
             f'<div class=kpi><b>{s["annual_yield_kwh"]:,} kWh</b><span>Sản lượng ước tính / năm</span></div>'
             f'<div class=kpi><b>{s["module_area_m2"]} m²</b><span>Diện tích tấm pin</span></div></div>')
    if bom.warnings:
        h.append("<div class=box><b>Cảnh báo thiết kế</b><ul style='margin:4pt 0 0 14pt;padding:0'>" +
                 "".join(f"<li>{e(w)}</li>" for w in bom.warnings) + "</ul></div>")

    # 1. Vị trí
    h.append("<h2>1. Vị trí và hướng lắp đặt</h2><table>")
    if rep:
        h.append(f"<tr><td>Tọa độ</td><td>{rep.lat:.5f}°, {rep.lon:.5f}° (UTC+{rep.tz:g})</td></tr>"
                 f"<tr><td>Mặt pin</td><td>Nghiêng {rep.tilt:.0f}°{' (tự chọn tối ưu)' if rep.tilt_auto else ''}, "
                 f"hướng {rep.azimuth:.0f}°{' (hướng xích đạo)' if rep.azimuth_auto else ''}</td></tr>"
                 f"<tr><td>Loại mái / bố trí</td><td>{ROOF_VI.get(project.layout.roof_type, e(project.layout.roof_type))}, tấm đặt {ORIENT_VI.get(project.layout.orientation, e(project.layout.orientation))}, "
                 f"tối đa {project.layout.modules_per_row} tấm/hàng</td></tr>"
                 f"<tr><td>Hệ số hướng/góc nghiêng</td><td>{rep.factor:.3f} (tối ưu: nghiêng {rep.optimal_tilt}° → {rep.optimal_factor:.3f}; "
                 f"chênh {rep.loss_vs_optimal_pct}% so với tối ưu)</td></tr>")
        if "row_pitch_m" in s:
            h.append(f"<tr><td>Khoảng cách giữa các hàng (mái bằng)</td><td>{s['row_pitch_m']} m (mép trước → mép trước)</td></tr>")
    else:
        h.append("<tr><td>Tọa độ</td><td>Chưa nhập – báo cáo không có phần phân tích mặt trời và hiệu chỉnh hướng.</td></tr>")
    h.append("</table>")

    # 2. Khí hậu
    h.append("<h2>2. Khí hậu tại vị trí</h2><table>"
             f"<tr><td>PSH (mặt phẳng ngang)</td><td>{s['psh_kwh_m2_day']} kWh/m²/ngày</td></tr>"
             f"<tr><td>Nhiệt độ môi trường thiết kế</td><td>Tmin {s['tmin_c']} °C · Tmax {s['tmax_c']} °C</td></tr>"
             f"<tr><td>Nguồn dữ liệu</td><td>{e(site.climate_note) if site.climate_note else 'Giá trị nhập tay'}</td></tr></table>")
    if site.psh_monthly:
        h.append(f"<figure>{monthly_bars_svg(site.psh_monthly, 'PSH theo tháng', 'kWh/m²/ngày', BLUE, 2)}"
                 "<figcaption>Bức xạ trung bình theo tháng trên mặt phẳng ngang (NASA POWER).</figcaption></figure>")

    # 3. Mặt trời
    if rep:
        h.append("<h2>3. Phân tích vị trí mặt trời</h2>"
                 "<table><tr><th>Ngày</th><th class=r>Chính ngọ cao</th><th>Mọc</th><th>Lặn</th><th class=r>Độ dài ngày</th><th>Chính ngọ (đồng hồ)</th></tr>")
        for day in (rep.summer, rep.equinox, rep.winter):
            h.append(f"<tr><td>{e(day.label)}</td><td class=r>{day.noon_elevation:.1f}°</td>"
                     f"<td>{solar.fmt_hour(day.sunrise_solar)} (hướng {day.sunrise_azimuth:.0f}°)</td>"
                     f"<td>{solar.fmt_hour(day.sunset_solar)} (hướng {day.sunset_azimuth:.0f}°)</td>"
                     f"<td class=r>{day.day_length_h:.2f} h</td><td>{solar.fmt_hour(day.noon_clock)}</td></tr>")
        h.append(f"</table><figure>{sun_path_svg(rep)}<figcaption>Quỹ đạo mặt trời: độ cao theo phương vị "
                 "(giờ mặt trời; chấm = mỗi 2 giờ ngày xuân phân). Đường đứt đỏ là hướng mặt pin.</figcaption></figure>")
        for w in rep.warnings:
            h.append(f"<div class=box>{e(w)}</div>")

    # 4. Thiết kế điện
    h.append("<h2>4. Thiết kế điện DC/AC</h2><table>"
             f"<tr><td>Tấm pin</td><td>{e(m.label)} · Voc {m.voc} V · Isc {m.isc} A · Vmp {m.vmp} V · Imp {m.imp} A · "
             f"hệ số nhiệt Voc {m.temp_coeff_voc} %/°C</td></tr>"
             f"<tr><td>Inverter</td><td>{d.n_inverters} × {e(inv.label)} · Vdc max {inv.max_dc_v:g} V · MPPT {inv.mppt_min_v:g}–{inv.mppt_max_v:g} V · "
             f"{inv.mppt_count} MPPT × {inv.strings_per_mppt} string</td></tr>"
             f"<tr><td>Cấu hình</td><td>{d.n_strings} string × {d.modules_per_string} tấm "
             f"(giới hạn cho phép {d.limits.n_min}–{d.limits.n_max} tấm/string)</td></tr>"
             "<tr><td>Phân bổ string theo MPPT</td><td>" +
             "; ".join(f"Inverter {i}: " + " / ".join(str(x) for x in mp) for i, mp in enumerate(d.strings_per_mppt, 1)) +
             "</td></tr></table>")
    h.append(f"<figure>{string_window_svg(d)}<figcaption>Điện áp một string so với giới hạn inverter "
             f"(tính tại Tmin = {s['tmin_c']} °C và Tmax = {s['tmax_c']} °C, nhiệt độ pin = Tmôi trường + 30 °C).</figcaption></figure>")
    h.append("<h3>Kiểm tra điều kiện kỹ thuật</h3><table><tr><th>Hạng mục</th><th class=r>Giá trị</th><th class=r>Yêu cầu</th><th>Kết quả</th></tr>")
    for name, val, req, st in _checks(d, bom, project):
        h.append(f"<tr><td>{e(name)}</td><td class=r>{val}</td><td class=r>{req}</td><td>{st}</td></tr>")
    det = bom.details
    h.append("</table><h3>Bảo vệ và dây dẫn</h3><table>"
             f"<tr><td>Dòng AC mỗi inverter</td><td>{det['ac_current_a']:.1f} A → CB {det['ac_breaker_a']} A</td></tr>"
             f"<tr><td>Cáp DC / AC</td><td>{det['dc_cable_mm2']} mm² / {det['ac_cores']}C×{det['ac_cable_mm2']} mm²</td></tr>"
             f"<tr><td>Chống sét DC</td><td>SPD Type II, Ucpv ≥ {det['dc_spd_ucpv']} V</td></tr></table>")

    # 5. Sản lượng
    h.append("<h2>5. Sản lượng ước tính</h2>")
    if "monthly_kwh" in s:
        h.append(f"<figure>{monthly_bars_svg([float(v) for v in s['monthly_kwh']], 'Sản lượng theo tháng', 'kWh', GREEN)}"
                 "<figcaption>Sản lượng điện AC ước tính theo tháng.</figcaption></figure>")
    pr = project.system.performance_ratio
    factor = rep.factor if rep else 1.0
    h.append(f"<p>Sản lượng năm ≈ <b>{s['annual_yield_kwh']:,} kWh</b> "
             f"({s['annual_yield_kwh'] / d.kwp:,.0f} kWh/kWp/năm) với PR = {pr:g} và hệ số hướng {factor:.3f}.</p>")

    # 6. BOM
    h.append("<h2>6. Danh mục vật tư (BOM)</h2><table><thead><tr><th>STT</th><th>Vật tư</th><th>Quy cách</th><th class=r>SL</th><th>ĐVT</th>"
             + ("<th class=r>Thành tiền</th>" if bom.total is not None else "") + "</tr></thead>")
    last = ""
    ncols = 6 if bom.total is not None else 5
    for i, l in enumerate(bom.lines, 1):
        if l.category != last:
            last = l.category
            h.append(f"<tr class=cat><td colspan={ncols}>{e(last)}</td></tr>")
        q = int(l.qty) if float(l.qty).is_integer() else l.qty
        h.append(f"<tr><td>{i}</td><td>{e(l.item)}</td><td>{e(l.description)}"
                 + (f"<div class=note>{e(l.notes)}</div>" if l.notes else "") + f"</td><td class=r>{q}</td><td>{e(l.unit)}</td>"
                 + (f"<td class=r>{'' if l.total is None else _n(l.total, 2)}</td>" if bom.total is not None else "") + "</tr>")
    if bom.total is not None:
        h.append(f"<tr><td colspan=5 class=r><b>Tổng ({e(bom.currency)})</b></td><td class=r><b>{_n(bom.total, 2)}</b></td></tr>")
    h.append("</table>")
    if bom.unpriced_count == len(bom.lines):
        h.append("<p class=note>Chưa có đơn giá trong catalog nên BOM chưa tính tiền.</p>")

    # 7. Giả định
    h.append("<h2>7. Giả định và giới hạn</h2><ul>" + "".join(f"<li>{e(a)}</li>" for a in bom.assumptions) + "</ul>")
    h.append("<div class=foot>Báo cáo sơ bộ được tạo tự động bởi SolarDesign từ dữ liệu đầu vào và catalog thiết bị. "
             "Không thay thế hồ sơ thiết kế của kỹ sư có chứng chỉ: dòng cho phép của cáp, tải gió và kết cấu mái, bóng che thực tế, "
             "nối đất, chống sét và yêu cầu đấu nối cần được thẩm định theo TCVN/IEC và quy định của đơn vị điện lực.</div></body></html>")
    return "".join(h)


# ---------------- PDF ----------------

def _chrome() -> Optional[str]:
    for c in (os.environ.get("CHROME_BIN"), "/opt/pw-browsers/chromium", shutil.which("google-chrome"),
              shutil.which("chromium"), shutil.which("chromium-browser"), shutil.which("chrome")):
        if c and Path(c).exists():
            return c
    return None


def html_to_pdf(html_path: Path, pdf_path: Path) -> Path:
    """Chuyển HTML → PDF bằng Chrome/Chromium headless (cần cài trình duyệt; đặt CHROME_BIN nếu ở chỗ khác)."""
    chrome = _chrome()
    if not chrome:
        raise RuntimeError("Không tìm thấy Chrome/Chromium để tạo PDF. Cài trình duyệt hoặc đặt biến CHROME_BIN; "
                           "file HTML vẫn dùng được (mở bằng trình duyệt → In → Lưu PDF).")
    with tempfile.TemporaryDirectory() as prof:
        cmd = [chrome, "--headless", "--no-sandbox", "--disable-gpu", f"--user-data-dir={prof}",
               "--no-pdf-header-footer", f"--print-to-pdf={pdf_path.resolve()}", html_path.resolve().as_uri()]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        raise RuntimeError(f"Tạo PDF thất bại: {r.stderr.strip()[-300:]}")
    return pdf_path
