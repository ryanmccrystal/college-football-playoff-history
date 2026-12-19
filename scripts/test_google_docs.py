
import re
import urllib.request
from html.parser import HTMLParser

DOC_URL = (
    "https://docs.google.com/document/d/e/"
    "2PACX-1vSsMHs-ahU1ztpUAuZkh3B-ptQWVau5RkzA5pElhiafFZRzP7O8ktviJfhd3V1Ez4LxnU3UohYKgqAQ/pub?output=html"
)


class GoogleDocParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocks = []
        self.current = []
        self.in_block = False

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "h1", "h2", "h3", "li"):
            self.in_block = True
            self.current = []

    def handle_data(self, data):
        if self.in_block:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag in ("p", "h1", "h2", "h3", "li"):
            text = " ".join("".join(self.current).split())
            if text:
                self.blocks.append(text)
            self.in_block = False
            self.current = []


def main():
    print("Downloading Google Doc...")

    request = urllib.request.Request(
        DOC_URL,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8")

    parser = GoogleDocParser()
    parser.feed(html)

    print(f"\nFound {len(parser.blocks)} text blocks.\n")

    current_game = None
    game_count = 0

    for block in parser.blocks:
        match = re.match(
            r"^(.+?)[/\-–](.+?)\s+(20\d{2})$",
            block
        )

        if match:
            current_game = block
            game_count += 1
            print(f"\nGAME: {current_game}")
        elif current_game:
            print(f"  - {block}")

    print(f"\nTotal game headings found: {game_count}")


if __name__ == "__main__":
    main()
