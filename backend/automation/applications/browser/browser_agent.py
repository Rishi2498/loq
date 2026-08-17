from automation.browser.playwright_driver import PlaywrightDriver
from automation.browser.webpage_parser import WebPageParser


class BrowserAgent:

    def __init__(self):

        self.driver = PlaywrightDriver()

        self.parser = WebPageParser()
    def start(

    self,

    headless=False,

):

        self.driver.launch(

            headless=headless

        )

    def open(

    self,

    url,

):

        self.driver.goto(url)

    def google(

    self,

    query,

):

        self.driver.goto(

            "https://www.google.com"

        )

        self.driver.fill(

            'textarea[name="q"]',

            query,

        )

        self.driver.press(

            'textarea[name="q"]',

            "Enter",

        )

    def page_text(self):

        html = self.driver.html()

        return self.parser.extract_text(

            html

        )
    
    def links(self):

        html = self.driver.html()

        return self.parser.extract_links(

            html

        )
    def screenshot(

    self,

    path,

):

        self.driver.screenshot(path)

    def stop(self):

        self.driver.close() 