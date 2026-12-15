"""Báo giá sơ bộ: HTML tương tác (tick 'Pin lưu trữ'), PDF và XLSX cho từng phương án."""
from __future__ import annotations

import datetime as dt
import html
from pathlib import Path
from typing import Optional

from .models import Project
from .pricebook import Quote, build_quote, load_pricebook
from .vnwords import vnd_in_words

e = html.escape
STATE_VI = {"storage": "Hybrid có pin lưu trữ", "no_storage": "On-grid không lưu trữ (Zero Export)"}

CSS = """
@page{size:A4;margin:14mm 13mm 16mm}
*{box-sizing:border-box}
body{font-family:"Noto Sans","DejaVu Sans","Liberation Sans",Arial,sans-serif;font-size:10pt;color:#1a1c1e;margin:0;line-height:1.4;background:#fff}
.wrap{max-width:900px;margin:0 auto;padding:12px}
.head{display:flex;gap:14px;align-items:center;border-bottom:3px solid #1B2A56;padding-bottom:8px}
.head img{width:78px;height:78px;object-fit:contain}
.head h1{margin:0;font-size:12.5pt;color:#1B2A56}.head p{margin:1px 0;font-size:9pt;color:#44556b}
h2{text-align:center;color:#1B2A56;font-size:17pt;margin:14px 0 2px;letter-spacing:1px}
.sub{text-align:center;color:#4A8BC2;font-size:10pt;margin-bottom:8px}
.cus{font-size:10pt;margin:6px 0}
.pick{margin:10px 0;padding:8px 12px;border:2px solid #4A8BC2;background:#EAF2F9;border-radius:8px;font-weight:700;color:#1B2A56;display:flex;gap:10px;align-items:center}
.pick input{width:22px;height:22px}
table{border-collapse:collapse;width:100%;font-size:9.3pt;margin:6px 0}
th{background:#1B2A56;color:#fff;padding:4px 6px;text-align:left}
td{padding:3.5px 6px;border-bottom:1px solid #dfe6ee;vertical-align:top}
tr{break-inside:avoid}.r{text-align:right;white-space:nowrap}.c{text-align:center}
.g td{background:#EAF2F9;font-weight:700;color:#1B2A56}
.tot td{background:#1B2A56;color:#fff;font-weight:700;font-size:10.5pt}
.words{margin:6px 0;font-style:italic}
.warn{border-left:4px solid #E0A92E;background:#fff7e6;padding:6px 10px;margin:8px 0;font-size:9pt}
.notes{font-size:9pt;margin-top:8px}.notes ul{margin:3px 0 3px 18px;padding:0}
.sign{display:flex;justify-content:space-around;margin-top:22px;text-align:center;font-size:10pt;break-inside:avoid}
.sign div{min-width:40%}.sign small{color:#667}
.variant{display:none}.variant.on{display:block}
.unv{background:#fff7e6}
@media print{.pick{display:none}}
"""


def money(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".")


def qty_fmt(q: float) -> str:
    return str(int(q)) if float(q).is_integer() else f"{q:g}"


def _logo_data(pb: dict) -> str:
    import base64
    from .pricebook import DATA
    p = DATA / pb["company"].get("logo", "")
    if not p.is_file():
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()


def _variant_html(pb: dict, q: Quote, customer: str, date: str, show_banner_unverified: bool = True) -> str:
    c, t = pb["company"], pb["terms"]
    rows = []
    for gid, title, ls in q.groups:
        rows.append(f'<tr class="g"><td class="c">{gid}</td><td colspan="4">{e(title)}</td>'
                    f'<td class="r">{money(q.group_total(gid))}</td></tr>')
        for i, l in enumerate(ls, 1):
            cls = "" if l.verified else ' class="unv"'
            mark = "" if l.verified else " *"
            rows.append(f'<tr{cls}><td class="c">{i}</td><td><b>{e(l.item)}</b>{mark}<br><small>{e(l.spec)}</small></td>'
                        f'<td class="c">{e(l.unit)}</td><td class="c">{qty_fmt(l.qty)}</td>'
                        f'<td class="r">{money(l.price)}</td><td class="r">{money(l.total)}</td></tr>')
    total = round(q.total)
    unv = ""
    if q.unverified and show_banner_unverified:
        names = "; ".join(l.item for l in q.unverified)
        unv = (f'<div class="warn"><b>⚠ Giá tạm tính:</b> các dòng đánh dấu (*) là giá giả định hoặc chưa nhập giá '
               f'({e(names)}). Cần bổ sung/xác nhận trước khi gửi khách.</div>')
    greeting = t["greeting"].format(company_short=c["short"], customer=customer or "Quý khách")
    return f"""
<p class="cus">{e(greeting)}</p>
<p class="cus"><b>Phương án:</b> {e(STATE_VI[q.state])} — {q.kwp:g} kWp ({q.n_modules} tấm)</p>
{unv}
<table><thead><tr><th class="c" style="width:5%">TT</th><th>Hạng mục / Thông số</th><th class="c" style="width:8%">ĐVT</th>
<th class="c" style="width:7%">SL</th><th class="r" style="width:15%">Đơn giá (VNĐ)</th><th class="r" style="width:16%">Thành tiền (VNĐ)</th></tr></thead>
<tbody>{''.join(rows)}
<tr class="tot"><td colspan="5">TỔNG CỘNG (đã gồm VAT)</td><td class="r">{money(total)}</td></tr></tbody></table>
<p class="words"><b>Bằng chữ:</b> {e(vnd_in_words(total))}.</p>
<div class="notes"><b>Điều khoản thanh toán</b><ul>{''.join(f'<li>{e(x)}</li>' for x in t['payment'])}</ul>
<b>Ghi chú</b><ul>{''.join(f'<li>{e(x)}</li>' for x in t['notes'])}</ul></div>"""


def _page(pb: dict, body: str, date: str, script: str = "", title: str = "Báo giá") -> str:
    c = pb["company"]
    logo = _logo_data(pb)
    img = f'<img src="{logo}" alt="logo">' if logo else ""
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title><style>{CSS}</style></head>
<body><div class="wrap">
<div class="head">{img}<div><h1>{e(c['name'])}</h1><p>{e(c['slogan'])}</p>
<p>Địa chỉ: {e(c['address'])} · ĐT: {e(c['phone'])} · Email: {e(c['email'])}</p></div></div>
<h2>{e(pb.get("title", "BẢNG BÁO GIÁ"))}</h2><div class="sub">Sơ bộ · ngày {e(date)}</div>
{body}
<div class="sign"><div><b>KHÁCH HÀNG</b><br><small>(Ký, ghi rõ họ tên)</small></div>
<div><b>ĐẠI DIỆN {e(c['short'])}</b><br><small>(Ký, đóng dấu)</small></div></div>
</div>{script}</body></html>"""


def quotes_for(project: Project, cat, pb: Optional[dict] = None):
    """Tính 2 báo giá (storage / no_storage) từ thiết kế từng phương án."""
    from .project_io import variant_project
    from .sizing import auto_design
    from .climate import resolve_site
    pb = pb or load_pricebook()
    out = {}
    for st in ("storage", "no_storage"):
        vp = variant_project(project, st)
        if st == "no_storage":
            vp.system.storage_kwh = 0.0
        elif vp.system.storage_kwh <= 0:
            vp.system.storage_kwh = 16.0
        vp.site = resolve_site(vp.site)
        d = auto_design(vp, cat)
        out[st] = build_quote(pb, st, d.n_modules, round(d.n_modules * d.module.pmax_w / 1000, 2))
    return out


def interactive_html(project: Project, quotes: dict, pb: dict, date: Optional[str] = None,
                     default_state: str = "storage") -> str:
    date = date or dt.date.today().strftime("%d/%m/%Y")
    cust = project.customer.name
    blocks = "".join(
        f'<div class="variant" id="v-{st}">{_variant_html(pb, q, cust, date)}</div>' for st, q in quotes.items())
    body = (f'<p class="cus"><b>Khách hàng:</b> {e(cust or "—")} · {e(project.customer.address)}</p>'
            f'<label class="pick"><input type="checkbox" id="chk" {"checked" if default_state == "storage" else ""}>'
            f'Có pin lưu trữ (hybrid) — bỏ tick để xem giá phương án không lưu trữ</label>' + blocks)
    script = """<script>
var c=document.getElementById('chk');
function upd(){document.getElementById('v-storage').className='variant'+(c.checked?' on':'');
document.getElementById('v-no_storage').className='variant'+(c.checked?'':' on');}
c.addEventListener('change',upd);upd();</script>"""
    return _page(pb, body, date, script)


def static_html(project: Project, quote: Quote, pb: dict, date: Optional[str] = None) -> str:
    date = date or dt.date.today().strftime("%d/%m/%Y")
    cust = project.customer.name
    body = (f'<p class="cus"><b>Khách hàng:</b> {e(cust or "—")} · {e(project.customer.address)}</p>'
            + _variant_html(pb, quote, cust, date))
    return _page(pb, body, date)


def quote_xlsx(quote: Quote, path, pb: dict) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Báo giá"
    ws.append([pb["company"]["name"]])
    ws.append([f"BẢNG BÁO GIÁ — {STATE_VI[quote.state]} — {quote.kwp:g} kWp"])
    ws.append([])
    ws.append(["TT", "Hạng mục", "Thông số", "ĐVT", "SL", "Đơn giá (VNĐ)", "Thành tiền (VNĐ)", "Ghi chú"])
    hdr = ws.max_row
    for c in ws[hdr]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1B2A56")
    sub_rows = []
    for gid, title, ls in quote.groups:
        ws.append([gid, title])
        g = ws.max_row
        for c in ws[g]:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor="EAF2F9")
        first = g + 1
        for i, l in enumerate(ls, 1):
            ws.append([i, l.item, l.spec, l.unit, l.qty, l.price, None, "" if l.verified else "Giá giả định – cần xác nhận"])
            r = ws.max_row
            ws.cell(r, 7, f"=E{r}*F{r}")
        ws.cell(g, 7, f"=SUM(G{first}:G{ws.max_row})")
        sub_rows.append(g)
    ws.append(["", "TỔNG CỘNG (đã gồm VAT)", "", "", "", "", "=" + "+".join(f"G{r}" for r in sub_rows)])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for col, w in zip("ABCDEFGH", (5, 38, 40, 8, 6, 16, 18, 28)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=hdr + 1):
        for c in row[5:7]:
            c.number_format = "#,##0"
    ws.append([])
    ws.append(["", "Bằng chữ: " + vnd_in_words(round(quote.total)) + "."])
    path = Path(path)
    wb.save(path)
    return path
