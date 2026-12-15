"""Máy chủ thử nghiệm: dùng Claude GIẢ (kết quả cố định) để thử app/engine mà không cần khoá API.
    python tests/fake_server.py 8799   (token: tok)"""
import json
import sys
from http.server import ThreadingHTTPServer

sys.path.insert(0, ".")
from solardesign.catalog import Catalog
from solardesign.server import make_handler
from tests.test_ai import RESULT

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8799
def fake(*a, **k):
    r = json.loads(json.dumps(RESULT))
    if k.get("n_options", 1) > 1:
        r["plans"][0].update(option=1, option_name="Cân bằng")
        r["plans"][1].update(option=1, option_name="Tiết kiệm")
        for p in list(r["plans"]):
            if p["variant"] == "no_storage":
                q = dict(p, option=2, option_name="Mở rộng", total_modules=6, modules_per_string=6, n_strings=1, rationale="6 tấm = 3,72 kWp, rẻ hơn.")
            else:
                q = dict(p, option=2, option_name="Dự phòng cao", rationale="Cùng cấu hình, nhấn mạnh dự phòng.")
            r["plans"].append(q)
    return r


H = make_handler(Catalog.load(), "tok", analyzer=fake)
print("fake server on", port, flush=True)
ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
