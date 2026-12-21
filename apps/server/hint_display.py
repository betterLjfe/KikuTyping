"""Convert Anki Hint markup to plain text blocks. Never forward tags or attributes."""
import re
from html.parser import HTMLParser

from pydantic import BaseModel


class HintBlock(BaseModel):
    kind: str
    cells: list[str]


class HintParser(HTMLParser):
    boundaries = {"div", "p", "li", "ul", "ol", "br", "hr", "table", "tr",
                  "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__()
        self.blocks = []
        self.parts = []
        self.row = None
        self.header = False
        self.heading = self.bold = self.item = 0
        self.only_bold = True
        self.ignore = None

    def flush(self):
        if self.row is not None:
            return
        text = "".join(self.parts).strip()
        if text:
            kind = "item" if self.item else "heading" if self.heading or self.only_bold else "text"
            self.blocks.append(HintBlock(kind=kind, cells=[text]))
        self.parts = []
        self.only_bold = True

    def handle_starttag(self, tag, attrs):
        if self.ignore:
            return
        if tag in ("script", "style", "iframe", "template"):
            self.ignore = tag
            return
        if tag in self.boundaries:
            self.flush()
        if tag == "tr":
            self.row = []
            self.header = False
        elif tag in ("td", "th") and self.row is not None:
            self.header |= tag == "th"
            self.row.append("")
        elif tag == "br" and self.row:
            self.row[-1] += "\n"
        elif tag == "li":
            self.item += 1
        elif tag in ("strong", "b"):
            self.bold += 1
        elif re.fullmatch("h[1-6]", tag):
            self.heading += 1

    def handle_endtag(self, tag):
        if self.ignore:
            if self.ignore == tag:
                self.ignore = None
            return
        if tag in self.boundaries:
            self.flush()
        if tag in ("tr", "table") and self.row is not None:
            if any(c.strip() for c in self.row):
                self.blocks.append(HintBlock(kind="header" if self.header else "row",
                                             cells=[c.strip() for c in self.row]))
            self.row = None
        elif tag == "li":
            self.item = max(0, self.item - 1)
        elif tag in ("strong", "b"):
            self.bold = max(0, self.bold - 1)
        elif re.fullmatch("h[1-6]", tag):
            self.heading = max(0, self.heading - 1)

    def handle_data(self, data):
        if self.ignore:
            return
        if self.row is not None:
            if self.row:
                self.row[-1] += data
            return
        for i, line in enumerate(data.split("\n")):
            if i:
                self.flush()
            self.parts.append(line)
            if line.strip() and not self.bold:
                self.only_bold = False


def hint_blocks(note, meaning, clean_field):
    if note.get("modelName") != "VideoBasic" or not meaning:
        return []
    raw = note["fields"].get("Hint", {}).get("value", "")
    if not raw or clean_field(raw) != meaning:
        return []
    parser = HintParser()
    parser.feed(re.sub(r"\[sound:[^\]]+\]", "", raw, flags=re.I))
    parser.close()
    parser.flush()
    return parser.blocks
