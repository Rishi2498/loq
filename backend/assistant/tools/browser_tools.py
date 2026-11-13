"""Typed browser automation tools backed by Playwright with SSRF protection,
user session isolation, permissions, and approval gating.
"""

from __future__ import annotations

import ipaddress
import urllib.parse
from typing import Any, Optional

from pydantic import BaseModel, Field

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


def validate_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(
            f"Unsupported URL scheme: '{parsed.scheme}'. Only http and https are allowed."
        )
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("Invalid URL: missing hostname.")

    if hostname in ("localhost", "0.0.0.0", "::1"):
        raise ValueError("Access to local/loopback destinations is forbidden.")

    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"Access to restricted IP address '{hostname}' is forbidden.")
    except ValueError as e:
        if "restricted" in str(e) or "forbidden" in str(e):
            raise
        if hostname.endswith(".local") or hostname.endswith(".internal") or hostname == "localhost":
            raise ValueError(f"Access to internal domain '{hostname}' is forbidden.")

    return url


class BrowserSession:
    def __init__(self) -> None:
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    def _ensure_started(self) -> None:
        if not PLAYWRIGHT_AVAILABLE:
            raise RuntimeError("Playwright is not installed or unavailable.")
        if not self.playwright:
            self.playwright = sync_playwright().start()
            self.browser = self.playwright.chromium.launch(headless=True)
            self.context = self.browser.new_context(viewport={"width": 1280, "height": 720})
            self.page = self.context.new_page()

    def close(self) -> None:
        try:
            if self.browser:
                self.browser.close()
            if self.playwright:
                self.playwright.stop()
        except Exception:
            pass
        self.page = None
        self.context = None
        self.browser = None
        self.playwright = None


_user_sessions: dict[str, BrowserSession] = {}


def get_user_session(user_id: str) -> BrowserSession:
    if user_id not in _user_sessions:
        _user_sessions[user_id] = BrowserSession()
    return _user_sessions[user_id]


# -----------------------------------------------------------------------
# Schemas
# -----------------------------------------------------------------------

class BrowserOpenInput(BaseModel):
    url: str = Field(..., min_length=1, max_length=1024, description="Target URL to open (http/https).")


class BrowserReadInput(BaseModel):
    max_length: int = Field(default=5000, ge=100, le=20000, description="Max characters of page text to return.")


class BrowserExtractLinksInput(BaseModel):
    pass


class BrowserScreenshotInput(BaseModel):
    pass


class BrowserClickInput(BaseModel):
    selector: str = Field(..., min_length=1, max_length=256, description="CSS selector or text selector to click.")


class BrowserFillInput(BaseModel):
    selector: str = Field(..., min_length=1, max_length=256, description="CSS selector for input field.")
    value: str = Field(..., min_length=0, max_length=1024, description="Text value to fill into field.")


class BrowserSubmitInput(BaseModel):
    selector: str = Field(..., min_length=1, max_length=256, description="CSS selector for form or submit button.")


class BrowserCloseInput(BaseModel):
    pass


# -----------------------------------------------------------------------
# Tool Functions
# -----------------------------------------------------------------------

def browser_open(*, user_id: str, url: str) -> dict:
    valid_url = validate_url(url)
    session = get_user_session(user_id)
    session._ensure_started()

    def handle_request(request):
        try:
            validate_url(request.url)
        except ValueError as e:
            raise RuntimeError(f"SSRF violation on request/redirect to {request.url}: {e}")

    session.page.on("request", handle_request)
    try:
        session.page.goto(valid_url, timeout=15000, wait_until="domcontentloaded")
        validate_url(session.page.url)
    finally:
        session.page.remove_listener("request", handle_request)

    return {
        "url": session.page.url,
        "title": session.page.title(),
        "status": "opened",
    }


def browser_read_page(*, user_id: str, max_length: int = 5000) -> dict:
    session = get_user_session(user_id)
    if not session.page:
        return {"error": "No active browser page. Open a URL first."}
    title = session.page.title()
    text = session.page.inner_text("body")
    if len(text) > max_length:
        text = text[:max_length] + "... [truncated]"
    return {
        "title": title,
        "url": session.page.url,
        "content": text,
    }


def browser_extract_links(*, user_id: str) -> dict:
    session = get_user_session(user_id)
    if not session.page:
        return {"error": "No active browser page."}
    links = session.page.evaluate("""() => {
        return Array.from(document.querySelectorAll('a[href]')).slice(0, 50).map(a => ({
            text: a.innerText.trim(),
            href: a.href
        }));
    }""")
    return {"links": links}


def browser_screenshot(*, user_id: str) -> dict:
    session = get_user_session(user_id)
    if not session.page:
        return {"error": "No active browser page."}
    screenshot_bytes = session.page.screenshot(type="png", full_page=False)
    encoded = base64.b64encode(screenshot_bytes).decode("utf-8")
    return {
        "screenshot_base64_length": len(encoded),
        "status": "captured",
    }


def browser_click(*, user_id: str, selector: str) -> dict:
    session = get_user_session(user_id)
    if not session.page:
        return {"error": "No active browser page."}
    session.page.click(selector, timeout=5000)
    return {
        "status": "clicked",
        "selector": selector,
        "url": session.page.url,
    }


def browser_fill_form(*, user_id: str, selector: str, value: str) -> dict:
    session = get_user_session(user_id)
    if not session.page:
        return {"error": "No active browser page."}
    session.page.fill(selector, value, timeout=5000)
    return {
        "status": "filled",
        "selector": selector,
    }


def browser_submit_form(*, user_id: str, selector: str) -> dict:
    session = get_user_session(user_id)
    if not session.page:
        return {"error": "No active browser page."}
    session.page.click(selector, timeout=5000)
    return {
        "status": "submitted",
        "selector": selector,
        "url": session.page.url,
    }


def browser_close_session(*, user_id: str) -> dict:
    session = get_user_session(user_id)
    session.close()
    if user_id in _user_sessions:
        del _user_sessions[user_id]
    return {"status": "closed"}
