import pytest
from assistant.tools.browser_tools import validate_url, browser_open, browser_read_page
from assistant.tools.registry import registry


def test_ssrf_validation_valid():
    assert validate_url("https://example.com") == "https://example.com"
    assert validate_url("http://github.com/path") == "http://github.com/path"


def test_ssrf_validation_blocked():
    blocked_urls = [
        "http://localhost/path",
        "https://127.0.0.1:8000/",
        "http://[::1]/",
        "http://0.0.0.0/",
        "http://10.0.0.1/",
        "http://192.168.1.1/",
        "http://172.16.0.1/",
        "http://169.254.169.254/",
        "ftp://example.com",
        "file:///etc/passwd",
        "http://internal.local/",
    ]
    for url in blocked_urls:
        with pytest.raises(ValueError):
            validate_url(url)


def test_browser_tools_registered():
    browser_tools = [
        "browser_open",
        "browser_read_page",
        "browser_extract_links",
        "browser_screenshot",
        "browser_click",
        "browser_fill_form",
        "browser_submit_form",
        "browser_close_session",
    ]
    for name in browser_tools:
        tool = registry.get(name)
        assert tool is not None
        assert tool.name == name


def test_browser_read_no_page():
    res = browser_read_page(user_id="test-user")
    assert "error" in res
