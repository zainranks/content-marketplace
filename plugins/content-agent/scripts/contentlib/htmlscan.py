"""One pass over a page's HTML (stdlib parser): JSON-LD blocks, og:type, headings, form fields
and the visible text. Used by the tier C page-type signals.
"""
from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser

HEADING_TAGS = {"h1": 1, "h2": 2, "h3": 3}
HIDDEN_TAGS = ("style", "noscript", "template", "svg")
FIELD_TAGS = ("input", "textarea", "select")
JSON_LD = "application/ld+json"
MAX_TEXT_CHARS = 200_000


@dataclass(frozen=True)
class PageScan:
    json_ld: list[str]
    og_type: str
    headings: list[tuple[int, str]]
    form_fields: set[str]
    has_article_tag: bool
    text: str


class _Scanner(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.json_ld: list[str] = []
        self.og_type = ""
        self.headings: list[tuple[int, str]] = []
        self.form_fields: set[str] = set()
        self.has_article_tag = False
        self.text_parts: list[str] = []
        self._text_chars = 0
        self._buffer: list[str] = []
        self._capture = ""  # "json" or a heading tag while its text is being collected
        self._hidden = 0
        self._forms = 0

    def _start_script(self, attrs: dict[str, str | None]) -> None:
        if (attrs.get("type") or "").strip().lower() == JSON_LD:
            self._capture, self._buffer = "json", []
        else:
            self._hidden += 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "script":
            self._start_script(values)
        elif tag in HIDDEN_TAGS:
            self._hidden += 1
        elif tag == "meta" and (values.get("property") or values.get("name") or "").lower() == "og:type":
            self.og_type = (values.get("content") or "").strip().lower()
        elif tag in HEADING_TAGS:
            self._capture, self._buffer = tag, []
        elif tag == "article":
            self.has_article_tag = True
        elif tag == "form":
            self._forms += 1
        elif tag in FIELD_TAGS and self._forms:
            self.form_fields.add((values.get("type") or ("text" if tag == "input" else tag)).strip().lower())

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            if self._capture == "json":
                self.json_ld.append("".join(self._buffer))
                self._capture = ""
            else:
                self._hidden = max(0, self._hidden - 1)
        elif tag in HIDDEN_TAGS:
            self._hidden = max(0, self._hidden - 1)
        elif tag == self._capture:
            text = " ".join("".join(self._buffer).split())
            if text:
                self.headings.append((HEADING_TAGS[tag], text))
            self._capture = ""
        elif tag == "form":
            self._forms = max(0, self._forms - 1)

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._buffer.append(data)
        if self._capture == "json" or self._hidden or self._text_chars >= MAX_TEXT_CHARS:
            return
        self.text_parts.append(data)
        self._text_chars += len(data)


def scan(html: str) -> PageScan:
    scanner = _Scanner()
    scanner.feed(html)
    scanner.close()
    return PageScan(scanner.json_ld, scanner.og_type, scanner.headings, scanner.form_fields,
                    scanner.has_article_tag, " ".join(scanner.text_parts))
