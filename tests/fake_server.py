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
H = make_handler(Catalog.load(), "tok", analyzer=lambda *a, **k: json.loads(json.dumps(RESULT)))
print("fake server on", port, flush=True)
ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
