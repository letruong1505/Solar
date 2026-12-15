"""Bộ hồ sơ khách hàng: 1) hồ sơ kỹ thuật PDF  2) 3D bố trí pin & PCCC  3) 3D pin trên mái  4) báo giá (tick có/không lưu trữ)."""
from __future__ import annotations

import datetime as dt
import html
from pathlib import Path

from .bom import build_bom
from .catalog import Catalog
from .climate import resolve_site
from .models import Project
from .pricebook import build_quote, load_pricebook
from .project_io import variant_project
from .quote import interactive_html, quote_xlsx, static_html
from .sizing import auto_design
from . import dossier, threed
from .report import html_to_pdf

FILES = {"dossier": "01-Ho-so-ky-thuat", "placement": "02-3D-Bo-tri-Pin-Inverter-PCCC",
         "roof": "03-3D-Pin-tren-mai", "quote": "04-Bao-gia"}


def design_variants(project: Project, cat: Catalog):
    designs, boms = {}, {}
    for st in ("storage", "no_storage"):
        vp = variant_project(project, st)
        vp.system.storage_kwh = (vp.system.storage_kwh or 16.0) if st == "storage" else 0.0
        vp.site = resolve_site(vp.site)
        designs[st] = auto_design(vp, cat)
        boms[st] = build_bom(designs[st], vp, cat)
        project.site = vp.site
    return designs, boms


def build_package(project: Project, out_dir, cat: Catalog = None, pricebook: dict = None, pdf: bool = True,
                  today: dt.date = None, quote_mode: str = "pricebook") -> dict:
    """quote_mode: 'pricebook' (báo giá trọn gói theo bảng giá Nam Linh) | 'equipment' (chỉ thiết bị, giá từ danh mục)."""
    cat = cat or Catalog.load()
    pb = pricebook or load_pricebook()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    designs, boms = design_variants(project, cat)
    if quote_mode == "equipment":
        from .equip_quote import equipment_pricebook, equipment_quote
        pb = equipment_pricebook(pb)
        quotes = {st: equipment_quote(project, cat, d, st) for st, d in designs.items()}
    else:
        quotes = {st: build_quote(pb, st, d.n_modules, round(d.n_modules * d.module.pmax_w / 1000, 2)) for st, d in designs.items()}
    date = project.meta.get("date") or (today or dt.date.today()).strftime("%d/%m/%Y")
    result, warnings, pdf_errors = {}, [], []

    def write(name, text):
        p = out / name
        p.write_text(text, encoding="utf-8")
        return p

    # 2, 3: 3D
    page, w = threed.placement_html(project, cat, designs["storage"], designs["no_storage"])
    result["placement"] = write(FILES["placement"] + ".html", page)
    warnings += w
    if project.building is not None:
        page, w = threed.roof_html(project, cat, designs)
        result["roof"] = write(FILES["roof"] + ".html", page)
        warnings += w
    else:
        warnings.append("Bỏ qua 3D mái: project chưa có mục 'building'.")

    # 4: báo giá
    result["quote"] = write(FILES["quote"] + ".html", interactive_html(project, quotes, pb, date))
    for st, q in quotes.items():
        tag = "co-luu-tru" if st == "storage" else "khong-luu-tru"
        result[f"quote_xlsx_{tag}"] = quote_xlsx(q, out / f"{FILES['quote']}-{tag}.xlsx", pb)
        sp = write(f"{FILES['quote']}-{tag}.html", static_html(project, q, pb, date))
        if pdf:
            try:
                result[f"quote_pdf_{tag}"] = html_to_pdf(sp, out / f"{FILES['quote']}-{tag}.pdf")
            except RuntimeError as ex:
                pdf_errors.append(str(ex))
        sp.unlink()  # HTML tĩnh chỉ là bước trung gian cho PDF
    for q in quotes.values():
        if q.unverified:
            warnings.append("Báo giá có dòng giá GIẢ ĐỊNH chưa xác nhận: " + "; ".join(sorted({l.item for l in q.unverified})))
            break

    # 1: hồ sơ kỹ thuật
    dh = dossier.build_dossier(project, cat, designs, boms, quotes, pb)
    dp = write(FILES["dossier"] + ".html", dh)
    if pdf:
        try:
            result["dossier_pdf"] = html_to_pdf(dp, out / (FILES["dossier"] + ".pdf"))
            dp.unlink()
        except RuntimeError as ex:
            pdf_errors.append(str(ex))
            result["dossier"] = dp
    else:
        result["dossier"] = dp
    result["index"] = write("index.html", _index(project, pb, result, date))
    return {"files": result, "warnings": warnings + pdf_errors, "designs": designs, "quotes": quotes}


def _index(project: Project, pb: dict, files: dict, date: str) -> str:
    e = html.escape
    c = pb["company"]
    def link(key, title, desc):
        f = files.get(key)
        if f is None:
            return ""
        return f'<a class="card" href="{e(f.name)}"><b>{e(title)}</b><span>{e(desc)}</span></a>'
    cards = "".join([
        link("dossier_pdf", "1. Hồ sơ kỹ thuật (PDF)", "Phương án, so sánh, thông số thiết bị, pháp lý & tiến độ"),
        link("dossier", "1. Hồ sơ kỹ thuật", "Phương án, so sánh, thông số thiết bị, pháp lý & tiến độ"),
        link("placement", "2. 3D bố trí Pin & Inverter · PCCC", "Xoay 3D, vùng an toàn, khoảng trống PCCC"),
        link("roof", "3. 3D tấm pin trên mái", "Hướng mái, bóng nắng theo giờ/tháng"),
        link("quote", "4. Báo giá sơ bộ", "Tick chọn có / không pin lưu trữ"),
    ])
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(project.name)} – Hồ sơ</title><style>body{{font-family:Arial,sans-serif;background:#EAF2F9;margin:0;color:#1B2A56}}
.w{{max-width:560px;margin:0 auto;padding:18px 16px}}h1{{font-size:18px;margin:4px 0}}p{{color:#44556b;font-size:13px}}
.card{{display:block;background:#fff;border-radius:12px;padding:14px 16px;margin:10px 0;text-decoration:none;color:#1B2A56;border:1px solid #c8d8ea;box-shadow:0 2px 8px rgba(10,20,50,.08)}}
.card span{{display:block;color:#5c6b80;font-size:12.5px;margin-top:3px}}</style></head><body><div class="w">
<h1>{e(project.name)}</h1><p>{e(project.customer.name)} · {e(date)} · {e(c['name'])}</p>{cards}</div></body></html>"""
