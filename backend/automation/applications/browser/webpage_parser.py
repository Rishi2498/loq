from bs4 import BeautifulSoup


class WebPageParser:
    def parse(

    self,

    html,

):

        return BeautifulSoup(

            html,

            "html.parser",

        )
    def extract_text(

    self,

    html,

):

        return self.parse(

            html

        ).get_text(
            "\n",
            strip=True,
        )
    def extract_links(

    self,

    html,

):

        soup = self.parse(html)

        return [

            {

                "text": a.get_text(),

                "href": a.get("href"),

            }

            for a in soup.find_all("a")

        ]
    def extract_buttons(

    self,

    html,

):

        soup = self.parse(html)

        return [

            b.get_text(strip=True)

            for b in soup.find_all("button")

        ]
    def extract_forms(

    self,

    html,

):

        soup = self.parse(html)

        return soup.find_all("form")
    
    def extract_images(

    self,

    html,

):

        soup = self.parse(html)

        return [

            img.get("src")

            for img in soup.find_all("img")

        ]