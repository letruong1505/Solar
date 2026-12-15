"""Máy chủ trung gian cho app (Android/web): app gửi thông số + bản vẽ, máy chủ gọi Claude và trả kết quả.

- Khoá API Anthropic và bảng giá thiết bị nằm trên máy chủ (biến môi trường / file), KHÔNG nằm trong app.
- Đặt SOLARDESIGN_TOKEN để yêu cầu Authorization: Bearer <token>. Bắt buộc khi mở ra ngoài localhost.

POST /api/analyze  {project, notes?, want?, attachments:[{name, media_type, data(base64)}]} → {project, result}
POST /api/package  {project, quote_mode?}                                                   → application/zip
GET  /health
"""
from __future__ import annotations

import base64
import hmac
import io
import json
import os
import tempfile
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import ai
from .catalog import Catalog
from .climate import ClimateError, resolve_site
from .package import build_package
from .project_io import project_from_dict, project_to_dict

MAX_BODY = 40 * 1024 * 1024


def make_handler(catalog: Catalog, token: str | None, analyzer=ai.analyze):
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
            project = project_from_dict(req["project"])
            project.site = resolve_site(project.site)
            atts = []
            for a in req.get("attachments", []):
                atts.append(ai.attachment_block(a["name"], a["media_type"], base64.b64decode(a["data"], validate=True)))
            want = req.get("want", "both")
            result = analyzer(project, catalog, atts, req.get("notes", ""), want)
            ai.apply_result(project, catalog, result)
            self._json(200, {"project": project_to_dict(project), "result": result})

        def _package(self, req):
            project = project_from_dict(req["project"])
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
