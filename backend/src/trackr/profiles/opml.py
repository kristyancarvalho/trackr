from __future__ import annotations

from dataclasses import dataclass
from xml.etree import ElementTree

MAXIMUM_FEEDS = 500
FORBIDDEN_DECLARATIONS = ("<!doctype", "<!entity")


class OpmlError(ValueError):
    pass


@dataclass(frozen=True)
class Feed:
    name: str
    url: str
    language: str
    category: str


def parse_opml(content: str) -> list[Feed]:
    lowered = content.casefold()
    if any(declaration in lowered for declaration in FORBIDDEN_DECLARATIONS):
        raise OpmlError("document type and entity declarations are not allowed")
    try:
        root = ElementTree.fromstring(content.lstrip("\ufeff \t\r\n"))
    except (ElementTree.ParseError, ValueError) as error:
        raise OpmlError("the file is not valid OPML") from error
    body = root.find("body")
    if root.tag != "opml" or body is None:
        raise OpmlError("the file is not valid OPML")
    feeds: list[Feed] = []
    seen: set[str] = set()
    pending = [(outline, "news") for outline in reversed(body.findall("outline"))]
    while pending and len(feeds) < MAXIMUM_FEEDS:
        outline, category = pending.pop()
        address = (outline.get("xmlUrl") or "").strip()
        title = " ".join((outline.get("title") or outline.get("text") or "").split())
        if not address:
            folder = title[:80] or category
            pending.extend((child, folder) for child in reversed(outline.findall("outline")))
            continue
        if not address.casefold().startswith(("http://", "https://")) or address in seen:
            continue
        seen.add(address)
        language = (outline.get("language") or "").strip()
        feeds.append(
            Feed(
                name=(title or address)[:120],
                url=address,
                language=language if 2 <= len(language) <= 35 else "en",
                category=category,
            )
        )
    return feeds
