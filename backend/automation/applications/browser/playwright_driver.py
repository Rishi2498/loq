from __future__ import annotations

from playwright.sync_api import sync_playwright


class PlaywrightDriver:

    def __init__(self):

        self.playwright = None

        self.browser = None

        self.context = None

        self.page = None
    
    def launch(

    self,

    browser="chromium",

    headless=False,

):

        self.playwright = sync_playwright().start()

        if browser == "firefox":

            self.browser = self.playwright.firefox.launch(

                headless=headless

            )

        elif browser == "webkit":

            self.browser = self.playwright.webkit.launch(

                headless=headless

            )

        else:

            self.browser = self.playwright.chromium.launch(

                headless=headless

            )

        self.context = self.browser.new_context()

        self.page = self.context.new_page()

        return self.page
    
    def close(self):

        if self.browser:

            self.browser.close()

        if self.playwright:

            self.playwright.stop()
    def goto(

    self,

    url: str,

):
        self.page.goto(url)

        return True
    def click(

    self,

    selector,

):

        self.page.click(selector)

    def fill(

    self,

    selector,

    value,

):

        self.page.fill(

            selector,

            value,

        )

    def type(

    self,

    selector,

    value,

):

        self.page.type(

            selector,

            value,

        )

    def press(

    self,

    selector,

    key,

):

        self.page.press(

            selector,

            key,

        )

    def wait(

    self,

    seconds,

):

        self.page.wait_for_timeout(

            seconds * 1000

        )

    def screenshot(

    self,

    path,

):

        self.page.screenshot(

            path=path

        )

    def html(self):

     return self.page.content()
    
    def current_url(self):

        return self.page.url