from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

STYLES = {
    "a": "link",
    "b": "bold",
    "blockquote": "quote",
    "code": "code",
    "em": "italic",
    "h1": "heading",
    "h2": "heading",
    "h3": "heading",
    "h4": "heading",
    "i": "italic",
    "pre": "pre",
    "strong": "bold",
}
PARAGRAPH_TAGS = frozenset(
    {"blockquote", "div", "h1", "h2", "h3", "h4", "hr", "ol", "p", "pre", "ul"}
)
LINE_TAGS = frozenset({"br", "li"})
LINK_SCHEMES = frozenset({"http", "https", "mailto"})
BULLET = "• "


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    kind: str
    href: str | None = None


@dataclass(frozen=True)
class Document:
    text: str
    spans: tuple[Span, ...]


@dataclass
class OpenStyle:
    tag: str
    kind: str
    href: str | None
    start: int | None = None


class DocumentParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.chunks: list[str] = []
        self.length = 0
        self.breaks = 0
        self.space = False
        self.open: list[OpenStyle] = []
        self.spans: list[Span] = []
        self.tags: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        inline_code = tag == "pre" and "p" in self.tags
        if not inline_code:
            self._break_for(tag)
        if tag in {"br", "hr"}:
            return
        self.tags.append(tag)
        if tag == "li":
            self._write(BULLET)
        kind = "code" if inline_code else STYLES.get(tag)
        if kind is not None:
            self.open.append(OpenStyle(tag, kind, self._href(dict(attrs).get("href"))))

    def handle_endtag(self, tag: str) -> None:
        if tag not in self.tags:
            return
        del self.tags[len(self.tags) - 1 - self.tags[::-1].index(tag)]
        for index in range(len(self.open) - 1, -1, -1):
            if self.open[index].tag == tag:
                style = self.open.pop(index)
                self._close(style)
                if style.kind != "code" or tag != "pre":
                    self._break_for(tag)
                return
        self._break_for(tag)

    def handle_data(self, data: str) -> None:
        if any(style.kind == "pre" for style in self.open):
            self._write(data.strip("\n"))
            return
        words = data.split()
        if not words:
            self.space = self.space or bool(data)
            return
        self.space = self.space or data[0].isspace()
        self._write(" ".join(words))
        self.space = data[-1].isspace()

    def finish(self) -> Document:
        self.close()
        while self.open:
            self._close(self.open.pop())
        spans = sorted(self.spans, key=lambda span: (span.start, span.end, span.kind))
        return Document("".join(self.chunks), tuple(spans))

    def _break_for(self, tag: str) -> None:
        if tag in PARAGRAPH_TAGS:
            self.breaks = 2
        elif tag in LINE_TAGS:
            self.breaks = max(self.breaks, 1)

    def _write(self, value: str) -> None:
        if not value:
            return
        separator = ""
        if self.chunks and self.breaks:
            separator = "\n" * self.breaks
        elif self.chunks and self.space and not self.chunks[-1].endswith((" ", "\n")):
            separator = " "
        self.breaks = 0
        self.space = False
        if separator:
            self.chunks.append(separator)
            self.length += len(separator)
        for style in self.open:
            if style.start is None:
                style.start = self.length
        self.chunks.append(value)
        self.length += len(value)

    def _close(self, style: OpenStyle) -> None:
        if style.start is None or (style.kind == "link" and style.href is None):
            return
        self.spans.append(Span(style.start, self.length, style.kind, style.href))

    def _href(self, value: str | None) -> str | None:
        if not value:
            return None
        address = urljoin(self.base_url, value)
        return address if urlsplit(address).scheme in LINK_SCHEMES else None


def render_document(markup: str, base_url: str = "") -> Document:
    parser = DocumentParser(base_url)
    parser.feed(markup)
    return parser.finish()
