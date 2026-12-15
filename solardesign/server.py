"""Máy chủ trung gian cho app (Android/web): app gửi thông số + bản vẽ, máy chủ gọi Claude và trả kết quả.

- Khoá API Anthropic và bảng giá thiết bị nằm trên máy chủ (biến môi trường / file), KHÔNG nằm trong app.
- Đặt SOLARDESIGN_TOKEN để yêu cầu Authorization: Bearer <token>. Bắt buộc khi mở ra ngoài localhost.

POST /api/analyze  {project, notes?, want?, prefs? {module_id, inverter_id, battery_id}, n_options? (1-3), attachments:[{name, media_type, data(base64)}]} → 202 {job_id}
GET  /api/jobs/<id> → {status: running|done|error, stage, elapsed_s, [project, result, verification] | [error]}
POST /api/package  {project, quote_mode?, choose? {storage: 2}}                                                   → application/zip
GET  /api/catalog → {modules, inverters, batteries} (id, name, spec; không giá)
GET  /health

Phân tích Claude có thể mất 1–3 phút nên chạy nền (job); `stage` là bước THẬT mà máy chủ đang làm.
"""
from __future__ import annotations

import base64
import hmac
import io
import json
import os
import secrets
import tempfile
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import ai
from .catalog import Catalog
from .climate import ClimateError, resolve_site
from .package import build_package
from .project_io import project_from_dict, project_to_dict

MAX_BODY = 40 * 1024 * 1024
JOB_TTL_S = 3600
STAGES = {"climate": "Tra khí hậu theo toạ độ", "claude": "Claude đang đọc bản vẽ và thiết kế phương án",
          "verify": "Kiểm tra lại bằng tính toán (string, MPPT, bố trí)", "done": "Hoàn tất"}


class Jobs:
    def __init__(self):
        self._d, self._lock = {}, threading.Lock()

    def create(self) -> str:
        jid = secrets.token_urlsafe(12)
        with self._lock:
            now = time.time()
            for k in [k for k, v in self._d.items() if now - v["t0"] > JOB_TTL_S]:
                del self._d[k]
            self._d[jid] = {"status": "running", "stage": "queued", "t0": now}
        return jid

    def update(self, jid, **kw):
        with self._lock:
            self._d[jid].update(kw)

    def get(self, jid):
        with self._lock:
            j = self._d.get(jid)
            return None if j is None else dict(j, elapsed_s=round(time.time() - j["t0"], 1))


def _verify_one(project, catalog, st) -> dict:
    from .bom import build_bom
    from .project_io import variant_project
    from .sizing import auto_design
    vp = variant_project(project, st)
    try:
        d = auto_design(vp, catalog)
        b = build_bom(d, vp, catalog)
        return {"ok": True, "modules": d.n_modules, "kwp": round(d.kwp, 2), "strings": f"{d.n_strings} x {d.modules_per_string}",
                "dc_ac": round(d.dc_ac_ratio, 2), "annual_kwh": b.summary.get("annual_yield_kwh"),
                "warnings": list(dict.fromkeys(d.warnings + b.warnings))}
    except Exception as ex:  # noqa: BLE001 — DesignError, thiếu khí hậu...
        return {"ok": False, "error": str(ex)}


def verify(project, catalog) -> dict:
    """Chạy lại thiết kế bằng phần mềm cho TỪNG lựa chọn BOM của Claude.
    Khoá: "storage#2" = lựa chọn 2 của phương án có pin; "storage" = lựa chọn đang áp trong project."""
    import copy
    out = {}
    for st in project.variants:
        out[st] = _verify_one(project, catalog, st)
    for st, opts in project.meta.get("options", {}).items():
        for n, o in opts.items():
            q = copy.copy(project)
            q.variants = {st: o["spec"]}
            out[f"{st}#{n}"] = _verify_one(q, catalog, st)
    return out


def apply_choice(project, choose: dict) -> None:
    """Áp lựa chọn BOM của người dùng ({"storage": 2}) vào project trước khi dựng hồ sơ."""
    opts = project.meta.get("options", {})
    for st, n in (choose or {}).items():
        o = opts.get(st, {}).get(str(n))
        if o is None:
            raise ValueError(f"Không có lựa chọn {n} cho phương án {st}")
        project.variants[st] = o["spec"]
        ai_meta = project.meta.get("ai")
        if ai_meta and "rationale" in ai_meta:
            ai_meta["rationale"][st] = f'{o["name"]}: {o["rationale"]}'
    # bỏ phương án không còn lựa chọn hợp lệ
    for st in list(project.variants):
        if st not in (choose or {}) and st in opts and len(opts[st]) > 1:
            pass  # giữ lựa chọn mặc định


def make_handler(catalog: Catalog, token: str | None, analyzer=ai.analyze):
    jobs = Jobs()

    class H(BaseHTTPRequestHandler):
        server_version = "SolarDesign"

        def log_message(self, fmt, *args):  # không ghi nội dung request (có thể chứa dữ liệu khách)
            pass

        def _send(self, code: int, body: bytes, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode())

        def _auth(self) -> bool:
            if not token:
                return True
            got = self.headers.get("Authorization", "")
            return hmac.compare_digest(got, f"Bearer {token}")

        def do_GET(self):
            if self.path == "/health":
                self._json(200, {"ok": True, "model": ai.MODEL})
            elif self.path == "/api/catalog":
                if not self._auth():
                    return self._json(401, {"error": "Sai hoặc thiếu token"})
                self._json(200, ai.catalog_listing(catalog))
            elif self.path.startswith("/api/jobs/"):
                if not self._auth():
                    return self._json(401, {"error": "Sai hoặc thiếu token"})
                j = jobs.get(self.path.rsplit("/", 1)[1])
                if j is None:
                    return self._json(404, {"error": "Không có job (đã hết hạn?)"})
                j["stage_text"] = STAGES.get(j["stage"], j["stage"])
                self._json(200, j)
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self):
            if not self._auth():
                return self._json(401, {"error": "Sai hoặc thiếu token"})
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._json(413, {"error": f"Dung lượng yêu cầu phải trong (0, {MAX_BODY // 2**20}] MB"})
            try:
                req = json.loads(self.rfile.read(n))
                if self.path == "/api/analyze":
                    return self._analyze(req)
                if self.path == "/api/package":
                    return self._package(req)
                return self._json(404, {"error": "not found"})
            except (ai.AiError, ClimateError, ValueError, KeyError, TypeError) as ex:
                return self._json(400, {"error": str(ex)})
            except Exception:  # noqa: BLE001 — không lộ chi tiết nội bộ ra ngoài
                return self._json(500, {"error": "Lỗi máy chủ"})

        def _analyze(self, req):
            project = project_from_dict(req["project"])  # kiểm tra đầu vào ngay, lỗi → 400
            atts = [ai.attachment_block(a["name"], a["media_type"], base64.b64decode(a["data"], validate=True))
                    for a in req.get("attachments", [])]
            want, notes = req.get("want", "both"), req.get("notes", "")
            prefs, n_options = req.get("prefs") or {}, int(req.get("n_options") or 1)
            jid = jobs.create()

            def work():
                try:
                    jobs.update(jid, stage="climate")
                    project.site = resolve_site(project.site)
                    jobs.update(jid, stage="claude")
                    extra = {"prefs": prefs, "n_options": n_options} if (prefs or n_options > 1) else {}
                    result = analyzer(project, catalog, atts, notes, want, **extra)
                    jobs.update(jid, stage="verify")
                    ai.apply_result(project, catalog, result)
                    ver = verify(project, catalog)
                    jobs.update(jid, status="done", stage="done", result=result, verification=ver, project=project_to_dict(project))
                except (ai.AiError, ClimateError, ValueError, KeyError) as ex:
                    jobs.update(jid, status="error", error=str(ex))
                except Exception:  # noqa: BLE001 — không lộ chi tiết nội bộ
                    jobs.update(jid, status="error", error="Lỗi máy chủ khi phân tích")
            threading.Thread(target=work, daemon=True).start()
            self._json(202, {"job_id": jid})

        def _package(self, req):
            project = project_from_dict(req["project"])
            apply_choice(project, req.get("choose") or {})
            mode = req.get("quote_mode", "equipment")
            if mode not in ("equipment", "pricebook"):
                raise ValueError("quote_mode không hợp lệ")
            with tempfile.TemporaryDirectory() as td:
                res = build_package(project, td, catalog, pdf=True, quote_mode=mode)
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                    for f in sorted(Path(td).iterdir()):
                        z.write(f, f.name)
                    z.writestr("canh-bao.txt", "\n".join(res["warnings"]) or "Không có cảnh báo")
            self._send(200, buf.getvalue(), "application/zip")
    return H


def serve(host: str, port: int, catalog: Catalog | None = None):
    token = os.environ.get("SOLARDESIGN_TOKEN")
    if host not in ("127.0.0.1", "localhost", "::1") and not token:
        raise SystemExit("Mở máy chủ ra ngoài localhost bắt buộc đặt SOLARDESIGN_TOKEN (và nên chạy sau HTTPS).")
    cat = catalog or Catalog.load()
    httpd = ThreadingHTTPServer((host, port), make_handler(cat, token))
    print(f"SolarDesign server: http://{host}:{port}  (model {ai.MODEL}; {'có' if token else 'không'} token)")
    httpd.serve_forever()
