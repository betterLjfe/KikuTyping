"""Extract display data from VideoBasic without sending executable markup."""
import html
import re
from audio_tracks import MEDIA_PATTERN
from html.parser import HTMLParser

from pydantic import BaseModel


def clean_field(value: str) -> str:
    text = html.unescape(value or "")
    text = MEDIA_PATTERN.sub("", text)
    # Remove ruby annotations before flattening HTML, including breaks inside readings.
    text = re.sub(r"<(rt|rp|rtc)\b[^>]*>.*?</\1\s*>", "", text, flags=re.I | re.S)
    text = re.sub(r"<br\s*/?>|</(?:div|p|li|tr)>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]*>", "", text)
    return re.sub(r"\s+", " ", text).strip()


class Segment(BaseModel):
    text: str
    status: str = ""
    reading: str = ""


class Vocabulary(BaseModel):
    word: str
    definition: str = ""


class VideoDisplay(BaseModel):
    lines: list[list[Segment]]
    words: list[Vocabulary]
    terms: list[str] = []


COLORS = {
    "#ff646b": "new", "#ffd75b": "learning", "#997000": "learning",
    "#247446": "remembered", "#63e79a": "remembered",
}


STATUS_NAMES = {
    "new": "new", "unknown": "new", "learning": "learning",
    "remembered": "remembered", "known": "remembered", "learned": "remembered",
    "ignored": "ignored", "ignore": "ignored", "skip": "ignored", "skipped": "ignored",
}


class SubtitleParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = [[]]
        self.styles = [""]
        self.annotation = ""
        self.ruby = False

    def newline(self):
        if self.lines[-1]:
            self.lines.append([])

    def handle_starttag(self, tag, attrs):
        if tag == "span":
            attributes = dict(attrs)
            status = STATUS_NAMES.get((attributes.get("data-status") or "").strip().lower())
            style = (attributes.get("style") or "").lower()
            if status is None:
                fallback = "underline" if "underline" in style else self.styles[-1]
                status = next((s for color, s in COLORS.items() if color in style), fallback)
            self.styles.append(status)
        elif tag == "ruby":
            self.ruby = True
        elif tag in ("rt", "rp"):
            self.annotation = tag
        elif tag in ("br", "tr", "div", "p") and not self.annotation:
            self.newline()

    def handle_endtag(self, tag):
        if tag == "span" and len(self.styles) > 1:
            self.styles.pop()
        elif tag == "ruby":
            self.ruby = False
            self.annotation = ""
        elif tag == self.annotation:
            self.annotation = ""
        elif tag in ("tr", "div", "p") and not self.annotation:
            self.newline()

    def handle_data(self, data):
        if self.annotation:
            if self.annotation == "rt" and self.ruby and self.lines[-1]:
                self.lines[-1][-1].reading += data.strip()
            return
        for index, text in enumerate(data.replace("\r", "").split("\n")):
            if index:
                self.newline()
            if text and (text.strip() or self.lines[-1]):
                self.lines[-1].append(Segment(text=text, status=self.styles[-1]))


LABEL = re.compile(r"^\s*(?:（([^（）]+)）|\(([^()]+)\))\s*")


def subtitle_lines(raw):
    parser = SubtitleParser()
    parser.feed(MEDIA_PATTERN.sub("", raw or ""))
    parser.close()
    lines, labels = [], set()
    for line in parser.lines:
        text = "".join(part.text for part in line)
        # A speaker label can span several styled or ruby segments.
        while match := LABEL.match(text):
            labels.add((match[1] or match[2]).strip())
            skip = match.end()
            text = text[skip:]
            while line and skip >= len(line[0].text):
                skip -= len(line.pop(0).text)
            if skip:
                line[0].text = line[0].text[skip:]
        if text.strip():
            lines.append(line)
    return lines, labels


def video_display(note, clean_field):
    if note.get("modelName") != "VideoBasic":
        return None
    fields = note["fields"]
    lines, labels = subtitle_lines(fields["Sentence"]["value"])
    dialogue = "".join(part.text for line in lines for part in line)
    excluded = {label for label in labels if label not in dialogue}
    words = {}
    raw = fields.get("UnknownWords", {}).get("value", "")
    for entry in re.split(r"<hr\b[^>]*>", raw, flags=re.I):
        heading = re.search(r"<strong\b[^>]*>(.*?)</strong>", entry, re.I | re.S)
        if heading:
            word = clean_field(heading[1])
            definition = "\n".join(filter(None, map(clean_field, re.split(
                r"<br\s*/?>|</div>", entry[heading.end():], flags=re.I))))
            if word and word.split("【")[0] not in excluded:
                words[word.split("【")[0]] = Vocabulary(word=word, definition=definition)
    for line in lines:
        for part in line:
            if part.status == "new" and part.text.strip():
                word = part.text.strip()
                words.setdefault(word, Vocabulary(word=word))
    terms = dict.fromkeys(words)
    for entry in re.split(r"<br\s*/?>|\r?\n|</div>", fields.get("Word", {}).get("value", ""), flags=re.I):
        term = clean_field(entry).split("【")[0].strip()
        if term and term not in excluded:
            terms[term] = None
    return VideoDisplay(lines=lines, words=list(words.values()), terms=list(terms))
