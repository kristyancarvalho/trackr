from __future__ import annotations

import html
import re
from collections.abc import Sequence
from dataclasses import dataclass

from trackr.feeds.document import IMAGE_MARK, Span, render_document
from trackr.feeds.parser import sanitize_html

PROSE = "prose"
CODE = "pre"
IMAGE = "image"


@dataclass(frozen=True)
class Segment:
    kind: str
    value: str
    language: str | None = None


def split_prose(text: str) -> list[Segment]:
    return [Segment(PROSE, part.strip()) for part in re.split(r"\n+", text) if part.strip()]


def segment_article(markup: str, text: str) -> list[Segment]:
    document = render_document(markup)
    if document.text != text:
        return split_prose(text.replace(IMAGE_MARK, "\n"))
    protected: list[Span] = [span for span in document.spans if span.kind in {CODE, IMAGE}]
    segments: list[Segment] = []
    position = 0
    for span in protected:
        segments.extend(split_prose(text[position : span.start]))
        if span.kind == IMAGE:
            segments.append(Segment(IMAGE, span.href or ""))
        else:
            segments.append(Segment(CODE, text[span.start : span.end], span.language))
        position = span.end
    segments.extend(split_prose(text[position:]))
    return segments


def merge(segments: Sequence[Segment], translated: Sequence[str]) -> list[Segment]:
    prose = iter(translated)
    return [
        Segment(PROSE, next(prose)) if segment.kind == PROSE else segment for segment in segments
    ]


def preview_text(segments: Sequence[Segment]) -> str:
    return "\n\n".join(segment.value for segment in segments if segment.kind != IMAGE)


def segment_html(segment: Segment) -> str:
    value = html.escape(segment.value)
    if segment.kind == IMAGE:
        return f'<img src="{value}">'
    if segment.kind == CODE:
        language = html.escape(segment.language or "")
        attribute = f' class="language-{language}"' if language else ""
        return f"<pre><code{attribute}>{value}</code></pre>"
    return f"<p>{value}</p>"


def segments_html(segments: Sequence[Segment]) -> str:
    return sanitize_html("".join(segment_html(segment) for segment in segments))
