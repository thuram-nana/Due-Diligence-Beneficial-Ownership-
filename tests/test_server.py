# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""The local server: who may talk to it, and the whole path over HTTP."""
import http.client
import json
import threading
import time
import urllib.parse

import pytest

from sigil_dd import example, report
from sigil_dd.api import Api
from sigil_dd.server import serve
from sigil_dd.workspace import Workspace


class Client:
    def __init__(self, port, cookie=None):
        self.port, self.cookie = port, cookie

    def call(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        h = {"X-SDD": "1", "X-Reviewer": urllib.parse.quote("Zoé Test")}
        if self.cookie:
            h["Cookie"] = self.cookie
        h.update({k.replace("_", "-"): v for k, v in headers.items() if v is not None})
        for k in [k for k, v in headers.items() if v is None]:
            h.pop(k.replace("_", "-"), None)
        data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
        c.putrequest(method, path, skip_host="Host" in h)
        for k, v in h.items():
            c.putheader(k, v)
        if data is not None:
            c.putheader("Content-Length", str(len(data)))
        c.endheaders(data)
        r = c.getresponse()
        out = r.read()
        c.close()
        return r, out

    def json(self, method, path, body=None, status=200, **headers):
        r, out = self.call(method, path, body, **headers)
        assert r.status == status, (r.status, out[:300])
        return json.loads(out)


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    httpd, link = serve(Api(Workspace(str(tmp_path_factory.mktemp("w")))), port=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1], link
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture(scope="module")
def app(srv):
    port, link = srv
    r, _ = Client(port).call("GET", link.split(str(port), 1)[1])
    assert r.status == 303
    cookie = r.getheader("Set-Cookie")
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    return Client(port, cookie.split(";")[0])


def test_nothing_without_the_key(srv):
    port, _ = srv
    for path in ("/", "/app.js", "/api/cases", "/api/app", "/open?key=wrong", "/open"):
        r, out = Client(port).call("GET", path)
        assert r.status == 403, path
        assert b"case" not in out
    assert Client(port, f"sdd{port}=wrong").call("GET", "/api/cases")[0].status == 403


def test_other_sites_are_refused(srv, app):
    port, _ = srv
    assert app.call("GET", "/api/cases", Host=f"evil.example:{port}")[0].status == 403          # DNS rebinding
    assert app.call("GET", "/api/cases", Host=f"localhost:{port}")[0].status == 200
    assert app.call("POST", "/api/cases", {"title": "x"}, Origin="https://evil.example")[0].status == 403
    assert app.call("POST", "/api/cases", {"title": "x"}, X_SDD=None)[0].status == 403
    assert app.json("GET", "/api/cases") == {"cases": []}


def test_headers_and_files(app):
    r, out = app.call("GET", "/")
    assert r.status == 200 and b"<div id=\"app\">" in out
    csp = r.getheader("Content-Security-Policy")
    assert "default-src 'none'" in csp and "unsafe" not in csp and "http" not in csp
    assert r.getheader("X-Content-Type-Options") == "nosniff" and r.getheader("Cache-Control") == "no-store"
    for path in ("/../sigil_dd/api.py", "/%2e%2e/api.py", "/..%2fapi.py", "/fonts/../../api.py", "/nothing.js"):
        assert app.call("GET", path)[0].status == 404, path
    assert app.call("GET", "/fonts/sans-400.woff2")[0].getheader("Content-Type") == "font/woff2"
    assert app.call("PUT", "/api/cases")[0].status == 405 and app.call("GET", "/api/nothing")[0].status == 404


def test_the_report_takes_its_look_from_a_file(app):
    """The policy above lets no style stand in the page itself, so the preview of the report links to its rules,
    and nothing inside the report may carry a style of its own."""
    r, out = app.call("GET", "/report.css")
    assert r.status == 200 and r.getheader("Content-Type").startswith("text/css") and out.decode() == report.CSS
    assert app.call("GET", "/styles.css")[0].getheader("Content-Type").startswith("text/css")
    cid = app.json("POST", "/api/cases/example", {"lang": "en"})["id"]
    r, page = app.call("GET", f"/api/cases/{cid}/report?lang=en")
    page = page.decode()
    assert report.CSS in page, "a saved report stands alone"
    inside = page[page.index("<body"):]
    inside = inside[inside.index(">") + 1:]
    assert r.status == 200 and " style=" not in inside and "<style" not in inside and "<link" not in inside


def test_whole_path_over_http(app):
    cid = app.json("POST", "/api/cases", {"title": "Wer liefert was? <b>&", "basis": "invented"})["id"]
    for name, about, en, _ in example.SOURCES:
        up = app.json("POST", f"/api/cases/{cid}/uploads?name={urllib.parse.quote(name)}", example.open_file(name))
        if up["format"] != "bods":
            seen = app.json("POST", f"/api/cases/{cid}/uploads/{up['upload']}/preview", {"mapping": up["suggested"], "sheet": up["reading"].get("sheet")})
            assert seen["first"]
        app.json("POST", f"/api/cases/{cid}/sources", {"upload": up["upload"], "mapping": up.get("suggested"), "about": {**about, "name": en}})
    j = app.json("POST", f"/api/cases/{cid}/runs", {"settings": {"threshold": 0.6}})
    assert app.json("POST", f"/api/cases/{cid}/runs", {}, status=409)["error"] == "busy"
    t = time.time()
    while j["state"] == "running" and time.time() - t < 60:
        time.sleep(0.1)
        j = app.json("GET", f"/api/jobs/{j['id']}")
    assert j["state"] == "done" and j["run"] == "R1"
    got = app.json("GET", f"/api/cases/{cid}/matches?verdict=candidate&view=strong,unclear&kind=person")
    m = got["items"][0]
    out = app.json("POST", f"/api/cases/{cid}/matches/{m['id']}/decision", {"verdict": "supported", "reason": "même date", "seen": None})
    assert out["decisions"][0]["actor"] == "Zoé Test"
    r, body = app.call("GET", f"/api/cases/{cid}/matches/{m['id']}/evidence")
    ev = json.loads(body)
    assert r.status == 200 and ev["check"]["ok"] and "attachment" in r.getheader("Content-Disposition")
    h = app.json("GET", f"/api/cases/{cid}/history?count=1")["items"][0]
    import hashlib
    assert h["type"] == "exported" and h["data"]["sha256"] == hashlib.sha256(body).hexdigest()
    r, sdd = app.call("GET", f"/api/cases/{cid}/file")
    other = app.json("POST", "/api/cases/bring-in", sdd)["id"]
    assert app.json("GET", f"/api/cases/{other}/verify") == app.json("GET", f"/api/cases/{cid}/verify")
    assert app.json("DELETE", f"/api/cases/{other}?title=wrong", status=422)["error"] == "title_differs"
    app.json("DELETE", f"/api/cases/{other}?title={urllib.parse.quote('Wer liefert was? <b>&')}")
    app.json("GET", f"/api/cases/{other}", status=404)


@pytest.mark.parametrize("name, body, code", [
    ("a.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600, "file_old_excel"), ("a.pdf", b"%PDF-1.7 ...", "file_pdf"), ("a.csv", b"", "file_empty"),
    ("a.json", b"{", "file_unreadable"), ("a.json", b"[" * 100000, "file_unreadable"), ("a.png", b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4, "file_unknown")],
    ids=["old excel", "pdf", "empty", "cut json", "deep json", "picture"])
def test_bad_files_get_a_plain_answer(app, name, body, code):
    cid = app.json("POST", "/api/cases", {"title": "bad files"})["id"]
    assert app.json("POST", f"/api/cases/{cid}/uploads?name={name}", body, status=400)["error"] == code


def test_openapi_lists_every_route(app):
    spec = app.json("GET", "/api/openapi.json")
    assert "/api/cases/{c}/matches/{m}/decision" in spec["paths"] and len(spec["paths"]) > 20
