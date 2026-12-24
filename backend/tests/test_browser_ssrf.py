"""SSRF hardening for browser tools: DNS resolution, numeric IP spellings,
and real request interception (verified against a live Chromium when available)."""

import http.server
import socket
import threading

import pytest

from assistant.tools import browser_tools as bt


def _fake_resolver(mapping):
    def fake(host, port, *args, **kwargs):
        if host in mapping:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (mapping[host], 0))]
        raise socket.gaierror("no such host")

    return fake


def test_hostname_resolving_to_private_is_blocked(monkeypatch):
    monkeypatch.setattr(bt.socket, "getaddrinfo", _fake_resolver({"evil.example": "10.0.0.5"}))
    with pytest.raises(ValueError, match="restricted"):
        bt.validate_url_resolved("https://evil.example/")


def test_hostname_resolving_to_metadata_and_loopback_blocked(monkeypatch):
    monkeypatch.setattr(
        bt.socket, "getaddrinfo",
        _fake_resolver({"a.example": "169.254.169.254", "b.example": "127.0.0.1", "c.example": "100.64.0.1"}),
    )
    for host in ("a.example", "b.example", "c.example"):
        with pytest.raises(ValueError):
            bt.validate_url_resolved(f"http://{host}/")


def test_public_resolution_allowed(monkeypatch):
    monkeypatch.setattr(bt.socket, "getaddrinfo", _fake_resolver({"ok.example": "93.184.216.34"}))
    assert bt.validate_url_resolved("https://ok.example/x") == "https://ok.example/x"


def test_unresolvable_host_fails_closed(monkeypatch):
    monkeypatch.setattr(bt.socket, "getaddrinfo", _fake_resolver({}))
    with pytest.raises(ValueError, match="could not be resolved"):
        bt.validate_url_resolved("https://nope.example/")


@pytest.mark.parametrize("url", [
    "http://2130706433/",            # decimal 127.0.0.1
    "http://0x7f.0.0.1/",            # hex
    "http://127.1/",                 # short form
    "http://017700000001/",          # octal
])
def test_non_dotted_ip_spellings_blocked(url):
    with pytest.raises(ValueError):
        bt.validate_url_resolved(url)


@pytest.mark.parametrize("url", [
    "http://[::ffff:127.0.0.1]/",
    "http://[::ffff:10.0.0.1]/",
    "http://localhost./",
    "http://LOCALHOST/",
    "http://foo.localhost/",
    "http://100.64.0.1/",
    "http://user:pw@example.com/",
    "http://printer.home.arpa/",
])
def test_literal_bypasses_blocked(url):
    with pytest.raises(ValueError):
        bt.validate_url(url)


def test_route_guard_aborts_blocked_and_continues_allowed(monkeypatch):
    monkeypatch.setattr(bt.socket, "getaddrinfo", _fake_resolver({"ok.example": "93.184.216.34"}))
    session = bt.BrowserSession()
    handler = bt._route_guard(session)

    class Req:
        def __init__(self, url):
            self.url = url

    class Route:
        def __init__(self):
            self.action = None

        def abort(self, reason):
            self.action = ("abort", reason)

        def continue_(self):
            self.action = ("continue",)

    for url, expected in [
        ("https://ok.example/a", "continue"),
        ("http://127.0.0.1:1/", "abort"),
        ("http://169.254.169.254/latest/meta-data", "abort"),
        ("data:text/plain,hi", "continue"),
    ]:
        route = Route()
        handler(route, Req(url))
        assert route.action[0] == expected, url
    assert len(session.blocked) == 2


# ---- Real Chromium: a local server must never receive a request ----------

class _Hits(http.server.BaseHTTPRequestHandler):
    hits: list = []

    def do_GET(self):  # noqa: N802
        type(self).hits.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<html><title>internal</title>secret</html>")

    def log_message(self, *a):
        pass


@pytest.fixture()
def local_server():
    _Hits.hits = []
    srv = http.server.HTTPServer(("127.0.0.1", 0), _Hits)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv.server_address[1], _Hits.hits
    srv.shutdown()


@pytest.fixture()
def live_session():
    if not bt.PLAYWRIGHT_AVAILABLE:
        pytest.skip("Playwright not installed")
    s = bt.BrowserSession()
    try:
        s._ensure_started()
    except Exception as exc:  # browser binary missing
        s.close()
        pytest.skip(f"Chromium unavailable: {exc}")
    yield s
    s.close()


def test_live_main_navigation_to_loopback_is_aborted(live_session, local_server):
    port, hits = local_server
    with pytest.raises(Exception):
        live_session.page.goto(f"http://127.0.0.1:{port}/secret", timeout=5000)
    assert hits == []
    assert live_session.blocked


def test_live_decimal_ip_spelling_never_reaches_server(live_session, local_server):
    port, hits = local_server
    with pytest.raises(Exception):
        live_session.page.goto(f"http://2130706433:{port}/", timeout=5000)
    assert hits == []


def test_live_subresource_to_loopback_is_aborted(live_session, local_server):
    port, hits = local_server
    live_session.page.goto("about:blank")
    live_session.page.set_content(f'<img src="http://127.0.0.1:{port}/pixel">')
    live_session.page.wait_for_timeout(500)
    assert hits == []
    assert any("127.0.0.1" in b for b in live_session.blocked)
